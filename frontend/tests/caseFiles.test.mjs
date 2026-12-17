import test from 'node:test';
import assert from 'node:assert/strict';
import { groupFiles, possibleParents, period } from '../src/utils/caseFiles.js';
import { normalizeSidebarSelection } from '../src/utils/sidebarSelection.js';
import { buildSidebarShowCaseFilesPatch } from '../src/utils/settingsApi.js';

const categories = [{ value: 'home', title: 'Wohnen' }, { value: 'contract', title: 'Verträge' }];
const rows = [
  { id: '1', title: 'Wohnung', description: 'Kiel', category: 'home', updated_at: '2025-03-01' },
  { id: '2', title: 'Internet', parent_id: '1', category: 'contract', closed: true, updated_at: '2026-03-01' },
  { id: '3', title: 'Verlängerung', parent_id: '2', category: 'contract', updated_at: '2024-01-01' },
];

test('search combines description, category, status and grouping', () => {
  assert.equal(groupFiles(rows, categories, { search: 'WOHNEN kiel' })[0].rows[0].id, '1');
  assert.equal(groupFiles(rows, categories, { state: 'closed', category: 'home' }).length, 0);
  assert.deepEqual(groupFiles(rows, categories, { state: 'active', grouped: true }).map(g => g.title), ['Wohnen', 'Verträge']);
  assert.deepEqual(groupFiles(rows, categories, {})[0].rows.map(r => r.id), ['2','1','3']);
  assert.deepEqual(groupFiles(rows, categories, { sort: 'name' })[0].rows.map(r => r.id), ['2','3','1']);
});
test('parent choices exclude self and descendants', () => {
  assert.deepEqual(possibleParents(rows, '1'), []);
  assert.deepEqual(possibleParents(rows, '2'), [rows[0]]);
  assert.equal(possibleParents(rows, null).length, 3);
});
test('dates respect single-day events and open periods', () => {
  assert.equal(period({period_start:'2024-01-08',period_end:'2024-01-08'}), '08.01.2024');
  assert.equal(period({period_start:'2024-01-08'}), 'Ab 08.01.2024');
  assert.equal(period({period_end:'2024-01-08'}), 'Bis 08.01.2024');
});
test('personal case files retain sidebar settings and route', () => {
  const value = 'case-files';
  assert.equal(normalizeSidebarSelection({kind:'route', value}).value, value);
  assert.deepEqual(buildSidebarShowCaseFilesPatch(false), {ui: {sidebar_show_case_files:false}});
});

import { participants, timeline, dateLabel } from '../src/utils/caseFiles.js';

const detail = {
  events: [{ id: 'later', occurred_on: '2026-03-01' }, { id: 'early', occurred_on: '2023-02-01' }],
  links: [
    { id: 'pdf', document_id: 'p', document_date: '2025-11-30', sender_id: 's', sender: 'Firma' },
    { id: 'unknown', document_id: 'u', sender_id: 's', sender: 'Firma' },
    { id: 'manual', correspondent_id: 's', title: 'Firma GmbH', role: 'Vermieter' },
    { id: 'note', note_id: 'n' }, { id: 'other', related_id: 'r' },
  ],
};

test('chronology combines dated documents and events without assigning an invented date', () => {
  assert.deepEqual(timeline(detail).map(r => r.id), ['later', 'pdf', 'early', 'unknown']);
  assert.deepEqual(timeline(detail, 'all', true).map(r => r.id), ['early', 'pdf', 'later', 'unknown']);
  assert.deepEqual(timeline(detail, 'document').map(r => r.id), ['pdf', 'unknown']);
  assert.deepEqual(timeline(detail, 'event').map(r => r.id), ['later', 'early']);
  assert.equal(dateLabel('2025-11-30'), '30.11.2025');
  assert.equal(dateLabel(null), 'Ohne Datum');
});

test('manual roles and inferred participants merge independently of input order', () => {
  for (const links of [detail.links, [...detail.links].reverse()]) {
    const people = participants(links);
    assert.equal(people.length, 1);
    assert.equal(people[0].role, 'Vermieter');
    assert.equal(people[0].documents.length, 2);
    assert.equal(people[0].title, 'Firma GmbH');
  }
  assert.equal(participants(detail.links.filter(row => !row.correspondent_id))[0].title, 'Firma');
});

import { filterByOrigin, hierarchyGroups } from '../src/utils/caseFiles.js';

const tree = [
  { id: 'a', title: 'Wohnung' },
  { id: 'b', title: 'Auto' },
  { id: 'c', title: 'Strom', parent_id: 'a' },
  { id: 'd', title: 'Internet', parent_id: 'a', is_favorite: true },
  { id: 'e', title: 'Alt', closed: true },
  { id: 'g', title: 'Zähler', parent_id: 'c' },
];

test('hierarchy groups keep subtrees together and lift orphans', () => {
  const groups = hierarchyGroups(tree.filter(r => r.id !== 'c'), tree);
  assert.equal(groups[0].title, 'Wohnung');
  assert.deepEqual(groups[0].rows.map(r => [r.id, r.depth]), [['a', 0], ['d', 1], ['g', 1]]);
  assert.equal(groups.at(-1).title, 'Einzelne Dossiers');
});

test('overview filters automatic, favourite and document-count views', () => {
  const rows = [{ id: '1', title: 'A', category: 'home', rules_enabled: true, updated_at: '2025-01-01', document_count: 1 },
    { id: '2', title: 'B', category: 'home', is_favorite: true, updated_at: '2025-02-01', document_count: 4 }];
  assert.deepEqual(groupFiles(rows, categories, { kind: 'auto' })[0].rows.map(r => r.id), ['1']);
  assert.deepEqual(groupFiles(rows, categories, { kind: 'manual' })[0].rows.map(r => r.id), ['2']);
  assert.deepEqual(groupFiles(rows, categories, { favorites: true })[0].rows.map(r => r.id), ['2']);
  assert.deepEqual(groupFiles(rows, categories, { sort: 'documents' })[0].rows.map(r => r.id), ['2', '1']);
  assert.deepEqual(groupFiles(rows, categories, { grouped: 'automation' }).map(g => [g.title, g.rows.map(r => r.id)]),
    [['Automatisch', ['1']], ['Manuell', ['2']]]);
  assert.deepEqual(groupFiles(rows, categories, { grouped: 'automation', kind: 'manual' }).map(g => g.title), ['Manuell']);
  assert.equal(groupFiles(rows, categories, { grouped: 'category' })[0].title, 'Wohnen');
});

test('origin filter treats "both" as manual and automatic', () => {
  const docs = [{ origin: 'manual' }, { origin: 'rule' }, { origin: 'both' }];
  assert.equal(filterByOrigin(docs, 'manual').length, 2);
  assert.equal(filterByOrigin(docs, 'rule').length, 2);
  assert.equal(filterByOrigin(docs, 'all').length, 3);
});
