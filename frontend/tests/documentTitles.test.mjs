import test from 'node:test';
import assert from 'node:assert/strict';
import { formatDocumentFilename, getDocumentTitle } from '../src/utils/documentTitles.js';

test('the suffix preference applies to saved display names and original filenames', () => {
  for (const document of [
    { display_name: 'Abrechnung.PDF', original_filename: 'Scan.pdf' },
    { display_name: ' ', original_filename: 'Abrechnung.PDF' },
    { title: 'Abrechnung.PDF', original_filename: 'Scan.pdf' },
  ]) {
    assert.equal(formatDocumentFilename(getDocumentTitle(document), false), 'Abrechnung');
    assert.equal(formatDocumentFilename(getDocumentTitle(document), true), 'Abrechnung.PDF');
  }
});

test('formatting preserves inner dots, suffix-free titles and fallbacks', () => {
  assert.equal(formatDocumentFilename(' Bericht.v2.pdf ', false), 'Bericht.v2');
  assert.equal(formatDocumentFilename('Antrag a. Rückerstattung_300768', false), 'Antrag a. Rückerstattung_300768');
  assert.equal(formatDocumentFilename('Abrechnung', true), 'Abrechnung');
  assert.equal(getDocumentTitle(null, 'Ohne Titel'), 'Ohne Titel');
});
