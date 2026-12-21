"""Lauf „Fakten entnehmen“: Stücke, Statusbuch, Wiederholung und Übernahme in die Wissensbasis."""
import hashlib
import json
import unittest
import uuid
from types import SimpleNamespace
from unittest import mock

import httpx
from sqlalchemy import delete, text

from app.db.session import SessionLocal
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.user import User
from app.services import wiki_extraction, wiki_quotes
from app.services.wiki import WikiService
from tests.test_scanner_scan_job_lifecycle import _schema_ready


def chunk(index, body, page=1):
    return SimpleNamespace(id=uuid.uuid4(), text=body, chunk_index=index, page_from=page, page_to=page)


def answer(*quotes, chunk_id="C1"):
    claims = [{"stable_key": "fakt", "subject": None, "confidence": 0.95, "chunk_id": chunk_id, "quote": quote}
              for quote in quotes]
    response = mock.Mock()
    response.raise_for_status.return_value = None
    response.json.return_value = {"response": json.dumps({"claims": claims})}
    return response


SETTINGS = SimpleNamespace(
    wiki=SimpleNamespace(enabled=True, llm_claim_extraction=True),
    ollama=SimpleNamespace(enabled=True, model="test-modell", base_url="http://ollama.test", timeout_seconds=90),
)


class PartsTest(unittest.TestCase):
    def test_parts_hold_at_most_part_chars_and_the_document_is_read_up_to_the_limit(self):
        chunks = [chunk(index, "x" * 1000) for index in range(20)]
        parts = wiki_extraction.extraction_parts(chunks)
        self.assertEqual([len(part) for part in parts], [4, 4, 4, 2])
        self.assertEqual(parts[0][0].chunk_index, 0)
        self.assertEqual(wiki_extraction.extraction_parts([chunk(0, "   ")]), [])

    def test_each_part_is_one_call_with_short_ids_and_a_generous_time_limit(self):
        first, second = chunk(0, "Miete 950,00 EUR monatlich. " + "a" * 3990), chunk(1, "Kaution 2.850,00 EUR.")
        service = wiki_extraction.WikiClaimExtractionService(base_url="http://ollama.test", model="m", timeout_seconds=90)
        document = SimpleNamespace(id=uuid.uuid4(), display_name="Mietvertrag", original_filename="m.pdf")
        with mock.patch.object(wiki_extraction.httpx, "post", side_effect=[
            answer("Miete 950,00 EUR monatlich."), answer("Kaution 2.850,00 EUR.")]) as post:
            result = service.extract(document, [first, second])
        self.assertTrue(result.ok)
        # Gleicher Schlüssel aus zwei Antworten: beide Fakten bleiben, unterscheidbar.
        self.assertEqual([claim.stable_key for claim in result.claims], ["llm-fakt", "llm-fakt-2"])
        self.assertEqual([claim.evidence[0].chunk_id for claim in result.claims], [first.id, second.id])
        self.assertEqual(post.call_count, 2)
        payload = post.call_args.kwargs["json"]
        self.assertIn('id="C1"', payload["prompt"])
        self.assertNotIn(str(second.id), payload["prompt"])
        self.assertEqual(payload["options"]["num_ctx"], wiki_extraction.NUM_CTX)
        self.assertGreaterEqual(post.call_args.kwargs["timeout"], 300)

    def test_one_failed_part_fails_the_document_with_a_plain_reason(self):
        service = wiki_extraction.WikiClaimExtractionService(base_url="http://ollama.test", model="m", timeout_seconds=90)
        document = SimpleNamespace(id=uuid.uuid4(), display_name="Brief", original_filename="b.pdf")
        with mock.patch.object(wiki_extraction.httpx, "post", side_effect=httpx.ReadTimeout("slow")):
            result = service.extract(document, [chunk(0, "Text")])
        self.assertEqual((result.ok, result.claims, result.error), (False, (), "Zeitüberschreitung des lokalen Modells"))


class LabelValueTest(unittest.TestCase):
    def parse(self, item, chunk_text):
        part = chunk(0, chunk_text)
        response = {"claims": [{"stable_key": "k", "chunk_id": "C1", "confidence": 0.9, **item}]}
        return wiki_extraction.parse_wiki_extraction_response(json.dumps(response), document_id=uuid.uuid4(),
                                                              chunks_by_id={"C1": part})

    def test_label_and_verbatim_value_are_kept(self):
        [claim] = self.parse({"quote": "Kiel 2120 vom - bis01.01.2021 - 31.12.2021", "label": "Versicherungszeitraum",
                              "value": "01.01.2021 - 31.12.2021"}, "Kiel 2120 vom - bis01.01.2021 - 31.12.2021 Ende")
        self.assertEqual((claim.label, claim.object_text, claim.predicate),
                         ("Versicherungszeitraum", "01.01.2021 - 31.12.2021", "source_quote"))
        self.assertEqual(claim.text, "Kiel 2120 vom - bis01.01.2021 - 31.12.2021")

    def test_glued_ocr_words_still_match_and_invented_values_are_dropped(self):
        quote = "Zahlbar bis01.02.2024 ohne Abzug"
        [glued] = self.parse({"quote": quote, "label": "Fälligkeit", "value": "bis 01.02.2024"}, quote)
        self.assertEqual(glued.object_text, "bis 01.02.2024")
        [invented] = self.parse({"quote": quote, "label": "Fälligkeit", "value": "15.02.2024"}, quote)
        self.assertIsNone(invented.object_text)

    def test_long_labels_or_labels_with_digits_are_dropped(self):
        quote = "Beitrag 2024: 419,10 EUR"
        [long_label] = self.parse({"quote": quote, "label": "Der neue Beitrag für das Jahr", "value": "419,10 EUR"}, quote)
        [digits] = self.parse({"quote": quote, "label": "Beitrag 2024", "value": "419,10 EUR"}, quote)
        self.assertEqual((long_label.label, digits.label), (None, None))
        self.assertEqual(digits.object_text, "419,10 EUR")

    def test_prompt_asks_for_label_and_value(self):
        document = SimpleNamespace(id=uuid.uuid4(), display_name="Brief", original_filename="b.pdf")
        payload, _ = wiki_extraction.build_wiki_extraction_payload(document, [chunk(0, "Text")], model="m")
        self.assertIn('"label"', payload["prompt"])
        self.assertIn('"value"', payload["prompt"])
        self.assertEqual(wiki_extraction.WIKI_EXTRACTION_PROMPT_VERSION, "source-claims-v4")


@unittest.skipUnless(_schema_ready(), "Isolated PostgreSQL schema required")
class QuoteLaneIntegrationTest(unittest.TestCase):
    QUOTE = "Die Kündigungsfrist beträgt drei Monate zum Quartalsende."

    def setUp(self):
        self.db = SessionLocal()
        self.user = User(username=f"wiki-quotes-{uuid.uuid4().hex}", password_hash="x")
        self.db.add(self.user)
        self.db.commit()
        self.owner = self.user.id
        self.addCleanup(self.cleanup)
        patcher = mock.patch.object(wiki_quotes, "SettingsService")
        patcher.start().return_value.get_settings.return_value = SETTINGS
        self.addCleanup(patcher.stop)
        # Einbettungen sind Zusatz; im Test ohne KI-Dienst sofort überspringen.
        embeddings = mock.patch("app.services.wiki_search.EmbeddingService")
        embeddings.start().return_value.embed_texts.side_effect = RuntimeError("offline")
        self.addCleanup(embeddings.stop)

    def cleanup(self):
        self.db.rollback()
        # Der Wiki-Verlauf ist nur anhängbar; Testdaten gehen mit dem Benutzer.
        self.db.execute(delete(User).where(User.id == self.owner))
        self.db.commit()
        self.db.close()

    def document(self):
        body = f"Mietvertrag. {self.QUOTE} Ende."
        document = Document(owner_id=self.owner, original_filename="vertrag.pdf", status="imported",
                            ocr_status="not_started", text_source="none", embedding_status="done", text_hash="v1")
        self.db.add(document)
        self.db.flush()
        self.db.add(DocumentChunk(doc_id=document.id, chunk_index=0, page_from=1, page_to=1, text=body,
                                  char_len=len(body), content_hash=hashlib.sha256(body.encode()).hexdigest()))
        self.db.commit()
        return document.id

    def status(self, document_id):
        return self.db.execute(text("SELECT status, attempts, last_error, quote_count FROM wiki_quote_extractions "
                                    "WHERE document_id=:id"), {"id": document_id}).first()

    def run_extract(self, document_id, effect):
        with mock.patch.object(wiki_extraction.httpx, "post", side_effect=effect):
            return wiki_quotes.extract(self.db, self.owner, document_id)

    def next(self, **kwargs):
        return wiki_quotes.next_document(self.db, owner_id=self.owner, **kwargs)

    def test_failures_wait_and_count_success_lands_in_the_knowledge_base(self):
        document_id = self.document()
        self.assertEqual(self.next(), (self.owner, document_id))

        result = self.run_extract(document_id, httpx.ConnectError("down"))
        self.assertEqual(result, {"status": "failed", "quotes": 0, "error": "Lokales Modell nicht erreichbar"})
        self.assertEqual(tuple(self.status(document_id)[:3]), ("failed", 1, "Lokales Modell nicht erreichbar"))
        # Gescheitert: erst nach der Wartezeit wieder dran – „Jetzt ausführen“ sofort.
        self.assertIsNone(self.next())
        self.assertEqual(self.next(force=True), (self.owner, document_id))
        self.run_extract(document_id, httpx.ReadTimeout("slow"))
        self.assertEqual(self.status(document_id)[1], 2)

        result = self.run_extract(document_id, [answer(self.QUOTE)])
        self.assertEqual(result["status"], "ok")
        self.assertIsNotNone(self.db.execute(text("SELECT duration_seconds FROM wiki_quote_extractions "
                                                  "WHERE document_id=:id"), {"id": document_id}).scalar())
        self.assertEqual(tuple(self.status(document_id)), ("ok", 0, None, 1))
        quotes = self.db.execute(text("SELECT text FROM wiki_claims WHERE source_document_id=:id "
                                      "AND predicate='source_quote' AND status='active'"), {"id": document_id}).scalars().all()
        self.assertEqual(quotes, [self.QUOTE])
        self.assertIsNone(self.next(force=True))

        # Neuer Text: wieder offen. Ein neuer Wissensaufbau ohne KI vergisst den Status.
        self.db.execute(text("UPDATE documents SET text_hash='v2' WHERE id=:id"), {"id": document_id})
        self.db.commit()
        self.assertEqual(self.next(), (self.owner, document_id))
        WikiService(self.db, self.owner).refresh_document(document_id)
        self.assertIsNone(self.status(document_id))

    def test_an_older_prompt_version_evaluates_again(self):
        document_id = self.document()
        wiki_quotes.record(self.db, owner_id=self.owner, document_id=document_id, status="ok", text_hash="v1",
                           model="test-modell")
        self.db.commit()
        self.assertIsNone(self.next())
        self.assertEqual(wiki_quotes.request(self.db, self.owner, [document_id]), 0)
        self.db.execute(text("UPDATE wiki_quote_extractions SET prompt_version='source-claims-v3' WHERE document_id=:id"),
                        {"id": document_id})
        self.db.commit()
        self.assertEqual(self.next(), (self.owner, document_id))
        self.assertEqual(wiki_quotes.request(self.db, self.owner, [document_id]), 1)
        self.db.rollback()

    def test_after_three_failures_only_a_new_model_tries_again(self):
        document_id = self.document()
        wiki_quotes.record(self.db, owner_id=self.owner, document_id=document_id, status="failed", text_hash="v1",
                           model="test-modell", error="x")
        self.db.execute(text("UPDATE wiki_quote_extractions SET attempts=3 WHERE document_id=:id"), {"id": document_id})
        self.db.commit()
        self.assertIsNone(self.next(force=True))
        self.db.execute(text("UPDATE wiki_quote_extractions SET model='altes-modell' WHERE document_id=:id"),
                        {"id": document_id})
        self.db.commit()
        self.assertEqual(self.next(force=True), (self.owner, document_id))
        self.run_extract(document_id, httpx.ReadTimeout("slow"))
        # Modellwechsel zählt neu.
        self.assertEqual(self.status(document_id)[1], 1)

    def test_requested_documents_go_first_even_after_exhausted_attempts(self):
        exhausted, fresh, done = self.document(), self.document(), self.document()
        wiki_quotes.record(self.db, owner_id=self.owner, document_id=exhausted, status="failed", text_hash="v1",
                           model="test-modell", error="x")
        self.db.execute(text("UPDATE wiki_quote_extractions SET attempts=3 WHERE document_id=:id"), {"id": exhausted})
        wiki_quotes.record(self.db, owner_id=self.owner, document_id=done, status="ok", text_hash="v1",
                           model="test-modell")
        self.db.commit()
        # Bei einer Suche nach Anfragen allein bleibt der automatische Rückstand liegen.
        self.assertIsNone(self.next(requested_only=True))
        self.assertEqual(self.next(), (self.owner, fresh))

        # Schon ausgewertete Dokumente werden nicht angefordert.
        self.assertEqual(wiki_quotes.request(self.db, self.owner, [exhausted, done]), 1)
        self.db.commit()
        self.assertTrue(wiki_quotes.has_requests(self.db))
        self.assertEqual(self.next(requested_only=True), (self.owner, exhausted))
        self.assertEqual(self.next(), (self.owner, exhausted), "angefordert vor allen anderen")
        self.assertEqual(self.next(include_requested=False), (self.owner, fresh))

        # Der Versuch erledigt die Anforderung – auch wenn er scheitert.
        self.run_extract(exhausted, httpx.ReadTimeout("slow"))
        self.assertIsNone(self.next(requested_only=True))
        self.assertEqual(self.next(), (self.owner, fresh))
        self.assertEqual(self.status(exhausted)[1], 4)

    def test_switched_off_extraction_does_nothing(self):
        self.document()
        off = SimpleNamespace(wiki=SETTINGS.wiki, ollama=SimpleNamespace(**{**vars(SETTINGS.ollama), "enabled": False}))
        with mock.patch.object(wiki_quotes, "SettingsService") as service:
            service.return_value.get_settings.return_value = off
            self.assertIsNone(self.next(force=True))
            self.assertEqual(wiki_quotes.unavailable(off), "Die lokale KI ist ausgeschaltet.")

    def test_manual_round_preserves_completed_work_and_recovers_pending_requests(self):
        pending, done = self.document(), self.document()
        wiki_quotes.record(self.db, owner_id=self.owner, document_id=done, status="ok", text_hash="v1",
                           model="test-modell")
        self.assertTrue(wiki_quotes.request_open(self.db, SETTINGS))
        self.db.execute(text("UPDATE wiki_quote_requests SET started_at = now() WHERE document_id = :id"), {"id": pending})
        self.db.commit()
        wiki_quotes.recover_interrupted(self.db)
        requests = self.db.execute(text("SELECT document_id, started_at FROM wiki_quote_requests WHERE owner_id = :owner"),
                                   {"owner": self.owner}).all()
        self.assertEqual(requests, [(pending, None)])
        self.assertEqual(self.next(requested_only=True), (self.owner, pending))
