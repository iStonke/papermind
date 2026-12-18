import { expect, test } from '@playwright/test';

test('reviewing a dossier suggestion previews and saves the edited rules', async ({ page }) => {
  const rules = [
    { field: 'document_type', op: 'equals', value: 'Rechnung' },
    { field: 'correspondent', op: 'equals', value: 'Stadtwerke GmbH' },
  ];
  const rulesJson = { version: 1, group: { op: 'AND', rules } };
  const doc = { document_id: 'doc-1', title: 'Stromrechnung', document_date: '2026-01-03', sender: 'Stadtwerke' };
  const categories = [{ value: 'general', title: 'Allgemein', icon: 'mdi-folder-outline', color: '#5B6E9A' }];
  const items = [];
  const creates = [];
  await page.route(url => url.pathname.startsWith('/api/'), route => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body, status = 200) => route.fulfill({ json: body, status });
    if (path === '/api/case-files' && request.method() === 'POST') {
      const body = request.postDataJSON();
      creates.push(body);
      const row = { ...body, id: 'case-1', document_count: 7, previews: [], updated_at: '2026-01-03' };
      items.push(row);
      return json(row, 201);
    }
    if (path === '/api/case-files') return json({ categories, items });
    if (path === '/api/case-files/suggestions') return json({ items: [{
      title: 'Rechnung – Stadtwerke', reason: 'Dokumenttyp „Rechnung“ bei Stadtwerke',
      rules_json: rulesJson, document_count: 3, examples: [doc],
    }] });
    if (path === '/api/case-files/rules/preview') {
      const count = request.postDataJSON().rules_json.group.rules.length === 2 ? 3 : 7;
      return json({ total: count, excluded: 0, manual: 0, items: [doc] });
    }
    if (path === '/api/document-types' || path === '/api/tags') return json([]);
    return json({ items: [] });
  });
  await page.route('**/__case-files-workspace', route => route.fulfill({
    contentType: 'text/html', body: '<html lang="de"><body><div id="app"></div></body></html>',
  }));
  await page.goto('/__case-files-workspace');
  await page.evaluate(() => import('/tests/browser/fixtures/caseFilesWorkspace.js').then(module => module.mountCaseFiles()));
  // Vorschläge stehen direkt im „Neues Dossier“-Fenster hinter „+“.
  await page.getByRole('button', { name: 'Neues Dossier', exact: true }).click();
  const popover = page.getByRole('dialog', { name: 'Neues Dossier' });
  await expect(popover.getByText('Vorschläge aus deinem Archiv')).toBeVisible();
  await expect(popover.getByText('3 Dokumente', { exact: true })).toBeVisible();
  const review = popover.getByRole('button', { name: /Rechnung – Stadtwerke/ });
  await review.click();
  const editor = page.getByRole('dialog').filter({ hasText: 'Dossier aus Vorschlag anlegen' });
  await expect(editor.getByText('3 Treffer', { exact: true })).toBeVisible();
  await expect(editor.getByText('Stromrechnung', { exact: true })).toBeVisible();
  await editor.getByRole('button', { name: 'Zurück zu Vorschlägen' }).click();
  await expect(review).toBeVisible();
  expect(creates).toEqual([]);

  await review.click();
  await editor.getByLabel('Bezeichnung', { exact: true }).fill('Meine Rechnungen');
  await editor.getByRole('button', { name: 'Regel entfernen' }).last().click();
  await expect(editor.getByText('7 Treffer', { exact: true })).toBeVisible();
  await editor.getByRole('button', { name: 'Dossier anlegen', exact: true }).click();
  await expect(page.getByRole('button', { name: /Meine Rechnungen öffnen/ })).toBeVisible();
  expect(creates).toEqual([expect.objectContaining({
    title: 'Meine Rechnungen', rules_enabled: true,
    rules_json: { ...rulesJson, group: { op: 'AND', rules: [rules[0]] } },
  })]);
});
