<template>
  <!-- „Fakten“: belegte Zitate der Wissensbasis aus den Dokumenten des Dossiers. -->
  <section class="cf-facts" aria-label="Fakten">
    <div v-if="loading && !data" class="cf-facts__busy" aria-live="polite">
      <span class="skeleton" /><span class="skeleton" /><span class="skeleton skeleton--short" />
    </div>
    <p v-else-if="failure" class="cf-facts__error" role="alert">
      {{ failure }} <button type="button" class="cf-facts__link" @click="emit('reload')">Erneut versuchen</button>
    </p>

    <template v-else-if="data">
      <div v-if="data.facts.length" class="cf-facts__head">
        <div class="cf-facts__modes" role="group" aria-label="Gruppierung">
          <button v-for="option in modes" :key="option.value" type="button" :aria-pressed="mode === option.value"
            @click="setMode(option.value)">{{ option.title }}</button>
        </div>
        <label class="cf-facts__search">
          <v-icon size="16">mdi-magnify</v-icon>
          <input v-model="query" type="search" placeholder="Fakten durchsuchen" aria-label="Fakten durchsuchen">
        </label>
        <span class="cf-facts__coverage" :title="coverageHint">{{ coverage }}</span>
      </div>

      <div v-if="!data.facts.length" class="cf-facts__empty">
        <v-icon size="28">mdi-format-quote-open</v-icon>
        <template v-if="!data.wiki_enabled">
          <p><b>Fakten stammen aus der Wissensbasis.</b> Die Entnahme von Fakten ist in den Einstellungen ausgeschaltet.</p>
          <v-btn variant="text" size="small" prepend-icon="mdi-cog-outline" @click="ui.openSettings('wiki')">Einstellungen öffnen</v-btn>
        </template>
        <p v-else-if="!data.coverage.documents">Sobald das Dossier Dokumente enthält, erscheinen hier ihre wichtigsten Fakten.</p>
        <p v-else-if="!data.coverage.evaluated">
          <b>Die Dokumente wurden noch nicht ausgewertet.</b> Der Wissensaufbau entnimmt ihnen im Hintergrund belegte Fakten.
        </p>
        <p v-else>Keine wichtigen Fakten gefunden. {{ coverage }} wurden ausgewertet.</p>
      </div>

      <p v-else-if="!visibleFacts.length" class="cf-facts__none">
        Alle Fakten dieses Dossiers sind ausgeblendet.
      </p>
      <p v-else-if="!groups.length" class="cf-facts__none">Keine Fakten passen zu „{{ query }}“.</p>

      <section v-for="group in groups" :key="group.key" class="cf-facts__group">
        <button type="button" class="cf-facts__group-head" :aria-expanded="!collapsed.has(group.key)" @click="toggle(group.key)">
          <v-icon size="16" class="cf-facts__chevron">{{ collapsed.has(group.key) ? 'mdi-chevron-right' : 'mdi-chevron-down' }}</v-icon>
          <v-icon size="17" class="cf-facts__group-icon">{{ group.icon }}</v-icon>
          <span class="cf-facts__group-title">{{ group.title }}</span>
          <small v-if="group.subtitle">{{ group.subtitle }}</small>
          <span class="cf-facts__count">{{ group.facts.length }}</span>
        </button>
        <ul v-show="!collapsed.has(group.key)">
          <li v-for="fact in group.facts" :key="fact.key" class="cf-facts__fact"
            :class="{ 'is-selected': selected.has(fact.key), 'is-busy': busy === fact.key }">
            <input type="checkbox" class="cf-facts__select" :checked="selected.has(fact.key)"
              :aria-label="'Für Notiz auswählen: ' + fact.text" @change="select(fact.key)">
            <p>
              <span v-if="fact.subject && mode === 'kind' && group.key === 'other'" class="cf-facts__subject">{{ fact.subject }}</span>
              {{ fact.text }}
            </p>
            <div class="cf-facts__sources">
              <button v-for="source in mode === 'kind' ? fact.sources : fact.sources.slice(0, 1)" :key="source.id" type="button"
                class="cf-facts__source" :title="'Vorschau: ' + formatFilename(source.title) + pageText(source)"
                @click="emit('open', sourceRow(source))">
                <v-icon size="14">mdi-file-document-outline</v-icon>
                <span v-if="mode === 'kind'" class="cf-facts__source-title">{{ formatFilename(source.title) }}</span>
                <span v-if="source.page" class="cf-facts__page">S. {{ source.page }}</span>
                <span v-else-if="mode !== 'kind'" class="cf-facts__page">Öffnen</span>
              </button>
            </div>
            <v-menu location="bottom end" :offset="4">
              <template #activator="{ props: menu }">
                <v-btn v-bind="menu" class="cf-facts__more" icon="mdi-dots-horizontal" variant="text" size="x-small"
                  :aria-label="'Aktionen für Fakt: ' + fact.text" :loading="busy === fact.key" />
              </template>
              <v-list density="compact" class="pm-menu" min-width="230">
                <v-list-item prepend-icon="mdi-note-plus-outline" title="In Notiz übernehmen" @click="toNote([fact])" />
                <v-list-item prepend-icon="mdi-eye-off-outline" title="Ausblenden" subtitle="Nur in diesem Dossier"
                  @click="emit('hide', fact)" />
                <v-list-item prepend-icon="mdi-alert-circle-outline" title="Als falsch melden …" class="cf-facts__danger"
                  @click="reported = fact" />
              </v-list>
            </v-menu>
          </li>
        </ul>
      </section>

      <section v-if="hiddenFacts.length" class="cf-facts__hidden">
        <button type="button" class="cf-facts__hidden-toggle" :aria-expanded="showHidden" @click="showHidden = !showHidden">
          <v-icon size="16">{{ showHidden ? 'mdi-chevron-down' : 'mdi-chevron-right' }}</v-icon>
          {{ hiddenFacts.length === 1 ? '1 ausgeblendeter Fakt' : hiddenFacts.length + ' ausgeblendete Fakten' }}
        </button>
        <ul v-if="showHidden">
          <li v-for="fact in hiddenFacts" :key="fact.key">
            <p>{{ fact.text }}</p>
            <v-btn variant="text" size="small" prepend-icon="mdi-eye" :loading="busy === fact.key"
              @click="emit('show', fact)">Wieder anzeigen</v-btn>
          </li>
        </ul>
      </section>

      <Transition name="cf-facts-bar">
        <div v-if="selected.size" class="cf-facts__bar" role="region" aria-label="Auswahl">
          <span>{{ selected.size === 1 ? '1 Fakt ausgewählt' : selected.size + ' Fakten ausgewählt' }}</span>
          <v-btn variant="text" size="small" @click="selected = new Set()">Auswahl aufheben</v-btn>
          <v-btn variant="flat" color="primary" size="small" prepend-icon="mdi-note-plus-outline" :loading="noteBusy"
            @click="toNote(selectedFacts)">In Notiz übernehmen</v-btn>
        </div>
      </Transition>
    </template>

    <BaseDialog :model-value="!!reported" title="Fakt als falsch melden?" variant="destructive" primary-text="Als falsch melden"
      :loading="!!reported && busy === reported.key" :max-width="520" @update:model-value="value => { if (!value) reported = null; }"
      @primary="confirmRetract">
      <p class="cf-facts__dialog-text">
        Der Fakt wird in der Wissensbasis zurückgezogen. Er verschwindet damit aus allen Dossiers, aus „Wissen“ und
        aus den Quellen des KI-Chats. Zum Ausblenden nur in diesem Dossier wähle stattdessen „Ausblenden“.
      </p>
      <blockquote v-if="reported" class="cf-facts__dialog-quote">{{ reported.text }}</blockquote>
    </BaseDialog>
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import { useDocumentTitles } from '../composables/useDocumentTitles.js';
import { useUiStore } from '../stores/ui.js';
import { coverageLabel, filterFacts, groupByDocument, groupByKind, sourceRow } from '../utils/caseFileFacts.js';
import BaseDialog from './BaseDialog.vue';

const props = defineProps({
  fileId: { type: String, required: true },
  data: { type: Object, default: null },
  loading: { type: Boolean, default: false },
  failure: { type: String, default: '' },
  /** Schlüssel des Fakts, an dem gerade gearbeitet wird (Ausblenden, Melden). */
  busy: { type: String, default: '' },
  noteBusy: { type: Boolean, default: false },
});
// to-note: (facts, done) – done() leert die Auswahl, sobald die Notiz angelegt ist.
const emit = defineEmits(['open', 'reload', 'hide', 'show', 'retract', 'to-note']);
const ui = useUiStore();
const { formatFilename } = useDocumentTitles();

const MODE_KEY = 'pm.caseFiles.factsMode';
const modes = [{ value: 'kind', title: 'Nach Art' }, { value: 'document', title: 'Nach Dokument' }];
const mode = ref(readMode());
function readMode() {
  try { return localStorage.getItem(MODE_KEY) === 'document' ? 'document' : 'kind'; } catch { return 'kind'; }
}
function setMode(value) {
  mode.value = value;
  try { localStorage.setItem(MODE_KEY, value); } catch { /* privater Modus */ }
}

const query = ref('');
const collapsed = ref(new Set());
const selected = ref(new Set());
const showHidden = ref(false);
const reported = ref(null);
watch(() => props.fileId, () => {
  query.value = ''; collapsed.value = new Set(); selected.value = new Set(); showHidden.value = false;
});
function select(key) {
  const next = new Set(selected.value);
  if (!next.delete(key)) next.add(key);
  selected.value = next;
}
const visibleFacts = computed(() => (props.data?.facts || []).filter(fact => !fact.hidden));
const hiddenFacts = computed(() => (props.data?.facts || []).filter(fact => fact.hidden));
// Ausgeblendete oder zurückgezogene Fakten fallen aus der Auswahl; Reihenfolge wie in der Liste.
const selectedFacts = computed(() => visibleFacts.value.filter(fact => selected.value.has(fact.key)));
watch(visibleFacts, facts => {
  const keys = new Set(facts.map(fact => fact.key));
  if ([...selected.value].some(key => !keys.has(key))) selected.value = new Set([...selected.value].filter(key => keys.has(key)));
});
function toNote(facts) {
  if (!facts.length || props.noteBusy) return;
  emit('to-note', facts, () => { selected.value = new Set(); });
}
function confirmRetract() {
  const fact = reported.value;
  if (fact) emit('retract', fact, () => { reported.value = null; });
}
function toggle(key) {
  const next = new Set(collapsed.value);
  if (!next.delete(key)) next.add(key);
  collapsed.value = next;
}

const shown = computed(() => filterFacts(visibleFacts.value, query.value));
const groups = computed(() => mode.value === 'document' ? groupByDocument(shown.value) : groupByKind(shown.value));
const coverage = computed(() => coverageLabel(props.data?.coverage));
const coverageHint = computed(() => {
  const pending = props.data?.coverage?.pending || 0;
  const base = 'Wörtliche Zitate, die der Wissensaufbau den Dokumenten entnommen und gegen den Text geprüft hat.';
  return pending ? `${base} ${pending === 1 ? '1 Dokument wartet' : pending + ' Dokumente warten'} noch auf die Auswertung.` : base;
});
function pageText(source) {
  return source.page ? ', Seite ' + source.page : '';
}
</script>

<style scoped>
/* minmax(0, 1fr): lange Titel ohne Leerzeichen dürfen die Spalte nicht aufweiten. */
.cf-facts { display: grid; grid-template-columns: minmax(0, 1fr); gap: 18px; min-width: 0; }
.cf-facts__group, .cf-facts__group ul { grid-template-columns: minmax(0, 1fr); min-width: 0; }
.cf-facts__head { display: flex; flex-wrap: wrap; align-items: center; gap: 10px 14px; }
.cf-facts__modes {
  display: inline-flex; padding: 3px; border-radius: 10px; background: rgba(var(--v-theme-on-surface), .06);
}
.cf-facts__modes button {
  padding: 4px 12px; border-radius: 8px; font-size: .8rem; font-weight: 560; color: var(--muted);
  transition: background-color var(--pm-motion-fast, .15s) ease, color var(--pm-motion-fast, .15s) ease;
}
.cf-facts__modes button:hover { color: rgb(var(--v-theme-on-surface)); }
.cf-facts__modes button[aria-pressed=true] {
  background: rgba(var(--v-theme-on-surface), .12); color: rgb(var(--v-theme-on-surface)); box-shadow: 0 1px 2px rgba(0, 0, 0, .12);
}
.cf-facts__search {
  flex: 1 1 200px; max-width: 320px; display: flex; align-items: center; gap: 6px; height: 32px; padding: 0 10px;
  border: 1px solid var(--line, rgba(var(--v-theme-on-surface), .12)); border-radius: 10px; color: var(--muted);
}
.cf-facts__search:focus-within { border-color: rgb(var(--v-theme-primary)); }
.cf-facts__search input { flex: 1; min-width: 0; border: 0; outline: 0; background: transparent; color: var(--ink); font-size: .85rem; }
.cf-facts__coverage { margin-left: auto; font-size: .76rem; color: var(--muted); cursor: help; }
.cf-facts__group { display: grid; gap: 6px; }
.cf-facts__group-head {
  display: flex; align-items: center; gap: 8px; width: 100%; padding: 6px 4px; border-radius: 8px; text-align: left;
}
.cf-facts__group-head:is(:hover, :focus-visible) { background: var(--wash); }
.cf-facts__chevron, .cf-facts__group-icon { color: var(--muted); }
.cf-facts__group-title { flex: 0 1 auto; font-weight: 620; font-size: .95rem; min-width: 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.cf-facts__group-head small { font-size: .76rem; color: var(--muted); white-space: nowrap; }
.cf-facts__count {
  margin-left: auto; min-width: 22px; padding: 0 7px; border-radius: 999px; font-size: .72rem; font-weight: 650; text-align: center;
  background: rgba(var(--v-theme-on-surface), .07); color: var(--muted);
}
.cf-facts__group ul { list-style: none; margin: 0; padding: 0 0 0 28px; display: grid; gap: 4px; }
.cf-facts__fact {
  position: relative; display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px 12px; padding: 9px 40px 9px 12px;
  border-radius: 12px; border: 1px solid var(--line, rgba(var(--v-theme-on-surface), .1)); background: rgb(var(--v-theme-surface));
  transition: border-color var(--pm-motion-fast, .15s) ease, background-color var(--pm-motion-fast, .15s) ease;
}
.cf-facts__fact.is-selected { border-color: rgba(var(--v-theme-primary), .6); background: rgba(var(--v-theme-primary), .06); }
.cf-facts__fact.is-busy { opacity: .55; }
/* Auswahlkästchen und Menü erscheinen beim Überfahren; mit Auswahl bleiben die Kästchen sichtbar. */
.cf-facts__select {
  position: absolute; left: -24px; top: 13px; width: 15px; height: 15px; margin: 0; cursor: pointer;
  accent-color: rgb(var(--v-theme-primary)); opacity: 0; transition: opacity var(--pm-motion-fast, .15s) ease;
}
.cf-facts__more { position: absolute; right: 6px; top: 6px; color: var(--muted); opacity: .45; }
.cf-facts__fact:is(:hover, :focus-within) .cf-facts__select, .cf-facts__fact.is-selected .cf-facts__select,
.cf-facts:has(.cf-facts__bar) .cf-facts__select, .cf-facts__select:focus-visible { opacity: 1; }
.cf-facts__fact:is(:hover, :focus-within) .cf-facts__more { opacity: 1; }
@media (hover: none) { .cf-facts__select, .cf-facts__more { opacity: 1; } }
.cf-facts__danger :deep(.v-list-item-title), .cf-facts__danger :deep(.v-icon) { color: rgb(var(--v-theme-error)); }
.cf-facts__hidden { display: grid; gap: 6px; padding-top: 6px; border-top: 1px solid var(--line, rgba(var(--v-theme-on-surface), .1)); }
.cf-facts__hidden-toggle { display: inline-flex; align-items: center; gap: 6px; justify-self: start; padding: 4px 6px;
  border-radius: 8px; font-size: .82rem; color: var(--muted); }
.cf-facts__hidden-toggle:is(:hover, :focus-visible) { background: var(--wash); }
.cf-facts__hidden ul { list-style: none; margin: 0; padding: 0 0 0 28px; display: grid; gap: 2px; }
.cf-facts__hidden li { display: flex; align-items: center; gap: 12px; padding: 4px 4px 4px 12px; border-radius: 10px; }
.cf-facts__hidden li p { flex: 1; min-width: 0; font-size: .85rem; color: var(--muted); text-decoration: line-through;
  text-decoration-color: rgba(var(--v-theme-on-surface), .3); overflow-wrap: anywhere; }
.cf-facts__bar {
  position: sticky; bottom: 12px; z-index: 2; justify-self: center; display: flex; align-items: center; gap: 8px;
  padding: 8px 8px 8px 16px; border-radius: 14px; font-size: .85rem; font-weight: 560;
  background: rgb(var(--v-theme-surface-bright, var(--v-theme-surface))); color: rgb(var(--v-theme-on-surface));
  border: 1px solid var(--line, rgba(var(--v-theme-on-surface), .14)); box-shadow: 0 8px 28px rgba(0, 0, 0, .28);
}
.cf-facts-bar-enter-active, .cf-facts-bar-leave-active { transition: opacity var(--pm-motion-fast, .15s) ease, transform var(--pm-motion-fast, .15s) ease; }
.cf-facts-bar-enter-from, .cf-facts-bar-leave-to { opacity: 0; transform: translateY(8px); }
.cf-facts__dialog-text { font-size: .9rem; line-height: 1.6; }
.cf-facts__dialog-quote {
  margin-top: 12px; padding: 8px 12px; border-left: 3px solid rgba(var(--v-theme-error), .6); border-radius: 4px;
  background: rgba(var(--v-theme-on-surface), .05); font-size: .88rem; line-height: 1.5;
}
.cf-facts__fact p { flex: 1 1 280px; min-width: 0; font-size: .9rem; line-height: 1.55; overflow-wrap: anywhere; }
.cf-facts__subject {
  display: inline-block; margin-right: 6px; padding: 0 7px; border-radius: 6px; font-size: .72rem; font-weight: 620;
  background: var(--wash); color: var(--ink); vertical-align: 1px;
}
.cf-facts__sources { display: flex; flex-wrap: wrap; gap: 6px; }
.cf-facts__source {
  display: inline-flex; align-items: center; gap: 5px; max-width: 260px; min-height: 26px; padding: 2px 10px;
  border: 1px solid var(--line, rgba(var(--v-theme-on-surface), .12)); border-radius: 999px; font-size: .76rem; color: var(--ink);
  transition: background-color var(--pm-motion-fast, .15s) ease;
}
.cf-facts__source:is(:hover, :focus-visible) { background: var(--wash); }
.cf-facts__source-title { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.cf-facts__page { color: var(--muted); white-space: nowrap; }
.cf-facts__empty {
  display: grid; justify-items: center; gap: 10px; padding: 48px 20px; text-align: center; color: var(--muted);
}
.cf-facts__empty p { max-width: 440px; font-size: .9rem; line-height: 1.6; }
.cf-facts__empty b { color: var(--ink); font-weight: 600; }
.cf-facts__none, .cf-facts__error { font-size: .88rem; color: var(--muted); }
.cf-facts__error { color: rgb(var(--v-theme-error)); }
.cf-facts__link { text-decoration: underline; }
.cf-facts__busy { display: grid; gap: 10px; }
.skeleton {
  height: 14px; border-radius: 7px;
  background: linear-gradient(90deg, rgba(var(--v-theme-on-surface), .06) 25%, rgba(var(--v-theme-on-surface), .13) 50%, rgba(var(--v-theme-on-surface), .06) 75%);
  background-size: 200% 100%; animation: shimmer 1.6s ease-in-out infinite;
}
.skeleton--short { width: 60%; }
@keyframes shimmer { from { background-position: 200% 0; } to { background-position: -200% 0; } }
@media (prefers-reduced-motion: reduce) { .skeleton { animation: none; } }
</style>
