import { expect, test } from '@playwright/test';
import { completeRequiredMetadata, mount } from './fixtures/importHarness.js';

async function disclosureHeights(toggle) {
  return toggle.evaluate(async button => {
    const list = document.getElementById(button.getAttribute('aria-controls'));
    const heights = [];
    const start = performance.now();
    button.click();
    do {
      await new Promise(resolve => requestAnimationFrame(resolve));
      heights.push(Math.round(list.getBoundingClientRect().height));
    } while (performance.now() - start < 360);
    return heights;
  });
}

test('a scan animates its archive matches and imports the chosen title', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  const commits = await mount(page, { documents: 0 });
  const sourceId = '10000000-0000-4000-8000-000000000001';
  const recognizedTitle = 'TÜV-Bericht vom 20.10.2026';
  await page.route('**/suggest-title', route => route.fulfill({ json: {
    status: 'ready',
    suggestion: recognizedTitle,
    meta: { subject: 'Hauptuntersuchung', date: '2026-10-20', analysis_phase: 'llm' },
  } }));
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
  await page.evaluate(id => window.importFixture.component.value.openWithRemoteSources({ sources: [{
    source_file_id: id,
    source_type: 'scanner',
    original_name: 'Scan-20261020-112530.pdf',
    page_count: 1,
    created_at: '2026-10-20T11:25:30Z',
  }] }), sourceId);
  const titleField = page.getByLabel('Dokumentname', { exact: true });
  await expect(titleField).toHaveValue(recognizedTitle);
  await completeRequiredMetadata(page);
  const proposal = page.locator('[data-field="name"]').getByRole('group', { name: 'Optionaler Namensvorschlag aus dem Archiv' });
  await expect(proposal.getByText('Hauptuntersuchung 2026', { exact: true })).toBeVisible();
  const toggle = proposal.getByRole('button', { name: '2 Archivtreffer' });
  const matches = proposal.getByRole('list', { name: 'Passende Archivdokumente' });
  await expect(toggle).toHaveAttribute('aria-expanded', 'false');
  await expect(matches).toBeHidden();
  const opening = await disclosureHeights(toggle);
  const expandedHeight = opening.at(-1);
  const isIntermediateHeight = height => height > 0 && height < expandedHeight;
  expect(opening.some(isIntermediateHeight)).toBe(true);
  await expect(toggle).toHaveAttribute('aria-expanded', 'true');
  await expect(matches).toBeVisible();
  await expect(matches.getByRole('listitem')).toHaveCount(2);
  await expect(matches.getByText('Hauptuntersuchung 2024')).toBeVisible();
  await expect(matches.locator('time[datetime="2024-10-20"]')).toHaveText('20.10.2024');
  const closing = await disclosureHeights(toggle);
  expect(closing.some(isIntermediateHeight)).toBe(true);
  expect(closing.at(-1)).toBe(0);
  await expect(toggle).toHaveAttribute('aria-expanded', 'false');
  await expect(matches).toBeHidden();
  expect(lookups.at(-1)).toMatchObject({ subject: 'Hauptuntersuchung', document_date: '2026-10-20' });
  await expect(titleField).toHaveValue(recognizedTitle);
  // The suggestion is optional: the import is available without taking it.
  await expect(page.getByRole('button', { name: 'Importieren', exact: true })).toBeEnabled();
  await proposal.getByRole('button', { name: 'Übernehmen', exact: true }).click();
  await expect(titleField).toHaveValue('Hauptuntersuchung 2026');
  await expect(proposal).toBeHidden();
  await page.getByRole('button', { name: 'Importieren', exact: true }).click();
  await expect.poll(() => commits[0]?.documents[0]?.title).toBe('Hauptuntersuchung 2026');
  expect(commits[0].documents[0].pages).toMatchObject([{ source_file_id: sourceId, page_index: 0 }]);
});

test('the archive name can be ignored or dismissed and the typed title is imported', async ({ page }) => {
  await page.setViewportSize({ width: 430, height: 900 });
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
  await proposal.getByRole('button', { name: '1 Archivtreffer' }).click();
  await expect(proposal.getByText('Rente rauf, Steuern runter - Angebot.pdf', { exact: true })).toBeVisible();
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

