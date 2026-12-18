<template>
  <!-- „Stand der Dinge“: lokale KI-Zusammenfassung des Dossiers mit offenen Punkten. -->
  <section v-if="visible" class="status" :class="{ 'status--busy': generating }" aria-labelledby="status-title">
    <header class="status-head">
      <v-icon size="18" class="status-icon">mdi-creation</v-icon>
      <h2 id="status-title">Stand der Dinge</h2>
      <v-btn
        v-if="state?.summary && !generating" class="status-refresh" icon="mdi-refresh" variant="text" size="small"
        aria-label="Neu erstellen" title="Neu erstellen" @click="generate"
      />
    </header>

    <div v-if="generating" class="status-busy" aria-live="polite">
      <span class="skeleton" /><span class="skeleton" /><span class="skeleton skeleton--short" />
      <p>Wird lokal erstellt – das kann einige Minuten dauern.
        <button type="button" class="status-link" @click="cancel">Abbrechen</button></p>
    </div>

    <template v-else-if="state?.summary">
      <p class="status-summary">{{ state.summary }}</p>
      <ul v-if="state.open_items.length" class="status-items" aria-label="Offene Punkte">
        <li v-for="(item, index) in state.open_items" :key="index">
          <span class="status-dot" :class="dueTone(item)" aria-hidden="true" />
          <div class="status-item">
            <p>{{ item.text }}</p>
            <div v-if="item.due || item.documents.length" class="status-meta">
              <span v-if="item.due" class="status-due" :class="dueTone(item)">
                <v-icon size="14">{{ item.overdue ? 'mdi-alert-circle-outline' : 'mdi-calendar-clock' }}</v-icon>
                {{ dueLabel(item) }}
              </span>
              <button
                v-for="doc in item.documents" :key="doc.id" type="button" class="status-doc"
                :title="'Vorschau: ' + formatFilename(doc.title)" @click="emit('open', documentRow(doc))"
              >
                <v-icon size="14">mdi-file-document-outline</v-icon><span>{{ formatFilename(doc.title) }}</span>
              </button>
            </div>
          </div>
        </li>
      </ul>
      <p v-else class="status-clear"><v-icon size="16">mdi-check-circle-outline</v-icon> Keine offenen Punkte erkannt.</p>
      <footer class="status-foot">
        <span>{{ sourceLabel }} · {{ ageLabel }}</span>
        <span v-if="state.stale" class="status-stale">
          {{ state.new_documents ? newLabel : 'Inhalte geändert' }} – {{ refreshLabel }}
        </span>
      </footer>
    </template>

    <div v-else class="status-empty">
      <p>Eine kurze Zusammenfassung, worum es geht und was offen ist – lokal erstellt, deine Dokumente verlassen das Gerät nicht.</p>
      <v-btn variant="tonal" size="small" prepend-icon="mdi-creation" @click="generate">Stand der Dinge erstellen</v-btn>
    </div>

    <p v-if="failure && !generating" class="status-error" role="alert">
      {{ failure }} <button type="button" class="status-link" @click="generate">Erneut versuchen</button>
    </p>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import { apiGet, apiPost } from '../api/client.js';
import { useDocumentTitles } from '../composables/useDocumentTitles.js';

const props = defineProps({
  fileId: { type: String, required: true },
  /** Verknüpfte Dokumente des Dossiers – damit die Vorschau die vollständige Zeile bekommt. */
  documents: { type: Array, default: () => [] },
  revision: { type: Number, default: 0 },
});
const emit = defineEmits(['open']);
const { formatFilename } = useDocumentTitles();

const state = ref(null);
const generating = ref(false);
const failure = ref('');
const now = ref(Date.now());
let loadController = null;
let generateController = null;
const clock = setInterval(() => { now.value = Date.now(); }, 60_000);

const base = computed(() => '/api/case-files/' + encodeURIComponent(props.fileId) + '/summary');
// Leere Dossiers zeigen keine Karte; während des ersten Ladens bleibt sie aus, damit nichts springt.
const visible = computed(() => generating.value || !!state.value?.summary || !!state.value?.can_generate);

async function load() {
  loadController?.abort();
  const controller = new AbortController();
  loadController = controller;
  try {
    const data = await apiGet(base.value, { signal: controller.signal });
    if (!controller.signal.aborted) state.value = data;
  } catch (error) {
    if (!controller.signal.aborted) failure.value = error.message;
  }
}

async function generate() {
  generateController?.abort();
  const controller = new AbortController();
  generateController = controller;
  generating.value = true;
  failure.value = '';
  try {
    const data = await apiPost(base.value, {}, { signal: controller.signal });
    if (!controller.signal.aborted) state.value = data;
  } catch (error) {
    if (!controller.signal.aborted) failure.value = error.message || 'Der Stand der Dinge konnte nicht erstellt werden.';
  } finally {
    if (generateController === controller) { generating.value = false; generateController = null; }
  }
}

/** Nur die Anzeige wartet nicht mehr; der Server stellt die Fassung trotzdem fertig. */
function cancel() {
  generateController?.abort();
  generateController = null;
  generating.value = false;
}

watch(() => [props.fileId, props.revision], () => {
  cancel();
  failure.value = '';
  if (props.fileId) load();
}, { immediate: true });
onBeforeUnmount(() => { clearInterval(clock); loadController?.abort(); generateController?.abort(); });

function documentRow(doc) {
  return props.documents.find(row => String(row.document_id) === String(doc.id)) || { document_id: doc.id, title: doc.title };
}

const DAY = 86_400_000;
function dayOf(iso) { const [y, m, d] = iso.split('-').map(Number); return new Date(y, m - 1, d); }
function germanDate(iso) { return dayOf(iso).toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' }); }
function daysUntil(iso) {
  const today = new Date(now.value); today.setHours(0, 0, 0, 0);
  return Math.round((dayOf(iso) - today) / DAY);
}
function dueTone(item) {
  if (!item.due) return '';
  if (item.overdue) return 'is-overdue';
  return daysUntil(item.due) <= 7 ? 'is-soon' : 'is-later';
}
function dueLabel(item) {
  if (item.overdue) return 'überfällig seit ' + germanDate(item.due);
  const days = daysUntil(item.due);
  if (days === 0) return 'heute fällig';
  if (days === 1) return 'bis morgen';
  return 'bis ' + germanDate(item.due) + (days <= 7 ? ` · in ${days} Tagen` : '');
}

const sourceLabel = computed(() => {
  const count = state.value?.source_count || 0;
  return count === 1 ? 'Aus 1 Dokument' : `Aus ${count} Dokumenten`;
});

// Nachts (Standard) erstellt der Worker erst im Nachtfenster neu, sonst kurz nach Änderungen.
const refreshLabel = computed(() => ({
  immediate: 'wird automatisch aktualisiert',
  off: '„Neu erstellen“ aktualisiert'
}[state.value?.schedule] || 'wird nachts automatisch aktualisiert'));
const newLabel = computed(() => {
  const count = state.value?.new_documents || 0;
  return count === 1 ? '1 neues Dokument' : `${count} neue Dokumente`;
});
const ageLabel = computed(() => {
  const created = Date.parse(state.value?.created_at || '');
  if (!Number.isFinite(created)) return '';
  const minutes = Math.max(0, Math.round((now.value - created) / 60_000));
  if (minutes < 1) return 'gerade eben';
  if (minutes < 60) return `vor ${minutes} Min.`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return hours === 1 ? 'vor 1 Stunde' : `vor ${hours} Stunden`;
  const days = Math.round(hours / 24);
  if (days === 1) return 'gestern';
  if (days < 14) return `vor ${days} Tagen`;
  return 'am ' + new Date(created).toLocaleDateString('de-DE');
});
</script>

<style scoped>
.status {
  margin-bottom: 26px; padding: 16px 18px 14px;
  border: 1px solid var(--line, rgba(var(--v-theme-on-surface), .12)); border-radius: 16px;
  background: linear-gradient(var(--wash), var(--wash)), rgb(var(--v-theme-surface));
}
.status-head { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; }
.status-head h2 { flex: 1; font-size: 1rem; font-weight: 620; }
.status-icon { color: var(--ink); }
.status-refresh { margin: -6px -8px -6px 0; color: var(--muted); }
.status-summary { font-size: .93rem; line-height: 1.65; overflow-wrap: anywhere; }
.status-items { list-style: none; margin: 12px 0 0; padding: 0; display: grid; gap: 10px; }
.status-items li { display: flex; gap: 10px; }
.status-dot {
  flex: none; width: 8px; height: 8px; margin-top: 8px; border-radius: 50%;
  background: color-mix(in srgb, var(--accent) 60%, rgb(var(--v-theme-on-surface)));
}
.status-dot.is-overdue { background: rgb(var(--v-theme-error)); }
.status-dot.is-soon { background: rgb(var(--v-theme-warning)); }
.status-item { flex: 1; min-width: 0; }
.status-item p { font-size: .9rem; font-weight: 560; line-height: 1.5; overflow-wrap: anywhere; }
.status-meta { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px; }
.status-due, .status-doc {
  display: inline-flex; align-items: center; gap: 5px; max-width: 100%; min-height: 26px;
  padding: 2px 10px; border-radius: 999px; font-size: .76rem;
}
.status-due { font-weight: 600; background: rgba(var(--v-theme-on-surface), .06); color: var(--muted); }
.status-due.is-overdue { background: rgba(var(--v-theme-error), .12); color: rgb(var(--v-theme-error)); }
.status-due.is-soon { background: rgba(var(--v-theme-warning), .16); color: color-mix(in srgb, rgb(var(--v-theme-warning)) 70%, rgb(var(--v-theme-on-surface))); }
.status-doc {
  border: 1px solid var(--line, rgba(var(--v-theme-on-surface), .12)); color: var(--ink);
  background: rgb(var(--v-theme-surface)); transition: background-color var(--pm-motion-fast, .15s) ease;
}
.status-doc span { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.status-doc:is(:hover, :focus-visible) { background: var(--wash); }
.status-clear { display: flex; align-items: center; gap: 6px; margin-top: 10px; font-size: .84rem; color: var(--muted); }
.status-foot {
  display: flex; flex-wrap: wrap; gap: 4px 14px; margin-top: 14px; padding-top: 10px;
  border-top: 1px solid var(--line, rgba(var(--v-theme-on-surface), .12)); font-size: .76rem; color: var(--muted);
}
.status-stale { color: var(--ink); }
.status-empty { display: grid; justify-items: start; gap: 12px; }
.status-empty p, .status-busy p { font-size: .87rem; line-height: 1.55; color: var(--muted); }
.status-busy { display: grid; gap: 8px; }
.skeleton {
  height: 12px; border-radius: 6px;
  background: linear-gradient(90deg, rgba(var(--v-theme-on-surface), .06) 25%, rgba(var(--v-theme-on-surface), .13) 50%, rgba(var(--v-theme-on-surface), .06) 75%);
  background-size: 200% 100%; animation: shimmer 1.6s ease-in-out infinite;
}
.skeleton--short { width: 55%; margin-bottom: 4px; }
@keyframes shimmer { from { background-position: 100% 0; } to { background-position: -100% 0; } }
@media (prefers-reduced-motion: reduce) { .skeleton { animation: none; } }
.status-link { font-weight: 600; color: var(--ink); text-decoration: underline; text-underline-offset: 2px; }
.status-error { margin-top: 10px; font-size: .84rem; color: rgb(var(--v-theme-error)); }
</style>
