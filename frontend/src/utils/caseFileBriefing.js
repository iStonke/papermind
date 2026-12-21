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
