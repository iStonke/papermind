"""Status of the LLM quote extraction per document (basis of the dossier facts).

The deterministic knowledge-base compile no longer calls the language model.
Quotes are extracted later by the background lane "Fakten entnehmen", which
records success or failure here so it can retry failed documents and the facts
tab can tell evaluated documents from pending or failed ones.
"""
from alembic import op

revision = "135_wiki_quote_extractions"
down_revision = "134_case_file_hidden_facts"
branch_labels = depends_on = None


def upgrade():
    # text_hash: document text the extraction belongs to; a changed text makes the
    # row outdated. status: ok | failed. attempts counts failures since the last
    # success, text change or model change.
    op.execute("""
        CREATE TABLE wiki_quote_extractions (
            document_id uuid PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
            owner_id uuid NOT NULL,
            status varchar(16) NOT NULL CHECK (status IN ('ok', 'failed')),
            text_hash varchar(128),
            model varchar(160),
            quote_count integer NOT NULL DEFAULT 0,
            attempts integer NOT NULL DEFAULT 0,
            last_error varchar(500),
            attempted_at timestamptz NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX ix_wiki_quote_extractions_owner ON wiki_quote_extractions (owner_id, status)")
    owner = "NULLIF(current_setting('app.owner_id', true), '')::uuid"
    op.execute("ALTER TABLE wiki_quote_extractions ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY wiki_quote_extractions_owner ON wiki_quote_extractions "
               f"USING (owner_id = {owner}) WITH CHECK (owner_id = {owner})")
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'papermind_app') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON wiki_quote_extractions TO papermind_app;
        END IF;
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'papermind_worker') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON wiki_quote_extractions TO papermind_worker;
        END IF;
    END $$;""")
    # Documents whose quotes already exist need no new model run.
    op.execute("""
        INSERT INTO wiki_quote_extractions (document_id, owner_id, status, text_hash, model, quote_count)
        SELECT d.id, d.owner_id, 'ok', d.text_hash, max(p.model_name), count(DISTINCT c.id)
        FROM wiki_claims c
        JOIN documents d ON d.id = c.source_document_id
        LEFT JOIN wiki_page_revisions p ON p.id = c.revision_id
        WHERE c.predicate = 'source_quote' AND c.status = 'active'
        GROUP BY d.id, d.owner_id, d.text_hash
    """)


def downgrade():
    op.drop_table("wiki_quote_extractions")
