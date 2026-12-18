"""Verify an encrypted backup and live-style ACL restore on the disposable Compose DB."""

import base64
from datetime import datetime
import os
from pathlib import Path
import tempfile
from unittest.mock import patch
from uuid import uuid4

import psycopg
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.db.session import SessionLocal
from app.services.backup import BackupService


def main() -> None:
    url = make_url(BackupService._database_url())
    if url.host != "db" or url.database != "papermind_test":
        raise RuntimeError("The restore smoke test requires the disposable Compose database.")

    with SessionLocal() as db, tempfile.TemporaryDirectory() as workdir:
        root = Path(workdir)
        os.environ["BACKUP_STATE_PATH"] = str(root / "state")
        os.environ["BACKUP_ENCRYPTION_KEY"] = base64.urlsafe_b64encode(os.urandom(32)).decode()
        service = BackupService(db)
        document_id = uuid4()
        owner = db.scalar(text("SELECT id FROM users LIMIT 1"))
        before = service._source_state().generation
        db.execute(text("""
            INSERT INTO case_files (id, owner_id, title, category, icon, color)
            VALUES (:id, :owner, 'Synthetic archive verification', 'other', 'folder', '#112233')
        """), {"id": document_id, "owner": owner})
        db.commit()
        assert service._source_state().generation > before
        db.rollback()

        archive = root / "archive"
        archive.mkdir()
        stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        files, manifest = service._build_artifacts(archive, stamp)
        assert manifest["encrypted"] and len(files) == 3
        dump, storage, local_manifest = service._prepare_local_archive(archive, root / "prepared")
        service._validate_restore_candidate(dump, storage, local_manifest, root / "preflight")

        shadow_name = f"papermind_acl_check_{uuid4().hex[:12]}"
        shadow_url = service._create_shadow_database(shadow_name)
        try:
            with patch.object(BackupService, "_database_url", return_value=shadow_url):
                service._pg_restore(dump)
            with psycopg.connect(shadow_url) as connection:
                assert connection.execute(
                    "SELECT has_table_privilege('papermind_app', 'documents', 'SELECT')"
                ).fetchone()[0]
                assert connection.execute(
                    "SELECT relrowsecurity FROM pg_class WHERE oid = 'documents'::regclass"
                ).fetchone()[0]
                assert connection.execute(
                    "SELECT count(*) FROM case_files WHERE id = %s", (document_id,),
                ).fetchone()[0] == 1
        finally:
            service._drop_shadow_database(shadow_name)
            db.execute(text("DELETE FROM case_files WHERE id = :id"), {"id": document_id})
            db.commit()
    print("Encrypted backup, dossier journal, PostgreSQL restore, ACL and RLS verified.")


if __name__ == "__main__":
    main()
