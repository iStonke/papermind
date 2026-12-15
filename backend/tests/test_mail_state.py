from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from app.services import mail_state


class MailStateTest(unittest.TestCase):
    def test_identity_separates_account_folder_validity_and_part(self):
        args = ["a", "Online", 4, 8, "2"]
        keys = {mail_state.identity(*args)}
        for i, value in enumerate(["b", "INBOX", 5, 9, "3"]):
            keys.add(mail_state.identity(*args[:i], value, *args[i + 1:]))
        self.assertEqual(len(keys), 6)

    @patch.object(mail_state, "text", lambda query: query)
    def test_first_visit_followup_and_archive_link(self):
        db = Mock()
        page = {"items": [{"uid": 8, "part": "1"}, {"uid": 9, "part": "1"}]}
        args = (db, "owner", "account", "Online", 4, page)
        db.execute.return_value = []
        mail_state.annotate(*args)
        old, fresh = page["items"]
        self.assertFalse(fresh["is_new"])
        db.execute.side_effect = [
            [SimpleNamespace(key=page["cursor"], last_uid=8, digest=None),
             SimpleNamespace(key=old["key"], digest="hash", ignored=False),
             SimpleNamespace(key=fresh["key"], digest=None, ignored=True)],
            [SimpleNamespace(digest="hash", id="document")],
        ]
        mail_state.annotate(*args)
        self.assertFalse(old["is_new"])
        self.assertEqual(old["document_id"], "document")
        self.assertTrue(fresh["is_new"])
        self.assertTrue(fresh["ignored"])
        self.assertIsNone(fresh["document_id"])
        db.commit.assert_not_called()

    def test_only_complete_sources_link_to_combined_document(self):
        from hashlib import sha256
        from io import BytesIO
        from app.services.import_fingerprints import complete_source_hashes

        readers = {key: SimpleNamespace(pages=[1, 2], stream=BytesIO(key.encode())) for key in "abc"}
        pages = [SimpleNamespace(source_file_id=key, page_index=index)
                 for key, index in [("a", 1), ("b", 0), ("a", 0), ("c", 1), ("b", 0), ("c", 0)]]
        self.assertEqual(complete_source_hashes(pages, readers),
                         sorted(sha256(key).hexdigest() for key in [b"a", b"c"]))

    @patch.object(mail_state, "text", lambda query: query)
    def test_listing_and_pdf_check_before_migration_122(self):
        db = Mock()
        db.scalar.return_value = None
        page = {"items": [{"uid": 8, "part": "1"}]}
        mail_state.annotate(db, "owner", "account", "Online", 4, page)
        self.assertIn("122", page["state_warning"])
        self.assertEqual(page["state_issue"], "migration")
        self.assertNotIn("cursor", page)
        db.execute.assert_not_called()
        key = page["items"][0]["key"]
        self.assertEqual(key, mail_state.identity("account", "Online", 4, 8, "1"))
        with patch.object(mail_state, "archived", side_effect=lambda db, owner, hashes: {hashes[0]: "doc"}):
            self.assertEqual(mail_state.remember(db, "owner", key, b"%PDF-"), "doc")
        db.commit.assert_not_called()


class MailRuleTest(unittest.TestCase):
    def test_rule_key_needs_address_and_name_and_ignores_case(self):
        key = mail_state.rule_identity("A", "Shop <Info@Shop.de>", "AGB.pdf")
        self.assertEqual(key, mail_state.rule_identity("a", "info@shop.de", " agb.PDF "))
        self.assertNotEqual(key, mail_state.rule_identity("a", "info@shop.de", "Rechnung.pdf"))
        self.assertIsNone(mail_state.rule_identity("a", "Shop", "AGB.pdf"))
        self.assertIsNone(mail_state.rule_identity("a", "info@shop.de", ""))

    @patch.object(mail_state, "text", lambda query: query)
    def test_rules_ignore_decline_and_yield_to_explicit_state(self):
        db = Mock()
        sender = "Shop <info@shop.de>"
        page = {"items": [{"uid": 1, "part": "2", "sender": sender, "name": "AGB.pdf"},
                          {"uid": 2, "part": "2", "sender": sender, "name": "AGB.pdf"},
                          {"uid": 3, "part": "2", "sender": sender, "name": "Widerruf.pdf"},
                          {"uid": 4, "part": "2", "sender": "Bank", "name": "AGB.pdf"}]}
        mail_state.identify("acc", "INBOX", 4, page)
        agb = mail_state.rule_identity("acc", sender, "AGB.pdf")
        widerruf = mail_state.rule_identity("acc", sender, "Widerruf.pdf")
        first, second, third, fourth = page["items"]
        db.execute.side_effect = [[
            SimpleNamespace(key=agb, ignored=True, digest=None, last_uid=None),
            SimpleNamespace(key=widerruf, ignored=False, digest=None, last_uid=None),
            SimpleNamespace(key=second["key"], ignored=True, digest=None, last_uid=None),
        ]]
        mail_state.annotate(db, "owner", "acc", "INBOX", 4, page)
        self.assertEqual((first["ignored"], first["by_rule"], first["rule"]), (True, True, "ignore"))
        self.assertEqual((second["ignored"], second["by_rule"]), (True, False))
        self.assertEqual((third["ignored"], third["rule"]), (False, "declined"))
        self.assertEqual((fourth["rule_key"], fourth["ignored"], fourth["rule"]), (None, False, None))

    def test_since_lists_only_messages_after_the_cursor(self):
        from app.services import mail_inbox
        client = Mock()
        client.uid.return_value = ("OK", [b"7"])
        self.assertEqual(mail_inbox.since(client, 7), [])
        client.uid.assert_called_once_with("SEARCH", None, "UID 8:* UNDELETED")
        with patch.object(mail_inbox, "listing", return_value=["item"]) as listing:
            client.uid.return_value = ("OK", [b"8 10 9"])
            self.assertEqual(mail_inbox.since(client, 7), ["item"])
            listing.assert_called_once_with(client, [10, 9, 8])
