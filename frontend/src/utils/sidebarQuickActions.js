import { buildCommands } from '../components/commandPalette/commands.js';

// Kurze Namen für Leiste und Auswahl; ausgeführt werden dieselben Befehle wie in ⌘K.
export const SIDEBAR_QUICK_ACTIONS = Object.freeze([
  { key: 'scan', label: 'Scannen', icon: 'mdi-scanner', command: 'action-scan' },
  { key: 'import', label: 'Importieren', icon: 'mdi-tray-arrow-down', command: 'action-import' },
  { key: 'note', label: 'Neue Notiz', icon: 'mdi-note-plus-outline', command: 'action-new-note' },
  { key: 'thought', label: 'Gedanke festhalten', icon: 'mdi-thought-bubble-outline', command: 'action-new-thought' },
  { key: 'search', label: 'Globale Suche', icon: 'mdi-magnify' },
  { key: 'chat', label: 'Wissen fragen', icon: 'mdi-brain', command: 'nav-chat' },
]);

export function sidebarQuickAction(key) {
  return SIDEBAR_QUICK_ACTIONS.find((action) => action.key === key);
}

/** Eingeklappt fehlt das Suchfeld, deshalb ist die Suche dort immer dabei. */
export function visibleQuickActions(keys, collapsed = false) {
  if (!keys.length) return [];
  const shown = collapsed && !keys.includes('search') ? [...keys, 'search'] : keys;
  return shown.map(sidebarQuickAction).filter(Boolean);
}

export function runSidebarQuickAction(key, uiStore) {
  if (key === 'search') {
    uiStore.openPalette();
    return;
  }
  const command = buildCommands({ uiStore }).find((entry) => entry.id === sidebarQuickAction(key)?.command);
  if (command?.fill) uiStore.openPalette(command.fill);
  else command?.run();
}
