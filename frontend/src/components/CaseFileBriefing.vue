<template>
  <!-- Briefing: lokale KI fasst die Fakten in Kernsatz und Themen zusammen; Einzelfakten sind nur Belege. -->
  <section class="briefing" aria-labelledby="briefing-title">
    <header class="briefing__head">
      <v-icon size="18" class="briefing__spark">mdi-creation</v-icon>
      <h2 id="briefing-title">Briefing</h2>
      <span class="briefing__spacer" />
      <v-btn v-if="factCount" variant="text" size="small" prepend-icon="mdi-format-list-bulleted"
        :class="{ 'is-on': sheetOpen }" :aria-pressed="sheetOpen" @click="emit('toggle-sheet')">
        Alle Einzelbelege · {{ factCount }}
      </v-btn>
      <v-btn v-if="view && !active" variant="text" size="small" prepend-icon="mdi-refresh" :loading="requesting"
        :title="state?.stale ? 'Die Fakten haben sich seit der letzten Auswertung geändert' : 'Mit dem lokalen Modell neu auswerten'"
        @click="emit('generate')">{{ state?.stale ? 'Aktualisieren' : 'Neu auswerten' }}</v-btn>
    </header>

    <div v-if="status" class="briefing__status" :class="'is-' + status.tone" role="status" aria-live="polite">
      <v-progress-circular v-if="status.tone === 'busy'" indeterminate size="14" width="2" />
      <v-icon v-else size="16">mdi-alert-circle-outline</v-icon>
      <span>{{ status.text }}<small v-if="status.detail"> {{ status.detail }}</small></span>
      <v-btn v-if="status.tone === 'error'" variant="text" size="small" :loading="requesting" @click="emit('generate')">
        Erneut versuchen
      </v-btn>
    </div>

    <div v-if="view" class="briefing__body" :class="{ 'is-dimmed': active && state?.briefing }">
      <BriefingFlow v-if="state?.flow" class="briefing__flow" :flow="state.flow" :sections="view.sections"
        :focus="focus" @focus="focus = $event" @open="emit('open', $event)" />
      <p v-if="view.headline" class="briefing__headline">{{ view.headline }}</p>
      <section v-for="section in view.sections" :key="section.key" class="briefing__section"
        :class="{ 'is-focus': sectionFocus(section) === true, 'is-faded': sectionFocus(section) === false }"
        @mouseenter="focus = { section: section.key }" @mouseleave="focus = null">
        <h3><v-icon size="17">{{ icon(section.key) }}</v-icon>{{ section.title }}</h3>
        <!-- Zwischenstand: noch ungeschriebenes Thema als ruhiger Platzhalter. -->
        <div v-if="!section.sentences.length" class="briefing__pending" :class="{ 'is-current': isCurrent(section) }"
          aria-hidden="true"><span /><span /></div>
        <p v-else>
          <template v-for="(sentence, index) in section.sentences" :key="index">
            <template v-for="(part, at) in parts(sentence)" :key="at">
              <button v-if="part.key" type="button" class="briefing__anchor"
                :class="{ 'is-open': opened === anchorId(section, index, at) }"
                :aria-expanded="opened === anchorId(section, index, at)"
                @click="toggle(anchorId(section, index, at), part.key)">{{ part.text }}</button>
              <template v-else>{{ part.text }}</template>
            </template>{{ ' ' }}
          </template>
        </p>
        <div v-if="evidence && openedSection === section.key" class="briefing__evidence">
          <v-icon size="15" class="briefing__quote-mark">mdi-format-quote-open</v-icon>
          <blockquote>{{ evidence.text }}</blockquote>
          <div class="briefing__source">
            <span v-if="evidence.row">{{ sourceText(evidence.row) }}<template v-if="evidence.more"> · und {{ evidence.more }} weitere</template></span>
            <v-btn v-if="evidence.row" variant="text" size="small" prepend-icon="mdi-file-document-outline"
              @click="emit('open', evidence.row)">Im Dokument zeigen</v-btn>
          </div>
        </div>
      </section>
      <p v-if="meta" class="briefing__meta">{{ meta }}</p>
    </div>

    <div v-else-if="!active" class="briefing__empty">
      <span class="briefing__art"><v-icon size="30">mdi-creation</v-icon></span>
      <h3>Noch kein Briefing</h3>
      <p v-if="state?.can_generate">Die lokale KI liest alle Fakten dieses Dossiers und fasst sie in wenigen Themen
        zusammen – jede Zahl mit Beleg.</p>
      <p v-else>Sobald aus den Dokumenten Fakten entnommen sind, kann die lokale KI daraus ein Briefing schreiben.</p>
      <v-btn variant="tonal" prepend-icon="mdi-creation" :loading="requesting" @click="emit('generate')">Jetzt auswerten</v-btn>
    </div>
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import { useDocumentTitles } from '../composables/useDocumentTitles.js';
import BriefingFlow from './BriefingFlow.vue';
import {
  SECTION_ICONS, briefingActive, briefingMeta, briefingStatus, evidenceOf, flowFocus, flowLayout, sentenceParts,
} from '../utils/caseFileBriefing.js';

const props = defineProps({
  /** Antwort von GET /briefing. */
  state: { type: Object, default: null },
  /** Antwort von GET /facts – für den Stand von „Fakten entnehmen“. */
  facts: { type: Object, default: null },
  requesting: { type: Boolean, default: false },
  sheetOpen: { type: Boolean, default: false },
});
const emit = defineEmits(['generate', 'open', 'toggle-sheet']);
const { formatFilename } = useDocumentTitles();

const active = computed(() => briefingActive(props.state));
// Läuft ein Durchgang ohne älteres Briefing, erscheinen die geprüften Sätze schon während des Schreibens.
const view = computed(() => props.state?.briefing || (active.value ? props.state?.draft : null) || null);
const status = computed(() => briefingStatus(props.state, props.facts));
const meta = computed(() => (props.state?.briefing ? briefingMeta(props.state) : ''));
const factCount = computed(() => (props.facts?.facts || []).filter(fact => !fact.hidden).length);

// Ein offener Beleg zur Zeit; er steht unter dem Absatz seines Themas.
const opened = ref('');
const openedKey = ref('');
const openedSection = computed(() => opened.value.split('/')[0]);
const evidence = computed(() => (opened.value ? evidenceOf(props.state, openedKey.value) : null));
watch(() => props.state?.briefing, () => { opened.value = ''; });

// Gemeinsamer Fokus von Quellenfluss und Absätzen: { doc } oder { section }.
const focus = ref(null);
const focused = computed(() => {
  if (!focus.value || !props.state?.flow || !view.value) return null;
  return flowFocus(flowLayout(props.state.flow, view.value.sections), focus.value);
});
/** true = hervorgehoben, false = zurückgenommen, null = kein Fokus. */
function sectionFocus(section) {
  if (!focused.value) return null;
  return focused.value.sections.has(section.key);
}

function isCurrent(section) {
  const progress = props.state?.progress;
  return props.state?.stage === 'write' && view.value?.sections?.[(progress?.section || 1) - 1] === section;
}
function icon(key) {
  return SECTION_ICONS[key] || 'mdi-information-outline';
}
function parts(sentence) {
  return sentenceParts(sentence.text, sentence.anchors);
}
function anchorId(section, index, at) {
  return `${section.key}/${index}/${at}`;
}
function toggle(id, key) {
  opened.value = opened.value === id ? '' : id;
  openedKey.value = key;
}
function sourceText(row) {
  return [formatFilename(row.title), row.page ? `S. ${row.page}` : ''].filter(Boolean).join(' · ');
}
</script>

<style scoped>
.briefing { display: grid; gap: 18px; min-width: 0; }
.briefing__head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.briefing__head h2 { font-size: 1rem; font-weight: 650; }
.briefing__spark { color: rgb(var(--v-theme-primary)); }
.briefing__spacer { flex: 1; }
.briefing__head .is-on { background: rgba(var(--v-theme-on-surface), .07); }
.briefing__status {
  display: flex; align-items: center; gap: 10px; padding: 10px 14px; border-radius: 12px; font-size: .86rem;
  background: rgba(var(--v-theme-on-surface), .045); color: rgb(var(--v-theme-on-surface));
}
.briefing__status small { color: var(--muted); font-size: .8rem; }
.briefing__status.is-busy .v-progress-circular { color: rgb(var(--v-theme-primary)); flex: none; }
.briefing__status.is-error { background: rgba(var(--v-theme-error), .08); }
.briefing__status.is-error .v-icon { color: rgb(var(--v-theme-error)); }
.briefing__status .v-btn { margin-left: auto; }
.briefing__body { display: grid; gap: 26px; transition: opacity var(--pm-motion-base, .25s) ease; }
/* Lesetext schmal halten; der Quellenfluss darf die Spalte nutzen. */
.briefing__body > :not(.briefing__flow) { max-width: 78ch; }
.briefing__body.is-dimmed { opacity: .5; }
.briefing__headline {
  font-family: var(--pm-font-serif, 'Iowan Old Style', 'Charter', Georgia, serif);
  font-size: 1.32rem; line-height: 1.55; color: rgb(var(--v-theme-on-surface));
}
.briefing__section {
  display: grid; gap: 6px; margin: -8px -12px; padding: 8px 12px; border-radius: 12px;
  transition: opacity var(--pm-motion-fast, .15s) ease, background-color var(--pm-motion-fast, .15s) ease;
}
.briefing__section.is-focus { background: rgba(var(--v-theme-primary), .05); }
.briefing__section.is-faded { opacity: .45; }
.briefing__flow { max-width: 900px; padding: 4px 0 6px; border-bottom: 1px solid rgba(var(--v-theme-on-surface), .08); }
.briefing__section h3 {
  display: flex; align-items: center; gap: 7px; font-size: .8rem; font-weight: 600; letter-spacing: .02em;
  color: var(--muted);
}
.briefing__section > p { font-size: 1rem; line-height: 1.75; color: rgb(var(--v-theme-on-surface)); }
.briefing__anchor {
  font: inherit; color: inherit; font-weight: 600; font-variant-numeric: tabular-nums; padding: 0; cursor: pointer;
  border-bottom: 1.5px dotted rgba(var(--v-theme-primary), .8); border-radius: 0;
  transition: color var(--pm-motion-fast, .15s) ease, background-color var(--pm-motion-fast, .15s) ease;
}
.briefing__anchor:is(:hover, :focus-visible, .is-open) { color: rgb(var(--v-theme-primary)); }
.briefing__anchor.is-open { background: rgba(var(--v-theme-primary), .1); }
.briefing__evidence {
  display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 4px 8px; margin-top: 4px; padding: 10px 14px;
  border-radius: 12px; background: rgba(var(--v-theme-on-surface), .045);
}
.briefing__quote-mark { color: var(--muted); margin-top: 2px; }
.briefing__evidence blockquote { font-size: .88rem; line-height: 1.55; color: rgb(var(--v-theme-on-surface)); }
.briefing__source {
  grid-column: 2; display: flex; align-items: center; flex-wrap: wrap; gap: 4px 10px; font-size: .78rem; color: var(--muted);
}
.briefing__source .v-btn { margin-left: -8px; }
.briefing__meta { font-size: .78rem; color: var(--muted); padding-top: 4px; border-top: 1px solid var(--line, rgba(var(--v-theme-on-surface), .08)); }
.briefing__pending { display: grid; gap: 8px; padding-top: 6px; }
.briefing__pending span { height: 12px; border-radius: 6px; background: rgba(var(--v-theme-on-surface), .06); }
.briefing__pending span:last-child { width: 62%; }
.briefing__pending.is-current span {
  background: linear-gradient(90deg, rgba(var(--v-theme-on-surface), .06) 25%, rgba(var(--v-theme-primary), .16) 50%,
    rgba(var(--v-theme-on-surface), .06) 75%);
  background-size: 200% 100%; animation: briefing-shimmer 1.6s ease-in-out infinite;
}
@keyframes briefing-shimmer { from { background-position: 200% 0; } to { background-position: -200% 0; } }
.briefing__empty { display: grid; justify-items: center; gap: 10px; padding: 48px 16px; text-align: center; }
.briefing__empty h3 { font-size: 1.05rem; font-weight: 650; }
.briefing__empty p { max-width: 46ch; font-size: .9rem; line-height: 1.55; color: var(--muted); }
.briefing__art {
  display: grid; place-items: center; width: 64px; height: 64px; border-radius: 20px;
  background: rgba(var(--v-theme-primary), .1); color: rgb(var(--v-theme-primary));
}
@media (prefers-reduced-motion: reduce) {
  .briefing__body, .briefing__anchor, .briefing__section { transition: none; }
  .briefing__pending.is-current span { animation: none; }
}
</style>
