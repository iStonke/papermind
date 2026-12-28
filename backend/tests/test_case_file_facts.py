import hashlib
import unittest
from unittest import mock
import uuid
from datetime import date
from uuid import uuid4

from sqlalchemy import delete, text

from app.db.session import SessionLocal
from app.models.document import Document
from app.models.user import User
from app.routers import case_files as api
from app.services import case_file_facts as facts
from tests.test_scanner_scan_job_lifecycle import _schema_ready


def row(text, document_id="doc-1", day=date(2026, 1, 1), page=1, offset=0, confidence=1.0, subject=None,
        quote_hash="hash", title="Brief.pdf"):
    return {"id": uuid.uuid4(), "text": text, "subject": subject, "confidence": confidence,
            "document_id": document_id, "page_from": page, "quote_hash": quote_hash, "start_offset": offset,
            "title": title, "document_date": day}


class KindTest(unittest.TestCase):
    def test_kinds_follow_the_ranking_amount_date_reference_other(self):
        cases = {
            "3x 48,- €": "amount",
            "Gesamt150,00EUR, zahlbar bis zum 14.05.2026": "amount",
            "Patient: Steinke, Jan, geboren am 21.10.1994": "date",
            "Montags, ab dem 13. Januar 18.15 Uhr": "date",
            "Premierenball am 4. April 2014": "date",
            "Kundennummer: 4711": "reference",
            "Bitte geben Sie die Rechnungsnr. an": "reference",
            "IBAN DE12 3456 7890 1234 5678 90": "reference",
            "Aktenzeichen 3 K 12/25": "reference",
            # „Nr. 14“ ist eine Gesetzesstelle, keine Kennung.
            "Der Rechnungsbetrag ist umsatzsteuerfrei gemäß 84 Nr. 14 UStG.": "other",
            "Diagnose: HWS-BWS-Syndrom": "other",
        }
        for value, kind in cases.items():
            with self.subTest(value=value):
                self.assertEqual(facts.kind_of(value), kind)

    def test_noise_is_dropped_but_short_amounts_stay(self):
        self.assertTrue(facts.is_noise("möglich", 1.0))
        self.assertTrue(facts.is_noise("SEITE DREI (C)", None))
        self.assertTrue(facts.is_noise("Wir bedauern sehr, Ihnen keinen positiven Bescheid geben zu können.", 0.6))
        self.assertFalse(facts.is_noise("3x 48,- €", 1.0))
        self.assertFalse(facts.is_noise("Diagnose: HWS-BWS-Syndrom", None))

    def test_letter_phrases_are_noise_unless_they_carry_a_value(self):
        for phrase in ("Wir bedanken uns sehr für Ihr Vertrauen.", "Details zu Ihrer Rechnung stehen auf den Folgeseiten.",
                       "Sehr geehrter Herr Muster,herzlichen Glückwunsch!", "Mit freundlichen Grüßen Ihre Versicherung"):
            with self.subTest(phrase=phrase):
                self.assertTrue(facts.is_noise(phrase, 1.0))
        self.assertFalse(facts.is_noise("Vielen Dank für Ihre Zahlung von 48,28 €", 1.0))
        self.assertFalse(facts.is_noise("Die Kündigungsfrist beträgt einen Monat.", 1.0))


class CollectTest(unittest.TestCase):
    def test_newest_documents_first_then_page_and_position(self):
        result = facts.collect([
            row("Alter Vertrag vom 01.02.2020", "old", date(2020, 2, 1)),
            row("Zweite Seite mit Text", "new", date(2026, 3, 1), page=2),
            row("Erste Seite hinten", "new", date(2026, 3, 1), page=1, offset=90),
            row("Erste Seite vorne", "new", date(2026, 3, 1), page=1, offset=10),
            row("Ohne Datum geschrieben", "undated", None),
        ])
        self.assertEqual([item["text"] for item in result], [
            "Erste Seite vorne", "Erste Seite hinten", "Zweite Seite mit Text", "Alter Vertrag vom 01.02.2020",
            "Ohne Datum geschrieben"])

    def test_same_quote_in_several_documents_is_one_fact_with_all_sources(self):
        result = facts.collect([
            row("Alle übrigen Vereinbarungen bleiben unverändert.", "doc-1", quote_hash="a"),
            row("Alle  übrigen Vereinbarungen bleiben unverändert", "doc-2", date(2025, 1, 1), quote_hash="b"),
            row("möglich", "doc-3"),
        ])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["key"], "doc-1:a")
        self.assertEqual(result[0]["keys"], ["doc-1:a", "doc-2:b"])
        self.assertEqual(len(result[0]["claim_ids"]), 2)
        self.assertEqual([source["id"] for source in result[0]["sources"]], ["doc-1", "doc-2"])
        self.assertEqual(result[0]["sources"][0], {"id": "doc-1", "title": "Brief.pdf", "date": "2026-01-01", "page": 1,
                                                    "quotes": [result[0]["quotes"][0]]})

    def test_missing_evidence_gets_a_stable_text_key(self):
        first = facts.collect([row("Kundennummer: 4711", quote_hash=None)])[0]["key"]
        again = facts.collect([row("Kundennummer:  4711", quote_hash=None)])[0]["key"]
        self.assertEqual(first, again)
        self.assertTrue(first.startswith("doc-1:"))


class CollectLabelTest(unittest.TestCase):
    @staticmethod
    def row(text, label=None, value=None, doc=None, quote_hash=None):
        return {"id": uuid4(), "text": text, "label": label, "value": value, "subject": None, "confidence": 0.9,
                "document_id": doc or uuid.UUID(int=1), "page_from": 1, "quote_hash": quote_hash, "start_offset": 0,
                "title": "Beitragsrechnung.pdf", "document_date": date(2024, 1, 1)}

    def test_same_label_and_value_merge_into_one_fact_with_all_quotes(self):
        rows = [self.row("Ihr Jahresbeitrag inkl. Steuer 419,10 €", "Jahresbeitrag", "419,10 €"),
                self.row("Aktuelle Forderung von 419,10 €", "Jahresbeitrag", "419,10 €", doc=uuid.UUID(int=2)),
                self.row("Kündigung muss innerhalb eines Monats zugehen", "Kündigungsfrist", "innerhalb eines Monats")]
        result = facts.collect(rows)
        self.assertEqual([(fact["label"], fact["value"], fact["kind"]) for fact in result],
                         [("Jahresbeitrag", "419,10 €", "amount"),
                          ("Kündigungsfrist", "innerhalb eines Monats", "other")])
        self.assertEqual(result[0]["quotes"], ["Ihr Jahresbeitrag inkl. Steuer 419,10 €", "Aktuelle Forderung von 419,10 €"])
        self.assertEqual(len(result[0]["keys"]), 2)
        self.assertEqual(len(result[0]["sources"]), 2)

    def test_zero_values_are_noise_and_facts_without_label_keep_their_quote(self):
        rows = [self.row("Nettobetrag Fahrzeuge 0,00", "Nettobetrag Fahrzeuge", "0,00"),
                self.row("Nettobetrag Sonstiges 0,00 EUR", "Nettobetrag Sonstiges"),
                self.row("Gesamtbetrag 150,00 EUR")]
        result = facts.collect(rows)
        self.assertEqual([(fact["text"], fact["label"], fact["value"]) for fact in result],
                         [("Gesamtbetrag 150,00 EUR", None, None)])


@unittest.skipUnless(_schema_ready(), "Isolated PostgreSQL schema required")
class CaseFileFactsIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.db = SessionLocal()
        self.users = [User(username=f"case-facts-{uuid4().hex}", password_hash="x") for _ in range(2)]
        self.db.add_all(self.users)
        self.db.commit()
        self.ids = [user.id for user in self.users]
        self.addCleanup(self.cleanup_rows)

    def cleanup_rows(self):
        self.db.rollback()
        self.db.execute(delete(User).where(User.id.in_(self.ids)))
        self.db.commit()
        self.db.close()

    def sql(self, statement, **params):
        return self.db.execute(text(statement), params)

    def document(self, owner, name, day):
        row = Document(owner_id=owner, original_filename=name, document_date=day,
                       status="imported", ocr_status="not_started", text_source="none")
        self.db.add(row)
        self.db.commit()
        return row.id

    def evaluate(self, owner, document_id, claims):
        """Wissensaufbau nachstellen: Quellseite, Revision, Chunk und Aussagen mit Beleg."""
        page, revision, chunk = uuid4(), uuid4(), uuid4()
        self.sql("""INSERT INTO wiki_pages (id, owner_id, slug, title, kind, status, source_document_id)
                    VALUES (:id, :owner, :slug, 'Quelle', 'source', 'active', :doc)""",
                 id=page, owner=owner, slug=f"quelle-{document_id}", doc=document_id)
        self.sql("""INSERT INTO wiki_page_revisions (id, owner_id, page_id, revision_number, markdown, content_hash,
                    created_by, change_reason) VALUES (:id, :owner, :page, 1, '', 'h', 'system', 'Test')""",
                 id=revision, owner=owner, page=page)
        self.sql("UPDATE wiki_pages SET current_revision_id=:rev WHERE id=:page", rev=revision, page=page)
        # Der Beleg-Trigger verlangt jedes Zitat wörtlich im Chunk.
        body = " ".join(value for value, _, _ in claims)
        self.sql("""INSERT INTO doc_chunks (id, doc_id, chunk_index, text, char_len, content_hash)
                    VALUES (:id, :doc, 0, :body, :length, 'h')""", id=chunk, doc=document_id, body=body,
                 length=len(body))
        for index, (value, predicate, status) in enumerate(claims):
            claim = uuid4()
            self.sql("""INSERT INTO wiki_claims (id, owner_id, page_id, revision_id, stable_key, text, predicate,
                        claim_type, status, source_document_id)
                        VALUES (:id, :owner, :page, :rev, :key, :text, :predicate, 'fact', :status, :doc)""",
                     id=claim, owner=owner, page=page, rev=revision, key=f"k{index}", text=value,
                     predicate=predicate, status=status, doc=document_id)
            self.sql("""INSERT INTO wiki_claim_evidence (id, owner_id, claim_id, document_id, chunk_id, page_from,
                        quote, quote_hash, chunk_content_hash) VALUES (:id, :owner, :claim, :doc, :chunk, 2, :text,
                        :hash, 'h')""", id=uuid4(), owner=owner, claim=claim, doc=document_id, chunk=chunk,
                     text=value, hash=hashlib.sha256(value.encode()).hexdigest())
        self.sql("""INSERT INTO wiki_quote_extractions (document_id, owner_id, status, quote_count, prompt_version)
                    VALUES (:doc, :owner, 'ok', :count, :version)""", doc=document_id, owner=owner, count=len(claims),
                 version=facts.PROMPT_VERSION)
        self.db.commit()

    def test_only_active_quotes_of_member_documents_of_the_owner(self):
        a, b = [api.Files(self.db, user) for user in self.users]
        member = self.document(a.owner, "rechnung.pdf", date(2026, 4, 30))
        unevaluated = self.document(a.owner, "brief.pdf", date(2026, 5, 1))
        outsider = self.document(a.owner, "fremd.pdf", date(2026, 5, 2))
        file_id = api.create(api.FileInput(title="Praxis"), a)["id"]
        self.assertEqual(api.read_facts(file_id, a)["coverage"], {"documents": 0, "evaluated": 0, "failed": 0,
                                                                  "no_text": 0, "pending": 0, "requested": 0,
                                                                  "last_error": None})
        for doc in (member, unevaluated):
            api.link(file_id, api.LinkInput(kind="document", target_id=doc), a)
        self.evaluate(a.owner, member, [
            ("Gesamtbetrag 150,00 EUR", "source_quote", "active"),
            ("Diagnose: HWS-BWS-Syndrom", "source_quote", "active"),
            ("Alter Betrag 99,00 EUR", "source_quote", "stale"),
            ("Zurückgezogen am 01.01.2026", "source_quote", "retracted"),
            ("Absender: Praxis Nord", "sender", "active"),
            ("möglich", "source_quote", "active"),
        ])
        self.evaluate(a.owner, outsider, [("Kundennummer: 4711", "source_quote", "active")])

        result = api.read_facts(file_id, a)
        self.assertEqual([(fact["text"], fact["kind"]) for fact in result["facts"]],
                         [("Gesamtbetrag 150,00 EUR", "amount"), ("Diagnose: HWS-BWS-Syndrom", "other")])
        self.assertEqual(result["facts"][0]["sources"],
                         [{"id": str(member), "title": "rechnung.pdf", "date": "2026-04-30", "page": 2,
                           "quotes": ["Gesamtbetrag 150,00 EUR"]}])
        # Ohne Text gibt es nichts zu entnehmen; das zählt nicht als offen.
        self.assertEqual(result["coverage"], {"documents": 2, "evaluated": 1, "failed": 0, "no_text": 1,
                                              "pending": 0, "requested": 0, "last_error": None})
        self.assertEqual(set(result["extraction"]), {"available", "reason", "settings", "schedule", "window", "next_at"})

        # Eine gescheiterte Entnahme ist offen und nennt ihren Grund.
        self.sql("""INSERT INTO doc_chunks (id, doc_id, chunk_index, text, char_len, content_hash)
                    VALUES (:id, :doc, 0, 'Text', 4, 'h')""", id=uuid4(), doc=unevaluated)
        self.sql("""INSERT INTO wiki_quote_extractions (document_id, owner_id, status, attempts, last_error, prompt_version)
                    VALUES (:doc, :owner, 'failed', 1, 'Zeitüberschreitung des lokalen Modells', :version)""",
                 doc=unevaluated, owner=a.owner, version=facts.PROMPT_VERSION)
        self.db.commit()
        self.assertEqual(api.read_facts(file_id, a)["coverage"], {
            "documents": 2, "evaluated": 1, "failed": 1, "no_text": 0, "pending": 1, "requested": 0,
            "last_error": "Zeitüberschreitung des lokalen Modells"})

        # Mit einer älteren Anweisung ausgewertet (ohne Bezeichnungen): wieder offen, Fakten bleiben sichtbar.
        self.sql("UPDATE wiki_quote_extractions SET prompt_version = 'source-claims-v3' WHERE document_id = :doc",
                 doc=member)
        self.db.commit()
        outdated = api.read_facts(file_id, a)
        self.assertEqual((outdated["coverage"]["evaluated"], outdated["coverage"]["pending"]), (0, 2))
        self.assertEqual(len(outdated["facts"]), 2)
        self.sql("UPDATE wiki_quote_extractions SET prompt_version = :version WHERE document_id = :doc",
                 doc=member, version=facts.PROMPT_VERSION)
        self.db.commit()

        # „Jetzt auswerten“ stellt nur das offene Dokument vorn an – ausgewertete bleiben, wie sie sind.
        with mock.patch("app.services.wiki_quotes.unavailable", return_value="Die lokale KI ist ausgeschaltet."):
            with self.assertRaises(api.HTTPException) as refused:
                api.evaluate_facts(file_id, a)
        self.assertEqual(refused.exception.status_code, 400)
        with mock.patch("app.services.wiki_quotes.unavailable", return_value=None):
            result = api.evaluate_facts(file_id, a)
            self.assertEqual(result["queued"], 1)
            self.assertEqual(result["coverage"]["requested"], 1)
            self.assertEqual(api.evaluate_facts(file_id, a)["queued"], 0, "schon angefordert")
        self.assertEqual(self.sql("SELECT document_id FROM wiki_quote_requests WHERE owner_id=:owner",
                                  owner=a.owner).scalars().all(), [unevaluated])

        # Fortschritt: angefordert wartet, ausgewertet zählt als erledigt; mit Start „läuft“.
        with mock.patch("app.services.background_schedule.in_night_window", return_value=True):
            progress = api.read_facts(file_id, a)["progress"]
        self.assertEqual({key: progress[key] for key in ("total", "done", "remaining")},
                         {"total": 2, "done": 1, "remaining": 1})
        self.assertEqual([(item["title"], item["state"], item["quotes"]) for item in progress["items"]],
                         [("brief.pdf", "waiting", None), ("rechnung.pdf", "ok", 6)])
        self.assertEqual(progress["waiting_for"], "starting")
        # Übernimmt der Worker die Anforderung nicht, sagt der Reiter das.
        self.sql("UPDATE wiki_quote_requests SET requested_at=now() - interval '5 minutes' WHERE document_id=:doc",
                 doc=unevaluated)
        self.db.commit()
        with mock.patch("app.services.background_schedule.in_night_window", return_value=True):
            self.assertEqual(api.read_facts(file_id, a)["progress"]["waiting_for"], "stalled")
        with mock.patch("app.services.background_schedule.in_night_window", return_value=False):
            progress = api.read_facts(file_id, a)["progress"]
            self.assertEqual((progress["waiting_for"], progress["eta_seconds"]), ("night", None))
        self.sql("UPDATE wiki_quote_extractions SET duration_seconds=120 WHERE document_id=:doc", doc=member)
        self.sql("UPDATE wiki_quote_requests SET started_at=now() WHERE document_id=:doc", doc=unevaluated)
        self.db.commit()
        progress = api.read_facts(file_id, a)["progress"]
        self.assertEqual(progress["items"][0]["state"], "running")
        self.assertIsNotNone(progress["items"][0]["started_at"])
        self.assertEqual((progress["average_seconds"], progress["waiting_for"]), (120, None))
        self.assertTrue(115 <= progress["eta_seconds"] <= 120, "laufendes Dokument: Rest der Durchschnittsdauer")
        # Ohne Anforderung kein Fortschritt.
        self.sql("DELETE FROM wiki_quote_requests WHERE document_id=:doc", doc=unevaluated)
        self.db.commit()
        self.assertIsNone(api.read_facts(file_id, a)["progress"])

        # Gelöschte Dokumente liefern keine Fakten mehr; fremde Besitzer sehen das Dossier nicht.
        self.sql("UPDATE documents SET is_deleted=true WHERE id=:id", id=member)
        self.db.commit()
        self.assertEqual(api.read_facts(file_id, a)["facts"], [])
        with self.assertRaises(api.HTTPException):
            api.read_facts(file_id, b)

    def test_hide_show_and_retract_act_on_every_source_of_a_fact(self):
        a, b = [api.Files(self.db, user) for user in self.users]
        first = self.document(a.owner, "vertrag.pdf", date(2026, 1, 1))
        second = self.document(a.owner, "nachtrag.pdf", date(2026, 2, 1))
        file_id = api.create(api.FileInput(title="Arbeit"), a)["id"]
        other_id = api.create(api.FileInput(title="Anderes"), a)["id"]
        for doc in (first, second):
            api.link(file_id, api.LinkInput(kind="document", target_id=doc), a)
            api.link(other_id, api.LinkInput(kind="document", target_id=doc), a)
        same = "Alle übrigen Vereinbarungen bleiben unverändert."
        self.evaluate(a.owner, first, [(same, "source_quote", "active"), ("Entgeltgruppe E 12 ab 01.09.2026", "source_quote", "active")])
        self.evaluate(a.owner, second, [(same, "source_quote", "active")])

        fact = next(fact for fact in api.read_facts(file_id, a)["facts"] if fact["text"] == same)
        self.assertEqual(len(fact["keys"]), 2)
        # Ausblenden gilt für alle Belege des Zitats, aber nur in diesem Dossier.
        state = api.hide_fact(file_id, api.FactInput(key=fact["keys"][1]), a)
        self.assertEqual([item["hidden"] for item in state["facts"] if item["text"] == same], [True])
        self.assertFalse(any(item["hidden"] for item in api.read_facts(other_id, a)["facts"]))
        api.hide_fact(file_id, api.FactInput(key=fact["key"]), a)  # doppelt ist harmlos
        stored = self.sql("SELECT count(*) FROM case_file_hidden_facts WHERE file_id=:id", id=file_id).scalar()
        self.assertEqual(stored, 2)
        state = api.show_fact(file_id, fact["key"], a)
        self.assertFalse(any(item["hidden"] for item in state["facts"]))

        with self.assertRaises(api.HTTPException) as invalid:
            api.hide_fact(file_id, api.FactInput(key="kein-schluessel"), a)
        self.assertEqual(invalid.exception.status_code, 422)
        with self.assertRaises(api.HTTPException):
            api.hide_fact(file_id, api.FactInput(key=fact["key"]), b)

        # Als falsch melden zieht beide Aussagen in der Wissensbasis zurück – auch im anderen Dossier weg.
        state = api.retract_fact(file_id, api.FactInput(key=fact["key"]), a)
        self.assertEqual([item["text"] for item in state["facts"]], ["Entgeltgruppe E 12 ab 01.09.2026"])
        self.assertEqual([item["text"] for item in api.read_facts(other_id, a)["facts"]], ["Entgeltgruppe E 12 ab 01.09.2026"])
        statuses = self.sql("SELECT status FROM wiki_claims WHERE owner_id=:owner AND text=:text", owner=a.owner, text=same)
        self.assertEqual({row[0] for row in statuses}, {"retracted"})
        with self.assertRaises(api.HTTPException) as gone:
            api.retract_fact(file_id, api.FactInput(key=fact["key"]), a)
        self.assertEqual(gone.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
