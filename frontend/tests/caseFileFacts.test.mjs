import test from 'node:test';
import assert from 'node:assert/strict';
import {
  coverageLabel, factDocuments, filterFacts, groupByKind, sourceRow, factHighlight, factDisplay, digestMeta,
} from '../src/utils/caseFileFacts.js';

const invoice = { id: 'doc-2', title: 'Rechnung April.pdf', date: '2026-04-30', page: 1 };
const report = { id: 'doc-1', title: 'Befund.pdf', date: '2025-11-02', page: 2 };
const facts = [
  { key: 'a', kind: 'amount', text: 'Gesamt 150,00 EUR', subject: 'Rechnungsbetrag', sources: [invoice] },
  { key: 'b', kind: 'other', text: 'Diagnose: HWS-BWS-Syndrom', subject: 'Diagnose', sources: [report] },
  { key: 'c', kind: 'date', text: 'zahlbar bis zum 14.05.2026', subject: null, sources: [invoice, report] },
];

test('groups by kind in fixed order and drops empty groups', () => {
  const groups = groupByKind(facts);
  assert.deepEqual(groups.map(group => [group.key, group.facts.map(fact => fact.key)]),
    [['amount', ['a']], ['date', ['c']], ['other', ['b']]]);
  assert.equal(groups[0].title, 'Beträge');
});

test('search matches quote, keyword and document title, ignoring case and accents', () => {
  assert.deepEqual(filterFacts(facts, 'diagnose').map(fact => fact.key), ['b']);
  assert.deepEqual(filterFacts(facts, 'BEFUND 14.05').map(fact => fact.key), ['c']);
  assert.deepEqual(filterFacts(facts, 'rechnungsbetrag').map(fact => fact.key), ['a']);
  assert.deepEqual(filterFacts(facts, 'hws syndrom').map(fact => fact.key), ['b']);
  assert.equal(filterFacts(facts, '  ').length, 3);
});

test('preview rows carry the quoted page and list each document once', () => {
  assert.deepEqual(sourceRow(report), { document_id: 'doc-1', title: 'Befund.pdf', document_date: '2025-11-02', page: 2 });
  assert.deepEqual(factDocuments(facts).map(row => row.document_id), ['doc-2', 'doc-1']);
});

test('coverage says how many documents were evaluated', () => {
  assert.equal(coverageLabel({ documents: 22, evaluated: 9 }), 'Aus 9 von 22 Dokumenten');
  assert.equal(coverageLabel({ documents: 4, evaluated: 4 }), 'Aus allen 4 Dokumenten');
  assert.equal(coverageLabel({ documents: 1, evaluated: 1 }), 'Aus 1 Dokument');
  assert.equal(coverageLabel({ documents: 0, evaluated: 0 }), '');
});

test('note body holds one quote block per fact with document and page', async () => {
  const { factsNoteBody } = await import('../src/utils/caseFileFacts.js');
  const body = factsNoteBody([facts[2], facts[1]]);
  assert.equal(body.type, 'doc');
  assert.deepEqual(body.content.map(node => node.type), ['ocrQuote', 'ocrQuote', 'paragraph']);
  assert.deepEqual(body.content[0].attrs, { text: 'zahlbar bis zum 14.05.2026', docId: 'doc-2', docTitle: 'Rechnung April.pdf', page: 1, bbox: null, origin: 'fact' });
  assert.equal(body.content[1].attrs.page, 2);
});

test('empty facts tab is a start page like the other tabs: question plus next steps', async () => {
  const { factsStart, coverageNote, coverageLabel: label } = await import('../src/utils/caseFileFacts.js');
  const night = { available: true, schedule: 'night', window: '01:00–06:00 Uhr' };
  const coverage = (values) => ({ documents: 19, evaluated: 0, failed: 0, no_text: 0, pending: 19, requested: 0, last_error: null, ...values });
  const keys = page => page.actions.map(item => item.key);

  const blank = factsStart({ coverage: coverage({ documents: 0, pending: 0 }), extraction: { available: false } });
  assert.equal(blank.title, 'Aus welchen Dokumenten kommen die Fakten?');
  assert.deepEqual(keys(blank), ['documents', 'automation']);

  const off = factsStart({ coverage: coverage(), extraction: { available: false, reason: 'Die lokale KI ist ausgeschaltet.', settings: 'local_ai' } });
  assert.deepEqual(off.actions.map(item => [item.key, item.category, item.title, item.hint]),
    [['settings', 'local_ai', 'Lokale KI einrichten', 'Die lokale KI ist ausgeschaltet.']]);

  const waiting = factsStart({ coverage: coverage({ failed: 2, last_error: 'Zeitüberschreitung des lokalen Modells' }), extraction: night });
  assert.equal(waiting.title, 'Noch nicht ausgewertet');
  assert.equal(waiting.text, 'Bei 2 Dokumenten ist die Auswertung bisher gescheitert (Zeitüberschreitung des lokalen Modells); der Lauf versucht es erneut.');
  assert.deepEqual(waiting.actions.map(item => [item.key, item.hint]),
    [['evaluate', '19 Dokumente sofort durchsehen lassen'], ['settings', 'Nachts (01:00–06:00 Uhr)']]);

  const nothing = factsStart({ coverage: coverage({ evaluated: 18, pending: 1 }), extraction: { ...night, schedule: 'immediate' } });
  assert.equal(nothing.title, 'Keine wichtigen Fakten gefunden');
  assert.equal(nothing.text, 'In 18 ausgewerteten Dokumenten hat das Modell nichts Wichtiges gefunden.');
  assert.deepEqual(keys(nothing), ['evaluate', 'settings']);
  assert.deepEqual(factsStart({ coverage: coverage({ evaluated: 1, pending: 0, documents: 1 }), extraction: night }).actions, []);
  const noText = factsStart({ coverage: coverage({ pending: 0, no_text: 19 }), extraction: night });
  assert.equal(noText.text, 'Die Dokumente dieses Dossiers enthalten keinen erkannten Text.');

  assert.equal(label({ documents: 5, evaluated: 4, no_text: 1 }), 'Aus allen 4 Dokumenten');
  assert.match(coverageNote({ coverage: coverage({ evaluated: 9, pending: 10 }), extraction: night }), /10 Dokumente warten noch – nachts/);
});

test('"Jetzt auswerten" offers only documents that are not yet requested', async () => {
  const { factsStart, evaluable, coverageNote } = await import('../src/utils/caseFileFacts.js');
  const night = { available: true, schedule: 'night', window: '01:00–06:00 Uhr' };
  const coverage = (values) => ({ documents: 3, evaluated: 0, failed: 0, no_text: 0, pending: 3, requested: 0, last_error: null, ...values });

  assert.equal(evaluable({ coverage: coverage(), extraction: night }), 3);
  assert.equal(evaluable({ coverage: coverage(), extraction: { available: false } }), 0);

  const requested = factsStart({ coverage: coverage({ requested: 3 }), extraction: night });
  assert.equal(requested.title, 'Die Dokumente werden ausgewertet');
  assert.deepEqual(requested.actions, []);
  assert.match(requested.text, /^3 Dokumente sind zur Auswertung angefordert/);

  const partly = factsStart({ coverage: coverage({ evaluated: 1, pending: 2, requested: 1 }), extraction: night });
  assert.match(partly.text, /1 Dokument ist zur Auswertung angefordert/);
  assert.deepEqual(partly.actions.map(item => [item.key, item.hint]),
    [['evaluate', '1 Dokument sofort durchsehen lassen'], ['settings', 'Nachts (01:00–06:00 Uhr)']]);
  assert.doesNotMatch(coverageNote({ coverage: coverage({ evaluated: 1, pending: 2, requested: 2 }), extraction: night }), /warten noch/);
});

test('overview shows at most five amounts and dates, topped up with numbers, in document order', async () => {
  const { glanceFacts } = await import('../src/utils/caseFileFacts.js');
  const fact = (key, kind, hidden = false) => ({ key, kind, hidden });
  const facts = [fact('a', 'other'), fact('b', 'reference'), fact('c', 'amount'), fact('d', 'date', true),
    fact('e', 'date'), fact('f', 'amount'), fact('g', 'reference')];
  assert.deepEqual(glanceFacts(facts, 4).map(item => item.key), ['b', 'c', 'e', 'f']);
  assert.deepEqual(glanceFacts(facts).map(item => item.key), ['b', 'c', 'e', 'f', 'g']);
  assert.deepEqual(glanceFacts([fact('x', 'other')]), []);
});

test('evaluation progress: bar, remaining time, waiting reason and per-document state', async () => {
  const { progressSummary, progressItemText, durationText, factsStart } = await import('../src/utils/caseFileFacts.js');
  const items = [
    { id: '1', title: 'a.pdf', state: 'running', started_at: '2026-12-21T10:00:00Z' },
    { id: '2', title: 'b.pdf', state: 'waiting' },
    { id: '3', title: 'c.pdf', state: 'ok', quotes: 3 },
    { id: '4', title: 'd.pdf', state: 'failed', error: 'Zeitüberschreitung des lokalen Modells' },
  ];
  const progress = { total: 4, done: 2, remaining: 2, eta_seconds: 400, waiting_for: null, items };
  assert.deepEqual(progressSummary(progress), { value: 50, label: '2 von 4 ausgewertet', eta: 'noch etwa 7 Min.', waiting: '', stalled: false });
  const idle = progressSummary({ ...progress, items: items.slice(1), waiting_for: 'starting', eta_seconds: null });
  assert.equal(idle.waiting, 'Startet in wenigen Sekunden …');
  assert.equal(idle.eta, '');
  const stalled = progressSummary({ ...progress, items: items.slice(1), waiting_for: 'stalled' });
  assert.equal(stalled.stalled, true);
  assert.match(stalled.waiting, /noch nicht übernommen/);

  const now = Date.parse('2026-12-21T10:03:30Z');
  assert.deepEqual(items.map(item => progressItemText(item, now)), ['läuft seit 3 Min.', 'wartet', '3 Fakten', 'gescheitert']);
  assert.equal(progressItemText({ state: 'ok', quotes: 0 }), 'keine Fakten');
  assert.equal(durationText(30), 'unter einer Minute');
  assert.equal(durationText(4800), 'etwa 1 Std. 20 Min.');

  const page = factsStart({ coverage: { documents: 4, evaluated: 1, failed: 1, no_text: 0, pending: 3, requested: 2 },
    extraction: { available: true, schedule: 'night', window: '01:00–06:00 Uhr' }, progress });
  assert.equal(page.progress, progress);
});

test('factHighlight hebt den Kernwert je Art hervor und markiert ihn im Zitat', () => {
  const amount = factHighlight('Beitrag inkl. Steuer von 66,92 € gesamt 419,10 €', 'amount');
  assert.equal(amount.hero, '419,10 €');
  assert.deepEqual(amount.parts.map(part => part.mark), [false, true]);
  assert.equal(factHighlight('ab dem 1. Oktober 2025 gültig', 'date').hero, '1. Oktober 2025');
  assert.equal(factHighlight('Zeitraum 01.01.2021 - 31.12.2021', 'date').hero, '01.01.2021');
  assert.equal(factHighlight('IBAN: DE82210700240191662600BIC: DEUTDEDB210', 'reference').hero, 'DE82210700240191662600');
  assert.equal(factHighlight('Vorgangsnummer 3098951280 Kiel', 'reference').hero, '3098951280');
  const other = factHighlight('Die Kündigung muss schriftlich erfolgen', 'other');
  assert.equal(other.hero, null);
  assert.deepEqual(other.parts, [{ text: 'Die Kündigung muss schriftlich erfolgen', mark: false }]);
});

test('factDisplay zeigt Bezeichnung und Wert – aus der KI oder aus dem Zitat abgeleitet', () => {
  assert.deepEqual(factDisplay({ text: 'Ihr Jahresbeitrag inkl. Steuer 419,10 €', kind: 'amount', label: 'Jahresbeitrag',
    value: '419,10 €' }), { label: 'Jahresbeitrag', value: '419,10 €', long: false });
  assert.deepEqual(factDisplay({ text: 'Nettobetrag Teile 295,15', kind: 'amount' }),
    { label: 'Nettobetrag Teile', value: '295,15', long: false });
  // Kein brauchbarer Text vor dem Wert: Stichwort oder Art als Bezeichnung.
  assert.deepEqual(factDisplay({ text: '419,10 €', kind: 'amount' }), { label: 'Betrag', value: '419,10 €', long: false });
  assert.deepEqual(factDisplay({ text: 'Kiel 2120 vom - bis01.01.2021', kind: 'date', subject: 'Versicherung' }),
    { label: 'Versicherung', value: '01.01.2021', long: false });
  // Ohne Kernwert bleibt das Zitat; zusammengeklebte Ziffern werden getrennt.
  assert.deepEqual(factDisplay({ text: 'Zahlbar bis01.02.2024 ohne Abzug', kind: 'other', subject: 'Zahlung' }),
    { label: 'Zahlung', value: 'Zahlbar bis 01.02.2024 ohne Abzug', long: true });
});

test('filterFacts sucht auch in Bezeichnung und Wert', () => {
  const facts = [{ text: 'Forderung 419,10 €', label: 'Jahresbeitrag', value: '419,10 €', sources: [] },
    { text: 'Kundennummer 1942', sources: [] }];
  assert.deepEqual(filterFacts(facts, 'jahresbeitrag').map(fact => fact.label), ['Jahresbeitrag']);
});

test('digestMeta nennt Anzahl der Fakten und Datum der Auswertung', () => {
  assert.equal(digestMeta(null), '');
  assert.equal(digestMeta({ digest: { headline: 'x' }, fact_count: 25, created_at: '2026-12-21T09:00:00Z' }),
    'aus 25 Fakten · 21.12.2026');
  assert.equal(digestMeta({ digest: { headline: 'x' }, fact_count: 1 }), 'aus 1 Fakt');
});
