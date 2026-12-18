"""Track changes to durable entities and record the actual archive name."""

import sqlalchemy as sa
from alembic import op

revision = "130_backup_coverage"
down_revision = "129_background_lanes"
branch_labels = depends_on = None

TABLES = (
    "case_files", "case_file_links", "case_file_events", "case_file_exclusions",
    "case_file_summaries", "correspondent_relations", "document_type_areas",
    "mail_accounts", "mail_state", "note_link", "note_task", "note_tags",
    "note_block_template", "note_notebook", "note_collection", "note_pin",
    "note_pin_tags", "thought_room", "note_learn_highlight", "learn_course",
    "learn_session", "learn_sheet", "learn_card", "learn_marker", "learn_run",
)


def upgrade():
    op.add_column("backup_runs", sa.Column("archive_name", sa.Text(), nullable=True))
    for table in TABLES:
        op.execute(
            f"CREATE TRIGGER backup_source_dirty_{table} "
            f"AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE ON {table} "
            "FOR EACH STATEMENT EXECUTE FUNCTION mark_backup_source_dirty()"
        )
    op.execute("UPDATE backup_source_state SET generation = generation + 1 WHERE id = 1")


def downgrade():
    for table in TABLES:
        op.execute(f"DROP TRIGGER backup_source_dirty_{table} ON {table}")
    op.drop_column("backup_runs", "archive_name")
