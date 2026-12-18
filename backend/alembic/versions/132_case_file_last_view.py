"""Allow case files to reopen on the tab that was shown last."""
from alembic import op

revision = "132_case_file_last_view"
down_revision = "131_background_runs"
branch_labels = depends_on = None

OLD_VIEWS = "('overview', 'timeline', 'docs', 'people', 'notes')"
NEW_VIEWS = "('overview', 'timeline', 'docs', 'people', 'notes', 'last')"


def upgrade():
    # "last" is resolved in the browser, which remembers the tab per case file.
    op.execute(f"""
        ALTER TABLE case_files
            DROP CONSTRAINT ck_case_files_default_view,
            ADD CONSTRAINT ck_case_files_default_view CHECK (default_view IN {NEW_VIEWS})
    """)


def downgrade():
    op.execute("UPDATE case_files SET default_view = 'overview' WHERE default_view = 'last'")
    op.execute(f"""
        ALTER TABLE case_files
            DROP CONSTRAINT ck_case_files_default_view,
            ADD CONSTRAINT ck_case_files_default_view CHECK (default_view IN {OLD_VIEWS})
    """)
