import { expect, test } from '@playwright/test';

async function mount(page, category) {
  await page.route('**/__vocabulary-settings', route => route.fulfill({
    contentType: 'text/html',
    body: '<div id="app" class="papermind-app"></div>',
  }));
  await page.goto('/__vocabulary-settings');
  await page.evaluate(async options => (await import('/tests/browser/fixtures/vocabularySettings.js')).mountVocabularySettings(options), { category });
}

test('the retired correspondents settings key falls back to appearance', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('pm.settings.activeCategory', 'correspondents'));
  await mount(page, 'correspondents');
  await expect(page.getByRole('tab', { name: 'Korrespondenten', exact: true })).toHaveAttribute('aria-selected', 'false');
  await expect(page.getByRole('tab', { name: 'Darstellung', exact: true })).toHaveAttribute('aria-selected', 'true');
});

test('document type settings manage areas instead of linking to the document workspace', async ({ page }) => {
  await page.route('**/api/document-types/areas', route => route.fulfill({ json: { items: [
    { key: 'finance', name: 'Finanzen', sort_order: 0 },
    { key: 'other', name: 'Sonstiges', sort_order: 1 },
  ] } }));
  await page.route('**/api/document-types?*', route => route.fulfill({ json: { items: [] } }));
  await mount(page, 'categories');
  await expect(page.getByRole('tab', { name: 'Dokumenttypen', exact: true })).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByRole('textbox', { name: 'Dokumenttypen durchsuchen' })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Zu den Dokumenttypen', exact: true })).toHaveCount(0);
  await expect(page.getByRole('list', { name: 'Bereiche verwalten' })).toContainText('Finanzen');
  await expect(page.getByRole('button', { name: 'Bereich hinzufügen', exact: true })).toBeEnabled();
});
