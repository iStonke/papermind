"""Private iCloud credentials for the import inbox."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "121_mail_accounts"
down_revision = "120_document_type_areas"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "mail_accounts",
        sa.Column("owner_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("credentials", sa.LargeBinary(), nullable=False),
    )
    owner = "NULLIF(current_setting('app.owner_id', true), '')::uuid"
    op.execute("ALTER TABLE mail_accounts ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY mail_accounts_owner ON mail_accounts USING (owner_id = {owner}) WITH CHECK (owner_id = {owner})")
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'papermind_app') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON mail_accounts TO papermind_app;
        END IF;
    END $$;""")


def downgrade():
    op.drop_table("mail_accounts")
