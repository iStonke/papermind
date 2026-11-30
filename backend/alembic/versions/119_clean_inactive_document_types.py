"""Remove unused inactive document types and activate referenced ones.

Revision ID: 119_clean_inactive_types
Revises: 118_correspondent_person_names
"""

import sqlalchemy as sa
from alembic import op

revision = "119_clean_inactive_types"
down_revision = "118_correspondent_person_names"
branch_labels = None
depends_on = None


def _referenced_types(node):
    """Names used by structured smart-folder filters, including exclusions."""
    if isinstance(node, list):
        for item in node:
            yield from _referenced_types(item)
    elif isinstance(node, dict):
        if node.get("field") in {"document_type", "category"}:
            value = node.get("value")
            values = value if isinstance(value, list) else [value]
            for name in values:
                if isinstance(name, str):
                    yield name.strip().lower()
        for value in node.values():
            yield from _referenced_types(value)


def upgrade():
    bind = op.get_bind()
    # Prevent writes between reference checks and cleanup, including imports.
    bind.execute(sa.text("LOCK TABLE document_types, documents, smart_folders IN SHARE ROW EXCLUSIVE MODE"))
    references = set()
    for owner_id, query in bind.execute(sa.text("SELECT owner_id, query_json FROM smart_folders")):
        references.update((owner_id, name) for name in _referenced_types(query))
    references.update(bind.execute(sa.text(
        "SELECT DISTINCT owner_id, lower(trim(document_type)) FROM documents "
        "WHERE document_type IS NOT NULL"
    )).tuples())
    inactive = bind.execute(sa.text(
        "SELECT id, owner_id, name FROM document_types WHERE is_active = false"
    )).all()
    for type_id, owner_id, name in inactive:
        if (owner_id, name.strip().lower()) in references:
            bind.execute(sa.text("UPDATE document_types SET is_active = true WHERE id = :id"), {"id": type_id})
        else:
            bind.execute(sa.text("DELETE FROM document_types WHERE id = :id"), {"id": type_id})
    op.create_check_constraint("ck_document_types_active", "document_types", "is_active = true")


def downgrade():
    # Deleted unused entries are intentionally not recreated.
    op.drop_constraint("ck_document_types_active", "document_types", type_="check")
