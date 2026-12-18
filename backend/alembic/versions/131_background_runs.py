"""History of PaperMind's background runs (last runs per lane for the „Hintergrund“ tab)."""
from alembic import op

revision = "131_background_runs"
down_revision = "130_backup_coverage"
branch_labels = depends_on = None


def upgrade():
    # Wie background_lanes: nur Zeitpunkte, Zählwerte und gekürzte Fehlertexte, ohne RLS,
    # lesbar nur über den admin-only Router. Je Lauf höchstens 50 Einträge (Aufräumen beim Schreiben).
    op.execute("""
        CREATE TABLE background_runs (
            id bigserial PRIMARY KEY,
            key varchar(40) NOT NULL,
            started_at timestamptz,
            finished_at timestamptz NOT NULL DEFAULT now(),
            status varchar(16) NOT NULL,
            summary jsonb NOT NULL DEFAULT '{}'::jsonb,
            error text,
            trigger varchar(16) NOT NULL DEFAULT 'schedule'
        )
    """)
    op.execute("CREATE INDEX ix_background_runs_key_finished ON background_runs (key, finished_at DESC)")
    for role in ("papermind_app", "papermind_worker"):
        op.execute(f"""DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON background_runs TO "{role}";
                GRANT USAGE, SELECT ON SEQUENCE background_runs_id_seq TO "{role}";
            END IF;
        END $$;""")


def downgrade():
    op.drop_table("background_runs")
