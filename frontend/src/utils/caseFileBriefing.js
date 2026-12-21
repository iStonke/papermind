// Briefing im Reiter „Fakten“: reine Hilfsfunktionen für Text, Belege und Zustand.
import { durationText, progressSummary, sourceRow } from './caseFileFacts.js';

/** Symbol je festem Thema (Schlüssel aus dem Backend, siehe case_file_briefing.CATEGORIES). */
export const SECTION_ICONS = {
  subject: 'mdi-information-outline',
  costs: 'mdi-currency-eur',
  deadlines: 'mdi-calendar-clock',
  terms: 'mdi-shield-check-outline',
  parties: 'mdi-account-outline',
  ids: 'mdi-numeric',
};

/** Satz → Textteile; Teile mit ``key`` sind Beleg-Anker. Ungültige oder überlappende Anker fallen weg. */
export function sentenceParts(text, anchors = []) {
  const parts = [];
  let at = 0;
  for (const anchor of [...anchors].sort((a, b) => a.start - b.start)) {
    if (anchor.start < at || anchor.end > text.length || anchor.end <= anchor.start) continue;
    if (anchor.start > at) parts.push({ text: text.slice(at, anchor.start) });
    parts.push({ text: text.slice(anchor.start, anchor.end), key: anchor.fact_key });
    at = anchor.end;
  }
  if (at < text.length) parts.push({ text: text.slice(at) });
  return parts;
}

/** Ein Lauf ist angefordert oder läuft: Die Oberfläche fragt dann regelmäßig nach. */
export function briefingActive(state) {
  return ['requested', 'running'].includes(state?.status);
}

/**
 * Statuszeile eines Durchgangs – oder null, wenn nichts läuft.
 * ``facts`` ist die Antwort von GET /facts: Solange dort Dokumente angefordert sind,
 * entnimmt „Fakten entnehmen“ noch, und das Briefing wartet darauf.
 */
export function briefingStatus(state, facts) {
  if (!state) return null;
  if (state.status === 'failed') return { tone: 'error', text: state.error || 'Das Briefing konnte nicht erstellt werden.' };
  if (state.status === 'requested') {
    const progress = facts?.progress;
    if (progress?.remaining) {
      const summary = progressSummary(progress);
      return { tone: 'busy', text: `Fakten werden entnommen: ${progress.done} von ${progress.total} Dokumenten`,
        detail: summary.waiting || summary.eta };
    }
    return { tone: 'busy', text: 'Wartet auf das lokale Modell …' };
  }
  if (state.status !== 'running') return null;
  if (state.stage === 'assign') return { tone: 'busy', text: 'Die Fakten werden Themen zugeordnet …' };
  if (state.stage === 'headline') return { tone: 'busy', text: 'Der Kernsatz wird formuliert …' };
  const progress = state.progress || {};
  const title = state.draft?.sections?.[(progress.section || 1) - 1]?.title;
  const step = progress.sections ? ` ${progress.section} von ${progress.sections}` : '';
  return { tone: 'busy', text: `Thema${step} wird geschrieben${title ? `: ${title}` : ''} …` };
}

/** Fußzeile: „aus 19 Belegen · 2 verworfen · 21.12.2026 · in etwa 6 Min.“ */
export function briefingMeta(state) {
  const briefing = state?.briefing;
  if (!briefing) return '';
  const parts = [];
  if (state.fact_count) parts.push(`aus ${state.fact_count} ${state.fact_count === 1 ? 'Beleg' : 'Belegen'}`);
  const rejected = briefing.rejected?.filter(item => item.text).length || 0;
  if (rejected) parts.push(`${rejected} ${rejected === 1 ? 'Satz' : 'Sätze'} verworfen`);
  if (state.created_at) parts.push(new Date(state.created_at).toLocaleDateString('de-DE'));
  if (briefing.duration_seconds) parts.push(`in ${durationText(briefing.duration_seconds)}`);
  return parts.join(' · ');
}

/** Beleg eines Ankers: Zitat und erste Quelle als Vorschauzeile. */
export function evidenceOf(state, key) {
  const evidence = state?.evidence?.[key];
  if (!evidence) return null;
  const source = evidence.sources?.[0];
  return { ...evidence, row: source ? sourceRow(source) : null, more: Math.max((evidence.sources?.length || 0) - 1, 0) };
}

// ── Quellenfluss ──────────────────────────────────────────────────────────────
// Links die Dokumente, rechts die Themen, dazwischen die Prüflinie. Kurvenstärke = Anzahl
// belegter Fakten. Mehr als ``maxDocs`` Dokumente: die stärksten einzeln, der Rest gebündelt.
export const FLOW = { width: 760, minWidth: 460, maxWidth: 900, row: 50, node: 40, top: 26, bottom: 8 };
export const MORE_DOCUMENTS = 'more';

function weightOf(links, id) {
  return links.filter(link => link.document_id === id).reduce((sum, link) => sum + link.count, 0);
}

/** Dokumente bündeln: (Dokumente, Verbindungen) mit höchstens ``maxDocs`` Knoten. */
export function bundleDocuments(flow, maxDocs = 6) {
  const docs = flow.documents.map(doc => ({ ...doc, ids: [doc.id], weight: weightOf(flow.links, doc.id) }));
  if (docs.length <= maxDocs) return { docs, links: flow.links.map(link => ({ ...link })) };
  const kept = new Set([...docs].sort((a, b) => b.weight - a.weight).slice(0, maxDocs - 1).map(doc => doc.id));
  const rest = docs.filter(doc => !kept.has(doc.id));
  const bundle = {
    id: MORE_DOCUMENTS, title: `weitere ${rest.length} Dokumente`, date: null, ids: rest.map(doc => doc.id),
    facts: rest.reduce((sum, doc) => sum + doc.facts, 0), weight: rest.reduce((sum, doc) => sum + doc.weight, 0),
  };
  const merged = new Map();
  for (const link of flow.links) {
    const id = kept.has(link.document_id) ? link.document_id : MORE_DOCUMENTS;
    const key = `${id}|${link.section}`;
    merged.set(key, { document_id: id, section: link.section, count: (merged.get(key)?.count || 0) + link.count });
  }
  return { docs: [...docs.filter(doc => kept.has(doc.id)), bundle], links: [...merged.values()] };
}

/** Kurvenstärke nach Anzahl Fakten, begrenzt. */
export function strokeFor(count) {
  return Math.min(2 + count * 1.8, 14);
}

/** Knotenbreiten zur Gesamtbreite: Dokumente etwas breiter als Themen. */
export function flowColumns(width) {
  const clamp = (value, min, max) => Math.round(Math.min(max, Math.max(min, value)));
  return { docWidth: clamp(width * 0.32, 160, 270), sectionWidth: clamp(width * 0.27, 140, 230) };
}

/**
 * Lage aller Knoten und Kurven. ``width`` ist die echte Pixelbreite (begrenzt), damit die
 * Beschriftung nicht mit der Grafik schrumpft.
 */
export function flowLayout(flow, sections, { maxDocs = 6, width = FLOW.width } = {}) {
  if (!flow?.documents?.length || !sections?.length) return null;
  const { docs, links } = bundleDocuments(flow, maxDocs);
  const topics = sections.filter(section => links.some(link => link.section === section.key));
  if (!topics.length) return null;
  const total = Math.round(Math.min(FLOW.maxWidth, Math.max(FLOW.minWidth, width)));
  const { docWidth, sectionWidth } = flowColumns(total);
  const rows = Math.max(docs.length, topics.length);
  const height = FLOW.top + rows * FLOW.row + FLOW.bottom;
  const column = (count, index) => FLOW.top + ((rows - count) * FLOW.row) / 2 + index * FLOW.row + (FLOW.row - FLOW.node) / 2;
  const docNodes = docs.map((doc, index) => ({ ...doc, x: 0, y: column(docs.length, index) }));
  const sectionX = total - sectionWidth;
  const sectionNodes = topics.map((section, index) => ({
    key: section.key, title: section.title, x: sectionX, y: column(topics.length, index),
    facts: links.filter(link => link.section === section.key).reduce((sum, link) => sum + link.count, 0),
  }));
  const middle = total / 2;
  const paths = links.flatMap(link => {
    const from = docNodes.find(doc => doc.id === link.document_id);
    const to = sectionNodes.find(section => section.key === link.section);
    if (!from || !to) return [];
    const x1 = docWidth, y1 = from.y + FLOW.node / 2, x2 = sectionX, y2 = to.y + FLOW.node / 2;
    return [{ ...link, d: `M${x1} ${y1} C${middle} ${y1}, ${middle} ${y2}, ${x2} ${y2}`, width: strokeFor(link.count) }];
  });
  return { width: total, height, gate: middle, docWidth, sectionWidth, docs: docNodes, sections: sectionNodes, paths };
}

/** Was beim Überfahren eines Knotens mit hervorgehoben wird: { docs, sections } als Mengen oder null. */
export function flowFocus(layout, focus) {
  if (!layout || !focus) return null;
  const paths = layout.paths.filter(path => (focus.doc ? path.document_id === focus.doc : path.section === focus.section));
  return { docs: new Set(paths.map(path => path.document_id)), sections: new Set(paths.map(path => path.section)) };
}

/** Kurztext mit Auslassung für SVG-Beschriftungen. */
export function clipText(text, max) {
  const value = String(text || '');
  return value.length <= max ? value : value.slice(0, max - 1).trimEnd() + '…';
}
