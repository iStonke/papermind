import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db import get_db
from app.models.user import User
from app.schemas.common import CountResponse, ErrorResponse, OkResponse
from app.schemas.document_types import (
    DocumentTypeAssignmentRequest,
    DocumentTypeCreateRequest,
    DocumentTypeListResponse,
    DocumentTypeRead,
    DocumentTypeUpdateRequest,
)
from app.services.document_types import DocumentTypeService
from app.schemas.document_type_areas import DocumentTypeAreaDelete, DocumentTypeAreaList, DocumentTypeAreaName, DocumentTypeAreaRead
from app.services.document_type_areas import DocumentTypeAreaService

router = APIRouter(prefix="/api/document-types", tags=["Document Types"])


@router.get("/areas", response_model=DocumentTypeAreaList)
def list_areas(db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    return DocumentTypeAreaList(items=DocumentTypeAreaService(db, user.id).list_areas())


@router.post("/areas", response_model=DocumentTypeAreaRead, status_code=201)
def create_area(payload: DocumentTypeAreaName, db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    return DocumentTypeAreaService(db, user.id).create_area(payload.name)


@router.patch("/areas/{area_key}", response_model=DocumentTypeAreaRead)
def rename_area(area_key: str, payload: DocumentTypeAreaName, db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    return DocumentTypeAreaService(db, user.id).rename_area(area_key, payload.name)


@router.post("/areas/{area_key}/delete", response_model=OkResponse)
def delete_area(area_key: str, payload: DocumentTypeAreaDelete, db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)):
    DocumentTypeAreaService(db, user.id).delete_area(area_key, payload.replacement_key)
    return OkResponse(ok=True)


@router.get(
    "",
    response_model=DocumentTypeListResponse,
    summary="List document types",
)
def list_document_types(
    include_count: bool = Query(default=False, description="Include usage_count for each document type"),
    db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user),
) -> DocumentTypeListResponse:
    service = DocumentTypeService(db, user.id)
    return DocumentTypeListResponse(items=service.list_document_types(include_count=include_count))


@router.post(
    "",
    response_model=DocumentTypeRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a document type",
    responses={409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def create_document_type(payload: DocumentTypeCreateRequest, db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)) -> DocumentTypeRead:
    service = DocumentTypeService(db, user.id)
    return DocumentTypeRead.model_validate(service.create_document_type(payload), from_attributes=True)


@router.post(
    "/assign",
    response_model=OkResponse,
    summary="Assign documents from a single source group to an active document type",
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def assign_document_type(
    payload: DocumentTypeAssignmentRequest,
    db: Session = Depends(get_db, scope="function"),
    user: User = Depends(get_current_user),
) -> OkResponse:
    DocumentTypeService(db, user.id).assign_documents(payload)
    return OkResponse(ok=True)


@router.patch(
    "/{document_type_id}",
    response_model=DocumentTypeRead,
    summary="Rename a document type",
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def update_document_type(
    document_type_id: uuid.UUID, payload: DocumentTypeUpdateRequest, db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)
) -> DocumentTypeRead:
    service = DocumentTypeService(db, user.id)
    return DocumentTypeRead.model_validate(service.update_document_type(document_type_id, payload), from_attributes=True)


@router.delete(
    "/{document_type_id}",
    response_model=OkResponse,
    summary="Delete a document type",
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)
def delete_document_type(document_type_id: uuid.UUID, db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)) -> OkResponse:
    service = DocumentTypeService(db, user.id)
    service.delete_document_type(document_type_id)
    return OkResponse(ok=True)


@router.post(
    "/{document_type_id}/unlink-documents",
    response_model=CountResponse,
    summary="Remove document assignments from a document type",
    responses={404: {"model": ErrorResponse}},
)
def unlink_document_type_documents(
    document_type_id: uuid.UUID, db: Session = Depends(get_db, scope="function"), user: User = Depends(get_current_user)
) -> CountResponse:
    count = DocumentTypeService(db, user.id).unlink_documents(document_type_id)
    return CountResponse(count=count)
