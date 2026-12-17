"""Automatic document rules and exclusions for case files."""
from alembic import op

revision = "125_case_file_rules"
down_revision = "124_remove_light_tables"
branch_labels = depends_on = None

VIEWS = "('overview', 'timeline', 'docs', 'people', 'notes')"


def upgrade():
    # Rules reuse the smart-folder query format (version 1). They stay stored
    # while switched off, so toggling automation back on restores them.
    op.execute(f"""
        ALTER TABLE case_files
            ADD COLUMN rules_json jsonb,
            ADD COLUMN rules_enabled boolean NOT NULL DEFAULT false,
            ADD COLUMN default_view varchar(20) NOT NULL DEFAULT 'overview',
            ADD CONSTRAINT ck_case_files_rules CHECK (NOT rules_enabled OR rules_json IS NOT NULL),
            ADD CONSTRAINT ck_case_files_default_view CHECK (default_view IN {VIEWS})
    """)
    op.execute("""
        CREATE TABLE case_file_exclusions (
            id uuid PRIMARY KEY, owner_id uuid NOT NULL, file_id uuid NOT NULL,
            document_id uuid NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
            created_at timestamptz NOT NULL DEFAULT now(),
            FOREIGN KEY (owner_id, file_id) REFERENCES case_files(owner_id, id) ON DELETE CASCADE,
            UNIQUE (file_id, document_id)
        )
    """)
    owner = "NULLIF(current_setting('app.owner_id', true), '')::uuid"
    op.execute("ALTER TABLE case_file_exclusions ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY case_file_exclusions_owner ON case_file_exclusions "
               f"USING (owner_id = {owner}) WITH CHECK (owner_id = {owner})")
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'papermind_app') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON case_file_exclusions TO papermind_app;
        END IF;
    END $$;""")


def downgrade():
    op.drop_table("case_file_exclusions")
    op.execute("""
        ALTER TABLE case_files
            DROP CONSTRAINT ck_case_files_default_view,
            DROP CONSTRAINT ck_case_files_rules,
            DROP COLUMN default_view, DROP COLUMN rules_enabled, DROP COLUMN rules_json
    """)
