<template>
  <div class="quick-editor">
    <div class="quick-editor__row quick-editor__row--fixed">
      <v-icon size="18">mdi-view-dashboard-outline</v-icon>
      <span>Übersicht</span>
      <span class="quick-editor__fixed-note">Immer zuerst</span>
    </div>
    <ul ref="listRef" class="quick-editor__list">
      <li v-for="(key, index) in order" :key="key" class="quick-editor__row">
        <button
          type="button"
          class="quick-editor__grip"
          title="Ziehen oder Pfeiltasten zum Verschieben"
          :aria-label="`${sidebarQuickAction(key).label} verschieben, Position ${index + 1} von ${order.length}`"
          @keydown.up.prevent.stop="move(index, index - 1, $event)"
          @keydown.down.prevent.stop="move(index, index + 1, $event)"
        >
          <v-icon size="18">mdi-drag-vertical</v-icon>
        </button>
        <label class="quick-editor__label">
          <v-icon size="18">{{ sidebarQuickAction(key).icon }}</v-icon>
          <span>{{ sidebarQuickAction(key).label }}</span>
          <input
            type="checkbox"
            :checked="enabled.has(key)"
            :disabled="limitReached && !enabled.has(key)"
            @change="toggle(key, $event.target.checked)"
          >
        </label>
      </li>
    </ul>
    <div class="quick-editor__status" role="status">
      {{ enabled.size }} von {{ SIDEBAR_QUICK_ACTION_LIMIT }} ausgewählt
    </div>
  </div>
</template>

<script setup>
import Sortable from 'sortablejs';
import { computed, nextTick, ref, watch } from 'vue';

import { getBaseUrl } from '../api/client.js';
import { notifyError } from '../stores/notifications';
import { useSettingsStore } from '../stores/settings.js';
import {
  buildSidebarQuickActionsPatch,
  SIDEBAR_QUICK_ACTION_KEYS,
  SIDEBAR_QUICK_ACTION_LIMIT,
} from '../utils/settingsApi.js';
import { sidebarQuickAction } from '../utils/sidebarQuickActions.js';

const settingsStore = useSettingsStore();
const listRef = ref(null);
const order = ref([]);
const enabled = ref(new Set());
const limitReached = computed(() => enabled.value.size >= SIDEBAR_QUICK_ACTION_LIMIT);
let saving = false;

function loadSaved() {
  const saved = settingsStore.settings.ui.sidebar_quick_actions;
  enabled.value = new Set(saved);
  order.value = [...saved, ...SIDEBAR_QUICK_ACTION_KEYS.filter((key) => !enabled.value.has(key))];
}
loadSaved();

const selection = () => order.value.filter((key) => enabled.value.has(key));

// Schnelle Folgeänderungen während des Speicherns werden danach nachgezogen.
async function persist() {
  if (saving) return;
  saving = true;
  try {
    let sent;
    do {
      sent = selection().join();
      await settingsStore.patchSettings(getBaseUrl(), buildSidebarQuickActionsPatch(selection()));
    } while (sent !== selection().join());
  } catch (error) {
    loadSaved();
    notifyError(error, 'Schnellaktionen konnten nicht gespeichert werden.');
  } finally {
    saving = false;
  }
}

function toggle(key, checked) {
  const next = new Set(enabled.value);
  if (checked) next.add(key);
  else next.delete(key);
  enabled.value = next;
  void persist();
}

async function move(from, to, event) {
  if (to < 0 || to >= order.value.length || from === to) return;
  const grip = event?.currentTarget;
  const next = [...order.value];
  next.splice(to, 0, ...next.splice(from, 1));
  order.value = next;
  void persist();
  await nextTick();
  grip?.focus();
}

watch(listRef, (list, _, onCleanup) => {
  if (!list) return;
  const sortable = Sortable.create(list, {
    handle: '.quick-editor__grip',
    animation: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 150,
    forceFallback: true,
    fallbackTolerance: 4,
    onEnd({ from, item, oldIndex, newIndex }) {
      if (oldIndex === newIndex) return;
      // DOM-Reihenfolge von Vue wiederherstellen, bevor sich das Modell ändert.
      const siblings = [...from.children].filter((child) => child !== item);
      from.insertBefore(item, siblings[oldIndex] ?? null);
      void move(oldIndex, newIndex);
    },
  });
  onCleanup(() => sortable.destroy());
}, { flush: 'post' });
</script>

<style scoped>
/* Läuft auch im Einstellungsdialog, dort fehlen die --pm-*-Tokens. */
.quick-editor {
  width: 100%;
  color: rgb(var(--v-theme-on-surface));
}

.quick-editor__list {
  margin: 0;
  padding: 0;
  list-style: none;
}

.quick-editor__row {
  display: flex;
  align-items: center;
  gap: 4px;
  min-height: 36px;
}

.quick-editor__row--fixed {
  gap: 10px;
  padding-inline-start: 28px;
  font-size: 0.875rem;
}

.quick-editor__fixed-note {
  margin-inline-start: auto;
  font-size: 0.78rem;
  color: rgba(var(--v-theme-on-surface), 0.65);
}

.quick-editor__grip {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 28px;
  padding: 0;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: rgba(var(--v-theme-on-surface), 0.5);
  cursor: grab;
  touch-action: none;
}

.quick-editor__grip:hover {
  background: rgba(var(--v-theme-on-surface), 0.06);
}

.quick-editor__grip:focus-visible,
.quick-editor__label input:focus-visible {
  outline: 2px solid rgb(var(--v-theme-primary));
  outline-offset: 1px;
}

.quick-editor__label {
  flex: 1 1 auto;
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
  font-size: 0.875rem;
  cursor: pointer;
}

.quick-editor__label span {
  flex: 1 1 auto;
}

.quick-editor__label input {
  width: 16px;
  height: 16px;
  accent-color: rgb(var(--v-theme-primary));
}

.quick-editor__status {
  padding-top: 6px;
  font-size: 0.78rem;
  color: rgba(var(--v-theme-on-surface), 0.65);
}
</style>
