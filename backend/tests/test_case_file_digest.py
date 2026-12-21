"""„Das Wichtigste“: KI-Auswertung der Dossier-Fakten – Eingabe, Prüfung, Speicherung."""
import json
import unittest
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import delete

from app.db.session import SessionLocal
from app.models.user import User
from app.routers import case_files as api
from app.services import case_file_digest as digest
from app.services.note_ai import GenerationPlan, NoteAIProviderError
from tests.test_scanner_scan_job_lifecycle import _schema_ready


def fact(key, text, kind="other", label=None, value=None, hidden=False, title="Beitragsrechnung.pdf"):
    return {"key": key, "keys": [key], "text": text, "kind": kind, "label": label, "value": value, "hidden": hidden,
            "sources": [{"id": str(uuid4()), "title": title, "date": "2024-01-01", "page": 1}]}


FACTS = [
    fact("k-frist", "Ihre Kündigung muss uns innerhalb eines Monats zugehen.", label="Kündigungsfrist",
         value="innerhalb eines Monats"),
    fact("k-beitrag", "Ihr Jahresbeitrag ab 01.01.2024 inkl. Steuer 419,10 €", "amount", "Jahresbeitrag", "419,10 €"),
    fact("k-kunde", "Kundennummer: 1942", "reference"),
    fact("k-weg", "Ausgeblendet 99,00 €", "amount", hidden=True),
]


def reply(**payload):
    base = {"headline": "", "highlights": [], "hints": []}
    return digest.Answer.model_validate({**base, **payload})


class PrepareTest(unittest.TestCase):
    def test_visible_facts_get_codes_amounts_first_with_label_quote_and_source(self):
        by_code, lines = digest.prepare(FACTS)
        self.assertEqual([by_code[code]["key"] for code in by_code], ["k-beitrag", "k-kunde", "k-frist"])
        self.assertTrue(lines[0].startswith("F1 · Jahresbeitrag: 419,10 € · Zitat: „Ihr Jahresbeitrag"))
        self.assertIn("Beitragsrechnung.pdf · 2024-01-01", lines[0])
        self.assertNotIn("Ausgeblendet", "\n".join(lines))

    def test_input_is_capped(self):
        many = [fact(f"k{i}", "x" * 200) for i in range(200)]
        by_code, lines = digest.prepare(many, limit=2000)
        self.assertLess(sum(map(len, lines)), 2000)
        self.assertEqual(len(by_code), len(lines))

    def test_fingerprint_follows_visible_facts_and_labels(self):
        base = digest.fingerprint(FACTS)
        self.assertEqual(base, digest.fingerprint(list(reversed(FACTS))))
        hidden = [dict(item, hidden=item["key"] == "k-kunde") for item in FACTS]
        self.assertNotEqual(base, digest.fingerprint(hidden))
        relabelled = [dict(item, label="Beitrag") if item["key"] == "k-beitrag" else item for item in FACTS]
        self.assertNotEqual(base, digest.fingerprint(relabelled))


class ResolveTest(unittest.TestCase):
    def setUp(self):
        self.by_code, _ = digest.prepare(FACTS)

    def test_supported_items_stay_and_point_to_their_fact(self):
        content = digest.resolve(reply(
            headline="Kfz-Versicherung mit 419,10 € Jahresbeitrag seit 01.01.2024 (F1).",
            highlights=[{"fact": "F1", "label": "Jahresbeitrag", "value": "419,10 €", "note": "seit 01.01.2024"},
                        {"fact": "f3", "label": "Kündigungsfrist", "value": "innerhalb eines Monats", "note": ""}],
            hints=[{"fact": "F2", "text": "Kundennummer 1942 bei Zahlungen angeben"}]), self.by_code)
        self.assertEqual(content["headline"], "Kfz-Versicherung mit 419,10 € Jahresbeitrag seit 01.01.2024.")
        self.assertEqual(content["highlights"], [
            {"label": "Jahresbeitrag", "value": "419,10 €", "note": "seit 01.01.2024", "kind": "amount",
             "fact_key": "k-beitrag"},
            {"label": "Kündigungsfrist", "value": "innerhalb eines Monats", "note": "", "kind": "other",
             "fact_key": "k-frist"}])
        self.assertEqual(content["hints"], [{"text": "Kundennummer 1942 bei Zahlungen angeben", "fact_key": "k-kunde"}])

    def test_invented_numbers_values_and_unknown_codes_are_dropped(self):
        content = digest.resolve(reply(
            headline="Insgesamt 838,20 € gezahlt.",
            highlights=[{"fact": "F1", "label": "Summe", "value": "838,20 €", "note": ""},
                        {"fact": "F9", "label": "Unbekannt", "value": "419,10 €", "note": ""},
                        {"fact": "F1", "label": "Jahresbeitrag", "value": "419,10 €", "note": "bis 31.12.2030"},
                        {"fact": "F1", "label": "Noch einmal", "value": "419,10 €", "note": ""},
                        {"fact": "F1", "label": "Viel zu lange Bezeichnung hier", "value": "419,10 €", "note": ""},
                        {"fact": "F1", "label": "Beitrag ab 01.01.2024", "value": "419,10 €", "note": ""}],
            hints=[{"fact": "F2", "text": "Frist endet am 15.02.2024"}, {"fact": "F7", "text": "Unbelegt"},
                   {"fact": "F3", "text": "Kündigungsfrist drei Monate zum Monatsende"}]),
            self.by_code)
        self.assertEqual(content["headline"], "")
        self.assertEqual(content["highlights"], [{"label": "Jahresbeitrag", "value": "419,10 €", "note": "",
                                                  "kind": "amount", "fact_key": "k-beitrag"}])
        self.assertEqual(content["hints"], [])

    def test_nothing_supported_is_an_error(self):
        with self.assertRaises(NoteAIProviderError):
            digest.resolve(reply(headline="Rund 1.000 € Kosten."), self.by_code)


def plan():
    return GenerationPlan(provider="ollama", model="lokal-test", system_prompt="", user_prompt="", api_key="",
                          base_url="http://ollama", timeout_seconds=30, max_output_tokens=900, temperature=.2,
                          local_only=True)


def stream(payload):
    return iter([json.dumps({"type": "delta", "text": json.dumps(payload)}), json.dumps({"type": "done"})])


@unittest.skipUnless(_schema_ready(), "Isolated PostgreSQL schema required")
class DigestIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.db = SessionLocal()
        self.users = [User(username=f"case-digest-{uuid4().hex}", password_hash="x") for _ in range(2)]
        self.db.add_all(self.users)
        self.db.commit()
        self.ids = [user.id for user in self.users]
        self.addCleanup(self.cleanup_rows)
        self.facts = [dict(item) for item in FACTS]
        patcher = patch("app.services.case_file_digest.CaseFileFactsService._facts",
                        side_effect=lambda *_: ([], self.facts))
        patcher.start()
        self.addCleanup(patcher.stop)

    def cleanup_rows(self):
        self.db.rollback()
        self.db.execute(delete(User).where(User.id.in_(self.ids)))
        self.db.commit()
        self.db.close()

    def generate(self, files, file_id, payload, provider="ollama"):
        with patch("app.services.case_file_digest.NoteAIService") as ai, \
                patch("app.services.case_file_digest.SettingsService") as settings:
            settings.return_value.get_settings.return_value.ollama.chat_model = "lokal-test"
            ai.return_value.prepare.return_value = plan() if provider == "ollama" else \
                GenerationPlan(**{**plan().__dict__, "provider": provider})
            ai.return_value.stream.return_value = stream(payload)
            return api.create_digest(file_id, files)

    def test_digest_is_stored_owner_scoped_and_follows_the_facts(self):
        a, b = [api.Files(self.db, user) for user in self.users]
        file_id = api.create(api.FileInput(title="KFZ"), a)["id"]
        self.assertEqual(api.read_digest(file_id, a), {"digest": None, "can_generate": True})
        state = self.generate(a, file_id, {
            "headline": "Kfz-Versicherung mit 419,10 € Jahresbeitrag.",
            "highlights": [{"fact": "F1", "label": "Jahresbeitrag", "value": "419,10 €", "note": "seit 01.01.2024"}],
            "hints": [{"fact": "F3", "text": "Kündigung innerhalb eines Monats"}]})
        self.assertEqual(state["digest"]["headline"], "Kfz-Versicherung mit 419,10 € Jahresbeitrag.")
        self.assertEqual(state["digest"]["highlights"][0]["source"]["title"], "Beitragsrechnung.pdf")
        self.assertEqual((state["stale"], state["fact_count"], state["model"]), (False, 3, "lokal-test"))
        with self.assertRaises(Exception):
            api.read_digest(file_id, b)

        # Ausgeblendeter Fakt: seine Kennzahl verschwindet, die Auswertung gilt als veraltet.
        self.facts[1]["hidden"] = True
        state = api.read_digest(file_id, a)
        self.assertEqual((state["digest"]["highlights"], state["stale"]), ([], True))
        self.assertEqual(digest.CaseFileDigestService(self.db, a.owner).refresh_reason(
            file_id, settle=digest.timedelta(0), chat_model="lokal-test"), "changed")

    def test_only_the_local_model_may_evaluate(self):
        a = api.Files(self.db, self.users[0])
        file_id = api.create(api.FileInput(title="KFZ"), a)["id"]
        with self.assertRaises(Exception) as caught:
            self.generate(a, file_id, {"headline": "x", "highlights": [], "hints": []}, provider="openai")
        self.assertIn("lokalen Modell", str(caught.exception.detail))
