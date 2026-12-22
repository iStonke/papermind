import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';

const read = path => readFile(new URL(`../src/${path}`, import.meta.url), 'utf8');

for (const [path, title, shape] of [
  ['views/DocumentsWorkspace.vue', 'Kein Dokument ausgewählt', 'page'],
  ['components/ImportStagingDialog.vue', 'Keine Seite ausgewählt', 'page'],
  ['views/NotesWorkspace.vue', 'Keine Notiz ausgewählt', 'note'],
  ['views/CorrespondentsWorkspace.vue', 'Kein Korrespondent ausgewählt', 'profile'],
  ['views/DocumentTypesWorkspace.vue', 'Kein Dokumenttyp ausgewählt', 'profile'],
]) {
  test(`${title}: nutzt den gemeinsamen Platzhalter`, async () => {
    assert.match(await read(path),
      new RegExp(`<PmEmptyState[^>]*title="${title}"[^>]*shape="${shape}"[^>]*role="status"`));
  });
}
