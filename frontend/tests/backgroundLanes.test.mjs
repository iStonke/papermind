import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';

import {
  durationText, formatWhen, hourOptions, lastLine, nextLine, nightSkipLine, overviewLabel, runResult, stateLabel, stateTone
} from '../src/utils/backgroundLanes.js';

const now = new Date(2026, 11, 18, 14, 0);
const at = (day, hour, minute = 0) => new Date(2026, 11, day, hour, minute).toISOString();

test('Zeitpunkte erscheinen relativ und in Alltagssprache', () => {
  assert.equal(formatWhen(at(18, 13, 48), now), 'vor 12 Min.');
  assert.equal(formatWhen(at(18, 14, 30), now), 'in 30 Min.');
  assert.equal(formatWhen(at(18, 2, 36), now), 'heute 02:36');
  assert.equal(formatWhen(at(17, 23, 5), now), 'gestern 23:05');
  assert.equal(formatWhen(at(19, 1), now), 'morgen 01:00');
  assert.equal(formatWhen(at(24, 3), now), '24.12. 03:00');
  assert.equal(formatWhen(now.toISOString(), now), 'gerade eben');
  assert.equal(formatWhen(null, now), '');
});

test('Letzter Lauf zeigt Ergebnis oder gekürzten Fehler', () => {
  const ok = { state: 'idle', last: { finished_at: at(18, 2, 36), status: 'ok', text: '14 Dossiers aktualisiert' } };
  assert.equal(lastLine(ok, now), 'Zuletzt heute 02:36 · 14 Dossiers aktualisiert');
  const failed = { state: 'failed', last: { finished_at: at(18, 13, 50), status: 'failed', error: 'Ollama nicht erreichbar' } };
  assert.equal(lastLine(failed, now), 'Fehlgeschlagen vor 10 Min.: Ollama nicht erreichbar');
  assert.equal(lastLine({ state: 'unknown', last: {} }, now), 'Noch nicht gelaufen');
  assert.equal(lastLine({ state: 'off', last: {} }, now), '');
});

test('Nächster Lauf: Termin, Ereignis oder Fortschritt', () => {
  assert.equal(nextLine({ state: 'idle', next: { at: at(19, 1) } }, now), 'Als Nächstes morgen 01:00');
  assert.equal(nextLine({ state: 'idle', progress: '12 Dokumente offen', next: { at: at(19, 1) } }, now),
    'Als Nächstes morgen 01:00 · 12 Dokumente offen');
  assert.equal(nextLine({ state: 'idle', next: { text: 'beim nächsten Import' } }, now), 'Beim nächsten Import');
  assert.equal(nextLine({ state: 'running', progress: '3 von 9 Dokumenten', next: { text: 'läuft' } }, now),
    'Läuft gerade · 3 von 9 Dokumenten');
  assert.equal(nextLine({ state: 'paused', progress: '3 von 9 Dokumenten', next: { text: 'pausiert' } }, now),
    'Pausiert · 3 von 9 Dokumenten');
});

test('Ausgesetzte Nacht nennt den nächsten Beginn', () => {
  const nextAt = at(30, 3);
  assert.equal(nightSkipLine({ open: false, skipped: false, nextAt }), '');
  assert.equal(nightSkipLine({ open: false, skipped: true, nextAt }), 'Nächste Nacht ausgesetzt · wieder ab Mi., 30.12., 03:00 Uhr');
  assert.equal(nightSkipLine({ open: true, skipped: true, nextAt }), 'Für heute beendet · wieder ab Mi., 30.12., 03:00 Uhr');
  assert.equal(nightSkipLine({ skipped: true }), 'Nächste Nacht ausgesetzt');
});

test('Zustände haben Wort und Lampenfarbe', () => {
  assert.equal(stateLabel('running'), 'Läuft');
  assert.equal(stateLabel('stale'), 'Keine Meldung');
  assert.equal(stateLabel('nonsense'), 'Noch keine Daten');
  assert.deepEqual(['running', 'idle', 'paused', 'failed', 'stale', 'off'].map(stateTone),
    ['active', 'ok', 'warning', 'error', 'error', 'muted']);
  assert.equal(overviewLabel([{ state: 'idle' }, { state: 'off' }]), 'Alles in Ordnung');
  assert.equal(overviewLabel([{ state: 'failed' }, { state: 'stale' }]), '2 Läufe mit Fehler');
});

test('Reiter „Hintergrund“ ist in den Systemeinstellungen nur für Admins eingehängt', async () => {
  const settings = await readFile(new URL('../src/components/SettingsDialog.vue', import.meta.url), 'utf8');
  assert.match(settings, /value: 'background', label: 'Hintergrund', icon: 'mdi-progress-clock', group: 'system', adminOnly: true/);
  assert.match(settings, /<BackgroundRunsPanel[\s\S]*?@open-category=/);
  const icons = await readFile(new URL('../src/plugins/mdiIcons.js', import.meta.url), 'utf8');
  assert.match(icons, /mdiProgressClock/);
});

test('Nachtfenster-Stunden und angeforderte Läufe', () => {
  const hours = hourOptions();
  assert.equal(hours.length, 24);
  assert.deepEqual(hours[1], { value: 1, label: '01:00' });
  assert.deepEqual(hours[23], { value: 23, label: '23:00' });
  assert.equal(stateLabel('requested'), 'Angefordert');
  assert.equal(stateTone('requested'), 'active');
});

test('Zeitpläne stehen nur noch im Reiter „Hintergrund“, alte Schalter sind Links', async () => {
  const settings = await readFile(new URL('../src/components/SettingsDialog.vue', import.meta.url), 'utf8');
  assert.doesNotMatch(settings, /ocr_backfill_enabled|case_summary_schedule/);
  assert.equal((settings.match(/Zeitplan unter „Hintergrund“/g) || []).length, 2);
  const panel = await readFile(new URL('../src/components/BackgroundRunsPanel.vue', import.meta.url), 'utf8');
  assert.match(panel, /patchSettings\(getBaseUrl\(\), \{ background: \{ \[key\]: value \} \}\)/);
  assert.match(panel, /runBackgroundLane\(lane\.key\)/);
});

test('Verlaufseinträge: Dauer und Ergebnis in Alltagssprache', () => {
  assert.equal(durationText('2026-12-18T01:00:00Z', '2026-12-18T01:00:20Z'), 'unter 1 Min.');
  assert.equal(durationText('2026-12-18T01:00:00Z', '2026-12-18T01:43:00Z'), '43 Min.');
  assert.equal(durationText('2026-12-18T01:00:00Z', '2026-12-18T02:12:00Z'), '1 Std. 12 Min.');
  assert.equal(durationText(null, '2026-12-18T02:12:00Z'), '');
  assert.equal(runResult({ status: 'failed', error: 'Ollama nicht erreichbar' }), 'Fehlgeschlagen: Ollama nicht erreichbar');
  assert.equal(runResult({ status: 'ok', text: '14 Dossiers aktualisiert' }), '14 Dossiers aktualisiert');
  assert.equal(runResult({ status: 'skipped' }), 'Übersprungen');
});

test('Übersicht zeigt Admins wiederholt fehlgeschlagene Hintergrundläufe mit Sprung in den Reiter', async () => {
  const view = await readFile(new URL('../src/views/DashboardView.vue', import.meta.url), 'utf8');
  assert.match(view, /if \(!auth\.isAdmin\) return;[\s\S]*getBackgroundWarnings\(\)/);
  assert.match(view, /ui\.openSettings\('background'\)/);
  const panel = await readFile(new URL('../src/components/BackgroundRunsPanel.vue', import.meta.url), 'utf8');
  assert.match(panel, /v-if="lane\.has_history"[\s\S]*toggleHistory\(lane\.key\)/);
});
