"""Remove the old smart folders: they live on as dossiers (migration 127).

The user confirmed on PROD that every folder lists the same documents as its
dossier. Folders that were never adopted (another account, or created after
127) are adopted here first, so dropping the table cannot lose a folder's rules.
"""
from alembic import op

revision = "133_drop_smart_folders"
down_revision = "132_case_file_last_view"
branch_labels = depends_on = None

# Same statement as in 127_smart_folder_adoption (migrations do not import each other).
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
    op.execute(ADOPT)
    op.execute("DROP TABLE smart_folders")


def downgrade():
    # Only the empty structure comes back; the folders themselves remain dossiers.
    op.execute("""
        CREATE TABLE smart_folders (
            id uuid PRIMARY KEY,
            owner_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            name text NOT NULL,
            is_pinned boolean NOT NULL DEFAULT false,
            query_json jsonb NOT NULL,
            case_file_id uuid UNIQUE REFERENCES case_files(id) ON DELETE SET NULL,
            retired_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_smart_folders_owner_name UNIQUE (owner_id, name)
        )
    """)
    op.execute("ALTER TABLE smart_folders ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY smart_folders_owner_isolation ON smart_folders
            USING (owner_id = NULLIF(current_setting('app.owner_id', true), '')::uuid)
            WITH CHECK (owner_id = NULLIF(current_setting('app.owner_id', true), '')::uuid)
    """)
    for role in ("papermind_app", "papermind_worker"):
        op.execute(f"""DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON smart_folders TO "{role}";
            END IF;
        END $$;""")
