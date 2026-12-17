import unittest

from app.services.case_files import categories, valid_parent


class CaseFileTest(unittest.TestCase):
    def test_category_registry(self):
        rows = categories()
        self.assertEqual(len(rows), 16)
        self.assertEqual(len({row["icon"] for row in rows}), 16)
        self.assertIn("general", {row["value"] for row in rows})
        for row in rows:
            self.assertRegex(row["color"], r"^#[0-9A-F]{6}$")

    def test_hierarchy_and_ownership(self):
        tree = {"root": None, "child": "root", "leaf": "child"}
        self.assertTrue(valid_parent(tree, "leaf", "root"))
        self.assertTrue(valid_parent(tree, None, "leaf"))
        self.assertFalse(valid_parent(tree, "root", "root"))
        self.assertFalse(valid_parent(tree, "root", "leaf"))
        self.assertFalse(valid_parent(tree, "leaf", "foreign"))
        self.assertFalse(valid_parent({"a": "b", "b": "a"}, "new", "a"))
