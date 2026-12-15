"""Keep mail credentials outside the general settings and bind them to an owner."""
import base64
import hashlib
import hmac
import json
import os

from cryptography.fernet import Fernet

from app.services.mail_inbox import configured


def cipher(secret, owner):
    # Domain separation from JWT signing. Never use an ephemeral startup key.
    key = hmac.new(secret.encode(), f"papermind/icloud/v1/{owner}".encode(), hashlib.sha256).digest()
    return Fernet(base64.urlsafe_b64encode(key))


class MailSchemaMissing(Exception):
    pass


def read_account(db, owner, secret):
    from sqlalchemy import text

    if configured(owner):
        return os.environ["ICLOUD_LOGIN"], os.environ["ICLOUD_APP_PASSWORD"]
    if db.scalar(text("SELECT to_regclass('public.mail_accounts')")) is None:
        raise MailSchemaMissing
    data = db.scalar(text("SELECT credentials FROM mail_accounts WHERE owner_id = :owner"), {"owner": owner})
    if data is None:
        return None
    login, password = json.loads(cipher(secret, owner).decrypt(bytes(data)))
    return login, password


def save_account(db, owner, secret, login, password):
    from sqlalchemy import text

    encrypted = cipher(secret, owner).encrypt(json.dumps([login, password]).encode())
    db.execute(text("""
        INSERT INTO mail_accounts (owner_id, credentials) VALUES (:owner, :data)
        ON CONFLICT (owner_id) DO UPDATE SET credentials = excluded.credentials
    """), {"owner": owner, "data": encrypted})
    db.commit()


def remove_account(db, owner):
    from sqlalchemy import text

    db.execute(text("DELETE FROM mail_accounts WHERE owner_id = :owner"), {"owner": owner})
    db.commit()
