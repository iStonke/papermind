<template>
  <section v-if="busy || failed || items.length || emptyInSidebar"
    :class="{ side, 'side--empty': emptyInSidebar, 'suggestions-loaded': items.length && settingsStore.animationsEnabled }"
    :aria-label="title" aria-live="polite">
    <h2 v-if="items.length && !hideHeading">{{ title }}<span v-if="side" class="count">{{ items.length }}</span></h2>
    <p v-if="busy">Archiv wird durchsucht …</p>
    <p v-else-if="failed">Vorschläge nicht verfügbar. <button @click="retry++">Erneut versuchen</button></p>
    <div v-else-if="emptyInSidebar" class="empty">
      <span class="empty__icon" aria-hidden="true">
        <v-icon size="29">{{ kind === 'note' ? 'mdi-note-search-outline' : 'mdi-file-search-outline' }}</v-icon>
      </span>
      <h2>{{ kind === 'note' ? 'Keine passenden Notizen' : 'Keine passenden Dokumente' }}</h2>
      <p v-if="kind === 'document'">Für dieses Dossier gibt es derzeit keine weiteren Vorschläge aus deinem Archiv.</p>
    </div>
    <div v-else class="results">
      <article v-for="item in items" :key="item.id">
        <button v-if="item.document_id" class="preview" :title="label(item)" @click="$emit('preview', item, items.filter(entry => entry.document_id))">
          <span class="stage"><CaseFilePaper :id="item.document_id" /></span>
          <strong>{{ label(item) }}</strong>
          <span v-if="item.sender">{{ item.sender }}</span>
          <time>{{ dateLabel(item.document_date) }}</time>
        </button>
        <div v-else class="preview">
          <span class="badge">
            <v-icon v-if="item.note_id" size="24">mdi-note-outline</v-icon>
            <template v-else>{{ item.title.slice(0, 1).toUpperCase() }}</template>
          </span>
          <strong>{{ item.title }}</strong>
          <span v-if="item.note_id" class="excerpt">{{ item.snippet }}</span>
          <span v-else-if="item.subtitle">{{ item.subtitle }}</span>
          <time v-if="item.note_created">{{ dateLabel(item.note_created) }}</time>
        </div>
        <small>{{ item.reason }}</small>
        <button class="assign" :disabled="saving" :aria-label="label(item) + ' zuordnen'" @click="$emit('assign', { kind, id: item.id })">
          <v-icon size="17">mdi-plus</v-icon> Zuordnen
        </button>
      </article>
    </div>
  </section>
</template>
<script setup>
import { computed, ref, watch } from 'vue';
import { apiGet } from '../api/client.js';
import { useSettingsStore } from '../stores/settings.js';
import { dateLabel } from '../utils/caseFiles.js';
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
defineEmits(['preview', 'assign']);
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
p, small, time, .preview > span:not(.stage) { color: var(--muted); font-size: .79rem; }
p button { text-decoration: underline; }
.results { display: grid; grid-template-columns: repeat(auto-fill,minmax(min(100%,178px),1fr)); gap: 16px; }
article, .preview { display: flex; flex-direction: column; gap: 5px; }
article { min-width: 0; border-radius: 16px; border: 1px solid var(--line); padding: 10px; }
.preview { text-align: left; overflow-wrap: anywhere; flex: 1; padding-bottom: 8px; }
.stage { display: grid; place-items: center; padding: 16px; background: var(--wash); border-radius: 10px; }
.stage .paper { width: 92px; }
strong { font-size: .88rem; line-height: 1.4; margin-top: 7px; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.assign { display: flex; gap: 5px; align-items: center; justify-content: center; border-radius: 9px; color: var(--ink); background: var(--wash); padding: 8px; font-size: .84rem; font-weight: 600; }
.assign:hover { box-shadow: inset 0 0 0 1px var(--accent); }
.preview .badge { display: grid; place-items: center; width: 44px; height: 44px; color: var(--ink); background: var(--wash); border-radius: 14px; font-size: 1.15rem; font-weight: 600; }
.side { margin-top: 6px; }
.side:first-child { margin-top: 0; border-top: 0; padding-top: 0; }
.side h2 { display: flex; align-items: center; gap: 8px; font-size: .95rem; margin-bottom: 12px; }
.side--empty { display: grid; place-items: center; }
.empty { display: grid; justify-items: center; gap: 8px; text-align: center; max-width: 27ch; }
.empty__icon {
  display: grid; place-items: center; width: 58px; height: 58px; margin-bottom: 5px;
  border: 1px solid var(--line); border-radius: 17px; color: var(--ink); background: var(--wash);
}
.side .empty h2 { display: block; margin: 0; font-weight: 600; }
.empty p { margin: 0; line-height: 1.55; }
.count { padding: 0 7px; border-radius: 999px; background: var(--wash); color: var(--ink); font-size: .74rem; font-weight: 600; line-height: 1.6; }
.side .results { grid-template-columns: repeat(auto-fill, minmax(min(100%, 150px), 1fr)); gap: 10px; }
.side .stage { padding: 12px; }
.side .stage .paper { width: 74px; }
.excerpt { display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
button.preview:hover strong { text-decoration: underline; }
@container (max-width: 460px) {
  .results { grid-template-columns: repeat(2,minmax(0,1fr)); gap: 8px; }
  .stage .paper { width: min(100%,75px); }
}
</style>
