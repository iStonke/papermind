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
  const proposal = page.locator('[data-field="name"]').getByRole('region', { name: 'Namensvorschlag aus dem Archiv' });
  await expect(proposal.getByText('Hauptuntersuchung 2026', { exact: true })).toBeVisible();
  await expect(proposal.getByRole('listitem')).toHaveCount(2);
  await expect(proposal.getByText('Hauptuntersuchung 2024', { exact: false })).toBeVisible();
  expect(lookups.at(-1)).toMatchObject({ subject: 'Hauptuntersuchung', document_date: '2026-10-20' });
  await expect(titleField).toHaveValue('TÜV-Bericht vom 20.10.2026');
  await proposal.getByRole('button', { name: 'Übernehmen', exact: true }).click();
  await expect(titleField).toHaveValue('Hauptuntersuchung 2026');
  await expect(proposal.getByRole('button', { name: 'Übernommen' })).toBeDisabled();
  await page.getByRole('button', { name: 'Importieren', exact: true }).click();
  await expect.poll(() => commits[0]?.documents[0]?.title).toBe('Hauptuntersuchung 2026');
});
