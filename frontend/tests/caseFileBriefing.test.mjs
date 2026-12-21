import test from 'node:test';
import assert from 'node:assert/strict';
import {
  FLOW, briefingActive, briefingStart, briefingMeta, briefingStages, briefingStatus, bundleDocuments, clipText, evidenceOf, flowFocus,
  flowLayout, keyValues, newSentenceIds, rejectedGroups, rejectedSentences, sentenceParts, strokeFor,
} from '../src/utils/caseFileBriefing.js';

test('sentenceParts teilt den Satz an den Beleg-Ankern', () => {
  const text = 'Der Jahresbeitrag beträgt 419,10 € seit dem 01.01.2024.';
  const parts = sentenceParts(text, [
    { start: 44, end: 54, fact_key: 'b' }, { start: 26, end: 34, fact_key: 'a' }, { start: 30, end: 40, fact_key: 'x' },
  ]);
  assert.deepEqual(parts, [
    { text: 'Der Jahresbeitrag beträgt ' }, { text: '419,10 €', key: 'a' }, { text: ' seit dem ' },
    { text: '01.01.2024', key: 'b' }, { text: '.' },
  ]);
  assert.deepEqual(sentenceParts('Ohne Anker.'), [{ text: 'Ohne Anker.' }]);
  assert.deepEqual(sentenceParts('Kurz', [{ start: 2, end: 9, fact_key: 'a' }]), [{ text: 'Kurz' }]);
});

test('briefingStatus beschreibt Anforderung, Stufen und Fehler', () => {
  assert.equal(briefingStatus({ status: 'idle' }), null);
  assert.equal(briefingActive({ status: 'requested' }), true);
  assert.equal(briefingActive({ status: 'failed' }), false);
  assert.deepEqual(briefingStatus({ status: 'failed', error: 'Ollama weg' }), { tone: 'error', text: 'Ollama weg' });
  assert.equal(briefingStatus({ status: 'requested' }).text, 'Wartet auf das lokale Modell …');
  const extracting = briefingStatus({ status: 'requested' },
    { progress: { total: 5, done: 2, remaining: 3, waiting_for: 'summary', items: [] } });
  assert.equal(extracting.text, 'Fakten werden entnommen: 2 von 5 Dokumenten');
  assert.match(extracting.detail, /Stand der Dinge/);
  assert.equal(briefingStatus({ status: 'running', stage: 'assign' }).text, 'Die Fakten werden Themen zugeordnet …');
  assert.equal(briefingStatus({ status: 'running', stage: 'write', progress: { section: 2, sections: 3 },
    draft: { sections: [{ title: 'Kosten' }, { title: 'Fristen' }] } }).text, 'Thema 2 von 3 wird geschrieben: Fristen …');
});

test('briefingMeta nennt Datum, Dauer und Modell', () => {
  assert.equal(briefingMeta({}), '');
  assert.equal(briefingMeta({
    fact_count: 19, created_at: '2026-12-21T09:00:00Z', model: 'qwen2.5:7b',
    briefing: { rejected: [{ text: 'a' }], duration_seconds: 380 },
  }), '21.12.2026 · in etwa 6 Min. · qwen2.5:7b');
});

const written = {
  screen: { documents: 3, statements: 23, noise: 1, merged: 2, hidden: 1, facts: 19 },
  sections: [{ key: 'costs', title: 'Kosten', sentences: [{ text: 'A.' }, { text: 'B.' }] },
    { key: 'ids', title: 'Nummern', sentences: [{ text: 'C.' }] }],
  rejected: [{ topic: 'ids', text: 'Falsch 7.', reason: '„7“ steht in keinem Beleg' }, { topic: 'costs', text: '', reason: 'x' }],
};

test('briefingStages zeigt nach dem Lauf die Kette mit echten Zahlen', () => {
  const stages = briefingStages({ status: 'idle', briefing: written },
    { coverage: { documents: 3, evaluated: 3, no_text: 0 }, facts: [] }, written);
  assert.deepEqual(stages.map(stage => [stage.key, stage.value, stage.state]),
    [['read', '3 von 3', 'done'], ['extract', '23', 'done'], ['check', '19', 'done'], ['write', '3', 'done']]);
  assert.equal(stages[2].sub, 'Fakten · 2 doppelt · 1 unbrauchbar · 1 ausgeblendet');
  assert.equal(stages[3].rejected, 1, 'ungeschriebenes Thema zählt nicht');
  assert.equal(briefingStages({ status: 'idle' }, null, null), null);
});

test('briefingStages markiert die laufende Stufe', () => {
  const facts = { coverage: { documents: 3, evaluated: 1, no_text: 0 }, facts: [{}, {}],
    progress: { total: 2, done: 0, remaining: 2, items: [] } };
  const reading = briefingStages({ status: 'requested' }, facts, null);
  assert.deepEqual(reading.map(stage => stage.state), ['active', 'pending', 'pending', 'pending']);
  assert.equal(reading[0].value, '1 von 3');
  const waiting = briefingStages({ status: 'requested' }, { facts: [{}] }, null);
  assert.deepEqual(waiting.map(stage => stage.state), ['done', 'done', 'waiting', 'pending']);
  const assigning = briefingStages({ status: 'running', stage: 'assign', draft: { screen: written.screen, sections: [] } },
    null, { sections: [] });
  assert.equal(assigning[2].state, 'active');
  assert.equal(assigning[1].value, '23');
  const writing = briefingStages({ status: 'running', stage: 'write', progress: { section: 2, sections: 3 },
    draft: written }, null, written);
  assert.deepEqual([writing[3].state, writing[3].value, writing[3].sub], ['active', '2 von 3', 'Themen']);
  const rerun = briefingStages({ status: 'running', stage: 'write', progress: { section: 1, sections: 2 },
    draft: { sections: [], rejected: [] } }, null, written);
  assert.equal(rerun[3].rejected, 0, 'altes Briefing zählt während eines Laufs nicht');
});

test('newSentenceIds findet neue Sätze, rejectedGroups ordnet Verworfenes nach Thema', () => {
  const before = { sections: [{ key: 'costs', sentences: [{ text: 'A.' }] }] };
  assert.deepEqual(newSentenceIds(before, written), ['costs|B.', 'ids|C.']);
  assert.deepEqual(newSentenceIds(null, { sections: [] }), []);
  assert.deepEqual(rejectedGroups(written), [{ key: 'ids', title: 'Nummern',
    items: [{ text: 'Falsch 7.', reason: '„7“ steht in keinem Beleg' }] }]);
  assert.deepEqual(rejectedSentences(written).length, 1);
});

test('evidenceOf liefert Zitat und erste Quelle als Vorschauzeile', () => {
  const state = { evidence: { a: { text: 'Beitrag 419,10 €', sources: [
    { id: 'd1', title: 'Rechnung.pdf', date: '2024-01-01', page: 2 }, { id: 'd2', title: 'Brief.pdf' }] } } };
  const evidence = evidenceOf(state, 'a');
  assert.deepEqual(evidence.row, { document_id: 'd1', title: 'Rechnung.pdf', document_date: '2024-01-01', page: 2 });
  assert.equal(evidence.more, 1);
  assert.equal(evidenceOf(state, 'zz'), null);
});

const flow = {
  documents: ['a', 'b', 'c', 'd'].map((id, index) => ({ id, title: id + '.pdf', date: `2024-0${index + 1}-01`, facts: 1 })),
  links: [
    { document_id: 'a', section: 'costs', count: 3 }, { document_id: 'b', section: 'costs', count: 1 },
    { document_id: 'c', section: 'ids', count: 2 }, { document_id: 'd', section: 'ids', count: 1 },
    { document_id: 'd', section: 'costs', count: 1 },
  ],
};
const sections = [{ key: 'costs', title: 'Kosten' }, { key: 'deadlines', title: 'Fristen' }, { key: 'ids', title: 'Nummern' }];

test('bundleDocuments fasst schwache Dokumente zusammen und addiert ihre Verbindungen', () => {
  const { docs, links } = bundleDocuments(flow, 3);
  assert.deepEqual(docs.map(doc => doc.id), ['a', 'c', 'more']);
  assert.equal(docs[2].title, 'weitere 2 Dokumente');
  assert.deepEqual(docs[2].ids, ['b', 'd']);
  assert.deepEqual(links.find(link => link.document_id === 'more' && link.section === 'costs').count, 2);
  assert.equal(bundleDocuments(flow, 6).docs.length, 4);
});

test('flowLayout legt Knoten zentriert in Spalten und Kurven zwischen sie', () => {
  const layout = flowLayout(flow, sections);
  assert.deepEqual(layout.sections.map(section => section.key), ['costs', 'ids'], 'Themen ohne Verbindung fehlen');
  assert.equal(layout.height, FLOW.top + 4 * FLOW.row + FLOW.bottom);
  assert.ok(layout.sections[0].y > layout.docs[0].y, 'kürzere Spalte steht mittig');
  const path = layout.paths.find(item => item.document_id === 'a');
  assert.match(path.d, new RegExp(`^M${layout.docWidth} \\d+(\\.\\d+)? C380 `));
  const narrow = flowLayout(flow, sections, { width: 300 });
  assert.equal(narrow.width, FLOW.minWidth, 'nie schmaler als lesbar');
  assert.equal(narrow.sections[0].x, FLOW.minWidth - narrow.sectionWidth);
  assert.equal(flowLayout(flow, sections, { width: 2000 }).width, FLOW.maxWidth);
  assert.equal(path.width, strokeFor(3));
  assert.equal(strokeFor(40), 14);
  assert.equal(flowLayout(null, sections), null);
});

test('flowFocus hebt verbundene Dokumente und Themen hervor', () => {
  const layout = flowLayout(flow, sections);
  const focus = flowFocus(layout, { section: 'ids' });
  assert.deepEqual([...focus.docs].sort(), ['c', 'd']);
  assert.deepEqual([...flowFocus(layout, { doc: 'd' }).sections].sort(), ['costs', 'ids']);
  assert.equal(flowFocus(layout, null), null);
  assert.equal(clipText('Beitragsrechnung Kfz-Versicherung', 12), 'Beitragsrec…');
});

test('keyValues nimmt reihum je Thema geprüfte Werte mit Bezeichnung', () => {
  const anchor = key => ({ start: 0, end: 1, fact_key: key });
  const state = {
    briefing: { sections: [
      { key: 'costs', sentences: [{ anchors: [anchor('a'), anchor('b'), anchor('a2')] }] },
      { key: 'deadlines', sentences: [{ anchors: [anchor('c')] }, { anchors: [anchor('long')] }] },
      { key: 'ids', sentences: [{ anchors: [anchor('nolabel'), anchor('d')] }] },
    ] },
    evidence: {
      a: { label: 'Jahresbeitrag', value: '419,10 €', sources: [{ id: 'd1', title: 'R.pdf', page: 1 }] },
      a2: { label: 'jahresbeitrag', value: '419,10 €', sources: [] },
      b: { label: 'Schutzbrief', value: '15,00 €', sources: [] },
      c: { label: 'Kündigungsfrist', value: 'innerhalb eines Monats', sources: [] },
      long: { label: 'Leistung', value: 'Schutzbrief im Beitrag enthalten für alle Fahrten', sources: [] },
      nolabel: { label: null, value: '1942', sources: [] },
      d: { label: 'Kundennummer', value: '1942', sources: [] },
    },
  };
  assert.deepEqual(keyValues(state).map(item => item.label), ['Jahresbeitrag', 'Kündigungsfrist', 'Kundennummer', 'Schutzbrief']);
  assert.deepEqual(keyValues(state, 2).map(item => item.key), ['a', 'c']);
  assert.equal(keyValues(state)[0].row.document_id, 'd1');
  assert.deepEqual(keyValues({ briefing: null }), []);
});

test('briefingStart zeigt die Startseite nur bei Fakten ohne Briefing', () => {
  const idle = { status: 'idle', briefing: null, draft: null, can_generate: true };
  const page = briefingStart(idle, 3);
  assert.equal(page.title, 'Das Briefing entsteht im Hintergrund');
  assert.deepEqual(page.actions.map(item => item.key), ['generate', 'sheet']);
  assert.match(page.actions[1].hint, /^3 Fakten/);
  assert.deepEqual(briefingStart({ ...idle, can_generate: false }, 1).actions.map(item => item.key), ['sheet']);
  assert.equal(briefingStart(null, 3), null);
  assert.equal(briefingStart(idle, 0), null);
  assert.equal(briefingStart({ ...idle, status: 'running' }, 3), null);
  // Nach einem Fehlschlag bleibt die Fehlermeldung des Briefings sichtbar.
  const failed = { ...idle, status: 'failed', error: 'Modell nicht erreichbar' };
  assert.equal(briefingStart(failed, 3), null);
  assert.equal(briefingStatus(failed).tone, 'error');
  assert.equal(briefingStart({ ...idle, briefing: { sections: [] } }, 3), null);
});
