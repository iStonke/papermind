import unittest

from app.services.naming_templates import NamingTemplateService, build_legacy_filename_from_meta, duplicate_filename_fields


class _ScalarResult:
    def __init__(self, value: str | None) -> None:
        self.value = value

    def scalar_one_or_none(self) -> str | None:
        return self.value


class _TemplateDb:
    def __init__(self, template: str | None) -> None:
        self.template = template

    def execute(self, _statement: object) -> _ScalarResult:
        return _ScalarResult(self.template)


class NamingTemplateServiceTest(unittest.TestCase):
    def test_duplicate_fields_are_recognized_across_aliases_and_formats(self) -> None:
        self.assertEqual(duplicate_filename_fields(
            "{betreff} {subject} {datum:yyyy} {date:dd.MM.yyyy} {typ} {document_type} {dokumenttyp}"
        ), ["subject", "date", "doc_type"])
        self.assertEqual(duplicate_filename_fields("{korrespondent} {absender} {monat} {jahr}"), [])

    def test_preview_examples_match_actual_filename_cleanup(self) -> None:
        meta = {
            "document_type": "Rechnung", "doc_type": "Rechnung", "subject": "Rechnung",
            "date": "2024-01-01", "issuer": "Muster GmbH", "amount": 87.3, "currency": "EUR",
            "correspondent": {"name": "Muster GmbH"},
        }
        examples = {
            "{betreff} {datum}": "Rechnung 2024-01-01",
            "{betreff} {datum:dd.MM.yyyy}": "Rechnung 01.01.2024",
            "{datum:yyyy} {monat} {betrag:euro} {currency}": "2024 Januar 87,30€ EUR",
            "A/B:C*D?E": "A B C D E",
            "{betreff} - {korrespondent}": "Rechnung Muster GmbH",
            "{betreff} {unbekannt} {jahr}": "Rechnung 2024",
            "{unbekannt}": "Rechnung Muster GmbH 87,30€",
            "😀" * 100: "😀" * 80,
        }
        for template, expected in examples.items():
            with self.subTest(template=template):
                self.assertEqual(NamingTemplateService(_TemplateDb(template)).build_filename(meta), expected)

    def test_legacy_fallback_subject_first_no_type(self) -> None:
        # Hausschema: Betreff zuerst, kein Dokumenttyp, Leerzeichen-getrennt.
        meta = {
            "doc_type": "Rechnung",
            "issuer": "Vodafone GmbH",
            "subject": "Mobilfunk Januar 2024",
            "amount": 42.5,
        }

        self.assertEqual(
            NamingTemplateService().build_filename(meta),
            "Mobilfunk Januar 2024 Vodafone GmbH 42,50€",
        )
        self.assertEqual(NamingTemplateService().build_filename(meta), build_legacy_filename_from_meta(meta))

    def test_global_template_renders_betreff_and_date(self) -> None:
        service = NamingTemplateService(_TemplateDb("{betreff} {datum:dd.MM.yyyy}"))
        meta = {
            "document_type": "Rechnung",
            "subject": "Wiker Auto-Service Bremsen",
            "date": "2013-09-30",
        }

        self.assertEqual(service.build_filename(meta), "Wiker Auto-Service Bremsen 30.09.2013")

    def test_legacy_fallback_uses_resolved_short_name(self) -> None:
        meta = {
            "issuer": "Kieler Männer-Turnverein",
            "subject": "Mitgliedschaft",
            "correspondent": {"name": "Kieler Männer-Turnverein", "short_name": "KMTV"},
        }

        self.assertEqual(NamingTemplateService().build_filename(meta), "Mitgliedschaft KMTV")

    def test_month_placeholder_renders_german_name(self) -> None:
        service = NamingTemplateService(_TemplateDb("{betreff} {monat} {jahr}"))
        meta = {
            "document_type": "Beitragsrechnung",
            "subject": "Kfz-Versicherung",
            "date": "2024-01-01",
        }

        self.assertEqual(service.build_filename(meta), "Kfz-Versicherung Januar 2024")

    def test_missing_placeholder_is_dropped(self) -> None:
        # Fehlendes Datum wird weggelassen – kein sichtbares {platzhalter}.
        service = NamingTemplateService(_TemplateDb("{betreff} {datum:dd.MM.yyyy}"))
        meta = {"document_type": "Kündigung", "subject": "Mitgliedschaftskündigung"}

        self.assertEqual(service.build_filename(meta), "Mitgliedschaftskündigung")

    def test_duplicate_year_is_collapsed(self) -> None:
        # KI packt Jahr bereits in den Betreff, Template hängt {jahr} an -> nur einmal.
        service = NamingTemplateService(_TemplateDb("{betreff} {jahr}"))
        meta = {"document_type": "Steuerbescheid", "subject": "Einkommensteuer 2024", "date": "2024-02-12"}

        self.assertEqual(service.build_filename(meta), "Einkommensteuer 2024")

    def test_empty_template_uses_fallback(self) -> None:
        meta = {"doc_type": "Brief", "issuer": "", "subject": ""}

        self.assertEqual(NamingTemplateService(_TemplateDb("")).build_filename(meta), "Dokument")


if __name__ == "__main__":
    unittest.main()
