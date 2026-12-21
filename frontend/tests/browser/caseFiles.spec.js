import { expect, test } from '@playwright/test';
import { syntheticDocumentPdf } from './fixtures/syntheticDocumentPdf.js';

async function openWorkspace(page) {
  await page.route('**/__case-files-workspace', route => route.fulfill({
    contentType: 'text/html', body: '<html lang="de"><body><div id="app"></div></body></html>',
  }));
  await page.goto('/__case-files-workspace');
  await page.evaluate(() => import('/tests/browser/fixtures/caseFilesWorkspace.js').then(module => module.mountCaseFiles()));
}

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
  await openWorkspace(page);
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

test('the overview opens with the dossier summary and keeps it across tabs', async ({ page }) => {
  const file = {
    id: 'case-1', title: 'Wohnung', category: 'general', icon: 'mdi-folder-outline', color: '#5B6E9A',
    default_view: 'overview', document_count: 0, links: [],
    events: [{ id: 'event-1', title: 'Mietvertrag unterschrieben', occurred_on: '2026-09-10' }],
  };
  const base = `/api/case-files/${file.id}`;
  let releaseDetail;
  let releaseSummary;
  let releaseGeneration;
  const detailPending = new Promise(resolve => { releaseDetail = resolve; });
  const summaryPending = new Promise(resolve => { releaseSummary = resolve; });
  const generationPending = new Promise(resolve => { releaseGeneration = resolve; });
  let summaryReads = 0;
  await page.route(url => url.pathname.startsWith('/api/'), async route => {
    const path = new URL(route.request().url()).pathname;
    if (path === '/api/case-files') return route.fulfill({ json: { categories: [], items: [file] } });
    if (path === base) {
      await detailPending;
      return route.fulfill({ json: file });
    }
    if (path === base + '/facts') return route.fulfill({ json: { facts: [] } });
    if (path === base + '/summary') {
      const creating = route.request().method() === 'POST';
      if (!creating) summaryReads++;
      await (creating ? generationPending : summaryPending);
      return route.fulfill({ json: {
        summary: creating ? 'Der Mietvertrag läuft seit Oktober.' : 'Der Mietvertrag ist unterschrieben.',
        can_generate: true, source_count: 0, created_at: '2026-09-10T08:00:00Z',
      } });
    }
    return route.fulfill({ json: { items: [] } });
  });

  try {
    await openWorkspace(page);
    await page.getByRole('button', { name: /Wohnung öffnen/ }).click();
    const overview = page.getByRole('button', { name: 'Überblick', exact: true });
    const timeline = page.getByRole('button', { name: /^Chronologie/ });
    const summary = page.getByRole('region', { name: 'Stand der Dinge' });
    await expect.poll(() => summaryReads).toBe(1);
    releaseDetail();
    await expect(overview).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByRole('heading', { name: 'Letzte Ereignisse' })).toBeHidden();

    await timeline.click();
    await expect(page.getByText('Mietvertrag unterschrieben', { exact: true })).toBeVisible();
    releaseSummary();
    await overview.click();
    await expect(summary).toContainText('Der Mietvertrag ist unterschrieben.');
    await expect(page.getByRole('heading', { name: 'Letzte Ereignisse' })).toBeVisible();

    await summary.getByRole('button', { name: 'Neu erstellen' }).click();
    await expect(summary.getByRole('button', { name: 'Abbrechen' })).toBeVisible();
    await timeline.click();
    releaseGeneration();
    await overview.click();
    await expect(summary).toContainText('Der Mietvertrag läuft seit Oktober.');
    expect(summaryReads).toBe(1);
  } finally {
    releaseDetail();
    releaseSummary();
    releaseGeneration();
  }
});

test('only the docked dossier PDF preview hides the page-count badge', async ({ page }) => {
  await page.setViewportSize({ width: 1600, height: 900 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const links = ['Mietvertrag', 'Übergabeprotokoll'].map((title, index) => ({
    id: `link-${index}`, document_id: `doc-${index}`, title, origin: 'manual',
  }));
  const file = {
    id: 'case-1', title: 'Wohnung', category: 'general', icon: 'mdi-folder-outline', color: '#5B6E9A',
    default_view: 'docs', document_count: links.length, links, events: [],
  };
  await page.route(url => url.pathname.startsWith('/api/'), route => {
    const { pathname } = new URL(route.request().url());
    if (pathname === '/api/case-files') return route.fulfill({ json: { categories: [], items: [file] } });
    if (pathname === '/api/case-files/case-1') return route.fulfill({ json: file });
    if (pathname === '/api/case-files/case-1/facts') return route.fulfill({ json: { facts: [] } });
    if (pathname === '/api/case-files/case-1/summary') return route.fulfill({ json: { summary: null, can_generate: true } });
    if (/^\/api\/documents\/doc-\d+\/file$/.test(pathname)) {
      return route.fulfill({ contentType: 'application/pdf', body: syntheticDocumentPdf() });
    }
    return route.fulfill({ json: { items: [] } });
  });

  await openWorkspace(page);
  await page.getByRole('button', { name: /Wohnung öffnen/ }).click();
  await page.getByRole('button', { name: 'PDF öffnen – Mietvertrag', exact: true }).click();
  const docked = page.getByRole('complementary', { name: 'Lese-Ansicht' });
  const preview = docked.getByRole('region', { name: 'Vorschau: Mietvertrag' });
  await expect(preview.locator('.pdf-preview__page canvas').first()).toBeVisible();
  await expect(preview.getByTitle('2 Seiten', { exact: true })).toHaveCount(0);
  await expect(preview.locator('.doc-overlay__counter')).toHaveAttribute('aria-label', 'Dokument 1 von 2');
  await preview.getByRole('button', { name: 'Nächstes Dokument' }).click();
  const next = docked.getByRole('region', { name: 'Vorschau: Übergabeprotokoll' });
  await expect(next.locator('.doc-overlay__counter')).toHaveAttribute('aria-label', 'Dokument 2 von 2');
  await next.getByRole('button', { name: 'Vollbild', exact: true }).click();
  const expanded = page.getByRole('region', { name: 'Vorschau: Übergabeprotokoll' });
  await expect(expanded.getByTitle('2 Seiten', { exact: true })).toBeVisible();
});
