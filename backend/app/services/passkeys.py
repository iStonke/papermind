"""Sign-in with passkeys (WebAuthn).

The cryptographic checks (challenge, origin, address, signature, user
verification) are done by the ``webauthn`` library. This module adds what the
library leaves to the application: one-time challenges, the mapping from a
credential to an account and the management of stored passkeys.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, NamedTuple
from urllib.parse import urlsplit

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from webauthn import (
    base64url_to_bytes,
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from app.core.auth import verify_password
from app.core.config import get_settings
from app.core.errors import APIError, BadRequestError, ConflictError, NotFoundError
from app.models.passkey import Passkey, PasskeyChallenge
from app.models.user import User

logger = logging.getLogger("papermind.passkeys")

CHALLENGE_TTL = timedelta(minutes=5)
MAX_PASSKEYS_PER_USER = 20


class PasskeySite(NamedTuple):
    origin: str
    rp_id: str


def passkey_site() -> PasskeySite | None:
    """The one address passkeys are bound to, or None when switched off.

    Browsers refuse passkeys on IP addresses and on plain http (except
    localhost), so such a setting counts as "off" instead of failing later.
    """
    raw = get_settings().passkey_origin.strip()
    if not raw:
        return None
    try:
        parts = urlsplit(raw)
        host, port = (parts.hostname or "").lower(), parts.port
    except ValueError:
        host, port, parts = "", None, urlsplit("")
    is_local = host == "localhost" or host.endswith(".localhost")
    try:
        ipaddress.ip_address(host)
        is_ip = True
    except ValueError:
        is_ip = False
    if not host or is_ip or not (parts.scheme == "https" or (parts.scheme == "http" and is_local)):
        logger.warning("PASSKEY_ORIGIN is not usable for passkeys; they stay disabled")
        return None
    default_port = 443 if parts.scheme == "https" else 80
    suffix = f":{port}" if port and port != default_port else ""
    return PasskeySite(origin=f"{parts.scheme}://{host}{suffix}", rp_id=host)


def _require_site() -> PasskeySite:
    site = passkey_site()
    if site is None:
        raise APIError(404, "PASSKEYS_DISABLED", "Passkeys are not configured on this server")
    return site


class PasskeyService:
    def __init__(self, db: Session):
        self.db = db

    # ── Challenges ────────────────────────────────────────────────────────────
    def _issue_challenge(self, challenge: bytes, purpose: str, user_id: uuid.UUID | None) -> uuid.UUID:
        now = datetime.now(timezone.utc)
        self.db.execute(delete(PasskeyChallenge).where(PasskeyChallenge.expires_at <= now))
        row = PasskeyChallenge(
            id=uuid.uuid4(), user_id=user_id, purpose=purpose,
            challenge=challenge, expires_at=now + CHALLENGE_TTL,
        )
        self.db.add(row)
        self.db.commit()
        return row.id

    def _consume_challenge(self, challenge_id: uuid.UUID, purpose: str, user_id: uuid.UUID | None) -> bytes | None:
        """Atomically take a challenge out of circulation, whatever follows."""
        challenge = self.db.execute(
            delete(PasskeyChallenge)
            .where(
                PasskeyChallenge.id == challenge_id,
                PasskeyChallenge.purpose == purpose,
                PasskeyChallenge.user_id.is_not_distinct_from(user_id),
                PasskeyChallenge.expires_at > datetime.now(timezone.utc),
            )
            .returning(PasskeyChallenge.challenge)
        ).scalar_one_or_none()
        self.db.commit()
        return bytes(challenge) if challenge is not None else None

    # ── Sign in ───────────────────────────────────────────────────────────────
    def in_use(self) -> bool:
        return bool(self.db.scalar(select(select(Passkey.id).exists())))

    def login_options(self) -> tuple[uuid.UUID, dict[str, Any]]:
        site = _require_site()
        # No allow_credentials: the device offers its own passkeys, so the server
        # neither asks for nor reveals a user name.
        options = generate_authentication_options(
            rp_id=site.rp_id, user_verification=UserVerificationRequirement.REQUIRED, timeout=120_000,
        )
        return self._issue_challenge(options.challenge, "login", None), json.loads(options_to_json(options))

    def login(self, challenge_id: uuid.UUID, credential: dict[str, Any]) -> User:
        """Return the verified user; the caller starts the session."""
        site = _require_site()
        challenge = self._consume_challenge(challenge_id, "login", None)
        if challenge is None:
            raise APIError(401, "PASSKEY_EXPIRED", "The sign-in request has expired")
        try:
            credential_id = base64url_to_bytes(str(credential.get("rawId") or ""))
        except ValueError as exc:
            raise APIError(401, "PASSKEY_INVALID", "Passkey sign-in failed") from exc
        passkey = self.db.scalars(
            select(Passkey).where(Passkey.credential_id == credential_id).with_for_update()
        ).first()
        user = self.db.get(User, passkey.user_id) if passkey else None
        if passkey is None or user is None:
            self.db.rollback()
            raise APIError(401, "PASSKEY_UNKNOWN", "This passkey is not registered")
        try:
            verified = verify_authentication_response(
                credential=credential,
                expected_challenge=challenge,
                expected_rp_id=site.rp_id,
                expected_origin=site.origin,
                credential_public_key=bytes(passkey.public_key),
                credential_current_sign_count=passkey.sign_count,
                require_user_verification=True,
            )
            handle = (credential.get("response") or {}).get("userHandle")
            handle_matches = not handle or base64url_to_bytes(str(handle)) == user.id.bytes
        except (WebAuthnException, ValueError) as exc:
            self.db.rollback()
            logger.warning("passkey sign-in rejected user_id=%s reason=%s", passkey.user_id, type(exc).__name__)
            raise APIError(401, "PASSKEY_INVALID", "Passkey sign-in failed") from exc
        if not handle_matches or not user.is_active:
            self.db.rollback()
            raise APIError(401, "PASSKEY_INVALID", "Passkey sign-in failed")
        now = datetime.now(timezone.utc)
        passkey.sign_count = verified.new_sign_count
        passkey.backed_up = verified.credential_backed_up
        passkey.last_used_at = now
        user.last_login_at = now
        self.db.commit()
        self.db.refresh(user)
        return user

    # ── Manage ────────────────────────────────────────────────────────────────
    def list_for(self, user: User) -> list[Passkey]:
        return list(self.db.scalars(
            select(Passkey).where(Passkey.user_id == user.id).order_by(Passkey.created_at, Passkey.id)
        ))

    def register_options(self, user: User, password: str) -> tuple[uuid.UUID, dict[str, Any]]:
        site = _require_site()
        if not verify_password(password, user.password_hash):
            raise BadRequestError("Current password is incorrect")
        existing = self.list_for(user)
        if len(existing) >= MAX_PASSKEYS_PER_USER:
            raise ConflictError("Too many passkeys", details={"limit": MAX_PASSKEYS_PER_USER})
        options = generate_registration_options(
            rp_id=site.rp_id,
            rp_name="PaperMind",
            user_id=user.id.bytes,
            user_name=user.username,
            user_display_name=user.display_name or user.username,
            timeout=120_000,
            authenticator_selection=AuthenticatorSelectionCriteria(
                resident_key=ResidentKeyRequirement.REQUIRED,
                require_resident_key=True,
                user_verification=UserVerificationRequirement.REQUIRED,
            ),
            exclude_credentials=[PublicKeyCredentialDescriptor(id=bytes(row.credential_id)) for row in existing],
        )
        return self._issue_challenge(options.challenge, "register", user.id), json.loads(options_to_json(options))

    def register(self, user: User, challenge_id: uuid.UUID, credential: dict[str, Any], name: str) -> Passkey:
        site = _require_site()
        user_id = user.id
        challenge = self._consume_challenge(challenge_id, "register", user_id)
        if challenge is None:
            raise APIError(400, "PASSKEY_EXPIRED", "The registration request has expired")
        try:
            verified = verify_registration_response(
                credential=credential,
                expected_challenge=challenge,
                expected_rp_id=site.rp_id,
                expected_origin=site.origin,
                require_user_verification=True,
            )
        except (WebAuthnException, ValueError) as exc:
            logger.warning("passkey registration rejected user_id=%s reason=%s", user_id, type(exc).__name__)
            raise APIError(400, "PASSKEY_INVALID", "The passkey could not be verified") from exc
        passkey = Passkey(
            user_id=user_id,
            credential_id=verified.credential_id,
            public_key=verified.credential_public_key,
            sign_count=verified.sign_count,
            name=name,
            backed_up=verified.credential_backed_up,
        )
        self.db.add(passkey)
        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError("Passkey is already registered") from exc
        self.db.refresh(passkey)
        logger.info("passkey added user_id=%s passkey_id=%s", user_id, passkey.id)
        return passkey

    def _own(self, user: User, passkey_id: uuid.UUID) -> Passkey:
        passkey = self.db.scalars(
            select(Passkey).where(Passkey.id == passkey_id, Passkey.user_id == user.id)
        ).first()
        if passkey is None:
            raise NotFoundError("Passkey not found", details={"passkey_id": str(passkey_id)})
        return passkey

    def rename(self, user: User, passkey_id: uuid.UUID, name: str) -> Passkey:
        passkey = self._own(user, passkey_id)
        passkey.name = name
        self.db.commit()
        self.db.refresh(passkey)
        return passkey

    def remove(self, user: User, passkey_id: uuid.UUID) -> None:
        self.db.delete(self._own(user, passkey_id))
        self.db.commit()
        logger.info("passkey removed user_id=%s passkey_id=%s", user.id, passkey_id)
