"""Owner-scoped mailbox cursors and attachment state."""
from alembic import op

revision = "122_mail_state"
down_revision = "121_mail_accounts"
branch_labels = depends_on = None


def upgrade():
    op.execute("""CREATE TABLE mail_state (
        owner_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        key varchar(64) NOT NULL,
        last_uid bigint,
        ignored boolean NOT NULL DEFAULT false,
        digest varchar(64),
        PRIMARY KEY (owner_id, key)
    )""")
    owner = "NULLIF(current_setting('app.owner_id', true), '')::uuid"
    op.execute("ALTER TABLE mail_state ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY mail_state_owner ON mail_state USING (owner_id = {owner}) WITH CHECK (owner_id = {owner})")
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'papermind_app') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON mail_state TO papermind_app;
        END IF;
    END $$;""")


def downgrade():
    op.drop_table("mail_state")
