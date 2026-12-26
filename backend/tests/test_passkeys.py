"""Passkey sign-in against the real app, database and cryptography.

``SoftwareKey`` plays the role of Touch ID: it holds a private key and signs
exactly what a browser would send.
"""
import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone

import cbor2
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from webauthn.helpers import bytes_to_base64url as b64

from app.core.auth import hash_password
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.main import app
from app.models.passkey import Passkey, PasskeyChallenge
from app.models.user import User
from app.services.passkeys import passkey_site

ORIGIN = "https://papermind.fritz.box"
PASSWORD = "correct horse battery"
PRESENT, VERIFIED, ATTESTED = 0x01, 0x04, 0x40


class SoftwareKey:
    def __init__(self, origin=ORIGIN, rp_id="papermind.fritz.box"):
        self.origin, self.rp_id = origin, rp_id
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.id = uuid.uuid4().bytes
        self.user_handle = None

    def _client_data(self, kind, challenge):
        return json.dumps({"type": kind, "challenge": challenge, "origin": self.origin, "crossOrigin": False}).encode()

    def _auth_data(self, flags, count=0, extra=b""):
        return hashlib.sha256(self.rp_id.encode()).digest() + bytes([flags]) + count.to_bytes(4, "big") + extra

    def create(self, options, flags=PRESENT | VERIFIED):
        self.user_handle = options["user"]["id"]
        point = self.key.public_key().public_numbers()
        cose = cbor2.dumps({1: 2, 3: -7, -1: 1, -2: point.x.to_bytes(32, "big"), -3: point.y.to_bytes(32, "big")})
        attested = bytes(16) + len(self.id).to_bytes(2, "big") + self.id + cose
        attestation = cbor2.dumps(
            {"fmt": "none", "attStmt": {}, "authData": self._auth_data(flags | ATTESTED, extra=attested)}
        )
        return self._credential({
            "clientDataJSON": b64(self._client_data("webauthn.create", options["challenge"])),
            "attestationObject": b64(attestation),
        })

    def get(self, options, flags=PRESENT | VERIFIED, count=0, user_handle=None):
        client_data = self._client_data("webauthn.get", options["challenge"])
        auth_data = self._auth_data(flags, count)
        signature = self.key.sign(auth_data + hashlib.sha256(client_data).digest(), ec.ECDSA(hashes.SHA256()))
        return self._credential({
            "clientDataJSON": b64(client_data), "authenticatorData": b64(auth_data),
            "signature": b64(signature), "userHandle": user_handle or self.user_handle,
        })

    def _credential(self, response):
        return {"id": b64(self.id), "rawId": b64(self.id), "type": "public-key",
                "response": response, "clientExtensionResults": {}}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(get_settings(), "passkey_origin", ORIGIN)
    monkeypatch.setattr(get_settings(), "auth_enabled", True)
    with SessionLocal() as db:
        db.execute(text("DELETE FROM auth_rate_limits"))
        db.commit()
    return TestClient(app)


@pytest.fixture
def users():
    names = [f"passkey-{uuid.uuid4().hex}" for _ in range(2)]
    with SessionLocal() as db:
        rows = [User(username=name, password_hash=hash_password(PASSWORD), is_admin=False, is_active=True) for name in names]
        db.add_all(rows)
        db.commit()
        ids = [row.id for row in rows]
    yield list(zip(names, ids))
    with SessionLocal() as db:
        db.execute(text("DELETE FROM users WHERE id = ANY(:ids)"), {"ids": ids})
        db.commit()


def sign_in(client, name):
    response = client.post("/api/auth/login", json={"username": name, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def register(client, headers, key, name="MacBook", **create):
    started = client.post("/api/auth/passkeys/register/options", json={"password": PASSWORD}, headers=headers)
    assert started.status_code == 200, started.text
    body = started.json()
    return client.post("/api/auth/passkeys", headers=headers, json={
        "challenge_id": body["challenge_id"], "name": name, "credential": key.create(body["public_key"], **create),
    })


def login(client, key, **get):
    started = client.post("/api/auth/passkeys/login/options").json()
    return client.post("/api/auth/passkeys/login", json={
        "challenge_id": started["challenge_id"], "credential": key.get(started["public_key"], **get),
    })


def code(response):
    return response.json()["error"]["code"]


def test_register_then_sign_in_starts_a_normal_session(client, users):
    name, user_id = users[0]
    headers, key = sign_in(client, name), SoftwareKey()
    created = register(client, headers, key, name="  Mein   MacBook ")
    assert created.status_code == 201, created.text
    assert created.json()["name"] == "Mein MacBook"
    assert client.get("/api/auth/passkeys/config").json() == {"origin": ORIGIN, "in_use": True}

    fresh = TestClient(app)
    response = login(fresh, key)
    assert response.status_code == 200, response.text
    assert response.json()["user"]["id"] == str(user_id)
    assert get_settings().auth_cookie_name in response.cookies
    passkey_headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    assert fresh.get("/api/auth/me", headers=passkey_headers).status_code == 200
    assert fresh.get("/api/auth/passkeys", headers=passkey_headers).json()[0]["last_used_at"]
    assert len(fresh.get("/api/auth/sessions", headers=passkey_headers).json()) == 2


def test_options_name_no_account_and_require_verification(client, users):
    options = client.post("/api/auth/passkeys/login/options").json()["public_key"]
    assert options["rpId"] == "papermind.fritz.box"
    assert options["userVerification"] == "required"
    assert not options.get("allowCredentials")
    headers = sign_in(client, users[0][0])
    created = client.post("/api/auth/passkeys/register/options", json={"password": PASSWORD}, headers=headers).json()
    assert created["public_key"]["authenticatorSelection"]["residentKey"] == "required"


def test_adding_a_passkey_needs_session_and_password(client, users):
    assert client.post("/api/auth/passkeys/register/options", json={"password": PASSWORD}).status_code == 401
    assert client.get("/api/auth/passkeys").status_code == 401
    headers = sign_in(client, users[0][0])
    wrong = client.post("/api/auth/passkeys/register/options", json={"password": "wrong"}, headers=headers)
    assert wrong.status_code == 400


def test_password_guesses_while_adding_are_limited(client, users, monkeypatch):
    headers = sign_in(client, users[0][0])
    monkeypatch.setattr(get_settings(), "auth_login_rate_limit", 2)
    codes = [client.post("/api/auth/passkeys/register/options", json={"password": "wrong"}, headers=headers).status_code
             for _ in range(3)]
    assert codes == [400, 400, 429]


def test_challenge_works_only_once(client, users):
    key = SoftwareKey()
    register(client, sign_in(client, users[0][0]), key)
    started = client.post("/api/auth/passkeys/login/options").json()
    body = {"challenge_id": started["challenge_id"], "credential": key.get(started["public_key"])}
    assert client.post("/api/auth/passkeys/login", json=body).status_code == 200
    replay = client.post("/api/auth/passkeys/login", json=body)
    assert (replay.status_code, code(replay)) == (401, "PASSKEY_EXPIRED")


def test_failed_attempt_also_uses_up_the_challenge(client, users):
    key = SoftwareKey()
    register(client, sign_in(client, users[0][0]), key)
    started = client.post("/api/auth/passkeys/login/options").json()
    bad = key.get(started["public_key"], flags=PRESENT)
    good = key.get(started["public_key"])
    first = client.post("/api/auth/passkeys/login", json={"challenge_id": started["challenge_id"], "credential": bad})
    second = client.post("/api/auth/passkeys/login", json={"challenge_id": started["challenge_id"], "credential": good})
    assert (code(first), code(second)) == ("PASSKEY_INVALID", "PASSKEY_EXPIRED")


def test_expired_challenge_is_rejected_and_cleaned_up(client, users):
    key = SoftwareKey()
    register(client, sign_in(client, users[0][0]), key)
    started = client.post("/api/auth/passkeys/login/options").json()
    challenge_id = uuid.UUID(started["challenge_id"])
    with SessionLocal() as db:
        db.get(PasskeyChallenge, challenge_id).expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
    late = client.post("/api/auth/passkeys/login", json={
        "challenge_id": started["challenge_id"], "credential": key.get(started["public_key"])})
    assert code(late) == "PASSKEY_EXPIRED"
    client.post("/api/auth/passkeys/login/options")
    with SessionLocal() as db:
        assert db.get(PasskeyChallenge, challenge_id) is None


def test_foreign_address_is_rejected(client, users):
    headers = sign_in(client, users[0][0])
    assert code(register(client, headers, SoftwareKey(origin="https://papermind.example"))) == "PASSKEY_INVALID"
    assert code(register(client, headers, SoftwareKey(rp_id="example.com"))) == "PASSKEY_INVALID"
    key = SoftwareKey()
    register(client, headers, key)
    key.origin = "https://papermind.example"
    assert code(login(client, key)) == "PASSKEY_INVALID"


def test_missing_face_or_touch_id_is_rejected(client, users):
    headers, key = sign_in(client, users[0][0]), SoftwareKey()
    assert code(register(client, headers, key, flags=PRESENT)) == "PASSKEY_INVALID"
    assert register(client, headers, key).status_code == 201
    assert code(login(client, key, flags=PRESENT)) == "PASSKEY_INVALID"


def test_wrong_private_key_and_foreign_user_handle_are_rejected(client, users):
    key, thief = SoftwareKey(), SoftwareKey()
    register(client, sign_in(client, users[0][0]), key)
    thief.id = key.id
    assert code(login(client, thief)) == "PASSKEY_INVALID"
    assert code(login(client, key, user_handle=b64(users[1][1].bytes))) == "PASSKEY_INVALID"


def test_unknown_or_malformed_credentials_do_not_crash(client):
    assert code(login(client, SoftwareKey())) == "PASSKEY_UNKNOWN"
    for credential in ({}, {"rawId": "%%%"}, {"rawId": None, "response": "x"}, {"rawId": "ä"}):
        started = client.post("/api/auth/passkeys/login/options").json()
        response = client.post("/api/auth/passkeys/login",
                               json={"challenge_id": started["challenge_id"], "credential": credential})
        assert response.status_code == 401, response.text


def test_cloned_key_is_detected_by_its_counter(client, users):
    key = SoftwareKey()
    register(client, sign_in(client, users[0][0]), key)
    assert login(client, key, count=5).status_code == 200
    assert code(login(client, key, count=5)) == "PASSKEY_INVALID"
    assert login(client, key, count=6).status_code == 200


def test_deactivated_account_cannot_sign_in(client, users):
    name, user_id = users[0]
    key = SoftwareKey()
    register(client, sign_in(client, name), key)
    with SessionLocal() as db:
        db.get(User, user_id).is_active = False
        db.commit()
    assert login(client, key).status_code == 401


def test_challenge_belongs_to_the_account_that_requested_it(client, users):
    first, second = sign_in(client, users[0][0]), sign_in(client, users[1][0])
    body = client.post("/api/auth/passkeys/register/options", json={"password": PASSWORD}, headers=first).json()
    stolen = client.post("/api/auth/passkeys", headers=second, json={
        "challenge_id": body["challenge_id"], "name": "x", "credential": SoftwareKey().create(body["public_key"])})
    assert code(stolen) == "PASSKEY_EXPIRED"


def test_manage_only_own_passkeys(client, users):
    first, second = sign_in(client, users[0][0]), sign_in(client, users[1][0])
    key = SoftwareKey()
    passkey_id = register(client, first, key).json()["id"]
    url = f"/api/auth/passkeys/{passkey_id}"
    assert client.get("/api/auth/passkeys", headers=second).json() == []
    assert client.patch(url, json={"name": "Meins"}, headers=second).status_code == 404
    assert client.delete(url, headers=second).status_code == 404
    assert client.patch(url, json={"name": "  "}, headers=first).status_code == 422
    assert client.patch(url, json={"name": "iPhone"}, headers=first).json()["name"] == "iPhone"
    assert client.delete(url, headers=first).status_code == 200
    assert code(login(client, key)) == "PASSKEY_UNKNOWN"


def test_same_passkey_cannot_be_added_twice(client, users):
    headers, key = sign_in(client, users[0][0]), SoftwareKey()
    assert register(client, headers, key).status_code == 201
    assert register(client, headers, key).status_code == 409
    options = client.post("/api/auth/passkeys/register/options", json={"password": PASSWORD}, headers=headers).json()
    assert [entry["id"] for entry in options["public_key"]["excludeCredentials"]] == [b64(key.id)]


def test_deleting_the_account_removes_its_passkeys(client, users):
    name, user_id = users[0]
    register(client, sign_in(client, name), SoftwareKey())
    with SessionLocal() as db:
        db.execute(text("DELETE FROM users WHERE id = :id"), {"id": user_id})
        db.commit()
        assert db.scalar(select(func.count(Passkey.id)).where(Passkey.user_id == user_id)) == 0


def test_switched_off_without_address(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "passkey_origin", "")
    assert client.get("/api/auth/passkeys/config").json() == {"origin": None, "in_use": False}
    response = client.post("/api/auth/passkeys/login/options")
    assert (response.status_code, code(response)) == (404, "PASSKEYS_DISABLED")


@pytest.mark.parametrize("value, expected", [
    ("https://papermind.fritz.box/", ("https://papermind.fritz.box", "papermind.fritz.box")),
    ("https://PaperMind.fritz.box:443", ("https://papermind.fritz.box", "papermind.fritz.box")),
    ("https://papermind.fritz.box:8443", ("https://papermind.fritz.box:8443", "papermind.fritz.box")),
    ("http://localhost:5179", ("http://localhost:5179", "localhost")),
    ("http://papermind.fritz.box", None), ("https://192.168.178.2", None), ("https://[::1]", None),
    ("papermind.fritz.box", None), ("https://x:port", None), ("  ", None),
])
def test_only_usable_addresses_are_accepted(monkeypatch, value, expected):
    monkeypatch.setattr(get_settings(), "passkey_origin", value)
    site = passkey_site()
    assert (tuple(site) if site else None) == expected
