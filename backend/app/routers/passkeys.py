import uuid

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import get_current_user
from app.core.security import client_ip, enforce_persistent_rate_limit
from app.db import get_db
from app.models.user import User
from app.routers.auth import _issue_token_response, _set_refresh_cookie
from app.schemas.auth import TokenResponse
from app.schemas.common import ErrorResponse, OkResponse
from app.schemas.passkeys import (
    PasskeyConfigResponse,
    PasskeyLoginRequest,
    PasskeyOptionsResponse,
    PasskeyRead,
    PasskeyRegisterOptionsRequest,
    PasskeyRegisterRequest,
    PasskeyRenameRequest,
)
from app.services.auth_sessions import AuthSessionService
from app.services.passkeys import PasskeyService, passkey_site

router = APIRouter(prefix="/api/auth/passkeys", tags=["Authentication"])

_ERRORS = {code: {"model": ErrorResponse} for code in (400, 401, 404, 409, 429)}


def _limit(db: Session, bucket: str, identity: str, limit: int) -> None:
    enforce_persistent_rate_limit(
        db, bucket, identity, limit=limit, window_seconds=get_settings().auth_login_rate_window_seconds
    )


def _limit_ip(db: Session, bucket: str, request: Request) -> None:
    _limit(db, bucket, client_ip(request), max(50, get_settings().auth_login_rate_limit * 5))


@router.get("/config", response_model=PasskeyConfigResponse, summary="Public passkey availability")
def passkey_config(db: Session = Depends(get_db, scope="function")) -> PasskeyConfigResponse:
    site = passkey_site()
    if site is None:
        return PasskeyConfigResponse()
    return PasskeyConfigResponse(origin=site.origin, in_use=PasskeyService(db).in_use())


@router.post("/login/options", response_model=PasskeyOptionsResponse,
             summary="Start a passkey sign-in", responses=_ERRORS)
def login_options(request: Request, db: Session = Depends(get_db, scope="function")) -> PasskeyOptionsResponse:
    _limit_ip(db, "passkey_options_ip", request)
    challenge_id, options = PasskeyService(db).login_options()
    return PasskeyOptionsResponse(challenge_id=challenge_id, public_key=options)


@router.post("/login", response_model=TokenResponse, summary="Finish a passkey sign-in", responses=_ERRORS)
def login(
    payload: PasskeyLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db, scope="function"),
) -> TokenResponse:
    _limit_ip(db, "login_ip", request)
    user = PasskeyService(db).login(payload.challenge_id, payload.credential)
    session, refresh_token = AuthSessionService(db).create(user, request)
    _set_refresh_cookie(response, refresh_token)
    return _issue_token_response(user, session)


@router.get("", response_model=list[PasskeyRead], summary="List the current user's passkeys", responses=_ERRORS)
def list_passkeys(
    user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")
) -> list[PasskeyRead]:
    return [PasskeyRead.model_validate(row, from_attributes=True) for row in PasskeyService(db).list_for(user)]


@router.post("/register/options", response_model=PasskeyOptionsResponse,
             summary="Start adding a passkey (requires the password)", responses=_ERRORS)
def register_options(
    payload: PasskeyRegisterOptionsRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db, scope="function"),
) -> PasskeyOptionsResponse:
    _limit(db, "passkey_password", str(user.id), get_settings().auth_login_rate_limit)
    challenge_id, options = PasskeyService(db).register_options(user, payload.password)
    return PasskeyOptionsResponse(challenge_id=challenge_id, public_key=options)


@router.post("", response_model=PasskeyRead, status_code=201, summary="Store a new passkey", responses=_ERRORS)
def register(
    payload: PasskeyRegisterRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db, scope="function"),
) -> PasskeyRead:
    passkey = PasskeyService(db).register(user, payload.challenge_id, payload.credential, payload.name)
    return PasskeyRead.model_validate(passkey, from_attributes=True)


@router.patch("/{passkey_id}", response_model=PasskeyRead, summary="Rename a passkey", responses=_ERRORS)
def rename_passkey(
    passkey_id: uuid.UUID,
    payload: PasskeyRenameRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db, scope="function"),
) -> PasskeyRead:
    passkey = PasskeyService(db).rename(user, passkey_id, payload.name)
    return PasskeyRead.model_validate(passkey, from_attributes=True)


@router.delete("/{passkey_id}", response_model=OkResponse, summary="Remove a passkey", responses=_ERRORS)
def remove_passkey(
    passkey_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db, scope="function"),
) -> OkResponse:
    PasskeyService(db).remove(user, passkey_id)
    return OkResponse(ok=True)
