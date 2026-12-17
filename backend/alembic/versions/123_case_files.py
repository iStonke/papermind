"""Personal case files."""
from alembic import op

revision = "123_case_files"
down_revision = "122_mail_state"
branch_labels = depends_on = None

TABLES = ("case_files", "case_file_links", "case_file_events")


def upgrade():
    op.execute("""
        CREATE TABLE case_files (
            id uuid PRIMARY KEY,
            owner_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            title varchar(160) NOT NULL CHECK (btrim(title) <> ''),
            description text NOT NULL DEFAULT '',
            category varchar(40) NOT NULL,
            icon varchar(64) NOT NULL,
            color varchar(7) NOT NULL,
            closed boolean NOT NULL DEFAULT false,
            starts_on date, ends_on date,
            parent_id uuid REFERENCES case_files(id) ON DELETE SET NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (owner_id, id),
            CHECK (parent_id <> id),
            CHECK (starts_on <= ends_on)
        )
    """)
    op.execute("""
        CREATE TABLE case_file_links (
            id uuid PRIMARY KEY, owner_id uuid NOT NULL, file_id uuid NOT NULL,
            document_id uuid REFERENCES documents(id) ON DELETE CASCADE,
            correspondent_id uuid REFERENCES correspondents(id) ON DELETE CASCADE,
            note_id uuid REFERENCES note(id) ON DELETE CASCADE,
            related_id uuid REFERENCES case_files(id) ON DELETE CASCADE,
            role varchar(100) NOT NULL DEFAULT '',
            FOREIGN KEY (owner_id, file_id) REFERENCES case_files(owner_id, id) ON DELETE CASCADE,
            CHECK (num_nonnulls(document_id, correspondent_id, note_id, related_id) = 1),
            CHECK (file_id <> related_id),
            UNIQUE(file_id, document_id), UNIQUE(file_id, correspondent_id),
            UNIQUE(file_id, note_id), UNIQUE(file_id, related_id)
        )
    """)
    op.execute("""
        CREATE TABLE case_file_events (
            id uuid PRIMARY KEY, owner_id uuid NOT NULL, file_id uuid NOT NULL,
            title varchar(160) NOT NULL, occurred_on date NOT NULL,
            body text NOT NULL DEFAULT '',
            FOREIGN KEY (owner_id, file_id) REFERENCES case_files(owner_id, id) ON DELETE CASCADE
        )
    """)
    op.execute("CREATE INDEX ix_case_file_events_date ON case_file_events(owner_id, file_id, occurred_on)")
    owner = "NULLIF(current_setting('app.owner_id', true), '')::uuid"
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY {table}_owner ON {table} USING (owner_id = {owner}) WITH CHECK (owner_id = {owner})")
        op.execute(f"""DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'papermind_app') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO papermind_app;
            END IF;
        END $$;""")


def downgrade():
    for table in reversed(TABLES):
        op.drop_table(table)
