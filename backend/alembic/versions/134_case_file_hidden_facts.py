"""Facts a user hid in one case file (the knowledge base itself stays unchanged)."""
from alembic import op

revision = "134_case_file_hidden_facts"
down_revision = "133_drop_smart_folders"
branch_labels = depends_on = None


def upgrade():
    # fact_key = "<document_id>:<quote_hash>": stable across knowledge-base
    # recompiles, which issue new claim ids for the same quote.
    op.execute("""
        CREATE TABLE case_file_hidden_facts (
            owner_id uuid NOT NULL, file_id uuid NOT NULL,
            fact_key varchar(120) NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (file_id, fact_key),
            FOREIGN KEY (owner_id, file_id) REFERENCES case_files(owner_id, id) ON DELETE CASCADE
        )
    """)
    owner = "NULLIF(current_setting('app.owner_id', true), '')::uuid"
    op.execute("ALTER TABLE case_file_hidden_facts ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY case_file_hidden_facts_owner ON case_file_hidden_facts "
               f"USING (owner_id = {owner}) WITH CHECK (owner_id = {owner})")
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'papermind_app') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON case_file_hidden_facts TO papermind_app;
        END IF;
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'papermind_worker') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON case_file_hidden_facts TO papermind_worker;
        END IF;
    END $$;""")


def downgrade():
    op.drop_table("case_file_hidden_facts")
