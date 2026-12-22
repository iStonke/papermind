import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';

const settingsSource = await readFile(new URL('../src/components/SettingsDialog.vue', import.meta.url), 'utf8');
const settingsStyles = await readFile(new URL('../src/components/SettingsDialog.styles.css', import.meta.url), 'utf8');
const sidebarSection = settingsSource
  .split(`<section v-if="activeCategory === 'sidebar'"`)[1]
  ?.split(`<section v-if="activeCategory.startsWith('notes_')"`)[0] || '';

function plainText(value) {
  return String(value || '').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
}

test('sidebar setting sublines describe their areas instead of repeating visibility controls', () => {
  const descriptions = [...sidebarSection.matchAll(/class="pm-setting-description">([\s\S]*?)<\/div>/g)]
    .map((match) => plainText(match[1]));

  assert.equal(descriptions.length, 19);
  for (const description of descriptions) {
    assert.doesNotMatch(description, /\banzeigen\b|Eintrag in der Seitenleiste/i);
    assert.ok(description.length >= 35, `Description is too short: ${description}`);
  }

  assert.match(sidebarSection, /Fragen an deine Dokumente stellen und geprüfte Wissensaussagen verwalten\./);
  assert.match(sidebarSection, /Erfasst Dokumente ohne erkannten Text\. Der Seitenleisteneintrag erscheint nur, wenn mindestens ein solches Dokument vorhanden ist\./);
});

test('sidebar settings mirror the navigation icons beside their entries', () => {
  for (const icon of [
    'mdi-view-dashboard-outline',
    'mdi-folder-clock-outline',
    'mdi-brain',
    'mdi-tray-arrow-down',
    'mdi-tag-off-outline',
    'mdi-text-box-remove-outline',
    'mdi-cards-outline',
    'mdi-note-outline',
    'mdi-clock-edit-outline',
    'mdi-pin-outline',
    'mdi-book-open-page-variant-outline',
    'mdi-star-outline',
    'mdi-trash-can-outline',
  ]) {
    assert.match(sidebarSection, new RegExp(`<v-icon size="18">${icon}<\\/v-icon>`));
  }
});

test('sidebar setting groups use spaced separators between the main areas', () => {
  assert.match(settingsStyles, /\.settings-sidebar-notes,[\s\S]*?\.settings-sidebar-library,[\s\S]*?\.settings-sidebar-other\s*{[^}]*margin-top: 20px;[^}]*padding-top: 20px;[^}]*border-top:/);
});

test('sidebar settings follow the sidebar hierarchy: workspaces, notes, documents, further sections', () => {
  const order = ['Übersicht &amp; Arbeitsbereiche', '>Notizen<', '>Dokumente<', 'Weitere Bereiche']
    .map((label) => sidebarSection.indexOf(label));
  assert.ok(order.every((index) => index >= 0), `missing group: ${order}`);
  assert.deepEqual([...order].sort((a, b) => a - b), order);
  assert.doesNotMatch(sidebarSection, />Bibliothek<|>Hauptnavigation</);
  assert.match(sidebarSection, /settingsDraft\.ui\.sidebar_show_lernraum/);
});
