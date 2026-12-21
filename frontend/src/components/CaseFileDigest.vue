<template>
  <!-- „Das Wichtigste“: lokale KI-Auswertung der Fakten – Kernsatz, Kennzahlen, Hinweise. -->
  <section class="digest" :class="{ 'digest--empty': !content }" aria-labelledby="digest-title">
    <header class="digest__head">
      <v-icon size="18" class="digest__spark">mdi-creation</v-icon>
      <h2 id="digest-title">Das Wichtigste</h2>
      <span v-if="content && meta" class="digest__meta">{{ meta }}</span>
      <v-btn v-if="content && !generating" variant="text" size="small" prepend-icon="mdi-refresh" class="digest__again"
        :title="state?.stale ? 'Die Fakten haben sich geändert' : 'Mit dem lokalen Modell neu auswerten'"
        @click="emit('generate')">{{ state?.stale ? 'Aktualisieren' : 'Neu auswerten' }}</v-btn>
    </header>

    <div v-if="generating" class="digest__busy" aria-live="polite">
      <span class="skeleton" /><span class="skeleton skeleton--short" />
      <p>Die lokale KI wertet die Fakten aus – das kann einige Minuten dauern.</p>
    </div>

    <template v-else-if="content">
      <p v-if="content.headline" class="digest__headline">{{ content.headline }}</p>
      <ul v-if="content.highlights.length" class="digest__tiles">
        <li v-for="item in content.highlights" :key="item.fact_key + item.value">
          <button type="button" class="digest__tile" :disabled="!item.source"
            :title="item.source ? 'Beleg öffnen: ' + formatFilename(item.source.title) : ''" @click="open(item)">
            <span class="digest__label"><v-icon size="15">{{ icon(item.kind) }}</v-icon>{{ item.label }}</span>
            <strong class="digest__value" :class="{ 'is-text': item.value.length > 16 }">{{ item.value }}</strong>
            <span v-if="item.note" class="digest__note">{{ item.note }}</span>
          </button>
        </li>
      </ul>
      <div v-if="content.hints.length" class="digest__hints">
        <button v-for="hint in content.hints" :key="hint.fact_key + hint.text" type="button" class="digest__hint"
          :disabled="!hint.source" :title="hint.source ? 'Beleg öffnen: ' + formatFilename(hint.source.title) : ''"
          @click="open(hint)">{{ hint.text }}</button>
      </div>
    </template>

    <div v-else class="digest__start">
      <p>Die lokale KI liest alle Fakten dieses Dossiers und fasst das Wichtigste zusammen – jede Zahl mit Beleg.</p>
      <v-btn variant="tonal" size="small" prepend-icon="mdi-creation" @click="emit('generate')">Jetzt auswerten</v-btn>
    </div>

    <p v-if="error" class="digest__error" role="alert">{{ error }}</p>
  </section>
</template>

<script setup>
import { computed } from 'vue';
import { useDocumentTitles } from '../composables/useDocumentTitles.js';
import { digestMeta, sourceRow } from '../utils/caseFileFacts.js';

const props = defineProps({
  /** Antwort von GET /digest: { digest, stale, fact_count, created_at, can_generate }. */
  state: { type: Object, default: null },
  generating: { type: Boolean, default: false },
  error: { type: String, default: '' },
});
const emit = defineEmits(['generate', 'open']);
const { formatFilename } = useDocumentTitles();

const ICONS = { amount: 'mdi-currency-eur', date: 'mdi-calendar-outline', reference: 'mdi-numeric' };
const content = computed(() => props.state?.digest || null);
const meta = computed(() => digestMeta(props.state));

function icon(kind) {
  return ICONS[kind] || 'mdi-information-outline';
}
function open(item) {
  if (item.source) emit('open', sourceRow(item.source));
}
</script>

<style scoped>
.digest {
  display: grid; gap: 14px; padding: 18px 22px 20px; border-radius: 16px;
  background: rgba(var(--v-theme-on-surface), .045); border: 1px solid var(--line, rgba(var(--v-theme-on-surface), .08));
}
.digest--empty { gap: 10px; }
.digest__head { display: flex; align-items: center; gap: 8px; min-width: 0; }
.digest__head h2 { font-size: .95rem; font-weight: 650; }
.digest__spark { color: rgb(var(--v-theme-primary)); }
.digest__meta { font-size: .76rem; color: var(--muted); overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.digest__again { margin-left: auto; }
.digest__headline { font-size: 1.12rem; line-height: 1.55; color: rgb(var(--v-theme-on-surface)); max-width: 72ch; }
.digest__tiles {
  list-style: none; margin: 0; padding: 0; display: grid; gap: 12px;
  grid-template-columns: repeat(auto-fill, minmax(max(170px, calc((100% - 36px) / 4)), 1fr));
}
.digest__tile {
  display: grid; align-content: start; gap: 3px; width: 100%; height: 100%; padding: 12px 14px; text-align: left;
  border-radius: 12px; background: rgb(var(--v-theme-surface)); border: 1px solid var(--line, rgba(var(--v-theme-on-surface), .1));
  transition: border-color var(--pm-motion-fast, .15s) ease;
}
.digest__tile:not(:disabled):is(:hover, :focus-visible) { border-color: rgba(var(--v-theme-primary), .55); }
.digest__label { display: flex; align-items: center; gap: 5px; font-size: .76rem; color: var(--muted); min-width: 0; }
.digest__label .v-icon { flex: none; }
.digest__value {
  font-size: 1.35rem; font-weight: 650; letter-spacing: -.01em; line-height: 1.25; color: rgb(var(--v-theme-on-surface));
  font-variant-numeric: tabular-nums; overflow-wrap: anywhere;
}
/* Wortgruppen („innerhalb eines Monats“) kleiner, damit Zahlen herausstechen. */
.digest__value.is-text { font-size: 1.02rem; line-height: 1.35; padding-top: 2px; }
.digest__note { font-size: .78rem; line-height: 1.4; color: var(--muted); }
.digest__hints { display: flex; flex-wrap: wrap; gap: 8px; }
.digest__hint {
  padding: 4px 12px; border-radius: 999px; font-size: .8rem; line-height: 1.5; text-align: left;
  background: rgb(var(--v-theme-surface)); border: 1px solid var(--line, rgba(var(--v-theme-on-surface), .1));
  color: rgb(var(--v-theme-on-surface));
}
.digest__hint:not(:disabled):is(:hover, :focus-visible) { border-color: rgba(var(--v-theme-primary), .55); }
.digest__start { display: flex; flex-wrap: wrap; align-items: center; gap: 10px 16px; }
.digest__start p { flex: 1 1 320px; font-size: .86rem; color: var(--muted); line-height: 1.5; }
.digest__busy { display: grid; gap: 8px; }
.digest__busy p { font-size: .82rem; color: var(--muted); }
.digest__error { font-size: .82rem; color: rgb(var(--v-theme-error)); }
.skeleton {
  height: 14px; border-radius: 7px;
  background: linear-gradient(90deg, rgba(var(--v-theme-on-surface), .06) 25%, rgba(var(--v-theme-on-surface), .13) 50%, rgba(var(--v-theme-on-surface), .06) 75%);
  background-size: 200% 100%; animation: shimmer 1.6s ease-in-out infinite;
}
.skeleton--short { width: 60%; }
@keyframes shimmer { from { background-position: 200% 0; } to { background-position: -200% 0; } }
@media (prefers-reduced-motion: reduce) { .skeleton { animation: none; } }
</style>
