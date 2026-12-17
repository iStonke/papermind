import logging
import uuid

from sqlalchemy import and_, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import BadRequestError, ConflictError, NotFoundError
from app.models.document import Document
from app.models.smart_folder import SmartFolder
from app.schemas.documents import DocumentListResponse, DocumentSearchScope, DocumentSummary
from app.schemas.smart_folders import (
    SmartFolderCreateRequest,
    SmartFolderPreviewResponse,
    SmartFolderSort,
    SmartFolderUpdateRequest,
)
from app.services.document_search import (
    build_scoped_search_filter,
    build_ts_query_expr,
    normalize_search_query,
)
from app.services.documents import DocumentService
from app.services.smart_folder_query import SmartFolderQueryCompiler, build_smart_folder_sort, validate_smart_folder_query
from app.services.utils import is_unique_violation, normalize_name

settings = get_settings()

logger = logging.getLogger("papermind.smart_folders")


class SmartFolderService:
    def __init__(self, db: Session, owner_id: uuid.UUID | None = None):
        self.db = db
        self.owner_id = owner_id
        self.compiler = SmartFolderQueryCompiler()

    def _scope_documents(self, stmt):
        """Beschränkt eine Document-Query auf den aktuellen Owner."""
        if self.owner_id is not None:
            return stmt.where(Document.owner_id == self.owner_id)
        return stmt

    def list_smart_folders(self) -> list[SmartFolder]:
        stmt = (
            select(SmartFolder)
            .where(SmartFolder.retired_at.is_(None))
            .order_by(SmartFolder.is_pinned.desc(), func.lower(SmartFolder.name).asc(), SmartFolder.created_at.asc())
        )
        if self.owner_id is not None:
            stmt = stmt.where(SmartFolder.owner_id == self.owner_id)
        return self.db.execute(stmt).scalars().all()

    def get_smart_folder_or_404(self, smart_folder_id: uuid.UUID) -> SmartFolder:
        folder = self.db.get(SmartFolder, smart_folder_id)
        # In Dossiers übernommene und ausgeblendete Ordner gelten als nicht mehr vorhanden.
        if folder is None or folder.retired_at is not None or (
            self.owner_id is not None and folder.owner_id != self.owner_id
        ):
            raise NotFoundError("Smart folder not found", details={"smart_folder_id": str(smart_folder_id)})
        return folder

    def create_smart_folder(self, payload: SmartFolderCreateRequest) -> SmartFolder:
        folder_name = normalize_name(payload.name)
        if not folder_name:
            raise BadRequestError("Smart folder name must not be empty")

        normalized_query = validate_smart_folder_query(payload.query_json)
        folder = SmartFolder(
            owner_id=self.owner_id,
            name=folder_name,
            is_pinned=bool(payload.is_pinned),
            query_json=normalized_query,
        )
        self.db.add(folder)
        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            if is_unique_violation(exc):
                raise ConflictError("Smart folder name already exists", details={"name": folder_name}) from exc
            raise

        self.db.refresh(folder)
        logger.info("smart folder created id=%s name=%s", folder.id, folder.name)
        return folder

    def update_smart_folder(self, smart_folder_id: uuid.UUID, payload: SmartFolderUpdateRequest) -> SmartFolder:
        folder = self.get_smart_folder_or_404(smart_folder_id)
        old_name = folder.name

        if payload.name is not None:
            folder_name = normalize_name(payload.name)
            if not folder_name:
                raise BadRequestError("Smart folder name must not be empty")
            folder.name = folder_name

        if payload.is_pinned is not None:
            folder.is_pinned = bool(payload.is_pinned)

        if payload.query_json is not None:
            folder.query_json = validate_smart_folder_query(payload.query_json)

        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            if is_unique_violation(exc):
                raise ConflictError("Smart folder name already exists", details={"name": folder.name}) from exc
            raise

        self.db.refresh(folder)
        logger.info("smart folder updated id=%s old_name=%s new_name=%s", folder.id, old_name, folder.name)
        return folder

    def delete_smart_folder(self, smart_folder_id: uuid.UUID) -> None:
        folder = self.get_smart_folder_or_404(smart_folder_id)
        self.db.delete(folder)
        self.db.commit()
        logger.info("smart folder deleted id=%s", smart_folder_id)

    def preview_documents(
        self,
        query_json: dict,
        *,
        count_only: bool = False,
        limit: int = 5,
        offset: int = 0,
        sort: SmartFolderSort = SmartFolderSort.created_desc,
    ) -> SmartFolderPreviewResponse:
        filter_expr = self.compiler.compile(query_json)
        if count_only:
            inner = self._scope_documents(select(Document.id).where(filter_expr))
            total_stmt = select(func.count()).select_from(inner.subquery())
            return SmartFolderPreviewResponse(total=int(self.db.scalar(total_stmt) or 0))

        list_response = self._list_documents(filter_expr, limit=limit, offset=offset, sort=sort)
        return SmartFolderPreviewResponse(
            total=list_response.total,
            items=list_response.items,
            limit=list_response.limit,
            offset=list_response.offset,
        )

    def list_folder_documents(
        self,
        smart_folder_id: uuid.UUID,
        *,
        limit: int = 20,
        offset: int = 0,
        sort: SmartFolderSort = SmartFolderSort.created_desc,
        include_total: bool = True,
        q: str | None = None,
        search_scope: DocumentSearchScope = DocumentSearchScope.all,
        correspondent_id: uuid.UUID | None = None,
        correspondent_members: bool = False,
        without_correspondent: bool = False,
        include_correspondent_groups: bool = False,
        document_type: str | None = None,
        without_document_type: bool = False,
        include_document_type_groups: bool = False,
    ) -> DocumentListResponse:
        folder = self.get_smart_folder_or_404(smart_folder_id)
        filter_expr = self.compiler.compile(folder.query_json)
        if correspondent_id is not None:
            filter_expr = and_(
                filter_expr,
                DocumentService(self.db, self.owner_id).query.correspondent_rollup_condition(correspondent_id)
                if correspondent_members
                else Document.correspondent_id == correspondent_id,
            )
        if without_correspondent:
            filter_expr = and_(filter_expr, Document.correspondent_id.is_(None))
        if document_type is not None:
            filter_expr = and_(filter_expr, func.lower(func.trim(Document.document_type)) == document_type.strip().lower())
        if without_document_type:
            filter_expr = and_(filter_expr, func.coalesce(func.trim(Document.document_type), "") == "")

        # Freitextsuche innerhalb des Ordners: dieselbe Logik wie die
        # Dokumentliste (FTS für „alles", sonst gezielter Feldfilter) mit dem
        # Ordnerausdruck UND-verknüpfen.
        normalized_q = normalize_search_query(q, max_length=settings.search_query_max_length)
        if normalized_q:
            if search_scope == DocumentSearchScope.all:
                ts_query_expr = build_ts_query_expr(normalized_q, settings.fts_regconfig)
                filter_expr = and_(filter_expr, Document.search_vector.op("@@")(ts_query_expr))
            else:
                scoped_filter = build_scoped_search_filter(normalized_q, search_scope)
                if scoped_filter is not None:
                    filter_expr = and_(filter_expr, scoped_filter)

        return self._list_documents(
            filter_expr,
            limit=limit,
            offset=offset,
            sort=sort,
            include_total=include_total,
            include_correspondent_groups=include_correspondent_groups,
            include_document_type_groups=include_document_type_groups,
        )

    def count_documents_for_query(self, query_json: dict) -> int:
        filter_expr = self.compiler.compile(query_json)
        inner = self._scope_documents(select(Document.id).where(filter_expr))
        stmt = select(func.count()).select_from(inner.subquery())
        return int(self.db.scalar(stmt) or 0)

    def _list_documents(
        self,
        filter_expr,
        *,
        limit: int,
        offset: int,
        sort: SmartFolderSort,
        include_total: bool = True,
        include_correspondent_groups: bool = False,
        include_document_type_groups: bool = False,
    ) -> DocumentListResponse:
        order_exprs = build_smart_folder_sort(sort)

        filtered_stmt = self._scope_documents(select(Document).where(filter_expr))
        query = DocumentService(self.db, self.owner_id).query
        groups = query.correspondent_groups(filtered_stmt) if include_correspondent_groups else None
        type_groups = query.document_type_groups(filtered_stmt) if include_document_type_groups else None
        total = None
        if include_total:
            total_source = filtered_stmt.with_only_columns(Document.id).order_by(None).subquery()
            total_stmt = select(func.count()).select_from(total_source)
            total = int(self.db.scalar(total_stmt) or 0)

        items_stmt = (
            filtered_stmt.options(*DocumentService._summary_load_options())
            .order_by(*order_exprs)
            .limit(limit)
            .offset(offset)
        )
        rows = self.db.execute(items_stmt).scalars().unique().all()
        items = [DocumentSummary.model_validate(item, from_attributes=True) for item in rows]
        for item, raw in zip(items, rows):
            item.is_duplicate = raw.duplicate_of_doc_id is not None
        query._attach_summary_correspondents(items)

        return DocumentListResponse(items=items, total=total, limit=limit, offset=offset,
                                    correspondent_groups=groups, document_type_groups=type_groups)
