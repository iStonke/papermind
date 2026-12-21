import test from 'node:test';
import assert from 'node:assert/strict';
import { briefingActive, briefingMeta, briefingStatus, evidenceOf, sentenceParts } from '../src/utils/caseFileBriefing.js';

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
    { progress: { total: 5, done: 2, remaining: 3, waiting_for: 'night', items: [] } });
  assert.equal(extracting.text, 'Fakten werden entnommen: 2 von 5 Dokumenten');
  assert.match(extracting.detail, /Nachtfenster/);
  assert.equal(briefingStatus({ status: 'running', stage: 'assign' }).text, 'Die Fakten werden Themen zugeordnet …');
  assert.equal(briefingStatus({ status: 'running', stage: 'write', progress: { section: 2, sections: 3 },
    draft: { sections: [{ title: 'Kosten' }, { title: 'Fristen' }] } }).text, 'Thema 2 von 3 wird geschrieben: Fristen …');
});

test('briefingMeta nennt Belege, verworfene Sätze, Datum und Dauer', () => {
  assert.equal(briefingMeta({}), '');
  assert.equal(briefingMeta({
    fact_count: 19, created_at: '2026-12-21T09:00:00Z',
    briefing: { rejected: [{ text: 'a' }, { text: '' }], duration_seconds: 380 },
  }), 'aus 19 Belegen · 1 Satz verworfen · 21.12.2026 · in etwa 6 Min.');
});

test('evidenceOf liefert Zitat und erste Quelle als Vorschauzeile', () => {
  const state = { evidence: { a: { text: 'Beitrag 419,10 €', sources: [
    { id: 'd1', title: 'Rechnung.pdf', date: '2024-01-01', page: 2 }, { id: 'd2', title: 'Brief.pdf' }] } } };
  const evidence = evidenceOf(state, 'a');
  assert.deepEqual(evidence.row, { document_id: 'd1', title: 'Rechnung.pdf', document_date: '2024-01-01', page: 2 });
  assert.equal(evidence.more, 1);
  assert.equal(evidenceOf(state, 'zz'), null);
});
