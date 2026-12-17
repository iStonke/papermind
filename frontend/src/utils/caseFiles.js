const collator = new Intl.Collator('de', { numeric: true, sensitivity: 'base' });

const SORTS = {
  name: (a, b) => collator.compare(a.title, b.title),
  documents: (a, b) => (b.document_count || 0) - (a.document_count || 0) || collator.compare(a.title, b.title),
  updated: (a, b) => Date.parse(b.updated_at) - Date.parse(a.updated_at),
};

export function groupFiles(items, categories, { search = '', category, grouped, sort, kind = 'all', favorites = false }) {
  const names = new Map(categories.map(c => [c.value, c.title]));
  const words = search.toLocaleLowerCase('de').trim().split(/\s+/);
  const rows = items.filter(item => {
    if (category && item.category !== category) return false;
    if (kind === 'auto' && !item.rules_enabled || kind === 'manual' && item.rules_enabled) return false;
    if (favorites && !item.is_favorite) return false;
    const text = [item.title, item.description, names.get(item.category)].join(' ').toLocaleLowerCase('de');
    return words.every(word => text.includes(word));
  });
  rows.sort(SORTS[sort] || SORTS.updated);
  const mode = grouped === true ? 'category' : grouped || 'none';
  // Regelbasierte Dossiers zuerst, dann rein manuell gepflegte.
  if (mode === 'automation') {
    return [{ title: 'Automatisch', rows: rows.filter(row => row.rules_enabled) },
      { title: 'Manuell', rows: rows.filter(row => !row.rules_enabled) }].filter(group => group.rows.length);
  }
  if (mode !== 'category') return rows.length ? [{ title: '', rows }] : [];
  return categories.map(c => ({ title: c.title, rows: rows.filter(row => row.category === c.value) }))
    .filter(group => group.rows.length);
}

/** Herkunftsfilter der Dokumentliste: manuell umfasst auch „beides“. */
export function filterByOrigin(rows, origin) {
  if (origin === 'manual') return rows.filter(row => row.origin !== 'rule');
  if (origin === 'rule') return rows.filter(row => row.origin === 'rule' || row.origin === 'both');
  return rows;
}

export function period(item) {
  const format = value => value.split('-').reverse().join('.');
  const { period_start: start, period_end: end } = item;
  if (start && end) return start === end ? format(start) : format(start) + ' – ' + format(end);
  if (start) return 'Ab ' + format(start);
  if (end) return 'Bis ' + format(end);
  return 'Erstellt am ' + new Date(item.created_at).toLocaleDateString('de-DE');
}

export function participants(links) {
  const people = new Map();
  for (const link of links) {
    const id = link.correspondent_id || link.sender_id;
    if (!id) continue;
    if (!people.has(id)) people.set(id, { id, title: link.sender || link.title, documents: [] });
    const person = people.get(id);
    if (link.correspondent_id) Object.assign(person, { title: link.title, role: link.role, link });
    if (link.document_id) person.documents.push(link);
  }
  return [...people.values()].sort((a, b) => a.title.localeCompare(b.title, 'de'));
}

export function timeline(file, filter = 'all', ascending = false) {
  const events = file.events.map(row => ({ ...row, kind: 'event', day: row.occurred_on }));
  for (const row of file.links) {
    if (row.document_id) events.push({ ...row, kind: 'document', day: row.document_date || '' });
  }
  return events.filter(event => filter === 'all' || event.kind === filter).sort((a, b) => {
    if (!a.day || !b.day) return Number(!a.day) - Number(!b.day);
    return ascending ? a.day.localeCompare(b.day) : b.day.localeCompare(a.day);
  });
}

export function dateLabel(iso) {
  return iso ? iso.slice(0, 10).split('-').reverse().join('.') : 'Ohne Datum';
}
