import unittest

from app.services.case_files import categories


class CaseFileTest(unittest.TestCase):
    def test_category_registry(self):
        rows = categories()
        self.assertEqual(len(rows), 16)
        self.assertEqual(len({row["icon"] for row in rows}), 16)
        self.assertIn("general", {row["value"] for row in rows})
        for row in rows:
            self.assertRegex(row["color"], r"^#[0-9A-F]{6}$")
