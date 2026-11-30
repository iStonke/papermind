import test from 'node:test';
import assert from 'node:assert/strict';

import { dossierDocumentPageLabel } from '../src/utils/dossierCards.js';

test('document card formats singular and plural page labels', () => {
  assert.equal(dossierDocumentPageLabel({ page_count: 1 }), '1 Seite');
  assert.equal(dossierDocumentPageLabel({ page_count: 3 }), '3 Seiten');
});
