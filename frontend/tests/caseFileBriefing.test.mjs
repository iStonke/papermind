import test from 'node:test';
import assert from 'node:assert/strict';
import {
  GROUP_LIMIT, briefingActive, briefingStatus, keyValues, profileColumns, profileEntry, profileGroups,
} from '../src/utils/caseFileBriefing.js';

test('briefingStatus beschreibt Anforderung, Schritte und Fehler', () => {
  assert.equal(briefingStatus({ status: 'idle' }), null);
  assert.equal(briefingStatus(null, null), null);
  assert.equal(briefingActive({ status: 'requested' }), true);
  assert.equal(briefingActive({ status: 'failed' }), false);
  assert.deepEqual(briefingStatus({ status: 'failed', error: 'Ollama weg' }), { tone: 'error', text: 'Ollama weg' });
  assert.equal(briefingStatus({ status: 'requested' }).text, 'Wartet auf das lokale Modell …');
  const extracting = { progress: { total: 5, done: 2, remaining: 3, waiting_for: 'summary', items: [] } };
  for (const state of [{ status: 'requested' }, { status: 'idle' }, null]) {
    const status = briefingStatus(state, extracting);
    assert.equal(status.text, 'Fakten werden entnommen: 2 von 5 Dokumenten');
    assert.match(status.detail, /Stand der Dinge/);
  }
  assert.equal(briefingStatus({ status: 'running', stage: 'assign' }).text, 'Die Fakten werden Themen zugeordnet …');
  assert.equal(briefingStatus({ status: 'running', stage: 'write', progress: { section: 2, sections: 3 },
    draft: { sections: [{ title: 'Kosten' }, { title: 'Fristen' }] } }).text, 'Thema 2 von 3 wird ausgewertet: Fristen …');
});

const fact = (key, kind, label, value, more = {}) => ({ key, keys: [key], kind, label, value, text: `${label} ${value}`, sources: [], ...more });

test('profileEntry trennt kurze Werte, lange Werte und wiederholte Bezeichnungen', () => {
  assert.deepEqual({ ...profileEntry(fact('a', 'amount', 'Schutzbrief', '15,00 €')), fact: null },
    { key: 'a', fact: null, label: 'Schutzbrief', value: '15,00 €', stacked: false });
  assert.equal(profileEntry(fact('b', 'other', 'Umfang', 'Schutz für alle Fahrten im In- und Ausland')).stacked, true);
  const repeated = profileEntry(fact('c', 'other', 'Kostenlos', 'kostenlos'));
  assert.deepEqual([repeated.label, repeated.value, repeated.stacked], ['', 'kostenlos', true]);
  assert.equal(profileEntry(fact('d', 'reference', 'Kontakt', 'Tel: 0431-1234Fax: 0431-5678')).value, 'Tel: 0431-1234 Fax: 0431-5678');
  assert.equal(profileEntry(fact('e', 'reference', 'Konto', 'IBAN: DE12 BIC: ABC')).value, 'IBAN: DE12 BIC: ABC', 'getrennte Angaben bleiben');
});

test('profileGroups folgt den Themen der Auswertung und verliert keinen Fakt', () => {
  const facts = [
    fact('long', 'amount', 'Hinweis', 'Der Betrag gilt nur bei Zahlung im Voraus'),
    fact('a', 'amount', 'Beitrag', '419,10 €'),
    fact('b', 'other', 'Fahrzeug', 'Kombi', { keys: ['b', 'b-doppelt'] }),
    fact('c', 'date', 'Rechnungsdatum', '12.02.2026'),
    fact('d', 'other', 'Kündigungsfrist', 'innerhalb eines Monats'),
    fact('e', 'other', 'Hotline', 'kostenlos'),
  ];
  const briefing = { sections: [
    { key: 'subject', title: 'Fahrzeug', fact_keys: ['b-doppelt'] }, { key: 'costs', title: 'Beiträge', fact_keys: ['a', 'weg'] }] };
  const shape = groups => groups.map(group => [group.title, group.entries.map(entry => entry.key)]);
  assert.deepEqual(shape(profileGroups(facts, briefing)), [
    ['Fahrzeug', ['b']], ['Beiträge', ['a', 'long']], ['Fristen und Termine', ['c', 'd']], ['Weitere Angaben', ['e']]]);
  assert.deepEqual(shape(profileGroups(facts, null)), [
    ['Kosten und Zahlungen', ['a', 'long']], ['Fristen und Termine', ['c', 'd']], ['Weitere Angaben', ['b', 'e']]]);
  assert.deepEqual(profileGroups([], briefing), []);
});

test('profileColumns verteilt Themen gleichmäßig und merkt sich die Lesereihenfolge', () => {
  const group = (key, count) => ({ key, title: key, entries: Array.from({ length: count }, () => ({ stacked: false })) });
  const columns = profileColumns([group('a', GROUP_LIMIT + 20), group('b', 2), group('c', 2), group('d', 1)]);
  assert.deepEqual(columns.map(column => column.map(item => [item.key, item.order])), [[['a', 0], ['d', 3]], [['b', 1], ['c', 2]]]);
  assert.equal(profileColumns([group('a', 3)]).length, 1);
  assert.deepEqual(profileColumns([]), []);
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
