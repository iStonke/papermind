"""Exercise the cleanup data decisions without a running PostgreSQL server."""
import importlib.util
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import sqlalchemy as sa


class InactiveDocumentTypeCleanupTests(TestCase):
    def test_cleanup_preserves_document_and_folder_references_per_owner(self):
        path = Path(__file__).parents[1] / "alembic/versions/119_clean_inactive_document_types.py"
        spec = importlib.util.spec_from_file_location("inactive_type_cleanup", path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)

        engine = sa.create_engine("sqlite://")
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "CREATE TABLE document_types (id TEXT, owner_id TEXT, name TEXT, is_active BOOLEAN)"
            )
            connection.exec_driver_sql("CREATE TABLE documents (owner_id TEXT, document_type TEXT)")
            connection.exec_driver_sql("CREATE TABLE smart_folders (owner_id TEXT, query_json JSON)")
            connection.execute(sa.text(
                "INSERT INTO document_types VALUES (:id, :owner, :name, :active)"
            ), [
                {"id": "unused", "owner": "a", "name": "Bank", "active": False},
                {"id": "used", "owner": "b", "name": "Bank", "active": False},
                {"id": "folder", "owner": "a", "name": "Alt", "active": False},
                {"id": "active", "owner": "a", "name": "Rechnung", "active": True},
            ])
            # All documents count as references, including ones in the trash.
            connection.exec_driver_sql("INSERT INTO documents VALUES ('b', ' BANK ')")
            connection.exec_driver_sql("INSERT INTO smart_folders VALUES (?, ?)", (
                "a", json.dumps({"rules": [{"field": "category", "op": "not_in", "value": ["Alt"]}]}),
            ))

            class CleanupConnection:
                def execute(self, statement, *args):
                    if str(statement).startswith("LOCK TABLE"):
                        return None  # PostgreSQL-only concurrency guard.
                    if str(statement) == "SELECT owner_id, query_json FROM smart_folders":
                        return [(owner, json.loads(query)) for owner, query in connection.execute(statement)]
                    return connection.execute(statement, *args)

            with patch.object(migration.op, "get_bind", return_value=CleanupConnection()), patch.object(
                migration.op, "create_check_constraint"
            ) as constraint:
                migration.upgrade()
                constraint.assert_called_once_with(
                    "ck_document_types_active", "document_types", "is_active = true"
                )
            self.assertEqual(
                dict(connection.exec_driver_sql("SELECT id, is_active FROM document_types").all()),
                {"used": 1, "folder": 1, "active": 1},
            )
