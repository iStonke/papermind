import test from 'node:test';
import assert from 'node:assert/strict';
import { duplicateFilenameFields, filenamePresets, parseFilenameTemplate } from '../src/utils/filenameTemplate.js';

const preview = (source, name = 'Rechnung') => parseFilenameTemplate(source, name).preview.map(part => part.text).join('');

test('duplicate fields include aliases and different formats of the same field', () => {
  assert.deepEqual(duplicateFilenameFields('{betreff} {subject} {datum:yyyy} {date:dd.MM.yyyy} {typ} {document_type} {dokumenttyp}'), [
    { key: 'betreff', label: 'Betreff' },
    { key: 'datum', label: 'Datum' },
    { key: 'dokumenttyp', label: 'Dokumenttyp' },
  ]);
  assert.deepEqual(duplicateFilenameFields('{korrespondent} {absender} {monat} {jahr}'), []);
});

test('presets contain unique supported fields and round-trip through the builder', () => {
  for (const preset of filenamePresets) {
    const parsed = parseFilenameTemplate(preset.value);
    assert.equal(parsed.editable, true);
    assert.deepEqual(parsed.duplicates, []);
    assert.equal(parsed.tokens.map(part => part.raw).join(parsed.separator), preset.value);
  }
});

test('custom text, format spelling and separators are preserved', () => {
  const template = 'Archiv {subject:short}_{date:dd.mm.yyyy}';
  const parsed = parseFilenameTemplate(template, 'Rechnung');
  assert.equal(parsed.editable, false);
  assert.equal(parsed.tokens[1].raw, '{date:dd.mm.yyyy}');
  assert.equal(parsed.preview[0].text, 'Archiv Rechnung_01.01.2024');
});

test('date formats and amounts use the filename renderer examples', () => {
  assert.equal(preview('{betreff} {datum}'), 'Rechnung 2024-01-01');
  assert.equal(preview('{betreff} {datum:dd.MM.yyyy}'), 'Rechnung 01.01.2024');
  assert.equal(preview('{subject} {date:dd.mm.yyyy}'), 'Rechnung 01.01.2024');
  assert.equal(preview('{datum:yyyy} {monat} {betrag:euro} {currency}'), '2024 Januar 87,30€ EUR');
});

test('the preview cleans reserved characters and collapses adjacent repeated words', () => {
  assert.equal(preview('A/B:C*D?E'), 'A B C D E');
  assert.equal(preview('{betreff} {jahr}', 'Steuer 2024'), 'Steuer 2024');
  assert.equal(preview('{betreff} - {korrespondent}'), 'Rechnung Muster GmbH');
});

test('long names and short formatting count Unicode characters', () => {
  assert.equal(Array.from(preview('😀'.repeat(100))).length, 80);
  assert.equal(preview('{subject:short}', 'A'.repeat(50)), `${'A'.repeat(39)}…`);
  assert.ok(parseFilenameTemplate('A'.repeat(81)).warnings.some(message => message.includes('80 Zeichen')));
});

test('unknown or malformed placeholders are explained and use the actual fallback preview', () => {
  const unknown = parseFilenameTemplate('{betreff} {unbekannt} {jahr}', 'Rechnung');
  assert.equal(unknown.preview[0].text, 'Rechnung 2024');
  assert.ok(unknown.warnings.some(message => message.includes('unbekannt')));
  assert.equal(preview('{unbekannt}'), 'Rechnung Muster GmbH 87,30€');
  assert.ok(parseFilenameTemplate('{datum').warnings.some(message => message.includes('ungültige Platzhalter')));
  assert.ok(parseFilenameTemplate('{datum:iso}').warnings.some(message => message.includes('ignoriert')));
  assert.ok(parseFilenameTemplate('/**').warnings.some(message => message.includes('Standardname')));
});

test('redundant information is reported without rejecting different field meanings', () => {
  const parsed = parseFilenameTemplate('{datum} {jahr} {korrespondent} {absender}');
  assert.deepEqual(parsed.duplicates, []);
  assert.equal(parsed.warnings.length, 2);
  assert.equal(parsed.editable, true);
  assert.ok(parseFilenameTemplate('{datum} {monat}').warnings.some(message => message.includes('bereits den Monat')));
  assert.deepEqual(parseFilenameTemplate('{datum:yyyy} {monat}').warnings, []);
});

test('an empty template has no example or empty-state hint', () => {
  for (const input of ['', null, undefined, '   ']) {
    const parsed = parseFilenameTemplate(input);
    assert.deepEqual(parsed.preview, []);
    assert.deepEqual(parsed.warnings, []);
    assert.equal(parsed.editable, true);
  }
});
