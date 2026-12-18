"""Stored "Stand der Dinge" summaries of case files."""
from alembic import op

revision = "128_case_file_summaries"
down_revision = "127_smart_folder_adoption"
branch_labels = depends_on = None


def upgrade():
    # One summary per file; it follows the file when that is deleted.
    op.execute("""
        CREATE TABLE case_file_summaries (
            file_id uuid PRIMARY KEY,
            owner_id uuid NOT NULL,
            content jsonb NOT NULL,
            source_ids uuid[] NOT NULL DEFAULT '{}',
            source_fingerprint varchar(64) NOT NULL,
            model varchar(160) NOT NULL DEFAULT '',
            created_at timestamptz NOT NULL DEFAULT now(),
            FOREIGN KEY (owner_id, file_id) REFERENCES case_files(owner_id, id) ON DELETE CASCADE
        )
    """)
    owner = "NULLIF(current_setting('app.owner_id', true), '')::uuid"
    op.execute("ALTER TABLE case_file_summaries ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY case_file_summaries_owner ON case_file_summaries "
               f"USING (owner_id = {owner}) WITH CHECK (owner_id = {owner})")
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'papermind_app') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON case_file_summaries TO papermind_app;
        END IF;
    END $$;""")


def downgrade():
    op.drop_table("case_file_summaries")
