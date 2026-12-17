"""Favourites and personal ordering of case files."""
from alembic import op

revision = "126_case_file_favorites"
down_revision = "125_case_file_rules"
branch_labels = depends_on = None


def upgrade():
    # sort_order NULL = not yet ordered by hand; such files follow the ordered ones.
    op.execute("""
        ALTER TABLE case_files
            ADD COLUMN is_favorite boolean NOT NULL DEFAULT false,
            ADD COLUMN sort_order integer
    """)


def downgrade():
    op.execute("ALTER TABLE case_files DROP COLUMN sort_order, DROP COLUMN is_favorite")
