"""Briefing aus Dossier-Fakten: Zuordnen, Satzprüfung, Anker, Ablauf im Worker."""
import json
import unittest
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import delete, text

from app.db.session import SessionLocal
from app.models.user import User
from app.routers import case_files as api
from app.services import case_file_briefing as briefing
from app.services.note_ai import GenerationPlan
from tests.test_scanner_scan_job_lifecycle import _schema_ready


def fact(key, text, kind="other", label=None, value=None, hidden=False, title="Beitragsrechnung.pdf"):
    return {"key": key, "keys": [key], "text": text, "kind": kind, "label": label, "value": value, "hidden": hidden,
            "sources": [{"id": str(uuid4()), "title": title, "date": "2024-01-01", "page": 1}]}


FACTS = [
    fact("k-frist", "Ihre Kündigung muss uns innerhalb eines Monats zugehen.", label="Kündigungsfrist",
         value="innerhalb eines Monats"),
    fact("k-beitrag", "Ihr Jahresbeitrag ab 01.01.2024 inkl. Steuer 419,10 €", "amount", "Jahresbeitrag", "419,10 €"),
    fact("k-teile", "Nettobetrag Teile 295,15", "amount", "Nettobetrag Teile", "295,15", title="Werkstatt.pdf"),
    fact("k-kunde", "Kundennummer: 1942", "reference"),
    fact("k-weg", "Ausgeblendet 99,00 €", "amount", hidden=True),
]


def section(*sentences):
    return briefing.SectionAnswer.model_validate({"sentences": [{"text": t, "facts": f} for t, f in sentences]})


class PureTest(unittest.TestCase):
    def setUp(self):
        self.by_code = briefing.prepare(FACTS)  # F1 beitrag, F2 teile, F3 kunde, F4 frist

    def test_prepare_skips_hidden_and_puts_amounts_first(self):
        self.assertEqual([f["key"] for f in self.by_code.values()], ["k-beitrag", "k-teile", "k-kunde", "k-frist"])

    def test_assignment_keeps_known_topics_codes_once_and_cleans_titles(self):
        answer = briefing.Assignment.model_validate({"topics": [
            {"topic": "deadlines", "title": "Fristen 2024", "facts": ["F4"]},
            {"topic": "costs", "title": "geld", "facts": ["F1", "f2", "F1", "F9"]},
            {"topic": "weather", "title": "x", "facts": ["F3"]},
            {"topic": "ids", "title": "", "facts": ["F2"]}]})
        topics = briefing.assign(answer, self.by_code)
        self.assertEqual([(t["key"], t["title"], t["codes"]) for t in topics],
                         [("costs", "Geld", ["F1", "F2"]), ("deadlines", "Fristen und Termine", ["F4"])])

    def test_without_answer_facts_follow_their_kind(self):
        topics = briefing.assign(None, self.by_code)
        self.assertEqual([(t["key"], t["codes"]) for t in topics], [("costs", ["F1", "F2"]), ("ids", ["F3"])])

    def test_sentences_need_a_citation_and_supported_numbers(self):
        sentences, rejected = briefing.check_sentences(section(
            ("Der Jahresbeitrag beträgt seit dem 01.01.2024 419,10 € (F1).", ["F1"]),
            ("Für Teile fielen 295,15 an", ["F2"]),
            ("Zusammen sind das 714,25 €.", ["F1", "F2"]),
            ("Die Versicherung ist sehr günstig.", []),
            ("Der Jahresbeitrag beträgt seit dem 01.01.2024 419,10 €.", ["F1"]),
            ("Kurz.", ["F1"])), ["F1", "F2"], self.by_code, "costs")
        self.assertEqual([s["text"] for s in sentences],
                         ["Der Jahresbeitrag beträgt seit dem 01.01.2024 419,10 €.", "Für Teile fielen 295,15 an."])
        self.assertEqual(sentences[0]["fact_keys"], ["k-beitrag"])
        self.assertEqual([(r["text"], r["reason"]) for r in rejected], [
            ("Zusammen sind das 714,25 €.", "„714,25“ steht in keinem Beleg"),
            ("Die Versicherung ist sehr günstig.", "verweist auf keinen Beleg")])

    def test_periods_and_empty_claims_are_rejected(self):
        sentences, rejected = briefing.check_sentences(section(
            ("Der Jahresbeitrag beträgt monatlich 419,10 €.", ["F1"]),
            ("Die Telefonnummer der Werkstatt ist nicht verfügbar.", ["F2"]),
            ("Herr Kundennummer 1942Jan Steinke oe _—Auberg.", ["F3"])), ["F1", "F2", "F3"], self.by_code, "costs")
        self.assertEqual(sentences, [])
        self.assertEqual([r["reason"] for r in rejected],
                         ["„monatlich“ steht in keinem Beleg", "Aussage über eine fehlende Angabe",
                          "unleserlicher Text aus der Texterkennung"])

    def test_repeating_known_values_is_dropped(self):
        sentences, rejected = briefing.check_sentences(section(
            ("Die Kündigung muss innerhalb eines Monats zugehen.", ["F4"]),
            ("Die Frist beträgt innerhalb eines Monats nach Erhalt.", ["F4"])), ["F4"], self.by_code, "deadlines")
        self.assertEqual(len(sentences), 1)
        self.assertEqual(rejected[0]["reason"], "wiederholt schon Gesagtes")

    def test_long_headlines_keep_whole_sentences(self):
        sections = [{"sentences": [{"text": "Der Jahresbeitrag beträgt 419,10 €."}]}]
        long = "Kfz-Versicherung mit 419,10 € Jahresbeitrag. " + "Weitere Einordnung ohne Zahlen hier. " * 8
        headline = briefing.headline_of(briefing.HeadlineAnswer(headline=long), sections)
        self.assertTrue(headline.endswith("."))
        self.assertLessEqual(len(headline), briefing.HEADLINE_CHARS)
        self.assertNotIn("…", headline)

    def test_number_words_count_as_numbers(self):
        sentences, rejected = briefing.check_sentences(section(
            ("Die Kündigungsfrist beträgt drei Monate.", ["F4"])), ["F4"], self.by_code, "deadlines")
        self.assertEqual((sentences, rejected[0]["reason"]), ([], "„drei“ steht in keinem Beleg"))

    def test_anchors_mark_values_and_numbers_without_overlap(self):
        text_ = "Der Jahresbeitrag liegt seit dem 01.01.2024 bei 419,10 €, Teile kosteten 295,15."
        found = [(text_[a["start"]:a["end"]], a["fact_key"])
                 for a in briefing.anchors(text_, [self.by_code["F1"], self.by_code["F2"]])]
        self.assertEqual(found, [("01.01.2024", "k-beitrag"), ("419,10 €", "k-beitrag"), ("295,15", "k-teile")])

    def test_headline_drops_unsupported_numbers(self):
        sections = [{"sentences": [{"text": "Der Jahresbeitrag beträgt 419,10 €."}]}]
        ok = briefing.HeadlineAnswer(headline="Kfz-Versicherung mit 419,10 € Jahresbeitrag (F1).")
        self.assertEqual(briefing.headline_of(ok, sections), "Kfz-Versicherung mit 419,10 € Jahresbeitrag.")
        self.assertEqual(briefing.headline_of(briefing.HeadlineAnswer(headline="Rund 1.000 € Kosten."), sections), "")
        listing = "Versicherung 419,10 €, Kunde 419,10, Termin 419,10, Fall 419,10."
        self.assertEqual(briefing.headline_of(briefing.HeadlineAnswer(headline=listing), sections), "")

    def test_screen_counts_noise_merged_and_hidden(self):
        rows = [{"text": "Beitrag 419,10 €", "confidence": 0.9, "value": "419,10 €", "document_id": "d1"},
                {"text": "Beitrag 419,10 €", "confidence": 0.9, "value": "419,10 €", "document_id": "d2"},
                {"text": "Betrag 0,00 €", "confidence": 0.9, "value": "0,00 €", "document_id": "d2"},
                {"text": "  ", "confidence": 0.9, "value": None, "document_id": "d3"},
                {"text": "Kundennummer 1942", "confidence": 0.9, "value": "1942", "document_id": "d3"}]
        facts = [{"claim_ids": ["a", "b"], "hidden": False}, {"claim_ids": ["c"], "hidden": True}]
        self.assertEqual(briefing.screen(rows, facts), {
            "documents": 3, "statements": 5, "noise": 2, "merged": 1, "hidden": 1, "facts": 1})

    def test_flow_counts_facts_per_document_and_topic(self):
        a, b = {"id": "d1", "title": "Beitrag.pdf", "date": "2024-01-01"}, {"id": "d2", "title": "Werkstatt.pdf", "date": "2026-02-12"}
        visible = {"k1": {"key": "k1", "sources": [a]}, "k2": {"key": "k2", "sources": [a, b]},
                   "k3": {"key": "k3", "sources": [b]}}
        view = {"sections": [{"key": "costs", "fact_keys": ["k1", "k2", "gone"]}, {"key": "ids", "fact_keys": ["k3"]}]}
        flow = briefing.flow_of(view, visible)
        self.assertEqual([(d["id"], d["facts"]) for d in flow["documents"]], [("d1", 2), ("d2", 2)])
        self.assertEqual([(l["document_id"], l["section"], l["count"]) for l in flow["links"]],
                         [("d1", "costs", 2), ("d2", "costs", 1), ("d2", "ids", 1)])
        self.assertIsNone(briefing.flow_of({"sections": []}, visible))

    def test_view_hides_sentences_of_hidden_facts(self):
        content = {"headline": "Jahresbeitrag 419,10 €.", "sections": [
            {"key": "costs", "title": "Kosten", "sentences": [
                {"text": "Der Jahresbeitrag beträgt 419,10 €.", "fact_keys": ["k-beitrag"],
                 "anchors": [{"start": 26, "end": 34, "fact_key": "k-beitrag"}]},
                {"text": "Teile kosteten 295,15.", "fact_keys": ["k-teile"], "anchors": []}]}]}
        view = briefing.CaseFileBriefingService._view(content, {"k-teile": {}})
        self.assertEqual([s["text"] for s in view["sections"][0]["sentences"]], ["Teile kosteten 295,15."])
        self.assertEqual(view["headline"], "")


def plan(provider="ollama"):
    return GenerationPlan(provider=provider, model="lokal-test", system_prompt="", user_prompt="", api_key="",
                          base_url="http://ollama", timeout_seconds=30, max_output_tokens=900, temperature=.2,
                          local_only=True)


def answers(plan_):
    """Antworten der Test-KI je Schritt (erkannt am Schema)."""
    if plan_.json_schema is briefing.ASSIGN_SCHEMA:
        payload = {"topics": [{"topic": "costs", "title": "", "facts": ["F1", "F2"]},
                              {"topic": "deadlines", "title": "", "facts": ["F4"]}]}
    elif plan_.json_schema is briefing.HEADLINE_SCHEMA:
        payload = {"headline": "Kfz-Versicherung mit 419,10 € Jahresbeitrag."}
    elif "Thema „Kosten und Zahlungen“" in plan_.system_prompt:
        payload = {"sentences": [{"text": "Der Jahresbeitrag beträgt 419,10 €.", "facts": ["F1"]},
                                 {"text": "Insgesamt sind das 714,25 €.", "facts": ["F1", "F2"]}]}
    else:
        payload = {"sentences": [{"text": "Eine Kündigung muss innerhalb eines Monats zugehen.", "facts": ["F4"]}]}
    return iter([json.dumps({"type": "delta", "text": json.dumps(payload)}), json.dumps({"type": "done"})])


@unittest.skipUnless(_schema_ready(), "Isolated PostgreSQL schema required")
class BriefingIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.db = SessionLocal()
        self.users = [User(username=f"case-briefing-{uuid4().hex}", password_hash="x") for _ in range(2)]
        self.db.add_all(self.users)
        self.db.commit()
        self.ids = [user.id for user in self.users]
        self.addCleanup(self.cleanup_rows)
        self.facts = [dict(item) for item in FACTS]
        for target, kwargs in (
            ("app.services.case_file_briefing.CaseFileFactsService._facts", {"side_effect": lambda *_: ([], self.facts)}),
            ("app.services.case_file_briefing.SettingsService", {}),
            ("app.services.case_file_briefing.NoteAIService", {}),
        ):
            patcher = patch(target, **kwargs)
            mocked = patcher.start()
            self.addCleanup(patcher.stop)
            if target.endswith("SettingsService"):
                mocked.return_value.get_settings.return_value.ollama.chat_model = "lokal-test"
            if target.endswith("NoteAIService"):
                self.ai = mocked.return_value
                self.ai.prepare.return_value = plan()
                self.ai.stream.side_effect = answers

    def cleanup_rows(self):
        self.db.rollback()
        self.db.execute(delete(User).where(User.id.in_(self.ids)))
        self.db.commit()
        self.db.close()

    def file(self, user=0):
        files = api.Files(self.db, self.users[user])
        return files, api.create(api.FileInput(title="KFZ"), files)["id"]

    def test_request_then_worker_run_writes_a_checked_briefing(self):
        files, file_id = self.file()
        self.assertEqual(api.read_briefing(file_id, files)["briefing"], None)
        state = api.request_briefing(file_id, files)
        self.assertEqual(state["status"], "requested")
        self.assertEqual(briefing.next_requested(self.db)[1:], (file_id, "requested"))

        service = briefing.CaseFileBriefingService(self.db, self.users[0].id)
        state = service.generate(file_id)
        self.assertEqual(state["status"], "idle")
        self.assertEqual(state["briefing"]["headline"], "Kfz-Versicherung mit 419,10 € Jahresbeitrag.")
        self.assertEqual([(s["title"], [x["text"] for x in s["sentences"]]) for s in state["briefing"]["sections"]], [
            ("Kosten und Zahlungen", ["Der Jahresbeitrag beträgt 419,10 €."]),
            ("Fristen und Termine", ["Eine Kündigung muss innerhalb eines Monats zugehen."])])
        self.assertEqual(state["briefing"]["rejected"][0]["reason"], "„714,25“ steht in keinem Beleg")
        self.assertEqual(state["evidence"]["k-beitrag"]["sources"][0]["title"], "Beitragsrechnung.pdf")
        self.assertEqual({(l["section"], l["count"]) for l in state["flow"]["links"]},
                         {("costs", 1), ("deadlines", 1)})
        self.assertEqual(sum(l["count"] for l in state["flow"]["links"]), 3)
        counted = state["briefing"]["screen"]
        self.assertEqual(counted["facts"], state["fact_count"])
        self.assertGreaterEqual(counted["statements"], counted["facts"] + counted["noise"] + counted["merged"])
        self.assertEqual((state["stale"], state["fact_count"], state["model"]), (False, 4, "lokal-test"))
        self.assertIsNone(briefing.next_requested(self.db))
        with self.assertRaises(Exception):
            api.read_briefing(file_id, api.Files(self.db, self.users[1]))

        # Ausgeblendeter Fakt: sein Satz verschwindet sofort, das Briefing gilt als veraltet.
        self.facts[1]["hidden"] = True
        state = api.read_briefing(file_id, files)
        self.assertEqual([s["title"] for s in state["briefing"]["sections"]], ["Fristen und Termine"])
        self.assertTrue(state["stale"])
        self.assertEqual(service.refresh_reason(file_id, settle=briefing.timedelta(0), chat_model="lokal-test"),
                         "changed")

    def test_request_during_a_run_is_kept_for_afterwards(self):
        files, file_id = self.file()
        service = briefing.CaseFileBriefingService(self.db, self.users[0].id)

        def stream(plan_):
            if plan_.json_schema is briefing.HEADLINE_SCHEMA:
                api.request_briefing(file_id, api.Files(SessionLocal(), self.users[0]))
            return answers(plan_)

        self.ai.stream.side_effect = stream
        self.assertEqual(service.generate(file_id)["status"], "requested")

    def test_failure_is_shown_and_orphans_are_recovered(self):
        files, file_id = self.file()
        self.ai.stream.side_effect = lambda _plan: iter([json.dumps({"type": "error", "message": "Ollama weg"})])
        with self.assertRaises(Exception):
            briefing.CaseFileBriefingService(self.db, self.users[0].id).generate(file_id)
        state = api.read_briefing(file_id, files)
        self.assertEqual((state["status"], state["error"]), ("failed", "Die KI hat keinen belegten Satz geliefert. "
                                                                       "Bitte erneut versuchen."))
        self.db.execute(text("UPDATE case_file_briefings SET status='running', heartbeat_at=now()-interval '1 hour' "
                             "WHERE file_id=:id"), {"id": file_id})
        self.db.commit()
        briefing.recover_orphans(self.db)
        self.assertEqual(api.read_briefing(file_id, files)["status"], "failed")

    def test_only_the_local_model_may_write(self):
        files, file_id = self.file()
        self.ai.prepare.return_value = plan("openai")
        with self.assertRaises(Exception) as caught:
            api.request_briefing(file_id, files)
        self.assertIn("lokalen Modell", str(caught.exception.detail))
