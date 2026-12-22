<template>
  <!-- „Fakten“ als Steckbrief: Überschrift der lokalen KI, darunter belegte Werte nach Themen. -->
  <section class="profile" aria-label="Fakten">
    <div v-if="loading && !data" class="profile__loading" aria-live="polite">
      <span class="skeleton" /><span class="skeleton" /><span class="skeleton skeleton--short" />
    </div>
    <p v-else-if="failure" class="profile__failure" role="alert">
      {{ failure }} <button type="button" class="profile__link" @click="emit('reload')">Erneut versuchen</button>
    </p>

    <template v-else-if="data">
      <header class="profile__head">
        <div class="profile__intro">
          <h2>{{ briefing?.briefing?.headline || 'Fakten im Überblick' }}</h2>
          <!-- Während eines Laufs steht hier der Stand, sonst die Herkunft; die Zeile bleibt gleich hoch. -->
          <p class="profile__meta" :class="{ 'is-error': status?.tone === 'error' }" role="status" aria-live="polite">
            <template v-if="status">
              <v-progress-circular v-if="status.tone === 'busy'" indeterminate size="13" width="2" color="primary" />
              <v-icon v-else size="15">mdi-alert-circle-outline</v-icon>
              <span>{{ status.text }}<template v-if="status.detail"> {{ status.detail }}</template></span>
            </template>
            <span v-else :title="coverageHint">{{ meta }}</span>
            <button v-if="nudge" type="button" class="profile__link" :title="nudge.hint" :disabled="requesting"
              @click="emit('generate')">{{ nudge.label }}</button>
          </p>
        </div>
        <label v-if="searching" class="profile__search">
          <v-icon size="16">mdi-magnify</v-icon>
          <input ref="searchField" v-model="query" type="search" placeholder="Fakten durchsuchen"
            aria-label="Fakten durchsuchen" @keydown.esc.stop="closeSearch" @blur="query || closeSearch()">
        </label>
        <v-btn v-else-if="visibleFacts.length > SEARCH_FROM" icon="mdi-magnify" variant="text" size="small"
          class="profile__tool" aria-label="Fakten durchsuchen" title="Fakten durchsuchen" @click="openSearch" />
        <v-menu v-if="briefing?.can_generate || hiddenFacts.length" location="bottom end" :offset="4">
          <template #activator="{ props: menu }">
            <v-btn v-bind="menu" icon="mdi-dots-horizontal" variant="text" size="small" class="profile__tool"
              aria-label="Weitere Aktionen" title="Weitere Aktionen" />
          </template>
          <v-list density="compact" class="pm-menu" min-width="240">
            <v-list-item v-if="briefing?.can_generate" prepend-icon="mdi-refresh" title="Neu auswerten"
              :subtitle="briefing.model ? 'Lokal mit ' + briefing.model : 'Mit dem lokalen Modell'"
              :disabled="requesting || status?.tone === 'busy'" @click="emit('generate')" />
            <v-list-item v-if="hiddenFacts.length" :prepend-icon="showHidden ? 'mdi-eye-off-outline' : 'mdi-eye'"
              :title="showHidden ? 'Ausgeblendete verbergen' : 'Ausgeblendete anzeigen'"
              :subtitle="hiddenFacts.length === 1 ? '1 Fakt' : hiddenFacts.length + ' Fakten'"
              @click="showHidden = !showHidden" />
          </v-list>
        </v-menu>
      </header>

      <p v-if="!visibleFacts.length" class="profile__none">Alle Fakten dieses Dossiers sind ausgeblendet.</p>
      <p v-else-if="!groups.length" class="profile__none">Keine Fakten passen zu „{{ query }}“.</p>

      <div v-else class="profile__columns" :class="{ 'is-single': columns.length === 1 }">
        <div v-for="(column, index) in columns" :key="index" class="profile__column">
          <section v-for="group in column" :key="group.key" class="profile__group" :style="{ order: group.order }"
            :aria-label="group.title">
            <h3>{{ group.title }}</h3>
            <ul>
              <li v-for="entry in entriesOf(group)" :key="entry.key" class="profile__entry"
                :class="{ 'is-open': opened === entry.key, 'is-stacked': entry.stacked, 'is-busy': busy === entry.key }">
                <button type="button" class="profile__row" :aria-expanded="opened === entry.key"
                  @click="opened = opened === entry.key ? '' : entry.key">
                  <span v-if="entry.label" class="profile__label">{{ entry.label }}</span>
                  <span class="profile__value"><span>{{ entry.value }}</span></span>
                </button>
                <v-expand-transition>
                  <div v-if="opened === entry.key" class="profile__evidence">
                    <p v-for="quote in quotesOf(entry)" :key="quote" class="profile__quote">„{{ quote }}“</p>
                    <div class="profile__foot">
                      <div class="profile__sources">
                        <button v-for="source in entry.fact.sources" :key="source.id" type="button" class="profile__source"
                          :title="'Im Dokument zeigen: ' + sourceText(source)" @click="emit('open', sourceRow(source))">
                          <v-icon size="14">mdi-file-document-outline</v-icon><span>{{ sourceText(source) }}</span>
                        </button>
                      </div>
                      <v-menu location="bottom end" :offset="4">
                        <template #activator="{ props: menu }">
                          <v-btn v-bind="menu" icon="mdi-dots-horizontal" variant="text" size="x-small" class="profile__tool"
                            :aria-label="'Aktionen für Fakt: ' + (entry.label || entry.value)" :loading="busy === entry.key" />
                        </template>
                        <v-list density="compact" class="pm-menu" min-width="230">
                          <v-list-item prepend-icon="mdi-note-plus-outline" title="In Notiz übernehmen" :disabled="noteBusy"
                            @click="emit('to-note', [entry.fact])" />
                          <v-list-item prepend-icon="mdi-eye-off-outline" title="Ausblenden" subtitle="Nur in diesem Dossier"
                            @click="emit('hide', entry.fact)" />
                          <v-list-item prepend-icon="mdi-alert-circle-outline" title="Als falsch melden …" class="profile__danger"
                            @click="reported = entry.fact" />
                        </v-list>
                      </v-menu>
                    </div>
                  </div>
                </v-expand-transition>
              </li>
            </ul>
            <button v-if="restOf(group)" type="button" class="profile__more" :aria-expanded="expanded.has(group.key)"
              @click="toggleGroup(group.key)">
              {{ expanded.has(group.key) ? 'Weniger anzeigen' : restOf(group) + ' weitere' }}
            </button>
          </section>
        </div>
      </div>

      <section v-if="showHidden && hiddenFacts.length" class="profile__hidden" aria-label="Ausgeblendete Fakten">
        <h3>Ausgeblendet</h3>
        <ul>
          <li v-for="fact in hiddenFacts" :key="fact.key">
            <span>{{ factDisplay(fact).label ? factDisplay(fact).label + ': ' : '' }}{{ factDisplay(fact).value }}</span>
            <v-btn variant="text" size="small" :loading="busy === fact.key" @click="emit('show', fact)">Wieder anzeigen</v-btn>
          </li>
        </ul>
      </section>
    </template>

    <BaseDialog :model-value="!!reported" title="Fakt als falsch melden?" variant="destructive" primary-text="Als falsch melden"
      :loading="!!reported && busy === reported.key" :max-width="520" @update:model-value="value => { if (!value) reported = null; }"
      @primary="confirmRetract">
      <p class="profile__dialog-text">
        Der Fakt wird in der Wissensbasis zurückgezogen. Er verschwindet damit aus allen Dossiers, aus „Wissen“ und
        aus den Quellen des KI-Chats. Zum Ausblenden nur in diesem Dossier wähle stattdessen „Ausblenden“.
      </p>
      <blockquote v-if="reported" class="profile__dialog-quote">{{ reported.text }}</blockquote>
    </BaseDialog>
  </section>
</template>

<script setup>
import { computed, nextTick, ref, watch } from 'vue';
import { useDocumentTitles } from '../composables/useDocumentTitles.js';
import { briefingStatus, GROUP_LIMIT, profileColumns, profileGroups } from '../utils/caseFileBriefing.js';
import { coverageLabel, coverageNote, evaluable, factDisplay, filterFacts, sourceRow } from '../utils/caseFileFacts.js';
import BaseDialog from './BaseDialog.vue';

const props = defineProps({
  fileId: { type: String, required: true },
  /** Antwort von GET /facts. */
  data: { type: Object, default: null },
  /** Antwort von GET /briefing: Überschrift, Themen und Stand der Auswertung. */
  briefing: { type: Object, default: null },
  loading: { type: Boolean, default: false },
  failure: { type: String, default: '' },
  /** Schlüssel des Fakts, an dem gerade gearbeitet wird (Ausblenden, Melden). */
  busy: { type: String, default: '' },
  noteBusy: { type: Boolean, default: false },
  /** Eine Auswertung wird gerade angefordert. */
  requesting: { type: Boolean, default: false },
});
const emit = defineEmits(['open', 'reload', 'hide', 'show', 'retract', 'to-note', 'generate']);
const { formatFilename } = useDocumentTitles();

const visibleFacts = computed(() => (props.data?.facts || []).filter(fact => !fact.hidden));
const hiddenFacts = computed(() => (props.data?.facts || []).filter(fact => fact.hidden));
const showHidden = ref(false);

// ── Suche: erst ab einer Menge, die man nicht mehr überblickt ──
const SEARCH_FROM = 12;
const query = ref('');
const searching = ref(false);
const searchField = ref(null);
async function openSearch() {
  searching.value = true;
  await nextTick();
  searchField.value?.focus();
}
function closeSearch() {
  query.value = '';
  searching.value = false;
}

// ── Themen ──
const groups = computed(() => profileGroups(filterFacts(visibleFacts.value, query.value), props.briefing?.briefing));
const columns = computed(() => profileColumns(groups.value));
const expanded = ref(new Set());
/** Zeilen, die „weitere“ aufklappt; eine einzelne lohnt den Knopf nicht. */
function restOf(group) {
  const rest = group.entries.length - GROUP_LIMIT;
  return !query.value && rest > 1 ? rest : 0;
}
function entriesOf(group) {
  return restOf(group) && !expanded.value.has(group.key) ? group.entries.slice(0, GROUP_LIMIT) : group.entries;
}
function toggleGroup(key) {
  const next = new Set(expanded.value);
  if (!next.delete(key)) next.add(key);
  expanded.value = next;
}

// ── Beleg: höchstens einer offen, direkt unter seinem Wert ──
const opened = ref('');
/** Zitate zum Wert; ein Zitat, das schon als Wert dasteht, nicht wiederholen. */
function quotesOf(entry) {
  const plain = text => text.replace(/\s+/g, '');
  const quotes = entry.fact.quotes?.length ? entry.fact.quotes : [entry.fact.text];
  return quotes.filter(quote => plain(quote) !== plain(entry.value));
}
function sourceText(source) {
  return formatFilename(source.title) + (source.page ? ' · S. ' + source.page : '');
}

const reported = ref(null);
function confirmRetract() {
  const fact = reported.value;
  if (fact) emit('retract', fact, () => { reported.value = null; });
}

// ── Herkunft und Stand der Auswertung ──
const status = computed(() => briefingStatus(props.briefing, props.data));
const coverageHint = computed(() => coverageNote(props.data));
const meta = computed(() => {
  const created = props.briefing?.briefing && props.briefing.created_at;
  return [coverageLabel(props.data?.coverage), created && 'ausgewertet am ' + new Date(created).toLocaleDateString('de-DE')]
    .filter(Boolean).join(' · ');
});
/** Nächster Schritt neben der Herkunft – nur, wenn eine Auswertung etwas ändern würde. */
const nudge = computed(() => {
  if (status.value?.tone === 'error') return { label: 'Erneut versuchen' };
  if (status.value) return null;
  const open = evaluable(props.data);
  if (open) {
    return { label: 'Jetzt auswerten', hint: open === 1 ? 'Ein Dokument ist noch offen' : `${open} Dokumente sind noch offen` };
  }
  if (!props.briefing?.can_generate) return null;
  if (!props.briefing.briefing) return { label: 'Jetzt auswerten', hint: 'Das lokale Modell ordnet die Fakten nach Themen' };
  return props.briefing.stale
    ? { label: 'Aktualisieren', hint: 'Die Fakten haben sich seit der letzten Auswertung geändert' } : null;
});

watch(() => props.fileId, () => {
  closeSearch();
  showHidden.value = false;
  opened.value = '';
  expanded.value = new Set();
});
</script>

<style scoped>
.profile { container-type: inline-size; display: grid; gap: 34px; max-width: 980px; min-width: 0; padding-bottom: 24px; }
.profile__head { display: flex; align-items: flex-start; gap: 4px; }
.profile__intro { flex: 1; min-width: 0; display: grid; gap: 8px; }
.profile__intro h2 {
  max-width: 34em; font-family: var(--pm-font-serif, 'Iowan Old Style', 'Charter', Georgia, serif);
  font-size: 1.4rem; font-weight: 500; line-height: 1.4; text-wrap: balance; overflow-wrap: anywhere;
}
.profile__meta { display: flex; align-items: baseline; gap: 8px; min-height: 20px; font-size: .8rem; line-height: 1.5; color: var(--muted); }
.profile__meta > :is(.v-progress-circular, .v-icon) { flex: none; align-self: flex-start; margin-top: 3px; }
.profile__meta > span { min-width: 0; }
.profile__meta > button { flex: none; }
.profile__meta.is-error { color: rgb(var(--v-theme-error)); }
.profile__link { font: inherit; font-weight: 600; color: rgb(var(--v-theme-primary)); cursor: pointer; }
.profile__link:is(:hover, :focus-visible) { text-decoration: underline; text-underline-offset: 3px; }
.profile__link:disabled { opacity: .5; cursor: default; }
.profile__tool { color: var(--muted); flex: none; }
.profile__search {
  flex: 0 1 240px; display: flex; align-items: center; gap: 6px; height: 32px; padding: 0 10px; border-radius: 10px;
  background: rgba(var(--v-theme-on-surface), .06); color: var(--muted);
}
.profile__search input { flex: 1; min-width: 0; border: 0; outline: 0; background: transparent; color: var(--ink); font-size: .85rem; }
.profile__search:focus-within { box-shadow: 0 0 0 1.5px rgba(var(--v-theme-primary), .6); }

.profile__columns { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 36px 64px; align-items: start; }
.profile__columns.is-single { grid-template-columns: minmax(0, 460px); }
.profile__column { display: grid; grid-template-columns: minmax(0, 1fr); gap: 36px; min-width: 0; }
/* Schmal: eine Spalte in Lesereihenfolge. */
@container (max-width: 680px) {
  .profile__columns { grid-template-columns: minmax(0, 1fr); gap: 30px; }
  .profile__column { display: contents; }
}
.profile__group { display: grid; gap: 6px; min-width: 0; }
.profile h3 { font-size: .8rem; font-weight: 600; color: var(--muted); }
.profile ul { list-style: none; margin: 0; padding: 0; }
/* Der Hover-Ton ragt über den Text hinaus, damit Bezeichnung und Überschrift bündig stehen. */
.profile__entry { margin: 0 -10px; border-radius: 10px; transition: background-color var(--pm-duration-fast, 140ms) ease; }
.profile__entry:hover { background: rgba(var(--v-theme-on-surface), .035); }
.profile__entry.is-open { background: rgba(var(--v-theme-on-surface), .05); }
.profile__entry.is-busy { opacity: .55; }
.profile__row {
  display: flex; align-items: baseline; justify-content: space-between; gap: 4px 20px; width: 100%; padding: 7px 10px;
  text-align: left; border-radius: 10px; cursor: pointer;
}
.profile__label { flex: 0 1 auto; min-width: 0; font-size: .88rem; color: var(--muted); overflow-wrap: anywhere; }
.profile__value { flex: none; max-width: 66%; font-size: .94rem; line-height: 1.5; text-align: right; overflow-wrap: anywhere; }
.profile__value > span {
  font-weight: 600; font-variant-numeric: tabular-nums; color: rgb(var(--v-theme-on-surface));
  text-decoration: underline dotted rgba(var(--v-theme-primary), .45); text-decoration-thickness: 1.5px; text-underline-offset: 5px;
  transition: color var(--pm-duration-fast, 140ms) ease, text-decoration-color var(--pm-duration-fast, 140ms) ease;
}
.profile__row:is(:hover, :focus-visible) .profile__value > span { color: rgb(var(--v-theme-primary)); text-decoration-color: currentColor; }
.is-open .profile__value > span { text-decoration-color: transparent; }
/* Ganze Sätze sind Lesetext: unter der Bezeichnung, linksbündig, ohne Unterstreichung. */
.is-stacked .profile__row { flex-direction: column; align-items: stretch; justify-content: flex-start; gap: 1px; }
.is-stacked .profile__value {
  max-width: none; text-align: left; font-size: .9rem; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical;
  overflow: hidden;
}
.is-stacked .profile__value > span { font-weight: 450; text-decoration: none; }
.is-stacked.is-open .profile__value { -webkit-line-clamp: unset; }
.profile__evidence { padding: 0 6px 8px 10px; }
.profile__quote { padding: 2px 0 6px; font-size: .84rem; line-height: 1.55; color: var(--muted); overflow-wrap: anywhere; }
.profile__foot { display: flex; align-items: flex-end; gap: 8px; }
.profile__sources { flex: 1; min-width: 0; display: grid; justify-items: start; gap: 4px; padding-bottom: 3px; }
.profile__source {
  display: inline-flex; align-items: center; gap: 6px; max-width: 100%; font-size: .8rem; color: rgb(var(--v-theme-primary)); cursor: pointer;
}
.profile__source > span { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.profile__source:is(:hover, :focus-visible) > span { text-decoration: underline; text-underline-offset: 3px; }
.profile__more { justify-self: start; padding: 4px 0; font-size: .82rem; color: var(--muted); cursor: pointer; }
.profile__more:is(:hover, :focus-visible) { color: rgb(var(--v-theme-primary)); }
.profile__danger :deep(.v-list-item-title), .profile__danger :deep(.v-icon) { color: rgb(var(--v-theme-error)); }
.profile__hidden { display: grid; gap: 6px; max-width: 560px; }
.profile__hidden li { display: flex; align-items: center; gap: 12px; }
.profile__hidden li > span { flex: 1; min-width: 0; font-size: .86rem; color: var(--muted); overflow-wrap: anywhere; }
.profile__none, .profile__failure { font-size: .88rem; color: var(--muted); }
.profile__failure { color: rgb(var(--v-theme-error)); }
.profile__dialog-text { font-size: .9rem; line-height: 1.6; }
.profile__dialog-quote {
  margin-top: 12px; padding: 8px 12px; border-left: 3px solid rgba(var(--v-theme-error), .6); border-radius: 4px;
  background: rgba(var(--v-theme-on-surface), .05); font-size: .88rem; line-height: 1.5;
}
.profile__loading { display: grid; gap: 10px; }
.skeleton {
  height: 14px; border-radius: 7px; background: var(--dossier-shimmer); background-size: 200% 100%;
  animation: shimmer 1.6s ease-in-out infinite;
}
.skeleton--short { width: 60%; }
@keyframes shimmer { from { background-position: 200% 0; } to { background-position: -200% 0; } }
@media (prefers-reduced-motion: reduce) { .skeleton { animation: none; } }
</style>
