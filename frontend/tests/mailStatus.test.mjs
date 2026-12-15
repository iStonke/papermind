import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  formatMailSize, groupMails, inTab, mailGroups, mailStatus, matchesTab, relativeMailDate, settledBucket,
} from '../src/utils/mailStatus.js';

test('new, ignored and archived attachments are counted independently', () => {
  const rows = [{}, { is_new: true }, { ignored: true, is_new: true }, { document_id: 'doc', is_new: true }];
  assert.deepEqual(rows.map(mailStatus), ['Offen', 'Neu', 'Ignoriert', 'Archiviert']);
  assert.equal(rows.filter(row => matchesTab(row, 'Offen')).length, 2);
  assert.equal(rows.filter(row => matchesTab(row, 'Neu')).length, 1);
  assert.equal(rows.filter(row => matchesTab(row, 'Alle')).length, 4);
  rows[2].ignored = false;
  assert.equal(mailStatus(rows[2]), 'Neu');
  rows[1].document_id = 'original';
  assert.equal(matchesTab(rows[1], 'Offen'), false);
});

test('one group per item, new attachments first, local calendar dates across month boundaries', () => {
  const rows = [{ date: '2026-03-01T00:01' }, { date: '2026-02-28T23:59' },
    { date: '2026-02-26T12:00' }, { date: '2025-12-01T11:00' }, { is_new: true }, {}];
  const groups = mailGroups(rows, new Date(2026, 2, 1));
  assert.deepEqual(groups.map(([key]) => key), ['Neu seit deinem letzten Besuch', 'Heute', 'Gestern',
    'Letzte 7 Tage', 'Dezember 2025', 'Ohne Datum']);
  assert.equal(groups.flatMap(([, items]) => items).length, rows.length);
});

test('Erledigt covers archived and ignored attachments only', () => {
  const rows = [{}, { is_new: true }, { ignored: true }, { document_id: 'doc' }];
  assert.deepEqual(rows.map(row => matchesTab(row, 'Erledigt')), [false, false, true, true]);
  assert.deepEqual(rows.map(row => matchesTab(row, 'Ignoriert')), [false, false, true, false]);
});

test('attachments of one mail share a card; the mail is new if one attachment is new', () => {
  const rows = [
    { folder: 'INBOX', validity: 1, uid: 7, part: '2', date: '2026-02-20' },
    { folder: 'INBOX', validity: 1, uid: 7, part: '3', date: '2026-02-20', is_new: true },
    { folder: 'INBOX', validity: 1, uid: 7, part: '4', date: '2026-02-20', document_id: 'doc' },
    { folder: 'Online', validity: 1, uid: 7, part: '2', date: '2026-02-01' },
  ];
  const mails = groupMails(rows);
  assert.equal(mails.length, 2);
  assert.equal(mails[0].attachments.length, 3);
  assert.equal(mails[0].open.length, 2);
  assert.equal(mails[0].isNew, true);
  assert.equal(mails[1].isNew, false);
  const groups = mailGroups(mails, new Date(2026, 1, 21));
  assert.deepEqual(groups.map(([title, entries]) => [title, entries.length]),
    [['Neu seit deinem letzten Besuch', 1], ['Februar 2026', 1]]);
});

test('relative dates and estimated sizes', () => {
  const now = new Date(2026, 11, 15, 12);
  assert.match(relativeMailDate(new Date(2026, 11, 15, 9, 5).toISOString(), now), /^Heute, 09:05$/);
  assert.equal(relativeMailDate(new Date(2026, 11, 14, 9).toISOString(), now), 'Gestern');
  assert.equal(relativeMailDate(new Date(2026, 11, 11, 9).toISOString(), now), 'vor 4 Tagen');
  assert.match(relativeMailDate(new Date(2026, 10, 26, 9).toISOString(), now), /^26\. Nov/);
  assert.equal(relativeMailDate(new Date(2025, 2, 14, 9).toISOString(), now), '14.3.2025');
  assert.equal(relativeMailDate('', now), 'Ohne Datum');
  assert.equal(formatMailSize({ encoded_size: 137 * 1024 }), '≈ 100 KB');
  assert.equal(formatMailSize({ encoded_size: 999, size: 3 * 1024 * 1024 }), '3 MB');
  assert.equal(formatMailSize({}), '');
});

test('tab membership stays fixed until the user acts', () => {
  const row = { is_new: true };
  row.bucket = settledBucket(row);
  row.document_id = 'found-while-previewing';
  assert.equal(inTab(row, 'Offen'), true);
  assert.equal(inTab(row, 'Erledigt'), false);
  assert.equal(inTab(row, 'Archiviert'), false);
  const ignored = { ignored: true };
  ignored.bucket = settledBucket(ignored);
  assert.equal(inTab(ignored, 'Ignoriert'), true);
  ignored.ignored = false;
  ignored.bucket = settledBucket(ignored);
  assert.equal(inTab(ignored, 'Offen'), true);
  assert.equal(inTab({ document_id: 'x' }, 'Archiviert'), true);
});
