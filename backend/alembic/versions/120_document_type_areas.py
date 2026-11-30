"""Manage document type areas per owner, preserving existing assignments."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "120_document_type_areas"
down_revision = "119_clean_inactive_types"
branch_labels = None
depends_on = None

DEFAULT_AREAS = (
    ("finance", "Finanzen"), ("contracts_law", "Verträge & Recht"),
    ("insurance", "Versicherungen"), ("government_tax", "Behörden & Steuern"),
    ("employment", "Personal"), ("health", "Gesundheit"),
    ("access_it", "Zugang & IT"), ("other", "Sonstiges"),
)


def upgrade():
    op.create_table("document_type_areas",
        sa.Column("owner_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("key", sa.Text(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.CheckConstraint("length(trim(name)) BETWEEN 2 AND 60", name="ck_document_type_areas_name"),
    )
    op.create_index("uq_document_type_areas_owner_name", "document_type_areas", ["owner_id", sa.text("lower(name)")], unique=True)
    values = ", ".join(f"('{key}', '{name}', {index})" for index, (key, name) in enumerate(DEFAULT_AREAS))
    op.execute(f"INSERT INTO document_type_areas (owner_id, key, name, sort_order) SELECT u.id, a.* FROM users u CROSS JOIN (VALUES {values}) AS a(key, name, sort_order)")
    # Seed new accounts in the same transaction as account creation, including
    # imports and tests that insert users directly rather than through an API.
    op.execute(f"""CREATE FUNCTION seed_document_type_areas() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
        BEGIN
            INSERT INTO document_type_areas (owner_id, key, name, sort_order)
            SELECT NEW.id, a.* FROM (VALUES {values}) AS a(key, name, sort_order);
            RETURN NEW;
        END $$""")
    op.execute("CREATE TRIGGER seed_document_type_areas AFTER INSERT ON users FOR EACH ROW EXECUTE FUNCTION seed_document_type_areas()")
    op.execute("UPDATE document_types SET area = 'other' WHERE area IS NULL")
    op.drop_constraint("ck_document_types_area", "document_types", type_="check")
    op.alter_column("document_types", "area", nullable=False, server_default="other")
    op.create_foreign_key("fk_document_types_area", "document_types", "document_type_areas", ["owner_id", "area"], ["owner_id", "key"], deferrable=True, initially="DEFERRED")
    owner = "NULLIF(current_setting('app.owner_id', true), '')::uuid"
    op.execute("ALTER TABLE document_type_areas ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY document_type_areas_owner_isolation ON document_type_areas USING (owner_id = {owner}) WITH CHECK (owner_id = {owner})")
    for role in ("papermind_app", "papermind_worker"):
        op.execute(f"DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}') THEN GRANT SELECT, INSERT, UPDATE, DELETE ON document_type_areas TO {role}; END IF; END $$;")


def downgrade():
    op.drop_constraint("fk_document_types_area", "document_types", type_="foreignkey")
    keys = ", ".join(f"'{key}'" for key, _ in DEFAULT_AREAS)
    op.execute(f"UPDATE document_types SET area = 'other' WHERE area NOT IN ({keys})")
    op.alter_column("document_types", "area", nullable=True, server_default=None)
    op.create_check_constraint("ck_document_types_area", "document_types", f"area IS NULL OR area IN ({keys})")
    op.execute("DROP TRIGGER seed_document_type_areas ON users")
    op.execute("DROP FUNCTION seed_document_type_areas()")
    op.drop_table("document_type_areas")
