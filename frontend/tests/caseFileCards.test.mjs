import test from 'node:test';
import assert from 'node:assert/strict';
import { cardEntries, cardRegister, cardRow, factCards, locateFact, searchCards, shortRows } from '../src/utils/caseFileCards.js';

const source = (id, date, more = {}) => ({ id, title: id + '.pdf', date, page: 1, quotes: [], ...more });
const fact = (key, kind, label, value, sources, more = {}) => (
  { key, keys: [key], kind, label, value, text: `${label} ${value}`, quotes: [`${label} ${value}`], sources, hidden: false, ...more });

test('factCards: eine Karte je Dokument, neueste zuerst, undatierte zuletzt', () => {
  const a = source('a', '2025-01-01'), b = source('b', '2026-01-01'), c = source('c', null);
  const cards = factCards([
    fact('1', 'amount', 'Beitrag', '10,00 €', [a, b]), fact('2', 'other', 'Hinweis', 'Text', [c]),
    fact('3', 'other', 'Weg', 'versteckt', [source('d', '2027-01-01')], { hidden: true }),
  ]);
  assert.deepEqual(cards.map(card => [card.id, card.year]), [['b', '2026'], ['a', '2025'], ['c', 'Ohne Datum']]);
  assert.equal(cards[2].main, null);
  assert.deepEqual(factCards(null), []);
});

test('Hauptwert: Summe vor Einzelbetrag vor Termin, nie Versicherungssumme oder Geburtsdatum', () => {
  const doc = [source('a', '2026-01-01')];
  const main = (...facts) => factCards(facts)[0].main?.value;
  const cover = fact('c', 'amount', 'Gefahren des täglichen Lebens', '50 Mio. €', doc);
  const date = fact('d', 'date', 'Fällig am', '15.01.2026', doc);
  assert.equal(main(cover, date, fact('p', 'amount', 'Schutzbrief', '15,00 €', doc), fact('t', 'amount', 'Jahresbeitrag', '419,10 €', doc)), '419,10 €');
  assert.equal(main(cover, date), '15.01.2026');
  assert.equal(main(cover), undefined);
  assert.equal(main(fact('v', 'amount', 'Versicherungssumme', '5000,00 €', doc)), undefined);
  assert.equal(main(fact('g', 'date', 'Geboren am', '21.10.1994', doc)), undefined);
  assert.equal(main(fact('r', 'date', 'Rechnungsdatum', '12.02.2026', doc), fact('n', 'amount', 'Nettobetrag', '1,00 €', doc)), '1,00 €');
  assert.equal(main(fact('s', 'amount', 'Versicherungsteuer', '66,92 €', doc), date), '15.01.2026');
  assert.equal(main(fact('n', 'amount', 'Nettobetrag', '1,00 €', doc), fact('b', 'amount', 'Rechnungsbetrag', '1,19 €', doc)), '1,19 €');
});

test('Derselbe Betrag steht je Karte einmal, Aktionen treffen aber alle Fakten dahinter', () => {
  const doc = [source('a', '2026-01-01')];
  const [card] = factCards([fact('1', 'amount', 'Beitragssumme', '48,28 €', doc), fact('2', 'amount', 'Aktuelle Forderung', '48,28€', doc),
    fact('3', 'date', 'Beginn', '01.01.2026', doc), fact('4', 'date', 'Fällig', '01.01.2026', doc)]);
  assert.deepEqual(cardEntries(card).map(entry => entry.label), ['Beitragssumme', 'Beginn', 'Fällig']);
  assert.deepEqual(card.main.facts.map(item => item.key), ['1', '2']);
  assert.equal(card.main.quotes.length, 2);
});

test('Jede Karte zeigt Zitat und Seite ihres eigenen Dokuments', () => {
  const cards = factCards([fact('a:1', 'amount', 'Beitrag', '10,00 €', [
    source('a', '2026-01-01', { quotes: ['Beitrag A'], page: 3 }), source('b', '2025-01-01', { quotes: ['Beitrag Neu'] })], { keys: ['a:1', 'b:2'] })]);
  assert.deepEqual(cards.map(card => card.main.quotes), [['Beitrag A'], ['Beitrag Neu']]);
  assert.equal(cardRow(cards[0]).page, 3);
  assert.equal(locateFact(cards, 'b:2').card.id, 'b', 'der Beleg führt zu seinem Dokument');
  assert.equal(locateFact(cards, 'x'), null);
  assert.deepEqual(searchCards(cards, 'beitrag neu').map(card => card.id), ['b']);
  assert.equal(searchCards(cards, ' ').length, 2);
});

test('Register fasst erst ab zwei älteren Jahren zusammen', () => {
  const years = (...list) => list.map(year => ({ year }));
  assert.deepEqual(cardRegister(years('5', '4', '4', '3', '2', '1')), { years: ['5', '4', '3', '2', '1'], older: [] });
  assert.deepEqual(cardRegister(years('6', '5', '4', '3', '2', '1')), { years: ['6', '5', '4', '3'], older: ['2', '1'] });
});

test('shortRows hält die Karten gleich hoch und versteckt nie nur eine Zeile', () => {
  const rows = (...list) => ({ rows: list.map(stacked => ({ stacked })) });
  const count = (...list) => shortRows(rows(...list)).length;
  assert.equal(count(), 0);
  assert.equal(count(false, false, false), 3);
  assert.equal(count(false, false, false, false), 4);
  assert.equal(count(false, false, false, false, false), 3);
  assert.equal(count(false, true, true, true), 2);
  assert.equal(count(true, true, true), 1);
});
