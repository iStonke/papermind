import test from 'node:test';
import assert from 'node:assert/strict';
import { cleanSubject, isMeaninglessFileName, mailDate, mailOriginNote, parseSender, withMailOrigin } from '../src/utils/mailOrigin.js';

test('sender, subject and date are read from mail headers', () => {
  assert.deepEqual(parseSender('"Stadtwerke Kiel" <Info@Stadtwerke.de>'), { name: 'Stadtwerke Kiel', address: 'info@stadtwerke.de' });
  assert.deepEqual(parseSender('info@shop.de'), { name: '', address: 'info@shop.de' });
  assert.equal(cleanSubject('Re: AW: Fwd:  Ihre Rechnung  4711'), 'Ihre Rechnung 4711');
  assert.equal(cleanSubject('WG[2]: Vertrag'), 'Vertrag');
  assert.equal(mailDate('2026-11-04T10:00:00'), '04.11.2026');
  assert.equal(mailDate('kein Datum'), '');
});

test('only meaningless file names give way to the subject', () => {
  for (const name of ['scan_0012.pdf', 'Dokument.pdf', '20261104.pdf', 'IMG-2041.pdf', 'attachment.pdf', 'Unbenannt 3.pdf', 'a1.pdf'])
    assert.equal(isMeaninglessFileName(name), true, name);
  for (const name of ['Rechnung 2026-00075.pdf', 'Mieterinfo 2026 Auberg.pdf', 'AGB.pdf', 'Lieferschein.pdf'])
    assert.equal(isMeaninglessFileName(name), false, name);
});

test('the origin note lists each mail once and is appended only once', () => {
  const mail = { sender: 'Shop <info@shop.de>', subject: 'Re: Bestellung', date: '2026-11-04T10:00:00', name: 'a.pdf' };
  const note = mailOriginNote([mail, { ...mail, name: 'b.pdf' }]);
  assert.equal(note, 'Quelle: E-Mail von Shop <info@shop.de> vom 04.11.2026 · Betreff „Bestellung“');
  assert.equal(withMailOrigin('', [mail]), note);
  assert.equal(withMailOrigin('Bezahlt.', [mail]), `Bezahlt.\n\n${note}`);
  assert.equal(withMailOrigin(`Bezahlt.\n\n${note}`, [mail]), `Bezahlt.\n\n${note}`);
  assert.equal(withMailOrigin(' Notiz ', undefined), 'Notiz');
});
