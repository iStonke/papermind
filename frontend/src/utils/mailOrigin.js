// Metadata a mail attachment brings into the import: sender, subject and date.
// Mail values are weak defaults (origin 'Mail'): the document analysis may replace them.

export const MAIL_ORIGIN = 'Mail';

export function parseSender(sender = '') {
  const raw = String(sender || '').trim();
  const match = raw.match(/^(.*?)\s*<([^>]+)>$/);
  const address = (match ? match[2] : raw.includes('@') ? raw : '').trim().toLowerCase();
  const name = (match ? match[1] : raw.includes('@') ? '' : raw).replace(/^"|"$/g, '').trim();
  return { name, address };
}

// "Re: AW: Fwd: Rechnung" → "Rechnung"
export function cleanSubject(subject = '') {
  let value = String(subject || '').replace(/\s+/gu, ' ').trim();
  const prefix = /^(?:re|aw|wg|fw|fwd|antw|sv|vs)\s*(?:\[\d+\])?\s*:\s*/iu;
  while (prefix.test(value)) value = value.replace(prefix, '');
  return value.slice(0, 200).trim();
}

// File names that say nothing about the document: "scan_0012.pdf", "Dokument.pdf", "20261104.pdf" …
export function isMeaninglessFileName(name = '') {
  const base = String(name || '').replace(/\.pdf$/iu, '').trim();
  if ((base.match(/\p{L}/gu) || []).length < 3) return true;
  return /^(?:scan|scanned|img|image|bild|foto|photo|dok|doc|docs|document|dokument|file|datei|attachment|anhang|pdf|unbenannt|untitled|print|druck|download|neu|new|output|export)(?:[\s_.-]*(?:\d+|[a-f0-9-]{8,}))*$/iu.test(base);
}

export function mailDate(value) {
  const date = new Date(value);
  if (!value || Number.isNaN(date.getTime())) return '';
  const pad = number => String(number).padStart(2, '0');
  return `${pad(date.getDate())}.${pad(date.getMonth() + 1)}.${date.getFullYear()}`;
}

// One line per distinct mail; attachments of the same mail share a line.
export function mailOriginNote(origins = []) {
  const seen = new Set();
  const lines = [];
  for (const origin of origins) {
    const id = [origin.sender, origin.subject, origin.date].join('|');
    if (seen.has(id)) continue;
    seen.add(id);
    const { name, address } = parseSender(origin.sender);
    const from = name && address ? `${name} <${address}>` : name || address || origin.from || 'unbekanntem Absender';
    const date = mailDate(origin.date);
    const subject = cleanSubject(origin.subject);
    lines.push(`Quelle: E-Mail von ${from}${date ? ` vom ${date}` : ''}${subject ? ` · Betreff „${subject}“` : ''}`);
  }
  return lines.join('\n');
}

export function withMailOrigin(note, origins) {
  const text = String(note || '').trim();
  const origin = origins?.length ? mailOriginNote(origins) : '';
  if (!origin || text.includes(origin)) return text;
  return text ? `${text}\n\n${origin}` : origin;
}
