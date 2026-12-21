<template>
  <!-- Ablauf des Briefings: Lesen → Entnehmen → Prüfen → Schreiben, mit echten Zahlen. -->
  <div class="stages" :class="{ 'is-quiet': quiet }">
    <ol class="stages__row">
      <li v-for="(stage, index) in stages" :key="stage.key" class="stages__step" :class="'is-' + stage.state"
        :aria-current="stage.state === 'active' ? 'step' : null">
        <span v-if="index" class="stages__link" aria-hidden="true" />
        <span class="stages__dot" aria-hidden="true">
          <v-icon v-if="stage.state === 'done'" size="12">mdi-check</v-icon>
        </span>
        <span class="stages__text">
          <span class="stages__label">{{ stage.label }}</span>
          <span class="stages__value">{{ stage.value }} <small>{{ stage.sub }}</small></span>
          <button v-if="stage.rejected" type="button" class="stages__rejected" :aria-expanded="rejectedOpen"
            @click="emit('toggle-rejected')">
            {{ stage.rejected }} verworfen<v-icon size="14">{{ rejectedOpen ? 'mdi-chevron-up' : 'mdi-chevron-down' }}</v-icon>
          </button>
        </span>
      </li>
    </ol>
    <p v-if="caption" class="stages__caption" role="status" aria-live="polite">
      <v-progress-circular indeterminate size="12" width="2" />
      <span>{{ caption.text }}<small v-if="caption.detail"> {{ caption.detail }}</small></span>
    </p>
  </div>
</template>

<script setup>
import { computed } from 'vue';

const props = defineProps({
  /** Aus ``briefingStages``. */
  stages: { type: Array, required: true },
  /** Beschreibung des laufenden Schritts (``briefingStatus``), sonst null. */
  caption: { type: Object, default: null },
  rejectedOpen: { type: Boolean, default: false },
});
const emit = defineEmits(['toggle-rejected']);
// Ohne laufenden Schritt steht die Kette ruhig und klein als Zusammenfassung da.
const quiet = computed(() => !props.caption);
</script>

<style scoped>
.stages { display: grid; gap: 10px; }
.stages__row { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); list-style: none; padding: 0; margin: 0; }
.stages__step { position: relative; display: flex; align-items: flex-start; gap: 9px; min-width: 0; padding-right: 10px; }
.stages__link {
  position: absolute; top: 9px; right: calc(100% - 2px); width: 22px; height: 2px; border-radius: 1px;
  background: rgba(var(--v-theme-on-surface), .12);
}
.stages__step { padding-left: 24px; }
.stages__step:first-child { padding-left: 0; }
.stages__step.is-done .stages__link, .stages__step.is-active .stages__link { background: rgba(var(--v-theme-primary), .45); }
.stages__dot {
  position: relative; flex: none; display: grid; place-items: center; width: 20px; height: 20px; border-radius: 50%;
  border: 2px solid rgba(var(--v-theme-on-surface), .18); color: rgb(var(--v-theme-on-primary));
  transition: background-color var(--pm-motion-base, .25s) ease, border-color var(--pm-motion-base, .25s) ease;
}
.stages__step.is-done .stages__dot { background: rgb(var(--v-theme-primary)); border-color: rgb(var(--v-theme-primary)); }
.stages__step.is-active .stages__dot { border-color: rgb(var(--v-theme-primary)); }
.stages__step.is-active .stages__dot::after {
  content: ''; position: absolute; inset: 3px; border-radius: 50%; background: rgb(var(--v-theme-primary));
  animation: stages-pulse 1.4s ease-in-out infinite;
}
.stages__step.is-active .stages__dot::before {
  content: ''; position: absolute; inset: -6px; border-radius: 50%; border: 2px solid rgba(var(--v-theme-primary), .35);
  animation: stages-ring 1.4s ease-out infinite;
}
.stages__step.is-waiting .stages__dot { border-color: rgba(var(--v-theme-primary), .6); border-style: dashed; }
.stages__text { display: grid; gap: 1px; min-width: 0; }
.stages__label { font-size: .72rem; font-weight: 600; letter-spacing: .05em; text-transform: uppercase; color: var(--muted); }
.stages__value {
  font-size: 1.05rem; font-weight: 650; font-variant-numeric: tabular-nums; color: rgb(var(--v-theme-on-surface));
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.stages__value small { font-size: .78rem; font-weight: 500; color: var(--muted); }
.stages__step.is-pending .stages__value { color: var(--muted); font-weight: 500; }
.stages__rejected {
  justify-self: start; display: inline-flex; align-items: center; gap: 2px; padding: 0; font: inherit; font-size: .78rem;
  font-weight: 600; color: rgb(var(--v-theme-error)); cursor: pointer;
}
.stages__rejected:hover, .stages__rejected:focus-visible { text-decoration: underline; }
.stages__caption { display: flex; align-items: center; gap: 8px; font-size: .84rem; color: rgb(var(--v-theme-on-surface)); }
.stages__caption small { color: var(--muted); font-size: .78rem; }
.stages__caption .v-progress-circular { color: rgb(var(--v-theme-primary)); flex: none; }
/* Ruhig: nach dem Lauf als schmale Zusammenfassung. */
.stages.is-quiet .stages__value { font-size: .92rem; }
.stages.is-quiet .stages__dot { width: 16px; height: 16px; }
.stages.is-quiet .stages__link { top: 7px; }
@keyframes stages-pulse { 0%, 100% { transform: scale(.65); opacity: .7; } 50% { transform: scale(1); opacity: 1; } }
@keyframes stages-ring { from { transform: scale(.7); opacity: 1; } to { transform: scale(1.25); opacity: 0; } }
@media (max-width: 720px) {
  .stages__row { grid-template-columns: repeat(2, minmax(0, 1fr)); row-gap: 12px; }
  .stages__step:nth-child(3) { padding-left: 0; }
  .stages__step:nth-child(3) .stages__link { display: none; }
}
@media (prefers-reduced-motion: reduce) {
  .stages__step.is-active .stages__dot::after, .stages__step.is-active .stages__dot::before { animation: none; }
  .stages__dot { transition: none; }
}
</style>
