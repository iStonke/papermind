<template>
  <div class="background-panel">
    <SettingsInfoCard icon="mdi-progress-clock" title="Hintergrund">
      <template #subtitle>
        {{ summaryLabel }}
        <template v-if="nightWindow"> · Nachtfenster {{ nightWindow }}</template>
        <template v-if="updatedLabel"> · aktualisiert {{ updatedLabel }}</template>
      </template>
      <template #actions>
        <v-btn
          icon
          variant="text"
          size="small"
          title="Aktualisieren"
          aria-label="Hintergrundläufe aktualisieren"
          :loading="loading"
          @click="refresh"
        >
          <v-icon size="18">mdi-refresh</v-icon>
        </v-btn>
      </template>
    </SettingsInfoCard>

    <p class="background-intro">
      Was PaperMind ohne dein Zutun erledigt – wann es zuletzt lief, mit welchem Ergebnis und wann es wieder dran ist.
    </p>

    <div v-if="!lanes.length && loading" class="background-state">
      <v-progress-circular indeterminate size="22" width="2" />
      <span>Hintergrundläufe werden geladen …</span>
    </div>

    <div v-else-if="!lanes.length && error" class="background-state background-state--error">
      <v-icon size="20">mdi-alert-circle-outline</v-icon>
      <span>{{ error }}</span>
    </div>

    <template v-else>
      <div class="lane-list">
        <div
          v-for="lane in runs"
          :key="lane.key"
          class="lane-row"
          :class="`lane-row--${tone(lane.state)}`"
          :data-lane="lane.key"
        >
          <div class="lane-row__lamp" :title="stateLabel(lane.state)" />
          <div class="lane-row__main">
            <div class="lane-row__top">
              <span class="lane-row__title">{{ lane.label }}</span>
              <span class="lane-row__state">{{ stateLabel(lane.state) }}</span>
              <span v-if="lane.schedule" class="lane-row__schedule">{{ lane.schedule }}</span>
            </div>
            <div class="lane-row__description">{{ lane.description }}</div>
            <div class="lane-row__meta">
              <span v-if="lastLine(lane, now)" :class="{ 'lane-row__error': lane.last?.status === 'failed' }">
                {{ lastLine(lane, now) }}
              </span>
              <span v-if="lastLine(lane, now) && nextLine(lane, now)" class="lane-row__dot" aria-hidden="true">·</span>
              <span v-if="nextLine(lane, now)">{{ nextLine(lane, now) }}</span>
            </div>
          </div>
          <v-btn
            v-if="lane.settings_category"
            class="lane-row__link"
            variant="text"
            size="small"
            :aria-label="`${lane.label}: zu den Einstellungen ${lane.settings_label}`"
            @click="emit('open-category', lane.settings_category)"
          >
            {{ lane.settings_label }}
            <v-icon size="16" end>mdi-chevron-right</v-icon>
          </v-btn>
        </div>
      </div>

      <div v-for="lane in maintenance" :key="lane.key" class="lane-maintenance" :class="`lane-row--${tone(lane.state)}`">
        <div class="lane-row__lamp lane-row__lamp--small" :title="stateLabel(lane.state)" />
        <div class="lane-maintenance__text">
          <span class="lane-maintenance__title">{{ lane.label }}</span>
          <span> · {{ lastLine(lane, now) }}</span>
          <div class="lane-maintenance__description">{{ lane.description }}</div>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import SettingsInfoCard from './SettingsInfoCard.vue';
import { getBackgroundOverview } from '../api/system';
import { formatWhen, lastLine, nextLine, overviewLabel, stateLabel, stateTone as tone } from '../utils/backgroundLanes';

const props = defineProps({
  active: { type: Boolean, default: false }
});
const emit = defineEmits(['open-category']);

// Der Worker gleicht ereignisgetriebene Läufe jede Minute ab; 10 s reichen für „läuft gerade“.
const POLL_MS = 10_000;
const lanes = ref([]);
const nightWindow = ref('');
const generatedAt = ref('');
const loading = ref(false);
const error = ref('');
const now = ref(new Date());
let pollTimer = 0;

const runs = computed(() => lanes.value.filter((lane) => lane.group !== 'maintenance'));
const maintenance = computed(() => lanes.value.filter((lane) => lane.group === 'maintenance'));
const summaryLabel = computed(() => overviewLabel(lanes.value));
const updatedLabel = computed(() => formatWhen(generatedAt.value, now.value));

async function refresh() {
  if (loading.value) return;
  loading.value = true;
  try {
    const data = await getBackgroundOverview();
    lanes.value = Array.isArray(data?.lanes) ? data.lanes : [];
    nightWindow.value = data?.night_window || '';
    generatedAt.value = data?.generated_at || '';
    error.value = '';
  } catch (err) {
    error.value = err?.message || 'Hintergrundläufe konnten nicht geladen werden.';
  } finally {
    now.value = new Date();
    loading.value = false;
  }
}

function startPolling() {
  stopPolling();
  refresh();
  pollTimer = window.setInterval(refresh, POLL_MS);
}

function stopPolling() {
  if (pollTimer) {
    window.clearInterval(pollTimer);
    pollTimer = 0;
  }
}

watch(
  () => props.active,
  (active) => {
    if (active) startPolling();
    else stopPolling();
  },
  { immediate: true }
);

onBeforeUnmount(stopPolling);
</script>

<style scoped>
.background-panel {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.background-panel :deep(.settings-info-card) {
  margin-bottom: 0;
}

.background-intro {
  margin: 0 2px 4px;
  font-size: 0.86rem;
  line-height: 1.45;
  color: rgba(var(--v-theme-on-surface), 0.7);
}

.background-state {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 22px 4px;
  font-size: 0.9rem;
  opacity: 0.82;
}

.background-state--error {
  color: rgb(var(--v-theme-error));
}

.lane-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.lane-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 10px 12px 14px;
  border: 1px solid rgba(var(--v-theme-on-surface), 0.1);
  border-radius: 14px;
  background: rgba(var(--v-theme-on-surface), 0.025);
}

.lane-row__lamp {
  width: 11px;
  height: 11px;
  border-radius: 999px;
  flex: 0 0 auto;
  align-self: flex-start;
  margin-top: 5px;
  background: rgba(var(--v-theme-on-surface), 0.3);
  box-shadow: 0 0 0 4px rgba(var(--v-theme-on-surface), 0.06);
}

.lane-row__lamp--small {
  width: 9px;
  height: 9px;
  margin-top: 4px;
}

.lane-row--ok .lane-row__lamp {
  background: #3fae6a;
  box-shadow: 0 0 0 4px rgba(63, 174, 106, 0.14);
}

.lane-row--active .lane-row__lamp {
  background: rgb(var(--v-theme-primary));
  box-shadow: 0 0 0 4px rgba(var(--v-theme-primary), 0.16);
  animation: lane-pulse 1.6s ease-in-out infinite;
}

.lane-row--warning .lane-row__lamp {
  background: #f0a020;
  box-shadow: 0 0 0 4px rgba(240, 160, 32, 0.16);
}

.lane-row--error .lane-row__lamp {
  background: rgb(var(--v-theme-error));
  box-shadow: 0 0 0 4px rgba(var(--v-theme-error), 0.14);
}

@keyframes lane-pulse {
  50% { box-shadow: 0 0 0 7px rgba(var(--v-theme-primary), 0.06); }
}

@media (prefers-reduced-motion: reduce) {
  .lane-row--active .lane-row__lamp { animation: none; }
}

.lane-row__main {
  min-width: 0;
  flex: 1;
}

.lane-row__top {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  column-gap: 10px;
  row-gap: 2px;
}

.lane-row__title {
  font-size: 0.96rem;
  font-weight: 600;
  color: rgb(var(--v-theme-on-surface));
}

.lane-row__state {
  font-size: 0.75rem;
  font-weight: 600;
  opacity: 0.62;
}

.lane-row__schedule {
  font-size: 0.72rem;
  padding: 1px 8px;
  border-radius: 999px;
  background: rgba(var(--v-theme-on-surface), 0.06);
  color: rgba(var(--v-theme-on-surface), 0.7);
}

.lane-row__description {
  margin-top: 2px;
  font-size: 0.82rem;
  line-height: 1.4;
  opacity: 0.72;
}

.lane-row__meta {
  margin-top: 5px;
  font-size: 0.78rem;
  line-height: 1.4;
  color: rgba(var(--v-theme-on-surface), 0.78);
  word-break: break-word;
}

.lane-row__dot {
  margin: 0 6px;
  opacity: 0.5;
}

.lane-row__error {
  color: rgb(var(--v-theme-error));
}

.lane-row__link {
  flex: 0 0 auto;
  align-self: center;
  text-transform: none;
  letter-spacing: 0;
  color: rgba(var(--v-theme-on-surface), 0.72);
}

.lane-maintenance {
  display: flex;
  gap: 10px;
  margin-top: 4px;
  padding: 8px 14px;
  font-size: 0.8rem;
  color: rgba(var(--v-theme-on-surface), 0.72);
}

.lane-maintenance__title {
  font-weight: 600;
}

.lane-maintenance__description {
  margin-top: 2px;
  font-size: 0.76rem;
  opacity: 0.8;
}

@container (max-width: 560px) {
  .lane-row {
    flex-wrap: wrap;
  }

  .lane-row__link {
    margin-left: 23px;
  }
}
</style>
