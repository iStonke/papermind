export const mailTabs = ['Offen', 'Erledigt'];
export const doneFilters = ['Archiviert', 'Ignoriert'];
export const NEW_GROUP = 'Neu seit deinem letzten Besuch';

export function mailStatus(item) {
  if (item.document_id) return 'Archiviert';
  if (item.ignored) return 'Ignoriert';
  return item.is_new ? 'Neu' : 'Offen';
}

export function matchesTab(item, tab) {
  const status = mailStatus(item);
  if (tab === 'Alle' || status === tab) return true;
  if (tab === 'Offen') return status === 'Neu';
  if (tab === 'Erledigt') return status === 'Archiviert' || status === 'Ignoriert';
  return false;
}

// Tab membership is fixed when a row is loaded and changes only through the user's own
// actions (ignore, restore). Archive hits found later while previews load keep the row where
// it is, so counts do not jump while you read.
export function settledBucket(item) {
  return matchesTab(item, 'Erledigt') ? 'Erledigt' : 'Offen';
}

export function inTab(item, tab) {
  const bucket = item.bucket || settledBucket(item);
  if (tab === 'Offen' || tab === 'Erledigt') return bucket === tab;
  return bucket === 'Erledigt' && matchesTab(item, tab);
}

export function mailKey(item) {
  return [item.folder, item.validity, item.uid].join('\u0000');
}

function dayNumber(date) {
  return Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()) / 86400000;
}

function groupTitle(raw, now) {
  const date = new Date(raw);
  if (!Number.isFinite(date.getTime())) return 'Ohne Datum';
  const age = dayNumber(now) - dayNumber(date);
  if (age === 0) return 'Heute';
  if (age === 1) return 'Gestern';
  if (age > 1 && age < 7) return 'Letzte 7 Tage';
  return date.toLocaleDateString('de-DE', { month: 'long', year: 'numeric' });
}

// One entry per mail. Attachments keep their order; `open` lists those still to decide.
export function groupMails(items) {
  const mails = new Map();
  for (const item of items) {
    const key = mailKey(item);
    if (!mails.has(key)) mails.set(key, { key, first: item, attachments: [] });
    mails.get(key).attachments.push(item);
  }
  return [...mails.values()].map(mail => ({
    ...mail,
    open: mail.attachments.filter(item => matchesTab(item, 'Offen')),
    isNew: mail.attachments.some(item => mailStatus(item) === 'Neu'),
  }));
}

// Time sections for mails (or plain rows). New mails come first in their own section.
export function mailGroups(entries, now = new Date()) {
  const groups = new Map();
  for (const entry of entries) {
    const item = entry.first || entry;
    const isNew = entry.first ? entry.isNew : mailStatus(item) === 'Neu';
    const title = isNew ? NEW_GROUP : groupTitle(item.date, now);
    if (!groups.has(title)) groups.set(title, []);
    groups.get(title).push(entry);
  }
  return [...groups].sort(([a], [b]) => Number(b === NEW_GROUP) - Number(a === NEW_GROUP));
}

export function relativeMailDate(raw, now = new Date()) {
  const date = new Date(raw);
  if (!raw || !Number.isFinite(date.getTime())) return 'Ohne Datum';
  const age = dayNumber(now) - dayNumber(date);
  if (age === 0) return 'Heute, ' + date.toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' });
  if (age === 1) return 'Gestern';
  if (age > 1 && age < 7) return `vor ${age} Tagen`;
  if (date.getFullYear() === now.getFullYear() && age > 0) {
    return date.toLocaleDateString('de-DE', { day: 'numeric', month: 'short' });
  }
  return date.toLocaleDateString('de-DE');
}

export function formatBytes(bytes) {
  if (!Number.isFinite(bytes) || bytes <= 0) return '';
  return bytes < 1024 * 1024
    ? Math.max(1, Math.round(bytes / 1024)) + ' KB'
    : (bytes / 1024 / 1024).toLocaleString('de-DE', { maximumFractionDigits: 1 }) + ' MB';
}

// IMAP reports the transfer-encoded size; base64 with line breaks is about 1.37x the file.
export function mailBytes(item) {
  if (Number(item.size) > 0) return Number(item.size);
  const estimate = Number(item.encoded_size) / 1.37;
  return Number.isFinite(estimate) && estimate > 0 ? estimate : 0;
}

export function formatMailSize(item) {
  const text = formatBytes(mailBytes(item));
  return text && !(Number(item.size) > 0) ? '≈ ' + text : text;
}

// Total of a selection; approximate while one attachment has not been downloaded yet.
export function formatSelectionSize(items) {
  const text = formatBytes(items.reduce((sum, item) => sum + mailBytes(item), 0));
  return text && items.some(item => !(Number(item.size) > 0)) ? '≈ ' + text : text;
}
