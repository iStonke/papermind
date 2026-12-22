export function buildThemeModePatch(themeMode) {
  return { ui: { theme_mode: themeMode } };
}

export const START_VIEW_OPTIONS = [
  { value: 'dashboard', label: 'Übersicht' },
  { value: 'case-files', label: 'Dossiers' },
  { value: 'all', label: 'Alle Dokumente' },
  { value: 'notes', label: 'Alle Notizen' },
];

export function buildStartViewPatch(startView) {
  return { ui: { start_view: startView } };
}

export function buildNotesPreferencesPatch(preferences) {
  return { ui: { ...(preferences || {}) } };
}

export function normalizeNoteTextReplacements(replacements) {
  const result = [];
  const seen = new Set();
  for (const item of Array.isArray(replacements) ? replacements : []) {
    const shortcut = String(item?.shortcut || '').trim();
    const replacement = String(item?.replacement || '').trim();
    if (
      shortcut.length < 2
      || shortcut.length > 40
      || /\s/.test(shortcut)
      || !replacement
      || replacement.length > 500
      || /[\r\n]/.test(replacement)
      || seen.has(shortcut)
    ) {
      continue;
    }
    seen.add(shortcut);
    result.push({ shortcut, replacement, enabled: item?.enabled !== false });
    if (result.length >= 100) break;
  }
  return result;
}

export function buildSearchScopeDefaultPatch(searchScopeDefault) {
  return { ui: { search_scope_default: searchScopeDefault } };
}

export function buildShowFilenameSuffixPatch(enabled) {
  return { ui: { showFilenameSuffix: Boolean(enabled) } };
}

export function buildPreviewDrawerGradientPatch(enabled) {
  return { ui: { previewDrawerGradientEnabled: Boolean(enabled) } };
}

export function buildDrawerRememberStatePatch(enabled) {
  return { ui: { drawerRememberState: Boolean(enabled) } };
}

export function buildTagDrawerRememberStatePatch(enabled) {
  return { ui: { tagDrawerRememberState: Boolean(enabled) } };
}

export function buildSidebarShowRecentPatch(enabled) {
  return { ui: { sidebar_show_recent: Boolean(enabled) } };
}

export function buildSidebarShowUntaggedPatch(enabled) {
  return { ui: { sidebar_show_untagged: Boolean(enabled) } };
}

export function buildSidebarShowNoTextPatch(enabled) {
  return { ui: { sidebar_show_no_text: Boolean(enabled) } };
}

export function buildSidebarShowChatPatch(enabled) {
  return { ui: { sidebar_show_chat: Boolean(enabled) } };
}

export function buildSidebarShowCaseFilesPatch(enabled) {
  return { ui: { sidebar_show_case_files: Boolean(enabled) } };
}

export function buildSidebarShowLernraumPatch(enabled) {
  return { ui: { sidebar_show_lernraum: Boolean(enabled) } };
}

export function normalizeSidebarPrimaryOrder(order) {
  return order === 'documents_first' ? 'documents_first' : 'notes_first';
}

export function buildSidebarPrimaryOrderPatch(order) {
  return { ui: { sidebar_primary_order: normalizeSidebarPrimaryOrder(order) } };
}

// Konfigurierbare Seitenleisten-Sektionen (Reihenfolge + harte Sichtbarkeit).
// Reihenfolge entspricht der Standard-Anzeigereihenfolge in der Seitenleiste.
export const SIDEBAR_SECTION_KEYS = Object.freeze(['tags', 'kategorien']);

const SIDEBAR_SECTION_LABELS = Object.freeze({
  tags: 'Tags',
  kategorien: 'Dokumenttypen'
});

export function sidebarSectionLabel(key) {
  return SIDEBAR_SECTION_LABELS[key] || String(key || '');
}

/**
 * Dedupliziert nach Key (erstes Vorkommen gewinnt) und ergänzt fehlende
 * Sektionen in der Standardreihenfolge, sodass immer genau alle bekannten
 * Sektionen vorhanden sind. Spiegelt die Backend-Normalisierung.
 */
export function normalizeSidebarSections(sections) {
  const result = [];
  const seen = new Set();
  for (const section of Array.isArray(sections) ? sections : []) {
    const key = String(section?.key || '');
    if (!SIDEBAR_SECTION_KEYS.includes(key) || seen.has(key)) {
      continue;
    }
    seen.add(key);
    result.push({ key, visible: section?.visible !== false });
  }
  for (const key of SIDEBAR_SECTION_KEYS) {
    if (!seen.has(key)) {
      result.push({ key, visible: true });
    }
  }
  return result;
}

export function buildSidebarSectionsPatch(sections) {
  return { ui: { sidebar_sections: normalizeSidebarSections(sections) } };
}

// Schnellaktionen unter der Suche: geordnete Auswahl, höchstens fünf Einträge.
export const SIDEBAR_QUICK_ACTION_KEYS = Object.freeze(['scan', 'import', 'note', 'thought', 'search', 'chat']);
export const SIDEBAR_QUICK_ACTION_DEFAULTS = Object.freeze(['scan', 'import', 'note', 'thought']);
export const SIDEBAR_QUICK_ACTION_LIMIT = 5;

/** Fehlender Wert = Standard; eine leere Liste blendet die Leiste bewusst aus. */
export function normalizeSidebarQuickActions(keys) {
  if (!Array.isArray(keys)) return [...SIDEBAR_QUICK_ACTION_DEFAULTS];
  return [...new Set(keys)]
    .filter((key) => SIDEBAR_QUICK_ACTION_KEYS.includes(key))
    .slice(0, SIDEBAR_QUICK_ACTION_LIMIT);
}

export function buildSidebarQuickActionsPatch(keys) {
  return { ui: { sidebar_quick_actions: normalizeSidebarQuickActions(keys) } };
}

/**
 * Normalisiert das Übersicht-Board-Layout: verwirft ungültige Einträge,
 * dedupliziert nach Widget-Id (erstes Vorkommen gewinnt) und klemmt die
 * Rasterwerte. Eine leere Liste bedeutet „kein eigenes Layout" (Standard).
 * Spiegelt die Backend-Normalisierung (_normalize_dashboard_layout).
 */
export function normalizeDashboardLayout(layout) {
  const result = [];
  const seen = new Set();
  const clampInt = (v, min, max, fallback) => {
    const n = Math.round(Number(v));
    if (!Number.isFinite(n)) return fallback;
    return Math.min(max, Math.max(min, n));
  };
  for (const item of Array.isArray(layout) ? layout : []) {
    const id = String(item?.id || '');
    if (!id || seen.has(id)) continue;
    seen.add(id);
    result.push({
      id,
      x: clampInt(item?.x, 0, 100, 0),
      y: clampInt(item?.y, 0, 1000, 0),
      w: clampInt(item?.w, 1, 12, 1),
      h: clampInt(item?.h, 1, 100, 1)
    });
  }
  return result;
}

export function buildDashboardLayoutPatch(layout) {
  return { ui: { dashboard_layout: normalizeDashboardLayout(layout) } };
}

export function buildDashboardQuickActionsPatch(actions = {}) {
  const ui = {};
  if (Object.hasOwn(actions, 'showImport')) {
    ui.dashboard_show_import_action = Boolean(actions.showImport);
  }
  if (Object.hasOwn(actions, 'showNote')) {
    ui.dashboard_show_note_action = Boolean(actions.showNote);
  }
  return { ui };
}

function clampSidebarMax(value) {
  const parsed = Math.round(Number(value));
  if (!Number.isFinite(parsed)) return 5;
  return Math.min(50, Math.max(0, parsed));
}

export function buildSidebarMaxTagsPatch(count) {
  return { ui: { sidebar_max_tags: clampSidebarMax(count) } };
}

export function buildSidebarMaxCategoriesPatch(count) {
  return { ui: { sidebar_max_categories: clampSidebarMax(count) } };
}

export function buildAutoOcrPatch(enabled) {
  return { documents: { auto_ocr: Boolean(enabled) } };
}

export function buildAutoTaggingPatch(enabled) {
  return { documents: { auto_tagging: Boolean(enabled) } };
}

export function buildAutoOpenImportInboxPatch(enabled) {
  return { documents: { auto_open_import_inbox: Boolean(enabled) } };
}

export function buildSortOrderPatch(sortOrder) {
  return { documents: { sort_order: sortOrder } };
}

export function buildRecentImportWindowPatch(hours) {
  return { documents: { recent_import_window_hours: Number(hours) } };
}

export function buildTrashRetentionPatch(days) {
  return { documents: { trash_retention_days: Number(days) } };
}

export function buildOcrDocLangPatch(lang) {
  return { documents: { ocr_doc_lang: String(lang) } };
}

export function buildOcrEnginePatch(engine) {
  return { ocr: { engine: String(engine) } };
}

export function buildOcrDpiTargetPatch(dpi) {
  return { ocr: { dpi_target: Number(dpi) } };
}

export function buildOcrEnableLayoutPatch(enabled) {
  return { ocr: { enable_layout: Boolean(enabled) } };
}

export function buildOcrEnableTableDetectionPatch(enabled) {
  return { ocr: { enable_table_detection: Boolean(enabled) } };
}

export function buildOcrDeskewPatch(enabled) {
  return { ocr: { deskew: Boolean(enabled) } };
}

export function buildOcrDenoisePatch(enabled) {
  return { ocr: { denoise: Boolean(enabled) } };
}

export function buildOcrUseUnpaperPatch(enabled) {
  return { ocr: { use_unpaper: Boolean(enabled) } };
}

export function buildOcrPostprocessHyphenationPatch(enabled) {
  return { ocr: { postprocess_hyphenation: Boolean(enabled) } };
}

export function buildOcrRemoveHeadersFootersPatch(enabled) {
  return { ocr: { remove_headers_footers: Boolean(enabled) } };
}

export function buildOcrScanCleanupPatch(mode) {
  return { ocr: { scan_cleanup: String(mode) } };
}
