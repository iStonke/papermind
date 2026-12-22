import unittest

from pydantic import ValidationError

from app.schemas.settings import AppSettingsPatch, AppSettingsRead
from app.services.settings import _merge_defaults


class SettingsValidationTest(unittest.TestCase):
    def test_theme_mode_accepts_valid_values(self) -> None:
        payload = AppSettingsPatch.model_validate({"ui": {"theme_mode": "dark"}})
        self.assertEqual(payload.ui.theme_mode.value, "dark")

    def test_theme_mode_rejects_invalid_value(self) -> None:
        with self.assertRaises(ValidationError):
            AppSettingsPatch.model_validate({"ui": {"theme_mode": "blue"}})

    def test_start_view_round_trips_supported_values(self) -> None:
        for value in ("dashboard", "case-files", "all", "notes"):
            with self.subTest(value=value):
                patch = AppSettingsPatch.model_validate({"ui": {"start_view": value}})
                persisted = patch.model_dump(exclude_unset=True, mode="json")
                self.assertEqual(persisted, {"ui": {"start_view": value}})
                settings = AppSettingsRead.model_validate(_merge_defaults(persisted))
                self.assertEqual(settings.ui.start_view.value, value)

    def test_obsolete_ui_preferences_are_removed(self) -> None:
        payload = _merge_defaults({"ui": {"color_variant": "rose", "autoHideDetailsDrawer": True}})
        self.assertNotIn("color_variant", payload["ui"])
        self.assertNotIn("autoHideDetailsDrawer", payload["ui"])
        self.assertNotIn("autoHideDetailsDrawer", AppSettingsRead.model_validate(payload).ui.model_dump())

    def test_sort_order_accepts_valid_values(self) -> None:
        payload = AppSettingsPatch.model_validate({"documents": {"sort_order": "last_opened"}})
        self.assertEqual(payload.documents.sort_order.value, "last_opened")

    def test_sort_order_rejects_invalid_value(self) -> None:
        with self.assertRaises(ValidationError):
            AppSettingsPatch.model_validate({"documents": {"sort_order": "priority"}})

    def test_recent_import_window_hours_accepts_valid_value(self) -> None:
        payload = AppSettingsPatch.model_validate({"documents": {"recent_import_window_hours": 48}})
        self.assertEqual(payload.documents.recent_import_window_hours, 48)

    def test_auto_open_import_inbox_accepts_boolean_value(self) -> None:
        payload = AppSettingsPatch.model_validate({"documents": {"auto_open_import_inbox": True}})
        self.assertIs(payload.documents.auto_open_import_inbox, True)

    def test_recent_import_window_hours_rejects_invalid_value(self) -> None:
        with self.assertRaises(ValidationError):
            AppSettingsPatch.model_validate({"documents": {"recent_import_window_hours": 0}})

    def test_trash_retention_accepts_never_and_all_offered_periods(self) -> None:
        for days in (0, 1, 7, 14, 30, 90, 180, 365):
            with self.subTest(days=days):
                patch = AppSettingsPatch.model_validate({"documents": {"trash_retention_days": days}})
                self.assertEqual(patch.documents.trash_retention_days, days)
        for days in (-1, 366):
            with self.subTest(invalid_days=days):
                with self.assertRaises(ValidationError):
                    AppSettingsPatch.model_validate({"documents": {"trash_retention_days": days}})

    def test_ui_new_toggles_accept_boolean_values(self) -> None:
        payload = AppSettingsPatch.model_validate(
            {
                "ui": {
                    "showFilenameSuffix": False,
                    "previewDrawerGradientEnabled": False,
                    "drawerRememberState": True,
                    "tagDrawerRememberState": False,
                    "sidebar_show_case_files": False,
                    "sidebar_show_lernraum": False,
                    "dashboard_show_import_action": False,
                    "dashboard_show_note_action": False,
                }
            }
        )
        self.assertIs(payload.ui.showFilenameSuffix, False)
        self.assertIs(payload.ui.previewDrawerGradientEnabled, False)
        self.assertIs(payload.ui.drawerRememberState, True)
        self.assertIs(payload.ui.tagDrawerRememberState, False)
        self.assertIs(payload.ui.sidebar_show_case_files, False)
        self.assertIs(payload.ui.sidebar_show_lernraum, False)
        self.assertIs(payload.ui.dashboard_show_import_action, False)
        self.assertIs(payload.ui.dashboard_show_note_action, False)

    def test_ui_new_toggle_defaults_present_in_read_model(self) -> None:
        payload = AppSettingsRead.model_validate({})
        self.assertIs(payload.ui.showFilenameSuffix, True)
        self.assertIs(payload.ui.previewDrawerGradientEnabled, True)
        self.assertIs(payload.ui.drawerRememberState, True)
        self.assertIs(payload.ui.tagDrawerRememberState, True)
        self.assertIs(payload.ui.sidebar_show_case_files, True)
        self.assertIs(payload.ui.sidebar_show_lernraum, True)
        self.assertIs(payload.ui.dashboard_show_import_action, True)
        self.assertIs(payload.ui.dashboard_show_note_action, True)
        self.assertNotIn("sidebar_max_folders", payload.ui.model_dump())
        self.assertIs(payload.documents.auto_open_import_inbox, False)
        self.assertEqual(payload.documents.recent_import_window_hours, 24)

    def test_old_folder_section_is_dropped_from_stored_sidebar_settings(self) -> None:
        stored = {"ui": {"sidebar_sections": [{"key": "ordner", "visible": True}, {"key": "kategorien", "visible": False}],
                         "sidebar_max_folders": 8}}
        payload = AppSettingsRead.model_validate(stored)
        self.assertEqual([(s.key.value, s.visible) for s in payload.ui.sidebar_sections],
                         [("kategorien", False), ("tags", True)])
        patch = AppSettingsPatch.model_validate(stored)
        self.assertEqual([s.key.value for s in patch.ui.sidebar_sections], ["kategorien", "tags"])

    def test_sidebar_quick_actions_keep_order_and_allow_empty(self) -> None:
        self.assertEqual(AppSettingsRead().ui.sidebar_quick_actions, ["scan", "import", "note", "thought"])
        patch = AppSettingsPatch.model_validate({"ui": {"sidebar_quick_actions": ["note", "scan", "note"]}})
        self.assertEqual(patch.ui.sidebar_quick_actions, ["note", "scan"])
        empty = AppSettingsPatch.model_validate({"ui": {"sidebar_quick_actions": []}})
        self.assertEqual(empty.ui.sidebar_quick_actions, [])
        with self.assertRaises(ValidationError):
            AppSettingsPatch.model_validate({"ui": {"sidebar_quick_actions": list("abcdef")}})

    def test_notes_preferences_accept_supported_values(self) -> None:
        payload = AppSettingsPatch.model_validate(
            {
                "ui": {
                    "notes_default_view": "focus",
                    "notes_sort_order": "opened",
                    "notes_writing_width": "wide",
                    "notes_paragraph_spacing": "spacious",
                    "notes_font_family": "serif",
                    "notes_font_size": "large",
                    "notes_line_spacing": "spacious",
                    "notes_heading_spacing": "compact",
                    "notes_block_spacing": "spacious",
                    "notes_spellcheck_enabled": False,
                    "notes_tts_language_mode": "en",
                    "notes_tts_voice": "whisper",
                    "notes_text_replacements": [
                        {"shortcut": "MFG", "replacement": "Mit freundlichen Gruessen", "enabled": True}
                    ],
                }
            }
        )
        self.assertEqual(payload.ui.notes_default_view.value, "focus")
        self.assertEqual(payload.ui.notes_sort_order.value, "opened")
        self.assertEqual(payload.ui.notes_writing_width.value, "wide")
        self.assertEqual(payload.ui.notes_paragraph_spacing.value, "spacious")
        self.assertEqual(payload.ui.notes_font_family.value, "serif")
        self.assertEqual(payload.ui.notes_font_size.value, "large")
        self.assertEqual(payload.ui.notes_line_spacing.value, "spacious")
        self.assertEqual(payload.ui.notes_heading_spacing.value, "compact")
        self.assertEqual(payload.ui.notes_block_spacing.value, "spacious")
        self.assertIs(payload.ui.notes_spellcheck_enabled, False)
        self.assertEqual(payload.ui.notes_tts_language_mode.value, "en")
        self.assertEqual(payload.ui.notes_tts_voice.value, "whisper")
        self.assertEqual(payload.ui.notes_text_replacements[0].shortcut, "MFG")

    def test_thought_capture_target_defaults_to_last_and_rejects_unknown_values(self) -> None:
        self.assertEqual(AppSettingsRead.model_validate({}).ui.notes_thought_capture_target.value, "last")
        patch = AppSettingsPatch.model_validate({"ui": {"notes_thought_capture_target": "daily"}})
        self.assertEqual(patch.ui.notes_thought_capture_target.value, "daily")
        with self.assertRaises(ValidationError):
            AppSettingsPatch.model_validate({"ui": {"notes_thought_capture_target": "new"}})

    def test_lecture_layout_defaults_to_side_and_rejects_unknown_values(self) -> None:
        self.assertEqual(AppSettingsRead.model_validate({}).ui.notes_lecture_layout.value, "side")
        patch = AppSettingsPatch.model_validate({"ui": {"notes_lecture_layout": "text"}})
        self.assertEqual(patch.ui.notes_lecture_layout.value, "text")
        with self.assertRaises(ValidationError):
            AppSettingsPatch.model_validate({"ui": {"notes_lecture_layout": "grid"}})

    def test_notes_preferences_reject_unknown_values(self) -> None:
        with self.assertRaises(ValidationError):
            AppSettingsPatch.model_validate({"ui": {"notes_writing_width": "unlimited"}})
        with self.assertRaises(ValidationError):
            AppSettingsPatch.model_validate({"ui": {"notes_paragraph_spacing": "huge"}})
        with self.assertRaises(ValidationError):
            AppSettingsPatch.model_validate({"ui": {"notes_font_family": "comic"}})
        with self.assertRaises(ValidationError):
            AppSettingsPatch.model_validate({"ui": {"notes_font_size": "huge"}})
        with self.assertRaises(ValidationError):
            AppSettingsPatch.model_validate({"ui": {"notes_line_spacing": "double"}})
        with self.assertRaises(ValidationError):
            AppSettingsPatch.model_validate({"ui": {"notes_tts_voice": "robot"}})
        with self.assertRaises(ValidationError):
            AppSettingsPatch.model_validate({"ui": {"notes_tts_language_mode": "fr"}})

    def test_notes_preferences_accept_bundled_font_families(self) -> None:
        for font_family in ("inter", "source-sans", "atkinson", "source-serif"):
            payload = AppSettingsPatch.model_validate(
                {"ui": {"notes_font_family": font_family}}
            )
            self.assertEqual(payload.ui.notes_font_family.value, font_family)

    def test_notes_preference_defaults_are_present(self) -> None:
        payload = AppSettingsRead.model_validate({})
        self.assertEqual(payload.ui.notes_default_view.value, "remember")
        self.assertEqual(payload.ui.notes_sort_order.value, "updated")
        self.assertEqual(payload.ui.notes_writing_width.value, "comfortable")
        self.assertEqual(payload.ui.notes_paragraph_spacing.value, "comfortable")
        self.assertEqual(payload.ui.notes_font_family.value, "sans")
        self.assertEqual(payload.ui.notes_font_size.value, "medium")
        self.assertEqual(payload.ui.notes_line_spacing.value, "comfortable")
        self.assertEqual(payload.ui.notes_heading_spacing.value, "comfortable")
        self.assertEqual(payload.ui.notes_block_spacing.value, "comfortable")
        self.assertIs(payload.ui.notes_spellcheck_enabled, True)
        self.assertEqual(payload.ui.notes_tts_language_mode.value, "auto")
        self.assertEqual(payload.ui.notes_tts_voice.value, "standard")
        self.assertEqual(payload.ui.notes_text_replacements, [])

    def test_note_text_replacements_are_validated(self) -> None:
        with self.assertRaises(ValidationError):
            AppSettingsPatch.model_validate(
                {"ui": {"notes_text_replacements": [{"shortcut": "M F G", "replacement": "Text"}]}}
            )
        with self.assertRaises(ValidationError):
            AppSettingsPatch.model_validate(
                {"ui": {"notes_text_replacements": [{"shortcut": "MFG", "replacement": "Zeile 1\nZeile 2"}]}}
            )
        with self.assertRaises(ValidationError):
            AppSettingsPatch.model_validate(
                {
                    "ui": {
                        "notes_text_replacements": [
                            {"shortcut": "MFG", "replacement": "Erste Fassung"},
                            {"shortcut": "MFG", "replacement": "Zweite Fassung"},
                        ]
                    }
                }
            )

    def test_legacy_favorite_sidebar_visibility_is_removed(self) -> None:
        payload = _merge_defaults({"ui": {"sidebar_show_favorites": False}})
        self.assertNotIn("sidebar_show_favorites", payload["ui"])

    def test_llm_system_prompt_rejects_too_short(self) -> None:
        with self.assertRaises(ValidationError):
            AppSettingsPatch.model_validate({"llm": {"system_prompt": "zu kurz"}})

    def test_llm_defaults_are_present(self) -> None:
        payload = AppSettingsRead.model_validate({})
        self.assertGreaterEqual(len(payload.llm.system_prompt), 50)
        self.assertGreaterEqual(len(payload.llm.answer_prompt_template), 50)
        self.assertGreaterEqual(len(payload.llm.summary_prompt_template), 50)
        self.assertGreaterEqual(len(payload.llm.numeric_prompt_template), 50)
        self.assertEqual(payload.llm.temperature, 0.15)
        self.assertEqual(payload.ocr.language, "deu+eng")
        self.assertIs(payload.ocr.use_unpaper, False)

    def test_note_text_generation_has_independent_provider_routing(self) -> None:
        defaults = AppSettingsRead.model_validate({})
        self.assertEqual(defaults.text_generation.provider, "ollama")
        self.assertEqual(defaults.ollama.chat_model, "llama3.2:3b")
        self.assertGreaterEqual(len(defaults.text_generation.system_prompt), 50)
        self.assertEqual(len(defaults.text_generation.prompt_suggestions), 5)
        self.assertIn("Als Tabelle strukturieren", defaults.text_generation.prompt_suggestions)
        self.assertIn("gültige Markdown-Tabelle", defaults.text_generation.system_prompt)
        self.assertNotIn("ai_credentials", defaults.model_dump())

        patch = AppSettingsPatch.model_validate(
            {
                "text_generation": {
                    "provider": "openai",
                    "openai_model": "gpt-test",
                    "system_prompt": "Eigene interne Schreibanweisung mit mindestens fünfzig Zeichen Länge.",
                    "prompt_suggestions": ["  Schreibe eine Zusammenfassung  ", "Nenne die nächsten Schritte"],
                }
            }
        )
        self.assertEqual(patch.text_generation.provider, "openai")
        self.assertEqual(patch.text_generation.openai_model, "gpt-test")
        self.assertIn("Schreibanweisung", patch.text_generation.system_prompt)
        self.assertEqual(
            patch.text_generation.prompt_suggestions,
            ["Schreibe eine Zusammenfassung", "Nenne die nächsten Schritte"],
        )

        with self.assertRaises(ValidationError):
            AppSettingsPatch.model_validate({"text_generation": {"provider": "cloud-auto"}})
        with self.assertRaises(ValidationError):
            AppSettingsPatch.model_validate({"text_generation": {"system_prompt": "zu kurz"}})
        with self.assertRaises(ValidationError):
            AppSettingsPatch.model_validate(
                {"text_generation": {"prompt_suggestions": [f"Prompt {index}" for index in range(7)]}}
            )
        with self.assertRaises(ValidationError):
            AppSettingsPatch.model_validate({"text_generation": {"prompt_suggestions": ["   "]}})

        empty = AppSettingsPatch.model_validate({"text_generation": {"prompt_suggestions": []}})
        self.assertEqual(empty.text_generation.prompt_suggestions, [])

    def test_rag_context_limits_accept_valid_values(self) -> None:
        payload = AppSettingsPatch.model_validate({"rag": {"max_context_chars": 16000}})
        self.assertEqual(payload.rag.max_context_chars, 16000)

    def test_wiki_trust_defaults_and_limits_are_present(self) -> None:
        defaults = AppSettingsRead.model_validate({})
        self.assertIs(defaults.wiki.enabled, True)
        self.assertIs(defaults.wiki.llm_claim_extraction, True)
        self.assertIs(defaults.wiki.require_review_for_chat_capture, True)

        patch = AppSettingsPatch.model_validate({"wiki": {"page_limit": 8, "claim_limit": 40}})
        self.assertEqual(patch.wiki.page_limit, 8)
        self.assertEqual(patch.wiki.claim_limit, 40)

        with self.assertRaises(ValidationError):
            AppSettingsPatch.model_validate({"wiki": {"claim_limit": 2}})
        with self.assertRaises(ValidationError):
            AppSettingsPatch.model_validate({"wiki": {"require_review_for_chat_capture": False}})

    def test_rag_overlap_rejects_greater_or_equal_chunk_size(self) -> None:
        with self.assertRaises(ValidationError):
            AppSettingsRead.model_validate({"rag": {"chunk_chars": 2000, "chunk_overlap_chars": 2000}})

    def test_ocr_engine_accepts_supported_values(self) -> None:
        payload = AppSettingsPatch.model_validate({"ocr": {"engine": "easyocr"}})
        self.assertEqual(payload.ocr.engine.value, "easyocr")

    def test_ocr_engine_rejects_invalid_value(self) -> None:
        with self.assertRaises(ValidationError):
            AppSettingsPatch.model_validate({"ocr": {"engine": "legacyocr"}})


if __name__ == "__main__":
    unittest.main()
