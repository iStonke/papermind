import test from 'node:test';
import assert from 'node:assert/strict';

import { buildSidebarQuickActionsPatch, normalizeSidebarQuickActions, SIDEBAR_QUICK_ACTION_KEYS } from '../src/utils/settingsApi.js';
import { runSidebarQuickAction, SIDEBAR_QUICK_ACTIONS, visibleQuickActions } from '../src/utils/sidebarQuickActions.js';

test('quick actions keep order, drop unknown and duplicate keys and respect the limit', () => {
  assert.deepEqual(normalizeSidebarQuickActions(['note', 'gone', 'scan', 'note']), ['note', 'scan']);
  assert.equal(normalizeSidebarQuickActions([...SIDEBAR_QUICK_ACTION_KEYS]).length, 5);
  assert.deepEqual(normalizeSidebarQuickActions(undefined), ['scan', 'import', 'note', 'thought']);
  assert.deepEqual(buildSidebarQuickActionsPatch([]), { ui: { sidebar_quick_actions: [] } });
});

test('collapsed sidebar always offers search unless quick actions are hidden', () => {
  assert.deepEqual(visibleQuickActions(['note'], true).map(a => a.key), ['note', 'search']);
  assert.deepEqual(visibleQuickActions(['search', 'note'], true).map(a => a.key), ['search', 'note']);
  assert.deepEqual(visibleQuickActions(['note']).map(a => a.key), ['note']);
  assert.deepEqual(visibleQuickActions([], true), []);
});

test('every quick action triggers its app mechanism', () => {
  assert.deepEqual(SIDEBAR_QUICK_ACTIONS.map(a => a.key), [...SIDEBAR_QUICK_ACTION_KEYS]);
  const calls = [];
  const record = name => (...args) => calls.push([name, ...args]);
  const ui = Object.fromEntries(['openPalette', 'requestAction', 'requestWorkspace', 'requestView'].map(n => [n, record(n)]));
  for (const { key } of SIDEBAR_QUICK_ACTIONS) runSidebarQuickAction(key, ui);
  assert.deepEqual(calls, [
    ['requestAction', 'scan'], ['requestAction', 'import'], ['requestWorkspace', 'createNote'],
    ['openPalette', '+ '], ['openPalette'], ['requestView', 'chat'],
  ]);
});
