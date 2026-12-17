import unittest
from datetime import date
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import delete

from app.db.session import SessionLocal
from app.models.document import Document
from app.models.user import User
from app.routers import case_files as api
from tests.test_scanner_scan_job_lifecycle import _schema_ready


@unittest.skipUnless(_schema_ready(), "Isolated PostgreSQL schema required")
class CaseFileIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.db = SessionLocal()
        self.users = [User(username=f"case-test-{uuid4().hex}", password_hash="x") for _ in range(2)]
        self.db.add_all(self.users)
        self.db.commit()
        self.ids = [user.id for user in self.users]
        self.addCleanup(self.cleanup_rows)

    def cleanup_rows(self):
        self.db.rollback()
        self.db.execute(delete(User).where(User.id.in_(self.ids)))
        self.db.commit()
        self.db.close()

    def test_scope_and_non_destructive_delete(self):
        a, b = [api.Files(self.db, user) for user in self.users]
        doc = Document(owner_id=a.owner, original_filename="test.pdf", document_date=date(2025, 1, 2),
                       status="imported", ocr_status="not_started", text_source="none")
        self.db.add(doc)
        self.db.commit()
        doc_id = doc.id
        root = api.create(api.FileInput(title="Wohnung", category="home"), a)["id"]
        child = api.create(api.FileInput(title="Internet", parent_id=root), a)["id"]
        foreign = api.create(api.FileInput(title="Fremd"), b)["id"]
        with self.assertRaises(HTTPException):
            api.replace(root, api.FileInput(title="Kreis", parent_id=child), a)
        with self.assertRaises(HTTPException):
            api.detail(root, b)
        with self.assertRaises(HTTPException):
            api.link(foreign, api.LinkInput(kind="document", target_id=doc_id), b)
        self.assertEqual(api.choices(foreign, "document", "test", 0, b)["items"], [])
        self.assertEqual(api.choices(root, "document", "test", 0, a)["items"][0]["id"], doc_id)
        with self.assertRaises(HTTPException):
            api.suggestions(root, b)
        scoped = api.create(api.FileInput(title="test"), b)["id"]
        self.assertEqual(api.suggestions(scoped, b)["items"], [])
        api.replace(child, api.FileInput(title="test", parent_id=root), a)
        self.assertEqual(api.suggestions(child, a)["items"][0]["document_id"], doc_id)
        for file_id in (root, child, child):
            api.link(file_id, api.LinkInput(kind="document", target_id=doc_id), a)
        self.assertEqual(api.choices(root, "document", "test", 0, a)["items"], [])
        self.assertEqual(api.suggestions(child, a)["items"], [])
        event = api.add_event(root, api.EventInput(title="Umzug", occurred_on=date(2024, 1, 1)), a)
        info = api.detail(root, a)
        self.assertEqual(info["links"][0]["title"], "test.pdf")
        self.assertEqual(info["links"][0]["document_date"], doc.document_date)
        self.assertEqual(info["events"][0]["id"], event["id"])
        self.assertEqual(info["period_start"], date(2024, 1, 1))
        self.assertEqual(info["period_end"], doc.document_date)
        self.assertEqual(len(api.overview(a)["items"]), 2)
        api.remove(root, a)
        self.assertIsNone(api.detail(child, a)["parent_id"])
        self.assertEqual(api.detail(child, a)["document_count"], 1)
        self.assertIsNotNone(self.db.get(Document, doc_id))
