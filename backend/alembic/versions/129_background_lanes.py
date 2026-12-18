"""State of PaperMind's background runs (one row per lane, written by the worker)."""
from alembic import op

revision = "129_background_lanes"
down_revision = "128_case_file_summaries"
branch_labels = depends_on = None


def upgrade():
    # Systemweite Betriebsdaten ohne Dokumentinhalte: nur Zeitpunkte, Zählwerte und
    # gekürzte Fehlertexte. Deshalb ohne RLS; lesbar nur über den admin-only Router.
    op.execute("""
        CREATE TABLE background_lanes (
            key varchar(40) PRIMARY KEY,
            state varchar(16) NOT NULL DEFAULT 'idle',
            last_started_at timestamptz,
            last_finished_at timestamptz,
            last_status varchar(16),
            last_summary jsonb NOT NULL DEFAULT '{}'::jsonb,
            last_error text,
            next_due_at timestamptz,
            failures_in_row integer NOT NULL DEFAULT 0,
            updated_at timestamptz NOT NULL DEFAULT now()
        )
    """)
    for role in ("papermind_app", "papermind_worker"):
        op.execute(f"""DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON background_lanes TO "{role}";
            END IF;
        END $$;""")


def downgrade():
    op.drop_table("background_lanes")
