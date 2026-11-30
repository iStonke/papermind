import uuid

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class DocumentTypeArea(Base):
    __tablename__ = "document_type_areas"
    __table_args__ = (
        Index("uq_document_type_areas_owner_name", "owner_id", text("lower(name)"), unique=True),
        CheckConstraint("length(trim(name)) BETWEEN 2 AND 60", name="ck_document_type_areas_name"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    key: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
