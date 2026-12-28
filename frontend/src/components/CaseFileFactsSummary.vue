<template>
  <!-- Zusammenfassung aller Fakten: geprüfte Sätze der lokalen KI; jeder Wert führt zu seiner Karte. -->
  <section class="summary" aria-label="Zusammenfassung">
    <h2>Zusammenfassung</h2>
    <template v-if="summary">
      <p v-if="summary.headline" class="summary__lead">{{ summary.headline }}</p>
      <section v-for="section in summary.sections" :key="section.key">
        <h3>{{ section.title }}</h3>
        <p v-for="(parts, index) in section.sentences" :key="index">
          <template v-for="(part, at) in parts" :key="at"><button v-if="part.key" type="button" title="Karte zeigen"
            :class="{ 'is-current': current.has(part.key) }" @click="emit('select', part.key)">{{ part.text }}</button><template
            v-else>{{ part.text }}</template></template>
        </p>
      </section>
    </template>
    <p v-else-if="state && !status" class="summary__none">Noch keine Zusammenfassung vorhanden.</p>
    <!-- Während eines Laufs steht hier der Stand, sonst die Herkunft. -->
    <p v-if="facts" class="summary__meta" :class="{ 'is-error': status?.tone === 'error' }" role="status" aria-live="polite">
      <template v-if="status">
        <v-progress-circular v-if="status.tone === 'busy'" indeterminate size="13" width="2" color="primary" />
        <v-icon v-else size="15">mdi-alert-circle-outline</v-icon>
        <span>{{ [status.text, status.detail].filter(Boolean).join(' · ') }}</span>
      </template>
      <span v-else :title="coverageNote(facts)">{{ meta }}</span>
      <button v-if="nudge" type="button" class="summary__link" :title="nudge.hint" :disabled="requesting"
        @click="emit('generate')">{{ nudge.label }}</button>
    </p>
  </section>
</template>

<script setup>
import { computed } from 'vue';
import { briefingStatus, factSummary } from '../utils/caseFileBriefing.js';
import { coverageLabel, coverageNote, evaluable } from '../utils/caseFileFacts.js';

const props = defineProps({
  /** Antwort von GET /briefing: geprüfte Sätze und Stand der Auswertung. */
  state: { type: Object, default: null },
  /** Antwort von GET /facts. */
  facts: { type: Object, default: null },
  /** Belegschlüssel der vorderen Karte; ihre Werte sind im Text markiert. */
  currentKeys: { type: Array, default: () => [] },
  /** Eine Auswertung wird gerade angefordert. */
  requesting: { type: Boolean, default: false },
});
const emit = defineEmits(['select', 'generate']);

const summary = computed(() => factSummary(props.state?.briefing));
const current = computed(() => new Set(props.currentKeys));
const status = computed(() => briefingStatus(props.state, props.facts));
const meta = computed(() => {
  const created = props.state?.briefing && props.state.created_at;
  return [coverageLabel(props.facts?.coverage), created && 'ausgewertet am ' + new Date(created).toLocaleDateString('de-DE')]
    .filter(Boolean).join(' · ');
});
/** Nächster Schritt neben der Herkunft – nur, wenn eine Auswertung etwas ändern würde. */
const nudge = computed(() => {
  if (status.value?.tone === 'error') return { label: 'Erneut versuchen' };
  if (status.value) return null;
  const open = evaluable(props.facts);
  if (open) {
    return { label: 'Jetzt auswerten', hint: open === 1 ? 'Ein Dokument ist noch offen' : `${open} Dokumente sind noch offen` };
  }
  if (!props.state?.can_generate) return null;
  if (!props.state.briefing) return { label: 'Jetzt auswerten', hint: 'Das lokale Modell fasst die Fakten zusammen' };
  return props.state.stale
    ? { label: 'Aktualisieren', hint: 'Die Fakten haben sich seit der letzten Auswertung geändert' } : null;
});
</script>

<style scoped>
/* Reiner Text ohne Kästen, damit die Karte daneben die Hauptsache bleibt. */
.summary { --ink: color-mix(in srgb, var(--accent) 45%, rgb(var(--v-theme-on-surface))); display: grid; gap: 20px; min-width: 0; max-width: 540px; }
.summary h2 { font-size: 1.05rem; font-weight: 650; letter-spacing: -.015em; }
.summary h3 { font-size: .8rem; font-weight: 600; color: var(--muted); }
.summary p { font-size: .93rem; line-height: 1.65; overflow-wrap: anywhere; }
.summary h3 + p { margin-top: 4px; }
.summary p + p { margin-top: 6px; }
.summary .summary__lead {
  font-family: var(--pm-font-serif, 'Iowan Old Style', 'Charter', Georgia, serif); font-size: 1.3rem; line-height: 1.4; text-wrap: balance;
}
.summary section button {
  display: inline; margin: 0 -1px; padding: 1px 3px; border-radius: 6px; font: inherit; font-weight: 600; font-variant-numeric: tabular-nums;
  text-decoration: underline dotted color-mix(in srgb, var(--accent) 55%, transparent) 1.5px; text-underline-offset: 4px; cursor: pointer;
  transition: background-color var(--pm-duration-slow, 340ms) ease, color var(--pm-duration-fast, 140ms) ease;
}
.summary section button:is(:hover, :focus-visible) { color: var(--ink); }
.summary section button.is-current {
  background: color-mix(in srgb, var(--accent) 16%, transparent); color: var(--ink); text-decoration-color: transparent;
}
.summary .summary__none { color: var(--muted); }
.summary .summary__meta { display: flex; align-items: baseline; flex-wrap: wrap; gap: 2px 8px; margin: 0; font-size: .8rem; line-height: 1.5; color: var(--muted); }
.summary__meta > :is(.v-progress-circular, .v-icon) { flex: none; align-self: flex-start; margin-top: 3px; }
.summary__meta > span { flex: 0 1 auto; min-width: 0; }
.summary__meta:has(> .v-progress-circular, > .v-icon) > span { flex: 1; }
.summary .is-error { color: rgb(var(--v-theme-error)); }
.summary__link { font: inherit; font-weight: 600; color: rgb(var(--v-theme-primary)); cursor: pointer; }
.summary__link:is(:hover, :focus-visible) { text-decoration: underline; text-underline-offset: 3px; }
.summary__link:disabled { opacity: .5; cursor: default; }
@media (prefers-reduced-motion: reduce) { .summary section button { transition: none; } }
</style>
