import base64
import unittest
from unittest.mock import Mock, patch

from app.services import mail_inbox as mail


class MailInboxTest(unittest.TestCase):
    pdf = base64.b64encode(b"%PDF-1.7 test")
    tree = (b'1 (UID 101 BODYSTRUCTURE (("TEXT" "PLAIN" NIL NIL NIL "7BIT" 100 2)'
            b'("APPLICATION" "PDF" NIL NIL NIL "BASE64" %d NIL '
            b'("ATTACHMENT" ("FILENAME" "Rechnung.pdf"))) "MIXED"))' % len(pdf))

    def test_owner(self):
        with patch.dict("os.environ", ICLOUD_LOGIN="test", ICLOUD_APP_PASSWORD="test", ICLOUD_OWNER_ID="1"):
            self.assertTrue(mail.configured("1"))
            self.assertFalse(mail.configured("2"))

    def test_page(self):
        client = Mock()
        client.uid.side_effect = [
            ("OK", [b" ".join(str(i).encode() for i in range(1, 102))]),
            ("OK", [self.tree]),
            ("OK", [(b"1 (UID 101 BODY[HEADER.FIELDS (FROM DATE SUBJECT)]<0> {20}", b"Subject: Test\r\n\r\n"), b")"]),
        ]
        result = mail.browse(client, 0)
        self.assertEqual(result["before"], 2)
        self.assertEqual(result["items"][0]["subject"], "Test")
        self.assertEqual(result["items"][0]["name"], "Rechnung.pdf")
        self.assertEqual(result["items"][0]["part"], "2")
        self.assertIn("BODY.PEEK[HEADER", client.uid.call_args.args[-1])

    def test_download(self):
        client = Mock()
        client.uid.side_effect = [("OK", [self.tree]), ("OK", [(b"1 (UID 101 BODY[2]", self.pdf)])]
        self.assertEqual(mail.download(client, 101, "2"), b"%PDF-1.7 test")
        self.assertIn("BODY.PEEK[2]", client.uid.call_args.args[-1])

    def test_reject_text_part(self):
        client = Mock()
        client.uid.return_value = ("OK", [self.tree])
        with self.assertRaises(LookupError):
            mail.download(client, 101, "1")
        self.assertEqual(client.uid.call_count, 1)

    @patch.object(mail.imaplib, "IMAP4_SSL")
    def test_login_opens_readonly_inbox(self, connect):
        client = connect.return_value.__enter__.return_value
        client.select.return_value = ("OK", [b"0"])
        client.response.return_value = ("UIDVALIDITY", [b"42"])
        with mail.mailbox("test@me.com", "example") as (_, validity):
            self.assertEqual(validity, 42)
        client.login.assert_called_once_with("test@me.com", "example")
        client.select.assert_called_once_with("INBOX", readonly=True)

    @patch.object(mail.imaplib, "IMAP4_SSL")
    def test_rejected_login(self, connect):
        client = connect.return_value.__enter__.return_value
        client.login.side_effect = mail.imaplib.IMAP4.error("rejected")
        with self.assertRaises(mail.LoginRejected):
            with mail.mailbox("test", "example"):
                self.fail("unexpected login")
        client.select.assert_not_called()

    def test_nested_folders(self):
        client = Mock()
        client.list.return_value = ("OK", [
            b'() "/" INBOX', b'() "/" "Online"', b'() "/" "INBOX/Online/B&APw-ro"',
            br'(\Noselect) "/" Parent', br'(\Trash) "/" Trash',
            (b'() "/" {10}', b'Mein Konto'), b'',
        ])
        self.assertEqual([f["label"] for f in mail.folders(client)],
                         ["Online", "INBOX/Online/Büro", "Mein Konto"])

    def test_skip_only_top_level_notes(self):
        client = Mock()
        client.list.return_value = ("OK", [b'() "/" "Notes"', b'() "/" "Online/Notes"'])
        self.assertEqual(mail.folders(client), [{"folder": "Online/Notes", "label": "Online/Notes"}])

    def test_readonly_folder(self):
        client = Mock()
        client.select.return_value = ("OK", [b"1"])
        client.response.return_value = ("UIDVALIDITY", [b"99"])
        self.assertEqual(mail.select_folder(client, "Online/Mein Konto"), 99)
        client.select.assert_called_once_with('"Online/Mein Konto"', readonly=True)
        with self.assertRaises(ValueError):
            mail.select_folder(client, "Online\r\n")

    def test_malformed_forward_does_not_hide_other_pdfs(self):
        client = Mock()
        client.uid.side_effect = [
            ("OK", [b"100 101"]),
            ("OK", [b'1 (UID 100 BODYSTRUCTURE ("MESSAGE" "RFC822" NIL NIL NIL "7BIT" 200))', self.tree]),
            ("OK", []),
        ]
        self.assertEqual([item["uid"] for item in mail.browse(client, 0)["items"]], [101])
