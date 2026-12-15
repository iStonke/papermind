import unittest

from cryptography.fernet import InvalidToken
from app.services.mail_credentials import cipher


class MailCredentialsTest(unittest.TestCase):
    def test_owner_bound_encryption(self):
        token = cipher("secret", "a").encrypt(b"private-password")
        self.assertNotIn(b"private-password", token)
        self.assertEqual(cipher("secret", "a").decrypt(token), b"private-password")
        for key in [cipher("secret", "b"), cipher("changed", "a")]:
            with self.assertRaises(InvalidToken):
                key.decrypt(token)

    def test_tampering(self):
        key = cipher("secret", "a")
        token = key.encrypt(b"login")
        with self.assertRaises(InvalidToken):
            key.decrypt(token[:15] + b"!" + token[16:])
