export const retentionPaperItems = [
  { title: 'Unklar', value: 'unclear' },
  { title: 'Original behalten', value: 'keep' },
  { title: 'Scan reicht', value: 'scan_sufficient' },
  { title: 'Kein Original nötig', value: 'not_applicable' },
];

export const retentionPeriodItems = [
  { title: 'Unklar', value: null },
  { title: 'Keine Aufbewahrungspflicht', value: 0 },
  { title: '2 Jahre', value: 2 },
  { title: '3 Jahre', value: 3 },
  { title: '6 Jahre', value: 6 },
  { title: '10 Jahre', value: 10 },
  { title: '30 Jahre', value: 30 },
  { title: 'Unbegrenzt', value: -1 },
];

export function findDocumentTypeRetentionRule(rules, name) {
  const key = retentionTypeKey(name);
  return key ? rules?.find(rule => retentionTypeKey(rule.document_type) === key) : undefined;
}

export function retentionTypeKey(name) {
  return String(name ?? '').replace(/\s+/g, ' ').trim().toLocaleLowerCase('de-DE').replaceAll('ß', 'ss');
}

export function retentionPeriodLabel(years) {
  return retentionPeriodItems.find(item => item.value === (years ?? null))?.title
    ?? (years === 1 ? '1 Jahr' : `${years} Jahre`);
}
