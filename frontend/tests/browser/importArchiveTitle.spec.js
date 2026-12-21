import { expect, test } from '@playwright/test';
import { completeRequiredMetadata, mount } from './fixtures/importHarness.js';

test('a scan shows the archive name and its sources, then commits the explicitly chosen title', async ({ page }) => {
  const commits = await mount(page, { title: 'Neuer Scan' });
  const lookups = [];
  await page.route('**/api/import/archive-title', async route => {
    const request = route.request().postDataJSON();
    lookups.push(request);
    await route.fulfill({ json: {
      title: 'Hauptuntersuchung 2026',
      needs_year: false,
      matches: [
        { id: 'report-2024', title: 'Hauptuntersuchung 2024', document_date: '2024-10-20' },
        { id: 'report-2022', title: 'Hauptuntersuchung 2022', document_date: '2022-10-20' },
      ],
    } });
  });
  await completeRequiredMetadata(page);
  await page.evaluate(() => {
    const { store } = window.importFixture;
    const doc = store.documents[0];
    store.renameDocument(doc.id, 'TÜV-Bericht vom 20.10.2026');
    doc.meta.titleSuggestion = doc.title;
    doc.meta.titleSuggestionMeta = { subject: 'Hauptuntersuchung', date: '2026-10-20' };
  });
  const titleField = page.getByLabel('Dokumentname', { exact: true });
  const proposal = page.locator('[data-field="name"]').getByRole('group', { name: 'Optionaler Namensvorschlag aus dem Archiv' });
  await expect(proposal.getByText('Hauptuntersuchung 2026', { exact: true })).toBeVisible();
  await expect(proposal).toHaveAttribute('title', /Hauptuntersuchung 2024 \(20\.10\.2024\)/);
  expect(lookups.at(-1)).toMatchObject({ subject: 'Hauptuntersuchung', document_date: '2026-10-20' });
  await expect(titleField).toHaveValue('TÜV-Bericht vom 20.10.2026');
  // The suggestion is optional: the import is available without taking it.
  await expect(page.getByRole('button', { name: 'Importieren', exact: true })).toBeEnabled();
  await proposal.getByRole('button', { name: 'Übernehmen', exact: true }).click();
  await expect(titleField).toHaveValue('Hauptuntersuchung 2026');
  await expect(proposal).toBeHidden();
  await page.getByRole('button', { name: 'Importieren', exact: true }).click();
  await expect.poll(() => commits[0]?.documents[0]?.title).toBe('Hauptuntersuchung 2026');
});

test('the archive name can be ignored or dismissed and the typed title is imported', async ({ page }) => {
  const commits = await mount(page, { title: 'Neuer Scan' });
  await page.route('**/api/import/archive-title', route => route.fulfill({ json: {
    title: 'Rente rauf, Steuern runter - Angebot', needs_year: false,
    matches: [{ id: 'offer', title: 'Rente rauf, Steuern runter - Angebot.pdf', document_date: '2026-09-28' }],
  } }));
  await completeRequiredMetadata(page);
  await page.evaluate(() => {
    const { store } = window.importFixture;
    const doc = store.documents[0];
    store.renameDocument(doc.id, 'Rente rauf - Steuer runter: Basisrente ist absetzbar');
    doc.meta.titleSuggestion = doc.title;
    doc.meta.titleSuggestionMeta = { subject: 'Basisrente', date: '2026-12-11' };
  });
  const proposal = page.getByRole('group', { name: 'Optionaler Namensvorschlag aus dem Archiv' });
  await expect(proposal).toBeVisible();
  await proposal.getByRole('button', { name: 'Namensvorschlag ausblenden' }).click();
  await expect(proposal).toBeHidden();
  await page.getByRole('button', { name: 'Importieren', exact: true }).click();
  await expect.poll(() => commits[0]?.documents[0]?.title).toBe('Rente rauf - Steuer runter: Basisrente ist absetzbar');
});

test('an invisible empty document does not block the import', async ({ page }) => {
  const commits = await mount(page, { title: 'Brief' });
  await completeRequiredMetadata(page);
  await page.evaluate(() => window.importFixture.store.addEmptyDocument());
  const importButton = page.getByRole('button', { name: 'Importieren', exact: true });
  await expect(importButton).toBeEnabled();
  await importButton.click();
  await expect.poll(() => commits[0]?.documents.length).toBe(1);
});

