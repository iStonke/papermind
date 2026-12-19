/**
 * Gruppierung der Dossier-Fakten (GET /api/case-files/{id}/facts).
 * Die Art bestimmt das Backend per Muster; hier wird nur gefiltert und gruppiert.
 */
import { dateLabel } from './caseFiles.js';

export const FACT_KINDS = [
  { key: 'amount', title: 'Beträge', icon: 'mdi-currency-eur' },
  { key: 'date', title: 'Termine & Daten', icon: 'mdi-calendar-outline' },
  { key: 'reference', title: 'Nummern & Kennungen', icon: 'mdi-numeric' },
  { key: 'other', title: 'Weitere Fakten', icon: 'mdi-text-box-outline' },
];

function fold(value) {
  return String(value || '').toLocaleLowerCase('de-DE').normalize('NFKD').replace(/[\u0300-\u036f]/g, '');
}

/** Suche über Zitat, Stichwort und Dokumenttitel; alle Wörter müssen vorkommen. */
export function filterFacts(facts, query) {
  const words = fold(query).split(/\s+/).filter(Boolean);
  if (!words.length) return facts;
  return facts.filter(fact => {
    const haystack = fold([fact.text, fact.subject, ...fact.sources.map(source => source.title)].join(' '));
    return words.every(word => haystack.includes(word));
  });
}

/** „Nach Art“: feste Reihenfolge, leere Gruppen entfallen. */
export function groupByKind(facts) {
  return FACT_KINDS.map(kind => ({ ...kind, facts: facts.filter(fact => fact.kind === kind.key) }))
    .filter(group => group.facts.length);
}

/** „Nach Dokument“: eine Gruppe je Erstbeleg, in der Reihenfolge des Backends (neueste zuerst). */
export function groupByDocument(facts) {
  const groups = new Map();
  for (const fact of facts) {
    const source = fact.sources[0];
    if (!groups.has(source.id)) {
      groups.set(source.id, { key: source.id, title: source.title, subtitle: dateLabel(source.date),
        icon: 'mdi-file-document-outline', document: source, facts: [] });
    }
    groups.get(source.id).facts.push(fact);
  }
  return [...groups.values()];
}

/** Zeile für die Vorschau: Dokument samt Seite des Belegs. */
export function sourceRow(source) {
  return { document_id: source.id, title: source.title, document_date: source.date, page: source.page || null };
}

/** Dokumente in Faktenreihenfolge (je Dokument einmal) – zum Blättern in der Vorschau. */
export function factDocuments(facts) {
  const seen = new Set();
  return facts.flatMap(fact => fact.sources).filter(source => !seen.has(source.id) && seen.add(source.id)).map(sourceRow);
}

export function coverageLabel(coverage) {
  const { documents = 0, evaluated = 0 } = coverage || {};
  if (!documents) return '';
  if (evaluated >= documents) return documents === 1 ? 'Aus 1 Dokument' : `Aus allen ${documents} Dokumenten`;
  return `Aus ${evaluated} von ${documents} Dokumenten`;
}

/**
 * Notizinhalt für „In Notiz übernehmen“: je Fakt ein Zitat-Block (ocrQuote) mit
 * Dokument und Seite des ersten Belegs; darunter Platz für eigene Gedanken.
 * Die Zitat-Blöcke verknüpfen die Notiz automatisch mit den Dokumenten.
 */
export function factsNoteBody(facts) {
  const quotes = facts.map(fact => {
    const source = fact.sources[0] || {};
    return { type: 'ocrQuote', attrs: { text: fact.text, docId: source.id || null, docTitle: source.title || '',
      page: source.page || null, bbox: null, origin: 'fact' } };
  });
  return { type: 'doc', content: [...quotes, { type: 'paragraph' }] };
}
