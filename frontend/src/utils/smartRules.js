// Regelwerk der intelligenten Ordner (query_json, version 1), geteilt von
// SmartFolderEditor und der automatischen Zuordnung der Dossiers.
export const FIELD_OPTIONS = [
  { value: 'title', label: 'Titel' },
  { value: 'filename', label: 'Dateiname' },
  { value: 'tags', label: 'Tags' },
  { value: 'document_type', label: 'Dokumenttyp' },
  { value: 'correspondent', label: 'Korrespondent' },
  { value: 'is_favorite', label: 'Favorit' },
  { value: 'ocr_text', label: 'OCR-Text' },
  { value: 'note', label: 'Notiz' },
  { value: 'doc_date', label: 'Dokumentdatum' },
  { value: 'created_at', label: 'Erstellt am' },
  { value: 'updated_at', label: 'Aktualisiert am' },
  { value: 'ocr_status', label: 'OCR-Status' }
];

export const OPERATOR_MAP = {
  title: [
    { value: 'contains', label: 'enthält' },
    { value: 'equals', label: 'ist' },
    { value: 'starts_with', label: 'beginnt mit' },
    { value: 'ends_with', label: 'endet mit' },
    { value: 'not_contains', label: 'enthält nicht' },
    { value: 'in', label: 'ist einer von' },
    { value: 'not_in', label: 'ist keiner von' },
    { value: 'is_empty', label: 'ist leer' },
    { value: 'is_not_empty', label: 'ist nicht leer' }
  ],
  filename: [
    { value: 'contains', label: 'enthält' },
    { value: 'equals', label: 'ist' },
    { value: 'starts_with', label: 'beginnt mit' },
    { value: 'ends_with', label: 'endet mit' },
    { value: 'not_contains', label: 'enthält nicht' },
    { value: 'in', label: 'ist einer von' },
    { value: 'not_in', label: 'ist keiner von' },
    { value: 'is_empty', label: 'ist leer' },
    { value: 'is_not_empty', label: 'ist nicht leer' }
  ],
  tags: [
    { value: 'contains', label: 'enthält' },
    { value: 'equals', label: 'ist' },
    { value: 'not_contains', label: 'enthält nicht' },
    { value: 'in', label: 'ist einer von' },
    { value: 'not_in', label: 'ist keiner von' },
    { value: 'is_empty', label: 'ist leer' },
    { value: 'is_not_empty', label: 'ist nicht leer' }
  ],
  document_type: [
    { value: 'contains', label: 'enthält' },
    { value: 'equals', label: 'ist' },
    { value: 'starts_with', label: 'beginnt mit' },
    { value: 'ends_with', label: 'endet mit' },
    { value: 'not_contains', label: 'enthält nicht' },
    { value: 'in', label: 'ist einer von' },
    { value: 'not_in', label: 'ist keiner von' },
    { value: 'is_empty', label: 'ist leer' },
    { value: 'is_not_empty', label: 'ist nicht leer' }
  ],
  category: [
    { value: 'contains', label: 'enthält' },
    { value: 'equals', label: 'ist' },
    { value: 'starts_with', label: 'beginnt mit' },
    { value: 'ends_with', label: 'endet mit' },
    { value: 'not_contains', label: 'enthält nicht' },
    { value: 'in', label: 'ist einer von' },
    { value: 'not_in', label: 'ist keiner von' },
    { value: 'is_empty', label: 'ist leer' },
    { value: 'is_not_empty', label: 'ist nicht leer' }
  ],
  correspondent: [
    { value: 'contains', label: 'enthält' },
    { value: 'equals', label: 'ist' },
    { value: 'starts_with', label: 'beginnt mit' },
    { value: 'ends_with', label: 'endet mit' },
    { value: 'not_contains', label: 'enthält nicht' },
    { value: 'in', label: 'ist einer von' },
    { value: 'not_in', label: 'ist keiner von' },
    { value: 'is_empty', label: 'ist leer' },
    { value: 'is_not_empty', label: 'ist nicht leer' }
  ],
  is_favorite: [
    { value: 'equals', label: 'ist' }
  ],
  ocr_text: [
    { value: 'contains', label: 'enthält' },
    { value: 'equals', label: 'ist' },
    { value: 'starts_with', label: 'beginnt mit' },
    { value: 'ends_with', label: 'endet mit' },
    { value: 'not_contains', label: 'enthält nicht' },
    { value: 'is_empty', label: 'ist leer' },
    { value: 'is_not_empty', label: 'ist nicht leer' }
  ],
  note: [
    { value: 'contains', label: 'enthält' },
    { value: 'equals', label: 'ist' },
    { value: 'starts_with', label: 'beginnt mit' },
    { value: 'ends_with', label: 'endet mit' },
    { value: 'not_contains', label: 'enthält nicht' },
    { value: 'is_empty', label: 'ist leer' },
    { value: 'is_not_empty', label: 'ist nicht leer' }
  ],
  doc_date: [
    { value: 'equals', label: 'ist' },
    { value: 'before', label: 'vor' },
    { value: 'after', label: 'nach' },
    { value: 'between', label: 'zwischen' },
    { value: 'gte', label: 'ab (inkl.)' },
    { value: 'lte', label: 'bis (inkl.)' },
    { value: 'is_empty', label: 'ist leer' },
    { value: 'is_not_empty', label: 'ist nicht leer' }
  ],
  created_at: [
    { value: 'before', label: 'vor' },
    { value: 'after', label: 'nach' },
    { value: 'between', label: 'zwischen' },
    { value: 'gte', label: 'ab (inkl.)' },
    { value: 'lte', label: 'bis (inkl.)' },
    { value: 'is_empty', label: 'ist leer' },
    { value: 'is_not_empty', label: 'ist nicht leer' }
  ],
  updated_at: [
    { value: 'before', label: 'vor' },
    { value: 'after', label: 'nach' },
    { value: 'between', label: 'zwischen' },
    { value: 'gte', label: 'ab (inkl.)' },
    { value: 'lte', label: 'bis (inkl.)' },
    { value: 'is_empty', label: 'ist leer' },
    { value: 'is_not_empty', label: 'ist nicht leer' }
  ],
  ocr_status: [
    { value: 'equals', label: 'ist' },
    { value: 'in', label: 'ist einer von' },
    { value: 'not_in', label: 'ist keiner von' },
    { value: 'is_empty', label: 'ist leer' },
    { value: 'is_not_empty', label: 'ist nicht leer' }
  ]
};

export const OCR_STATUS_OPTIONS = [
  { value: 'not_started', label: 'Nicht gestartet' },
  { value: 'queued', label: 'Warteschlange' },
  { value: 'running', label: 'Läuft' },
  { value: 'done', label: 'Fertig' },
  { value: 'failed', label: 'Fehler' }
];

export const FAVORITE_OPTIONS = [
  { value: 'true', label: 'Ja' },
  { value: 'false', label: 'Nein' }
];

export const NO_VALUE_OPS = new Set(['is_empty', 'is_not_empty']);
export const LIST_OPS = new Set(['in', 'not_in']);
export const DATE_FIELDS = new Set(['doc_date', 'created_at', 'updated_at']);

export const MATCH_OPTIONS = [
  { value: 'AND', label: 'UND' },
  { value: 'OR', label: 'ODER' }
];

export function isNoValueOp(op) {
  return NO_VALUE_OPS.has(String(op || ''));
}

/** Regel ohne jeden Wert (z. B. frisch hinzugefügt); Felder ohne Wertbedarf zählen nie als leer. */
export function isBlankRule(rule) {
  if (!rule || isNoValueOp(rule.op)) return false;
  if (rule.op === 'between') return !normalizeScalar(rule.from) && !normalizeScalar(rule.to);
  if (isListOp(rule.op)) return normalizeList(rule.values).length === 0;
  return !normalizeScalar(rule.value);
}

export function isListOp(op) {
  return LIST_OPS.has(String(op || ''));
}

export function isDateField(field) {
  return DATE_FIELDS.has(String(field || ''));
}

export function operatorOptions(field) {
  return OPERATOR_MAP[field] || OPERATOR_MAP.title;
}

export function defaultOperatorForField(field) {
  const options = operatorOptions(field);
  return options.length > 0 ? options[0].value : 'contains';
}

export function defaultValueForField(field, op) {
  if (field === 'is_favorite' && op === 'equals') {
    return 'true';
  }
  return '';
}

function makeUiId(prefix) {
  if (globalThis.crypto?.randomUUID) {
    return `${prefix}-${globalThis.crypto.randomUUID()}`;
  }
  return `${prefix}-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

export function createRule(seed = {}) {
  const field = FIELD_OPTIONS.some((item) => item.value === seed.field) ? seed.field : 'title';
  const opOptions = operatorOptions(field);
  const op = opOptions.some((item) => item.value === seed.op) ? seed.op : defaultOperatorForField(field);
  return {
    id: makeUiId('sf-rule'),
    field,
    op,
    value: String(seed.value ?? defaultValueForField(field, op)),
    values: Array.isArray(seed.values) ? seed.values.map((item) => String(item || '').trim()).filter(Boolean) : [],
    from: String(seed.from ?? ''),
    to: String(seed.to ?? '')
  };
}

/** Feldwechsel setzt Operator und Werte auf die Vorgaben des neuen Felds zurück. */
export function withField(rule, nextField) {
  const field = FIELD_OPTIONS.some((item) => item.value === nextField) ? nextField : 'title';
  const op = defaultOperatorForField(field);
  return { ...rule, field, op, value: defaultValueForField(field, op), values: [], from: '', to: '' };
}

export function withOp(rule, nextOp) {
  const allowedOps = operatorOptions(rule.field).map((item) => item.value);
  const op = allowedOps.includes(nextOp) ? nextOp : defaultOperatorForField(rule.field);
  return { ...rule, op, value: defaultValueForField(rule.field, op), values: [], from: '', to: '' };
}

export function normalizeScalar(value) {
  return String(value || '').replace(/\s+/g, ' ').trim();
}

export function normalizeList(values) {
  const seen = new Set();
  const normalized = [];
  for (const value of values || []) {
    const item = normalizeScalar(value);
    if (!item) {
      continue;
    }
    const key = item.toLocaleLowerCase('de-DE');
    if (seen.has(key)) {
      continue;
    }
    seen.add(key);
    normalized.push(item);
  }
  return normalized;
}

/** UI-Regeln → query_json; wirft mit verständlicher Meldung bei unvollständigen Regeln. */
export function buildQueryDefinition(matchOp, rules) {
  if (!rules || rules.length === 0) {
    throw new Error('Mindestens eine Regel ist erforderlich.');
  }

  const normalizedRules = rules.map((rule, index) => {
    const field = rule.field;
    const op = rule.op;
    if (!field || !op) {
      throw new Error(`Regel ${index + 1} ist unvollständig.`);
    }

    const base = { field, op };
    if (isNoValueOp(op)) {
      return base;
    }

    if (op === 'between') {
      const from = normalizeScalar(rule.from);
      const to = normalizeScalar(rule.to);
      if (!from || !to) {
        throw new Error(`Regel ${index + 1}: Bitte Von/Bis setzen.`);
      }
      return { ...base, value: { from, to } };
    }

    if (isListOp(op)) {
      const values = normalizeList(rule.values);
      if (values.length === 0) {
        throw new Error(`Regel ${index + 1}: Mindestens ein Wert erforderlich.`);
      }
      return { ...base, value: values };
    }

    if (field === 'is_favorite') {
      return { ...base, value: String(rule.value) === 'true' };
    }

    const scalarValue = normalizeScalar(rule.value);
    if (!scalarValue) {
      throw new Error(`Regel ${index + 1}: Wert fehlt.`);
    }
    return { ...base, value: scalarValue };
  });

  return {
    version: 1,
    group: {
      op: matchOp === 'OR' ? 'OR' : 'AND',
      rules: normalizedRules
    }
  };
}

/** query_json → { matchOp, rules } für den Editor (verschachtelte Gruppen werden nicht dargestellt). */
export function rulesFromQuery(query) {
  let matchOp = 'AND';
  let rules = [];
  if (query && typeof query === 'object' && Number(query.version) === 1 && query.group && typeof query.group === 'object') {
    const group = query.group;
    matchOp = String(group.op || '').toUpperCase() === 'OR' ? 'OR' : 'AND';
    const rawRules = Array.isArray(group.rules) ? group.rules : [];
    rules = rawRules
      .filter((rule) => rule && typeof rule === 'object' && typeof rule.field === 'string' && typeof rule.op === 'string')
      .map((rule) => {
        if (rule.op === 'between' && rule.value && typeof rule.value === 'object') {
          return createRule({ field: rule.field, op: rule.op, from: rule.value.from || '', to: rule.value.to || '' });
        }
        if (LIST_OPS.has(String(rule.op)) && Array.isArray(rule.value)) {
          return createRule({ field: rule.field, op: rule.op, values: rule.value });
        }
        if (NO_VALUE_OPS.has(String(rule.op))) {
          return createRule({ field: rule.field, op: rule.op });
        }
        return createRule({ field: rule.field, op: rule.op, value: rule.value });
      });
  }
  return { matchOp, rules: rules.length > 0 ? rules : [createRule()] };
}

/** true, wenn query_json verschachtelte Gruppen enthält, die der Editor nicht abbildet. */
export function hasNestedGroups(query) {
  return Array.isArray(query?.group?.rules) && query.group.rules.some((rule) => rule?.type === 'group' || rule?.group);
}
