<template>
  <!-- „Stand der Dinge“: lokale KI-Zusammenfassung des Dossiers. -->
  <section v-if="visible" class="status" :class="{ 'status--busy': generating }" aria-labelledby="status-title">
    <header class="status-head">
      <v-icon size="18" class="status-icon">mdi-creation</v-icon>
      <h2 id="status-title">Stand der Dinge</h2>
      <v-btn
        v-if="state?.summary && !generating" class="status-refresh" icon="mdi-refresh" variant="text" size="small"
        aria-label="Neu erstellen" title="Neu erstellen" @click="emit('generate')"
      />
    </header>

    <div v-if="generating" class="status-busy" aria-live="polite">
      <span class="skeleton" /><span class="skeleton" /><span class="skeleton skeleton--short" />
      <p>Wird lokal erstellt – das kann einige Minuten dauern.
        <button type="button" class="status-link" @click="emit('cancel')">Abbrechen</button></p>
    </div>

    <template v-else-if="state?.summary">
      <p class="status-summary">{{ state.summary }}</p>
      <!-- Geprüfte Kernwerte aus dem Briefing; ein Klick öffnet den Beleg im Dokument. -->
      <ul v-if="highlights.length" class="status-values" aria-label="Wichtige Werte mit Beleg">
        <li v-for="item in highlights" :key="item.key">
          <button type="button" :disabled="!item.row" :title="item.row ? 'Beleg im Dokument zeigen' : null"
            @click="emit('open-value', item.row)">
            <span>{{ item.label }}</span><strong>{{ item.value }}</strong>
          </button>
        </li>
      </ul>
      <footer class="status-foot">
        <span>{{ sourceLabel }} · {{ ageLabel }}</span>
        <span v-if="state.stale" class="status-stale">
          {{ state.new_documents ? newLabel : 'Inhalte geändert' }} – {{ refreshLabel }}
        </span>
      </footer>
    </template>

    <div v-else-if="state?.can_generate" class="status-empty">
      <p>Eine kurze Zusammenfassung, worum es geht und was zuletzt passiert ist – lokal erstellt, deine Dokumente verlassen das Gerät nicht.</p>
      <v-btn variant="tonal" size="small" prepend-icon="mdi-creation" @click="emit('generate')">Stand der Dinge erstellen</v-btn>
    </div>

    <p v-if="(generationError || loadError) && !generating" class="status-error" role="alert">
      {{ generationError || loadError }}
      <button type="button" class="status-link" @click="emit(generationError ? 'generate' : 'reload')">Erneut versuchen</button>
    </p>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, ref } from 'vue';

const props = defineProps({
  state: { type: Object, default: null },
  generating: Boolean,
  loadError: { type: String, default: '' },
  generationError: { type: String, default: '' },
  /** Kernwerte aus dem Briefing (``keyValues``). */
  highlights: { type: Array, default: () => [] },
});
const emit = defineEmits(['reload', 'generate', 'cancel', 'open-value']);

const now = ref(Date.now());
const clock = setInterval(() => { now.value = Date.now(); }, 60_000);
onBeforeUnmount(() => clearInterval(clock));
const visible = computed(() => props.generating || props.state?.summary || props.state?.can_generate || props.loadError);

const sourceLabel = computed(() => {
  const count = props.state?.source_count || 0;
  return count === 1 ? 'Aus 1 Dokument' : `Aus ${count} Dokumenten`;
});

// Nachts (Standard) erstellt der Worker erst im Nachtfenster neu, sonst kurz nach Änderungen.
const refreshLabel = computed(() => ({
  immediate: 'wird automatisch aktualisiert',
  off: '„Neu erstellen“ aktualisiert'
}[props.state?.schedule] || 'wird nachts automatisch aktualisiert'));
const newLabel = computed(() => {
  const count = props.state?.new_documents || 0;
  return count === 1 ? '1 neues Dokument' : `${count} neue Dokumente`;
});
const ageLabel = computed(() => {
  const created = Date.parse(props.state?.created_at || '');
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
.status-values { display: flex; flex-wrap: wrap; gap: 8px; list-style: none; padding: 0; margin: 12px 0 0; }
.status-values button {
  display: inline-flex; align-items: baseline; gap: 7px; padding: 6px 12px; border-radius: 10px; font: inherit;
  background: rgba(var(--v-theme-surface), .7); border: 1px solid rgba(var(--v-theme-on-surface), .09);
  cursor: pointer; transition: border-color var(--pm-motion-fast, .15s) ease;
}
.status-values button:is(:hover, :focus-visible):not(:disabled) { border-color: rgba(var(--v-theme-primary), .5); }
.status-values button:disabled { cursor: default; }
.status-values span { font-size: .76rem; color: var(--muted); }
.status-values strong {
  font-size: .9rem; font-weight: 650; font-variant-numeric: tabular-nums; color: rgb(var(--v-theme-on-surface));
}
@media (prefers-reduced-motion: reduce) { .status-values button { transition: none; } }
.status {
  position: relative; isolation: isolate; overflow: hidden;
  margin-bottom: 26px; padding: 16px 18px 14px;
  border: 1px solid var(--line, rgba(var(--v-theme-on-surface), .12)); border-radius: 16px;
  background: linear-gradient(var(--wash), var(--wash)), rgb(var(--v-theme-surface));
}
.status::before {
  content: '';
  position: absolute;
  inset: -32% -12%;
  z-index: -1;
  pointer-events: none;
  background:
    radial-gradient(ellipse at 36% 44%, color-mix(in srgb, rgb(var(--v-theme-primary)) 30%, transparent), transparent 66%),
    radial-gradient(ellipse at 70% 56%, color-mix(in srgb, var(--accent) 27%, transparent), transparent 64%);
  opacity: .55;
}
@media (prefers-reduced-motion: no-preference) {
  .status:not(.pm-no-animations *)::before { animation: status-glow-pulse 8s ease-in-out infinite; }
}
@keyframes status-glow-pulse {
  0%, 74%, 100% { opacity: .28; transform: scale(.96); }
  24% { opacity: 1; transform: scale(1.06); }
}
.status-head { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; }
.status-head h2 { flex: 1; font-size: 1rem; font-weight: 620; }
.status-icon { color: var(--ink); }
.status-refresh { margin: -6px -8px -6px 0; color: var(--muted); }
.status-summary { font-size: .93rem; line-height: 1.65; overflow-wrap: anywhere; }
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
