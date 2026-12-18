import json
import unittest
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from unittest.mock import MagicMock, patch

from app.core.errors import BadRequestError
from app.services import case_file_summary as summary
from app.services.note_ai import GenerationPlan, NoteAIProviderError


def plan(provider="ollama"):
    return GenerationPlan(provider=provider, model="lokal", system_prompt="system", user_prompt="user",
                          api_key="", base_url="http://ollama", timeout_seconds=30, max_output_tokens=900,
                          temperature=.7, local_only=provider == "ollama")


def answer(text="Kurz gesagt.", items=()):
    payload = {"summary": text, "open_items": [{"text": t, "refs": r} for t, r in items]}
    return iter([json.dumps({"type": "delta", "text": json.dumps(payload)}), json.dumps({"type": "done"})])


def doc(day, title="Brief.pdf", **extra):
    return dict(dict(id=uuid.uuid4(), title=title, document_date=day, document_type="Bescheid", sender="Stadt Kiel",
                     amount=None, currency=None, ai_summary="", excerpt="", updated_at=datetime(2025, 1, 1)), **extra)


class EntryTest(unittest.TestCase):
    def test_documents_are_chronological_with_preferred_summary_and_without_suffix(self):
        late = doc(date(2025, 9, 25), "Verwarnung.pdf", ai_summary="Verwarnung über 55 €", excerpt="OCR egal",
                   amount=Decimal("55"), currency="EUR")
        early = doc(date(2023, 1, 25), "Anhörung.pdf", excerpt="Bitte äußern Sie sich")
        undated = doc(None, "Notizzettel.pdf")
        entries = summary.build_entries([late, undated, early], [], [])
        self.assertEqual([e.document_id for e in entries], [str(early["id"]), str(late["id"]), str(undated["id"])])
        self.assertTrue(entries[0].line.startswith("D1 · 25.01.2023 · Stadt Kiel · Bescheid · Anhörung"))
        self.assertIn("Textauszug: Bitte äußern Sie sich", entries[0].line)
        self.assertIn("55.00 EUR", entries[1].line)
        self.assertIn("Kurzfassung: Verwarnung über 55 €", entries[1].line)
        self.assertNotIn("OCR egal", entries[1].line)
        self.assertNotIn(".pdf", entries[1].line)
        self.assertIn("ohne Datum", entries[2].line)
        self.assertIn("Kein Text erkannt.", entries[2].line)

    def test_events_and_notes_get_their_own_codes(self):
        events = [{"id": uuid.uuid4(), "title": "Widerspruch", "occurred_on": date(2024, 2, 1), "body": "per Post"}]
        notes = [{"id": uuid.uuid4(), "title": "Telefonat", "text": "Rückruf zugesagt",
                  "created_at": datetime(2024, 3, 1, tzinfo=timezone.utc)}]
        entries = summary.build_entries([], events, notes)
        self.assertEqual([e.code for e in entries], ["E1", "N1"])
        self.assertIsNone(entries[0].document_id)
        self.assertIn("Ereignis: Widerspruch", entries[0].line)
        self.assertIn("Rückruf zugesagt", entries[1].line)

    def test_chunks_keep_entries_whole(self):
        lines = ["a" * 50, "b" * 50, "c" * 50]
        parts = summary.chunk(lines, limit=110)
        self.assertEqual(parts, ["a" * 50 + "\n\n" + "b" * 50, "c" * 50])


class DueDateTest(unittest.TestCase):
    def entries(self):
        return summary.build_entries([doc(date(2026, 12, 10), id="doc-2", ai_summary="Bußgeld 80 EUR, zahlbar bis 05.01.2027."),
                                      doc(date(2025, 10, 22), id="doc-1", ai_summary="Zahlbar innerhalb einer Woche ab Zugang.")],
                                     [], [])

    def resolve(self, *items):
        return summary.resolve(summary.Answer.model_validate({"summary": "Stand.", "open_items": list(items)}), self.entries())

    def test_due_date_from_source_is_kept_and_removed_from_text(self):
        result = self.resolve({"text": "80 € überweisen – bis 05.01.2027.", "refs": ["D2"], "due": "5.1.2027"})
        self.assertEqual(result["open_items"][0]["due"], "2027-01-05")
        self.assertEqual(result["open_items"][0]["text"], "80 € überweisen.")

    def test_invented_due_date_is_dropped(self):
        result = self.resolve({"text": "55 € überweisen.", "refs": ["D1"], "due": "29.10.2025"},
                              {"text": "Unsinn prüfen.", "refs": [], "due": "kein Datum"})
        self.assertEqual([item["due"] for item in result["open_items"]], [None, None])

    def test_due_date_is_taken_from_text_when_the_field_is_empty(self):
        result = self.resolve({"text": "80 € überweisen bis zum 05.01.2027.", "refs": ["D2"], "due": None})
        self.assertEqual(result["open_items"][0], {"text": "80 € überweisen.", "documents": ["doc-2"], "due": "2027-01-05"})

    def test_computed_dates_are_removed_from_text_and_summary(self):
        result = summary.resolve(summary.Answer.model_validate({
            "summary": "Einspruch ist bis zum 25.12.2026 möglich, zahlbar bis 05.01.2027.",
            "open_items": [{"text": "Einspruch einlegen – bis 25.12.2026.", "refs": ["D2"], "due": None}],
        }), self.entries())
        self.assertEqual(result["summary"], "Einspruch ist möglich, zahlbar bis 05.01.2027.")
        self.assertEqual(result["open_items"][0]["text"], "Einspruch einlegen.")

    def test_due_date_must_come_from_the_referenced_entry(self):
        result = self.resolve({"text": "55 € überweisen.", "refs": ["D1"], "due": "05.01.2027"})
        self.assertIsNone(result["open_items"][0]["due"])


class SettledTest(unittest.TestCase):
    def test_item_is_dropped_when_a_later_event_settles_its_letter(self):
        documents = [doc(date(2025, 1, 14), id="doc-1", title="Verwarnung 14.01.2025.pdf", amount=Decimal("35"), currency="EUR"),
                     doc(date(2025, 10, 22), id="doc-2", amount=Decimal("55"), currency="EUR")]
        events = [dict(id="e1", title="Verwarnungsgeld 14.01.2025 überwiesen", occurred_on=date(2025, 1, 20), body="")]
        entries = summary.build_entries(documents, events, [])
        result = summary.resolve(summary.Answer.model_validate({"summary": "Stand.", "open_items": [
            {"text": "35 € zahlen, zahlbar bis 28.01.2025.", "refs": ["D1"], "due": None},
            {"text": "55 € zahlen.", "refs": ["D2"], "due": None},
        ]}), entries)
        self.assertEqual([item["documents"] for item in result["open_items"]], [["doc-2"]])

    def test_amount_alone_also_settles_but_an_earlier_event_does_not(self):
        documents = [doc(date(2025, 3, 1), id="doc-1", amount=Decimal("212.50"), currency="EUR")]
        later = [dict(id="e1", title="212,50 € bezahlt", occurred_on=date(2025, 3, 5), body="")]
        earlier = [dict(id="e1", title="212,50 € bezahlt", occurred_on=date(2025, 2, 1), body="")]
        item = {"summary": "Stand.", "open_items": [{"text": "Nachzahlung leisten.", "refs": ["D1"], "due": None}]}
        for events, expected in ((later, 0), (earlier, 1)):
            result = summary.resolve(summary.Answer.model_validate(item), summary.build_entries(documents, events, []))
            self.assertEqual(len(result["open_items"]), expected)

    def test_negated_partial_and_ambiguous_payments_leave_items_open(self):
        documents = [doc(date(2025, 3, 1), id="doc-1", amount=Decimal("212.50"), currency="EUR")]
        answer = summary.Answer(summary="Stand.", open_items=[summary.OpenItem(text="Rechnung bezahlen", refs=["D1"])])
        for event_title in ("212,50 € noch nicht bezahlt", "212,50 € teilweise bezahlt", "212,50 € bezahlt?"):
            events = [dict(id="e1", title=event_title, occurred_on=date(2025, 3, 5), body="")]
            self.assertEqual(len(summary.resolve(answer, summary.build_entries(documents, events, []))["open_items"]), 1)
        documents.append(doc(date(2025, 3, 2), id="doc-2", amount=Decimal("212.50"), currency="EUR"))
        events = [dict(id="e1", title="212,50 € bezahlt", occurred_on=date(2025, 3, 5), body="")]
        self.assertEqual(len(summary.resolve(answer, summary.build_entries(documents, events, []))["open_items"]), 1)

class LeadSentenceTest(unittest.TestCase):
    def test_first_sentence_skips_dates_ordinals_and_abbreviations(self):
        text = "Seit dem 15. Januar 2025 läuft z. B. ein Verfahren über 80 EUR. Zuletzt kam am 10.12.2026 ein Bescheid."
        self.assertEqual(summary.lead_sentence(text), "Seit dem 15. Januar 2025 läuft z. B. ein Verfahren über 80 EUR.")

    def test_long_sentence_is_shortened_at_a_word(self):
        lead = summary.lead_sentence("Wort " * 80)
        self.assertLessEqual(len(lead), summary.LEAD_CHARS + 2)
        self.assertTrue(lead.endswith(" …"))


class ResolveTest(unittest.TestCase):
    def test_only_codes_of_this_file_become_documents(self):
        entries = [summary.Entry("D1", "", "doc-1"), summary.Entry("D2", "", "doc-2"), summary.Entry("E1", "")]
        result = summary.resolve(summary.Answer.model_validate({
            "summary": "Es gab zwei Verwarnungen (D1, D2) und einen Widerspruch E1.",
            "open_items": [{"text": "Zahlung offen (D2)", "refs": ["D2", "d1", "D99", "E1", "Dokument D2"]},
                           {"text": "Zahlung offen", "refs": []},
                           {"text": "Zahlung offen", "refs": ["D1", "D2"]},
                           {"text": "Frist: Verwarnungsgeld D1", "refs": []},
                           {"text": "Zweiter", "refs": []}, {"text": "Dritter fällt weg", "refs": []}],
        }), entries)
        self.assertEqual(result["summary"], "Es gab zwei Verwarnungen und einen Widerspruch.")
        self.assertEqual(result["open_items"], [
            {"text": "Zahlung offen", "documents": ["doc-2", "doc-1"], "due": None},
            # Kürzel im Text zählen als Beleg und verschwinden aus dem Text.
            {"text": "Frist: Verwarnungsgeld", "documents": ["doc-1"], "due": None},
            {"text": "Zweiter", "documents": [], "due": None},
        ])

    def test_sources_are_one_timeline(self):
        events = [{"id": uuid.uuid4(), "title": "Überwiesen", "occurred_on": date(2025, 1, 20), "body": ""}]
        entries = summary.build_entries([doc(date(2025, 1, 14)), doc(date(2025, 10, 22))], events, [])
        self.assertEqual([e.code for e in entries], ["D1", "E1", "D2"])


class ServiceTest(unittest.TestCase):
    def setUp(self):
        ai_patch = patch("app.services.case_file_summary.NoteAIService")
        self.ai = ai_patch.start().return_value
        self.addCleanup(ai_patch.stop)
        settings_patch = patch("app.services.case_file_summary.SettingsService")
        settings_patch.start().return_value.get_settings.return_value.ollama.chat_model = "qwen2.5:7b"
        self.addCleanup(settings_patch.stop)
        self.ai.prepare.return_value = plan()
        self.ai.stream.return_value = answer("Alles erledigt.", [("Frist am 1.2.", ["D1"])])
        self.db = MagicMock()
        self.service = summary.CaseFileSummaryService(self.db, uuid.uuid4())
        self.file = {"id": uuid.uuid4(), "title": "KFZ", "description": "", "starts_on": None, "ends_on": None}
        self.documents = [doc(date(2025, 1, 1), ai_summary="Bescheid")]
        self.service.sources = MagicMock(return_value=(self.file, self.documents, [], []))
        self.service.read = MagicMock(return_value={"summary": "Alles erledigt."})

    def test_generation_is_local_only_and_stores_resolved_content(self):
        result = self.service.generate(self.file["id"])
        self.assertEqual(result, {"summary": "Alles erledigt."})
        request = self.ai.prepare.call_args.args[0]
        self.assertTrue(request.document_context.strip())  # erzwingt das lokale Modell
        prepared = self.ai.stream.call_args.args[0]
        self.assertEqual((prepared.json_schema, prepared.system_prompt), (summary.SCHEMA, summary.SYSTEM_PROMPT))
        self.assertLessEqual(prepared.temperature, .2)
        # Lokales Wissensmodell mit ausreichendem Kontextfenster und Zeitbudget.
        self.assertEqual((prepared.model, prepared.num_ctx, prepared.fallback_model), ("qwen2.5:7b", summary.NUM_CTX, ""))
        self.assertGreaterEqual(prepared.timeout_seconds, summary.MIN_TIMEOUT_SECONDS)
        self.assertIn("D1 · 01.01.2025 ·", prepared.user_prompt)
        insert = next(call for call in self.db.execute.call_args_list if "INSERT INTO case_file_summaries" in str(call.args[0]))
        stored = json.loads(insert.args[1]["content"])
        self.assertEqual(stored["open_items"], [{"text": "Frist am 1.2.", "documents": [str(self.documents[0]["id"])], "due": None}])
        self.assertEqual(insert.args[1]["sources"], [str(self.documents[0]["id"])])
        # Vor dem langen KI-Aufruf wird die Lesetransaktion beendet.
        self.assertGreaterEqual(self.db.commit.call_count, 2)

    def test_cloud_provider_is_refused(self):
        self.ai.prepare.return_value = plan("anthropic")
        with self.assertRaises(NoteAIProviderError):
            self.service.generate(self.file["id"])
        self.ai.stream.assert_not_called()

    def test_empty_file_is_rejected_without_ai_call(self):
        self.service.sources.return_value = (self.file, [], [], [])
        with self.assertRaises(BadRequestError):
            self.service.generate(self.file["id"])
        self.ai.prepare.assert_not_called()

    def test_invalid_answer_is_reported(self):
        self.ai.stream.return_value = iter([json.dumps({"type": "delta", "text": "kein JSON"}), json.dumps({"type": "done"})])
        with self.assertRaises(NoteAIProviderError):
            self.service.generate(self.file["id"])

    def test_large_file_is_reduced_without_dropping_entries(self):
        self.documents[:] = [doc(date(2020, 1, 1 + i), ai_summary=f"MARKE{i} " + "x" * 1100) for i in range(25)]
        prompts = []

        def stream(prepared):
            prompts.append(prepared.user_prompt)
            return answer("Teilstand", [("Offen", ["D3"])])
        self.ai.stream.side_effect = stream
        self.service.generate(self.file["id"])
        partial = "".join(prompt for prompt in prompts[:-1])
        for i in range(25):
            self.assertIn(f"MARKE{i} ", partial)
        self.assertGreater(len(prompts), 2)
        self.assertIn("Teilstand", prompts[-1])
        self.assertNotIn(summary.PARTIAL_NOTE, prompts[-1])


if __name__ == "__main__":
    unittest.main()
