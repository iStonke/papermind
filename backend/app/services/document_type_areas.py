import uuid

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import BadRequestError, ConflictError, NotFoundError
from app.models.document_type import DocumentType
from app.models.document_type_area import DocumentTypeArea
from app.models.user import User
from app.schemas.document_type_areas import DocumentTypeAreaRead


class DocumentTypeAreaService:
    def __init__(self, db: Session, owner_id: uuid.UUID):
        self.db = db
        self.owner_id = owner_id

    def lock_owner(self):
        # One ordering for area deletion and type reassignment prevents races
        # with a type being created or moved into the area being deleted.
        if self.db.scalar(select(User.id).where(User.id == self.owner_id).with_for_update()) is None:
            raise NotFoundError("Benutzer nicht gefunden.")

    def list_areas(self):
        rows = self.db.execute(
            select(DocumentTypeArea, func.count(DocumentType.id))
            .outerjoin(DocumentType, (DocumentType.owner_id == self.owner_id) & (DocumentType.area == DocumentTypeArea.key))
            .where(DocumentTypeArea.owner_id == self.owner_id)
            .group_by(DocumentTypeArea.owner_id, DocumentTypeArea.key)
            .order_by(DocumentTypeArea.sort_order, func.lower(DocumentTypeArea.name), DocumentTypeArea.key)
        ).all()
        return [DocumentTypeAreaRead.model_validate(area).model_copy(update={"usage_count": count}) for area, count in rows]

    def get_area(self, key):
        area = self.db.get(DocumentTypeArea, (self.owner_id, key))
        if area is None:
            raise NotFoundError("Bereich nicht gefunden.")
        return area

    def resolve_assignment(self, key=None):
        self.lock_owner()
        if key is None:
            areas = self.db.scalars(select(DocumentTypeArea).where(DocumentTypeArea.owner_id == self.owner_id)
                .order_by(DocumentTypeArea.sort_order, DocumentTypeArea.key)).all()
            area = next((area for area in areas if area.key == "other"), areas[0] if areas else None)
            if area is None:
                raise BadRequestError("Bitte zuerst einen Bereich anlegen.")
            return area.key
        self.get_area(key)
        return key

    def _check_name(self, name, exclude=None):
        query = select(DocumentTypeArea.key).where(DocumentTypeArea.owner_id == self.owner_id, func.lower(DocumentTypeArea.name) == name.lower())
        if exclude is not None:
            query = query.where(DocumentTypeArea.key != exclude)
        if self.db.scalar(query) is not None:
            raise ConflictError("Ein Bereich mit diesem Namen existiert bereits.")

    def _commit(self):
        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError("Der Bereich wurde zwischenzeitlich geändert. Bitte neu laden.") from exc

    def create_area(self, name):
        self.lock_owner()
        self._check_name(name)
        last = self.db.scalar(select(func.max(DocumentTypeArea.sort_order)).where(DocumentTypeArea.owner_id == self.owner_id))
        area = DocumentTypeArea(owner_id=self.owner_id, key=f"area_{uuid.uuid4().hex}", name=name, sort_order=(last if last is not None else -1) + 1)
        self.db.add(area)
        self._commit()
        return area

    def rename_area(self, key, name):
        self.lock_owner()
        area = self.get_area(key)
        self._check_name(name, exclude=key)
        area.name = name
        self._commit()
        usage = self.db.scalar(select(func.count()).select_from(DocumentType).where(DocumentType.owner_id == self.owner_id, DocumentType.area == key))
        return DocumentTypeAreaRead.model_validate(area).model_copy(update={"usage_count": usage})

    def delete_area(self, key, replacement_key=None):
        self.lock_owner()
        area = self.get_area(key)
        count = self.db.scalar(select(func.count()).select_from(DocumentTypeArea).where(DocumentTypeArea.owner_id == self.owner_id))
        if count <= 1:
            raise ConflictError("Mindestens ein Bereich muss erhalten bleiben.")
        if replacement_key == key:
            raise BadRequestError("Bitte einen anderen Zielbereich auswählen.")
        if replacement_key is not None:
            self.get_area(replacement_key)
        usage = self.db.scalar(select(func.count()).select_from(DocumentType).where(DocumentType.owner_id == self.owner_id, DocumentType.area == key))
        if usage and replacement_key is None:
            raise ConflictError("Bitte einen Zielbereich für die zugeordneten Dokumenttypen auswählen.")
        if replacement_key is not None:
            self.db.execute(update(DocumentType).where(DocumentType.owner_id == self.owner_id, DocumentType.area == key).values(area=replacement_key))
        self.db.delete(area)
        self._commit()
