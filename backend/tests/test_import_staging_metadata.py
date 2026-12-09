import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.services import import_staging
from app.services.import_staging import ImportStagingService


class ImportStagingMetadataTest(unittest.TestCase):
    def test_ollama_prompt_retains_short_metadata_lines_from_long_documents(self) -> None:
        header = ["Muster GmbH", "Datum: 15.10.2026", "Betreff: Strom"]
        body = [
            f"Zeile {index}: Allgemeine Informationen zur Abrechnung und zum Kundenservice."
            for index in range(25)
        ]
        total = "Gesamtbetrag: 125,50 EUR"
        document = "\n".join([*header, *body, total])

        with patch("app.services.import_staging.request_generation", return_value="{}") as generate:
            ImportStagingService._call_ollama_for_staging(
                document, base_url="http://ollama:11434", model="test",
                timeout_seconds=1, max_input_chars=1500,
            )

        request = generate.call_args.kwargs
        prompt = request["payload"]["prompt"]
        context = prompt.split("<document_text>\n", 1)[1].split("\n</document_text>", 1)[0]
        self.assertEqual(context.splitlines()[:3], header)
        self.assertIn(total, context.splitlines())
        self.assertEqual(len(context), request["input_chars"])
        self.assertLessEqual(len(context), 1500)

    def test_keeps_space_for_facts_with_a_small_context_limit(self) -> None:
        header = [
            f"{label}: " + "Zusätzliche Informationen " * 6
            for label in ("Anschrift", "Kontakt", "Service")
        ]
        facts = ["Betreff: Strom", "Datum: 15.10.2026", "Gesamtbetrag: 125,50 EUR"]

        context = ImportStagingService._select_staging_llm_text("\n".join([*header, *facts]), 200)

        self.assertLessEqual(len(context), 200)
        self.assertEqual(context.splitlines()[-3:], facts)

    def test_preserves_line_break_in_short_two_line_document(self) -> None:
        context = ImportStagingService._select_staging_llm_text("Muster  GmbH\r\nDatum: 15.10.2026", 1500)

        self.assertEqual(context, "Muster GmbH\nDatum: 15.10.2026")

    def test_worker_tries_ocr_when_embedded_text_is_unusable(self) -> None:
        service = ImportStagingService(db=None)
        service.settings_service.get_settings = Mock(return_value=SimpleNamespace(model_dump=lambda **_: {}))
        source_id = "a1d5d29e-1d54-4c28-908b-87561a4812d3"
        image_text = "Muster GmbH\nBetreff: Mitgliedschaft\nWir bestätigen den Eingang Ihrer Unterlagen für die Mitgliedschaft."
        service.get_source_analysis = Mock(return_value=None)
        service.mark_source_preanalysis_pending = Mock()
        service._extract_text_for_title_suggestion = Mock(return_value=("� ||", 1, []))
        service._extract_text_with_ocr_fallback = Mock(return_value=(image_text, {"status": "ready"}))
        service._build_stage_title_result = Mock(return_value={"status": "ready"})
        service.store_source_analysis = Mock(return_value={"status": "ready"})

        service.preanalyze_source(source_id)

        service._extract_text_with_ocr_fallback.assert_called_once_with([source_id], page_scope="first_page")
        self.assertEqual(service._build_stage_title_result.call_args.kwargs["extracted_text"], image_text)

    def test_explicit_subject_survives_wrong_or_unavailable_model_answer(self) -> None:
        service = ImportStagingService(db=None)
        service.settings_service.get_settings = Mock(return_value=SimpleNamespace(
            model_dump=lambda **_: {"ollama": {"enabled": True}},
        ))
        service._load_existing_tag_names = Mock(return_value=[])
        service._load_naming_examples = Mock(return_value=[])
        service._resolve_correspondent = Mock(return_value=None)
        document = "Gemeinde Auen\nBetreff: Kita\nSehr geehrte Eltern,\nwir bestätigen Ihnen den vereinbarten Termin für die Besichtigung."
        for answer in ({"subject": "Abrechnung"}, None):
            with (
                self.subTest(answer=answer),
                patch.object(service, "_call_ollama_for_staging", return_value=answer),
                patch.object(import_staging, "load_active_document_type_vocab", return_value=[]),
                patch.object(import_staging, "evaluate_retention_suggestion", return_value=None),
                patch.object(import_staging.NamingTemplateService, "build_filename", side_effect=lambda fields: fields["subject"]),
            ):
                result = service._build_stage_title_result(
                    extracted_text=document, normalized_scope="first_page", page_refs=[],
                    ocr_pending=False, ocr_diagnostics={"status": "ready"},
                )
                self.assertEqual(result["suggestion"], "Kita")
                self.assertEqual(result["meta"]["field_origins"]["title"], "Regeln")
                self.assertEqual(result["meta"]["refinement_failed"], answer is None)

    def test_returns_worker_rule_cache_without_starting_duplicate_analysis(self) -> None:
        service = object.__new__(ImportStagingService)
        cached = {"status": "ready", "suggestion": "NDR – Absage", "meta": {"analysis_phase": "rule"}}
        service.get_source_analysis = Mock(return_value=cached)
        service.is_source_preanalysis_pending = Mock(return_value=True)
        service._extract_text_for_title_suggestion = Mock()

        result = service.suggest_stage_title(["a1d5d29e-1d54-4c28-908b-87561a4812d3"], stage_id="stage-1")

        self.assertIs(result, cached)
        service._extract_text_for_title_suggestion.assert_not_called()

    def test_reports_pending_while_worker_preanalysis_owns_source(self) -> None:
        service = object.__new__(ImportStagingService)
        service.get_source_analysis = Mock(return_value=None)
        service.is_source_preanalysis_pending = Mock(return_value=True)
        service._extract_text_for_title_suggestion = Mock()

        result = service.suggest_stage_title(["a1d5d29e-1d54-4c28-908b-87561a4812d3"], stage_id="stage-1")

        self.assertEqual(result["status"], "pending_ocr")
        self.assertEqual(result["meta"]["analysis_phase"], "worker_queue")
        service._extract_text_for_title_suggestion.assert_not_called()

    def test_coerce_llm_scalar_extracts_text_objects(self) -> None:
        self.assertEqual(
            ImportStagingService._coerce_llm_scalar({"text": "Finanzamt Kiel"}),
            "Finanzamt Kiel",
        )
        self.assertEqual(
            ImportStagingService._coerce_llm_scalar({"value": {"text": "Bescheid über Einkommensteuer"}}),
            "Bescheid über Einkommensteuer",
        )

    def test_coerce_llm_scalar_ignores_empty_objects(self) -> None:
        self.assertIsNone(ImportStagingService._coerce_llm_scalar({"confidence": 0.8}))
        self.assertIsNone(ImportStagingService._coerce_llm_scalar(["", {"text": "  "}]))

    def test_coerce_llm_scalar_supports_list_fallback(self) -> None:
        self.assertEqual(
            ImportStagingService._coerce_llm_scalar([{"confidence": 0.5}, {"text": "Steuer"}]),
            "Steuer",
        )


if __name__ == "__main__":
    unittest.main()
