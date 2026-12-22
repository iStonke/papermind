<template>
  <div v-if="actions.length" ref="rootRef" class="sidebar-quick" @contextmenu.prevent="openEditor">
    <div v-if="!collapsed" class="sidebar-quick__bar" role="group" aria-label="Schnellaktionen">
      <button
        v-for="action in actions"
        :key="action.key"
        type="button"
        class="sidebar-quick__btn"
        :class="{ 'sidebar-quick__btn--unavailable': isUnavailable(action) }"
        :title="hint(action)"
        :aria-label="action.label"
        :aria-disabled="isUnavailable(action) || undefined"
        @click="run(action, $event.currentTarget)"
      >
        <v-icon size="19">{{ action.icon }}</v-icon>
      </button>
    </div>

    <v-menu v-else v-model="flyoutOpen" location="end top" :offset="10" content-class="pm-menu">
      <template #activator="{ props: menuProps }">
        <button
          v-bind="menuProps"
          type="button"
          class="sidebar-quick__btn sidebar-quick__btn--rail"
          title="Schnellaktionen"
          aria-label="Schnellaktionen"
        >
          <v-icon size="19">mdi-lightning-bolt-outline</v-icon>
        </button>
      </template>
      <v-list density="compact" min-width="210" aria-label="Schnellaktionen">
        <v-list-item
          v-for="action in actions"
          :key="action.key"
          :class="{ 'sidebar-quick__item--unavailable': isUnavailable(action) }"
          :title="action.label"
          :subtitle="isUnavailable(action) ? 'Kein Scanner verfügbar' : undefined"
          :prepend-icon="action.icon"
          @click="run(action, rootRef.querySelector('button'))"
        />
      </v-list>
    </v-menu>

    <v-menu
      v-model="editorOpen"
      :activator="rootRef"
      :open-on-click="false"
      :close-on-content-click="false"
      :location="collapsed ? 'end top' : 'bottom start'"
      :offset="8"
      content-class="pm-menu"
    >
      <div class="sidebar-quick__editor" role="dialog" aria-label="Schnellaktionen anpassen">
        <div class="sidebar-quick__editor-title">Schnellaktionen anpassen</div>
        <SidebarQuickActionsEditor />
      </div>
    </v-menu>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue';

import SidebarQuickActionsEditor from './SidebarQuickActionsEditor.vue';
import { useSettingsStore } from '../stores/settings.js';
import { useUiStore } from '../stores/ui.js';
import { setGrowOrigin } from '../utils/growFromOrigin.js';
import { runSidebarQuickAction, visibleQuickActions } from '../utils/sidebarQuickActions.js';

const props = defineProps({
  collapsed: { type: Boolean, default: false },
  scannerAvailable: { type: Boolean, default: false },
});

const settingsStore = useSettingsStore();
const uiStore = useUiStore();
const rootRef = ref(null);
const flyoutOpen = ref(false);
const editorOpen = ref(false);
const actions = computed(() => visibleQuickActions(settingsStore.settings.ui.sidebar_quick_actions, props.collapsed));

function isUnavailable(action) {
  return action.key === 'scan' && !props.scannerAvailable;
}

function hint(action) {
  return isUnavailable(action) ? `${action.label} – kein Scanner verfügbar` : action.label;
}

// Ohne Scanner bleibt der Klick möglich: Der Arbeitsbereich nennt dann den Grund.
// Ein Fenster, das sich dadurch öffnet, wächst aus dem Button heraus.
function run(action, origin) {
  setGrowOrigin(origin);
  runSidebarQuickAction(action.key, uiStore);
}

function openEditor() {
  flyoutOpen.value = false;
  editorOpen.value = true;
}
</script>

<style scoped>
.sidebar-quick__bar {
  display: flex;
  gap: 6px;
}

.sidebar-quick__btn {
  flex: 1 1 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 0;
  height: 32px;
  padding: 0;
  border: 1px solid var(--pm-field-border);
  border-radius: 8px;
  background: transparent;
  color: var(--pm-sidebar-muted);
  cursor: pointer;
  transition: background-color var(--pm-duration-fast) var(--pm-easing), color var(--pm-duration-fast) var(--pm-easing);
}

.sidebar-quick__btn--rail {
  width: 38px;
  height: 38px;
  border-color: transparent;
  border-radius: 12px;
}

.sidebar-quick__btn:hover,
.sidebar-quick__btn[aria-expanded='true'] {
  background: var(--pm-sidebar-hover);
  color: var(--pm-sidebar-text);
}

.sidebar-quick__btn:focus-visible {
  outline: 2px solid var(--pm-sidebar-accent);
  outline-offset: 1px;
}

.sidebar-quick__btn--unavailable,
.sidebar-quick__item--unavailable {
  opacity: 0.45;
}

.sidebar-quick__editor {
  width: 280px;
  padding: 10px 12px;
}

.sidebar-quick__editor-title {
  margin-bottom: 4px;
  font-size: 0.85rem;
  font-weight: 600;
}
</style>
