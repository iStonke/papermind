import json
import unittest
from datetime import date
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import delete, text

from app.core.errors import NotFoundError
from app.db.session import SessionLocal
from app.models.document import Document
from app.models.user import User
from app.routers import case_files as api
from app.services.note_ai import GenerationPlan
from tests.test_scanner_scan_job_lifecycle import _schema_ready


def plan():
    return GenerationPlan(provider="ollama", model="lokal-test", system_prompt="", user_prompt="", api_key="",
                          base_url="http://ollama", timeout_seconds=30, max_output_tokens=900, temperature=.2,
                          local_only=True)


def answer(summary, items):
    payload = {"summary": summary, "open_items": [{"text": t, "refs": r} for t, r in items]}
    return iter([json.dumps({"type": "delta", "text": json.dumps(payload)}), json.dumps({"type": "done"})])


@unittest.skipUnless(_schema_ready(), "Isolated PostgreSQL schema required")
class CaseFileSummaryIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.db = SessionLocal()
        self.users = [User(username=f"case-summary-{uuid4().hex}", password_hash="x") for _ in range(2)]
        self.db.add_all(self.users)
        self.db.commit()
        self.ids = [user.id for user in self.users]
        self.addCleanup(self.cleanup_rows)

    def cleanup_rows(self):
        self.db.rollback()
        self.db.execute(delete(User).where(User.id.in_(self.ids)))
        self.db.commit()
        self.db.close()

    def document(self, owner, name, day):
        row = Document(owner_id=owner, original_filename=name, document_date=day,
                       status="imported", ocr_status="not_started", text_source="none")
        self.db.add(row)
        self.db.commit()
        return row.id

    def test_summary_is_owner_scoped_resolved_and_marked_stale(self):
        a, b = [api.Files(self.db, user) for user in self.users]
        first = self.document(a.owner, "bescheid.pdf", date(2024, 1, 1))
        second = self.document(a.owner, "mahnung.pdf", date(2025, 1, 1))
        file_id = api.create(api.FileInput(title="Steuer"), a)["id"]
        for doc in (first, second):
            api.link(file_id, api.LinkInput(kind="document", target_id=doc), a)
        self.assertEqual(api.read_summary(file_id, a), {"summary": None, "can_generate": True})

        with patch("app.services.case_file_summary.NoteAIService") as ai, \
                patch("app.services.case_file_summary.SettingsService") as settings:
            settings.return_value.get_settings.return_value.ollama.chat_model = "lokal-test"
            ai.return_value.prepare.return_value = plan()
            ai.return_value.stream.return_value = answer("Zwei Schreiben (D1, D2).", [("Mahnung zahlen", ["D2", "D7"])])
            state = api.create_summary(file_id, a)
        self.assertEqual(state["summary"], "Zwei Schreiben.")
        # D1 = ältestes Dokument; D7 gibt es nicht und fällt weg.
        self.assertEqual(state["open_items"], [{"text": "Mahnung zahlen", "due": None, "overdue": False, "documents": [{"id": str(second), "title": "mahnung"}]}])

        # „Überfällig“ wird beim Lesen aus dem gespeicherten Fristdatum berechnet.
        self.db.execute(text("""UPDATE case_file_summaries SET content=jsonb_set(content, '{open_items,0,due}', '"2020-01-01"')
                                WHERE file_id=:id"""), {"id": file_id})
        self.db.commit()
        self.assertTrue(api.read_summary(file_id, a)["open_items"][0]["overdue"])
        status = next(item["status"] for item in api.overview(a)["items"] if str(item["id"]) == str(file_id))
        self.assertEqual(status, {"lead": "Zwei Schreiben.", "overdue": 1, "next_due": None})
        self.assertNotIn(str(file_id), {str(item["id"]) for item in api.overview(b)["items"]})
        self.assertEqual((state["source_count"], state["new_documents"], state["stale"], state["model"]),
                         (2, 0, False, "lokal-test"))

        with self.assertRaises(NotFoundError):
            api.read_summary(file_id, b)
        with self.assertRaises(NotFoundError):
            api.create_summary(file_id, b)

        third = self.document(a.owner, "nachtrag.pdf", date(2025, 6, 1))
        api.link(file_id, api.LinkInput(kind="document", target_id=third), a)
        state = api.read_summary(file_id, a)
        self.assertEqual((state["stale"], state["new_documents"]), (True, 1))

        api.remove(file_id, a)
        left = self.db.execute(text("SELECT count(*) FROM case_file_summaries WHERE file_id=:id"), {"id": file_id}).scalar()
        self.assertEqual(left, 0)

    def test_background_refresh_is_due_when_missing_changed_or_old(self):
        from datetime import datetime, timedelta, timezone

        from app.services.case_file_summary import CaseFileSummaryService, fingerprint, next_due
        a, b = [api.Files(self.db, user) for user in self.users]
        model = patch.object(CaseFileSummaryService, "chat_model", return_value="lokal-test")
        current_model = model.start()
        self.addCleanup(model.stop)
        schedule = patch("app.services.case_file_summary.background_settings", return_value=_background("immediate"))
        schedule.start()
        self.addCleanup(schedule.stop)
        empty = api.create(api.FileInput(title="Leer"), a)["id"]
        file_id = api.create(api.FileInput(title="Steuer"), a)["id"]
        api.link(file_id, api.LinkInput(kind="document", target_id=self.document(a.owner, "a.pdf", date(2024, 1, 1))), a)

        def due(now=None):
            return next_due(self.db, now=now, owner_id=a.owner)

        self.assertEqual(due(), (a.owner, file_id, "missing"))  # leeres Dossier wird übersprungen
        with patch("app.services.case_file_summary.NoteAIService") as ai:
            ai.return_value.prepare.return_value = plan()
            ai.return_value.stream.return_value = answer("Ein Bescheid.", [])
            CaseFileSummaryService(self.db, a.owner).generate(file_id)
        self.assertIsNone(due())

        api.link(file_id, api.LinkInput(kind="document", target_id=self.document(a.owner, "b.pdf", date(2025, 1, 1))), a)
        service = CaseFileSummaryService(self.db, a.owner)
        now = datetime.now(timezone.utc)
        self.assertIsNone(service.refresh_reason(file_id, now))  # Änderung, aber noch keine 30 Minuten alt
        self.assertEqual(service.refresh_reason(file_id, now + timedelta(minutes=31)), "changed")
        self.assertEqual(due(now + timedelta(minutes=31)), (a.owner, file_id, "changed"))
        with self.assertRaises(NotFoundError):
            CaseFileSummaryService(self.db, b.owner).refresh_reason(file_id)

        # Unverändert: erst nach einer Woche fällig.
        self.db.execute(text("UPDATE case_file_summaries SET source_fingerprint=:f WHERE file_id=:id"),
                        {"id": file_id, "f": fingerprint(*service.sources(file_id))})
        self.db.commit()
        self.assertIsNone(service.refresh_reason(file_id, now))
        self.assertEqual(service.refresh_reason(file_id, now + timedelta(days=8)), "aged")

        # Anderes Modell eingestellt: sofort fällig, ohne Wartezeit.
        current_model.return_value = "qwen2.5:7b"
        self.assertEqual(service.refresh_reason(file_id, now), "model")
        self.assertEqual(due(now), (a.owner, file_id, "model"))
        current_model.return_value = ""  # Anbieterstandard: kein Vergleich möglich
        self.assertIsNone(service.refresh_reason(file_id, now))

    def test_night_schedule_refreshes_only_in_window_and_without_settle_time(self):
        from datetime import datetime, timezone

        from app.services.case_file_summary import CaseFileSummaryService, next_due
        a = api.Files(self.db, self.users[0])
        model = patch.object(CaseFileSummaryService, "chat_model", return_value="lokal-test")
        model.start()
        self.addCleanup(model.stop)
        file_id = api.create(api.FileInput(title="Auto"), a)["id"]
        api.link(file_id, api.LinkInput(kind="document", target_id=self.document(a.owner, "a.pdf", date(2024, 1, 1))), a)
        background = patch("app.services.case_file_summary.background_settings", return_value=_background("night"))
        current = background.start()
        self.addCleanup(background.stop)
        self.assertEqual(CaseFileSummaryService(self.db, a.owner).schedule(), "night")
        self.assertEqual(api.read_summary(file_id, a)["can_generate"], True)

        def due(hour):
            return next_due(self.db, owner_id=a.owner, local_now=datetime(2026, 12, 18, hour, 30))

        self.assertIsNone(due(14))
        self.assertIsNone(due(0))
        self.assertIsNone(due(6))
        self.assertEqual(due(1), (a.owner, file_id, "missing"))
        self.assertEqual(due(5), (a.owner, file_id, "missing"))

        with patch("app.services.case_file_summary.NoteAIService") as ai:
            ai.return_value.prepare.return_value = plan()
            ai.return_value.stream.return_value = answer("Ein Bescheid.", [])
            CaseFileSummaryService(self.db, a.owner).generate(file_id)
        self.assertEqual(api.read_summary(file_id, a)["schedule"], "night")
        self.assertIsNone(due(2))

        # Nachts entfällt die 30-Minuten-Wartezeit: eine Änderung ist im Fenster sofort fällig.
        api.link(file_id, api.LinkInput(kind="document", target_id=self.document(a.owner, "b.pdf", date(2025, 1, 1))), a)
        self.assertEqual(due(2), (a.owner, file_id, "changed"))
        self.assertIsNone(due(15))
        # „Jetzt ausführen“ nimmt die Änderung auch tagsüber und ohne Wartezeit.
        self.assertEqual(next_due(self.db, owner_id=a.owner, local_now=datetime(2026, 12, 18, 15, 0), force=True),
                         (a.owner, file_id, "changed"))
        # Über Mitternacht (22–04 Uhr): 23 Uhr gehört dazu, 14 Uhr nicht.
        current.return_value = _background("night", 22, 4)
        self.assertEqual(due(23), (a.owner, file_id, "changed"))
        self.assertIsNone(due(14))
        current.return_value = _background("off")
        self.assertIsNone(due(2))
        current.return_value = _background("immediate")
        self.assertIsNone(next_due(self.db, owner_id=a.owner, now=datetime.now(timezone.utc),
                                   local_now=datetime(2026, 12, 18, 15, 0)))


def _background(case_summary, start=1, end=6):
    from types import SimpleNamespace

    return SimpleNamespace(case_summary=case_summary, night_start_hour=start, night_end_hour=end)


if __name__ == "__main__":
    unittest.main()
