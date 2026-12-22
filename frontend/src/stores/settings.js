import { defaultSpeechOptions, normalizeSpeechOptions } from '../utils/speechSettings.js';
import { normalizeRelatedPreferences } from '../utils/relatedPreferences.js';
import { defineSessionStore as defineStore } from './sessionStores.js';
import {
  ANSWER_PROMPT_TEMPLATE_DEFAULT,
  NOTE_WRITING_PROMPT_SUGGESTIONS_DEFAULT,
  NOTE_WRITING_SYSTEM_PROMPT_DEFAULT,
  NUMERIC_PROMPT_TEMPLATE_DEFAULT,
  SUMMARY_PROMPT_TEMPLATE_DEFAULT,
  SYSTEM_PROMPT_DEFAULT
} from '../constants/promptDefaults.js';
import {
  START_VIEW_OPTIONS,
  normalizeDashboardLayout,
  normalizeNoteTextReplacements,
  normalizeSidebarPrimaryOrder,
  normalizeSidebarQuickActions,
  normalizeSidebarSections,
} from '../utils/settingsApi.js';

const THEME_MODE_VALUES = new Set(['light', 'dark', 'system']);
const SEARCH_SCOPE_DEFAULT_VALUES = new Set(['current', 'all']);
const NOTES_DEFAULT_VIEW_VALUES = new Set(['list', 'focus', 'remember']);
const NOTES_SORT_ORDER_VALUES = new Set(['updated', 'created', 'opened', 'title']);
const NOTES_THOUGHT_CAPTURE_TARGET_VALUES = new Set(['daily', 'last']);
const NOTES_LECTURE_LAYOUT_VALUES = new Set(['side', 'stacked', 'text']);
const NOTES_WRITING_WIDTH_VALUES = new Set(['compact', 'comfortable', 'wide']);
const NOTES_PARAGRAPH_SPACING_VALUES = new Set(['compact', 'comfortable', 'spacious']);
const NOTES_FONT_FAMILY_VALUES = new Set([
  'sans',
  'inter',
  'source-sans',
  'atkinson',
  'serif',
  'source-serif',
  'mono',
]);
const NOTES_FONT_SIZE_VALUES = new Set(['small', 'medium', 'large']);
const NOTES_SPACING_VALUES = new Set(['compact', 'comfortable', 'spacious']);
const NOTES_TTS_VOICE_VALUES = new Set(['standard', 'neutral', 'amused', 'sleepy', 'whisper']);
const NOTES_TTS_LANGUAGE_MODE_VALUES = new Set(['auto', 'de', 'en']);
const TEXT_GENERATION_PROVIDER_VALUES = new Set(['ollama', 'openai', 'anthropic']);
const SORT_ORDER_VALUES = new Set([
  'newest',
  'oldest',
  'document_date_desc',
  'document_date_asc',
  'name_asc',
  'name_desc',
  'last_opened'
]);
const OCR_ENGINE_VALUES = new Set(['tesseract', 'paddleocr', 'easyocr', 'abbyy']);
const SCAN_CLEANUP_VALUES = new Set(['off', 'white', 'bw']);
const OCR_DOC_LANG_VALUES = new Set(['de', 'en', 'auto', 'multi']);
const EMBEDDING_MODEL_FALLBACK = 'hash-384-v1';
const DRAWER_EXPANDED_STORAGE_KEY  = 'pm.drawerExpanded';
const DRAWER_HEIGHT_STORAGE_KEY    = 'pm.drawerHeight';
const DRAWER_HEIGHT_DEFAULT        = 320;
const DRAWER_HEIGHT_MIN            = 180;
const DRAWER_HEIGHT_MAX            = 720;
const TAG_DRAWER_EXPANDED_STORAGE_KEY = 'pm.tagFilterDrawerExpanded';
const ANIMATIONS_ENABLED_STORAGE_KEY = 'pm.animationsEnabled';
const SCAN_LINE_ANIMATION_ENABLED_STORAGE_KEY = 'pm.scanLineAnimationEnabled';

function toInt(value, fallback) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) {
    return fallback;
  }
  return Math.round(parsed);
}

function toNumber(value, fallback) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) {
    return fallback;
  }
  return parsed;
}

function clamp(value, min, max, fallback) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed) || parsed < min || parsed > max) {
    return fallback;
  }
  return parsed;
}

function clampInt(value, min, max, fallback) {
  const parsed = toInt(value, Number.NaN);
  if (!Number.isFinite(parsed) || parsed < min || parsed > max) {
    return fallback;
  }
  return parsed;
}

function normalizePrompt(rawValue, fallback, minLength = 50) {
  const normalized = String(rawValue ?? '')
    .replace(/\r\n/g, '\n')
    .trim();
  if (normalized.length < minLength) {
    return fallback;
  }
  return normalized;
}

function normalizeString(rawValue, fallback, minLength = 1) {
  const normalized = String(rawValue ?? '').trim();
  if (normalized.length < minLength) {
    return fallback;
  }
  return normalized;
}

function normalizeNotePromptSuggestions(rawValue, fallback) {
  if (!Array.isArray(rawValue)) return [...fallback];
  return rawValue
    .filter((value) => typeof value === 'string')
    .map((value) => value.replace(/\s+/g, ' ').trim())
    .filter((value) => value.length > 0 && value.length <= 160)
    .slice(0, 6);
}

function normalizeApiBaseUrl(apiBaseUrl) {
  return String(apiBaseUrl || '').replace(/\/$/, '');
}

function createDefaultSettings() {
  return {
    ui: {
      related_documents: normalizeRelatedPreferences(null),
      theme_mode: 'system',
      start_view: 'all',
      search_scope_default: 'current',
      showFilenameSuffix: true,
      previewDrawerGradientEnabled: true,
      drawerRememberState: true,
      tagDrawerRememberState: true,
      sidebar_show_recent: true,
      sidebar_show_untagged: true,
      sidebar_show_no_text: true,
      sidebar_show_chat: true,
      sidebar_show_case_files: true,
      sidebar_show_lernraum: true,
      sidebar_primary_order: 'notes_first',
      sidebar_sections: normalizeSidebarSections(null),
      sidebar_quick_actions: normalizeSidebarQuickActions(null),
      dashboard_layout: normalizeDashboardLayout(null),
      correspondent_show_parent: false,
      correspondent_search_aliases: true,
      correspondent_show_suggestions: true,
      correspondent_duplicate_dismissals: [],
      dashboard_show_import_action: true,
      dashboard_show_note_action: true,
      sidebar_max_tags: 5,
      sidebar_max_categories: 5,
      notes_default_view: 'remember',
      notes_sort_order: 'updated',
      notes_thought_capture_target: 'last',
      // Zuletzt gewähltes Vorlesungs-Layout, Vorgabe für neue Vorlesungsnotizen.
      notes_lecture_layout: 'side',
      notes_writing_width: 'comfortable',
      notes_paragraph_spacing: 'comfortable',
      notes_font_family: 'sans',
      notes_font_size: 'medium',
      notes_line_spacing: 'comfortable',
      notes_heading_spacing: 'comfortable',
      notes_block_spacing: 'comfortable',
      notes_spellcheck_enabled: true,
      notes_tts_language_mode: 'auto',
      notes_tts_voice: 'standard',
      notes_tts_options: defaultSpeechOptions(),
      notes_text_replacements: []
    },
    documents: {
      auto_ocr: true,
      auto_tagging: false,
      auto_open_import_inbox: false,
      sort_order: 'newest',
      recent_import_window_hours: 24,
      trash_retention_days: 30,
      ocr_doc_lang: 'de'
    },
    llm: {
      system_prompt: SYSTEM_PROMPT_DEFAULT,
      answer_prompt_template: ANSWER_PROMPT_TEMPLATE_DEFAULT,
      summary_prompt_template: SUMMARY_PROMPT_TEMPLATE_DEFAULT,
      numeric_prompt_template: NUMERIC_PROMPT_TEMPLATE_DEFAULT,
      temperature: 0.15,
      top_p: 0.9,
      max_output_tokens: 420,
      embedding_model_name: EMBEDDING_MODEL_FALLBACK
    },
    rag: {
      top_k: 5,
      min_score: 0.0,
      max_context_chars: 6500,
      chunk_chars: 1000,
      chunk_overlap_chars: 100,
      rerank_enabled: false,
      rerank_top_k: 20,
      rerank_final_k: 8
    },
    ocr: {
      engine: 'tesseract',
      language: 'deu+eng',
      enable_layout: true,
      enable_table_detection: true,
      deskew: true,
      denoise: true,
      use_unpaper: false,
      dpi_target: 300,
      postprocess_hyphenation: true,
      remove_headers_footers: true,
      scan_cleanup: 'bw'
    },
    ollama: {
      enabled: true,
      base_url: 'http://host.docker.internal:11434',
      model: 'llama3.2:3b',
      chat_model: 'llama3.2:3b',
      timeout_seconds: 90,
      max_input_chars: 1500
    },
    text_generation: {
      enabled: true,
      provider: 'ollama',
      ollama_model: 'llama3.2:3b',
      openai_model: 'gpt-5.6-luna',
      anthropic_model: 'claude-haiku-4-5',
      system_prompt: NOTE_WRITING_SYSTEM_PROMPT_DEFAULT,
      prompt_suggestions: [...NOTE_WRITING_PROMPT_SUGGESTIONS_DEFAULT],
      note_context_chars: 6000,
      max_output_tokens: 900,
      temperature: 0.35
    },
    quality: {
      enable_answer_checks: true,
      enable_self_critique: false
    },
    wiki: {
      enabled: true,
      auto_compile: true,
      llm_claim_extraction: true,
      chat_retrieval: true,
      require_review_for_chat_capture: true,
      page_limit: 6,
      claim_limit: 24
    },
    retention: {
      enabled: true,
      usage_mode: 'business',
      rules: []
    },
    // Reiter „Hintergrund“: Zeitpläne der Hintergrundläufe (global, nur Admins).
    background: {
      night_start_hour: 1,
      night_end_hour: 6,
      case_summary: 'night',
      ocr_backfill: 'hourly',
      wiki_backfill: 'immediate',
      wiki_lint: 'night',
      wiki_quotes: 'night',
      wiki_lint_fix: true
    },
    meta: {
      version: 1,
      updated_at: null
    }
  };
}

const BACKGROUND_CHOICES = {
  case_summary: ['night', 'immediate', 'off'],
  ocr_backfill: ['hourly', 'night', 'off'],
  wiki_backfill: ['immediate', 'night'],
  wiki_lint: ['night', 'off'],
  wiki_quotes: ['night', 'immediate', 'off']
};

function normalizeBackground(raw, defaults) {
  const fallback = defaults.background;
  const result = {
    night_start_hour: clampInt(raw?.night_start_hour, 0, 23, fallback.night_start_hour),
    night_end_hour: clampInt(raw?.night_end_hour, 0, 23, fallback.night_end_hour),
    wiki_lint_fix: typeof raw?.wiki_lint_fix === 'boolean' ? raw.wiki_lint_fix : fallback.wiki_lint_fix
  };
  for (const [key, choices] of Object.entries(BACKGROUND_CHOICES)) {
    result[key] = choices.includes(raw?.[key]) ? raw[key] : fallback[key];
  }
  return result;
}

function cloneRetentionRules(rulesValue) {
  return Array.isArray(rulesValue) ? rulesValue.map((rule) => ({ ...rule })) : [];
}

const RETENTION_PAPER_VALUES = new Set(['unclear', 'keep', 'scan_sufficient', 'not_applicable']);
const RETENTION_USAGE_VALUES = new Set(['private', 'business']);

function normalizeRetentionRule(rawRule) {
  if (!rawRule || typeof rawRule !== 'object') return null;
  const documentType = normalizeString(rawRule.document_type, '', 1);
  if (!documentType) return null;
  const paperOriginal = RETENTION_PAPER_VALUES.has(rawRule.paper_original) ? rawRule.paper_original : 'unclear';
  let periodYears = null;
  if (rawRule.period_years === -1 || (Number.isFinite(Number(rawRule.period_years)) && rawRule.period_years !== null && rawRule.period_years !== '')) {
    periodYears = Number(rawRule.period_years);
  }
  const basis = typeof rawRule.basis === 'string' ? rawRule.basis.trim().slice(0, 200) : '';
  return { document_type: documentType.slice(0, 64), paper_original: paperOriginal, period_years: periodYears, basis };
}

function normalizeRetention(rawRetention, defaults) {
  const enabled = typeof rawRetention?.enabled === 'boolean'
    ? rawRetention.enabled
    : defaults.retention.enabled;
  const usageMode = RETENTION_USAGE_VALUES.has(rawRetention?.usage_mode)
    ? rawRetention.usage_mode
    : defaults.retention.usage_mode;
  const rules = Array.isArray(rawRetention?.rules)
    ? rawRetention.rules.map(normalizeRetentionRule).filter(Boolean)
    : cloneRetentionRules(defaults.retention.rules);
  return { enabled, usage_mode: usageMode, rules };
}

function cloneUi(uiValue) {
  return {
    ...uiValue,
    sidebar_sections: normalizeSidebarSections(uiValue?.sidebar_sections),
    sidebar_quick_actions: normalizeSidebarQuickActions(uiValue?.sidebar_quick_actions),
    dashboard_layout: normalizeDashboardLayout(uiValue?.dashboard_layout),
    notes_text_replacements: normalizeNoteTextReplacements(uiValue?.notes_text_replacements),
  };
}

function cloneSettings(settingsValue) {
  return {
    ui: cloneUi(settingsValue.ui),
    documents: { ...settingsValue.documents },
    llm: { ...settingsValue.llm },
    rag: { ...settingsValue.rag },
    ocr: { ...settingsValue.ocr },
    quality: { ...settingsValue.quality },
    wiki: { ...settingsValue.wiki },
    ollama: { ...settingsValue.ollama },
    text_generation: {
      ...settingsValue.text_generation,
      prompt_suggestions: Array.isArray(settingsValue.text_generation?.prompt_suggestions)
        ? [...settingsValue.text_generation.prompt_suggestions]
        : [...NOTE_WRITING_PROMPT_SUGGESTIONS_DEFAULT]
    },
    retention: {
      enabled: settingsValue.retention?.enabled !== false,
      usage_mode: settingsValue.retention?.usage_mode || 'business',
      rules: cloneRetentionRules(settingsValue.retention?.rules)
    },
    background: { ...settingsValue.background },
    meta: { ...settingsValue.meta }
  };
}

function assignSettings(target, source) {
  Object.assign(target.ui, source.ui);
  if (source.ui && 'sidebar_sections' in source.ui) {
    target.ui.sidebar_sections = normalizeSidebarSections(source.ui.sidebar_sections);
  }
  if (source.ui && 'sidebar_quick_actions' in source.ui) {
    target.ui.sidebar_quick_actions = normalizeSidebarQuickActions(source.ui.sidebar_quick_actions);
  }
  if (source.ui && 'dashboard_layout' in source.ui) {
    target.ui.dashboard_layout = normalizeDashboardLayout(source.ui.dashboard_layout);
  }
  if (source.ui && 'notes_text_replacements' in source.ui) {
    target.ui.notes_text_replacements = normalizeNoteTextReplacements(source.ui.notes_text_replacements);
  }
  Object.assign(target.documents, source.documents);
  Object.assign(target.llm, source.llm);
  Object.assign(target.rag, source.rag);
  Object.assign(target.ocr, source.ocr);
  Object.assign(target.quality, source.quality);
  if (source.wiki) Object.assign(target.wiki, source.wiki);
  if (source.ollama) Object.assign(target.ollama, source.ollama);
  if (source.background) {
    if (!target.background) target.background = {};
    Object.assign(target.background, source.background);
  }
  if (source.text_generation) {
    Object.assign(target.text_generation, source.text_generation);
    if ('prompt_suggestions' in source.text_generation) {
      target.text_generation.prompt_suggestions = Array.isArray(source.text_generation.prompt_suggestions)
        ? [...source.text_generation.prompt_suggestions]
        : [];
    }
  }
  if (source.retention) {
    if ('enabled' in source.retention) target.retention.enabled = source.retention.enabled !== false;
    if ('usage_mode' in source.retention) target.retention.usage_mode = source.retention.usage_mode;
    if ('rules' in source.retention) target.retention.rules = cloneRetentionRules(source.retention.rules);
  }
  Object.assign(target.meta, source.meta);
}

function readStoredAnimationsEnabled() {
  try {
    const raw = window.localStorage.getItem(ANIMATIONS_ENABLED_STORAGE_KEY);
    if (raw === '0') return false;
  } catch {
    // ignore
  }
  return true; // Standard: aktiviert
}

function readStoredScanLineAnimationEnabled() {
  try {
    const raw = window.localStorage.getItem(SCAN_LINE_ANIMATION_ENABLED_STORAGE_KEY);
    if (raw === '0') return false;
  } catch {
    // ignore
  }
  return true; // Standard: aktiviert
}

function readStoredDrawerExpanded() {
  try {
    const raw = window.localStorage.getItem(DRAWER_EXPANDED_STORAGE_KEY);
    if (raw === '1') {
      return true;
    }
    if (raw === '0') {
      return false;
    }
  } catch {
    // ignore storage access errors
  }
  return false;
}

function clampDrawerHeight(value) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) {
    return DRAWER_HEIGHT_DEFAULT;
  }
  return Math.round(Math.min(Math.max(parsed, DRAWER_HEIGHT_MIN), DRAWER_HEIGHT_MAX));
}

function readStoredDrawerHeight() {
  try {
    const raw = window.localStorage.getItem(DRAWER_HEIGHT_STORAGE_KEY);
    if (raw !== null) {
      return clampDrawerHeight(raw);
    }
  } catch {
    // ignore storage access errors
  }
  return DRAWER_HEIGHT_DEFAULT;
}

export const useSettingsStore = defineStore('settings', {
  state: () => {
    const defaults = createDefaultSettings();
    return {
      settings: cloneSettings(defaults),
      settingsDraft: cloneSettings(defaults),
      isSettingsLoading: false,
      isSettingSaving: {
        theme_mode: false,
        start_view: false,
        search_scope_default: false,
        auto_ocr: false,
        auto_tagging: false,
        scan_cleanup: false,
        auto_open_import_inbox: false,
        sort_order: false,
        recent_import_window_hours: false,
        trash_retention_days: false,
        show_filename_suffix: false,
        preview_drawer_gradient: false,
        drawer_remember_state: false,
        tag_drawer_remember_state: false,
        sidebar_primary_order: false,
        sidebar_sections: false,
        sidebar_quick_actions: false,
        sidebar_max_tags: false,
        sidebar_max_categories: false,
        notes_default_view: false,
        notes_sort_order: false,
        notes_thought_capture_target: false,
        notes_lecture_layout: false,
        notes_writing_width: false,
        notes_paragraph_spacing: false,
        notes_font_family: false,
        notes_font_size: false,
        notes_line_spacing: false,
        notes_heading_spacing: false,
        notes_block_spacing: false,
        notes_spellcheck_enabled: false,
        notes_tts_language_mode: false,
        notes_tts_voice: false,
        notes_tts_options: false,
        notes_text_replacements: false,
        text_generation_prompt_suggestions: false,
        text_generation_system_prompt: false,
        prompts: false,
        reset_prompts: false
      },
      drawerExpanded: false,
      drawerLastRemembered: readStoredDrawerExpanded(),
      drawerHeight: readStoredDrawerHeight(),
      hasLoadedSettings: false,
      animationsEnabled: readStoredAnimationsEnabled(),
      scanLineAnimationEnabled: readStoredScanLineAnimationEnabled()
    };
  },
  actions: {
    setDraftPatch(patch) {
      if (patch?.ui && typeof patch.ui === 'object') {
        Object.assign(this.settingsDraft.ui, patch.ui);
      }
      if (patch?.documents && typeof patch.documents === 'object') {
        Object.assign(this.settingsDraft.documents, patch.documents);
      }
      if (patch?.llm && typeof patch.llm === 'object') {
        Object.assign(this.settingsDraft.llm, patch.llm);
      }
      if (patch?.rag && typeof patch.rag === 'object') {
        Object.assign(this.settingsDraft.rag, patch.rag);
      }
      if (patch?.ocr && typeof patch.ocr === 'object') {
        Object.assign(this.settingsDraft.ocr, patch.ocr);
      }
      if (patch?.ollama && typeof patch.ollama === 'object') {
        Object.assign(this.settingsDraft.ollama, patch.ollama);
      }
      if (patch?.text_generation && typeof patch.text_generation === 'object') {
        Object.assign(this.settingsDraft.text_generation, patch.text_generation);
      }
      if (patch?.quality && typeof patch.quality === 'object') {
        Object.assign(this.settingsDraft.quality, patch.quality);
      }
      if (patch?.wiki && typeof patch.wiki === 'object') {
        Object.assign(this.settingsDraft.wiki, patch.wiki);
      }
      if (patch?.retention && typeof patch.retention === 'object') {
        if ('enabled' in patch.retention) this.settingsDraft.retention.enabled = patch.retention.enabled !== false;
        if ('usage_mode' in patch.retention) this.settingsDraft.retention.usage_mode = patch.retention.usage_mode;
        if (Array.isArray(patch.retention.rules)) {
          this.settingsDraft.retention.rules = cloneRetentionRules(patch.retention.rules);
        }
      }
      if (patch?.meta && typeof patch.meta === 'object') {
        Object.assign(this.settingsDraft.meta, patch.meta);
      }
    },

    normalizeSettingsPayload(payload) {
      const defaults = createDefaultSettings();
      const rawThemeMode = String(payload?.ui?.theme_mode || '').toLowerCase();
      const rawStartView = String(payload?.ui?.start_view || '').toLowerCase();
      const rawSearchScopeDefault = String(payload?.ui?.search_scope_default || '').toLowerCase();
      const rawNotesDefaultView = String(payload?.ui?.notes_default_view || '').toLowerCase();
      const rawNotesSortOrder = String(payload?.ui?.notes_sort_order || '').toLowerCase();
      const rawNotesThoughtCaptureTarget = String(payload?.ui?.notes_thought_capture_target || '').toLowerCase();
      const rawNotesLectureLayout = String(payload?.ui?.notes_lecture_layout || '').toLowerCase();
      const rawNotesWritingWidth = String(payload?.ui?.notes_writing_width || '').toLowerCase();
      const rawNotesParagraphSpacing = String(payload?.ui?.notes_paragraph_spacing || '').toLowerCase();
      const rawNotesFontFamily = String(payload?.ui?.notes_font_family || '').toLowerCase();
      const rawNotesFontSize = String(payload?.ui?.notes_font_size || '').toLowerCase();
      const rawNotesLineSpacing = String(payload?.ui?.notes_line_spacing || '').toLowerCase();
      const rawNotesHeadingSpacing = String(payload?.ui?.notes_heading_spacing || '').toLowerCase();
      const rawNotesBlockSpacing = String(payload?.ui?.notes_block_spacing || '').toLowerCase();
      const rawNotesTtsVoice = String(payload?.ui?.notes_tts_voice || '').toLowerCase();
      const rawNotesTtsLanguageMode = String(payload?.ui?.notes_tts_language_mode || '').toLowerCase();
      const rawSortOrder = String(payload?.documents?.sort_order || '').toLowerCase();
      const rawRecentImportWindow = Number(payload?.documents?.recent_import_window_hours);
      const rawTrashRetentionDays = Number(payload?.documents?.trash_retention_days);
      const rawOcrEngine = String(payload?.ocr?.engine || '').toLowerCase();
      const rawOcrDocLang = String(payload?.documents?.ocr_doc_lang || '').toLowerCase();
      const rawTextGenerationProvider = String(payload?.text_generation?.provider || '').toLowerCase();

      const chunkChars = clampInt(payload?.rag?.chunk_chars, 600, 20000, defaults.rag.chunk_chars);
      const overlapRaw = clampInt(
        payload?.rag?.chunk_overlap_chars,
        0,
        Math.max(0, chunkChars - 1),
        defaults.rag.chunk_overlap_chars
      );
      const chunkOverlapChars = overlapRaw >= chunkChars ? Math.max(0, chunkChars - 1) : overlapRaw;
      const rerankTopK = clampInt(payload?.rag?.rerank_top_k, 8, 100, defaults.rag.rerank_top_k);
      const rerankFinalK = clampInt(
        payload?.rag?.rerank_final_k,
        1,
        rerankTopK,
        Math.min(defaults.rag.rerank_final_k, rerankTopK)
      );

      return {
        ui: {
          related_documents: normalizeRelatedPreferences(payload?.ui?.related_documents),
          theme_mode: THEME_MODE_VALUES.has(rawThemeMode) ? rawThemeMode : defaults.ui.theme_mode,
          start_view: START_VIEW_OPTIONS.some(({ value }) => value === rawStartView) ? rawStartView : defaults.ui.start_view,
          search_scope_default: SEARCH_SCOPE_DEFAULT_VALUES.has(rawSearchScopeDefault)
            ? rawSearchScopeDefault
            : defaults.ui.search_scope_default,
          showFilenameSuffix:
            typeof payload?.ui?.showFilenameSuffix === 'boolean'
              ? payload.ui.showFilenameSuffix
              : defaults.ui.showFilenameSuffix,
          previewDrawerGradientEnabled:
            typeof payload?.ui?.previewDrawerGradientEnabled === 'boolean'
              ? payload.ui.previewDrawerGradientEnabled
              : defaults.ui.previewDrawerGradientEnabled,
          drawerRememberState:
            typeof payload?.ui?.drawerRememberState === 'boolean'
              ? payload.ui.drawerRememberState
              : defaults.ui.drawerRememberState,
          tagDrawerRememberState:
            typeof payload?.ui?.tagDrawerRememberState === 'boolean'
              ? payload.ui.tagDrawerRememberState
              : defaults.ui.tagDrawerRememberState,
          sidebar_show_recent:
            typeof payload?.ui?.sidebar_show_recent === 'boolean'
              ? payload.ui.sidebar_show_recent
              : defaults.ui.sidebar_show_recent,
          sidebar_show_untagged:
            typeof payload?.ui?.sidebar_show_untagged === 'boolean'
              ? payload.ui.sidebar_show_untagged
              : defaults.ui.sidebar_show_untagged,
          sidebar_show_no_text:
            typeof payload?.ui?.sidebar_show_no_text === 'boolean'
              ? payload.ui.sidebar_show_no_text
              : defaults.ui.sidebar_show_no_text,
          sidebar_show_chat:
            typeof payload?.ui?.sidebar_show_chat === 'boolean'
              ? payload.ui.sidebar_show_chat
              : defaults.ui.sidebar_show_chat,
          sidebar_show_case_files:
            typeof payload?.ui?.sidebar_show_case_files === 'boolean'
              ? payload.ui.sidebar_show_case_files
              : defaults.ui.sidebar_show_case_files,
          sidebar_show_lernraum:
            typeof payload?.ui?.sidebar_show_lernraum === 'boolean'
              ? payload.ui.sidebar_show_lernraum
              : defaults.ui.sidebar_show_lernraum,
          sidebar_primary_order: normalizeSidebarPrimaryOrder(payload?.ui?.sidebar_primary_order),
          sidebar_sections: normalizeSidebarSections(payload?.ui?.sidebar_sections),
          sidebar_quick_actions: normalizeSidebarQuickActions(payload?.ui?.sidebar_quick_actions),
          dashboard_layout: normalizeDashboardLayout(payload?.ui?.dashboard_layout),
          correspondent_show_parent: payload?.ui?.correspondent_show_parent ?? defaults.ui.correspondent_show_parent,
          correspondent_search_aliases: payload?.ui?.correspondent_search_aliases ?? defaults.ui.correspondent_search_aliases,
          correspondent_show_suggestions: payload?.ui?.correspondent_show_suggestions ?? defaults.ui.correspondent_show_suggestions,
          correspondent_duplicate_dismissals: Array.isArray(payload?.ui?.correspondent_duplicate_dismissals)
            ? payload.ui.correspondent_duplicate_dismissals.filter(value => typeof value === 'string')
            : [],
          dashboard_show_import_action:
            typeof payload?.ui?.dashboard_show_import_action === 'boolean'
              ? payload.ui.dashboard_show_import_action
              : defaults.ui.dashboard_show_import_action,
          dashboard_show_note_action:
            typeof payload?.ui?.dashboard_show_note_action === 'boolean'
              ? payload.ui.dashboard_show_note_action
              : defaults.ui.dashboard_show_note_action,
          sidebar_max_tags: clampInt(payload?.ui?.sidebar_max_tags, 0, 50, defaults.ui.sidebar_max_tags),
          sidebar_max_categories: clampInt(payload?.ui?.sidebar_max_categories, 0, 50, defaults.ui.sidebar_max_categories),
          notes_default_view: NOTES_DEFAULT_VIEW_VALUES.has(rawNotesDefaultView)
            ? rawNotesDefaultView
            : defaults.ui.notes_default_view,
          notes_sort_order: NOTES_SORT_ORDER_VALUES.has(rawNotesSortOrder)
            ? rawNotesSortOrder
            : defaults.ui.notes_sort_order,
          notes_thought_capture_target: NOTES_THOUGHT_CAPTURE_TARGET_VALUES.has(rawNotesThoughtCaptureTarget)
            ? rawNotesThoughtCaptureTarget
            : defaults.ui.notes_thought_capture_target,
          notes_lecture_layout: NOTES_LECTURE_LAYOUT_VALUES.has(rawNotesLectureLayout)
            ? rawNotesLectureLayout
            : defaults.ui.notes_lecture_layout,
          notes_writing_width: NOTES_WRITING_WIDTH_VALUES.has(rawNotesWritingWidth)
            ? rawNotesWritingWidth
            : defaults.ui.notes_writing_width,
          notes_paragraph_spacing: NOTES_PARAGRAPH_SPACING_VALUES.has(rawNotesParagraphSpacing)
            ? rawNotesParagraphSpacing
            : defaults.ui.notes_paragraph_spacing,
          notes_font_family: NOTES_FONT_FAMILY_VALUES.has(rawNotesFontFamily)
            ? rawNotesFontFamily
            : defaults.ui.notes_font_family,
          notes_font_size: NOTES_FONT_SIZE_VALUES.has(rawNotesFontSize)
            ? rawNotesFontSize
            : defaults.ui.notes_font_size,
          notes_line_spacing: NOTES_SPACING_VALUES.has(rawNotesLineSpacing)
            ? rawNotesLineSpacing
            : defaults.ui.notes_line_spacing,
          notes_heading_spacing: NOTES_SPACING_VALUES.has(rawNotesHeadingSpacing)
            ? rawNotesHeadingSpacing
            : defaults.ui.notes_heading_spacing,
          notes_block_spacing: NOTES_SPACING_VALUES.has(rawNotesBlockSpacing)
            ? rawNotesBlockSpacing
            : defaults.ui.notes_block_spacing,
          notes_spellcheck_enabled:
            typeof payload?.ui?.notes_spellcheck_enabled === 'boolean'
              ? payload.ui.notes_spellcheck_enabled
              : defaults.ui.notes_spellcheck_enabled,
          notes_tts_language_mode: NOTES_TTS_LANGUAGE_MODE_VALUES.has(rawNotesTtsLanguageMode)
            ? rawNotesTtsLanguageMode
            : defaults.ui.notes_tts_language_mode,
          notes_tts_options: normalizeSpeechOptions(payload?.ui?.notes_tts_options),
          notes_tts_voice: NOTES_TTS_VOICE_VALUES.has(rawNotesTtsVoice)
            ? rawNotesTtsVoice
            : defaults.ui.notes_tts_voice,
          notes_text_replacements: normalizeNoteTextReplacements(payload?.ui?.notes_text_replacements)
        },
        documents: {
          auto_ocr:
            typeof payload?.documents?.auto_ocr === 'boolean'
              ? payload.documents.auto_ocr
              : defaults.documents.auto_ocr,
          auto_tagging:
            typeof payload?.documents?.auto_tagging === 'boolean'
              ? payload.documents.auto_tagging
              : defaults.documents.auto_tagging,
          auto_open_import_inbox:
            typeof payload?.documents?.auto_open_import_inbox === 'boolean'
              ? payload.documents.auto_open_import_inbox
              : defaults.documents.auto_open_import_inbox,
          sort_order: SORT_ORDER_VALUES.has(rawSortOrder) ? rawSortOrder : defaults.documents.sort_order,
          recent_import_window_hours:
            Number.isInteger(rawRecentImportWindow) && rawRecentImportWindow > 0
              ? rawRecentImportWindow
              : defaults.documents.recent_import_window_hours,
          trash_retention_days:
            Number.isInteger(rawTrashRetentionDays) && rawTrashRetentionDays >= 0
              ? rawTrashRetentionDays
              : defaults.documents.trash_retention_days,
          ocr_doc_lang: OCR_DOC_LANG_VALUES.has(rawOcrDocLang) ? rawOcrDocLang : defaults.documents.ocr_doc_lang
        },
        llm: {
          system_prompt: normalizePrompt(payload?.llm?.system_prompt, defaults.llm.system_prompt),
          answer_prompt_template: normalizePrompt(
            payload?.llm?.answer_prompt_template,
            defaults.llm.answer_prompt_template
          ),
          summary_prompt_template: normalizePrompt(
            payload?.llm?.summary_prompt_template,
            defaults.llm.summary_prompt_template
          ),
          numeric_prompt_template: normalizePrompt(
            payload?.llm?.numeric_prompt_template,
            defaults.llm.numeric_prompt_template
          ),
          temperature: clamp(payload?.llm?.temperature, 0, 1, defaults.llm.temperature),
          top_p: clamp(payload?.llm?.top_p, 0, 1, defaults.llm.top_p),
          max_output_tokens: clampInt(
            payload?.llm?.max_output_tokens,
            256,
            4096,
            defaults.llm.max_output_tokens
          ),
          embedding_model_name: normalizeString(
            payload?.llm?.embedding_model_name,
            defaults.llm.embedding_model_name,
            3
          )
        },
        rag: {
          top_k: clampInt(payload?.rag?.top_k, 1, 50, defaults.rag.top_k),
          min_score: clamp(payload?.rag?.min_score, 0, 1, defaults.rag.min_score),
          max_context_chars: clampInt(
            payload?.rag?.max_context_chars,
            4000,
            40000,
            defaults.rag.max_context_chars
          ),
          chunk_chars: chunkChars,
          chunk_overlap_chars: chunkOverlapChars,
          rerank_enabled:
            typeof payload?.rag?.rerank_enabled === 'boolean'
              ? payload.rag.rerank_enabled
              : defaults.rag.rerank_enabled,
          rerank_top_k: rerankTopK,
          rerank_final_k: rerankFinalK
        },
        ocr: {
          engine: OCR_ENGINE_VALUES.has(rawOcrEngine) ? rawOcrEngine : defaults.ocr.engine,
          language: normalizeString(payload?.ocr?.language, defaults.ocr.language, 2).toLowerCase(),
          enable_layout:
            typeof payload?.ocr?.enable_layout === 'boolean'
              ? payload.ocr.enable_layout
              : defaults.ocr.enable_layout,
          enable_table_detection:
            typeof payload?.ocr?.enable_table_detection === 'boolean'
              ? payload.ocr.enable_table_detection
              : defaults.ocr.enable_table_detection,
          deskew: typeof payload?.ocr?.deskew === 'boolean' ? payload.ocr.deskew : defaults.ocr.deskew,
          denoise: typeof payload?.ocr?.denoise === 'boolean' ? payload.ocr.denoise : defaults.ocr.denoise,
          use_unpaper:
            typeof payload?.ocr?.use_unpaper === 'boolean'
              ? payload.ocr.use_unpaper
              : defaults.ocr.use_unpaper,
          dpi_target: clampInt(payload?.ocr?.dpi_target, 150, 600, defaults.ocr.dpi_target),
          postprocess_hyphenation:
            typeof payload?.ocr?.postprocess_hyphenation === 'boolean'
              ? payload.ocr.postprocess_hyphenation
              : defaults.ocr.postprocess_hyphenation,
          remove_headers_footers:
            typeof payload?.ocr?.remove_headers_footers === 'boolean'
              ? payload.ocr.remove_headers_footers
              : defaults.ocr.remove_headers_footers,
          scan_cleanup: SCAN_CLEANUP_VALUES.has(payload?.ocr?.scan_cleanup)
            ? payload.ocr.scan_cleanup
            : defaults.ocr.scan_cleanup
        },
        ollama: {
          enabled: typeof payload?.ollama?.enabled === 'boolean' ? payload.ollama.enabled : defaults.ollama.enabled,
          base_url: typeof payload?.ollama?.base_url === 'string' && payload.ollama.base_url.trim()
            ? payload.ollama.base_url.trim()
            : defaults.ollama.base_url,
          model: typeof payload?.ollama?.model === 'string' && payload.ollama.model.trim()
            ? payload.ollama.model.trim()
            : defaults.ollama.model,
          chat_model: typeof payload?.ollama?.chat_model === 'string' && payload.ollama.chat_model.trim()
            ? payload.ollama.chat_model.trim()
            : defaults.ollama.chat_model,
          timeout_seconds: typeof payload?.ollama?.timeout_seconds === 'number' ? payload.ollama.timeout_seconds : defaults.ollama.timeout_seconds,
          max_input_chars: typeof payload?.ollama?.max_input_chars === 'number' ? payload.ollama.max_input_chars : defaults.ollama.max_input_chars
        },
        text_generation: {
          enabled:
            typeof payload?.text_generation?.enabled === 'boolean'
              ? payload.text_generation.enabled
              : defaults.text_generation.enabled,
          provider: TEXT_GENERATION_PROVIDER_VALUES.has(rawTextGenerationProvider)
            ? rawTextGenerationProvider
            : defaults.text_generation.provider,
          ollama_model: normalizeString(
            payload?.text_generation?.ollama_model,
            defaults.text_generation.ollama_model
          ),
          openai_model: normalizeString(
            payload?.text_generation?.openai_model,
            defaults.text_generation.openai_model
          ),
          anthropic_model: normalizeString(
            payload?.text_generation?.anthropic_model,
            defaults.text_generation.anthropic_model
          ),
          system_prompt: normalizePrompt(
            payload?.text_generation?.system_prompt,
            defaults.text_generation.system_prompt
          ),
          prompt_suggestions: normalizeNotePromptSuggestions(
            payload?.text_generation?.prompt_suggestions,
            defaults.text_generation.prompt_suggestions
          ),
          note_context_chars: clampInt(
            payload?.text_generation?.note_context_chars,
            500,
            12000,
            defaults.text_generation.note_context_chars
          ),
          max_output_tokens: clampInt(
            payload?.text_generation?.max_output_tokens,
            64,
            4096,
            defaults.text_generation.max_output_tokens
          ),
          temperature: clamp(
            payload?.text_generation?.temperature,
            0,
            1,
            defaults.text_generation.temperature
          )
        },
        quality: {
          enable_answer_checks:
            typeof payload?.quality?.enable_answer_checks === 'boolean'
              ? payload.quality.enable_answer_checks
              : defaults.quality.enable_answer_checks,
          enable_self_critique:
            typeof payload?.quality?.enable_self_critique === 'boolean'
              ? payload.quality.enable_self_critique
              : defaults.quality.enable_self_critique
        },
        wiki: {
          enabled: typeof payload?.wiki?.enabled === 'boolean' ? payload.wiki.enabled : defaults.wiki.enabled,
          auto_compile:
            typeof payload?.wiki?.auto_compile === 'boolean'
              ? payload.wiki.auto_compile
              : defaults.wiki.auto_compile,
          llm_claim_extraction:
            typeof payload?.wiki?.llm_claim_extraction === 'boolean'
              ? payload.wiki.llm_claim_extraction
              : defaults.wiki.llm_claim_extraction,
          chat_retrieval:
            typeof payload?.wiki?.chat_retrieval === 'boolean'
              ? payload.wiki.chat_retrieval
              : defaults.wiki.chat_retrieval,
          require_review_for_chat_capture:
            typeof payload?.wiki?.require_review_for_chat_capture === 'boolean'
              ? payload.wiki.require_review_for_chat_capture
              : defaults.wiki.require_review_for_chat_capture,
          page_limit: clampInt(payload?.wiki?.page_limit, 1, 20, defaults.wiki.page_limit),
          claim_limit: clampInt(payload?.wiki?.claim_limit, 4, 100, defaults.wiki.claim_limit)
        },
        retention: normalizeRetention(payload?.retention, defaults),
        background: normalizeBackground(payload?.background, defaults),
        meta: {
          version: Math.max(1, toInt(payload?.meta?.version, defaults.meta.version)),
          updated_at:
            typeof payload?.meta?.updated_at === 'string' && payload.meta.updated_at.trim()
              ? payload.meta.updated_at.trim()
              : null
        }
      };
    },

    persistDrawerExpanded(value) {
      const normalized = Boolean(value);
      this.drawerLastRemembered = normalized;
      try {
        window.localStorage.setItem(DRAWER_EXPANDED_STORAGE_KEY, normalized ? '1' : '0');
      } catch {
        // ignore storage access errors
      }
    },

    clearPersistedDrawerExpanded() {
      try {
        window.localStorage.removeItem(DRAWER_EXPANDED_STORAGE_KEY);
      } catch {
        // ignore storage access errors
      }
    },

    readStoredTagDrawerExpanded() {
      try {
        const raw = window.localStorage.getItem(TAG_DRAWER_EXPANDED_STORAGE_KEY);
        if (raw === '1') return true;
        if (raw === '0') return false;
      } catch {
        // ignore storage access errors
      }
      return false;
    },

    persistTagDrawerExpanded(value) {
      try {
        window.localStorage.setItem(TAG_DRAWER_EXPANDED_STORAGE_KEY, Boolean(value) ? '1' : '0');
      } catch {
        // ignore storage access errors
      }
    },

    clearPersistedTagDrawerExpanded() {
      try {
        window.localStorage.removeItem(TAG_DRAWER_EXPANDED_STORAGE_KEY);
      } catch {
        // ignore storage access errors
      }
    },

    setAnimationsEnabled(value) {
      this.animationsEnabled = Boolean(value);
      try {
        window.localStorage.setItem(ANIMATIONS_ENABLED_STORAGE_KEY, this.animationsEnabled ? '1' : '0');
      } catch {
        // ignore
      }
    },

    setScanLineAnimationEnabled(value) {
      this.scanLineAnimationEnabled = Boolean(value);
      try {
        window.localStorage.setItem(SCAN_LINE_ANIMATION_ENABLED_STORAGE_KEY, this.scanLineAnimationEnabled ? '1' : '0');
      } catch {
        // ignore
      }
    },

    setDrawerExpanded(value, options = {}) {
      const normalized = Boolean(value);
      this.drawerExpanded = normalized;

      if (options.persist === false) {
        return;
      }
      if (this.settings.ui.drawerRememberState) {
        this.persistDrawerExpanded(normalized);
      }
    },

    toggleDrawerExpanded() {
      this.setDrawerExpanded(!this.drawerExpanded);
    },

    setDrawerHeight(value) {
      const normalized = clampDrawerHeight(value);
      this.drawerHeight = normalized;
      try {
        window.localStorage.setItem(DRAWER_HEIGHT_STORAGE_KEY, String(normalized));
      } catch {
        // ignore storage access errors
      }
    },

    initializeDrawerExpandedState() {
      if (this.settings.ui.drawerRememberState) {
        this.drawerExpanded = this.drawerLastRemembered;
        return;
      }
      this.drawerExpanded = false;
    },

    applySettingsFromBackend(payload, options = {}) {
      const previous = cloneSettings(this.settings);
      const normalized = this.normalizeSettingsPayload(payload);
      const hadLoadedSettings = this.hasLoadedSettings;

      assignSettings(this.settings, normalized);
      if (options.syncDraft !== false) {
        assignSettings(this.settingsDraft, normalized);
      }
      this.hasLoadedSettings = true;

      if (!hadLoadedSettings) {
        this.initializeDrawerExpandedState();
        return normalized;
      }

      const wasRememberState = Boolean(previous?.ui?.drawerRememberState);
      const isRememberState = Boolean(normalized.ui.drawerRememberState);

      if (wasRememberState && !isRememberState) {
        this.clearPersistedDrawerExpanded();
      } else if (!wasRememberState && isRememberState) {
        this.persistDrawerExpanded(this.drawerExpanded);
      }

      const wasTagRememberState = Boolean(previous?.ui?.tagDrawerRememberState);
      const isTagRememberState = Boolean(normalized.ui.tagDrawerRememberState);
      if (wasTagRememberState && !isTagRememberState) {
        this.clearPersistedTagDrawerExpanded();
      }

      return normalized;
    },

    async fetchSettings(apiBaseUrl, options = {}) {
      const baseUrl = normalizeApiBaseUrl(apiBaseUrl);
      const silent = options.silent === true;
      if (!silent) {
        this.isSettingsLoading = true;
      }
      try {
        const response = await fetch(`${baseUrl}/api/settings`);
        if (!response.ok) {
          throw new Error(await this.parseResponseError(response));
        }
        const payload = await response.json();
        this.applySettingsFromBackend(payload, { syncDraft: options.syncDraft !== false });
        return this.settings;
      } finally {
        if (!silent) {
          this.isSettingsLoading = false;
        }
      }
    },

    async putSettings(apiBaseUrl, payload) {
      const baseUrl = normalizeApiBaseUrl(apiBaseUrl);
      const response = await fetch(`${baseUrl}/api/settings`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload || {})
      });
      if (!response.ok) {
        throw new Error(await this.parseResponseError(response));
      }
      const nextPayload = await response.json();
      this.applySettingsFromBackend(nextPayload);
      return this.settings;
    },

    async patchSettings(apiBaseUrl, patch) {
      const baseUrl = normalizeApiBaseUrl(apiBaseUrl);
      const response = await fetch(`${baseUrl}/api/settings`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(patch)
      });
      if (!response.ok) {
        throw new Error(await this.parseResponseError(response));
      }
      const payload = await response.json();
      this.applySettingsFromBackend(payload);
      return this.settings;
    },

    async savePromptSettings(apiBaseUrl, patch) {
      if (this.isSettingSaving.prompts) {
        return false;
      }
      this.isSettingSaving.prompts = true;
      try {
        await this.patchSettings(apiBaseUrl, patch);
        return true;
      } finally {
        this.isSettingSaving.prompts = false;
      }
    },

    async resetPrompts(apiBaseUrl) {
      if (this.isSettingSaving.reset_prompts) {
        return false;
      }
      this.isSettingSaving.reset_prompts = true;
      try {
        const baseUrl = normalizeApiBaseUrl(apiBaseUrl);
        const response = await fetch(`${baseUrl}/api/settings/reset-prompts`, {
          method: 'POST'
        });
        if (!response.ok) {
          throw new Error(await this.parseResponseError(response));
        }
        const payload = await response.json();
        this.applySettingsFromBackend(payload);
        return true;
      } finally {
        this.isSettingSaving.reset_prompts = false;
      }
    },

    async saveSettingPatch(apiBaseUrl, { patch, controlKey }) {
      if (!Object.prototype.hasOwnProperty.call(this.isSettingSaving, controlKey)) {
        // Allow newly introduced controls even if an older in-memory store shape is active.
        this.isSettingSaving[controlKey] = false;
      }
      if (this.isSettingSaving[controlKey]) {
        return false;
      }

      this.isSettingSaving[controlKey] = true;
      try {
        await this.patchSettings(apiBaseUrl, patch);
        return true;
      } finally {
        this.isSettingSaving[controlKey] = false;
      }
    },

    async parseResponseError(response) {
      try {
        const payload = await response.json();
        return payload?.error?.message || `Request failed (${response.status})`;
      } catch {
        return `Request failed (${response.status})`;
      }
    }
  }
});
