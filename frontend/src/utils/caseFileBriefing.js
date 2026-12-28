// Zusammenfassung im Reiter „Fakten“ und Kernwerte im Überblick: reine Hilfsfunktionen.
// Die Auswertung („Briefing“ im Backend) liefert Kernsatz und geprüfte Sätze, die Werte kommen aus den Fakten.
import { factDisplay, progressSummary, sourceRow } from './caseFileFacts.js';

/** Ein Lauf ist angefordert oder läuft: Die Oberfläche fragt dann regelmäßig nach. */
export function briefingActive(state) {
  return ['requested', 'running'].includes(state?.status);
}

/**
 * Statuszeile eines Durchgangs – oder null, wenn nichts läuft.
 * ``facts`` ist die Antwort von GET /facts: Solange dort Dokumente angefordert sind,
 * entnimmt „Fakten entnehmen“ noch, und die Auswertung wartet darauf.
 */
export function briefingStatus(state, facts) {
  if (state?.status === 'running') {
    if (state.stage === 'assign') return { tone: 'busy', text: 'Die Fakten werden Themen zugeordnet …' };
    if (state.stage === 'headline') return { tone: 'busy', text: 'Die Überschrift wird formuliert …' };
    const progress = state.progress || {};
    const title = state.draft?.sections?.[(progress.section || 1) - 1]?.title;
    const step = progress.sections ? ` ${progress.section} von ${progress.sections}` : '';
    return { tone: 'busy', text: `Thema${step} wird ausgewertet${title ? `: ${title}` : ''} …` };
  }
  const progress = facts?.progress;
  if (progress?.remaining) {
    const summary = progressSummary(progress);
    return { tone: 'busy', text: `Fakten werden entnommen: ${progress.done} von ${progress.total} Dokumenten`,
      detail: summary.waiting || summary.eta };
  }
  if (state?.status === 'requested') return { tone: 'busy', text: 'Wartet auf das lokale Modell …' };
  if (state?.status === 'failed') return { tone: 'error', text: state.error || 'Die Auswertung ist fehlgeschlagen.' };
  return null;
}

// ── Zeile einer Karteikarte ──────────────────────────────────────────────────
/** Längere Werte stehen unter ihrer Bezeichnung statt daneben. */
const BESIDE_CHARS = 30;

/** Zusammengeklebte Angaben aus der Texterkennung trennen: „…4465Fax: 0431“ → „…4465 Fax: 0431“. */
function spaced(value) {
  return value.replace(/(?<=[^\s(/])(?=(?:IBAN|BIC|Fax|Tel|Telefon|E-Mail|km-Stand)\s?:)/g, ' ');
}

/** Zeile einer Karte: Bezeichnung und Wert; ``stacked``: Der Wert braucht eine eigene Zeile. */
export function profileEntry(fact) {
  const { label, value, long } = factDisplay(fact);
  const repeated = label.trim().toLowerCase() === value.trim().toLowerCase();
  const text = spaced(value);
  return { key: fact.key, fact, label: repeated ? '' : label, value: text, stacked: long || repeated || text.length > BESIDE_CHARS };
}

// ── Zusammenfassung ───────────────────────────────────────────────────────────
/** Mehr Sätze je Thema machen die Spalte unübersichtlich. */
export const SUMMARY_SENTENCES = 2;
const HEADLINE_WORDS = 16;
/** Kleine Modelle schreiben statt eines Kernsatzes gern über das Dossier selbst. */
const HEADLINE_META = /dossier|überblick|papermind|relevan|zusammenfass|\bfakten\b|\bbelege?\b/i;

/** Satz → Stücke; Stücke mit ``key`` verweisen auf einen Fakt. */
export function sentenceParts({ text, anchors = [] }) {
  const parts = [];
  let at = 0;
  // Python zählt Zeichen, JavaScript UTF-16-Einheiten.
  const chars = [...text];
  for (const { start, end, fact_key: key } of anchors) {
    if (start < at) continue;
    if (start > at) parts.push({ text: chars.slice(at, start).join('') });
    parts.push({ text: chars.slice(start, end).join(''), key });
    at = end;
  }
  if (at < chars.length) parts.push({ text: chars.slice(at).join('') });
  return parts;
}

/** Zusammenfassung für die Seitenleiste oder null; ``headline`` ist leer, wenn sie nichts aussagt. */
export function factSummary(briefing) {
  const sections = (briefing?.sections || []).map(({ key, title, sentences }) => (
    { key, title, sentences: sentences.slice(0, SUMMARY_SENTENCES).map(sentenceParts) })).filter(section => section.sentences.length);
  if (!sections.length) return null;
  const headline = briefing.headline || '';
  const useful = headline.split(/\s+/).length <= HEADLINE_WORDS && !HEADLINE_META.test(headline);
  return { headline: useful ? headline : '', sections };
}

// ── Kernwerte für den „Stand der Dinge“ ───────────────────────────────────────
const VALUE_CHARS = 28;
const LABEL_CHARS = 32;

/**
 * Bis zu ``max`` geprüfte Kernwerte aus der Auswertung: Bezeichnung + Wert eines Ankers.
 * Reihum je Thema (erst ein Wert pro Thema, dann auffüllen), jeder Wert nur einmal;
 * lange Werte und Fakten ohne KI-Bezeichnung bleiben draußen.
 */
export function keyValues(state, max = 4) {
  const sections = state?.briefing?.sections || [];
  const evidence = state?.evidence || {};
  const lists = sections.map(section => section.sentences
    .flatMap(sentence => (sentence.anchors || []).map(anchor => anchor.fact_key))
    .filter(key => {
      const item = evidence[key];
      return item?.label && item?.value && item.value.length <= VALUE_CHARS && item.label.length <= LABEL_CHARS;
    }));
  const picked = [];
  const seen = new Set();
  for (let round = 0; picked.length < max && lists.some(list => list.length > round); round += 1) {
    for (const list of lists) {
      const key = list[round];
      if (!key || picked.length >= max) continue;
      const item = evidence[key];
      const id = `${item.label}|${item.value}`.toLowerCase();
      if (seen.has(id) || picked.some(entry => entry.key === key)) continue;
      seen.add(id);
      const source = item.sources?.[0];
      picked.push({ key, label: item.label, value: item.value, row: source ? sourceRow(source) : null });
    }
  }
  return picked;
}
