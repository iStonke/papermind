"""Case file briefings replace the "Das Wichtigste" digests.

One briefing per case file: a headline and a few topic sections written by the
local model, each sentence checked against the facts it cites. Runs happen in the
worker; ``status``/``stage``/``progress``/``draft`` show a run while it is going,
``content`` holds the last finished briefing. Digests (migration 138) never
reached production, so their table is simply dropped.
"""
from alembic import op

revision = "139_case_file_briefings"
down_revision = "138_case_file_digests"
branch_labels = depends_on = None


def upgrade():
    op.drop_table("case_file_digests")
    op.execute("""
        CREATE TABLE case_file_briefings (
            file_id uuid PRIMARY KEY,
            owner_id uuid NOT NULL,
            content jsonb,
            draft jsonb,
            status varchar(16) NOT NULL DEFAULT 'idle'
                CHECK (status IN ('idle', 'requested', 'running', 'failed')),
            stage varchar(16),
            progress jsonb,
            error text,
            source_fingerprint varchar(64),
            fact_count integer NOT NULL DEFAULT 0,
            model varchar(160) NOT NULL DEFAULT '',
            created_at timestamptz,
            requested_at timestamptz,
            started_at timestamptz,
            heartbeat_at timestamptz,
            FOREIGN KEY (owner_id, file_id) REFERENCES case_files(owner_id, id) ON DELETE CASCADE
        )
    """)
    op.execute("CREATE INDEX ix_case_file_briefings_status ON case_file_briefings (status, requested_at)")
    owner = "NULLIF(current_setting('app.owner_id', true), '')::uuid"
    op.execute("ALTER TABLE case_file_briefings ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY case_file_briefings_owner ON case_file_briefings "
               f"USING (owner_id = {owner}) WITH CHECK (owner_id = {owner})")
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'papermind_app') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON case_file_briefings TO papermind_app;
        END IF;
    END $$;""")


def downgrade():
    op.drop_table("case_file_briefings")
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
