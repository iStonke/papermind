// Karteikarten im Reiter „Fakten“: reine Hilfsfunktionen. Eine Karte zeigt die Fakten eines Dokuments.
import { filterFacts, sourceRow } from './caseFileFacts.js';
import { profileEntry } from './caseFileBriefing.js';

/** Platz für Zeilen, bevor „weitere“ aufklappt; Sätze zählen doppelt. So bleiben die Karten gleich hoch. */
export const CARD_ROWS = 3;
/** So viele Jahre stehen einzeln im Register, frühere liegen unter „Älter“. */
export const REGISTER_YEARS = 4;
const UNDATED = 'Ohne Datum';
/** Längere Werte eignen sich nicht als große Zeile. */
const MAIN_CHARS = 16;

// Versicherungssummen sind Obergrenzen, keine Kosten: nie der Hauptwert einer Karte.
const COVERAGE = /versicherungssumme|deckung|\b(?:mio|mrd)\b/i;
const TOTAL = /summe|gesamt|beitrag|forderung|betrag|zahlen|brutto|miete|preis/i;
const MINOR = /steuer|mwst|rabatt|nachlass|zuschlag|selbstbeteiligung/i;
// Das Rechnungsdatum steht schon im Kopf der Karte.
const PLAIN_DATE = /geboren|geburt|rechnungsdatum|ausstellungsdatum|^datum$/i;

/** Eignung als Hauptwert (kleiner ist besser), null: ungeeignet. */
function mainRank({ fact, label, value, stacked }) {
  if (stacked || value.length > MAIN_CHARS || !/\d/.test(value) || COVERAGE.test(`${label} ${value}`)) return null;
  if (fact.kind === 'date') return PLAIN_DATE.test(label) ? null : 3;
  if (fact.kind !== 'amount') return null;
  if (MINOR.test(label)) return 4;
  if (/netto/i.test(label)) return 2;
  return TOTAL.test(label) ? 0 : 1;
}

/** Derselbe Betrag unter zwei Bezeichnungen („48,28 €“, „48,28€“) steht auf einer Karte nur einmal. */
function sameKey({ fact, label, value }) {
  const plain = text => text.toLowerCase().replace(/\s+/g, '');
  return fact.kind === 'amount' && /\d/.test(value) && value.length <= MAIN_CHARS ? plain(value) : `${plain(label)}|${plain(value)}`;
}

function cardEntry(fact, source) {
  // Dasselbe Zitat in mehreren Dokumenten: Die Karte zeigt die Fundstelle ihres eigenen.
  const quotes = source.quotes?.length ? source.quotes : fact.quotes?.length ? fact.quotes : [fact.text];
  return { ...profileEntry(fact), facts: [fact], source, quotes };
}

function buildCard({ source, entries }) {
  const unique = new Map();
  for (const entry of entries) {
    const known = unique.get(sameKey(entry));
    if (!known) { unique.set(sameKey(entry), entry); continue; }
    known.facts.push(...entry.facts);
    known.quotes = [...new Set([...known.quotes, ...entry.quotes])];
  }
  const rows = [...unique.values()];
  const ranked = rows.map(entry => ({ entry, rank: mainRank(entry) })).filter(item => item.rank !== null)
    .sort((a, b) => a.rank - b.rank);
  const main = ranked[0]?.entry || null;
  return {
    id: source.id, title: source.title, date: source.date || null,
    year: source.date ? source.date.slice(0, 4) : UNDATED,
    main,
    // Kurze Werte vor Sätzen.
    rows: rows.filter(entry => entry !== main).sort((a, b) => a.stacked - b.stacked),
  };
}

/** Zeilen der zugeklappten Karte; eine einzelne weitere lohnt den Knopf nicht. */
export function shortRows(card) {
  let room = CARD_ROWS;
  const count = card.rows.findIndex(entry => { room -= entry.stacked ? 2 : 1; return room < 0; });
  if (count < 0 || card.rows.length - count === 1) return card.rows;
  return card.rows.slice(0, Math.max(count, 1));
}

/** Sichtbare Fakten → Karten, neueste Dokumente zuerst, undatierte zuletzt. */
export function factCards(facts) {
  const documents = new Map();
  for (const fact of facts || []) {
    if (fact.hidden) continue;
    for (const source of fact.sources) {
      if (!documents.has(source.id)) documents.set(source.id, { source, entries: [] });
      documents.get(source.id).entries.push(cardEntry(fact, source));
    }
  }
  return [...documents.values()].map(buildCard).sort((a, b) => (b.date || '').localeCompare(a.date || ''));
}

export function cardEntries(card) {
  return card ? [card.main, ...card.rows].filter(Boolean) : [];
}

/** Karten, auf denen ein Fakt zur Suche passt; gesucht wird nur in den Angaben der Karte selbst. */
export function searchCards(cards, query) {
  if (!query.trim()) return cards;
  return cards.filter(card => filterFacts(cardEntries(card).flatMap(entry => entry.facts.map(fact => (
    { ...fact, text: '', quotes: entry.quotes, sources: [entry.source] }))), query).length);
}

/** Register: die neuesten Jahre einzeln, der Rest unter „Älter“ – außer es wäre nur eines. */
export function cardRegister(cards) {
  const years = [...new Set(cards.map(card => card.year))];
  if (years.length <= REGISTER_YEARS + 1) return { years, older: [] };
  return { years: years.slice(0, REGISTER_YEARS), older: years.slice(REGISTER_YEARS) };
}

/** Karte und Zeile zu einem Belegschlüssel („Dokument:Hash“); bevorzugt das Dokument des Belegs. */
export function locateFact(cards, key) {
  const has = entry => entry.facts.some(fact => (fact.keys || [fact.key]).includes(key));
  const hits = cards.filter(card => cardEntries(card).some(has));
  const card = hits.find(item => key.startsWith(item.id + ':')) || hits[0];
  return card ? { card, entry: cardEntries(card).find(has) } : null;
}

export function cardRow(card, entry = card.main || card.rows[0]) {
  return sourceRow(entry.source);
}
