import json
import logging
import uuid

from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, load_only, noload

from app.core.errors import BadRequestError, ConflictError, NotFoundError
from app.models.document import Document
from app.models.document_type import DocumentType
from app.models.smart_folder import SmartFolder
from app.schemas.document_types import (
    DocumentTypeAssignmentRequest,
    DocumentTypeCreateRequest,
    DocumentTypeRead,
    DocumentTypeUpdateRequest,
)
from app.services.document_knowledge import mark_manual_metadata
from app.services.document_type_areas import DocumentTypeAreaService
from app.services.naming_templates import duplicate_filename_fields
from app.services.utils import is_unique_violation, validate_vocab_name

logger = logging.getLogger("papermind.document_types")


def _validate_naming_template(template: str | None) -> None:
    duplicates = duplicate_filename_fields(template)
    if duplicates:
        raise BadRequestError("Die Dateinamen-Vorlage enthält doppelte Bausteine.", details={"fields": duplicates})


def _replace_folder_type(node, old_key: str, new_name: str):
    if isinstance(node, list):
        return [_replace_folder_type(item, old_key, new_name) for item in node]
    if not isinstance(node, dict):
        return node
    if node.get("field") in {"document_type", "category"}:
        value = node.get("value")
        op = node.get("op")
        if op == "equals" and isinstance(value, str) and value.lower() == old_key:
            return {**node, "value": new_name}
        if op in {"in", "not_in"} and isinstance(value, list) and all(isinstance(item, str) for item in value):
            if any(item.lower() == old_key for item in value):
                new_key = new_name.lower()
                values = (new_name if item.lower() in {old_key, new_key} else item for item in value)
                return {**node, "value": list({item.lower(): item for item in values}.values())}
        return node
    return {key: _replace_folder_type(value, old_key, new_name) for key, value in node.items()}


def load_active_document_type_vocab(
    db: Session, owner_id: uuid.UUID | None = None, limit: int = 120
) -> list[tuple[str, str | None]]:
    """Aktive Dokumenttypen als ``(name, prompt_hint)``-Paare laden.

    Best effort: schlägt der DB-Zugriff fehl, wird eine leere Liste geliefert,
    damit Klassifizierung und Vorschau weiterhin auf ihre Fallbacks zurückfallen
    können, statt zu scheitern. ``owner_id`` scopet das Vokabular auf einen Benutzer.
    """
    try:
        stmt = (
            select(DocumentType.name, DocumentType.prompt_hint)
            .where(DocumentType.is_active.is_(True))
            .order_by(DocumentType.sort_order.asc(), func.lower(DocumentType.name).asc())
            .limit(limit)
        )
        if owner_id is not None:
            stmt = stmt.where(DocumentType.owner_id == owner_id)
        rows = db.execute(stmt).all()
    except Exception as exc:  # noqa: BLE001 - vocab loading darf nie der Blocker sein
        logger.warning("could not load active document type vocab: %s", exc)
        return []
    vocab: list[tuple[str, str | None]] = []
    for name, hint in rows:
        clean_name = str(name or "").strip()
        if not clean_name:
            continue
        clean_hint = " ".join(str(hint or "").split()).strip() or None
        vocab.append((clean_name, clean_hint))
    return vocab


def document_type_names(vocab: list[tuple[str, str | None]]) -> list[str]:
    return [name for name, _ in vocab]


def document_type_hint_map(vocab: list[tuple[str, str | None]]) -> dict[str, str]:
    return {name: hint for name, hint in vocab if hint}


class DocumentTypeService:
    def __init__(self, db: Session, owner_id: uuid.UUID | None = None):
        self.db = db
        self.owner_id = owner_id

    def list_document_types(self, include_count: bool) -> list[DocumentTypeRead]:
        if include_count:
            doc_join = (func.lower(func.trim(Document.document_type)) == func.lower(DocumentType.name)) & (Document.is_deleted.is_(False))
            if self.owner_id is not None:
                doc_join = doc_join & (Document.owner_id == self.owner_id)
            stmt = (
                select(DocumentType, func.count(Document.id).label("usage_count"))
                .outerjoin(Document, doc_join)
                .group_by(DocumentType.id)
                .order_by(DocumentType.is_active.desc(), DocumentType.sort_order.asc(), func.lower(DocumentType.name).asc())
            )
            if self.owner_id is not None:
                stmt = stmt.where(DocumentType.owner_id == self.owner_id)
            rows = self.db.execute(stmt).all()
            return [
                DocumentTypeRead.model_validate(document_type, from_attributes=True).model_copy(
                    update={"usage_count": usage_count}
                )
                for document_type, usage_count in rows
            ]

        stmt = select(DocumentType).order_by(DocumentType.is_active.desc(), DocumentType.sort_order.asc(), func.lower(DocumentType.name).asc())
        if self.owner_id is not None:
            stmt = stmt.where(DocumentType.owner_id == self.owner_id)
        document_types = self.db.execute(stmt).scalars().all()
        return [DocumentTypeRead.model_validate(document_type, from_attributes=True) for document_type in document_types]

    def _find_case_insensitive_name_conflict(
        self,
        document_type_name: str,
        *,
        exclude_document_type_id: uuid.UUID | None = None,
    ) -> DocumentType | None:
        stmt = select(DocumentType).where(func.lower(DocumentType.name) == document_type_name.lower())
        if self.owner_id is not None:
            stmt = stmt.where(DocumentType.owner_id == self.owner_id)
        if exclude_document_type_id is not None:
            stmt = stmt.where(DocumentType.id != exclude_document_type_id)
        return self.db.execute(stmt).scalar_one_or_none()

    def create_document_type(self, payload: DocumentTypeCreateRequest) -> DocumentType:
        try:
            document_type_name = validate_vocab_name(payload.name, label="Document type name")
        except ValueError as exc:
            raise BadRequestError(str(exc)) from exc

        existing = self._find_case_insensitive_name_conflict(document_type_name)
        if existing is not None:
            return existing

        _validate_naming_template(payload.naming_template)
        assigned_area = DocumentTypeAreaService(self.db, self.owner_id).resolve_assignment(payload.area)
        document_type = DocumentType(
            owner_id=self.owner_id,
            name=document_type_name,
            naming_template=payload.naming_template,
            prompt_hint=payload.prompt_hint,
            area=assigned_area,
            is_active=payload.is_active,
            sort_order=payload.sort_order,
        )
        self.db.add(document_type)

        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            if is_unique_violation(exc):
                existing = self._find_case_insensitive_name_conflict(document_type_name)
                if existing is not None:
                    return existing
                raise ConflictError("Document type name already exists", details={"name": document_type_name}) from exc
            raise

        self.db.refresh(document_type)
        logger.info("document type created id=%s", document_type.id)
        return document_type

    def get_document_type_or_404(self, document_type_id: uuid.UUID, *, lock: bool = False) -> DocumentType:
        document_type = self.db.get(DocumentType, document_type_id, with_for_update=lock)
        if document_type is None or (
            self.owner_id is not None and document_type.owner_id != self.owner_id
        ):
            raise NotFoundError("Document type not found", details={"document_type_id": str(document_type_id)})
        return document_type

    @staticmethod
    def _matching_documents(document_type: DocumentType):
        return (
            Document.owner_id == document_type.owner_id,
            func.lower(func.trim(Document.document_type)) == document_type.name.lower(),
        )

    def assign_documents(self, payload: DocumentTypeAssignmentRequest) -> None:
        target = self.get_document_type_or_404(payload.target_id, lock=True)
        if not target.is_active:
            raise ConflictError("Der Zieldokumenttyp ist inaktiv.")
        source_name = (payload.source_document_type or "").strip()
        if source_name and self._find_case_insensitive_name_conflict(
            source_name, exclude_document_type_id=target.id
        ) is not None:
            raise ConflictError("Der bisherige Typname ist inzwischen wieder im Verzeichnis.")

        ids = set(payload.document_ids)
        # Lock every selected row before checking the source so a stale
        # selection cannot leave a partly assigned batch.
        stmt = (
            select(Document)
            .where(Document.id.in_(ids), Document.owner_id == target.owner_id, Document.is_deleted.is_(False))
            .options(load_only(Document.id, Document.document_type, Document.flags), noload("*"))
            .order_by(Document.id)
            .with_for_update()
        )
        documents = self.db.execute(stmt).scalars().all()
        if len(documents) != len(ids):
            raise ConflictError("Mindestens ein ausgewähltes Dokument ist nicht mehr verfügbar.")

        source = source_name.lower()
        target_name = target.name.strip().lower()
        # A retry after a lost response can include rows already assigned.
        if any((document.document_type or "").strip().lower() not in {source, target_name} for document in documents):
            raise ConflictError("Mindestens ein Dokument hat inzwischen einen anderen Dokumenttyp.")

        for document in documents:
            document.document_type = target.name
            mark_manual_metadata(document, {"document_type"})
        self.db.commit()

    def update_document_type(self, document_type_id: uuid.UUID, payload: DocumentTypeUpdateRequest) -> DocumentType:
        if "area" in payload.model_fields_set:
            DocumentTypeAreaService(self.db, self.owner_id).resolve_assignment(payload.area)
        document_type = self.get_document_type_or_404(document_type_id, lock=True)
        old_name = document_type.name
        if "naming_template" in payload.model_fields_set:
            saved_template = " ".join((document_type.naming_template or "").split())
            if (payload.naming_template or "") != saved_template:
                _validate_naming_template(payload.naming_template)
        document_type_name = payload.name
        if document_type_name is not None:
            try:
                document_type_name = validate_vocab_name(document_type_name, label="Document type name")
            except ValueError as exc:
                raise BadRequestError(str(exc)) from exc

            if self._find_case_insensitive_name_conflict(
                document_type_name,
                exclude_document_type_id=document_type_id,
            ) is not None:
                raise ConflictError("Document type name already exists", details={"name": document_type_name})

            document_type.name = document_type_name

        fields_set = payload.model_fields_set
        if "naming_template" in fields_set:
            document_type.naming_template = payload.naming_template
        if "prompt_hint" in fields_set:
            document_type.prompt_hint = payload.prompt_hint
        if "area" in fields_set:
            document_type.area = payload.area
        if payload.is_active is not None:
            document_type.is_active = payload.is_active
        if payload.sort_order is not None:
            document_type.sort_order = payload.sort_order

        try:
            if document_type_name is not None and old_name != document_type_name:
                rename_stmt = update(Document).where(
                    Document.owner_id == document_type.owner_id,
                    func.lower(func.trim(Document.document_type)) == old_name.lower(),
                )
                self.db.execute(rename_stmt.values(document_type=document_type_name))
                self._rename_folder_filters(document_type.owner_id, old_name, document_type_name)
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            if is_unique_violation(exc):
                raise ConflictError("Document type name already exists", details={"name": document_type_name}) from exc
            raise

        self.db.refresh(document_type)
        logger.info("document type renamed id=%s old_name=%s new_name=%s", document_type.id, old_name, document_type.name)
        return document_type

    def _rename_folder_filters(self, owner_id: uuid.UUID, old_name: str, new_name: str) -> None:
        folders = self.db.scalars(
            select(SmartFolder).where(SmartFolder.owner_id == owner_id).order_by(SmartFolder.id).with_for_update()
        )
        for folder in folders:
            query = _replace_folder_type(folder.query_json, old_name.lower(), new_name)
            if query != folder.query_json:
                folder.query_json = query
        # Dossierregeln verwenden dasselbe Format und folgen der Umbenennung ebenso.
        rows = self.db.execute(text(
            "SELECT id, rules_json FROM case_files WHERE owner_id = :owner AND rules_json IS NOT NULL "
            "ORDER BY id FOR UPDATE"
        ), {"owner": owner_id}).all()
        for file_id, rules in rows:
            updated = _replace_folder_type(rules, old_name.lower(), new_name)
            if updated != rules:
                self.db.execute(text(
                    "UPDATE case_files SET rules_json = CAST(:rules AS jsonb) WHERE id = :id AND owner_id = :owner"
                ), {"rules": json.dumps(updated), "id": file_id, "owner": owner_id})

    def delete_document_type(self, document_type_id: uuid.UUID) -> None:
        document_type = self.get_document_type_or_404(document_type_id, lock=True)
        if document_type.name.strip().casefold() == "sonstiges":
            raise ConflictError('Der Dokumenttyp „Sonstiges“ kann nicht gelöscht werden.')
        usage_count = self.db.scalar(select(func.count(Document.id)).where(
            *self._matching_documents(document_type), Document.is_deleted.is_(False),
        ))
        if usage_count:
            raise ConflictError(
                "Der Dokumenttyp kann nicht gelöscht werden, solange Dokumente zugeordnet sind.",
                details={"document_type_id": str(document_type_id), "usage_count": usage_count},
            )
        self._clear_document_types(*self._matching_documents(document_type), Document.is_deleted.is_(True))
        self.db.delete(document_type)
        self.db.commit()
        logger.info("document type deleted id=%s", document_type_id)

    def unlink_documents(self, document_type_id: uuid.UUID) -> int:
        document_type = self.get_document_type_or_404(document_type_id, lock=True)
        count = self._clear_document_types(*self._matching_documents(document_type))
        self.db.commit()
        return count

    def _clear_document_types(self, *conditions) -> int:
        stmt = (
            select(Document).where(*conditions)
            .options(load_only(Document.id, Document.document_type, Document.flags), noload("*"))
            .order_by(Document.id).with_for_update()
        )
        count = 0
        for documents in self.db.scalars(stmt.execution_options(yield_per=500)).partitions():
            for document in documents:
                document.document_type = None
                mark_manual_metadata(document, {"document_type"})
            self.db.flush()
            count += len(documents)
        return count
