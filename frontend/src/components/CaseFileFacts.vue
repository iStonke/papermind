<template>
  <!-- „Fakten“ als Karteikasten: je Dokument eine Karte, die Jahre als Register. -->
  <section ref="rootEl" class="fact-cards" aria-label="Fakten">
    <div v-if="loading && !data" class="fact-cards__loading" aria-live="polite">
      <span class="skeleton" /><span class="skeleton" /><span class="skeleton skeleton--short" />
    </div>
    <p v-else-if="failure" class="fact-cards__failure" role="alert">
      {{ failure }} <button type="button" class="fact-cards__link" @click="emit('reload')">Erneut versuchen</button>
    </p>

    <template v-else-if="data">
      <div v-if="current" class="deck" role="group" aria-label="Karteikarten"
        @pointerdown="swipeStart" @pointerup="swipeEnd" @pointercancel="swipeX = null">
        <div v-if="register.years.length > 1" class="register">
          <button v-for="year in register.years" :key="year" type="button" :aria-current="current.year === year"
            @click="goToYear(year)">{{ year }}</button>
          <v-menu v-if="register.older.length" location="bottom start" :offset="4">
            <template #activator="{ props: menu }">
              <button v-bind="menu" type="button" :aria-current="olderActive"
                :aria-label="olderActive ? 'Ältere Jahre, gewählt ' + current.year : 'Ältere Jahre'">
                {{ olderActive ? current.year : 'Älter' }}<v-icon size="16">mdi-chevron-down</v-icon>
              </button>
            </template>
            <v-list density="compact" class="pm-menu" min-width="130">
              <v-list-item v-for="year in register.older" :key="year" :title="year" :active="current.year === year"
                @click="goToYear(year)" />
            </v-list>
          </v-menu>
        </div>

        <div class="stack">
          <article v-for="{ card, pose, order } in stack" :key="card.id" class="card" :data-pose="pose" :style="{ zIndex: order }"
            :inert="pose !== 0" :aria-label="titleOf(card)">
            <header>
              <h2>{{ titleOf(card) }}</h2>
              <time v-if="card.date" :datetime="card.date">{{ longDate(card.date) }}</time>
            </header>
            <button v-if="card.main" type="button" class="main" :aria-expanded="isSelected(card, card.main)"
              @click="toggle(card.main)">
              <b>{{ card.main.value }}</b><span>{{ card.main.label }}</span>
            </button>
            <ul v-if="card.rows.length">
              <li v-for="(entry, index) in rowsOf(card)" :key="entry.key" :style="{ '--i': index + 1 }">
                <button type="button" class="line" :class="{ 'is-stacked': entry.stacked }" :aria-expanded="isSelected(card, entry)"
                  @click="toggle(entry)">
                  <span v-if="entry.label">{{ entry.label }}</span><b>{{ entry.value }}</b>
                </button>
                <!-- Aufgeklappt läge der Fuß zu weit weg: Beleg direkt unter der Zeile. -->
                <div v-if="expanded === card.id && isSelected(card, entry)" class="evidence evidence--inline">
                  <p v-for="quote in entry.quotes" :key="quote">„{{ quote }}“</p>
                </div>
              </li>
            </ul>
            <button v-if="restOf(card)" type="button" class="more" :aria-expanded="expanded === card.id"
              @click="expanded = expanded === card.id ? '' : card.id">
              {{ expanded === card.id ? 'Weniger anzeigen' : restOf(card) + ' weitere' }}
            </button>
            <!-- Der Fuß hat festen Platz für den Beleg: Die Karte springt beim Auswählen nicht. -->
            <footer>
              <div v-if="card.id === current.id && selectedEntry && (expanded !== card.id || selectedEntry === card.main)" :key="selectedEntry.key" class="evidence">
                <p v-for="quote in selectedEntry.quotes" :key="quote">„{{ quote }}“</p>
              </div>
              <button type="button" class="fact-cards__link" @click="open(card)">{{ openLabel(card) }}</button>
            </footer>
            <v-menu location="bottom end" :offset="4">
              <template #activator="{ props: menu }">
                <v-btn v-bind="menu" icon="mdi-dots-horizontal" variant="text" size="small" class="dots" :loading="!!busy"
                  aria-label="Weitere Aktionen" title="Weitere Aktionen" />
              </template>
              <v-list density="compact" class="pm-menu" min-width="260">
                <v-list-subheader>{{ selectedEntry ? describe(selectedEntry) : 'Ganze Karte' }}</v-list-subheader>
                <v-list-item prepend-icon="mdi-note-plus-outline" title="In Notiz übernehmen" :disabled="noteBusy"
                  @click="emit('to-note', targets)" />
                <v-list-item prepend-icon="mdi-eye-off-outline" title="Ausblenden" :subtitle="hideHint" @click="emit('hide', targets)" />
                <v-list-item prepend-icon="mdi-alert-circle-outline" title="Als falsch melden …" class="danger"
                  :disabled="!selectedEntry" :subtitle="selectedEntry ? undefined : 'Zuerst einen Wert auswählen'"
                  @click="reported = selectedEntry.fact" />
                <v-divider v-if="canGenerate || hiddenFacts.length" />
                <v-list-item v-if="canGenerate" prepend-icon="mdi-refresh" title="Neu auswerten"
                  :disabled="generating" @click="emit('generate')" />
                <v-list-item v-if="hiddenFacts.length" :prepend-icon="showHidden ? 'mdi-eye-off-outline' : 'mdi-eye'"
                  :title="showHidden ? 'Ausgeblendete verbergen' : 'Ausgeblendete anzeigen'"
                  :subtitle="hiddenFacts.length === 1 ? '1 Fakt' : hiddenFacts.length + ' Fakten'"
                  @click="showHidden = !showHidden" />
              </v-list>
            </v-menu>
          </article>
        </div>

        <div v-if="cards.length > 1" class="pager">
          <v-btn icon="mdi-chevron-left" variant="text" aria-label="Vorherige Karte" :disabled="at === 0" @click="step(-1)" />
          <output aria-live="polite">{{ at + 1 }} von {{ cards.length }}</output>
          <v-btn icon="mdi-chevron-right" variant="text" aria-label="Nächste Karte" :disabled="at === cards.length - 1" @click="step(1)" />
        </div>
      </div>
      <p v-else-if="allCards.length" class="fact-cards__none">Keine Karte passt zu „{{ query }}“.</p>
      <p v-else class="fact-cards__none">
        Alle Fakten dieses Dossiers sind ausgeblendet.
        <button type="button" class="fact-cards__link" @click="showHidden = !showHidden">
          {{ showHidden ? 'Verbergen' : 'Anzeigen' }}</button>
      </p>

      <label v-if="visibleCount > SEARCH_FROM && allCards.length > 1" class="search">
        <v-icon size="18">mdi-magnify</v-icon>
        <input v-model="query" type="search" placeholder="Wert suchen" aria-label="Wert suchen" @keydown.esc.stop="query = ''">
      </label>

      <section v-if="showHidden && hiddenFacts.length" class="hidden-facts" aria-label="Ausgeblendete Fakten">
        <h3>Ausgeblendet</h3>
        <ul>
          <li v-for="fact in hiddenFacts" :key="fact.key">
            <span>{{ describe(factDisplay(fact)) }}</span>
            <v-btn variant="text" size="small" :loading="busy === fact.key" @click="emit('show', fact)">Wieder anzeigen</v-btn>
          </li>
        </ul>
      </section>
    </template>

    <BaseDialog :model-value="!!reported" title="Fakt als falsch melden?" variant="destructive" primary-text="Als falsch melden"
      :loading="!!reported && busy === reported.key" :max-width="520" @update:model-value="value => { if (!value) reported = null; }"
      @primary="confirmRetract">
      <p class="fact-cards__dialog-text">
        Der Fakt wird in der Wissensbasis zurückgezogen. Er verschwindet damit aus allen Dossiers, aus „Wissen“ und
        aus den Quellen des KI-Chats. Zum Ausblenden nur in diesem Dossier wähle stattdessen „Ausblenden“.
      </p>
      <blockquote v-if="reported" class="fact-cards__dialog-quote">{{ reported.text }}</blockquote>
    </BaseDialog>
  </section>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { useDocumentTitles } from '../composables/useDocumentTitles.js';
import { cardEntries, cardRegister, cardRow, factCards, locateFact, searchCards, shortRows } from '../utils/caseFileCards.js';
import { factDisplay } from '../utils/caseFileFacts.js';
import BaseDialog from './BaseDialog.vue';

const props = defineProps({
  fileId: { type: String, required: true },
  /** Antwort von GET /facts. */
  data: { type: Object, default: null },
  loading: { type: Boolean, default: false },
  failure: { type: String, default: '' },
  /** Schlüssel des Fakts, an dem gerade gearbeitet wird (Ausblenden, Melden). */
  busy: { type: String, default: '' },
  noteBusy: { type: Boolean, default: false },
  /** „Neu auswerten“ anbieten; gesperrt, solange ein Lauf aktiv ist. */
  canGenerate: { type: Boolean, default: false },
  generating: { type: Boolean, default: false },
  /** Dokument in der Vorschau: Die Karten folgen ihr beim Blättern. */
  previewed: { type: String, default: null },
});
const emit = defineEmits(['open', 'reload', 'hide', 'show', 'retract', 'to-note', 'generate', 'card']);
const { formatFilename } = useDocumentTitles();

const hiddenFacts = computed(() => (props.data?.facts || []).filter(fact => fact.hidden));
const visibleCount = computed(() => (props.data?.facts || []).length - hiddenFacts.value.length);
const showHidden = ref(false);

// ── Suche: erst ab einer Menge, die man nicht mehr überblickt ──
const SEARCH_FROM = 12;
const query = ref('');

// ── Karten ──
const allCards = computed(() => factCards(props.data?.facts));
const cards = computed(() => searchCards(allCards.value, query.value));
const register = computed(() => cardRegister(cards.value));
/** Die gewählte Karte bleibt auch, wenn die Fakten nachgeladen werden; fällt sie weg, rückt die nächste nach. */
const currentId = ref('');
let lastAt = 0;
const at = computed(() => {
  const index = cards.value.findIndex(card => card.id === currentId.value);
  return index >= 0 ? index : Math.max(0, Math.min(lastAt, cards.value.length - 1));
});
const current = computed(() => cards.value[at.value] || null);
const olderActive = computed(() => register.value.older.includes(current.value?.year));
watch(at, value => { lastAt = value; });
watch(query, () => { currentId.value = ''; lastAt = 0; selected.value = ''; });

/** Gerendert werden nur die Karten, die man sieht oder die gerade hinein- oder hinausgleiten. */
const moving = ref([]);
const stack = computed(() => cards.value.map((card, index) => ({ card, index, offset: index - at.value }))
  .filter(({ card, offset }) => (offset >= -1 && offset <= 3) || moving.value.includes(card.id))
  .map(({ card, index, offset }) => ({ card, pose: offset < 0 ? 'past' : Math.min(offset, 3), order: cards.value.length - index })));
async function goTo(card) {
  if (!card || card.id === current.value?.id) return;
  selected.value = '';
  expanded.value = '';
  // Bei weiten Sprüngen erst beide Karten an ihrem alten Platz zeigen, sonst fehlt der Übergang.
  moving.value = [current.value.id, card.id];
  await nextTick();
  void rootEl.value?.offsetHeight;
  currentId.value = card.id;
}
const step = delta => goTo(cards.value[at.value + delta]);
const goToYear = year => goTo(current.value.year === year ? null : cards.value.find(card => card.year === year));

// ── Zeilen und Beleg ──
const expanded = ref('');
const restOf = card => card.rows.length - shortRows(card).length;
function rowsOf(card) {
  if (expanded.value === card.id) return card.rows;
  const rows = shortRows(card);
  // Ein ausgewählter Wert (z. B. aus der Zusammenfassung) bleibt auch zugeklappt sichtbar.
  const extra = card.rows.find(entry => isSelected(card, entry) && !rows.includes(entry));
  return extra ? [...rows, extra] : rows;
}
const selected = ref('');
const selectedEntry = computed(() => cardEntries(current.value).find(entry => entry.key === selected.value) || null);
const isSelected = (card, entry) => card.id === current.value?.id && entry.key === selected.value;
function toggle(entry) {
  selected.value = selected.value === entry.key ? '' : entry.key;
}
/** Von außen (Zusammenfassung): Karte des Belegs nach vorn holen und den Wert auswählen. */
async function reveal(key) {
  if (!locateFact(cards.value, key)) query.value = '';
  await nextTick();
  const hit = locateFact(current.value ? [current.value] : [], key) || locateFact(cards.value, key);
  if (!hit) return;
  await goTo(hit.card);
  selected.value = hit.entry.key;
  // Schmal steht die Zusammenfassung unter den Karten: zur Karte hochscrollen, wenn ihr Anfang verdeckt ist.
  const area = rootEl.value.closest('.scroll')?.getBoundingClientRect().top || 0;
  if (rootEl.value.getBoundingClientRect().top < area) {
    const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    rootEl.value.scrollIntoView({ block: 'start', behavior: calm ? 'auto' : 'smooth' });
  }
}
defineExpose({ reveal });

const titleOf = card => formatFilename(card.title);
const longDate = date => new Date(date + 'T00:00').toLocaleDateString('de-DE', { day: 'numeric', month: 'long', year: 'numeric' });
const describe = ({ label, value }) => (label ? label + ': ' : '') + value;
const entryOf = card => (card.id === current.value?.id && selectedEntry.value) || undefined;
const open = card => emit('open', cardRow(card, entryOf(card)));
function openLabel(card) {
  const { page } = cardRow(card, entryOf(card));
  return 'Dokument öffnen' + (page > 1 ? ' · S. ' + page : '');
}

// ── Aktionen: gelten für den ausgewählten Wert, sonst für die ganze Karte ──
const targets = computed(() => (selectedEntry.value ? [selectedEntry.value] : cardEntries(current.value)).flatMap(entry => entry.facts));
/** Ein Wert aus mehreren Dokumenten ist ein Fakt: Er verschwindet von allen Karten. */
const hideHint = computed(() => {
  const others = new Set(targets.value.flatMap(fact => fact.sources.map(source => source.id)));
  others.delete(current.value?.id);
  if (!others.size) return 'Nur in diesem Dossier';
  return `Gilt auch für ${others.size === 1 ? 'eine weitere Karte' : others.size + ' weitere Karten'} mit gleichem Wert`;
});
const reported = ref(null);
function confirmRetract() {
  const fact = reported.value;
  if (fact) emit('retract', fact, () => { reported.value = null; });
}

// ── Kopplung mit Zusammenfassung und Vorschau ──
watch(current, card => {
  emit('card', card && { id: card.id, row: cardRow(card),
    keys: cardEntries(card).flatMap(entry => entry.facts.flatMap(fact => fact.keys || [fact.key])) });
}, { immediate: true });
watch(() => props.previewed, id => { if (id) goTo(cards.value.find(card => card.id === id)); });

// ── Blättern per Taste und Wischen ──
const rootEl = ref(null);
function onKeydown(event) {
  if (!['ArrowLeft', 'ArrowRight'].includes(event.key) || event.defaultPrevented) return;
  if (event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return;
  // Eingabefelder, Menüs, Dialoge, die Reiterzeile und die Vorschau behalten ihre Pfeiltasten.
  if (event.target.closest?.('input, textarea, select, [contenteditable="true"], [role="menu"], [role="listbox"], nav, .doc-overlay')) return;
  if (document.querySelector('.v-overlay--active')) return;
  event.preventDefault();
  step(event.key === 'ArrowLeft' ? -1 : 1);
}
onMounted(() => window.addEventListener('keydown', onKeydown));
onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown));
const SWIPE_PX = 50;
const swipeX = ref(null);
// Mit der Maus bleibt Ziehen dem Markieren von Text vorbehalten.
function swipeStart(event) { swipeX.value = event.pointerType === 'mouse' ? null : event.clientX; }
function swipeEnd(event) {
  const distance = swipeX.value === null ? 0 : event.clientX - swipeX.value;
  swipeX.value = null;
  if (Math.abs(distance) > SWIPE_PX) step(distance < 0 ? 1 : -1);
}

watch(() => props.fileId, () => {
  query.value = '';
  currentId.value = '';
  showHidden.value = false;
  selected.value = '';
  expanded.value = '';
});
</script>

<style scoped>
.fact-cards {
  --glide: var(--pm-duration-slow, 340ms) cubic-bezier(.22, .8, .3, 1);
  /* Karten in der Dossierfarbe: vorn hell, nach hinten kräftiger; deckend, damit nichts durchscheint. */
  --sheet: color-mix(in srgb, var(--accent) 12%, rgb(var(--v-theme-surface)));
  --sheet-mid: color-mix(in srgb, var(--accent) 24%, rgb(var(--v-theme-surface)));
  --sheet-back: color-mix(in srgb, var(--accent) 36%, rgb(var(--v-theme-surface)));
  /* Feine Kante und Schatten in derselben Farbe lösen die Karte vom Hintergrund. */
  --edge: color-mix(in srgb, var(--accent) 48%, rgb(var(--v-theme-surface)));
  --shade: color-mix(in srgb, var(--accent) 45%, #000);
  /* Farbige Schrift braucht auf der getönten Karte mehr Kontrast als auf der Seite. */
  --ink: color-mix(in srgb, var(--accent) 45%, rgb(var(--v-theme-on-surface)));
  display: grid; gap: 14px; width: 100%; max-width: 620px; margin-inline: auto; padding: 8px 0 24px; scroll-margin-top: 12px;
}
.deck { min-width: 0; touch-action: pan-y; }
/* Register: Der aktive Reiter ist mit der vorderen Karte verbunden. */
.register { position: relative; z-index: 1; display: flex; gap: 4px; padding: 0 20px; }
.register button {
  flex: 0 1 auto; display: inline-flex; align-items: center; gap: 2px; min-width: 0; padding: 8px 14px 9px; border-radius: 11px 11px 0 0;
  background: var(--sheet-mid); color: var(--muted); font-size: .85rem; font-weight: 600; white-space: nowrap;
  transform: translateY(4px); cursor: pointer;
  transition: transform var(--glide), background-color var(--pm-duration-slow, 340ms) ease, color var(--pm-duration-fast, 140ms) ease;
}
.register button:hover { color: var(--ink); transform: translateY(1px); }
.register button[aria-current=true] { background: var(--sheet); color: var(--ink); transform: none; box-shadow: inset 1px 1px var(--edge), inset -1px 0 var(--edge); }

/* Hintere Karten schauen unten hervor. */
.stack { position: relative; z-index: 0; isolation: isolate; margin-bottom: 34px; }
.card {
  position: absolute; inset: 0; display: flex; flex-direction: column; min-height: 420px; padding: 26px 30px 20px; border-radius: 20px;
  background: var(--sheet); box-shadow: 0 0 0 1px var(--edge), 0 3px 8px color-mix(in srgb, var(--shade) 16%, transparent),
    0 22px 44px -10px color-mix(in srgb, var(--shade) 42%, transparent); transform-origin: 50% 100%;
  transition: transform var(--glide), opacity var(--pm-duration-slow, 340ms) ease, background-color var(--pm-duration-slow, 340ms) ease,
    visibility var(--pm-duration-slow, 340ms);
}
.card[data-pose="0"] { position: relative; }
.card:not([data-pose="0"]) { overflow: hidden; box-shadow: 0 0 0 1px var(--edge); }
.card[data-pose="1"] { transform: translateY(12px) scale(.958); background: var(--sheet-mid); }
.card[data-pose="2"] { transform: translateY(24px) scale(.916); background: var(--sheet-back); }
.card[data-pose="3"] { transform: translateY(24px) scale(.88); background: var(--sheet-back); opacity: 0; visibility: hidden; }
.card[data-pose=past] { transform: translateX(-46%); opacity: 0; visibility: hidden; }
.card > * { transition: opacity var(--pm-duration-fast, 140ms) ease; }
.card:not([data-pose="0"]) > * { opacity: 0; }
.card header { display: grid; gap: 2px; padding-right: 36px; }
.card h2 { font-size: 1rem; font-weight: 620; line-height: 1.35; overflow-wrap: anywhere; }
.card time { font-size: .85rem; color: var(--muted); }
.main { display: grid; justify-self: start; width: fit-content; max-width: 100%; margin: 18px 0 14px; text-align: left; border-radius: 8px; cursor: pointer; }
.main b {
  font-size: 2.7rem; font-weight: 700; line-height: 1.1; letter-spacing: -.03em; font-variant-numeric: tabular-nums;
  transition: color var(--pm-duration-fast, 140ms) ease;
}
.main span { font-size: .92rem; color: var(--muted); }
.main:hover b, .main[aria-expanded=true] b { color: var(--ink); }
.card ul { list-style: none; margin: 0 -10px; padding: 0; }
.card header + ul { margin-top: 16px; }
.line {
  display: flex; align-items: baseline; justify-content: space-between; gap: 2px 18px; width: 100%; padding: 6px 10px; border: 0; border-radius: 9px;
  text-align: left; font-size: .92rem; line-height: 1.5; cursor: pointer; transition: background-color var(--pm-duration-fast, 140ms) ease;
}
.line span { min-width: 0; color: var(--muted); overflow-wrap: anywhere; }
.line b { flex: none; max-width: 64%; font-weight: 600; text-align: right; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.line:hover { background: color-mix(in srgb, var(--accent) 9%, transparent); }
.line[aria-expanded=true] { background: color-mix(in srgb, var(--accent) 17%, transparent); }
.line.is-stacked { flex-direction: column; align-items: stretch; }
.line.is-stacked b { max-width: none; font-weight: 450; text-align: left; }
.line.is-stacked:not([aria-expanded=true]) b { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.more { align-self: flex-start; padding: 6px 0; font-size: .85rem; color: var(--muted); cursor: pointer; }
.more:is(:hover, :focus-visible) { color: var(--ink); }
.card footer { display: grid; align-content: end; justify-items: start; gap: 4px; min-height: 66px; margin-top: auto; padding-top: 10px; font-size: .88rem; }
.evidence { color: var(--muted); line-height: 1.5; overflow-wrap: anywhere; animation: rise var(--pm-duration-normal, 210ms) ease-out; }
.evidence--inline { padding: 4px 10px 8px; font-size: .88rem; }
.dots { position: absolute; top: 14px; right: 16px; color: var(--muted); }
/* Der Inhalt der neuen vorderen Karte gleitet kurz nach. */
.card[data-pose="0"] > .main, .card[data-pose="0"] li { animation: rise var(--glide) backwards; animation-delay: calc(var(--i, 0) * var(--pm-stagger-step, 45ms) + 60ms); }
@keyframes rise { from { opacity: 0; transform: translateY(7px); } }

.pager { display: flex; align-items: center; justify-content: center; gap: 12px; font-size: .88rem; color: var(--muted); }
.pager .v-btn { color: var(--ink); }
.pager output { min-width: 72px; text-align: center; font-variant-numeric: tabular-nums; }
.search { display: flex; align-items: center; gap: 8px; justify-self: center; width: 240px; border-bottom: 1px solid var(--line); color: var(--muted); }
.search:focus-within { border-color: var(--accent); }
.search input { flex: 1; min-width: 0; height: 38px; border: 0; outline: 0; background: transparent; color: rgb(var(--v-theme-on-surface)); font-size: .92rem; }
.fact-cards__link { font: inherit; font-weight: 600; color: var(--ink); cursor: pointer; }
.fact-cards__link:is(:hover, :focus-visible) { text-decoration: underline; text-underline-offset: 3px; }
.fact-cards__none, .fact-cards__failure { font-size: .9rem; color: var(--muted); }
.fact-cards__failure { color: rgb(var(--v-theme-error)); }
.danger :deep(.v-list-item-title), .danger :deep(.v-icon) { color: rgb(var(--v-theme-error)); }
.hidden-facts { display: grid; gap: 6px; }
.hidden-facts h3 { font-size: .8rem; font-weight: 600; color: var(--muted); }
.hidden-facts ul { list-style: none; margin: 0; padding: 0; }
.hidden-facts li { display: flex; align-items: center; gap: 12px; }
.hidden-facts li > span { flex: 1; min-width: 0; font-size: .86rem; color: var(--muted); overflow-wrap: anywhere; }
.fact-cards__dialog-text { font-size: .9rem; line-height: 1.6; }
.fact-cards__dialog-quote {
  margin-top: 12px; padding: 8px 12px; border-left: 3px solid rgba(var(--v-theme-error), .6); border-radius: 4px;
  background: rgba(var(--v-theme-on-surface), .05); font-size: .88rem; line-height: 1.5;
}
.fact-cards__loading { display: grid; gap: 10px; }
.skeleton {
  height: 14px; border-radius: 7px; background: var(--dossier-shimmer); background-size: 200% 100%;
  animation: shimmer 1.6s ease-in-out infinite;
}
.skeleton--short { width: 60%; }
@keyframes shimmer { from { background-position: 200% 0; } to { background-position: -200% 0; } }
@media (max-width: 600px) {
  .card { padding: 22px 20px 16px; }
  .register { padding: 0 12px; }
  .register button { padding-inline: 10px; }
  .main b { font-size: 2.2rem; }
}
@media (prefers-reduced-motion: reduce) {
  .skeleton, .evidence, .card > .main, .card li { animation: none !important; }
  .card, .card > *, .register button { transition: none; }
}
</style>
