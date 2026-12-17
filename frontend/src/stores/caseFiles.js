/**
 * useCaseFileStore
 *
 * Gemeinsamer Bestand der Dossiers für Übersicht und Seitenleiste
 * (Zähler, Favoriten, eigene Reihenfolge).
 */
import { defineSessionStore as defineStore } from './sessionStores.js';
import { ref } from 'vue';
import { apiGet, apiPatch, apiPost } from '../api/client.js';
import { byOrder, weaveOrder } from '../utils/caseFiles.js';

const BASE = '/api/case-files';

export const useCaseFileStore = defineStore('caseFiles', () => {
  const items = ref([]);
  const categories = ref([]);
  const loaded = ref(false);
  const loading = ref(false);
  const error = ref('');
  let pending = null;
  let refreshTimer = null;

  async function load() {
    loading.value = true;
    error.value = '';
    try {
      const data = await apiGet(BASE);
      categories.value = data.categories;
      items.value = data.items;
      loaded.value = true;
    } catch (e) {
      error.value = e.message || 'Dossiers konnten nicht geladen werden.';
      throw e;
    } finally {
      loading.value = false;
    }
  }

  function ensureLoaded() {
    if (loaded.value) return Promise.resolve();
    pending ||= load().finally(() => { pending = null; });
    return pending;
  }

  /** Leiser, entprellter Abgleich, z. B. nach geänderten Dokumenten. */
  function scheduleRefresh(delay = 600) {
    if (!loaded.value) return;
    clearTimeout(refreshTimer);
    refreshTimer = setTimeout(() => { load().catch(() => {}); }, delay);
  }

  /** Übernimmt eine Antwort des Servers; Vorschaubilder bleiben erhalten, wenn sie fehlen. */
  function upsert(row) {
    const index = items.value.findIndex((item) => item.id === row.id);
    if (index < 0) {
      items.value = [row, ...items.value];
      return;
    }
    const merged = { ...items.value[index], ...row };
    if (!row.previews) merged.previews = items.value[index].previews;
    items.value = items.value.map((item, i) => (i === index ? merged : item));
  }

  function remove(id) {
    items.value = items.value
      .filter((item) => item.id !== id)
      .map((item) => (item.parent_id === id ? { ...item, parent_id: null } : item));
  }

  async function setFavorite(id, value) {
    const previous = items.value.find((item) => item.id === id)?.is_favorite;
    items.value = items.value.map((item) => (item.id === id ? { ...item, is_favorite: value } : item));
    try {
      await apiPatch(BASE + '/' + id, { is_favorite: value });
    } catch (e) {
      items.value = items.value.map((item) => (item.id === id ? { ...item, is_favorite: previous } : item));
      throw e;
    }
  }

  /** Speichert die Reihenfolge der übergebenen Geschwister (0..n). */
  async function reorder(subset) {
    // Eine Geschwisterliste wird in die Gesamtreihenfolge eingewoben, damit
    // alle Dossiers eine durchgängige, eindeutige Position behalten.
    const ids = weaveOrder([...items.value].sort(byOrder).map((item) => item.id), subset);
    const positions = new Map(ids.map((id, index) => [id, index + 1]));
    const before = items.value;
    items.value = items.value.map((item) => (positions.has(item.id) ? { ...item, sort_order: positions.get(item.id) } : item));
    try {
      await apiPost(BASE + '/order', { ids });
    } catch (e) {
      items.value = before;
      throw e;
    }
  }

  // ── Übernahme der intelligenten Ordner ───────────────────────────────────
  // { items, active, retired, matching, complete } vom Server; null = noch nicht geladen.
  const adoption = ref(null);
  const adoptionBusy = ref(false);
  async function adoptionCall(path = '', method = 'get') {
    adoptionBusy.value = true;
    try {
      adoption.value = method === 'post' ? await apiPost(BASE + '/adoption' + path, {}) : await apiGet(BASE + '/adoption');
      return adoption.value;
    } finally {
      adoptionBusy.value = false;
    }
  }
  const loadAdoption = () => adoptionCall();
  // Übernahme, Ausblenden und Wiederherstellen ändern Dossiers und Ordnerliste.
  async function changeAdoption(path) {
    const result = await adoptionCall(path, 'post');
    await load().catch(() => {});
    return result;
  }

  return {
    items, categories, loaded, loading, error, load, ensureLoaded, scheduleRefresh, upsert, remove, setFavorite, reorder,
    adoption, adoptionBusy, loadAdoption,
    adoptMissing: () => changeAdoption('/adopt'),
    retireFolders: () => changeAdoption('/retire'),
    restoreFolders: () => changeAdoption('/restore'),
  };
});
