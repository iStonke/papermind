"""Adopt smart folders as dossiers.

Every smart folder becomes a dossier with the same rules. The folder keeps a
reference to its dossier, so the step is idempotent and can be repeated per
owner later. Folders are only retired (hidden) after the user has confirmed
that both sides list the same documents; nothing is deleted here.
"""
from alembic import op

revision = "127_smart_folder_adoption"
down_revision = "126_case_file_favorites"
branch_labels = depends_on = None

# Shared with app/services/smart_folder_adoption.py (kept literal: migrations do not import app code).
ADOPT = """
    WITH source AS (
        SELECT id, owner_id, gen_random_uuid() AS file_id, name, is_pinned, query_json, created_at
        FROM smart_folders
        WHERE case_file_id IS NULL AND retired_at IS NULL
        FOR UPDATE
    ), created AS (
        INSERT INTO case_files (id, owner_id, title, category, icon, color, rules_enabled, rules_json,
                                default_view, is_favorite, created_at, updated_at)
        SELECT file_id, owner_id, left(btrim(name), 160), 'general', 'mdi-folder-outline', '#5B6E9A',
               true, query_json, 'docs', is_pinned, created_at, now()
        FROM source
        RETURNING id
    )
    UPDATE smart_folders folder SET case_file_id = source.file_id
    FROM source WHERE folder.id = source.id AND source.file_id IN (SELECT id FROM created)
"""


def upgrade():
    op.execute("""
        ALTER TABLE smart_folders
            ADD COLUMN case_file_id uuid REFERENCES case_files(id) ON DELETE SET NULL,
            ADD COLUMN retired_at timestamptz
    """)
    op.execute("CREATE UNIQUE INDEX uq_smart_folders_case_file ON smart_folders (case_file_id)")
    op.execute(ADOPT)


def downgrade():
    # Adopted dossiers stay: they may have been edited since.
    op.execute("DROP INDEX IF EXISTS uq_smart_folders_case_file")
    op.execute("ALTER TABLE smart_folders DROP COLUMN retired_at, DROP COLUMN case_file_id")
