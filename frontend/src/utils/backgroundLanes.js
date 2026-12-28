// Texte für den Einstellungsreiter „Hintergrund“: Zeitpunkte relativ und in
// Alltagssprache, Zustände als kurze Wörter. Ergebnis-Texte liefert der Server.

const pad = (value) => String(value).padStart(2, '0');
const WEEKDAYS = ['So', 'Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa'];
const clock = (date) => `${pad(date.getHours())}:${pad(date.getMinutes())}`;

function dayDistance(date, now) {
  const start = (value) => new Date(value.getFullYear(), value.getMonth(), value.getDate()).getTime();
  return Math.round((start(date) - start(now)) / 86_400_000);
}

/** Zeitpunkt relativ zu ``now``: „vor 12 Min.“, „heute 02:36“, „morgen 01:00“. */
export function formatWhen(value, now = new Date()) {
  const date = value instanceof Date ? value : new Date(value);
  if (!value || Number.isNaN(date.getTime())) return '';
  const minutes = Math.round((date.getTime() - now.getTime()) / 60_000);
  if (Math.abs(minutes) < 1) return minutes < 0 || date <= now ? 'gerade eben' : 'gleich';
  if (minutes < 0 && minutes > -60) return `vor ${-minutes} Min.`;
  if (minutes > 0 && minutes < 60) return `in ${minutes} Min.`;
  const days = dayDistance(date, now);
  if (days === 0) return `heute ${clock(date)}`;
  if (days === -1) return `gestern ${clock(date)}`;
  if (days === 1) return `morgen ${clock(date)}`;
  return `${pad(date.getDate())}.${pad(date.getMonth() + 1)}. ${clock(date)}`;
}

const STATE_LABELS = {
  running: 'Läuft',
  waiting: 'Wartet',
  paused: 'Pausiert',
  requested: 'Angefordert',
  idle: 'Bereit',
  failed: 'Fehler',
  off: 'Aus',
  stale: 'Keine Meldung',
  unknown: 'Noch keine Daten'
};

export const stateLabel = (state) => STATE_LABELS[state] || STATE_LABELS.unknown;

/** Lampenfarbe: ok (grün), active (blau), warning (gelb), error (rot), muted (grau). */
export function stateTone(state) {
  if (state === 'running' || state === 'requested') return 'active';
  if (state === 'idle') return 'ok';
  if (state === 'waiting' || state === 'paused') return 'warning';
  if (state === 'failed' || state === 'stale') return 'error';
  return 'muted';
}

const capitalize = (text) => (text ? text.charAt(0).toUpperCase() + text.slice(1) : '');

/** „Zuletzt vor 12 Min. · nichts zu tun“ bzw. „Fehlgeschlagen vor 2 Std.: …“. */
export function lastLine(lane, now = new Date()) {
  const last = lane?.last || {};
  const when = formatWhen(last.finished_at || last.started_at, now);
  if (last.status === 'failed') {
    return [`Fehlgeschlagen ${when}`.trim(), last.error].filter(Boolean).join(': ');
  }
  if (!when) return lane?.state === 'off' ? '' : 'Noch nicht gelaufen';
  return [`Zuletzt ${when}`, last.text].filter(Boolean).join(' · ');
}

/** „Als Nächstes morgen 01:00 · 12 Dokumente offen“, „Beim nächsten Import“ oder „Läuft gerade · 3 von 9 Dokumenten“. */
export function nextLine(lane, now = new Date()) {
  if (lane?.state === 'running') return ['Läuft gerade', lane.progress].filter(Boolean).join(' · ');
  const next = lane?.next || {};
  const when = formatWhen(next.at, now);
  return [when ? `Als Nächstes ${when}` : capitalize(next.text), lane?.progress].filter(Boolean).join(' · ');
}

/** Kopfzeile: „Alles in Ordnung“ oder „2 Läufe mit Fehler“. */
export function overviewLabel(lanes = []) {
  const failing = lanes.filter((lane) => lane.state === 'failed' || lane.state === 'stale').length;
  if (!lanes.length) return 'Hintergrundläufe';
  if (!failing) return 'Alles in Ordnung';
  return failing === 1 ? '1 Lauf mit Fehler' : `${failing} Läufe mit Fehler`;
}

/** Stunden 00–23 für das Nachtfenster: [{ value: 1, label: '01:00' }, …]. */
export function hourOptions() {
  return Array.from({ length: 24 }, (_, hour) => ({ value: hour, label: `${pad(hour)}:00` }));
}

/** „Nächste Nacht ausgesetzt · wieder ab Mi., 30.12., 03:00 Uhr“ – leer, wenn nichts ausgesetzt ist. */
export function nightSkipLine({ open, skipped, nextAt } = {}) {
  if (!skipped) return '';
  const date = new Date(nextAt);
  const again = nextAt && !Number.isNaN(date.getTime())
    ? `wieder ab ${WEEKDAYS[date.getDay()]}., ${pad(date.getDate())}.${pad(date.getMonth() + 1)}., ${clock(date)} Uhr` : '';
  return [open ? 'Für heute beendet' : 'Nächste Nacht ausgesetzt', again].filter(Boolean).join(' · ');
}

/** Dauer eines Laufs: „unter 1 Min.“, „4 Min.“, „1 Std. 12 Min.“ – leer ohne Start. */
export function durationText(startedAt, finishedAt) {
  const start = new Date(startedAt);
  const end = new Date(finishedAt);
  if (!startedAt || !finishedAt || Number.isNaN(start.getTime()) || Number.isNaN(end.getTime())) return '';
  const minutes = Math.round((end.getTime() - start.getTime()) / 60_000);
  if (minutes < 1) return 'unter 1 Min.';
  if (minutes < 60) return `${minutes} Min.`;
  const rest = minutes % 60;
  return `${Math.floor(minutes / 60)} Std.${rest ? ` ${rest} Min.` : ''}`;
}

/** Ergebniszeile eines Verlaufseintrags (ohne Zeitpunkt). */
export function runResult(run) {
  if (run?.status === 'failed') return run.error ? `Fehlgeschlagen: ${run.error}` : 'Fehlgeschlagen';
  if (run?.status === 'skipped') return run.text || 'Übersprungen';
  return run?.text || 'Erledigt';
}
