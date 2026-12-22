// Steckbrief im Reiter „Fakten“ und Kernwerte im Überblick: reine Hilfsfunktionen.
// Die Auswertung („Briefing“ im Backend) liefert Überschrift und Themen, die Werte kommen aus den Fakten.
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

// ── Steckbrief ────────────────────────────────────────────────────────────────

/** Themen für Fakten, die die Auswertung keinem Thema zugeordnet hat (wie im Backend: KIND_TOPIC). */
const KIND_TOPIC = { amount: 'costs', date: 'deadlines', reference: 'ids' };
const DEFAULT_GROUPS = [
  { key: 'costs', title: 'Kosten und Zahlungen' },
  { key: 'deadlines', title: 'Fristen und Termine' },
  { key: 'ids', title: 'Nummern und Kennungen' },
];
const OTHER_GROUP = { key: 'other', title: 'Weitere Angaben' };
/** Fristen ohne Datum („innerhalb eines Monats“) erkennt nur ihre Bezeichnung. */
const DEADLINE_LABEL = /frist|fällig|laufzeit|termin/i;
/** Längere Werte stehen unter ihrer Bezeichnung statt daneben. */
const BESIDE_CHARS = 30;
/** Zeilen je Thema, bevor „weitere“ aufklappt. */
export const GROUP_LIMIT = 6;

/** Zusammengeklebte Angaben aus der Texterkennung trennen: „…4465Fax: 0431“ → „…4465 Fax: 0431“. */
function spaced(value) {
  return value.replace(/(?<=[^\s(/])(?=(?:IBAN|BIC|Fax|Tel|Telefon|E-Mail|km-Stand)\s?:)/g, ' ');
}

/** Zeile im Steckbrief: Bezeichnung und Wert; ``stacked``: Der Wert braucht eine eigene Zeile. */
export function profileEntry(fact) {
  const { label, value, long } = factDisplay(fact);
  const repeated = label.trim().toLowerCase() === value.trim().toLowerCase();
  const text = spaced(value);
  return { key: fact.key, fact, label: repeated ? '' : label, value: text, stacked: long || repeated || text.length > BESIDE_CHARS };
}

/**
 * Fakten nach den Themen der Auswertung; ohne Thema entscheiden Art und Bezeichnung, der Rest
 * steht zuletzt unter „Weitere Angaben“. Je Thema kommen kurze Werte vor langen.
 */
export function profileGroups(facts, briefing) {
  const sections = briefing?.sections || [];
  const groups = new Map();
  for (const { key, title } of [...sections, ...DEFAULT_GROUPS, OTHER_GROUP]) {
    if (!groups.has(key)) groups.set(key, { key, title, entries: [] });
  }
  const topics = new Map(sections.flatMap(section => (section.fact_keys || []).map(key => [key, section.key])));
  for (const fact of facts) {
    const topic = (fact.keys || [fact.key]).map(key => topics.get(key)).find(Boolean);
    const fallback = KIND_TOPIC[fact.kind] || (DEADLINE_LABEL.test(fact.label || '') ? 'deadlines' : OTHER_GROUP.key);
    groups.get(topic || fallback).entries.push(profileEntry(fact));
  }
  return [...groups.values()].filter(group => group.entries.length)
    .map(group => ({ ...group, entries: [...group.entries].sort((a, b) => a.stacked - b.stacked) }));
}

/** Themen in Lesereihenfolge auf zwei etwa gleich hohe Spalten verteilen; ``order`` gilt einspaltig. */
export function profileColumns(groups) {
  const columns = [{ height: 0, groups: [] }, { height: 0, groups: [] }];
  groups.forEach((group, order) => {
    const column = columns[1].height < columns[0].height ? columns[1] : columns[0];
    column.groups.push({ ...group, order });
    column.height += 2 + group.entries.slice(0, GROUP_LIMIT).reduce((sum, entry) => sum + (entry.stacked ? 2 : 1), 0);
  });
  return columns.map(column => column.groups).filter(column => column.length);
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
