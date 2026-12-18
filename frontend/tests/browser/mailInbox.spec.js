import { test, expect } from '@playwright/test';
import { mount } from './fixtures/importHarness.js';

// Minimal one-page PDF so the preview can render without a real mailbox.
const PDF = (() => {
  const stream = '0.2 0.2 0.2 rg 40 760 220 14 re f\n0.6 0.6 0.6 rg 40 700 500 5 re f\n40 680 420 5 re f';
  return `%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R>>endobj\n4 0 obj<</Length ${stream.length}>>stream\n${stream}\nendstream endobj\ntrailer<</Root 1 0 R>>\n%%EOF`;
})();
const key = char => char.repeat(64);

async function mailbox(page, items, extra = {}) {
  const state = [];
  await page.route('**/api/import/mail?*', route => {
    if (new URL(route.request().url()).searchParams.get('uid')) {
      return route.fulfill({ body: PDF, headers: { 'Content-Type': 'application/pdf', 'X-Archive-Document': '',
        'Access-Control-Expose-Headers': 'X-Archive-Document' } });
    }
    return route.fulfill({ json: { validity: 1, items, ...extra } });
  });
  await page.route('**/api/import/mail/state', route => {
    state.push(route.request().postDataJSON());
    return route.fulfill({ status: 204 });
  });
  await page.getByRole('button', { name: /Mail-Inbox/ }).click();
  return state;
}

const camper = [
  { uid: 5, part: '2', key: key('a'), name: 'Rechnung_103013.pdf', encoded_size: 140000, sender: 'Project Camper <shop@example.org>', subject: 'Rechnung und Versand' },
  { uid: 5, part: '3', key: key('b'), name: 'Lieferschein.pdf', sender: 'Project Camper <shop@example.org>', subject: 'Rechnung und Versand' },
];

test('Mail-Inbox stays inside the import screen', async ({ page }) => {
  await mount(page, { documents: 0, mailLogin: 'test@me.com' });
  await mailbox(page, [{ uid: 1, part: '2', name: 'Beleg.pdf', sender: 'Stadtwerke <info@example.org>', subject: 'Jahresabrechnung' }]);
  await expect(page.locator('.isd-grid-scroll .mail-row')).toBeVisible();
  await expect(page.getByRole('dialog')).toHaveCount(1);
  await expect(page.getByText('Beleg.pdf')).toBeVisible();
  await expect(page.getByText('Stadtwerke', { exact: true })).toBeVisible();
  await expect(page.getByText('Anhänge auswählen, um sie zu übernehmen')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Übernehmen' })).toHaveCount(0);
  await page.getByText('Jahresabrechnung').click();
  await expect(page.getByText('1 ausgewählt')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Übernehmen' })).toBeEnabled();
  await page.getByText('Jahresabrechnung').click();
  await expect(page.getByRole('button', { name: 'Übernehmen' })).toHaveCount(0);
  await page.getByText('Beleg.pdf').click();
  await expect(page.getByText('1 ausgewählt')).toBeVisible();
  await page.getByRole('button', { name: 'Zurück zur Quellenauswahl' }).click();
  await expect(page.getByRole('button', { name: /Mail-Inbox/ })).toBeFocused();
});

test('without a stored mail account the import start offers no Mail-Inbox', async ({ page }) => {
  await mount(page, { documents: 0 });
  await expect(page.getByRole('button', { name: /PDFs auswählen/ })).toBeVisible();
  await expect(page.getByRole('button', { name: /Mail-Inbox/ })).toHaveCount(0);
});

test('an account that is no longer reachable shows the setup action inside the inbox', async ({ page }) => {
  await mount(page, { documents: 0, mailLogin: 'test@me.com' });
  await page.route('**/api/import/mail?*', route => route.fulfill({ json: { configured: false, items: [] } }));
  await page.getByRole('button', { name: /Mail-Inbox/ }).click();
  await expect(page.locator('.mail-inbox .pm-empty-state')).toContainText('Kein Mail-Konto verbunden');
  await expect(page.getByRole('button', { name: 'Mail-Konto einrichten' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Übernehmen' })).toHaveCount(0);
  await expect(page.getByLabel('Geladene Anhänge durchsuchen')).toHaveCount(0);
});

test('automatically includes Online and loads older mails on request', async ({ page }) => {
  await mount(page, { documents: 0, mailLogin: 'test@me.com' });
  await page.route('**/api/import/mail?*', route => {
    const params = new URL(route.request().url()).searchParams;
    if (params.get('folder') === 'INBOX') return route.fulfill({ json: {
      folders: [{ folder: 'Online', label: 'Online' }], validity: 1,
      items: [{ uid: 3, part: '2', name: 'Brief.pdf', date: '2026-12-01T10:00:00Z' }],
    } });
    if (params.get('folder') !== 'Online') return route.abort();
    const older = params.get('before') === '3' && params.get('validity') === '42';
    return route.fulfill({ json: {
      validity: 42, before: older ? null : 3,
      items: [{ uid: older ? 2 : 3, part: '2', name: older ? 'Alt.pdf' : 'Shop.pdf', date: older ? '2026-10-03T10:00:00Z' : '2026-11-20T10:00:00Z' }],
    } });
  });
  await page.getByRole('button', { name: /Mail-Inbox/ }).click();
  await expect(page.locator('.mail-row')).toHaveCount(2);
  const more = page.getByRole('button', { name: 'Ältere Mails anzeigen' });
  await page.waitForTimeout(400);
  await expect(page.locator('.mail-row')).toHaveCount(2);
  await more.click();
  await expect(page.locator('.mail-row')).toHaveCount(3);
  await expect(page.locator('.pm-dialog__subtitle')).toContainText('alle Mails geprüft');
  await expect(more).toHaveCount(0);
  await page.getByLabel('Geladene Anhänge durchsuchen').fill('Online');
  await expect(page.locator('.mail-row')).toHaveCount(2);
  await expect(page.locator('.mail-list')).toContainText('Shop.pdf');
  await expect(page.locator('.mail-list')).toContainText('Alt.pdf');
  await page.getByLabel('Geladene Anhänge durchsuchen').fill('');
  await page.getByRole('button', { name: 'Ordner filtern: Alle Ordner' }).click();
  await expect(page.locator('.mail-folder-menu')).toContainText('Online2');
  await page.locator('.mail-folder-menu').getByText('Posteingang').click();
  await expect(page.getByRole('button', { name: 'Ordner filtern: Posteingang' })).toBeVisible();
  await expect(page.locator('.mail-row')).toHaveCount(1);
  await expect(page.locator('.mail-list')).toContainText('Brief.pdf');
});

test('one card per mail with visible file names; settled attachments live under Erledigt', async ({ page }) => {
  // Rows carry no own action buttons; decisions happen in the selection bar.
  await mount(page, { documents: 0, mailLogin: 'test@me.com' });
  await mailbox(page, [...camper,
    { uid: 4, part: '2', key: key('c'), name: 'Alt.pdf', ignored: true, sender: 'Stadtwerke <info@example.org>', subject: 'Abschlag' }]);
  await expect(page.locator('.mail-row')).toHaveCount(1);
  await expect(page.locator('.mail-row .mail-attachment')).toHaveCount(2);
  await expect(page.locator('.mail-row')).toContainText('Lieferschein.pdf');
  await expect(page.locator('.mail-row')).toContainText('1 S. · 1 KB');
  await expect(page.locator('.mail-attachment .v-btn')).toHaveCount(0);
  await page.getByText('Rechnung und Versand').click();
  await expect(page.getByText('2 ausgewählt')).toBeVisible();
  await page.getByRole('button', { name: /^Erledigt/ }).click();
  await expect(page.locator('.mail-done-row')).toHaveCount(1);
  await expect(page.locator('.mail-done-row')).toContainText('Alt.pdf');
  await expect(page.getByRole('button', { name: 'Wiederherstellen' })).toBeVisible();
});

test('the selection bar has no target menu and ignores the selection', async ({ page }) => {
  await mount(page, { documents: 0, mailLogin: 'test@me.com' });
  const state = await mailbox(page, [...camper,
    { uid: 4, part: '2', key: key('c'), name: 'Mahnung.pdf', sender: 'Stadtwerke <info@example.org>', subject: 'Mahnung' }]);
  await page.getByText('Rechnung und Versand').click();
  await page.getByText('Rechnung_103013.pdf').click();
  await page.getByText('Mahnung.pdf').click();
  await expect(page.getByText('2 ausgewählt')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Ziel der Übernahme wählen' })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Übernehmen' })).toHaveAttribute('title', /zu einem Dokument zusammengeführt/);
  await page.getByRole('button', { name: 'Ignorieren', exact: true }).click();
  await expect.poll(() => state.at(-1)).toEqual({ keys: [key('b'), key('c')], ignored: true });
  await expect(page.getByText('Anhänge auswählen, um sie zu übernehmen')).toBeVisible();
  await expect(page.locator('.mail-row')).toHaveCount(1);
});

test('state problems show an actionable band and empty views explain themselves', async ({ page }) => {
  await mount(page, { documents: 0, mailLogin: 'test@me.com' });
  await mailbox(page, [{ uid: 1, part: '2', key: key('d'), name: 'Beleg.pdf', document_id: 'doc-1', sender: 'Stadtwerke <info@example.org>' }],
    { state_warning: 'Der lokale Mailstatus ist vorübergehend nicht verfügbar.' });
  await expect(page.locator('.mail-band')).toContainText('Ignorieren und „Neu“-Markierung sind kurz nicht verfügbar.');
  await expect(page.locator('.mail-band').getByRole('button', { name: 'Erneut versuchen' })).toBeVisible();
  await page.locator('.mail-band').getByRole('button', { name: 'Hinweis schließen' }).click();
  await expect(page.locator('.mail-band')).toHaveCount(0);
  await expect(page.getByText('Alles erledigt')).toBeVisible();
  await page.getByRole('button', { name: 'Erledigte ansehen' }).click();
  await expect(page.locator('.mail-done-row')).toContainText('Beleg.pdf');
  await page.getByLabel('Geladene Anhänge durchsuchen').fill('Gibtsnicht');
  await expect(page.getByText('Keine Anhänge zu „Gibtsnicht“')).toBeVisible();
  await page.getByRole('button', { name: 'Suche zurücksetzen' }).click();
  await expect(page.getByLabel('Geladene Anhänge durchsuchen')).toHaveValue('');
});

test('keyboard: arrows move, Enter previews with paging, I ignores', async ({ page }) => {
  await mount(page, { documents: 0, mailLogin: 'test@me.com' });
  const state = await mailbox(page, [...camper,
    { uid: 4, part: '2', key: key('c'), name: 'Mahnung.pdf', sender: 'Stadtwerke <info@example.org>', subject: 'Mahnung' }]);
  const search = page.getByLabel('Geladene Anhänge durchsuchen');
  await search.focus();
  await page.keyboard.press('ArrowDown');
  await expect(page.getByRole('checkbox').first()).toBeFocused();
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('Space');
  await expect(page.getByText('1 ausgewählt')).toBeVisible();
  await page.keyboard.press('Enter');
  const viewer = page.getByLabel('Anhangvorschau');
  await expect(viewer).toContainText('Lieferschein.pdf');
  await expect(viewer).toContainText('Anhang 2 von 3');
  await expect(viewer.locator('img')).toBeVisible();
  await expect(viewer).toContainText('Seite 1 von 1');
  await expect(viewer.getByRole('button', { name: 'Abwählen' })).toBeVisible();
  await page.keyboard.press('ArrowDown');
  await expect(viewer).toContainText('Mahnung.pdf');
  await page.keyboard.press('Escape');
  await expect(viewer).toHaveCount(0);
  await expect(page.getByRole('dialog')).toHaveCount(1);
  await page.keyboard.press('i');
  await expect.poll(() => state.at(-1)).toEqual({ keys: [key('c')], ignored: true });
  await expect(page.locator('.mail-list')).not.toContainText('Mahnung.pdf');
});

test('a missing status migration is explained once, without a useless retry', async ({ page }) => {
  await mount(page, { documents: 0, mailLogin: 'test@me.com' });
  await mailbox(page, camper, { state_warning: 'Für Besuchsstand und Ignorieren fehlt Datenbankmigration 122.', state_issue: 'migration' });
  const band = page.locator('.mail-band');
  await expect(band).toContainText('brauchen noch ein Datenbank-Update');
  await expect(band.getByRole('button', { name: 'Erneut versuchen' })).toHaveCount(0);
  await band.getByRole('button', { name: 'Hinweis schließen' }).click();
  await expect(band).toHaveCount(0);
  await page.getByText('Rechnung und Versand').click();
  await expect(page.getByText('2 ausgewählt')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Ignorieren', exact: true })).toBeDisabled();
});

test('archive hits found while previews load do not move counts', async ({ page }) => {
  await mount(page, { documents: 0, mailLogin: 'test@me.com' });
  await page.route('**/api/import/mail?*', route => {
    const params = new URL(route.request().url()).searchParams;
    if (params.get('uid')) {
      const archived = params.get('key') === key('b') ? 'doc-9' : '';
      return route.fulfill({ body: PDF, headers: { 'Content-Type': 'application/pdf', 'X-Archive-Document': archived,
        'Access-Control-Expose-Headers': 'X-Archive-Document' } });
    }
    return route.fulfill({ json: { validity: 1, items: camper } });
  });
  await page.getByRole('button', { name: /Mail-Inbox/ }).click();
  const lieferschein = page.locator('.mail-attachment').filter({ hasText: 'Lieferschein.pdf' });
  await expect(lieferschein.getByRole('button', { name: 'Archiviert · öffnen' })).toBeVisible();
  await expect(page.getByRole('button', { name: /^Offen/ })).toHaveText('Offen2');
  await expect(page.getByRole('button', { name: /^Erledigt/ })).toHaveText('Erledigt');
  await page.getByText('Rechnung_103013.pdf').click();
  await page.getByRole('button', { name: 'Ignorieren', exact: true }).click();
  await expect(page.getByRole('button', { name: /^Offen/ })).toHaveText('Offen1');
  await expect(page.getByRole('button', { name: /^Erledigt/ })).toHaveText('Erledigt1');
});

test('shows the ten newest mails and reveals older ones in steps of ten', async ({ page }) => {
  await mount(page, { documents: 0, mailLogin: 'test@me.com' });
  const rows = Array.from({ length: 23 }, (_, index) => ({
    uid: 100 - index, part: '2', key: (index + 10).toString(16).padStart(64, '0'), name: `Beleg-${index + 1}.pdf`,
    date: new Date(Date.UTC(2026, 10, 30 - index)).toISOString(), sender: `Absender ${index + 1} <a@example.org>`,
    subject: `Mail ${index + 1}`,
  }));
  await mailbox(page, rows);
  await expect(page.locator('.mail-row')).toHaveCount(10);
  await expect(page.locator('.mail-list')).toContainText('Beleg-10.pdf');
  await expect(page.locator('.mail-list')).not.toContainText('Beleg-11.pdf');
  await expect(page.locator('.mail-more-row')).toContainText('10 Mails angezeigt · 13 weitere geladen');
  await expect(page.getByRole('button', { name: /^Offen/ })).toHaveText('Offen23');
  const more = page.getByRole('button', { name: 'Ältere Mails anzeigen' });
  await more.click();
  await expect(page.locator('.mail-row')).toHaveCount(20);
  await more.click();
  await expect(page.locator('.mail-row')).toHaveCount(23);
  await expect(more).toHaveCount(0);
  await page.getByLabel('Geladene Anhänge durchsuchen').fill('Beleg');
  await expect(page.locator('.mail-row')).toHaveCount(10);
});

test('the X closes the import window while Esc steps back out of the mail inbox', async ({ page }) => {
  await mount(page, { documents: 0, mailLogin: 'test@me.com' });
  await mailbox(page, camper);
  await expect(page.locator('.mail-row')).toHaveCount(1);
  await page.locator('.mail-row').click({ position: { x: 4, y: 4 } });
  await page.keyboard.press('Escape');
  await expect(page.locator('.mail-inbox')).toHaveCount(0);
  await expect(page.getByRole('dialog')).toHaveCount(1);
  await page.getByRole('button', { name: /Mail-Inbox/ }).click();
  await expect(page.locator('.mail-row')).toHaveCount(1);
  await page.getByRole('button', { name: 'Dialog schließen' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
});

const shop = 'Shop <info@shop.example>';
const agb = (uid, extra = {}) => ({ uid, part: '3', key: key(`a${uid}`), name: 'AGB.pdf', encoded_size: 52000, sender: shop,
  subject: `Bestellung ${uid}`, rule_key: key('ru'), date: new Date(Date.UTC(2026, 10, uid)).toISOString(), ...extra });

test('recurring attachments can be ignored by rule and the rule lifted again', async ({ page }) => {
  await mount(page, { documents: 0, mailLogin: 'test@me.com' });
  const state = await mailbox(page, [agb(4), agb(3), agb(2), agb(1, { encoded_size: 61000 })]);
  const band = page.locator('.mail-band.is-offer');
  await expect(band).toContainText('„AGB.pdf“ von Shop kam in 3 Mails');
  await band.getByRole('button', { name: 'Immer ignorieren' }).click();
  await expect.poll(() => state.at(-1)).toEqual({ keys: [key('ru')], ignored: true });
  await expect(page.locator('.mail-row')).toHaveCount(0);
  await expect(band).toHaveCount(0);
  await page.locator('.mail-tabs').getByRole('button', { name: /^Erledigt/ }).click();
  await expect(page.locator('.mail-done-row')).toHaveCount(4);
  await page.getByRole('button', { name: 'Regel aufheben' }).first().click();
  await expect.poll(() => state.at(-1)).toEqual({ keys: [key('ru')], ignored: false });
  await page.locator('.mail-tabs').getByRole('button', { name: /^Offen/ }).click();
  await expect(page.locator('.mail-row')).toHaveCount(4);
  await expect(band).toHaveCount(0);
});

test('a declined offer is remembered and existing rules are not offered again', async ({ page }) => {
  await mount(page, { documents: 0, mailLogin: 'test@me.com' });
  const state = await mailbox(page, [agb(4), agb(3), agb(2)]);
  await page.getByRole('button', { name: 'Nicht fragen' }).click();
  await expect.poll(() => state.at(-1)).toEqual({ keys: [key('ru')], ignored: false });
  await expect(page.locator('.mail-band.is-offer')).toHaveCount(0);
  await expect(page.locator('.mail-row')).toHaveCount(3);
});

test('ignoring can be undone from the notification', async ({ page }) => {
  await mount(page, { documents: 0, notifications: true, mailLogin: 'test@me.com' });
  const state = await mailbox(page, camper);
  await page.getByText('Lieferschein.pdf').click();
  await page.getByRole('button', { name: 'Ignorieren', exact: true }).click();
  await expect.poll(() => state.at(-1)).toEqual({ keys: [key('b')], ignored: true });
  const toast = page.getByText('1 Anhang ignoriert.');
  await expect(toast).toBeVisible();
  await page.getByRole('button', { name: 'Rückgängig' }).click();
  await expect.poll(() => state.at(-1)).toEqual({ keys: [key('b')], ignored: false });
  await expect(page.locator('.mail-attachment')).toHaveCount(2);
  await expect(page.getByRole('button', { name: /^Erledigt/ })).toHaveText('Erledigt');
});

test('taking attachments carries sender, subject and date into the import and its note', async ({ page }) => {
  const commits = await mount(page, { documents: 0, mailLogin: 'test@me.com' });
  let n = 0;
  await page.route('**/api/import/source', route => route.fulfill({ json: { items: [{
    source_file_id: `src-${++n}`, page_count: 1, original_name: `scan_000${n}.pdf`, source_revision: 'r1' }] } }));
  await mailbox(page, [
    { uid: 9, part: '2', key: key('s1'), name: 'scan_0001.pdf', sender: '"Hausverwaltung Jantzen" <hv@jantzen.example>',
      subject: 'AW: Nebenkostenabrechnung 2025', date: '2026-11-04T10:00:00' },
    { uid: 9, part: '3', key: key('s2'), name: 'scan_0002.pdf', sender: '"Hausverwaltung Jantzen" <hv@jantzen.example>',
      subject: 'AW: Nebenkostenabrechnung 2025', date: '2026-11-04T10:00:00' },
  ]);
  await page.getByText('Nebenkostenabrechnung 2025').click();
  await page.getByRole('button', { name: 'Übernehmen' }).click();
  await expect(page.locator('.isd-mail-origin')).toContainText('Aus E-Mail von Hausverwaltung Jantzen');
  const doc = await page.evaluate(() => {
    const [doc] = window.importFixture.store.documents;
    return { count: window.importFixture.store.documents.length, pages: doc.pages.length, title: doc.title,
      date: doc.meta.form.date, origin: doc.meta.form.aiFilled, proposal: doc.meta.form.proposals.correspondent };
  });
  expect(doc).toMatchObject({ count: 1, pages: 2, title: 'Nebenkostenabrechnung 2025', date: '04.11.2026',
    origin: { title: 'Mail', date: 'Mail' }, proposal: { value: 'Hausverwaltung Jantzen', origin: 'Mail' } });
  await expect(page.getByRole('button', { name: 'Vorschlag aus der E-Mail für Korrespondent anzeigen' })).toBeVisible();
  await page.evaluate(() => {
    const { store, correspondents } = window.importFixture;
    correspondents.correspondents = [{ id: '30000000-0000-4000-8000-000000000001', name: 'Testfirma', kind: 'organization' }];
    Object.assign(store.documents[0].meta.form, { category: 'Brief', correspondentId: correspondents.correspondents[0].id, note: 'Geprüft.' });
    store.documents[0].meta.pendingTagNames = ['Unterlagen'];
  });
  await page.getByRole('button', { name: 'Importieren', exact: true }).click();
  await expect.poll(() => commits.length).toBe(1);
  expect(commits[0].documents[0].note).toBe('Geprüft.\n\nQuelle: E-Mail von Hausverwaltung Jantzen <hv@jantzen.example> vom 04.11.2026 · Betreff „Nebenkostenabrechnung 2025“');
});
