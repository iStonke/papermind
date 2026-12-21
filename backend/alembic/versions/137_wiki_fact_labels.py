"""Labels for dossier facts and the prompt version of each quote extraction.

The facts tab shows a fact as a short label and its core value ("Jahresbeitrag:
419,10 €") instead of the raw OCR quote. The extraction prompt v4 asks the local
model for both: wiki_claims.label holds the label (display only, never evidence);
the value goes into the existing object_text and only if it occurs verbatim in
the quote. wiki_quote_extractions.prompt_version lets the lane "Fakten entnehmen"
evaluate documents again that were evaluated with an older prompt.
"""
from alembic import op

revision = "137_wiki_fact_labels"
down_revision = "136_wiki_quote_requests"
branch_labels = depends_on = None


def upgrade():
    op.execute("ALTER TABLE wiki_claims ADD COLUMN label varchar(80)")
    op.execute("ALTER TABLE wiki_quote_extractions ADD COLUMN prompt_version varchar(64)")


def downgrade():
    op.execute("ALTER TABLE wiki_quote_extractions DROP COLUMN prompt_version")
    op.execute("ALTER TABLE wiki_claims DROP COLUMN label")
