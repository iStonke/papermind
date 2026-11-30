import unittest
import uuid
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from pydantic import ValidationError

from app.schemas.document_types import DocumentTypeCreateRequest, DocumentTypeUpdateRequest
from app.schemas.document_type_areas import DocumentTypeAreaName
from app.core.errors import BadRequestError, ConflictError, NotFoundError
from app.db.session import AppSessionLocal, SessionLocal
from app.models.document_type import DocumentType
from app.models.document_type_area import DocumentTypeArea
from app.models.user import User
from app.services.document_type_areas import DocumentTypeAreaService
from app.services.document_types import DocumentTypeService
from app.core.deps import get_current_user
from app.core.errors import install_exception_handlers
from app.db import get_db
from app.routers.document_types import router
from sqlalchemy import delete, select, text

def _areas_ready():
    try:
        with SessionLocal() as db:
            return db.scalar(text("SELECT to_regclass('public.document_type_areas')")) is not None
    except Exception:
        return False


class DocumentTypeAreaSchemaTests(unittest.TestCase):
    def test_inactive_document_types_are_rejected(self) -> None:
        for schema in (DocumentTypeCreateRequest, DocumentTypeUpdateRequest):
            with self.subTest(schema=schema.__name__):
                with self.assertRaises(ValidationError):
                    schema(name="Bank", is_active=False)

    def test_active_document_types_remain_compatible(self) -> None:
        self.assertTrue(DocumentTypeCreateRequest(name="Bank").is_active)
        self.assertTrue(DocumentTypeUpdateRequest(is_active=True).is_active)

    def test_create_accepts_supported_area(self) -> None:
        payload = DocumentTypeCreateRequest(name="Rechnung", area="finance")
        self.assertEqual(payload.area, "finance")

    def test_update_requires_a_real_area(self) -> None:
        with self.assertRaises(ValidationError):
            DocumentTypeUpdateRequest.model_validate({"area": None})
        self.assertNotIn("area", DocumentTypeUpdateRequest(name="Bank").model_fields_set)

    def test_custom_keys_and_names_are_normalized(self) -> None:
        self.assertEqual(DocumentTypeUpdateRequest(area="area_custom").area, "area_custom")
        self.assertEqual(DocumentTypeAreaName(name="  Haus   & Garten  ").name, "Haus & Garten")
        for invalid in (" ", "Ohne Bereich", "A", "A" * 61):
            with self.subTest(name=invalid), self.assertRaises(ValidationError):
                DocumentTypeAreaName(name=invalid)


@unittest.skipUnless(_areas_ready(), "Migrated PostgreSQL schema required")
class DocumentTypeAreaIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.db = SessionLocal()
        first = User(username=f"area-test-{uuid.uuid4().hex}", password_hash="test")
        second = User(username=f"area-test-{uuid.uuid4().hex}", password_hash="test")
        self.db.add_all([first, second])
        self.db.commit()
        self.owners = [first.id, second.id]
        self.service = DocumentTypeAreaService(self.db, first.id)
        self.other = DocumentTypeAreaService(self.db, second.id)

    def tearDown(self):
        self.db.rollback()
        self.db.execute(delete(User).where(User.id.in_(self.owners)))
        self.db.commit()
        self.db.close()

    def test_defaults_custom_areas_and_rename_preserve_assignment(self):
        self.assertEqual(len(self.service.list_areas()), 8)
        area = self.service.create_area("Haus & Garten")
        item = DocumentTypeService(self.db, self.owners[0]).create_document_type(DocumentTypeCreateRequest(name="Hausbeleg", area=area.key))
        self.service.rename_area(area.key, "Wohnen")
        self.db.refresh(item)
        self.assertEqual(item.area, area.key)
        self.assertEqual(next(row for row in self.service.list_areas() if row.key == area.key).usage_count, 1)
        with self.assertRaises(ConflictError):
            self.service.create_area("wohnen")
        with self.assertRaises(NotFoundError):
            self.other.rename_area(area.key, "Fremd")
        with self.assertRaises(NotFoundError):
            DocumentTypeService(self.db, self.owners[1]).update_document_type(item.id, DocumentTypeUpdateRequest(area=area.key))

    def test_deletion_requires_a_target_and_only_moves_the_owners_types(self):
        own = DocumentTypeService(self.db, self.owners[0]).create_document_type(DocumentTypeCreateRequest(name="Eigen", area="finance"))
        foreign = DocumentTypeService(self.db, self.owners[1]).create_document_type(DocumentTypeCreateRequest(name="Fremd", area="finance"))
        with self.assertRaises(ConflictError):
            self.service.delete_area("finance")
        with self.assertRaises(BadRequestError):
            self.service.delete_area("finance", "finance")
        self.service.delete_area("finance", "other")
        self.db.refresh(own)
        self.db.refresh(foreign)
        self.assertEqual(own.area, "other")
        self.assertEqual(foreign.area, "finance")
        with self.assertRaises(NotFoundError):
            DocumentTypeService(self.db, self.owners[0]).update_document_type(own.id, DocumentTypeUpdateRequest(area="finance"))
        self.service.delete_area("other", "health")
        new = DocumentTypeService(self.db, self.owners[0]).create_document_type(DocumentTypeCreateRequest(name="Neu"))
        self.assertIn(new.area, [row.key for row in self.service.list_areas()])
        for area in list(self.service.list_areas()):
            if area.key != "health":
                self.service.delete_area(area.key, "health")
        with self.assertRaises(ConflictError):
            self.service.delete_area("health")

    def test_database_isolates_areas_between_accounts(self):
        custom = self.other.create_area("Privater Bereich")
        with AppSessionLocal() as db:
            db.info["owner_id"] = self.owners[0]
            privileged = db.scalar(text("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user"))
            if privileged:
                self.skipTest("App database role must enforce RLS")
            keys = db.scalars(select(DocumentTypeArea.key)).all()
            self.assertNotIn(custom.key, keys)
            self.assertEqual(len(keys), 8)

    def test_area_routes_validate_and_serialize_crud(self):
        app = FastAPI()
        app.include_router(router)
        install_exception_handlers(app)
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=self.owners[0])
        app.dependency_overrides[get_db] = lambda: self.db
        with TestClient(app) as client:
            self.assertEqual(len(client.get('/api/document-types/areas').json()['items']), 8)
            created = client.post('/api/document-types/areas', json={'name': 'Eigener Bereich'})
            self.assertEqual(created.status_code, 201)
            key = created.json()['key']
            renamed = client.patch(f'/api/document-types/areas/{key}', json={'name': 'Mein Bereich'})
            self.assertEqual(renamed.status_code, 200)
            self.assertEqual(renamed.json()['name'], 'Mein Bereich')
            self.assertEqual(client.post('/api/document-types/areas', json={'name': 'mein bereich'}).status_code, 409)
            self.assertEqual(client.post('/api/document-types/areas', json={'name': 'Ohne Bereich'}).status_code, 422)
            self.assertEqual(client.post(f'/api/document-types/areas/{key}/delete', json={}).status_code, 200)
            self.assertEqual(client.patch(f'/api/document-types/areas/{key}', json={'name': 'Gelöscht'}).status_code, 404)


if __name__ == "__main__":
    unittest.main()
