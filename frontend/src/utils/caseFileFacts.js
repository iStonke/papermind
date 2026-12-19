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
  const { documents: all = 0, evaluated = 0, no_text: noText = 0 } = coverage || {};
  // Dokumente ohne erkannten Text kann niemand auswerten; sie zählen nicht mit.
  const documents = all - noText;
  if (documents <= 0) return '';
  if (evaluated >= documents) return documents === 1 ? 'Aus 1 Dokument' : `Aus allen ${documents} Dokumenten`;
  return `Aus ${evaluated} von ${documents} Dokumenten`;
}

const count = (value, one, many) => `${value} ${value === 1 ? one : many}`;

/** Wann der Lauf „Fakten entnehmen“ offene Dokumente auswertet (Zeitplan im Reiter „Hintergrund“). */
export function extractionTiming(extraction) {
  if (!extraction) return '';
  if (extraction.schedule === 'off') return 'sobald der Lauf „Fakten entnehmen“ gestartet wird';
  if (extraction.schedule === 'night') return `nachts (${extraction.window})`;
  return 'sobald der Hintergrund frei ist';
}

function failedNote(coverage) {
  const failed = coverage?.failed || 0;
  if (!failed) return '';
  const reason = coverage.last_error ? ` (${coverage.last_error})` : '';
  return `Bei ${count(failed, 'Dokument', 'Dokumenten')} ist die Auswertung bisher gescheitert${reason}; der Lauf versucht es erneut.`;
}

/**
 * Leerer Fakten-Reiter: warum leer und was hilft. Unterscheidet ausgeschaltete KI,
 * noch nicht ausgewertete und ausgewertete Dokumente ohne Treffer – eine Quellseite
 * der Wissensbasis allein heißt nicht „ausgewertet“.
 */
export function factsStatus(data) {
  const coverage = data?.coverage || {};
  const extraction = data?.extraction || {};
  const pending = coverage.pending || 0;
  const evaluated = coverage.evaluated || 0;
  if (extraction.available === false) {
    return { title: 'Fakten entnimmt das lokale Sprachmodell.', text: extraction.reason || '',
      action: { label: 'Einstellungen öffnen', category: extraction.settings || 'local_ai' } };
  }
  if (!coverage.documents) {
    return { title: '', text: 'Sobald das Dossier Dokumente enthält, erscheinen hier ihre wichtigsten Fakten.', action: null };
  }
  if (!evaluated && !pending) {
    return { title: '', text: 'Die Dokumente dieses Dossiers enthalten keinen erkannten Text.', action: null };
  }
  const failed = failedNote(coverage);
  const schedule = { label: 'Zeitplan ansehen', category: 'background' };
  if (!evaluated) {
    return { title: 'Noch nicht ausgewertet.',
      text: [`Das lokale Sprachmodell sucht die wichtigsten Stellen aus ${count(pending, 'Dokument', 'Dokumenten')} heraus – ${extractionTiming(extraction)}.`, failed].filter(Boolean).join(' '),
      action: schedule };
  }
  const more = pending ? `${count(pending, 'weiteres Dokument folgt', 'weitere Dokumente folgen')} ${extractionTiming(extraction)}.` : '';
  return { title: '',
    text: [`In ${count(evaluated, 'ausgewertetem Dokument', 'ausgewerteten Dokumenten')} hat das Modell keine wichtigen Fakten gefunden.`, more, failed].filter(Boolean).join(' '),
    action: pending ? schedule : null };
}

/** Hinweis zur Abdeckung, wenn es schon Fakten gibt. */
export function coverageNote(data) {
  const coverage = data?.coverage || {};
  const pending = coverage.pending || 0;
  return [
    'Wörtliche Zitate, die das lokale Sprachmodell den Dokumenten entnommen hat; jedes ist gegen den Text geprüft.',
    pending ? `${count(pending, 'Dokument wartet', 'Dokumente warten')} noch – ${extractionTiming(data?.extraction)}.` : '',
    failedNote(coverage),
  ].filter(Boolean).join(' ');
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
