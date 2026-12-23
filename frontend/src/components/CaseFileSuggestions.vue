<template>
  <section v-if="busy || failed || items.length || emptyInSidebar"
    :class="{ side, 'side--empty': emptyInSidebar, 'suggestions-loaded': items.length && settingsStore.animationsEnabled }"
    :aria-label="title" aria-live="polite">
    <h2 v-if="items.length && !hideHeading">{{ title }}<span v-if="side" class="count">{{ items.length }}</span></h2>
    <template v-if="busy">
      <span class="d-sr-only">Archiv wird durchsucht …</span>
      <ul class="results placeholders" :class="{ 'placeholders--animated': settingsStore.animationsEnabled }" aria-hidden="true">
        <li v-for="row in 3" :key="row">
          <div class="preview">
            <span class="placeholder placeholder-icon" :class="{ 'placeholder-icon--paper': kind === 'document' }" />
            <span class="text placeholder-text">
              <span class="placeholder placeholder-title" />
              <span class="placeholder placeholder-detail" />
            </span>
          </div>
        </li>
      </ul>
    </template>
    <p v-else-if="failed">Vorschläge nicht verfügbar. <button @click="retry++">Erneut versuchen</button></p>
    <PmEmptyState v-else-if="emptyInSidebar" size="sm"
      :icon="kind === 'note' ? 'mdi-note-search-outline' : 'mdi-file-search-outline'"
      :title="kind === 'note' ? 'Keine passenden Notizen' : 'Keine passenden Dokumente'"
      :subtitle="kind === 'document' ? 'Für dieses Dossier gibt es derzeit keine weiteren Vorschläge aus deinem Archiv.' : ''" />
    <!-- Ruhige Liste: Miniatur, Angaben, Plus. Ohne Kartenrahmen und eigene Knopfflächen. -->
    <ul v-else class="results">
      <li v-for="item in items" :key="item.id">
        <component :is="item.document_id ? 'button' : 'div'" class="preview" :type="item.document_id ? 'button' : undefined"
          :title="item.document_id ? label(item) : undefined" @click="item.document_id && openPreview(item)">
          <CaseFilePaper v-if="item.document_id" :id="item.document_id" />
          <span v-else class="badge" aria-hidden="true">
            <v-icon v-if="item.note_id" size="20">mdi-note-outline</v-icon>
            <template v-else>{{ item.title.slice(0, 1).toUpperCase() }}</template>
          </span>
          <span class="text">
            <strong>{{ label(item) }}</strong>
            <span v-if="detail(item)" class="detail-line">{{ detail(item) }}</span>
            <small>{{ facts(item) }}</small>
          </span>
        </component>
        <v-btn class="assign" icon="mdi-plus" variant="text" size="small" :disabled="saving"
          :aria-label="label(item) + ' zuordnen'" title="Zuordnen" @click="$emit('assign', { kind, id: item.id })" />
      </li>
    </ul>
  </section>
</template>
<script setup>
import { computed, ref, watch } from 'vue';
import { apiGet } from '../api/client.js';
import { useSettingsStore } from '../stores/settings.js';
import { dateLabel } from '../utils/caseFiles.js';
import PmEmptyState from './PmEmptyState.vue';
import CaseFilePaper from './CaseFilePaper.vue';
import { useDocumentTitles } from '../composables/useDocumentTitles.js';

const { formatFilename } = useDocumentTitles();
const settingsStore = useSettingsStore();
// Dokumenttitel folgen der Einstellung „Dateiendung anzeigen“.
const label = item => (item.document_id ? formatFilename(item.title) : item.title);

const props = defineProps({
  file: Object, saving: Boolean, kind: { type: String, required: true },
  /** Kompakte Darstellung in einer Seitenspalte. */
  side: Boolean,
  hideHeading: Boolean,
});
const emit = defineEmits(['preview', 'assign']);
const headings = {
  document: 'Passende Dokumente',
  correspondent: 'Mögliche Beteiligte',
  note: 'Passende Notizen',
};
const title = computed(() => headings[props.kind]);
const items = ref([]);
const busy = ref(false);
const failed = ref(false);
const emptyInSidebar = computed(() => props.side && (props.kind === 'document' || props.kind === 'note')
  && !busy.value && !failed.value && !items.value.length);
const detail = item => (item.document_id ? item.sender : item.note_id ? item.snippet : item.subtitle);
function facts(item) {
  const day = item.document_id ? item.document_date : item.note_created;
  return [day && dateLabel(day), item.reason].filter(Boolean).join(' · ');
}
function openPreview(item) {
  emit('preview', item, items.value.filter(entry => entry.document_id));
}
const retry = ref(0);
watch([() => props.file, () => props.kind, retry], async ([file, kind], _, cleanup) => {
  const request = new AbortController();
  cleanup(() => request.abort());
  items.value = [];
  busy.value = true;
  failed.value = false;
  try {
    const data = await apiGet('/api/case-files/' + file.id + '/suggestions?kind=' + kind, { signal: request.signal });
    if (!request.signal.aborted) items.value = data.items.map(item => ({ ...item, id: item[kind + '_id'] }));
  } catch {
    if (!request.signal.aborted) failed.value = true;
  } finally {
    if (!request.signal.aborted) busy.value = false;
  }
}, { immediate: true });
</script>
<style scoped>
section { margin-top: 32px; border-top: 1px solid var(--line); padding-top: 22px; }
@media (prefers-reduced-motion: no-preference) {
  .suggestions-loaded { animation: case-suggestions-in var(--pm-duration-normal, 210ms) var(--pm-easing-decel, ease-out); }
}
@keyframes case-suggestions-in {
  from { opacity: 0; }
}
h2 { font-size: 1.05rem; margin-bottom: 16px; }
p, small, .detail-line { color: var(--muted); font-size: .79rem; }
p button { text-decoration: underline; }
.results { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 340px), 1fr)); gap: 2px 24px; margin: 0 -10px; padding: 0; list-style: none; }
li { display: flex; align-items: center; min-width: 0; padding-right: 4px; border-radius: 12px; transition: background-color var(--pm-duration-fast, 140ms) ease; }
.results:not(.placeholders) li:hover { background: rgba(var(--v-theme-on-surface), .045); }
.preview { display: flex; flex: 1; align-items: center; gap: 14px; min-width: 0; padding: 10px; border-radius: 12px; text-align: left; }
.text { display: grid; gap: 2px; min-width: 0; }
.placeholder { background: var(--dossier-shimmer); background-size: 200% 100%; }
.placeholder-icon { flex: none; width: 40px; aspect-ratio: 1; border-radius: 12px; }
.placeholder-icon--paper { width: 42px; aspect-ratio: 1 / 1.414; border-radius: 4px; }
.placeholder-text { flex: 1; gap: 6px; }
.placeholder-title { width: 70%; height: 14px; border-radius: 7px; }
.placeholder-detail { width: 45%; height: 10px; border-radius: 5px; }
@media (prefers-reduced-motion: no-preference) {
  .placeholders--animated .placeholder { animation: shimmer 1.6s ease-in-out infinite; }
}
@keyframes shimmer {
  from { background-position: 100% 0; }
  to { background-position: -100% 0; }
}
strong { font-size: .88rem; font-weight: 600; line-height: 1.35; overflow-wrap: anywhere; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.detail-line { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.badge { display: grid; place-items: center; flex: none; width: 40px; height: 40px; color: var(--ink); background: var(--wash); border-radius: 12px; font-weight: 600; }
.assign { flex: none; color: var(--muted); }
li:hover .assign, .assign:focus-visible { color: rgb(var(--v-theme-primary)); }
.side { margin-top: 6px; }
.side:first-child { margin-top: 0; border-top: 0; padding-top: 0; }
.side h2 { display: flex; align-items: center; gap: 8px; font-size: .95rem; margin-bottom: 12px; }
.side--empty { display: grid; place-items: center; }
.count { padding: 0 7px; border-radius: 999px; background: var(--wash); color: var(--ink); font-size: .74rem; font-weight: 600; line-height: 1.6; }
/* In der Seitenspalte immer untereinander. */
.side .results { grid-template-columns: minmax(0, 1fr); }
</style>
