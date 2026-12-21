"""Stored "Das Wichtigste" digests: the local model's reading of a case file's facts.

One digest per case file (headline, up to four highlights, up to three hints),
each item pointing to the fact that supports it. It follows the file when that is
deleted. source_fingerprint marks it stale when the visible facts change.
"""
from alembic import op

revision = "138_case_file_digests"
down_revision = "137_wiki_fact_labels"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE case_file_digests (
            file_id uuid PRIMARY KEY,
            owner_id uuid NOT NULL,
            content jsonb NOT NULL,
            source_fingerprint varchar(64) NOT NULL,
            fact_count integer NOT NULL DEFAULT 0,
            model varchar(160) NOT NULL DEFAULT '',
            created_at timestamptz NOT NULL DEFAULT now(),
            FOREIGN KEY (owner_id, file_id) REFERENCES case_files(owner_id, id) ON DELETE CASCADE
        )
    """)
    owner = "NULLIF(current_setting('app.owner_id', true), '')::uuid"
    op.execute("ALTER TABLE case_file_digests ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY case_file_digests_owner ON case_file_digests "
               f"USING (owner_id = {owner}) WITH CHECK (owner_id = {owner})")
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'papermind_app') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON case_file_digests TO papermind_app;
        END IF;
    END $$;""")


def downgrade():
    op.drop_table("case_file_digests")
