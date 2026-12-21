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
        <label class="cf-facts__search">
          <v-icon size="16">mdi-magnify</v-icon>
          <input v-model="query" type="search" placeholder="Fakten durchsuchen" aria-label="Fakten durchsuchen">
        </label>
        <!-- Während der Auswertung zeigt die Fortschrittskarte den Stand; die Abdeckung wäre doppelt. -->
        <span v-if="!data.progress" class="cf-facts__coverage" :title="coverageHint">{{ coverage }}</span>
        <v-btn v-if="openCount" variant="text" size="small" class="cf-facts__evaluate" :loading="evaluating"
          :title="openCount === 1 ? 'Das offene Dokument jetzt auswerten' : `Die ${openCount} offenen Dokumente jetzt auswerten`"
          @click="emit('evaluate')">Jetzt auswerten</v-btn>
      </div>

      <CaseFileFactsProgress v-if="data.progress && data.facts.length" :progress="data.progress" :limit="4"
        class="cf-facts__progress" />

      <p v-if="!visibleFacts.length" class="cf-facts__none">
        Alle Fakten dieses Dossiers sind ausgeblendet.
      </p>
      <p v-else-if="!groups.length" class="cf-facts__none">Keine Fakten passen zu „{{ query }}“.</p>

      <!-- Kartenwand: je Art eine Farbe, der Kernwert groß, das Zitat darunter. -->
      <!-- Steckbrief: je Fakt Bezeichnung und Wert; das Zitat als Beleg erst auf Klick. -->
      <section v-for="group in groups" :key="group.key" class="cf-facts__group" :aria-label="group.title">
        <h3 class="cf-facts__group-title">{{ group.title }}</h3>
        <ul class="cf-facts__list">
          <li v-for="fact in group.facts" :key="fact.key" class="cf-facts__entry"
            :class="{ 'is-open': opened === fact.key, 'is-busy': busy === fact.key }">
            <button type="button" class="cf-facts__entry-main" :aria-expanded="opened === fact.key"
              @click="opened = opened === fact.key ? '' : fact.key">
              <span v-if="display(fact).label" class="cf-facts__label">{{ display(fact).label }}</span>
              <span class="cf-facts__value" :class="{ 'is-long': display(fact).long }">{{ display(fact).value }}</span>
            </button>
            <v-menu location="bottom end" :offset="4">
              <template #activator="{ props: menu }">
                <v-btn v-bind="menu" class="cf-facts__more" icon="mdi-dots-horizontal" variant="text" size="x-small"
                  :aria-label="'Aktionen für Fakt: ' + display(fact).label" :loading="busy === fact.key" />
              </template>
              <v-list density="compact" class="pm-menu" min-width="230">
                <v-list-item prepend-icon="mdi-note-plus-outline" title="In Notiz übernehmen" :disabled="noteBusy"
                  @click="emit('to-note', [fact])" />
                <v-list-item prepend-icon="mdi-eye-off-outline" title="Ausblenden" subtitle="Nur in diesem Dossier"
                  @click="emit('hide', fact)" />
                <v-list-item prepend-icon="mdi-alert-circle-outline" title="Als falsch melden …" class="cf-facts__danger"
                  @click="reported = fact" />
              </v-list>
            </v-menu>
            <div v-if="opened === fact.key" class="cf-facts__evidence">
              <p v-for="quote in (fact.quotes?.length ? fact.quotes : [fact.text])" :key="quote" class="cf-facts__quote">
                „{{ quote }}“
              </p>
              <button v-for="source in fact.sources" :key="source.id" type="button" class="cf-facts__source"
                :title="'Vorschau: ' + sourceText(source)" @click="emit('open', sourceRow(source))">
                <v-icon size="14">mdi-file-document-outline</v-icon>{{ sourceText(source) }}
              </button>
            </div>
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
            <p>{{ display(fact).label ? display(fact).label + ': ' : '' }}{{ display(fact).value }}</p>
            <v-btn variant="text" size="small" prepend-icon="mdi-eye" :loading="busy === fact.key"
              @click="emit('show', fact)">Wieder anzeigen</v-btn>
          </li>
        </ul>
      </section>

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
import {
  coverageLabel, coverageNote, evaluable, factDisplay, filterFacts, groupByKind, sourceRow,
} from '../utils/caseFileFacts.js';
import BaseDialog from './BaseDialog.vue';
import CaseFileFactsProgress from './CaseFileFactsProgress.vue';

const props = defineProps({
  fileId: { type: String, required: true },
  data: { type: Object, default: null },
  loading: { type: Boolean, default: false },
  failure: { type: String, default: '' },
  /** Schlüssel des Fakts, an dem gerade gearbeitet wird (Ausblenden, Melden). */
  busy: { type: String, default: '' },
  noteBusy: { type: Boolean, default: false },
  /** „Jetzt auswerten“ wird gerade angefordert. */
  evaluating: { type: Boolean, default: false },
});
const emit = defineEmits(['open', 'reload', 'hide', 'show', 'retract', 'to-note', 'evaluate']);
const { formatFilename } = useDocumentTitles();

const query = ref('');
const showHidden = ref(false);
const reported = ref(null);
// Fakt, dessen Beleg gerade aufgeklappt ist.
const opened = ref('');
watch(() => props.fileId, () => { query.value = ''; showHidden.value = false; opened.value = ''; });
const visibleFacts = computed(() => (props.data?.facts || []).filter(fact => !fact.hidden));
const hiddenFacts = computed(() => (props.data?.facts || []).filter(fact => fact.hidden));
function confirmRetract() {
  const fact = reported.value;
  if (fact) emit('retract', fact, () => { reported.value = null; });
}
const shown = computed(() => filterFacts(visibleFacts.value, query.value));
const groups = computed(() => groupByKind(shown.value));
const coverage = computed(() => coverageLabel(props.data?.coverage));
const coverageHint = computed(() => coverageNote(props.data));
const openCount = computed(() => evaluable(props.data));
// Bezeichnung und Wert je Fakt einmal berechnen (die Vorlage fragt mehrfach).
const displays = computed(() => new Map((props.data?.facts || []).map(fact => [fact.key, factDisplay(fact)])));
function display(fact) {
  return displays.value.get(fact.key) || factDisplay(fact);
}
function sourceText(source) {
  if (!source) return '';
  return formatFilename(source.title) + (source.page ? ' · S. ' + source.page : '');
}
</script>

<style scoped>
/* minmax(0, 1fr): lange Titel ohne Leerzeichen dürfen die Spalte nicht aufweiten. */
.cf-facts { display: grid; grid-template-columns: minmax(0, 1fr); gap: 32px; min-width: 0; }
.cf-facts__head { display: flex; flex-wrap: wrap; align-items: center; gap: 10px 14px; }
.cf-facts__search {
  flex: 1 1 200px; max-width: 320px; display: flex; align-items: center; gap: 6px; height: 32px; padding: 0 10px;
  border: 1px solid var(--line, rgba(var(--v-theme-on-surface), .12)); border-radius: 10px; color: var(--muted);
}
.cf-facts__search:focus-within { border-color: rgb(var(--v-theme-primary)); }
.cf-facts__search input { flex: 1; min-width: 0; border: 0; outline: 0; background: transparent; color: var(--ink); font-size: .85rem; }
.cf-facts__coverage { display: inline-flex; align-items: center; gap: 6px; margin-left: auto; font-size: .76rem; color: var(--muted); cursor: help; }
.cf-facts__progress { width: 100%; margin: 0; padding: 14px 16px; border: 1px solid var(--line); border-radius: 12px; }
.cf-facts__evaluate { margin-left: auto; }
.cf-facts__coverage + .cf-facts__evaluate { margin-left: -8px; }
.cf-facts__group { display: grid; gap: 6px; }
.cf-facts__group-title { font-size: .78rem; font-weight: 600; color: var(--muted); }
/* Wertliste: Spalten nach Breite, Einträge ohne Kartenrahmen, nur eine feine Linie. */
.cf-facts__list {
  list-style: none; margin: 0; padding: 0; display: grid; column-gap: 32px;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
}
.cf-facts__entry { position: relative; min-width: 0; border-top: 1px solid var(--line, rgba(var(--v-theme-on-surface), .1)); }
.cf-facts__entry.is-busy { opacity: .55; }
.cf-facts__entry-main {
  display: grid; gap: 2px; width: 100%; padding: 10px 32px 10px 0; text-align: left; border-radius: 0;
}
.cf-facts__label { font-size: .76rem; color: var(--muted); overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.cf-facts__value {
  font-size: 1rem; font-weight: 600; color: rgb(var(--v-theme-on-surface)); font-variant-numeric: tabular-nums;
  overflow-wrap: anywhere;
}
.cf-facts__value.is-long {
  font-size: .86rem; font-weight: 450; line-height: 1.5; display: -webkit-box; -webkit-line-clamp: 2;
  -webkit-box-orient: vertical; overflow: hidden;
}
.cf-facts__entry.is-open .cf-facts__value.is-long { -webkit-line-clamp: unset; }
.cf-facts__entry-main:is(:hover, :focus-visible) .cf-facts__value { color: rgb(var(--v-theme-primary)); }
.cf-facts__more { position: absolute !important; top: 8px; right: -4px; color: var(--muted); opacity: 0; }
.cf-facts__entry:is(:hover, :focus-within) .cf-facts__more { opacity: 1; }
@media (hover: none) { .cf-facts__more { opacity: .6; } }
.cf-facts__evidence { display: grid; gap: 6px; justify-items: start; padding: 0 0 12px; }
.cf-facts__quote { font-size: .8rem; line-height: 1.5; color: var(--muted); overflow-wrap: anywhere; }
.cf-facts__source {
  display: inline-flex; align-items: center; gap: 5px; max-width: 100%; font-size: .76rem; color: var(--muted);
  overflow: hidden; white-space: nowrap; text-overflow: ellipsis;
}
.cf-facts__source:is(:hover, :focus-visible) { color: rgb(var(--v-theme-on-surface)); text-decoration: underline; }
.cf-facts__danger :deep(.v-list-item-title), .cf-facts__danger :deep(.v-icon) { color: rgb(var(--v-theme-error)); }
.cf-facts__hidden { display: grid; gap: 6px; padding-top: 6px; border-top: 1px solid var(--line, rgba(var(--v-theme-on-surface), .1)); }
.cf-facts__hidden-toggle { display: inline-flex; align-items: center; gap: 6px; justify-self: start; padding: 4px 6px;
  border-radius: 8px; font-size: .82rem; color: var(--muted); }
.cf-facts__hidden-toggle:is(:hover, :focus-visible) { background: var(--wash); }
.cf-facts__hidden ul { list-style: none; margin: 0; padding: 0 0 0 28px; display: grid; gap: 2px; }
.cf-facts__hidden li { display: flex; align-items: center; gap: 12px; padding: 4px 4px 4px 12px; border-radius: 10px; }
.cf-facts__hidden li p { flex: 1; min-width: 0; font-size: .85rem; color: var(--muted); text-decoration: line-through;
  text-decoration-color: rgba(var(--v-theme-on-surface), .3); overflow-wrap: anywhere; }
.cf-facts__dialog-text { font-size: .9rem; line-height: 1.6; }
.cf-facts__dialog-quote {
  margin-top: 12px; padding: 8px 12px; border-left: 3px solid rgba(var(--v-theme-error), .6); border-radius: 4px;
  background: rgba(var(--v-theme-on-surface), .05); font-size: .88rem; line-height: 1.5;
}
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
