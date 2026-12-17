import unittest

from app.services.case_suggestions import rank


def doc(title, **changes):
    return dict(dict(document_id=title, title=title, document_date=None, document_type=None,
                     tags=None, sender=None, similarity=None, participant=False, shared_tag=False), **changes)


class SuggestionsTest(unittest.TestCase):
    def test_topics_and_compounds(self):
        rows = [doc("Werkstattrechnung"), doc("Zahnarztrechnung"), doc("Laborbefund"), doc("Kontoauszug")]
        for title, category, expected in [
            ("Arzt", "health", ["Zahnarztrechnung", "Laborbefund"]),
            ("Auto", "vehicle", ["Werkstattrechnung"]),
            ("Mein Dossier", "general", []),
        ]:
            hits = rank(dict(title=title, category=category, description=""), rows)
            self.assertEqual([hit["title"] for hit in hits], expected)

    def test_context_and_limit(self):
        rows = [doc("A", similarity=.87), doc("B", participant=True, shared_tag=True),
                doc("C", similarity=.34), doc("D", tags="Reifen")]
        file = dict(title="Auto", category="general", description="Reifen")
        result = rank(file, rows)
        self.assertEqual([r["title"] for r in result], ["B", "A", "D"])
        self.assertEqual(len(rank(file, [doc(f"Auto {i}") for i in range(10)])), 6)

    def test_contacts_match_archived_titles_without_exposing_them(self):
        contact = dict(correspondent_id="c", title="Müller", subtitle=None, context="Werkstattrechnung")
        file = dict(title="Auto", category="vehicle", description="")
        hits = rank(file, [contact], "correspondent")
        self.assertEqual(hits[0]["correspondent_id"], "c")
        self.assertNotIn("context", hits[0])

    def test_notes_match_content_and_return_only_excerpt(self):
        note = dict(note_id="n", title="Besprechung", note_created=None, snippet="Termin", context="Arzttermin")
        file = dict(title="Arzt", category="health", description="")
        hits = rank(file, [note, dict(note, context="Urlaub")], "note")
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["snippet"], "Termin")
        self.assertNotIn("context", hits[0])
