import unittest
from datetime import date
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import delete, text

from app.db.session import SessionLocal
from app.models.correspondent import Correspondent
from app.models.document import Document
from app.models.user import User
from app.routers import case_files as api
from app.schemas.notes import NoteCreateRequest
from app.services.note_service import NoteService
from tests.test_scanner_scan_job_lifecycle import _schema_ready


@unittest.skipUnless(_schema_ready(), "Isolated PostgreSQL schema required")
class CaseFileIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.db = SessionLocal()
        self.users = [User(username=f"case-test-{uuid4().hex}", password_hash="x") for _ in range(2)]
        self.db.add_all(self.users)
        self.db.commit()
        self.ids = [user.id for user in self.users]
        self.addCleanup(self.cleanup_rows)

    def cleanup_rows(self):
        self.db.rollback()
        self.db.execute(delete(User).where(User.id.in_(self.ids)))
        self.db.commit()
        self.db.close()

    def test_discovery_previews_and_creates_only_after_confirmation(self):
        a, b = [api.Files(self.db, user) for user in self.users]
        utility = Correspondent(owner_id=a.owner, name="Stadtwerke GmbH", short_name="Stadtwerke")
        self.db.add(utility)
        self.db.flush()
        for index, kind in enumerate(["Rechnung", "Vertrag", "Mitteilung", "Rechnung", "Rechnung"]):
            self.db.add(Document(owner_id=a.owner, original_filename=f"Versorgung {index}.pdf",
                                 document_type=kind, correspondent_id=utility.id))
        for index in range(6):
            self.db.add(Document(owner_id=a.owner, original_filename=f"Kauf {index}.pdf", document_type="Rechnung"))
            self.db.add(Document(owner_id=b.owner, original_filename=f"Fremd {index}.pdf", document_type="Rechnung"))
        self.db.add(Document(owner_id=a.owner, original_filename="Papierkorb.pdf", document_type="Rechnung",
                             correspondent_id=utility.id, is_deleted=True))
        self.db.commit()

        proposals = api.suggest_dossiers(a)["items"]
        self.assertLessEqual(len(proposals), 4)
        self.assertEqual(api.overview(a)["items"], [])
        utility_proposal = next(item for item in proposals if item["title"] == "Unterlagen zu Stadtwerke")
        self.assertEqual(utility_proposal["document_count"], 5)
        self.assertIn("3 verschiedene Dokumenttypen", utility_proposal["reason"])
        self.assertEqual(len(utility_proposal["examples"]), 3)
        invoices = next(item for item in proposals if item["title"] == "Rechnung")
        self.assertEqual(invoices["document_count"], 9)
        self.assertEqual(api.suggest_dossiers(b)["items"][0]["document_count"], 6)

        draft_rules = utility_proposal["rules_json"]
        body = api.RulePreviewInput(rules_json=draft_rules)
        self.assertEqual(api.preview_draft_rules(body, a)["total"], 5)
        self.assertEqual(api.preview_draft_rules(body, b)["total"], 0)
        file = api.create(api.FileInput(title="Energieversorgung", rules_enabled=True, rules_json=draft_rules), a)
        self.assertEqual(file["document_count"], 5)
        self.assertNotIn(utility_proposal["title"], [item["title"] for item in api.suggest_dossiers(a)["items"]])

        self.db.add(Document(owner_id=a.owner, original_filename="Neue Abrechnung.pdf",
                             document_type="Rechnung", correspondent_id=utility.id))
        self.db.commit()
        self.assertEqual(api.detail(file["id"], a)["document_count"], 6)

    def test_discovery_uses_recurring_titles_and_title_with_correspondent(self):
        a, b = [api.Files(self.db, user) for user in self.users]
        sender = Correspondent(owner_id=a.owner, name="Nordservice")
        self.db.add(sender)
        self.db.flush()
        self.db.add_all([
            Document(owner_id=a.owner, original_filename="Jahresübersicht 2023.pdf"),
            Document(owner_id=a.owner, original_filename="scan.pdf", display_name="Jahresübersicht 2024"),
            Document(owner_id=a.owner, original_filename="jahresübersicht 2025.pdf"),
            Document(owner_id=a.owner, original_filename="Jahresübersicht 2022.pdf", is_deleted=True),
            Document(owner_id=b.owner, original_filename="Jahresübersicht 2026.pdf"),
            Document(owner_id=a.owner, original_filename="Servicebericht – Januar 2024.pdf", correspondent_id=sender.id),
            Document(owner_id=a.owner, original_filename="Servicebericht 2024-12.pdf", correspondent_id=sender.id),
            Document(owner_id=a.owner, original_filename="Servicebericht 13.01.2025.pdf", correspondent_id=sender.id),
            Document(owner_id=a.owner, original_filename="Servicebericht 2026.pdf"),
            Document(owner_id=a.owner, original_filename="Einsatznotiz.pdf", correspondent_id=sender.id),
        ])
        self.db.commit()

        proposals = {item["title"]: item for item in api.suggest_dossiers(a)["items"]}
        titles = proposals["Jahresübersicht"]
        combined = proposals["Servicebericht – Nordservice"]
        self.assertEqual(titles["document_count"], 3)
        self.assertEqual(
            titles["rules_json"]["group"]["rules"],
            [{"field": "title", "op": "starts_with", "value": "Jahresübersicht"}],
        )
        self.assertEqual(combined["document_count"], 3)
        self.assertEqual(combined["rules_json"]["group"]["rules"], [
            {"field": "title", "op": "starts_with", "value": "Servicebericht"},
            {"field": "correspondent", "op": "equals", "value": "Nordservice"},
        ])
        rules = combined["rules_json"]
        self.assertEqual(api.preview_draft_rules(api.RulePreviewInput(rules_json=rules), a)["total"], 3)
        file = api.create(api.FileInput(title="Wartung", rules_enabled=True, rules_json=rules), a)
        self.assertEqual(file["document_count"], 3)
        self.assertNotIn(combined["title"], [item["title"] for item in api.suggest_dossiers(a)["items"]])

        self.db.add(Document(owner_id=a.owner, original_filename="Servicebericht 2027.pdf", correspondent_id=sender.id))
        self.db.commit()
        self.assertEqual(api.detail(file["id"], a)["document_count"], 4)

    def test_discovery_keeps_a_title_suggestion_with_large_correspondent_groups(self):
        files = api.Files(self.db, self.users[0])
        senders = [Correspondent(owner_id=files.owner, name=f"Korrespondent {index}") for index in range(4)]
        self.db.add_all(senders)
        self.db.flush()
        for sender in senders:
            for index in range(10):
                self.db.add(Document(owner_id=files.owner, original_filename=f"Vorgang {sender.name}-{index}.pdf",
                                     correspondent_id=sender.id))
        for year in range(2023, 2026):
            self.db.add(Document(owner_id=files.owner, original_filename=f"Jahresübersicht {year}.pdf"))
        self.db.commit()

        proposals = api.suggest_dossiers(files)["items"]
        self.assertEqual(len(proposals), 4)
        self.assertIn("Jahresübersicht", [item["title"] for item in proposals])
        self.assertEqual(sum(item["title"].startswith("Unterlagen zu") for item in proposals), 3)

    def test_scope_and_non_destructive_delete(self):
        a, b = [api.Files(self.db, user) for user in self.users]
        doc = Document(owner_id=a.owner, original_filename="test.pdf", document_date=date(2025, 1, 2),
                       status="imported", ocr_status="not_started", text_source="none")
        self.db.add(doc)
        self.db.commit()
        doc_id = doc.id
        root = api.create(api.FileInput(title="Wohnung", category="home"), a)["id"]
        child = api.create(api.FileInput(title="Internet"), a)["id"]
        foreign = api.create(api.FileInput(title="Fremd"), b)["id"]
        with self.assertRaises(ValidationError):
            api.FileInput(title="Alt", parent_id=root)
        with self.assertRaises(ValidationError):
            api.FileInput(title="Alt", closed=True)
        with self.assertRaises(HTTPException):
            api.detail(root, b)
        with self.assertRaises(HTTPException):
            api.link(foreign, api.LinkInput(kind="document", target_id=doc_id), b)
        self.assertEqual(api.choices(foreign, "document", "test", 0, b)["items"], [])
        self.assertEqual(api.choices(root, "document", "test", 0, a)["items"][0]["id"], doc_id)
        with self.assertRaises(HTTPException):
            api.suggestions(root, b)
        scoped = api.create(api.FileInput(title="test"), b)["id"]
        self.assertEqual(api.suggestions(scoped, b)["items"], [])
        api.replace(child, api.FileInput(title="test"), a)
        self.assertEqual(api.suggestions(child, a)["items"][0]["document_id"], doc_id)
        for file_id in (root, child, child):
            api.link(file_id, api.LinkInput(kind="document", target_id=doc_id), a)
        self.assertEqual(api.choices(root, "document", "test", 0, a)["items"], [])
        self.assertEqual(api.suggestions(child, a)["items"], [])
        event = api.add_event(root, api.EventInput(title="Umzug", occurred_on=date(2024, 1, 1)), a)
        info = api.detail(root, a)
        self.assertEqual(info["links"][0]["title"], "test.pdf")
        self.assertEqual(info["links"][0]["document_date"], doc.document_date)
        self.assertEqual(info["events"][0]["id"], event["id"])
        self.assertEqual(info["period_start"], date(2024, 1, 1))
        self.assertEqual(info["period_end"], doc.document_date)
        self.assertEqual(len(api.overview(a)["items"]), 2)
        api.remove(root, a)
        self.assertEqual(api.detail(child, a)["document_count"], 1)
        self.assertIsNotNone(self.db.get(Document, doc_id))

    def test_retired_dossier_links_are_kept_out_of_the_api(self):
        files = api.Files(self.db, self.users[0])
        first = api.create(api.FileInput(title="Wohnung"), files)["id"]
        second = api.create(api.FileInput(title="Internet"), files)["id"]
        link = uuid4()
        self.db.execute(text("""
            INSERT INTO case_file_links (id, owner_id, file_id, related_id)
            VALUES (:link, :owner, :source, :target)
        """), dict(link=link, owner=files.owner, source=first, target=second))
        self.db.commit()

        with self.assertRaises(ValidationError):
            api.LinkInput(kind="related", target_id=second)
        self.assertEqual(api.detail(first, files)["links"], [])
        with self.assertRaises(HTTPException) as unavailable:
            api.remove_entry(first, "links", link, files)
        self.assertEqual(unavailable.exception.status_code, 404)
        self.assertEqual(self.db.execute(
            text("SELECT related_id FROM case_file_links WHERE id=:id"), {"id": link}
        ).scalar_one(), second)

        note = NoteService(self.db, files.owner).create_note(NoteCreateRequest(title="Schlüsselübergabe"))
        api.link(first, api.LinkInput(kind="note", target_id=note.id), files)
        notes = api.detail(first, files)["links"]
        self.assertEqual([(row["note_id"], row["title"]) for row in notes], [(note.id, note.title)])

    def test_rules_merge_with_manual_links_and_exclusions(self):
        a, b = [api.Files(self.db, user) for user in self.users]

        def document(name, day, owner=a.owner, deleted=False):
            row = Document(owner_id=owner, original_filename=name, document_date=day, is_deleted=deleted,
                           status="imported", ocr_status="not_started", text_source="none")
            self.db.add(row)
            self.db.commit()
            return row.id

        rules = {"version": 1, "group": {"op": "AND", "rules": [
            {"field": "filename", "op": "contains", "value": "strom"}]}}
        first = document("strom-2024.pdf", date(2024, 3, 1))
        second = document("strom-2025.pdf", date(2025, 3, 1))
        document("strom-geloescht.pdf", date(2025, 4, 1), deleted=True)
        document("strom-fremd.pdf", date(2025, 5, 1), owner=b.owner)
        manual = document("vertrag.pdf", date(2023, 1, 1))

        file_id = api.create(api.FileInput(title="Strom", rules_json=rules), a)["id"]
        api.link(file_id, api.LinkInput(kind="document", target_id=manual), a)
        api.link(file_id, api.LinkInput(kind="document", target_id=first), a)
        # Stored but inactive rules do not add documents.
        self.assertEqual(api.detail(file_id, a)["document_count"], 2)

        info = api.replace(file_id, api.FileInput(title="Strom", rules_enabled=True), a)
        self.assertTrue(info["rules_enabled"])
        self.assertEqual(info["rules_json"]["group"]["rules"][0]["value"], "strom")
        self.assertEqual((info["document_count"], info["automatic_count"]), (3, 1))
        self.assertEqual((info["period_start"], info["period_end"]), (date(2023, 1, 1), date(2025, 3, 1)))
        # Old manual start/end values no longer override the derived period.
        a.one("""UPDATE case_files SET starts_on='2020-01-01', ends_on='2030-01-01'
                 WHERE owner_id=:owner AND id=:id RETURNING id""", id=file_id)
        a.db.commit()
        info = api.detail(file_id, a)
        self.assertEqual((info["period_start"], info["period_end"]), (date(2023, 1, 1), date(2025, 3, 1)))
        self.assertNotIn("starts_on", info)
        with self.assertRaises(ValidationError):
            api.FileInput(title="Strom", starts_on=date(2024, 1, 1))

        info = api.detail(file_id, a)
        origins = {row["document_id"]: row["origin"] for row in info["links"] if row["document_id"]}
        self.assertEqual(origins, {manual: "manual", first: "both", second: "rule"})
        self.assertEqual(len(origins), len([row for row in info["links"] if row["document_id"]]))
        self.assertFalse(info["documents_truncated"])
        # Rule matches are not offered again when assigning documents.
        self.assertEqual(api.choices(file_id, "document", "strom", 0, a)["items"], [])

        preview = api.preview_rules(file_id, api.RulePreviewInput(rules_json=rules), a)
        self.assertEqual((preview["total"], preview["excluded"], preview["manual"]), (2, 0, 1))
        self.assertEqual([row["document_id"] for row in preview["items"]], [second, first])

        # Excluding removes the manual link as well; the document leaves the file.
        api.exclude(file_id, api.ExclusionInput(document_id=first), a)
        info = api.detail(file_id, a)
        self.assertEqual(info["document_count"], 2)
        self.assertEqual([row["document_id"] for row in info["exclusions"]], [first])
        self.assertEqual(api.list_exclusions(file_id, a)["items"][0]["title"], "strom-2024.pdf")
        preview = api.preview_rules(file_id, api.RulePreviewInput(rules_json=rules), a)
        self.assertEqual((preview["total"], preview["excluded"], preview["manual"]), (1, 1, 0))
        self.assertEqual(api.choices(file_id, "document", "strom-2024", 0, a)["items"][0]["id"], first)

        # Lifting the exclusion restores the automatic match.
        api.remove_entry(file_id, "exclusions", first, a)
        self.assertEqual(api.detail(file_id, a)["document_count"], 3)

        # A manual assignment overrides an exclusion.
        api.exclude(file_id, api.ExclusionInput(document_id=second), a)
        api.link(file_id, api.LinkInput(kind="document", target_id=second), a)
        info = api.detail(file_id, a)
        self.assertEqual(info["exclusions"], [])
        self.assertEqual(next(r for r in info["links"] if r["document_id"] == second)["origin"], "both")

        # New matching documents are picked up without any synchronisation.
        document("strom-2026.pdf", date(2026, 1, 1))
        self.assertEqual(api.overview(a)["items"][0]["document_count"], 4)
        self.assertEqual(api.overview(b)["items"], [])

        # Switching rules off keeps them stored and leaves only manual links.
        info = api.replace(file_id, api.FileInput(title="Strom", rules_enabled=False, default_view="docs"), a)
        self.assertEqual((info["document_count"], info["default_view"]), (2, "docs"))
        # "Zuletzt" is stored as-is; the browser resolves the remembered tab.
        info = api.replace(file_id, api.FileInput(title="Strom", default_view="last"), a)
        self.assertEqual(info["default_view"], "last")
        self.assertIsNotNone(info["rules_json"])
        with self.assertRaises(HTTPException):
            api.create(api.FileInput(title="Leer", rules_enabled=True), a)
        with self.assertRaises(HTTPException):
            api.replace(file_id, api.FileInput(title="Strom", rules_json={"version": 1, "group": {}}), a)
        with self.assertRaises(HTTPException):
            api.exclude(file_id, api.ExclusionInput(document_id=second), b)

    def test_favorites_order_and_previews(self):
        a, b = [api.Files(self.db, user) for user in self.users]
        ids = [api.create(api.FileInput(title=name), a)["id"] for name in ("Eins", "Zwei", "Drei")]
        for offset, name in enumerate(("2020.pdf", "2023.pdf", "2022.pdf", "2021.pdf")):
            doc = Document(owner_id=a.owner, original_filename=name, document_date=date(2020 + (offset * 3) % 4, 1, 1),
                           status="imported", ocr_status="not_started", text_source="none")
            self.db.add(doc)
            self.db.commit()
            api.link(ids[0], api.LinkInput(kind="document", target_id=doc.id), a)

        api.reorder(api.OrderInput(ids=[ids[2], ids[0]]), a)
        overview = api.overview(a)["items"]
        self.assertEqual([row["id"] for row in overview][:2], [ids[2], ids[0]])
        first = next(row for row in overview if row["id"] == ids[0])
        self.assertEqual([p["title"] for p in first["previews"]], ["2023.pdf", "2022.pdf", "2021.pdf"])
        self.assertEqual(next(row for row in overview if row["id"] == ids[1])["previews"], [])

        before = api.detail(ids[1], a)["updated_at"]
        api.mark_favorite(ids[1], api.FavoriteInput(is_favorite=True), a)
        info = api.detail(ids[1], a)
        self.assertTrue(info["is_favorite"])
        self.assertEqual(info["updated_at"], before)
        # A full update keeps the favourite flag.
        self.assertTrue(api.replace(ids[1], api.FileInput(title="Zwei!"), a)["is_favorite"])

        with self.assertRaises(HTTPException):
            api.mark_favorite(ids[1], api.FavoriteInput(is_favorite=False), b)
        with self.assertRaises(HTTPException):
            api.reorder(api.OrderInput(ids=[ids[0]]), b)
        with self.assertRaises(HTTPException):
            api.reorder(api.OrderInput(ids=[ids[0], ids[0]]), a)
