"""Recover a persisted rollback snapshot before Alembic or the API starts."""

from app.db.session import SessionLocal
from app.services.backup import BackupService


if __name__ == "__main__":
    with SessionLocal() as db:
        BackupService(db).recover_interrupted_restore()
