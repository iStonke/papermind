from copy import deepcopy
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import BadRequestError, ForbiddenError
from app.models.global_setting import GlobalSetting
from app.models.user_setting import UserSetting
from app.schemas.speech_options import SpeechOptions
from app.schemas.related_preferences import RelatedPreferences
from app.schemas.settings import (
    ANSWER_PROMPT_TEMPLATE_DEFAULT,
    AppSettingsPatch,
    AppSettingsRead,
    NUMERIC_PROMPT_TEMPLATE_DEFAULT,
    NOTE_WRITING_PROMPT_SUGGESTIONS_DEFAULT,
    NOTE_WRITING_SYSTEM_PROMPT_DEFAULT,
    SUMMARY_PROMPT_TEMPLATE_DEFAULT,
    SYSTEM_PROMPT_DEFAULT,
)

DEFAULT_SETTINGS: dict[str, Any] = {
    "ui": {
        "related_documents": RelatedPreferences().model_dump(mode="json"),
        "theme_mode": "system",
        "start_view": "all",
        "search_scope_default": "current",
        "showFilenameSuffix": True,
        "previewDrawerGradientEnabled": True,
        "drawerRememberState": True,
        "tagDrawerRememberState": True,
        "sidebar_show_recent": True,
        "sidebar_show_untagged": True,
        "sidebar_show_chat": True,
        "sidebar_show_case_files": True,
        "sidebar_show_lernraum": True,
        "sidebar_primary_order": "notes_first",
        "sidebar_sections": [
            {"key": "tags", "visible": True},
            {"key": "kategorien", "visible": True},
        ],
        "sidebar_quick_actions": ["scan", "import", "note", "thought"],
        "dashboard_layout": [],
        "correspondent_prefer_short_name": True,
        "correspondent_show_parent": False,
        "correspondent_search_aliases": True,
        "correspondent_show_suggestions": True,
        "correspondent_duplicate_dismissals": [],
        "dashboard_show_import_action": True,
        "dashboard_show_note_action": True,
        "sidebar_max_tags": 5,
        "sidebar_max_categories": 5,
        "notes_default_view": "remember",
        "notes_sort_order": "updated",
        "notes_thought_capture_target": "last",
        "notes_lecture_layout": "side",
        "notes_writing_width": "comfortable",
        "notes_paragraph_spacing": "comfortable",
        "notes_font_family": "sans",
        "notes_font_size": "medium",
        "notes_line_spacing": "comfortable",
        "notes_heading_spacing": "comfortable",
        "notes_block_spacing": "comfortable",
        "notes_spellcheck_enabled": True,
        "notes_tts_language_mode": "auto",
        "notes_tts_voice": "standard",
        "notes_tts_options": SpeechOptions().model_dump(),
        "notes_text_replacements": [],
    },
    "documents": {
        "auto_ocr": True,
        "auto_tagging": False,
        "auto_open_import_inbox": False,
        "sort_order": "newest",
        "recent_import_window_hours": 24,
        "trash_retention_days": 30,
    },
    "llm": {
        "system_prompt": SYSTEM_PROMPT_DEFAULT,
        "answer_prompt_template": ANSWER_PROMPT_TEMPLATE_DEFAULT,
        "summary_prompt_template": SUMMARY_PROMPT_TEMPLATE_DEFAULT,
        "numeric_prompt_template": NUMERIC_PROMPT_TEMPLATE_DEFAULT,
        "temperature": 0.15,
        "top_p": 0.9,
        # Auf dem Pi bestimmt die Ausgabelänge die wahrgenommene Wartezeit. Die
        # Antwortvorlagen verlangen präzise Kurzantworten, keine Aufsätze.
        "max_output_tokens": 420,
        "embedding_model_name": "hash-384-v1",
    },
    "rag": {
        "top_k": 5,
        "min_score": 0.0,
        "max_context_chars": 6500,
        "chunk_chars": 1000,
        "chunk_overlap_chars": 100,
        "rerank_enabled": False,
        "rerank_top_k": 20,
        "rerank_final_k": 8,
    },
    "ocr": {
        "engine": "tesseract",
        "language": "deu+eng",
        "enable_layout": True,
        "enable_table_detection": True,
        "deskew": True,
        "denoise": True,
        "use_unpaper": False,
        "dpi_target": 300,
        "postprocess_hyphenation": True,
        "remove_headers_footers": True,
        "scan_cleanup": "white",
    },
    "quality": {
        "enable_answer_checks": True,
        "enable_self_critique": False,
    },
    "wiki": {
        "enabled": True,
        "auto_compile": True,
        "llm_claim_extraction": True,
        "chat_retrieval": True,
        "require_review_for_chat_capture": True,
        "page_limit": 6,
        "claim_limit": 24,
    },
    "retention": {
        "enabled": True,
        # Grundlagen-Quelle für die KI-Aufbewahrungsbewertung. usage_mode gibt den
        # rechtlichen Kontext vor (geschäftlich → §147 AO/§257 HGB greifen; privat →
        # meist keine Pflicht). rules liefert kuratierte Default-Fristen pro Dokument-
        # typ, die als Hausregel in den Prompt einfließen (Text bleibt maßgeblich).
        "usage_mode": "business",
        "rules": [
            {"document_type": "Rechnung", "paper_original": "scan_sufficient", "period_years": 10, "basis": "§ 147 AO"},
            {"document_type": "Kontoauszug", "paper_original": "scan_sufficient", "period_years": 10, "basis": "§ 257 HGB"},
            {"document_type": "Vertrag", "paper_original": "unclear", "period_years": None, "basis": "Einzelfall – Original ggf. nötig"},
            {"document_type": "Zeugnis", "paper_original": "keep", "period_years": -1, "basis": "Beweiswert des Originals"},
            {"document_type": "Werbung", "paper_original": "not_applicable", "period_years": None, "basis": ""},
        ],
    },
    "ollama": {
        # LLM-gestützte Metadaten-Erkennung beim Import (Titel/Betreff/Datum/Kategorie/Tags).
        # base_url zeigt auf den Host, da das Backend im Docker-Container läuft und Ollama
        # nativ auf dem Mac (Metal-GPU) bedient wird. Bei Nichterreichbarkeit fällt die
        # Erkennung automatisch auf die regelbasierte Extraktion zurück.
        "enabled": True,
        "base_url": "http://host.docker.internal:11434",
        "model": "llama3.2:3b",
        # Modell für den Frage/Antwort-Chat (RAG). Getrennt von `model`, damit
        # Nutzer Qualität vs. Geschwindigkeit selbst wählen können.
        "chat_model": "llama3.2:3b",
        "timeout_seconds": 90.0,
        "max_input_chars": 1500,
    },
    # Ausschließlich freie Textgenerierung im Notizeditor. Dokumentenwissen
    # bleibt unabhängig davon fest an ollama.chat_model gebunden.
    "text_generation": {
        "enabled": True,
        "provider": "ollama",
        "ollama_model": "llama3.2:3b",
        "openai_model": "gpt-5.6-luna",
        "anthropic_model": "claude-haiku-4-5",
        "system_prompt": NOTE_WRITING_SYSTEM_PROMPT_DEFAULT,
        "prompt_suggestions": list(NOTE_WRITING_PROMPT_SUGGESTIONS_DEFAULT),
        "note_context_chars": 6000,
        "max_output_tokens": 900,
        "temperature": 0.35,
    },
    # Eigener Abschnitt – bewusst NICHT Teil von AppSettingsRead/Patch, damit das
    # NAS-Passwort nicht über die generische Settings-API ausgeliefert wird. Wird
    # über /api/backup verwaltet; der Persist-Code erhält unbekannte Keys.
    "backup": {
        "enabled": False,
        "nas_host": "",
        "nas_share": "",
        "nas_folder": "papermind",
        "nas_username": "",
        "nas_password": "",
        "frequency": "daily",
        "time": "03:00",
        "weekday": 6,
        "retention": 7,
        "retention_daily": 7,
        "retention_weekly": 5,
        "retention_monthly": 12,
        "secondary_enabled": False,
        "secondary_nas_host": "",
        "secondary_nas_share": "",
        "secondary_nas_folder": "papermind",
        "secondary_nas_username": "",
        "secondary_nas_password": "",
    },
    # Reiter „Hintergrund“ (System): Zeitpläne der Hintergrundläufe.
    "background": {
        "night_start_hour": 1,
        "night_end_hour": 6,
        "night_skip_date": None,
        "case_summary": "night",
        "ocr_backfill": "hourly",
        "wiki_backfill": "immediate",
        "wiki_lint": "night",
        "wiki_quotes": "night",
        "wiki_lint_fix": True,
    },
    "meta": {
        "version": 1,
    },
}


def _adopt_legacy_background(base: dict[str, Any]) -> None:
    """Frühere Einzelschalter einmalig in den Abschnitt „background“ übernehmen.

    ``ollama.case_summary_schedule`` (Nachtfenster-Vorarbeit) und
    ``documents.ocr_backfill_enabled`` gibt es nicht mehr; ohne Abschnitt
    „background“ bestimmen sie dessen Startwerte.
    """
    if isinstance(base.get("background"), dict):
        return
    adopted: dict[str, Any] = {}
    ollama = base.get("ollama") if isinstance(base.get("ollama"), dict) else {}
    if ollama.get("case_summary_schedule") in ("night", "immediate"):
        adopted["case_summary"] = ollama["case_summary_schedule"]
    documents = base.get("documents") if isinstance(base.get("documents"), dict) else {}
    if documents.get("ocr_backfill_enabled") is False:
        adopted["ocr_backfill"] = "off"
    if adopted:
        base["background"] = adopted

def _deep_merge_dict(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    merged = deepcopy(base)
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge_dict(merged[key], value)
        else:
            merged[key] = value
    return merged


def _merge_defaults(raw_settings: dict[str, Any] | None) -> dict[str, Any]:
    base = deepcopy(raw_settings) if isinstance(raw_settings, dict) else {}
    ui_settings = base.get("ui")
    if isinstance(ui_settings, dict):
        ui_settings.pop("color_variant", None)
        ui_settings.pop("sidebar_show_favorites", None)
        ui_settings.pop("autoHideDetailsDrawer", None)
    _adopt_legacy_background(base)
    return _deep_merge_dict(DEFAULT_SETTINGS, base)


class SettingsService:
    def __init__(self, db: Session, owner_id=None):
        self.db = db
        self.owner_id = owner_id

    def _user_ui_overrides(self) -> dict[str, Any]:
        """Gespeicherte Pro-Benutzer-``ui``-Werte (leer, wenn kein Owner/keine Zeile)."""
        if self.owner_id is None:
            return {}
        row = self.db.execute(
            select(UserSetting).where(UserSetting.user_id == self.owner_id)
        ).scalar_one_or_none()
        if row is None or not isinstance(row.settings_json, dict):
            return {}
        ui = row.settings_json.get("ui")
        if not isinstance(ui, dict):
            return {}
        clean_ui = dict(ui)
        legacy_keys = {"color_variant", "sidebar_show_favorites", "autoHideDetailsDrawer"}
        had_legacy_ui_setting = any(key in clean_ui for key in legacy_keys)
        clean_ui.pop("color_variant", None)
        clean_ui.pop("sidebar_show_favorites", None)
        clean_ui.pop("autoHideDetailsDrawer", None)
        if had_legacy_ui_setting:
            current = dict(row.settings_json)
            current["ui"] = clean_ui
            row.settings_json = current
            self.db.commit()
        return clean_ui

    def _get_or_create_row(self, *, for_update: bool = False) -> GlobalSetting:
        stmt = select(GlobalSetting).where(GlobalSetting.id == 1)
        if for_update:
            stmt = stmt.with_for_update()
        row = self.db.execute(stmt).scalar_one_or_none()
        if row is not None:
            return row

        row = GlobalSetting(id=1, settings_json=deepcopy(DEFAULT_SETTINGS))
        self.db.add(row)
        self.db.flush()
        return row

    @staticmethod
    def _raise_bad_request_from_validation(exc: ValidationError) -> None:
        raise BadRequestError(
            "Settings validation failed",
            details={"fields": exc.errors()},
        ) from exc

    @staticmethod
    def _normalize_version(value: Any) -> int:
        try:
            version = int(value)
        except (TypeError, ValueError):
            return 1
        return max(1, version)

    def _validate_and_prepare(
        self,
        raw_settings: dict[str, Any] | None,
        *,
        updated_at=None,
    ) -> tuple[AppSettingsRead, dict[str, Any]]:
        merged_with_defaults = _merge_defaults(raw_settings)
        try:
            validated = AppSettingsRead.model_validate(merged_with_defaults)
        except ValidationError as exc:
            self._raise_bad_request_from_validation(exc)

        normalized_known = validated.model_dump(mode="json", exclude={"meta": {"updated_at"}})
        persisted = dict(raw_settings) if isinstance(raw_settings, dict) else {}
        persisted["ui"] = normalized_known["ui"]
        persisted["documents"] = normalized_known["documents"]
        persisted["llm"] = normalized_known["llm"]
        persisted["rag"] = normalized_known["rag"]
        persisted["ocr"] = normalized_known["ocr"]
        persisted["quality"] = normalized_known["quality"]
        persisted["wiki"] = normalized_known["wiki"]
        persisted["retention"] = normalized_known["retention"]
        persisted["ollama"] = normalized_known["ollama"]
        persisted["text_generation"] = normalized_known["text_generation"]
        persisted["background"] = normalized_known["background"]
        persisted_meta = dict(normalized_known.get("meta") or {})
        persisted_meta.pop("updated_at", None)
        persisted_meta["version"] = self._normalize_version(persisted_meta.get("version"))
        persisted["meta"] = persisted_meta

        response_payload = dict(normalized_known)
        response_payload["meta"] = {
            **persisted_meta,
            "updated_at": updated_at,
        }
        read_model = AppSettingsRead.model_validate(response_payload)
        return read_model, persisted

    def _next_version(self, current: dict[str, Any] | None) -> int:
        current_meta = current.get("meta") if isinstance(current, dict) else {}
        current_version = self._normalize_version((current_meta or {}).get("version"))
        return current_version + 1

    def get_settings(self) -> AppSettingsRead:
        row = self._get_or_create_row()
        validated, persisted = self._validate_and_prepare(row.settings_json, updated_at=row.updated_at)
        if row.settings_json != persisted:
            row.settings_json = persisted
            self.db.commit()
            self.db.refresh(row)
            validated, persisted = self._validate_and_prepare(row.settings_json, updated_at=row.updated_at)
        # Pro-Benutzer-ui über die globalen Werte legen (nur Web-Kontext).
        user_ui = self._user_ui_overrides()
        if user_ui:
            merged = _deep_merge_dict(persisted, {"ui": user_ui})
            validated, _ = self._validate_and_prepare(merged, updated_at=row.updated_at)
        return validated

    def apply_patch(self, payload: dict[str, Any] | AppSettingsPatch, *, is_admin: bool) -> AppSettingsRead:
        """Teilt einen Settings-Patch: ``ui`` → Pro-Benutzer; alles andere → global
        (nur Admin). Nicht-Admins mit Nicht-ui-Keys werden mit 403 abgewiesen."""
        parsed = self._coerce_patch_payload(payload)
        patch_data = parsed.model_dump(exclude_unset=True, mode="json")
        ui_patch = patch_data.pop("ui", None)
        if patch_data and not is_admin:
            raise ForbiddenError("Nur Administratoren dürfen Systemeinstellungen ändern")
        if patch_data:
            self.update_settings_patch_data(patch_data)
        if ui_patch is not None:
            self.update_user_ui(ui_patch)
        return self.get_settings()

    def update_user_ui(self, ui_patch: dict[str, Any]) -> AppSettingsRead:
        if self.owner_id is None:
            raise BadRequestError("No user context for per-user settings")
        row = self.db.execute(
            select(UserSetting).where(UserSetting.user_id == self.owner_id).with_for_update()
        ).scalar_one_or_none()
        clean_ui = dict(ui_patch or {})
        if row is None:
            row = UserSetting(user_id=self.owner_id, settings_json={"ui": clean_ui})
            self.db.add(row)
        else:
            current = row.settings_json if isinstance(row.settings_json, dict) else {}
            current_ui = current.get("ui") if isinstance(current.get("ui"), dict) else {}
            row.settings_json = {**current, "ui": _deep_merge_dict(current_ui, clean_ui)}
        self.db.commit()
        return self.get_settings()

    def _coerce_patch_payload(self, payload: dict[str, Any] | AppSettingsPatch) -> AppSettingsPatch:
        if isinstance(payload, AppSettingsPatch):
            return payload
        try:
            return AppSettingsPatch.model_validate(payload or {})
        except ValidationError as exc:
            self._raise_bad_request_from_validation(exc)

    def update_settings(self, payload: dict[str, Any] | AppSettingsPatch) -> AppSettingsRead:
        parsed_payload = self._coerce_patch_payload(payload)
        patch_data = parsed_payload.model_dump(exclude_unset=True, mode="json")
        return self.update_settings_patch_data(patch_data)

    def set_night_skip(self, skip: bool) -> AppSettingsRead:
        """Laufendes bzw. bevorstehendes Nachtfenster einmalig aussetzen oder das zurücknehmen."""
        from app.services import background_schedule as schedule

        day = schedule.skippable_day(schedule.local_now(), schedule.window_of(self.get_settings())) if skip else None
        return self.update_settings_patch_data({"background": {"night_skip_date": day.isoformat() if day else None}})

    @staticmethod
    def _follow_night_window(current: dict[str, Any], merged: dict[str, Any]) -> None:
        """Neue Uhrzeiten: Ein ausgesetztes Fenster bleibt das laufende bzw. bevorstehende."""
        from app.services import background_schedule as schedule

        old = AppSettingsRead.model_validate(_merge_defaults(current)).background
        new = _merge_defaults(merged)["background"]
        hours = (new["night_start_hour"], new["night_end_hour"])
        if old.night_skip_date is None or hours == (old.night_start_hour, old.night_end_hour):
            return
        local = schedule.local_now()
        skipped = schedule.night_state(local, schedule.window_of(old))["night_skipped"]
        merged["background"]["night_skip_date"] = schedule.skippable_day(local, hours).isoformat() if skipped else None

    def update_settings_patch_data(self, patch_data: dict[str, Any]) -> AppSettingsRead:
        if not patch_data:
            return self.get_settings()

        row = self._get_or_create_row(for_update=True)
        current = row.settings_json if isinstance(row.settings_json, dict) else {}
        merged = _deep_merge_dict(current, patch_data)
        if {"night_start_hour", "night_end_hour"} & set(patch_data.get("background") or {}):
            self._follow_night_window(current, merged)
        next_version = self._next_version(current)
        merged_meta = merged.get("meta") if isinstance(merged.get("meta"), dict) else {}
        merged["meta"] = {
            **merged_meta,
            "version": next_version,
        }

        validated, persisted = self._validate_and_prepare(merged, updated_at=row.updated_at)
        row.settings_json = persisted
        self.db.commit()
        self.db.refresh(row)
        validated, _ = self._validate_and_prepare(row.settings_json, updated_at=row.updated_at)
        return validated

    def reset_prompts(self) -> AppSettingsRead:
        row = self._get_or_create_row(for_update=True)
        current = row.settings_json if isinstance(row.settings_json, dict) else {}
        llm_payload = dict((current.get("llm") or {})) if isinstance(current.get("llm"), dict) else {}
        llm_payload["system_prompt"] = SYSTEM_PROMPT_DEFAULT
        llm_payload["answer_prompt_template"] = ANSWER_PROMPT_TEMPLATE_DEFAULT
        llm_payload["summary_prompt_template"] = SUMMARY_PROMPT_TEMPLATE_DEFAULT
        llm_payload["numeric_prompt_template"] = NUMERIC_PROMPT_TEMPLATE_DEFAULT
        merged = _deep_merge_dict(current, {"llm": llm_payload})
        merged_meta = merged.get("meta") if isinstance(merged.get("meta"), dict) else {}
        merged["meta"] = {
            **merged_meta,
            "version": self._next_version(current),
        }
        validated, persisted = self._validate_and_prepare(merged, updated_at=row.updated_at)
        row.settings_json = persisted
        self.db.commit()
        self.db.refresh(row)
        validated, _ = self._validate_and_prepare(row.settings_json, updated_at=row.updated_at)
        return validated
