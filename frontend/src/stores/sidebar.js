/**
 * useSidebarStore
 *
 * Verwaltet Sidebar-Counts und die Sichtbarkeit der Sidebar-Sektionen.
 */
import { defineSessionStore as defineStore } from './sessionStores.js';
import { ref } from 'vue';
import { getSidebarCounts } from '../api/sidebar.js';
import { mapApiError, useNotifications } from './notifications.js';
import { createEmptyCounts, normalizeCounts } from '../utils/sidebarCounts.js';

const SECTION_VISIBILITY_KEY = 'pm.sidebar.section_visibility.v1';
const SECTION_DEFAULTS = Object.freeze({ library: true, folders: true, tags: true });

function sanitizeSectionVisibility(raw) {
  if (!raw || typeof raw !== 'object') return { ...SECTION_DEFAULTS };
  return {
    library: raw.library !== false,
    folders: raw.folders !== false,
    tags:    raw.tags    !== false,
  };
}

export const useSidebarStore = defineStore('sidebar', () => {
  const { notify } = useNotifications();

  // ── State ──────────────────────────────────────────────────────────────
  const sidebarCounts          = ref(createEmptyCounts());
  const isLoadingSidebarCounts = ref(false);
  const sectionVisibility      = ref(loadSectionVisibility());

  let countsRefreshTimer = null;

  // ── Helpers ────────────────────────────────────────────────────────────

  function loadSectionVisibility() {
    try {
      return sanitizeSectionVisibility(JSON.parse(localStorage.getItem(SECTION_VISIBILITY_KEY)));
    } catch {
      return { ...SECTION_DEFAULTS };
    }
  }

  function persistSectionVisibility() {
    try { localStorage.setItem(SECTION_VISIBILITY_KEY, JSON.stringify(sectionVisibility.value)); }
    catch { /* ignore */ }
  }

  // ── Counts ─────────────────────────────────────────────────────────────

  /** GET /api/sidebar/counts */
  async function fetchCounts() {
    isLoadingSidebarCounts.value = true;
    try {
      const payload = await getSidebarCounts();
      sidebarCounts.value = normalizeCounts(payload);
    } catch (error) {
      console.warn('Sidebar-Counts konnten nicht geladen werden:', error);
    } finally {
      isLoadingSidebarCounts.value = false;
    }
  }

  /** Verzögerter Refresh der Counts (nach Mutations). */
  function scheduleCounts(delay = 240) {
    if (countsRefreshTimer) window.clearTimeout(countsRefreshTimer);
    countsRefreshTimer = window.setTimeout(() => {
      countsRefreshTimer = null;
      void fetchCounts();
    }, delay);
  }

  const tagCount          = (tagId, fallback = 0) =>
    Number(sidebarCounts.value.tags?.[tagId] ?? fallback);

  // ── Section visibility ─────────────────────────────────────────────────

  function isSectionVisible(key) {
    return sectionVisibility.value[key] !== false;
  }

  function toggleSection(key) {
    sectionVisibility.value = { ...sectionVisibility.value, [key]: !sectionVisibility.value[key] };
    persistSectionVisibility();
  }

  return {
    resetPrivateState() {
      if (countsRefreshTimer) clearTimeout(countsRefreshTimer);
      countsRefreshTimer = null;
    },
    // State
    sidebarCounts,
    isLoadingSidebarCounts,
    sectionVisibility,
    // Counts
    fetchCounts,
    scheduleCounts,
    tagCount,
    // Section visibility
    isSectionVisible,
    toggleSection,
  };
});
