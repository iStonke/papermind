"""Remove retired boards and their private uploads, retaining archive documents."""
import json
import shutil
from pathlib import Path

import sqlalchemy as sa
from alembic import op

from app.core.config import get_settings

revision = "124_remove_light_tables"
down_revision = "123_case_files"
branch_labels = depends_on = None


def flatten_links(node):
    if not isinstance(node, dict):
        return
    attrs = node.get("attrs") or {}
    if node.get("type") == "wikiLink" and attrs.get("targetType") == "dossier":
        label = attrs.get("label") or "Entfernter Verweis"
        node.clear()
        node.update(type="text", text=label)
        return
    for child in node.get("content") or []:
        flatten_links(child)


def upgrade():
    db = op.get_bind()
    for table in ("note", "note_revision"):
        rows = db.execute(sa.text(f"""
            SELECT id, body_json FROM {table}
            WHERE body_json @? '$.**.attrs.targetType ? (@ == "dossier")'
        """))
        for row in rows:
            flatten_links(row.body_json)
            db.execute(sa.text(f"UPDATE {table} SET body_json=CAST(:body AS jsonb) WHERE id=:id"),
                       {"body": json.dumps(row.body_json), "id": row.id})
    op.execute("DELETE FROM note_link WHERE target_type='dossier'")
    op.drop_constraint("ck_note_link_target_type", "note_link", type_="check")
    op.create_check_constraint("ck_note_link_target_type", "note_link",
                               "target_type IN ('document', 'correspondent', 'note')")
    for table in ("global_settings", "user_settings"):
        op.execute(f"UPDATE {table} SET settings_json=settings_json #- '{{ui,sidebar_show_dossiers}}' "
                   "WHERE settings_json->'ui' ? 'sidebar_show_dossiers'")
    for table in ("dossier_items", "dossier_groups", "dossier_properties", "dossiers"):
        op.drop_table(table)

    uploads = Path(get_settings().storage_path) / "dossier-images"
    if uploads.is_symlink():
        uploads.unlink()
    elif uploads.exists():
        shutil.rmtree(uploads)


def downgrade():
    raise RuntimeError("Removed board data cannot be restored by a downgrade.")
