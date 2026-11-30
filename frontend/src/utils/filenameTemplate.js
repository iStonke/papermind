export const filenameFields = [
  { label: 'Betreff', key: 'betreff', aliases: ['subject'] },
  { label: 'Datum', key: 'datum', aliases: ['date'], format: 'dd.MM.yyyy' },
  { label: 'Korrespondent', key: 'korrespondent', aliases: ['correspondent'], example: 'Muster GmbH' },
  { label: 'Dokumenttyp', key: 'dokumenttyp', aliases: ['typ', 'doc_type', 'document_type'] },
  { label: 'Jahr', key: 'jahr', aliases: ['year'], example: '2024' },
  { label: 'Monat', key: 'monat', aliases: ['month'], example: 'Januar' },
  { label: 'Betrag', key: 'betrag', aliases: ['amount'], example: '87,30€' },
  { label: 'Absender', key: 'absender', aliases: ['aussteller', 'issuer'], example: 'Muster GmbH' },
];

const fieldsByKey = new Map(filenameFields.flatMap(field => [field.key, ...field.aliases].map(key => [key, field])));
const placeholderPattern = /\{([a-zA-Z_][a-zA-Z0-9_]*)(?::([^{}]+))?\}/g;
const invalidFilenameCharacters = /[/\\:*?"<>|]+/g;
const supportedFormats = new Set(['short', 'dd.MM.yyyy', 'dd.mm.yyyy', 'yyyy', '02d', 'euro']);

export const filenameDateFormats = [
  { value: 'dd.MM.yyyy', example: '01.01.2024' },
  { value: '', example: '2024-01-01' },
  { value: 'yyyy', example: '2024' },
];

export const filenameSeparators = [
  { label: 'Leerzeichen', value: ' ' },
  { label: 'Unterstrich', value: '_' },
  { label: 'Gedankenstrich', value: ' – ' },
  { label: 'Kein Trennzeichen', value: '' },
];

export const filenamePresets = [
  { label: 'Betreff und Datum', value: '{betreff} {datum:dd.MM.yyyy}' },
  { label: 'Betreff und Jahr', value: '{betreff} {jahr}' },
  { label: 'Datum, Korrespondent und Betreff', value: '{datum} {korrespondent} {betreff}' },
];

export function filenameToken(key, format = '') {
  return format ? `{${key}:${format}}` : `{${key}}`;
}

export function duplicateFilenameFields(source) {
  const seen = new Set();
  const duplicates = new Map();
  for (const match of String(source ?? '').matchAll(placeholderPattern)) {
    const field = fieldsByKey.get(match[1]);
    const key = field?.key ?? match[1];
    if (seen.has(key)) duplicates.set(key, field?.label ?? key);
    seen.add(key);
  }
  return [...duplicates].map(([key, label]) => ({ key, label }));
}

function cleanFilename(value, maxLength = 80) {
  const clean = value.replace(invalidFilenameCharacters, ' ').replace(/\s+/g, ' ').replace(/^[ ._-]+|[ ._-]+$/g, '');
  return Array.from(clean).slice(0, maxLength).join('').replace(/[ ._-]+$/g, '');
}

function collapseRepeatedWords(value) {
  const words = [];
  for (const word of value.split(' ')) {
    if (words.at(-1)?.toLowerCase() !== word.toLowerCase()) words.push(word);
  }
  return words.join(' ');
}

function formatExample(value, format) {
  if (!value) return '';
  if (format === 'short') {
    const clean = cleanFilename(value, 48);
    return Array.from(clean).length > 40 ? `${Array.from(clean).slice(0, 39).join('').trimEnd()}…` : clean;
  }
  if (format === '02d' && /^[+-]?\d+$/.test(value)) return String(Number(value)).padStart(2, '0');
  const date = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (date && format === 'yyyy') return date[1];
  if (date && (format === 'dd.MM.yyyy' || format === 'dd.mm.yyyy')) return `${date[3]}.${date[2]}.${date[1]}`;
  return value;
}

export function parseFilenameTemplate(source, typeName = '') {
  const text = String(source ?? '').replace(/\s+/g, ' ').trim();
  const tokens = [];
  const gaps = [];
  const unknown = new Set();
  const ignoredFormats = new Set();
  const duplicates = duplicateFilenameFields(text);
  let rendered = '';
  let end = 0;
  for (const match of text.matchAll(placeholderPattern)) {
    const gap = text.slice(end, match.index);
    const [raw, key, rawFormat = ''] = match;
    const format = rawFormat.trim();
    const field = fieldsByKey.get(key);
    const isDate = field?.key === 'datum';
    const dateFormat = isDate && filenameDateFormats.find(option => option.value === format.replace('dd.mm', 'dd.MM'));
    const example = field ? (isDate ? '2024-01-01' : field.example ?? typeName) : key === 'currency' ? 'EUR' : '';
    if (!field && key !== 'currency') unknown.add(key);
    if (format && !supportedFormats.has(format)) ignoredFormats.add(format);
    rendered += gap + formatExample(example, format);
    gaps.push(gap);
    tokens.push({
      raw, key, fieldKey: field?.key ?? key, format, label: field?.label, isDate,
      example: dateFormat?.example,
      supported: Boolean(field && (isDate ? dateFormat : !rawFormat)),
    });
    end = match.index + raw.length;
  }
  const tail = text.slice(end);
  rendered += tail;
  const separator = gaps[1] ?? ' ';
  const editable = !text || (
    !tail && gaps[0] === '' && tokens.every(token => token.supported)
    && filenameSeparators.some(option => option.value === separator)
    && gaps.slice(1).every(gap => gap === separator)
  );
  const clean = cleanFilename(rendered);
  const subject = cleanFilename(typeName, 70);
  const fallback = [subject, subject.toLowerCase().includes('muster gmbh') ? '' : 'Muster GmbH', '87,30€'].filter(Boolean).join(' ');
  const filename = collapseRepeatedWords(clean.replaceAll(' - ', ' ')) || collapseRepeatedWords(cleanFilename(fallback));
  const warnings = [];
  if (unknown.size) warnings.push(`Für diese Platzhalter liegen keine Beispieldaten vor: ${[...unknown].join(', ')}. Die Vorschau lässt sie aus.`);
  if (ignoredFormats.size) warnings.push(`Diese Formate werden bei der Dateinamenerzeugung ignoriert: ${[...ignoredFormats].join(', ')}.`);
  if (/[{}]/.test(text.replace(placeholderPattern, ''))) warnings.push('Die Vorlage enthält unvollständige oder ungültige Platzhalter.');
  if (text && !clean) warnings.push('Die Vorlage ergibt mit den Beispieldaten keinen Dateinamen. Es wird der Standardname verwendet.');
  if (Array.from(cleanFilename(rendered, Infinity)).length > 80) warnings.push('Der Dateiname wird nach 80 Zeichen gekürzt.');
  const fieldKeys = new Set(tokens.map(token => token.fieldKey));
  if (fieldKeys.has('datum') && fieldKeys.has('jahr')) warnings.push('Der Datumsbaustein enthält bereits das Jahr.');
  if (fieldKeys.has('monat') && tokens.some(token => token.isDate && token.format !== 'yyyy')) warnings.push('Der Datumsbaustein enthält bereits den Monat.');
  if (fieldKeys.has('korrespondent') && fieldKeys.has('absender')) warnings.push('Korrespondent und Absender können denselben Inhalt liefern.');
  return { tokens, separator, editable, duplicates, warnings, preview: text ? [{ text: filename }] : [] };
}
