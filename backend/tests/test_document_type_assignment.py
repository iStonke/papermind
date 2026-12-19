import json
import unittest
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock

from sqlalchemy import delete, text

from app.core.errors import BadRequestError, ConflictError
from app.db.session import SessionLocal
from app.models.document import Document
from app.models.document_type import DocumentType
from app.models.user import User
from app.schemas.document_types import DocumentTypeAssignmentRequest, DocumentTypeCreateRequest, DocumentTypeUpdateRequest
from app.services.document_types import DocumentTypeService
from tests.test_scanner_scan_job_lifecycle import _schema_ready


class DocumentTypeAssignmentTest(unittest.TestCase):
    def setUp(self):
        self.owner = uuid.uuid4()
        self.db = MagicMock()
        self.service = DocumentTypeService(self.db, self.owner)
        self.target = SimpleNamespace(id=uuid.uuid4(), owner_id=self.owner, is_active=True, name="Rechnung")
        self.db.get.return_value = self.target
        self.db.execute.return_value.scalar_one_or_none.return_value = None

    def payload(self, documents, source=None):
        self.db.execute.return_value.scalars.return_value.all.return_value = documents
        return DocumentTypeAssignmentRequest(
            document_ids=[doc.id for doc in documents],
            source_document_type=source,
            target_id=self.target.id,
        )

    def test_batch_records_manual_corrections_and_accepts_retry(self):
        docs = [
            SimpleNamespace(id=uuid.uuid4(), document_type=" Altbeleg ", flags={"manual_metadata_fields": ["recipient"]}),
            SimpleNamespace(id=uuid.uuid4(), document_type="Rechnung", flags=None),
        ]
        payload = self.payload(docs, "Altbeleg")
        self.service.assign_documents(payload)
        self.service.assign_documents(payload)
        self.assertEqual(self.db.commit.call_count, 2)
        self.assertEqual([doc.document_type for doc in docs], ["Rechnung", "Rechnung"])
        self.assertEqual(docs[0].flags["manual_metadata_fields"], ["document_type", "recipient"])
        self.assertEqual(docs[1].flags["manual_metadata_fields"], ["document_type"])
        stmt = str(self.db.execute.call_args.args[0])
        self.assertIn("documents.owner_id", stmt)
        self.assertIn("documents.is_deleted IS false", stmt)
        self.assertIn("FOR UPDATE", stmt)

    def test_stale_source_leaves_all_selected_documents_untouched(self):
        docs = [
            SimpleNamespace(id=uuid.uuid4(), document_type=None, flags=None),
            SimpleNamespace(id=uuid.uuid4(), document_type="Vertrag", flags=None),
        ]
        with self.assertRaises(ConflictError):
            self.service.assign_documents(self.payload(docs))
        self.assertIsNone(docs[0].document_type)
        self.assertIsNone(docs[0].flags)
        self.db.commit.assert_not_called()

    def test_unavailable_selection_or_inactive_target_is_not_written(self):
        doc = SimpleNamespace(id=uuid.uuid4(), document_type=None, flags=None)
        payload = self.payload([doc])
        self.db.execute.return_value.scalars.return_value.all.return_value = []
        with self.assertRaises(ConflictError):
            self.service.assign_documents(payload)
        self.target.is_active = False
        with self.assertRaises(ConflictError):
            self.service.assign_documents(payload)
        self.db.commit.assert_not_called()

    def test_rename_updates_exact_dossier_rules_in_the_same_transaction(self):
        self.target.name = "Altbeleg"
        nested_in = {"field": "category", "op": "in", "value": ["altbeleg", "Vertrag", "BELEG"]}
        nested_not_in = {"field": "document_type", "op": "not_in", "value": ["Altbeleg"]}
        contains = {"field": "document_type", "op": "contains", "value": "Altbeleg"}
        title = {"field": "title", "op": "equals", "value": "Altbeleg"}
        rules = {"version": 1, "group": {"op": "AND", "rules": [
            {"field": "document_type", "op": "equals", "value": "ALTBELEG"},
            {"type": "group", "group": {"op": "OR", "rules": [nested_in, nested_not_in, contains, title]}},
        ]}}
        file_id = uuid.uuid4()
        self.db.execute.return_value.all.return_value = [(file_id, rules)]

        self.service.update_document_type(self.target.id, DocumentTypeUpdateRequest(name="Beleg"))

        statements = [(str(call.args[0]), call.args[1] if len(call.args) > 1 else {})
                      for call in self.db.execute.call_args_list]
        rename_query = next(sql for sql, _ in statements if "documents.owner_id" in sql)
        # Dossierregeln desselben Besitzers werden im selben Zug mit angepasst.
        self.assertTrue(any("FROM case_files WHERE owner_id = :owner" in sql for sql, _ in statements))
        update = next(params for sql, params in statements if sql.startswith("UPDATE case_files"))
        self.assertEqual(update["id"], file_id)
        exact, nested = json.loads(update["rules"])["group"]["rules"]
        self.assertEqual(exact["value"], "Beleg")
        self.assertEqual(nested["group"]["rules"], [
            {**nested_in, "value": ["Beleg", "Vertrag"]},
            {**nested_not_in, "value": ["Beleg"]},
            contains,
            title,
        ])
        self.assertIn("lower(trim(documents.document_type))", rename_query)
        self.db.commit.assert_called_once()

    def test_new_duplicate_templates_are_rejected_without_changing_the_record(self):
        self.target.naming_template = "{betreff} {jahr}"
        with self.assertRaises(BadRequestError):
            self.service.create_document_type(DocumentTypeCreateRequest(name="Beleg", naming_template="{betreff} {subject}"))
        with self.assertRaises(BadRequestError):
            self.service.update_document_type(self.target.id, DocumentTypeUpdateRequest(
                name="Neu", naming_template="{betreff} {datum} {subject}",
            ))
        self.assertEqual(self.target.name, "Rechnung")
        self.assertEqual(self.target.naming_template, "{betreff} {jahr}")
        self.db.commit.assert_not_called()

    def test_existing_duplicate_templates_allow_metadata_edits_and_explicit_cleanup(self):
        self.target.naming_template = "{betreff}  {subject}"
        self.service.update_document_type(self.target.id, DocumentTypeUpdateRequest(
            area="finance", naming_template="{betreff} {subject}",
        ))
        self.assertEqual(self.target.area, "finance")
        self.service.update_document_type(self.target.id, DocumentTypeUpdateRequest(naming_template="{betreff}"))
        self.assertEqual(self.target.naming_template, "{betreff}")

    def test_delete_rejects_assigned_documents(self):
        self.db.scalar.return_value = 2
        with self.assertRaises(ConflictError):
            self.service.delete_document_type(self.target.id)
        self.db.delete.assert_not_called()
        self.db.commit.assert_not_called()

    def test_sonstiges_cannot_be_deleted_even_without_assigned_documents(self):
        self.db.scalar.return_value = 0
        for name in ("Sonstiges", "SONSTIGES", " Sonstiges "):
            with self.subTest(name=name), self.assertRaisesRegex(ConflictError, "Sonstiges"):
                self.target.name = name
                self.service.delete_document_type(self.target.id)
        self.db.delete.assert_not_called()
        self.db.commit.assert_not_called()

    def test_unlink_clears_document_type_and_preserves_manual_metadata(self):
        document = SimpleNamespace(document_type=" Rechnung ", flags={"manual_metadata_fields": ["recipient"]})
        self.db.scalars.return_value.partitions.return_value = [[document]]
        self.assertEqual(self.service.unlink_documents(self.target.id), 1)
        self.assertIsNone(document.document_type)
        self.assertEqual(document.flags["manual_metadata_fields"], ["document_type", "recipient"])
        stmt = str(self.db.scalars.call_args.args[0])
        self.assertIn("documents.owner_id", stmt)
        self.assertIn("lower(trim(documents.document_type))", stmt)
        self.assertIn("FOR UPDATE", stmt)
        self.db.commit.assert_called_once()


@unittest.skipUnless(_schema_ready(), "Isolated PostgreSQL schema required")
class DocumentTypeAssignmentIntegrationTest(unittest.TestCase):
    def test_assignment_and_rename_are_scoped_to_the_same_owner(self):
        with SessionLocal() as db:
            owner = User(username=f"type-test-{uuid.uuid4().hex}", password_hash="test")
            other = User(username=f"type-test-{uuid.uuid4().hex}", password_hash="test")
            db.add_all([owner, other])
            db.flush()
            owner_ids = [owner.id, other.id]
            try:
                first = Document(owner_id=owner.id, original_filename="first.pdf", document_type=None)
                second = Document(owner_id=owner.id, original_filename="second.pdf", document_type="  ")
                foreign = Document(owner_id=other.id, original_filename="foreign.pdf", document_type="Rechnung")
                trashed = Document(owner_id=owner.id, original_filename="trash.pdf", document_type=" rechnung ", is_deleted=True)
                trash_only = Document(owner_id=owner.id, original_filename="trash-only.pdf", document_type="Altvertrag", is_deleted=True)
                source = DocumentType(owner_id=owner.id, name="Rechnung")
                unused = DocumentType(owner_id=owner.id, name="Altvertrag")
                query = {"version": 1, "group": {"op": "AND", "rules": [
                    {"field": "document_type", "op": "equals", "value": "rechnung"}
                ]}}
                db.add_all([first, second, foreign, trashed, trash_only, source, unused])
                file_ids = {}
                for user, title in ((owner, "Eigene Rechnungen"), (other, "Andere Rechnungen")):
                    file_ids[user.id] = db.execute(text(
                        "INSERT INTO case_files (id, owner_id, title, category, icon, color, rules_enabled, rules_json) "
                        "VALUES (gen_random_uuid(), :owner, :title, 'general', 'mdi-folder-outline', '#5B6E9A', true, "
                        "CAST(:rules AS jsonb)) RETURNING id"
                    ), {"owner": user.id, "title": title, "rules": json.dumps(query)}).scalar_one()
                db.commit()

                def rule_value(user):
                    rules = db.execute(text("SELECT rules_json FROM case_files WHERE id = :id"),
                                       {"id": file_ids[user.id]}).scalar_one()
                    return rules["group"]["rules"][0]["value"]

                payload = DocumentTypeAssignmentRequest(
                    document_ids=[first.id, foreign.id], source_document_type=None, target_id=source.id
                )
                service = DocumentTypeService(db, owner.id)
                with self.assertRaises(ConflictError):
                    service.assign_documents(payload)
                db.rollback()
                self.assertIsNone(first.document_type)
                ids = [first.id, second.id]
                service.assign_documents(payload.model_copy(update={"document_ids": ids}))
                self.assertEqual(first.flags["manual_metadata_fields"], ["document_type"])
                self.assertEqual(second.document_type, "Rechnung")

                service.update_document_type(source.id, DocumentTypeUpdateRequest(name="Zahlungsbeleg"))
                self.assertEqual(first.document_type, "Zahlungsbeleg")
                self.assertEqual(second.document_type, "Zahlungsbeleg")
                self.assertEqual(foreign.document_type, "Rechnung")
                self.assertEqual(rule_value(owner), "Zahlungsbeleg")
                self.assertEqual(rule_value(other), "rechnung")

                with self.assertRaises(ConflictError):
                    service.delete_document_type(source.id)
                db.rollback()
                self.assertEqual(service.unlink_documents(source.id), 3)
                self.assertIsNone(first.document_type)
                self.assertIsNone(second.document_type)
                self.assertIsNone(trashed.document_type)
                self.assertEqual(foreign.document_type, "Rechnung")
                service.delete_document_type(source.id)
                self.assertIsNotNone(db.get(Document, first.id))
                service.delete_document_type(unused.id)
                self.assertIsNone(trash_only.document_type)
                self.assertTrue(trash_only.is_deleted)
            finally:
                db.rollback()
                db.execute(delete(User).where(User.id.in_(owner_ids)))
                db.commit()
