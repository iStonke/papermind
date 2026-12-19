import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';

const [sidebarSource, settingsSource, workspaceSource] = await Promise.all([
  readFile(new URL('../src/components/AppSidebar.vue', import.meta.url), 'utf8'),
  readFile(new URL('../src/components/SettingsDialog.vue', import.meta.url), 'utf8'),
  readFile(new URL('../src/views/DocumentsWorkspace.vue', import.meta.url), 'utf8'),
]);

test('the old folder area is gone: no section, no editor, no folder endpoint', () => {
  assert.doesNotMatch(sidebarSource, /section\.key === 'ordner'|open-saved-search|edit-folder|delete-folder|In Dossiers übernommen/);
  assert.doesNotMatch(settingsSource, /sidebar_max_folders|onSidebarMaxFoldersChange/);
  assert.doesNotMatch(workspaceSource, /SmartFolderEditor|activeSavedSearch|\/api\/smart-folders/);
});

test('tag section header uses calm text navigation with a dedicated disclosure button', () => {
  assert.match(sidebarSource, /aria-label="Alle Tags anzeigen"[\s\S]*?@click="emit\('open-tags-view'\)"[\s\S]*?>[\s\S]*?Tags[\s\S]*?<\/button>/);
  assert.doesNotMatch(sidebarSource, /aria-label="Alle Tags anzeigen"[\s\S]{0,180}?mdi-view-grid-outline/);
  assert.match(sidebarSource, /class="sidebar-section-toggle"[\s\S]*?@click\.stop="toggleSection\('tags'\)"/);
});

test('folder, tag and document-type header icons appear only on interaction', () => {
  assert.match(sidebarSource, /\.sidebar-section-header-actions\s*\{[\s\S]*?opacity:\s*0;[\s\S]*?pointer-events:\s*none;/);
  assert.match(sidebarSource, /\.sidebar-section-header:hover \.sidebar-section-header-actions,[\s\S]*?\.sidebar-section-header:focus-within \.sidebar-section-header-actions[\s\S]*?opacity:\s*1;[\s\S]*?pointer-events:\s*auto;/);
  assert.match(sidebarSource, /@media \(hover: none\)[\s\S]*?\.sidebar-section-header-actions[\s\S]*?opacity:\s*1;[\s\S]*?pointer-events:\s*auto;/);
});
