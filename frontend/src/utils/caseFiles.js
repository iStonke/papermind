const collator = new Intl.Collator('de', { numeric: true, sensitivity: 'base' });

/** Eigene Reihenfolge: von Hand sortierte zuerst, danach alphabetisch. */
export function byOrder(a, b) {
  const left = a.sort_order ?? Number.POSITIVE_INFINITY;
  const right = b.sort_order ?? Number.POSITIVE_INFINITY;
  if (left !== right) return left - right;
  return collator.compare(a.title, b.title);
}

const SORTS = {
  name: (a, b) => collator.compare(a.title, b.title),
  manual: byOrder,
  documents: (a, b) => (b.document_count || 0) - (a.document_count || 0) || collator.compare(a.title, b.title),
  updated: (a, b) => Date.parse(b.updated_at) - Date.parse(a.updated_at),
};

export function groupFiles(items, categories, { search = '', category, state, grouped, sort, kind = 'all', favorites = false }) {
  const names = new Map(categories.map(c => [c.value, c.title]));
  const words = search.toLocaleLowerCase('de').trim().split(/\s+/);
  const rows = items.filter(item => {
    if (category && item.category !== category) return false;
    if (state === 'active' && item.closed || state === 'closed' && !item.closed) return false;
    if (kind === 'auto' && !item.rules_enabled || kind === 'manual' && item.rules_enabled) return false;
    if (favorites && !item.is_favorite) return false;
    const text = [item.title, item.description, names.get(item.category)].join(' ').toLocaleLowerCase('de');
    return words.every(word => text.includes(word));
  });
  rows.sort(SORTS[sort] || SORTS.updated);
  const mode = grouped === true ? 'category' : grouped || 'none';
  if (mode === 'hierarchy') return hierarchyGroups(rows, items);
  if (mode !== 'category') return rows.length ? [{ title: '', rows }] : [];
  return categories.map(c => ({ title: c.title, rows: rows.filter(row => row.category === c.value) }))
    .filter(group => group.rows.length);
}

/**
 * Gruppen je Hauptdossier mit Unterdossiers (in Baumreihenfolge, `depth` gesetzt);
 * Dossiers ohne Verwandte landen gesammelt in „Einzelne Dossiers“.
 */
export function hierarchyGroups(rows, all = rows) {
  const visible = new Set(rows.map(row => row.id));
  const byId = new Map(all.map(row => [row.id, row]));
  const children = new Map();
  for (const row of rows) {
    // Ist das Elternteil ausgefiltert, rückt das Dossier eine Ebene hoch.
    let parent = row.parent_id;
    while (parent && !visible.has(parent)) parent = byId.get(parent)?.parent_id;
    if (!children.has(parent || null)) children.set(parent || null, []);
    children.get(parent || null).push(row);
  }
  const walk = (row, depth, out) => {
    out.push({ ...row, depth });
    for (const child of children.get(row.id) || []) walk(child, depth + 1, out);
    return out;
  };
  const groups = [];
  const single = [];
  for (const root of children.get(null) || []) {
    if (children.has(root.id)) groups.push({ title: root.title, rows: walk(root, 0, []) });
    else single.push({ ...root, depth: 0 });
  }
  if (single.length) groups.push({ title: groups.length ? 'Einzelne Dossiers' : '', rows: single });
  return groups;
}

/**
 * Baum für die Seitenleiste: Favoriten oben (mit ihren Unterdossiers), darunter
 * alle weiteren aktiven Dossiers in eigener Reihenfolge. Abgeschlossene Dossiers
 * erscheinen nur als Favorit. Jedes Dossier taucht genau einmal auf.
 */
export function sidebarTree(items) {
  const shown = items.filter(item => item.is_favorite || !item.closed);
  const ids = new Set(shown.map(item => item.id));
  const children = new Map();
  for (const item of shown) {
    if (item.is_favorite || !item.parent_id || !ids.has(item.parent_id)) continue;
    if (!children.has(item.parent_id)) children.set(item.parent_id, []);
    children.get(item.parent_id).push(item);
  }
  const node = item => ({ item, children: (children.get(item.id) || []).sort(byOrder).map(node) });
  const favorites = shown.filter(item => item.is_favorite).sort(byOrder).map(node);
  const roots = shown.filter(item => !item.is_favorite && (!item.parent_id || !ids.has(item.parent_id)))
    .sort(byOrder).map(node);
  return { favorites, roots };
}

/** Verschiebt in einer Geschwisterliste ein Element und liefert die neue ID-Folge. */
/** Setzt die neue Reihenfolge einer Teilmenge an deren bisherige Plätze im Ganzen. */
export function weaveOrder(all, subset) {
  const known = new Set(all);
  const present = subset.filter((id) => known.has(id));
  const members = new Set(present);
  let next = 0;
  return [...all.map((id) => (members.has(id) ? present[next++] : id)), ...subset.filter((id) => !known.has(id))];
}

export function moveId(ids, from, to) {
  const next = [...ids];
  const [moved] = next.splice(from, 1);
  next.splice(to, 0, moved);
  return next;
}

/** Herkunftsfilter der Dokumentliste: manuell umfasst auch „beides“. */
export function filterByOrigin(rows, origin) {
  if (origin === 'manual') return rows.filter(row => row.origin !== 'rule');
  if (origin === 'rule') return rows.filter(row => row.origin === 'rule' || row.origin === 'both');
  return rows;
}

export function possibleParents(items, id) {
  const excluded = new Set([id]);
  const children = new Map();
  for (const row of items) {
    if (!row.parent_id) continue;
    if (!children.has(row.parent_id)) children.set(row.parent_id, []);
    children.get(row.parent_id).push(row.id);
  }
  for (const key of excluded) for (const child of children.get(key) || []) excluded.add(child);
  return items.filter(row => !excluded.has(row.id));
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
