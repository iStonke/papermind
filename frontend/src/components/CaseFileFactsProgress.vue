<template>
  <!-- Fortschritt nach „Jetzt auswerten“: Balken, Restzeit und Stand je Dokument. -->
  <section class="cf-progress" aria-label="Fortschritt der Auswertung" aria-live="polite">
    <div class="cf-progress__head">
      <span class="cf-progress__label">{{ summary.label }}</span>
      <span v-if="summary.eta" class="cf-progress__eta">{{ summary.eta }}</span>
    </div>
    <v-progress-linear :model-value="summary.value" color="primary" bg-color="on-surface" bg-opacity=".1" height="6" rounded />
    <p v-if="summary.waiting" class="cf-progress__waiting" :class="{ 'is-stalled': summary.stalled }">
      <v-icon v-if="summary.stalled" size="15">mdi-alert-circle-outline</v-icon>{{ summary.waiting }}
    </p>
    <ul class="cf-progress__items">
      <li v-for="item in shown" :key="item.id" :class="'is-' + item.state" :title="item.error || undefined">
        <v-progress-circular v-if="item.state === 'running'" indeterminate size="15" width="2" class="cf-progress__icon" />
        <v-icon v-else size="16" class="cf-progress__icon">{{ PROGRESS_ICONS[item.state] }}</v-icon>
        <span class="cf-progress__title">{{ formatFilename(item.title) }}</span>
        <small>{{ progressItemText(item, now) }}</small>
      </li>
    </ul>
    <p v-if="hidden" class="cf-progress__more">und {{ hidden }} weitere</p>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, ref } from 'vue';
import { useDocumentTitles } from '../composables/useDocumentTitles.js';
import { PROGRESS_ICONS, progressItemText, progressSummary } from '../utils/caseFileFacts.js';

const props = defineProps({
  progress: { type: Object, required: true },
  /** Höchstens so viele Dokumente zeigen (laufende und wartende zuerst). */
  limit: { type: Number, default: 6 },
});
const { formatFilename } = useDocumentTitles();
const summary = computed(() => progressSummary(props.progress));
const shown = computed(() => props.progress.items.slice(0, props.limit));
const hidden = computed(() => Math.max(props.progress.items.length - props.limit, 0));
// „läuft seit … Min.“ weiterzählen, auch zwischen zwei Abfragen.
const now = ref(Date.now());
const timer = setInterval(() => { now.value = Date.now(); }, 15000);
onBeforeUnmount(() => clearInterval(timer));
</script>

<style scoped>
.cf-progress { display: grid; gap: 10px; width: min(100%, 520px); margin: 0 auto; text-align: left; }
.cf-progress__head { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; font-size: .85rem; }
.cf-progress__label { font-weight: 600; color: var(--ink); }
.cf-progress__eta, .cf-progress__waiting, .cf-progress__more { color: var(--muted); font-size: .8rem; }
.cf-progress__waiting { display: flex; align-items: flex-start; gap: 6px; margin-top: -2px; }
.cf-progress__waiting.is-stalled { color: rgb(var(--v-theme-warning)); }
.cf-progress__waiting .v-icon { flex: none; margin-top: 1px; }
.cf-progress__items { display: grid; margin: 4px 0 0; padding: 0; list-style: none; border-top: 1px solid var(--line); }
.cf-progress__items li {
  display: flex; align-items: center; gap: 10px; min-width: 0; padding: 9px 2px;
  border-bottom: 1px solid var(--line); font-size: .86rem;
}
.cf-progress__icon { flex: none; color: var(--muted); }
.is-running .cf-progress__icon { color: rgb(var(--v-theme-primary)); }
.is-ok .cf-progress__icon { color: rgb(var(--v-theme-success)); }
.is-failed .cf-progress__icon, .is-failed small { color: rgb(var(--v-theme-error)); }
.cf-progress__title { flex: 1; min-width: 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.is-open .cf-progress__title { color: var(--muted); }
.cf-progress__items small { flex: none; color: var(--muted); font-size: .78rem; }
.is-running small { color: var(--ink); }
</style>
