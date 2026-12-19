import test from 'node:test';
import assert from 'node:assert/strict';
import {
  coverageLabel, factDocuments, filterFacts, groupByDocument, groupByKind, sourceRow,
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

test('groups by the first source document in backend order', () => {
  const groups = groupByDocument(facts);
  assert.deepEqual(groups.map(group => [group.key, group.facts.map(fact => fact.key)]), [['doc-2', ['a', 'c']], ['doc-1', ['b']]]);
  assert.equal(groups[0].subtitle, '30.04.2026');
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
