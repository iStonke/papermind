"""Requests to extract quotes for specific documents now ("Jetzt auswerten").

A dossier's facts tab can ask the background lane "Fakten entnehmen" to evaluate
its documents outside the schedule. Each request row puts one document at the
front of the queue; the lane deletes it once the document was tried.
started_at marks the document the model is working on right now, and
wiki_quote_extractions.duration_seconds lets the facts tab estimate how long the
remaining documents take.
"""
from alembic import op

revision = "136_wiki_quote_requests"
down_revision = "135_wiki_quote_extractions"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE wiki_quote_requests (
            document_id uuid PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
            owner_id uuid NOT NULL,
            requested_at timestamptz NOT NULL DEFAULT now(),
            started_at timestamptz
        )
    """)
    op.execute("ALTER TABLE wiki_quote_extractions ADD COLUMN duration_seconds integer")
    op.execute("CREATE INDEX ix_wiki_quote_requests_owner ON wiki_quote_requests (owner_id)")
    owner = "NULLIF(current_setting('app.owner_id', true), '')::uuid"
    op.execute("ALTER TABLE wiki_quote_requests ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY wiki_quote_requests_owner ON wiki_quote_requests "
               f"USING (owner_id = {owner}) WITH CHECK (owner_id = {owner})")
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'papermind_app') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON wiki_quote_requests TO papermind_app;
        END IF;
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'papermind_worker') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON wiki_quote_requests TO papermind_worker;
        END IF;
    END $$;""")


def downgrade():
    op.execute("ALTER TABLE wiki_quote_extractions DROP COLUMN duration_seconds")
    op.drop_table("wiki_quote_requests")
