/**
 * Gruppierung der Dossier-Fakten (GET /api/case-files/{id}/facts).
 * Die Art bestimmt das Backend per Muster; hier wird nur gefiltert und gruppiert.
 */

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

/** Noch offene Dokumente, die „Jetzt auswerten“ vorziehen kann (nicht schon angefordert). */
export function evaluable(data) {
  const coverage = data?.coverage || {};
  if (data?.extraction?.available === false) return 0;
  return Math.max((coverage.pending || 0) - (coverage.requested || 0), 0);
}

function requestedNote(coverage) {
  const requested = coverage?.requested || 0;
  if (!requested) return '';
  return `${count(requested, 'Dokument ist', 'Dokumente sind')} zur Auswertung angefordert; das lokale Sprachmodell braucht dafür einige Minuten je Dokument.`;
}

/**
 * Leerer Fakten-Reiter als Startseite wie in den anderen Reitern: Frage als
 * Überschrift, darunter Karten mit dem nächsten Schritt. Unterscheidet ein leeres
 * Dossier, ausgeschaltete KI, noch nicht ausgewertete und ausgewertete Dokumente
 * ohne Treffer – eine Quellseite der Wissensbasis allein heißt nicht „ausgewertet“.
 * Karten-Schlüssel: documents, automation, evaluate, settings (mit category).
 */
export function factsStart(data) {
  const coverage = data?.coverage || {};
  const extraction = data?.extraction || {};
  const pending = coverage.pending || 0;
  const evaluated = coverage.evaluated || 0;
  const requested = coverage.requested || 0;
  const documents = { key: 'documents', title: 'Dokument zuordnen', hint: 'Aus dem Archiv auswählen',
    icon: 'mdi-file-document-outline' };
  if (!coverage.documents) {
    return { title: 'Aus welchen Dokumenten kommen die Fakten?', text: '',
      actions: [documents, { key: 'automation', title: 'Automatisch füllen', hint: 'Passende Dokumente per Regel aufnehmen',
        icon: 'mdi-auto-fix' }] };
  }
  if (extraction.available === false) {
    const wiki = extraction.settings === 'wiki';
    return { title: 'Fakten entnimmt das lokale Sprachmodell', text: '',
      actions: [{ key: 'settings', category: extraction.settings || 'local_ai', icon: 'mdi-cog-outline',
        title: wiki ? 'Wissen einschalten' : 'Lokale KI einrichten', hint: extraction.reason || '' }] };
  }
  if (!evaluated && !pending) {
    return { title: 'Keine Texte zum Auswerten', text: 'Die Dokumente dieses Dossiers enthalten keinen erkannten Text.',
      actions: [documents] };
  }
  const open = evaluable(data);
  const timing = extractionTiming(extraction);
  const actions = [];
  if (open) {
    actions.push({ key: 'evaluate', title: 'Jetzt auswerten', icon: 'mdi-play',
      hint: `${count(open, 'Dokument', 'Dokumente')} sofort durchsehen lassen` });
  }
  if (pending > requested) {
    actions.push({ key: 'settings', category: 'background', title: 'Zeitplan ansehen', icon: 'mdi-clock-outline',
      hint: timing.charAt(0).toUpperCase() + timing.slice(1) });
  }
  const failed = failedNote(coverage);
  if (!evaluated) {
    // Mit Fortschrittsanzeige erklärt sie den Stand selbst.
    const note = data?.progress ? '' : requestedNote(coverage);
    return { title: requested ? 'Die Dokumente werden ausgewertet' : 'Noch nicht ausgewertet',
      text: [note, requested >= pending ? '' : failed].filter(Boolean).join(' '), actions,
      progress: requested ? data?.progress || null : null };
  }
  return { title: requested ? 'Die Dokumente werden ausgewertet' : 'Keine wichtigen Fakten gefunden',
    text: [requested && data?.progress ? ''
      : `In ${count(evaluated, 'ausgewertetem Dokument', 'ausgewerteten Dokumenten')} hat das Modell nichts Wichtiges gefunden.`,
    data?.progress ? '' : requestedNote(coverage), failed].filter(Boolean).join(' '),
    actions, progress: requested ? data?.progress || null : null };
}

/** Dauer für Menschen: „unter einer Minute“, „etwa 6 Min.“, „etwa 1 Std. 20 Min.“ */
export function durationText(seconds) {
  if (!seconds || seconds < 60) return 'unter einer Minute';
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `etwa ${minutes} Min.`;
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  return `etwa ${hours} Std.${rest ? ` ${rest} Min.` : ''}`;
}

const WAITING_FOR = {
  starting: 'Startet in wenigen Sekunden …',
  maintenance: 'Startet, sobald die laufende Datensicherung fertig ist.',
  summary: 'Startet, sobald „Stand der Dinge“ fertig ist – beide nutzen dasselbe lokale Modell.',
  other: 'Das Modell beendet gerade ein anderes Dokument; danach ist dieses Dossier dran.',
  stalled: 'Der Hintergrunddienst hat die Auswertung noch nicht übernommen. Er läuft vermutlich gerade nicht oder startet neu.',
};

/**
 * Kopf der Fortschrittsanzeige nach „Jetzt auswerten“: Balken, Zähler, Restzeit und –
 * wenn gerade nichts aus diesem Dossier läuft – woran der Lauf wartet.
 */
export function progressSummary(progress) {
  if (!progress) return null;
  const { total = 0, done = 0, remaining = 0, eta_seconds: eta, waiting_for: waitingFor, items = [] } = progress;
  const running = items.some(item => item.state === 'running');
  return {
    value: total ? Math.round((done / total) * 100) : 0,
    label: `${done} von ${total} ausgewertet`,
    eta: remaining && eta ? `noch ${durationText(eta)}` : '',
    waiting: running ? '' : WAITING_FOR[waitingFor] || WAITING_FOR.starting,
    stalled: !running && waitingFor === 'stalled',
  };
}

/** Stand eines Dokuments in der Fortschrittsliste. ``now`` in Millisekunden. */
export function progressItemText(item, now = Date.now()) {
  if (item.state === 'running') {
    const since = item.started_at ? (now - Date.parse(item.started_at)) / 1000 : 0;
    return since >= 60 ? `läuft seit ${Math.floor(since / 60)} Min.` : 'läuft gerade';
  }
  if (item.state === 'waiting') return 'wartet';
  if (item.state === 'ok') return item.quotes ? count(item.quotes, 'Fakt', 'Fakten') : 'keine Fakten';
  if (item.state === 'failed') return 'gescheitert';
  return 'nicht angefordert';
}

export const PROGRESS_ICONS = {
  waiting: 'mdi-clock-outline', ok: 'mdi-check-circle-outline', failed: 'mdi-alert-circle-outline', open: 'mdi-circle-outline',
};

/** Hinweis zur Abdeckung, wenn es schon Fakten gibt. */
export function coverageNote(data) {
  const coverage = data?.coverage || {};
  const waiting = (coverage.pending || 0) - (coverage.requested || 0);
  return [
    'Wörtliche Zitate, die das lokale Sprachmodell den Dokumenten entnommen hat; jedes ist gegen den Text geprüft.',
    requestedNote(coverage),
    waiting > 0 ? `${count(waiting, 'Dokument wartet', 'Dokumente warten')} noch – ${extractionTiming(data?.extraction)}.` : '',
    failedNote(coverage),
  ].filter(Boolean).join(' ');
}

const GLANCE_RANK = { amount: 0, date: 0, reference: 1 };

/**
 * „Wichtige Fakten“ im Überblick: höchstens ``limit`` Beträge und Termine aus den
 * neuesten Dokumenten (Backend-Reihenfolge); reicht das nicht, füllen Nummern auf.
 * Weitere Fakten (oft Floskeln) bleiben dem Reiter vorbehalten.
 */
export function glanceFacts(facts, limit = 5) {
  return (facts || [])
    .map((fact, index) => ({ fact, index, rank: GLANCE_RANK[fact.kind] }))
    .filter(entry => !entry.fact.hidden && entry.rank !== undefined)
    .sort((a, b) => a.rank - b.rank || a.index - b.index)
    .slice(0, limit)
    .sort((a, b) => a.index - b.index)
    .map(entry => entry.fact);
}

export function factKind(kind) {
  return FACT_KINDS.find(entry => entry.key === kind) || FACT_KINDS[FACT_KINDS.length - 1];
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
