import unittest
import uuid
from unittest.mock import MagicMock

from sqlalchemy import select

from app.models.document import Document
from app.schemas.documents import DocumentSortField, SortOrder
from app.services.document_query_service import DocumentQueryService


class DocumentCorrespondentGroupsTest(unittest.TestCase):
    def setUp(self):
        self.owner_id = uuid.uuid4()
        self.db = MagicMock()
        self.query = DocumentQueryService(self.db, self.owner_id)

    def test_counts_use_complete_filtered_owner_selection_without_pagination(self):
        correspondent_id = uuid.uuid4()
        group_rows = MagicMock()
        group_rows.all.return_value = [
            (correspondent_id, "Kieler Männer-Turnverein", "KMTV", "organization", 120),
            (None, None, None, None, 3),
        ]
        hierarchy_rows = MagicMock()
        hierarchy_rows.all.return_value = []  # keine Sammlungen → nichts hochzurechnen
        self.db.execute.side_effect = [group_rows, hierarchy_rows]
        source = self.query._scope(select(Document)).where(Document.document_type == "Rechnung")
        groups = self.query.correspondent_groups(source)
        self.assertEqual([group.count for group in groups], [120, 3])
        self.assertEqual(groups[0].short_name, "KMTV")
        self.assertEqual(groups[0].kind, "organization")
        self.assertIsNone(groups[1].kind)
        self.assertIsNone(groups[1].correspondent_id)
        stmt = self.db.execute.call_args_list[0].args[0]
        sql = str(stmt)
        self.assertIn("correspondents.owner_id", str(self.db.execute.call_args_list[1].args[0]))
        self.assertIn("documents.owner_id", sql)
        self.assertIn("correspondents.owner_id", sql)
        self.assertIn("documents.document_type", sql)
        self.assertIn("LEFT OUTER JOIN", sql)
        self.assertNotIn("LIMIT", sql)
        self.assertNotIn("OFFSET", sql)
        self.assertNotIn("text_content", sql)

    def test_unassigned_documents_are_filtered_before_pagination_and_group_count(self):
        self.db.execute.return_value.scalars.return_value.unique.return_value.all.return_value = []
        self.db.execute.return_value.all.return_value = []
        self.query.list_documents(
            q=None, tag=None, tag_ids=None, untagged=False, status=None,
            date_from=None, date_to=None, recent_imports=False,
            sort=DocumentSortField.correspondent_date, order=SortOrder.desc,
            limit=50, offset=50, include_total=False,
            without_correspondent=True, include_correspondent_groups=True,
        )
        statements = [str(call.args[0]) for call in self.db.execute.call_args_list]
        self.assertTrue(all("documents.correspondent_id IS NULL" in sql for sql in statements))
        self.assertIn("GROUP BY", statements[0])
        self.assertNotIn("LIMIT", statements[0])
        self.assertIn("documents.document_date DESC NULLS LAST", statements[1])


if __name__ == "__main__":
    unittest.main()
