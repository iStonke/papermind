<template>
  <div class="background-panel">
    <SettingsInfoCard icon="mdi-progress-clock" title="Hintergrund">
      <template #subtitle>
        {{ summaryLabel }}
        <template v-if="nightWindow"> · Nachtfenster {{ nightWindow }}{{ night.skipped ? ' (ausgesetzt)' : '' }}</template>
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

    <div v-if="lanes.length" class="night-window" data-night-window>
      <div class="night-window__text">
        <div class="night-window__title">Nachtfenster</div>
        <div class="night-window__description">
          Schwere KI- und OCR-Arbeit, die auf „Nachts“ steht, läuft nur in diesem Zeitraum.
        </div>
        <div class="night-window__skip">
          <span v-if="nightSkipText" role="status">{{ nightSkipText }}</span>
          <button type="button" class="night-window__skip-btn" :disabled="skipSaving" @click="toggleNightSkip">
            {{ night.skipped ? 'Rückgängig' : night.open ? 'Für heute beenden' : 'Nächste Nacht aussetzen' }}
          </button>
        </div>
      </div>
      <div class="night-window__controls">
        <v-select
          :model-value="nightStart"
          :items="hourItems"
          item-title="label"
          item-value="value"
          :item-props="(item) => ({ disabled: item.value === nightEnd })"
          density="compact"
          variant="outlined"
          hide-details
          aria-label="Nachtfenster beginnt"
          class="night-window__select"
          :disabled="saving.night_start_hour"
          @update:model-value="(value) => saveSetting('night_start_hour', value)"
        />
        <span class="night-window__dash" aria-hidden="true">bis</span>
        <v-select
          :model-value="nightEnd"
          :items="hourItems"
          item-title="label"
          item-value="value"
          :item-props="(item) => ({ disabled: item.value === nightStart })"
          density="compact"
          variant="outlined"
          hide-details
          aria-label="Nachtfenster endet"
          class="night-window__select"
          :disabled="saving.night_end_hour"
          @update:model-value="(value) => saveSetting('night_end_hour', value)"
        />
      </div>
    </div>

    <div v-if="actionError" class="background-action-error" role="alert">
      <v-icon size="18">mdi-alert-circle-outline</v-icon>
      <span>{{ actionError }}</span>
    </div>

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
            <v-switch
              v-if="lane.key === 'wiki_lint' && lane.state !== 'off'"
              :model-value="wikiLintFix"
              class="lane-row__switch"
              color="primary"
              density="compact"
              hide-details
              inset
              :disabled="saving.wiki_lint_fix"
              label="Unbelegte Fakten gleich als veraltet markieren"
              @update:model-value="(value) => saveSetting('wiki_lint_fix', Boolean(value))"
            />
            <div class="lane-row__meta">
              <span v-if="lastLine(lane, now)" :class="{ 'lane-row__error': lane.last?.status === 'failed' }">
                {{ lastLine(lane, now) }}
              </span>
              <span v-if="lastLine(lane, now) && nextLine(lane, now)" class="lane-row__dot" aria-hidden="true">·</span>
              <span v-if="nextLine(lane, now)">{{ nextLine(lane, now) }}</span>
            </div>
            <div
              v-if="lane.schedule_options?.length || lane.can_run_now || lane.state === 'requested' || lane.has_history"
              class="lane-row__controls"
            >
              <v-select
                v-if="lane.schedule_options?.length"
                :model-value="lane.schedule_value"
                :items="lane.schedule_options"
                item-title="label"
                item-value="value"
                density="compact"
                variant="outlined"
                hide-details
                class="lane-row__select"
                :aria-label="`${lane.label}: Zeitplan`"
                :disabled="saving[lane.schedule_key]"
                @update:model-value="(value) => saveSetting(lane.schedule_key, value)"
              />
              <v-btn
                v-if="lane.can_run_now || lane.state === 'requested'"
                class="lane-row__run"
                variant="tonal"
                size="small"
                :loading="running[lane.key]"
                :disabled="lane.state === 'requested'"
                :aria-label="`${lane.label} jetzt ausführen`"
                @click="runNow(lane)"
              >
                <v-icon size="16" start>mdi-play</v-icon>
                {{ lane.state === 'requested' ? 'Angefordert' : 'Jetzt ausführen' }}
              </v-btn>
              <v-btn
                v-if="lane.has_history"
                class="lane-row__history-toggle"
                variant="text"
                size="small"
                :aria-expanded="String(openHistory === lane.key)"
                :aria-controls="`lane-history-${lane.key}`"
                @click="toggleHistory(lane.key)"
              >
                Verlauf
                <v-icon size="16" end>{{ openHistory === lane.key ? 'mdi-chevron-up' : 'mdi-chevron-down' }}</v-icon>
              </v-btn>
            </div>
            <div
              v-if="openHistory === lane.key"
              :id="`lane-history-${lane.key}`"
              class="lane-history"
              :data-history="lane.key"
            >
              <div v-if="historyLoading && !history.length" class="lane-history__empty">Verlauf wird geladen …</div>
              <div v-else-if="historyError" class="lane-history__empty lane-row__error">{{ historyError }}</div>
              <div v-else-if="!history.length" class="lane-history__empty">Noch keine Läufe aufgezeichnet.</div>
              <ol v-else class="lane-history__list">
                <li
                  v-for="(run, index) in history"
                  :key="`${run.finished_at}-${index}`"
                  class="lane-history__item"
                  :class="`lane-history__item--${run.status}`"
                >
                  <span class="lane-history__dot" aria-hidden="true" />
                  <span class="lane-history__when">{{ formatWhen(run.finished_at, now) }}</span>
                  <span class="lane-history__result">{{ runResult(run) }}</span>
                  <span class="lane-history__meta">
                    {{ [durationText(run.started_at, run.finished_at), run.trigger === 'manual' ? 'von Hand' : '']
                      .filter(Boolean).join(' · ') }}
                  </span>
                </li>
              </ol>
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
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue';
import SettingsInfoCard from './SettingsInfoCard.vue';
import { getBaseUrl } from '../api/client';
import { runBackupNow } from '../api/backup';
import { getBackgroundHistory, getBackgroundOverview, runBackgroundLane, setNightSkip } from '../api/system';
import { useSettingsStore } from '../stores/settings';
import {
  durationText, formatWhen, hourOptions, lastLine, nextLine, nightSkipLine, overviewLabel, runResult, stateLabel, stateTone as tone
} from '../utils/backgroundLanes';

const props = defineProps({
  active: { type: Boolean, default: false }
});
const emit = defineEmits(['open-category']);

// Der Worker gleicht ereignisgetriebene Läufe jede Minute ab; 10 s reichen für „läuft gerade“.
const POLL_MS = 10_000;
const settingsStore = useSettingsStore();
const lanes = ref([]);
const nightWindow = ref('');
const nightStart = ref(1);
const nightEnd = ref(6);
const night = ref({ open: false, skipped: false, nextAt: '' });
const skipSaving = ref(false);
const nightSkipText = computed(() => nightSkipLine(night.value));
const wikiLintFix = ref(true);
const actionError = ref('');
const saving = reactive({});
const running = reactive({});
const hourItems = hourOptions();
const openHistory = ref('');
const history = ref([]);
const historyLoading = ref(false);
const historyError = ref('');
const generatedAt = ref('');
const loading = ref(false);
const error = ref('');
const now = ref(new Date());
let pollTimer = 0;

const runs = computed(() => lanes.value.filter((lane) => lane.group !== 'maintenance'));
const maintenance = computed(() => lanes.value.filter((lane) => lane.group === 'maintenance'));
const summaryLabel = computed(() => overviewLabel(lanes.value));
const updatedLabel = computed(() => formatWhen(generatedAt.value, now.value));

function applyOverview(data) {
  lanes.value = Array.isArray(data?.lanes) ? data.lanes : [];
  nightWindow.value = data?.night_window || '';
  if (Number.isInteger(data?.night_start_hour)) nightStart.value = data.night_start_hour;
  if (Number.isInteger(data?.night_end_hour)) nightEnd.value = data.night_end_hour;
  night.value = { open: Boolean(data?.night_open), skipped: Boolean(data?.night_skipped), nextAt: data?.night_next_at || '' };
  if (typeof data?.wiki_lint_fix === 'boolean') wikiLintFix.value = data.wiki_lint_fix;
  generatedAt.value = data?.generated_at || '';
}

// Zeitpläne liegen im Einstellungsabschnitt „background“; danach die Übersicht neu laden,
// damit „Als Nächstes …“ sofort zum neuen Zeitplan passt.
async function saveSetting(key, value) {
  if (!key || saving[key]) return;
  saving[key] = true;
  actionError.value = '';
  try {
    await settingsStore.patchSettings(getBaseUrl(), { background: { [key]: value } });
    await refresh({ force: true });
  } catch (err) {
    actionError.value = err?.message || 'Zeitplan konnte nicht gespeichert werden.';
  } finally {
    saving[key] = false;
  }
}

// Einmalig aussetzen: Die Nacht bestimmt der Server, danach gilt das Fenster von selbst wieder.
async function toggleNightSkip() {
  if (skipSaving.value) return;
  skipSaving.value = true;
  actionError.value = '';
  try {
    applyOverview(await setNightSkip(!night.value.skipped));
    now.value = new Date();
  } catch (err) {
    actionError.value = err?.message || 'Das Nachtfenster konnte nicht geändert werden.';
  } finally {
    skipSaving.value = false;
  }
}

// Verlauf eines Laufs aufklappen; beim Pollen wird er mit aktualisiert.
async function loadHistory(key) {
  historyLoading.value = true;
  try {
    const data = await getBackgroundHistory(key);
    if (openHistory.value !== key) return;
    history.value = Array.isArray(data?.runs) ? data.runs : [];
    historyError.value = '';
  } catch (err) {
    if (openHistory.value === key) historyError.value = err?.message || 'Verlauf konnte nicht geladen werden.';
  } finally {
    historyLoading.value = false;
  }
}

function toggleHistory(key) {
  if (openHistory.value === key) {
    openHistory.value = '';
    return;
  }
  openHistory.value = key;
  history.value = [];
  historyError.value = '';
  loadHistory(key);
}

async function runNow(lane) {
  if (running[lane.key]) return;
  running[lane.key] = true;
  actionError.value = '';
  try {
    if (lane.key === 'backup') {
      await runBackupNow();
      await refresh({ force: true });
    } else {
      applyOverview(await runBackgroundLane(lane.key));
      now.value = new Date();
    }
  } catch (err) {
    actionError.value = err?.message || `${lane.label} konnte nicht gestartet werden.`;
  } finally {
    running[lane.key] = false;
  }
}

async function refresh({ force = false } = {}) {
  if (loading.value && !force) return;
  loading.value = true;
  try {
    applyOverview(await getBackgroundOverview());
    error.value = '';
    if (openHistory.value) loadHistory(openHistory.value);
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

.night-window {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 12px 14px;
  border: 1px solid rgba(var(--v-theme-on-surface), 0.1);
  border-radius: 14px;
  background: rgba(var(--v-theme-primary), 0.045);
}

.night-window__text {
  flex: 1;
  min-width: 0;
}

.night-window__title {
  font-size: 0.94rem;
  font-weight: 600;
}

.night-window__description {
  margin-top: 2px;
  font-size: 0.8rem;
  line-height: 1.4;
  opacity: 0.72;
}

.night-window__skip {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2px 10px;
  margin-top: 6px;
  font-size: 0.8rem;
  line-height: 1.4;
}

.night-window__skip-btn {
  padding: 2px 0;
  border: 0;
  background: none;
  color: rgb(var(--v-theme-primary));
  font: inherit;
  font-weight: 600;
  cursor: pointer;
}

.night-window__skip-btn:hover:not(:disabled) { text-decoration: underline; }
.night-window__skip-btn:disabled { opacity: 0.5; cursor: default; }
.night-window__skip-btn:focus-visible { outline: 2px solid rgb(var(--v-theme-primary)); outline-offset: 2px; border-radius: 4px; }

.night-window__controls {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 0 0 auto;
}

.night-window__select {
  width: 104px;
}

.night-window__dash {
  font-size: 0.82rem;
  opacity: 0.7;
}

.background-action-error {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border-radius: 10px;
  font-size: 0.84rem;
  color: rgb(var(--v-theme-error));
  background: rgba(var(--v-theme-error), 0.08);
}

.lane-row__controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-top: 9px;
}

.lane-row__select {
  flex: 0 1 220px;
  min-width: 170px;
}

.lane-row__controls:empty {
  display: none;
}

.lane-row__select :deep(.v-field__input) {
  font-size: 0.84rem;
  min-height: 34px;
  padding-top: 4px;
  padding-bottom: 4px;
}

.lane-row__history-toggle {
  text-transform: none;
  letter-spacing: 0;
  color: rgba(var(--v-theme-on-surface), 0.72);
}

.lane-history {
  margin-top: 10px;
  padding: 8px 10px;
  border-radius: 10px;
  background: rgba(var(--v-theme-on-surface), 0.035);
}

.lane-history__empty {
  font-size: 0.8rem;
  opacity: 0.75;
}

.lane-history__list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 5px;
  max-height: 260px;
  overflow-y: auto;
}

.lane-history__item {
  display: grid;
  grid-template-columns: 9px 112px minmax(0, 1fr) auto;
  align-items: baseline;
  column-gap: 8px;
  font-size: 0.78rem;
  line-height: 1.4;
}

.lane-history__dot {
  width: 7px;
  height: 7px;
  border-radius: 999px;
  align-self: center;
  background: #3fae6a;
}

.lane-history__item--failed .lane-history__dot {
  background: rgb(var(--v-theme-error));
}

.lane-history__item--skipped .lane-history__dot {
  background: rgba(var(--v-theme-on-surface), 0.35);
}

.lane-history__when {
  opacity: 0.72;
  white-space: nowrap;
}

.lane-history__result {
  min-width: 0;
  word-break: break-word;
}

.lane-history__item--failed .lane-history__result {
  color: rgb(var(--v-theme-error));
}

.lane-history__meta {
  opacity: 0.6;
  white-space: nowrap;
}

.lane-row__run {
  text-transform: none;
  letter-spacing: 0;
}

.lane-row__switch {
  margin-top: 4px;
}

.lane-row__switch :deep(.v-label) {
  font-size: 0.8rem;
  opacity: 0.82;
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

@container (max-width: 620px) {
  .lane-row {
    flex-wrap: wrap;
  }

  .lane-row__link {
    margin-left: 23px;
  }

  .night-window {
    flex-wrap: wrap;
  }
}
</style>
