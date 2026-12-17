import unittest
from datetime import date
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import delete, text

from app.core.errors import ConflictError, NotFoundError
from app.db.session import SessionLocal
from app.models.document import Document
from app.models.document_type import DocumentType
from app.models.smart_folder import SmartFolder
from app.models.user import User
from app.routers import case_files as api
from app.schemas.document_types import DocumentTypeUpdateRequest
from app.services.document_types import DocumentTypeService
from app.services.sidebar import SidebarService
from app.services.smart_folders import SmartFolderService
from tests.test_scanner_scan_job_lifecycle import _schema_ready


def rules(*items, op="AND"):
    return {"version": 1, "group": {"op": op, "rules": list(items)}}


@unittest.skipUnless(_schema_ready(), "Isolated PostgreSQL schema required")
class SmartFolderAdoptionTest(unittest.TestCase):
    def setUp(self):
        self.db = SessionLocal()
        self.users = [User(username=f"adopt-test-{uuid4().hex}", password_hash="x") for _ in range(2)]
        self.db.add_all(self.users)
        self.db.commit()
        self.ids = [user.id for user in self.users]
        self.tag = " " + uuid4().hex[:6]  # Ordnernamen sind global eindeutig (Altindex aus Migration 020)
        self.addCleanup(self.cleanup_rows)

    def cleanup_rows(self):
        self.db.rollback()
        self.db.execute(delete(User).where(User.id.in_(self.ids)))
        self.db.commit()
        self.db.close()

    def document(self, owner, name, kind="Rechnung", deleted=False):
        row = Document(owner_id=owner, original_filename=name, document_date=date(2025, 1, 2), document_type=kind,
                       is_deleted=deleted, status="imported", ocr_status="not_started", text_source="none")
        self.db.add(row)
        self.db.commit()
        return row.id

    def folder(self, owner, name, query, pinned=False):
        row = SmartFolder(owner_id=owner, name=name, query_json=query, is_pinned=pinned)
        self.db.add(row)
        self.db.commit()
        return row.id

    def test_adopt_compare_retire_and_restore(self):
        a, b = [api.Files(self.db, user) for user in self.users]
        strom = [self.document(a.owner, f"strom-{year}.pdf") for year in (2023, 2024)]
        self.document(a.owner, "strom-alt.pdf", deleted=True)
        vertrag = self.document(a.owner, "mietvertrag.pdf", kind="Vertrag")
        self.document(b.owner, "strom-fremd.pdf")
        nested = rules({"op": "OR", "rules": [{"field": "filename", "op": "contains", "value": "miet"},
                                              {"field": "document_type", "op": "equals", "value": "Vertrag"}]})
        f_strom = self.folder(a.owner, "Strom" + self.tag, rules({"field": "filename", "op": "contains", "value": "strom"}),
                              pinned=True)
        f_vertrag = self.folder(a.owner, "Verträge" + self.tag, nested)
        f_foreign = self.folder(b.owner, f"Strom {uuid4().hex[:6]}", rules({"field": "filename", "op": "contains", "value": "strom"}))

        # Adoption creates one dossier per folder, per owner, and only once.
        api.adoption_adopt(a)
        api.adoption_adopt(a)
        state = api.adoption_status(a)
        self.assertEqual((state["active"], state["matching"], state["complete"]), (2, 2, True))
        by_name = {item["name"].removesuffix(self.tag): item for item in state["items"]}
        self.assertEqual((by_name["Strom"]["folder_count"], by_name["Strom"]["file_count"]), (2, 2))
        self.assertEqual(by_name["Verträge"]["file_count"], 1)
        strom_file = api.detail(by_name["Strom"]["case_file_id"], a)
        self.assertTrue(strom_file["rules_enabled"] and strom_file["is_favorite"])
        self.assertEqual((strom_file["default_view"], strom_file["category"]), ("docs", "general"))
        self.assertEqual(api.detail(by_name["Verträge"]["case_file_id"], a)["rules_json"], nested)
        self.assertEqual(len(api.overview(a)["items"]), 2)
        self.assertEqual(api.adoption_status(b)["matching"], 0)  # b not adopted yet, a's run did not touch it

        # A difference blocks retiring and is named document by document.
        api.exclude(by_name["Strom"]["case_file_id"], api.ExclusionInput(document_id=strom[0]), a)
        api.link(by_name["Verträge"]["case_file_id"], api.LinkInput(kind="document", target_id=strom[1]), a)
        state = {item["name"].removesuffix(self.tag): item for item in api.adoption_status(a)["items"]}
        self.assertEqual(state["Strom"]["state"], "mismatch")
        self.assertEqual([doc["document_id"] for doc in state["Strom"]["missing"]], [strom[0]])
        self.assertEqual(state["Strom"]["missing"][0]["title"], "strom-2023.pdf")
        self.assertEqual(state["Verträge"]["extra_count"], 1)
        with self.assertRaises(ConflictError):
            api.adoption_retire(a)
        api.remove_entry(by_name["Strom"]["case_file_id"], "exclusions", strom[0], a)
        link_id = next(row["id"] for row in api.detail(by_name["Verträge"]["case_file_id"], a)["links"]
                       if row.get("document_id") == strom[1] and row["origin"] == "manual")
        api.remove_entry(by_name["Verträge"]["case_file_id"], "links", link_id, a)

        # Retiring hides folders everywhere, without deleting them; restore brings them back.
        self.assertTrue(api.adoption_retire(a)["retired"] == 2)
        service = SmartFolderService(self.db, a.owner)
        self.assertEqual(service.list_smart_folders(), [])
        with self.assertRaises(NotFoundError):
            service.get_smart_folder_or_404(f_strom)
        self.assertEqual(SidebarService(self.db, a.owner)._smart_folder_counts(), {})
        self.assertEqual(len(SmartFolderService(self.db, b.owner).list_smart_folders()), 1)
        self.assertIsNotNone(self.db.get(SmartFolder, f_vertrag))
        restored = api.adoption_restore(a)
        self.assertEqual((restored["active"], restored["retired"]), (2, 0))
        self.assertEqual(len(service.list_smart_folders()), 2)

        # A deleted dossier leaves its folder unadopted until adopted again.
        api.remove(by_name["Verträge"]["case_file_id"], a)
        state = {item["name"].removesuffix(self.tag): item for item in api.adoption_status(a)["items"]}
        self.assertEqual(state["Verträge"]["state"], "unadopted")
        self.assertFalse(api.adoption_status(a)["complete"])
        state = {item["name"].removesuffix(self.tag): item for item in api.adoption_adopt(a)["items"]}
        self.assertEqual(state["Verträge"]["state"], "ok")
        self.assertNotEqual(state["Verträge"]["case_file_id"], by_name["Verträge"]["case_file_id"])
        self.assertIsNotNone(f_foreign)
        self.assertIsNotNone(vertrag)

    def test_document_type_rename_follows_into_dossier_rules(self):
        a = api.Files(self.db, self.users[0])
        kind = DocumentType(owner_id=a.owner, name="Vertrag")
        self.db.add(kind)
        self.db.commit()
        self.document(a.owner, "miete.pdf", kind="Vertrag")
        self.folder(a.owner, "Verträge" + self.tag, rules({"field": "document_type", "op": "equals", "value": "Vertrag"}))
        api.adoption_adopt(a)
        DocumentTypeService(self.db, a.owner).update_document_type(kind.id, DocumentTypeUpdateRequest(name="Kontrakt"))
        state = api.adoption_status(a)
        self.assertTrue(state["complete"])
        file_id = state["items"][0]["case_file_id"]
        self.assertEqual(api.detail(file_id, a)["rules_json"]["group"]["rules"][0]["value"], "Kontrakt")
        self.assertEqual(api.detail(file_id, a)["document_count"], 1)


if __name__ == "__main__":
    unittest.main()
