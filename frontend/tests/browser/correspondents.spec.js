import { expect, test } from '@playwright/test';
import { syntheticDocumentPdf } from './fixtures/syntheticDocumentPdf.js';
import { documentTypeAreas } from '../../src/utils/documentTypeAreas.js';

const clubId = '30000000-0000-4000-8000-000000000001';
const utilityId = '30000000-0000-4000-8000-000000000002';

function collectApplicationErrors(page) {
  const errors = [];
  page.on('pageerror', error => {
    if (error.message === 'WebSocket closed without opened.' && error.stack?.includes('/@vite/client:')) return;
    errors.push(error.message);
  });
  return errors;
}

async function prepareWorkspace(page, { failUtilityOnce = false, themeMode = 'light', reorderDetailTags = false, includeUntyped = false, extraDocuments = [], showFilenameSuffix = true, correspondents, documentTypes = [], retentionRules = [], retentionEnabled = false, mutateDocumentTypes, mutateSettings, areas = documentTypeAreas.map((area, index) => ({ key: area.value, name: area.label, sort_order: index })), mutateAreas } = {}) {
  await page.addInitScript(() => localStorage.setItem('pm.dev.preferences.v1', JSON.stringify({ showOnboardingLauncher: false })));
  const user = { id: '20000000-0000-4000-8000-000000000001', username: 'review', is_admin: true, is_active: true };
  let loggedIn = false;
  const requests = [];
  const makeDocument = (index, extra = {}) => ({
    id: `10000000-0000-4000-8000-${String(index).padStart(12, '0')}`,
    display_name: `Beitragsbescheinigung ${index}`, original_filename: `Beitrag-${index}.pdf`,
    document_date: new Date(Date.UTC(2026, 8, index)).toISOString().slice(0, 10),
    document_type: 'Bescheinigung', correspondent_id: clubId, correspondent_name: 'Kieler Männer-Turnverein',
    tags: [], is_unread: false, is_favorite: false, is_deleted: false,
    status: 'ready', ocr_status: 'not_started', text_source: 'none', embedding_status: 'not_started',
    notes: '', files: [], jobs: [], flags: {}, page_count: 0,
    created_at: '2026-09-01T10:00:00Z', updated_at: '2026-09-01T10:00:00Z', ...extra,
  });
  const documents = Array.from({ length: 52 }, (_, index) => makeDocument(index + 1, { is_unread: index === 0 }));
  const utility = makeDocument(53, {
    display_name: 'Jahresabrechnung Strom', correspondent_id: utilityId, correspondent_name: 'Stadtwerke Leipzig',
    document_type: 'Rechnung', document_date: '2026-05-20',
    tags: ['Tanzschule', 'Jugend-Grundkurs', 'Zahlung'].map((name, index) => ({
      id: `40000000-0000-4000-8000-${String(index + 1).padStart(12, '0')}`, name,
    })),
  });
  documents.push(utility, makeDocument(54, { display_name: 'Garantiebeleg Kaffeemaschine', document_type: 'Beleg', correspondent_id: null, correspondent_name: null, document_date: null }));
  if (includeUntyped) documents.push(makeDocument(55, {
    display_name: 'Dokument ohne Typ', document_type: null, correspondent_id: utilityId,
    correspondent_name: 'Stadtwerke Leipzig', document_date: '2025-03-01',
  }));
  extraDocuments.forEach((doc, index) => documents.push(makeDocument(56 + index, doc)));
  const tokens = () => ({ user,
    access_token: `test.${Buffer.from(JSON.stringify({ exp: Math.floor(Date.now() / 1000) + 3600 })).toString('base64url')}.test`,
    token_type: 'bearer', expires_in: 3600,
  });
  await page.route('**/api/**', async route => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    if (!path.startsWith('/api/')) return route.continue();
    const params = url.searchParams;
    const json = body => route.fulfill({ json: body });
    if (path === '/api/auth/login') { loggedIn = true; return json(tokens()); }
    if (path === '/api/auth/me') return loggedIn ? json(user) : route.fulfill({ status: 401, json: {} });
    if (path === '/api/auth/refresh' || path === '/api/auth/renew') return loggedIn ? json(tokens()) : route.fulfill({ status: 401, json: {} });
    if (path === '/api/auth/file-token') return json({ token: 'file-token', expires_in: 300 });
    if (path === '/api/settings') {
      const settings = {
        ui: { start_view: 'all', drawer_remember_state: true, theme_mode: themeMode, correspondent_prefer_short_name: false, showFilenameSuffix },
        retention: { enabled: retentionEnabled, rules: retentionRules },
      };
      return request.method() === 'PATCH' && mutateSettings ? mutateSettings({ route, request, settings }) : json(settings);
    }
    if (path === '/api/documents') {
      requests.push(Object.fromEntries(params));
      let matches = documents.filter(doc => {
        if (params.get('correspondent_id') && doc.correspondent_id !== params.get('correspondent_id')) return false;
        if (params.get('without_correspondent') === 'true' && doc.correspondent_id) return false;
        if (params.get('document_type') && String(doc.document_type || '').trim().toLowerCase() !== params.get('document_type').trim().toLowerCase()) return false;
        if (params.get('without_document_type') === 'true' && String(doc.document_type || '').trim()) return false;
        const q = String(params.get('q') || '').toLocaleLowerCase('de-DE');
        const searchValue = params.get('search_scope') === 'correspondent' ? doc.correspondent_name || ''
          : params.get('search_scope') === 'title' ? doc.display_name
            : params.get('search_scope') === 'document_type' ? doc.document_type || ''
            : params.get('search_scope') === 'year' ? String(doc.document_date || '').slice(0, 4)
            : `${doc.display_name} ${doc.correspondent_name || ''}`;
        if (q && !searchValue.toLocaleLowerCase('de-DE').includes(q)) return false;
        return true;
      }).sort((a, b) => String(b.document_date || '').localeCompare(a.document_date || ''));
      if (failUtilityOnce && params.get('correspondent_id') === utilityId) {
        failUtilityOnce = false;
        return route.fulfill({ status: 503, json: { error: { message: 'Vorübergehend nicht verfügbar' } } });
      }
      const groups = [];
      if (params.get('include_correspondent_groups') === 'true') {
        for (const doc of matches) {
          let group = groups.find(entry => entry.correspondent_id === doc.correspondent_id);
          if (!group) {
            group = { correspondent_id: doc.correspondent_id, name: doc.correspondent_name, short_name: doc.correspondent_id === clubId ? 'KMTV' : null, kind: doc.correspondent_id ? 'organization' : null, count: 0 };
            groups.push(group);
          }
          group.count += 1;
        }
      }
      const offset = Number(params.get('offset') || 0);
      const limit = Number(params.get('limit') || 50);
      const typeGroups = [];
      if (params.get('include_document_type_groups') === 'true') {
        for (const doc of matches) {
          const name = String(doc.document_type || '').trim() || null;
          let group = typeGroups.find(entry => (entry.document_type || '').toLowerCase() === (name || '').toLowerCase());
          if (!group) { group = { document_type: name, count: 0 }; typeGroups.push(group); }
          group.count += 1;
        }
      }
      return json({ items: matches.slice(offset, offset + limit), total: params.get('include_total') === 'false' ? null : matches.length,
        offset, limit, correspondent_groups: params.get('include_correspondent_groups') === 'true' ? groups : null,
        document_type_groups: params.get('include_document_type_groups') === 'true' ? typeGroups : null });
    }
    const doc = documents.find(entry => path === `/api/documents/${entry.id}`);
    if (doc) return json(reorderDetailTags ? { ...doc, tags: [...doc.tags].reverse() } : doc);
    const viewed = documents.find(entry => path === `/api/documents/${entry.id}/mark-viewed`);
    if (viewed) { viewed.is_unread = false; return json({ ok: true }); }
    if (path === '/api/sidebar/counts') return json({ all_documents: 54, total_count: 54, all_count: 54 });
    if (path === '/api/correspondents') return json({ items: correspondents ?? [
      { id: clubId, name: 'Kieler Männer-Turnverein', short_name: 'KMTV' },
      { id: utilityId, name: 'Stadtwerke Leipzig' },
    ] });
    if (path.endsWith('/statuses')) return json({ items: [] });
    if (path.startsWith('/api/document-types/areas')) {
      if (request.method() !== 'GET' && mutateAreas) return mutateAreas({ route, request, path, areas, documentTypes });
      return json({ items: areas });
    }
    if (path.startsWith('/api/document-types') && request.method() !== 'GET' && mutateDocumentTypes) {
      return mutateDocumentTypes({ route, request, path, documents });
    }
    if (path === '/api/document-types') return json({ items: documentTypes });
    if (path.startsWith('/api/notes') || ['/api/tags', '/api/saved-searches', '/api/scanners'].includes(path)) return json([]);
    if (path.includes('/annotations')) return json([]);
    if (path.endsWith('/events')) return route.fulfill({ contentType: 'text/event-stream', body: ': connected\n\n' });
    return json({});
  });
  await page.goto('/login');
  await page.getByLabel('Benutzername oder E-Mail').fill('review');
  await page.getByLabel('Passwort', { exact: true }).fill('password');
  await page.getByRole('button', { name: 'Anmelden', exact: true }).click();
  // Die Anmeldung wartet, bis die Arbeitsfläche geladen ist; während des
  // Übergangs nimmt die Seite noch keine Klicks an.
  await expect(page).toHaveURL(/\/$/, { timeout: 15_000 });
  await expect(page.locator('html')).not.toHaveClass(/pm-auth-transition/);
  await page.getByRole('button', { name: 'Darstellung: Liste. Ändern', exact: true }).click();
  await expect(page.getByRole('menuitemradio', { name: 'Korrespondenten', exact: true })).toBeVisible();
  await expect(page.getByRole('menuitemradio', { name: 'Kalender', exact: true })).toHaveCount(0);
  await page.getByRole('menuitemradio', { name: 'Korrespondenten', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Suchfeld: Korrespondent', exact: true })).toBeVisible();
  await expect(page.locator('.doc-groups__group')).toHaveCount(3);
  return { requests, utility };
}

test('document types workspace groups the registry and opens a PDF and the matching document list', async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1440, height: 940 });
  const errors = collectApplicationErrors(page);
  const { requests, utility } = await prepareWorkspace(page, {
    showFilenameSuffix: false,
    documentTypes: [
      { id: 'receipt', name: 'Beleg', area: 'finance', usage_count: 1 },
      { id: 'invoice', name: 'Rechnung', area: 'finance', usage_count: 1 },
      { id: 'proof', name: 'Bescheinigung', area: null, usage_count: 52 },
      { id: 'policy', name: 'Police', area: 'insurance', usage_count: 0, is_active: false },
    ],
  });
  await page.route(`**/api/documents/${utility.id}/file?*`, route =>
    route.fulfill({ contentType: 'application/pdf', body: syntheticDocumentPdf() }));

  const entry = page.locator('.sidebar-item--document-types');
  await entry.click();
  const workspace = page.getByRole('region', { name: 'Dokumenttypen', exact: true });
  const emptyProfile = workspace.getByRole('status', { name: /^Kein Dokumenttyp ausgewählt/ });
  await expect(emptyProfile).toContainText('Kein Dokumenttyp ausgewählt');
  await expect(emptyProfile.locator('.pm-empty-state__profile-row')).toHaveCount(3);
  await emptyProfile.screenshot({ path: testInfo.outputPath('document-types-empty-profile.png'), animations: 'disabled' });
  const search = workspace.getByRole('textbox', { name: 'Dokumenttypen durchsuchen' });
  await search.fill('Unbekannter Suchbegriff');
  await expect(workspace.getByRole('status').filter({ hasText: 'Keine passenden Dokumenttypen' }))
    .toContainText('Passe die Suche oder die Filter an.');
  await search.clear();
  const finance = workspace.getByRole('region', { name: 'Finanzen', exact: true });
  await expect(finance.getByRole('button', { name: /Beleg/ })).toBeVisible();
  const certificates = workspace.getByRole('region', { name: 'Sonstiges' }).getByRole('button', { name: /Bescheinigung/ });
  await expect(certificates).toContainText('52');
  await expect(workspace.getByRole('region', { name: 'Versicherungen' })).toContainText('Police');

  await certificates.click();
  await expect(emptyProfile).toBeHidden();
  const documentRail = workspace.getByRole('list', { name: 'Dokumente vom Typ Bescheinigung' });
  await expect(documentRail.getByRole('listitem')).toHaveCount(12);
  await documentRail.evaluate(element => { element.scrollLeft = element.scrollWidth; });
  await expect(documentRail.getByRole('listitem')).toHaveCount(24);
  expect(requests.some(query => query.document_type === 'Bescheinigung' && query.offset === '12')).toBe(true);

  await search.fill('rechn');
  await expect(finance.locator('[data-type-id]')).toHaveCount(1);
  const invoice = finance.getByRole('button', { name: /Rechnung/ });
  await invoice.press('Enter');
  await expect(invoice).toHaveAttribute('aria-pressed', 'true');
  await expect(workspace.getByRole('heading', { name: 'Rechnung', exact: true })).toBeVisible();
  const tile = workspace.getByRole('button', { name: 'Jahresabrechnung Strom groß anzeigen' });
  await expect(tile).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath('document-types-profile.png') });
  await tile.click();
  const preview = workspace.getByRole('region', { name: 'Vorschau: Jahresabrechnung Strom' });
  await expect(preview.locator('.pdf-preview__page')).toHaveCount(2);
  await preview.getByRole('button', { name: 'Vorschau schließen' }).click();
  await expect(tile).toBeFocused();

  await workspace.getByRole('button', { name: 'Alle Dokumente anzeigen' }).click();
  await expect(workspace).toBeHidden();
  await expect(page.locator('.doc-groups__group')).toHaveCount(1);
  await expect(page.locator('.doc-groups__group')).toContainText('Stadtwerke Leipzig');
  expect(requests.some(query => query.document_type === 'Rechnung' && query.include_correspondent_groups === 'true')).toBe(true);

  await entry.click();
  await page.setViewportSize({ width: 430, height: 780 });
  await expect(workspace.getByRole('heading', { name: 'Rechnung', exact: true })).toBeVisible();
  await workspace.getByRole('button', { name: 'Dokumenttypen', exact: true }).click();
  await expect(invoice).toBeFocused();
  await expect(workspace.getByRole('heading', { name: 'Rechnung', exact: true })).toBeHidden();
  expect(await workspace.evaluate(element => element.getBoundingClientRect().right)).toBeLessThanOrEqual(430);
  await page.screenshot({ path: testInfo.outputPath('document-types-mobile.png') });
  expect(errors).toEqual([]);
});

test('switching document types keeps the profile stable while loading and discards superseded responses', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 940 });
  await prepareWorkspace(page, {
    documentTypes: [
      { id: 'invoice', name: 'Rechnung', area: 'finance', usage_count: 1 },
      { id: 'receipt', name: 'Beleg', area: 'finance', usage_count: 1 },
      { id: 'empty', name: 'Merkblatt', area: 'other', usage_count: 0 },
    ],
  });
  let releaseReceipt;
  const receiptGate = new Promise(resolve => { releaseReceipt = resolve; });
  let receiptRequested = false;
  let receiptFinished = false;
  let failInvoice = false;
  await page.route('**/api/documents?*', async route => {
    const type = new URL(route.request().url()).searchParams.get('document_type');
    if (type === 'Beleg') {
      receiptRequested = true;
      await receiptGate;
      await route.fallback();
      receiptFinished = true;
      return;
    }
    if (type === 'Rechnung' && failInvoice) return route.fulfill({ status: 503, json: {} });
    return route.fallback();
  });

  await page.locator('.sidebar-item--document-types').click();
  const workspace = page.locator('.panel-document-types');
  const profile = workspace.locator('.document-types__profile-view');
  const heading = profile.locator('h1');
  await workspace.locator('[data-type-id="invoice"]').click();
  await expect(heading).toHaveText('Rechnung');
  const properties = profile.locator('.type-properties').first();
  const propertiesTop = (await properties.boundingBox()).y;

  await workspace.locator('[data-type-id="receipt"]').click();
  await expect.poll(() => receiptRequested).toBe(true);
  await expect(profile).toHaveAttribute('aria-busy', 'true');
  await expect(heading).toHaveText('Rechnung');
  await expect(profile.getByText('Jahresabrechnung Strom', { exact: true })).toBeVisible();
  await expect(profile.locator('.cdg-doc--skeleton')).toHaveCount(0);
  expect((await properties.boundingBox()).y).toBe(propertiesTop);

  await workspace.locator('[data-type-id="empty"]').click();
  await expect(heading).toHaveText('Merkblatt');
  await expect(profile).toHaveAttribute('aria-busy', 'false');
  await expect(profile.getByText('Keine Dokumente zugeordnet', { exact: true })).toBeVisible();
  releaseReceipt();
  await expect.poll(() => receiptFinished).toBe(true);
  await expect(heading).toHaveText('Merkblatt');
  await expect(profile.locator('.cdg-doc')).toHaveCount(0);

  failInvoice = true;
  await workspace.locator('[data-type-id="invoice"]').click();
  await expect(heading).toHaveText('Rechnung');
  await expect(profile.getByRole('alert')).toContainText('Dokumente konnten nicht geladen werden.');
  failInvoice = false;
  await profile.getByRole('button', { name: 'Erneut versuchen', exact: true }).click();
  await expect(profile.getByRole('button', { name: /Jahresabrechnung Strom groß anzeigen/ })).toBeVisible();
});

test('unused document types open a dedicated card view with protected deletion and retry', async ({ page }, testInfo) => {
  const errors = collectApplicationErrors(page);
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const types = [
    { id: 'invoice', name: 'Rechnung', area: 'finance', usage_count: 0 },
    { id: 'receipt', name: 'Beleg', area: 'finance', usage_count: 0 },
    { id: 'memo', name: 'Merkblatt', area: 'finance', usage_count: 0 },
    { id: 'other', name: 'Sonstiges', area: 'other', usage_count: 0 },
  ];
  let failDelete = true;
  const deleted = [];
  await prepareWorkspace(page, {
    documentTypes: types,
    mutateDocumentTypes: ({ route, path }) => {
      const id = path.split('/').at(-1);
      deleted.push(id);
      if (failDelete) { failDelete = false; return route.fulfill({ status: 503, json: { error: { message: 'Vorübergehend nicht verfügbar.' } } }); }
      types.splice(types.findIndex(type => type.id === id), 1);
      return route.fulfill({ json: { ok: true } });
    },
  });
  await page.locator('.sidebar-item--document-types').click();
  const workspace = page.locator('.panel-document-types');
  const tile = workspace.getByRole('button', { name: 'Ungenutzte Dokumenttypen', exact: true });
  await expect(tile.locator('.corr-inbox__count')).toHaveText('2');
  const finance = workspace.getByRole('region', { name: 'Finanzen', exact: true });
  expect((await tile.boundingBox()).y).toBeLessThan((await finance.boundingBox()).y);
  await tile.press('Enter');
  await expect(tile).toHaveAttribute('aria-pressed', 'true');
  await expect(workspace.locator('[data-type-id="invoice"]')).toBeVisible();
  await expect(workspace.locator('[data-type-id="receipt"]')).toBeVisible();
  const overview = workspace.getByRole('region', { name: 'Ungenutzte Dokumenttypen', exact: true });
  const heading = overview.getByRole('heading', { name: 'Ungenutzte Dokumenttypen', exact: true });
  await expect(heading).toBeFocused();
  const cards = overview.getByRole('list', { name: 'Dokumenttypen ohne Dokumente', exact: true });
  await expect(cards.getByRole('listitem')).toHaveCount(2);
  await expect(overview.getByRole('button', { name: 'Sonstiges löschen' })).toBeDisabled();
  const memo = cards.getByRole('listitem', { name: 'Merkblatt', exact: true });
  await expect(memo).toContainText('Finanzen');
  await page.screenshot({ path: testInfo.outputPath('unused-document-types.png'), animations: 'disabled' });
  await memo.getByRole('button', { name: 'Merkblatt öffnen', exact: true }).click();
  await expect(overview).toHaveCount(0);
  await expect(workspace.getByRole('heading', { name: 'Merkblatt', exact: true })).toBeVisible();
  await tile.press('Space');
  expect(errors).toEqual([]);
  await expect(heading).toBeVisible();
  await memo.getByRole('button', { name: 'Merkblatt löschen', exact: true }).click();
  const deletion = page.getByRole('dialog', { name: 'Dokumenttyp löschen?', exact: true });
  await deletion.getByRole('button', { name: 'Löschen', exact: true }).click();
  await expect(deletion.getByRole('alert')).toHaveText('Vorübergehend nicht verfügbar.');
  await expect(memo).toBeVisible();
  await deletion.getByRole('button', { name: 'Löschen', exact: true }).click();
  await expect(deletion).toBeHidden();
  await expect(memo).toHaveCount(0);
  await expect(tile.locator('.corr-inbox__count')).toHaveText('1');
  expect(deleted).toEqual(['memo', 'memo']);
  await page.getByRole('button', { name: 'Seitenleiste einklappen', exact: true }).click();
  await page.setViewportSize({ width: 390, height: 844 });
  await expect.poll(() => overview.evaluate(element => element.scrollWidth <= element.clientWidth + 1)).toBe(true);
  await page.screenshot({ path: testInfo.outputPath('unused-document-types-mobile.png'), animations: 'disabled' });
  await overview.getByRole('button', { name: 'Dokumenttypen', exact: true }).click();
  await expect(tile).toBeFocused();
  await expect(tile).toHaveAttribute('aria-pressed', 'false');
  await expect(workspace.locator('[data-type-id="invoice"]')).toBeVisible();
  expect(errors).toEqual([]);
});

test('unused types support bulk deletion and retry only the remaining selection', async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const errors = collectApplicationErrors(page);
  const types = [
    { id: 'invoice', name: 'Rechnung', area: 'finance', usage_count: 1 },
    { id: 'a', name: 'Absage', area: 'other', usage_count: 0 },
    { id: 'b', name: 'Antrag', area: 'government_tax', usage_count: 0 },
    { id: 'c', name: 'Rezept', area: 'health', usage_count: 0 },
    { id: 'other', name: 'Sonstiges', area: 'other', usage_count: 0 },
  ];
  const deleted = [];
  let failSecond = true;
  await prepareWorkspace(page, {
    documentTypes: types,
    mutateDocumentTypes: ({ route, path }) => {
      const id = path.split('/').at(-1);
      deleted.push(id);
      if (id === 'b' && failSecond) { failSecond = false; return route.fulfill({ status: 503, json: { error: { message: 'Vorübergehend nicht verfügbar.' } } }); }
      types.splice(types.findIndex(type => type.id === id), 1);
      return route.fulfill({ json: { ok: true } });
    },
  });
  await page.locator('.sidebar-item--document-types').click();
  const workspace = page.locator('.panel-document-types');
  const tile = workspace.getByRole('button', { name: 'Ungenutzte Dokumenttypen', exact: true });
  await expect(tile.locator('.corr-inbox__count')).toHaveText('4');
  await tile.click();
  const overview = workspace.getByRole('region', { name: 'Ungenutzte Dokumenttypen', exact: true });
  await overview.getByRole('button', { name: 'Auswählen', exact: true }).click();
  await expect(overview.getByRole('checkbox')).toHaveCount(4);
  await expect(overview.getByRole('checkbox', { name: 'Sonstiges auswählen', exact: true })).toBeDisabled();
  await expect(overview.getByRole('checkbox', { checked: true })).toHaveCount(0);
  await overview.getByRole('checkbox', { name: 'Absage auswählen', exact: true }).check();
  await overview.getByRole('checkbox', { name: 'Absage auswählen', exact: true }).uncheck();
  await overview.getByRole('button', { name: 'Alle auswählen', exact: true }).click();
  await expect(overview.getByRole('checkbox', { checked: true })).toHaveCount(3);
  const batch = overview.getByRole('toolbar', { name: 'Batch-Aktionen' });
  await expect(batch).toContainText('3 Dokumenttypen ausgewählt');
  await page.screenshot({ path: testInfo.outputPath('unused-types-selection.png'), animations: 'disabled' });
  await page.getByRole('button', { name: 'Seitenleiste einklappen', exact: true }).click();
  await page.setViewportSize({ width: 390, height: 844 });
  await expect.poll(() => overview.evaluate(element => element.scrollWidth <= element.clientWidth + 1)).toBe(true);
  await page.screenshot({ path: testInfo.outputPath('unused-types-selection-mobile.png'), animations: 'disabled' });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await batch.getByRole('button', { name: 'Löschen', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: 'Dokumenttypen löschen?', exact: true });
  const names = dialog.getByRole('list', { name: 'Zu löschende Dokumenttypen' });
  await expect(names.getByRole('listitem')).toHaveCount(3);
  await expect(names).not.toContainText('Sonstiges');
  await dialog.getByRole('button', { name: 'Abbrechen', exact: true }).click();
  expect(deleted).toEqual([]);
  await batch.getByRole('button', { name: 'Löschen', exact: true }).click();
  await dialog.getByRole('button', { name: 'Löschen', exact: true }).click();
  await expect(dialog.getByRole('alert')).toContainText('1 gelöscht. Vorübergehend nicht verfügbar.');
  await expect(names.getByRole('listitem')).toHaveCount(2);
  await expect(names).not.toContainText('Absage');
  expect(deleted).toEqual(['a', 'b']);
  await dialog.getByRole('button', { name: 'Löschen', exact: true }).click();
  await expect(dialog).toBeHidden();
  expect(deleted).toEqual(['a', 'b', 'b', 'c']);
  await expect(tile.locator('.corr-inbox__count')).toHaveText('1');
  await expect(overview.getByRole('listitem', { name: 'Sonstiges', exact: true })).toBeVisible();
  await expect(overview.getByRole('button', { name: 'Auswählen', exact: true })).toBeDisabled();
  expect(errors).toEqual([]);
});

test('document type area headings collapse independently and search reveals matching types', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await prepareWorkspace(page, { documentTypes: [
    { id: 'invoice', name: 'Rechnung', area: 'finance', usage_count: 1 },
    { id: 'receipt', name: 'Beleg', area: 'finance', usage_count: 1 },
    { id: 'policy', name: 'Police', area: 'insurance', usage_count: 0 },
  ] });
  await page.locator('.sidebar-item--document-types').click();
  const workspace = page.locator('.panel-document-types');
  const finance = workspace.getByRole('region', { name: 'Finanzen', exact: true });
  const insurance = workspace.getByRole('region', { name: 'Versicherungen', exact: true });
  const toggle = finance.getByRole('button', { name: 'Finanzen', exact: true });
  const invoice = workspace.locator('[data-type-id="invoice"]');
  await toggle.press('Enter');
  await expect(toggle).toHaveAttribute('aria-expanded', 'false');
  await expect(invoice).toBeHidden();
  await expect(workspace.locator('[data-type-id="policy"]')).toBeVisible();
  await toggle.press('Space');
  await expect(invoice).toBeVisible();
  await invoice.click();
  await toggle.click();
  await insurance.getByRole('button', { name: 'Versicherungen', exact: true }).click();
  await expect(workspace.getByRole('heading', { name: 'Rechnung', exact: true })).toBeVisible();
  const search = workspace.getByRole('textbox', { name: 'Dokumenttypen durchsuchen' });
  await search.fill('Rechnung');
  await expect(invoice).toBeVisible();
  await expect(toggle).toHaveAttribute('aria-expanded', 'true');
  await search.clear();
  await expect(insurance.getByRole('button', { name: 'Versicherungen', exact: true })).toHaveAttribute('aria-expanded', 'false');
  await expect(workspace.locator('[data-type-id="policy"]')).toBeHidden();
});

test('Sonstiges cannot be deleted individually or in a mixed selection', async ({ page }) => {
  const types = [
    { id: 'other', name: 'Sonstiges', area: 'other', usage_count: 0 },
    { id: 'memo', name: 'Merkblatt', area: 'other', usage_count: 0 },
  ];
  const deleted = [];
  await prepareWorkspace(page, {
    documentTypes: types,
    mutateDocumentTypes: ({ route, path }) => {
      const id = path.split('/').at(-1);
      deleted.push(id);
      types.splice(types.findIndex(type => type.id === id), 1);
      return route.fulfill({ json: { ok: true } });
    },
  });
  await page.locator('.sidebar-item--document-types').click();
  const workspace = page.locator('.panel-document-types');
  const protectedRow = workspace.locator('[data-type-id="other"]');
  await protectedRow.click();
  const profileDelete = workspace.locator('.document-types__profile-header').getByRole('button', { name: 'Löschen', exact: true });
  await expect(profileDelete).toBeDisabled();
  await expect(profileDelete).toHaveAttribute('title', 'Der Dokumenttyp „Sonstiges“ kann nicht gelöscht werden.');
  await workspace.getByRole('button', { name: 'Auswählen', exact: true }).click();
  await workspace.getByRole('button', { name: 'Alle auswählen', exact: true }).click();
  const batch = workspace.getByRole('toolbar', { name: 'Batch-Aktionen' });
  await expect(batch.getByRole('button', { name: 'Löschen', exact: true })).toBeDisabled();
  expect(deleted).toEqual([]);
  await protectedRow.click();
  await batch.getByRole('button', { name: 'Löschen', exact: true }).click();
  const confirmation = page.getByRole('dialog').filter({ has: page.getByRole('heading', { name: 'Dokumenttyp löschen?', exact: true }) });
  await confirmation.getByRole('button', { name: 'Dokumenttyp löschen', exact: true }).click();
  await expect(confirmation).toBeHidden();
  expect(deleted).toEqual(['memo']);
  await expect(protectedRow).toBeVisible();
  await expect(profileDelete).toBeDisabled();
});

test('document type areas are managed in settings and assigned from the profile', async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const errors = collectApplicationErrors(page);
  const types = [{ id: 'invoice', name: 'Rechnung', area: 'finance', usage_count: 1 }];
  const areas = [
    { key: 'finance', name: 'Finanzen', sort_order: 0 },
    { key: 'health', name: 'Gesundheit', sort_order: 1 },
    { key: 'other', name: 'Sonstiges', sort_order: 2 },
  ];
  const mutations = [];
  let failCreate = true;
  let failDelete = true;
  await prepareWorkspace(page, {
    documentTypes: types, areas,
    mutateDocumentTypes: ({ route, request }) => {
      Object.assign(types[0], request.postDataJSON());
      return route.fulfill({ json: types[0] });
    },
    mutateAreas: ({ route, request, path }) => {
      const payload = request.postDataJSON();
      mutations.push({ path, ...payload });
      if (path === '/api/document-types/areas') {
        if (failCreate) { failCreate = false; return route.fulfill({ status: 503, json: { error: { message: 'Vorübergehend nicht verfügbar.' } } }); }
        const area = { key: 'area_home', name: payload.name, sort_order: 3 };
        areas.push(area);
        return route.fulfill({ status: 201, json: area });
      }
      const key = path.split('/')[4];
      if (path.endsWith('/delete')) {
        if (key === 'finance' && failDelete) { failDelete = false; return route.fulfill({ status: 503, json: { error: { message: 'Vorübergehend nicht verfügbar.' } } }); }
        types.filter(type => type.area === key).forEach(type => { type.area = payload.replacement_key; });
        areas.splice(areas.findIndex(area => area.key === key), 1);
        return route.fulfill({ json: { ok: true } });
      }
      const area = areas.find(area => area.key === key);
      Object.assign(area, payload);
      return route.fulfill({ json: area });
    },
  });
  await page.locator('.sidebar-item--document-types').click();
  const workspace = page.locator('.panel-document-types');
  await workspace.locator('[data-type-id="invoice"]').click();
  await workspace.getByRole('button', { name: 'Bereich ändern: Finanzen', exact: true }).click();
  const areaMenu = page.getByRole('menu', { name: 'Bereich auswählen' });
  await expect(areaMenu.getByText('Ohne Bereich', { exact: true })).toHaveCount(0);
  await areaMenu.screenshot({ path: testInfo.outputPath('document-type-area-menu.png'), animations: 'disabled' });
  await areaMenu.getByRole('menuitem', { name: 'Bereiche verwalten' }).click();
  const settings = page.getByRole('dialog').filter({ has: page.getByRole('heading', { name: 'Einstellungen', exact: true }) });
  await expect(settings.getByRole('tab', { name: 'Dokumenttypen', exact: true })).toHaveAttribute('aria-selected', 'true');
  await expect(settings.getByRole('button', { name: 'Zu den Dokumenttypen' })).toHaveCount(0);
  await settings.getByRole('button', { name: 'Bereich hinzufügen', exact: true }).click();
  const create = page.getByRole('dialog').filter({ has: page.getByRole('heading', { name: 'Bereich hinzufügen', exact: true }) });
  const name = create.getByRole('textbox', { name: 'Bereichsname' });
  await name.fill('finanzen');
  await create.getByRole('button', { name: 'Hinzufügen', exact: true }).click();
  await expect(create.getByRole('alert')).toContainText('existiert bereits');
  expect(mutations).toHaveLength(0);
  await name.fill('Haus & Garten');
  await create.getByRole('button', { name: 'Hinzufügen', exact: true }).click();
  await expect(create.getByRole('alert')).toContainText('Vorübergehend nicht verfügbar.');
  await expect(name).toHaveValue('Haus & Garten');
  await create.getByRole('button', { name: 'Hinzufügen', exact: true }).click();
  await expect(create).toBeHidden();
  await settings.getByRole('button', { name: 'Finanzen umbenennen', exact: true }).click();
  const rename = page.getByRole('dialog').filter({ has: page.getByRole('heading', { name: 'Bereich umbenennen', exact: true }) });
  await rename.getByRole('textbox', { name: 'Bereichsname' }).fill('Geld');
  await rename.getByRole('button', { name: 'Speichern', exact: true }).click();
  await expect(rename).toBeHidden();
  expect(types[0].area).toBe('finance');
  await page.screenshot({ path: testInfo.outputPath('document-type-area-settings.png'), animations: 'disabled' });

  await settings.getByRole('button', { name: 'Geld löschen', exact: true }).click();
  const deletion = page.getByRole('dialog').filter({ has: page.getByRole('heading', { name: 'Bereich löschen?', exact: true }) });
  const confirmDelete = deletion.getByRole('button', { name: 'Bereich löschen', exact: true });
  await expect(confirmDelete).toBeDisabled();
  await deletion.screenshot({ path: testInfo.outputPath('document-type-area-delete.png'), animations: 'disabled' });
  await deletion.getByRole('combobox', { name: 'Dokumenttypen verschieben nach' }).press('Enter');
  await page.getByRole('option', { name: 'Haus & Garten', exact: true }).click();
  await confirmDelete.click();
  await expect(deletion.getByRole('alert')).toContainText('Vorübergehend nicht verfügbar.');
  await expect(deletion.getByText('Haus & Garten', { exact: true })).toBeVisible();
  await confirmDelete.click();
  await expect(deletion).toBeHidden();
  expect(types[0].area).toBe('area_home');
  await expect(settings.getByRole('button', { name: 'Geld löschen', exact: true })).toHaveCount(0);
  await settings.getByRole('button', { name: 'Gesundheit löschen', exact: true }).click();
  await expect(deletion.getByRole('combobox')).toHaveCount(0);
  await confirmDelete.click();
  await expect(deletion).toBeHidden();
  await page.setViewportSize({ width: 390, height: 844 });
  const areaList = settings.getByRole('list', { name: 'Bereiche verwalten' });
  expect(await areaList.evaluate(element => element.scrollWidth <= element.clientWidth + 1)).toBe(true);
  await page.screenshot({ path: testInfo.outputPath('document-type-area-settings-mobile.png'), animations: 'disabled' });
  await settings.getByRole('button', { name: 'Dialog schließen' }).click();
  await page.setViewportSize({ width: 1440, height: 1000 });
  await workspace.getByRole('button', { name: 'Bereich ändern: Haus & Garten', exact: true }).click();
  await expect(areaMenu.getByRole('menuitemradio', { name: 'Haus & Garten' })).toHaveAttribute('aria-checked', 'true');
  await expect(areaMenu.getByRole('menuitemradio')).toHaveCount(2);
  await areaMenu.getByRole('menuitemradio', { name: 'Sonstiges', exact: true }).click();
  await expect.poll(() => types[0].area).toBe('other');
  await page.reload();
  await page.locator('.sidebar-item--document-types').click();
  await workspace.locator('[data-type-id="invoice"]').click();
  await workspace.getByRole('button', { name: 'Bereich ändern: Sonstiges', exact: true }).click();
  await expect(areaMenu.getByRole('menuitemradio', { name: 'Haus & Garten', exact: true })).toBeVisible();
  await expect(areaMenu.getByRole('menuitemradio', { name: 'Finanzen', exact: true })).toHaveCount(0);
  expect(errors).toEqual([]);
});

test('document type editing opens from document details and retries drafts by ID', async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1440, height: 950 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.addInitScript(() => localStorage.setItem('pm.settings.activeCategory', 'categories'));
  const documentTypes = [
    { id: 'invoice', name: 'Rechnung', area: 'finance', naming_template: null, prompt_hint: 'Rechnungsnummer vorhanden', usage_count: 1 },
    { id: 'receipt', name: 'Beleg', area: 'finance', naming_template: null, usage_count: 1 },
  ];
  const patches = [];
  let failInvoice = false;
  const { requests, utility } = await prepareWorkspace(page, {
    themeMode: 'dark',
    documentTypes,
    retentionRules: [{ document_type: 'RECHNUNG', paper_original: 'scan_sufficient', period_years: 10, basis: 'Hinterlegte Hausregel' }],
    mutateDocumentTypes: async ({ route, request, path, documents }) => {
      const id = path.split('/').at(-1);
      const payload = request.postDataJSON();
      patches.push({ id, ...payload });
      if (id === 'invoice' && failInvoice) return route.fulfill({ status: 409, json: { error: { message: 'Name bereits vergeben' } } });
      const target = documentTypes.find(type => type.id === id);
      const previousName = target.name;
      Object.assign(target, payload);
      documents.filter(doc => doc.document_type === previousName).forEach(doc => { doc.document_type = target.name; });
      return route.fulfill({ json: { ...target, usage_count: null } });
    },
  });
  await page.route(`**/api/documents/${utility.id}/file?*`, route =>
    route.fulfill({ contentType: 'application/pdf', body: syntheticDocumentPdf() }));
  const errors = collectApplicationErrors(page);
  await page.getByRole('button', { name: 'Einstellungen', exact: true }).click();
  const settings = page.getByRole('dialog').filter({ has: page.getByRole('heading', { name: 'Einstellungen', exact: true }) });
  await expect(settings.getByRole('tab', { name: 'Dokumenttypen', exact: true })).toHaveAttribute('aria-selected', 'true');
  await expect(settings.getByRole('button', { name: 'Zu den Dokumenttypen' })).toHaveCount(0);
  await settings.getByRole('button', { name: 'Dialog schließen' }).click();
  await expect(settings).toBeHidden();
  await page.locator('.sidebar-item--document-types').click();

  const workspace = page.locator('.panel-document-types');
  const row = name => workspace.getByRole('button', { name: new RegExp('^' + name) });
  const properties = workspace.getByRole('region', { name: 'Dateiname', exact: true });
  await row('Rechnung').click();
  const recognition = workspace.getByRole('region', { name: 'KI-Erkennung' });
  const hint = recognition.getByRole('textbox', { name: 'Erkennungshinweis' });
  const retention = workspace.getByRole('region', { name: 'Aufbewahrung', exact: true });
  await expect(recognition.getByRole('button', { name: 'Rechnungsnummer vorhanden', exact: true })).toBeVisible();
  await expect(retention).toContainText('Scan reicht');
  await expect(retention).toContainText('10 Jahre');
  await expect(retention).toContainText('Hinterlegte Hausregel');
  await expect(retention).toContainText('KI-Aufbewahrungsbewertung ist deaktiviert');
  await retention.getByRole('button', { name: 'Aufbewahrungseinstellungen' }).click();
  await expect(settings.getByRole('tab', { name: 'Aufbewahrung', exact: true })).toHaveAttribute('aria-selected', 'true');
  await settings.getByRole('button', { name: 'Dialog schließen' }).click();
  await expect(settings).toBeHidden();
  await recognition.getByRole('button', { name: 'Rechnungsnummer vorhanden', exact: true }).click();
  await hint.fill('Rechnungsnummer,\n Gesamtbetrag und Zahlungsziel');
  await hint.press('Control+Enter');
  await expect(recognition.getByRole('button', { name: 'Rechnungsnummer, Gesamtbetrag und Zahlungsziel', exact: true })).toBeVisible();
  failInvoice = true;
  const templateOptions = properties.getByRole('button', { name: 'Optionen für den Dateinamen' });
  await templateOptions.click();
  await page.getByText('Als Text bearbeiten', { exact: true }).click();
  const template = properties.getByRole('textbox', { name: 'Dateinamen-Vorlage', exact: true });
  await template.fill('{betreff} {datum:yyyy} {unbekannt}');
  await expect(properties.getByText('Rechnung 2024', { exact: false })).toBeVisible();
  await expect(properties.getByRole('status').filter({ hasText: 'keine Beispieldaten' })).toContainText('unbekannt');
  await row('Beleg').click();
  await expect.poll(() => patches.some(patch => patch.id === 'invoice' && patch.naming_template?.includes('{unbekannt}'))).toBe(true);
  await expect(workspace.getByRole('heading', { name: 'Beleg', exact: true })).toBeVisible();
  await expect(recognition.getByRole('button', { name: 'Erkennungshinweis hinzufügen', exact: true })).toBeVisible();
  await expect(retention).toContainText('Keine Regel hinterlegt');
  await expect(properties.getByText('Keine Vorlage gesetzt.')).toHaveCount(0);
  await expect(workspace.locator('[data-type-id="invoice"]')).toContainText('Rechnung');

  await row('Rechnung').click();
  await expect(template).toHaveValue('{betreff} {datum:yyyy} {unbekannt}');
  await expect(recognition.getByRole('button', { name: 'Rechnungsnummer, Gesamtbetrag und Zahlungsziel', exact: true })).toBeVisible();
  await expect(properties.getByRole('status').filter({ hasText: 'Dein Entwurf bleibt erhalten' })).toBeVisible();
  failInvoice = false;
  await properties.getByRole('button', { name: 'Erneut speichern' }).click();
  await expect.poll(() => documentTypes[0].naming_template).toBe('{betreff} {datum:yyyy} {unbekannt}');
  await expect(properties.locator('.record-save-status')).toHaveCount(0);
  await workspace.getByRole('heading', { name: 'Rechnung', exact: true }).getByRole('button').click();
  const rename = workspace.getByRole('textbox', { name: 'Name des Dokumenttyps' });
  await rename.fill('Zahlungsbeleg');
  await rename.press('Enter');
  await expect(workspace.getByRole('heading', { name: 'Zahlungsbeleg', exact: true })).toBeVisible();
  await expect(retention.getByText('Für „Rechnung“ gibt es eine globale Aufbewahrungsregel.', { exact: false })).toBeVisible();
  await expect.poll(() => requests.some(query => query.document_type === 'Zahlungsbeleg')).toBe(true);

  const profileHeader = workspace.locator('.document-types__profile-header');
  await expect(properties.getByRole('combobox', { name: 'Bereich', exact: true })).toHaveCount(0);
  await profileHeader.getByRole('button', { name: 'Bereich ändern: Finanzen', exact: true }).press('Enter');
  const areaMenu = page.getByRole('menu', { name: 'Bereich auswählen', exact: true });
  await expect(areaMenu.getByRole('menuitemradio', { name: 'Finanzen', exact: true })).toHaveAttribute('aria-checked', 'true');
  await expect(areaMenu.getByRole('menuitemradio', { name: 'Ohne Bereich', exact: true })).toHaveCount(0);
  await areaMenu.getByRole('menuitemradio', { name: 'Sonstiges', exact: true }).click();
  await expect.poll(() => documentTypes[0].area).toBe('other');
  const areaButton = profileHeader.getByRole('button', { name: 'Bereich ändern: Sonstiges', exact: true });
  await expect(areaButton).toBeVisible();
  await areaButton.press('Enter');
  await areaMenu.getByRole('menuitemradio', { name: 'Versicherungen', exact: true }).press('Enter');
  await expect(workspace.getByRole('region', { name: 'Versicherungen', exact: true })).toContainText('Zahlungsbeleg');
  await expect.poll(() => documentTypes[0].area).toBe('insurance');
  await expect(profileHeader.getByRole('button', { name: 'Bereich ändern: Versicherungen', exact: true })).toBeFocused();
  await expect(properties.locator('.record-save-status')).toHaveCount(0);
  expect(documentTypes[0]).toMatchObject({
    name: 'Zahlungsbeleg',
    area: 'insurance',
    naming_template: '{betreff} {datum:yyyy} {unbekannt}',
    prompt_hint: 'Rechnungsnummer, Gesamtbetrag und Zahlungsziel',
  });
  await page.screenshot({ path: testInfo.outputPath('document-type-edit-dark.png'), animations: 'disabled' });

  await template.fill('{korrespondent}');
  await workspace.getByRole('button', { name: 'Alle Dokumente anzeigen' }).click();
  await expect.poll(() => documentTypes[0].naming_template).toBe('{korrespondent}');
  const group = page.locator('.doc-groups__group');
  await group.getByRole('button', { name: /Stadtwerke Leipzig/ }).first().click();
  await group.getByRole('button', { name: /Jahresabrechnung Strom/ }).click();
  await expect(page.locator('.pdf-preview__page')).toHaveCount(2);
  await page.getByRole('button', { name: 'Dokumentdetails öffnen', exact: true }).click();
  const manage = page.getByRole('button', { name: 'Dokumenttypen verwalten' });
  await manage.click();
  await expect(workspace.getByRole('heading', { name: 'Zahlungsbeleg', exact: true })).toBeVisible();
  await templateOptions.click();
  await page.getByText('Als Text bearbeiten', { exact: true }).click();
  await expect(template).toHaveValue('{korrespondent}');
  await recognition.getByRole('button', { name: 'Rechnungsnummer, Gesamtbetrag und Zahlungsziel', exact: true }).click();
  await hint.clear();
  await hint.press('Control+Enter');
  await expect.poll(() => documentTypes[0].prompt_hint).toBeNull();
  expect(errors).toEqual([]);
});

test('recognition hints open like notes, cancel edits and keep saves attached to their document type', async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1440, height: 950 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const types = [
    { id: 'invoice', name: 'Rechnung', area: 'finance', prompt_hint: null, usage_count: 1 },
    { id: 'receipt', name: 'Beleg', area: 'finance', prompt_hint: 'Hinweis für Belege', usage_count: 1 },
  ];
  const patches = [];
  let failSave = true;
  let releaseSave;
  const pendingSave = new Promise(resolve => { releaseSave = resolve; });
  let waitingForSave = false;
  await prepareWorkspace(page, {
    documentTypes: types,
    mutateDocumentTypes: async ({ route, request, path }) => {
      const id = path.split('/').at(-1);
      const patch = request.postDataJSON();
      patches.push({ id, ...patch });
      if (failSave) {
        failSave = false;
        return route.fulfill({ status: 503, json: { error: { message: 'Vorübergehend nicht verfügbar.' } } });
      }
      if (patch.prompt_hint === 'Hinweis nur Rechnung') {
        waitingForSave = true;
        await pendingSave;
      }
      const target = types.find(type => type.id === id);
      Object.assign(target, patch);
      return route.fulfill({ json: target });
    },
  });
  await page.locator('.sidebar-item--document-types').click();
  const workspace = page.locator('.panel-document-types');
  await workspace.locator('[data-type-id="invoice"]').click();
  const recognition = workspace.getByRole('region', { name: 'KI-Erkennung', exact: true });
  const add = recognition.getByRole('button', { name: 'Erkennungshinweis hinzufügen', exact: true });
  const input = recognition.getByRole('textbox', { name: 'Erkennungshinweis', exact: true });
  await expect(add).toHaveCSS('border-top-style', 'dashed');
  await add.click();
  await expect(input).toBeFocused();
  await expect(input).toHaveCSS('border-top-style', 'solid');
  await input.fill('Abgebrochener Entwurf');
  await input.press('Escape');
  await expect(add).toBeFocused();
  expect(patches).toEqual([]);

  await add.click();
  await input.fill('Rechnungsnummer vorhanden');
  await recognition.getByRole('heading', { name: 'KI-Erkennung' }).click();
  await expect(input).not.toHaveAttribute('readonly', '');
  await expect(input).toHaveValue('Rechnungsnummer vorhanden');
  await expect.poll(() => patches.length).toBe(1);
  await input.press('Control+Enter');
  const saved = recognition.getByRole('button', { name: 'Rechnungsnummer vorhanden', exact: true });
  await expect(saved).toBeFocused();
  await expect(saved).toHaveCSS('border-top-style', 'solid');
  await saved.click();
  await input.fill('Diesen Entwurf verwerfen');
  await input.press('Escape');
  await expect(saved).toBeFocused();
  expect(patches).toHaveLength(2);

  await saved.click();
  await input.clear();
  await input.press('Meta+Enter');
  await expect(add).toBeFocused();
  expect(types[0].prompt_hint).toBeNull();
  await page.screenshot({ path: testInfo.outputPath('document-type-recognition-placeholder.png'), animations: 'disabled' });

  await add.click();
  await input.fill('Hinweis nur Rechnung');
  await workspace.locator('[data-type-id="receipt"]').click();
  await expect.poll(() => waitingForSave).toBe(true);
  await expect(workspace.getByRole('heading', { name: 'Beleg', exact: true })).toBeVisible();
  const receiptHint = recognition.getByRole('button', { name: 'Hinweis für Belege', exact: true });
  await expect(receiptHint).toBeVisible();
  releaseSave();
  await expect.poll(() => types[0].prompt_hint).toBe('Hinweis nur Rechnung');
  await expect(receiptHint).toBeVisible();
  await workspace.locator('[data-type-id="invoice"]').click();
  await expect(recognition.getByRole('button', { name: 'Hinweis nur Rechnung', exact: true })).toBeVisible();
});

test('document type profile previews filenames and manages its retention rule in place', async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const typeName = 'Nebenkostenabrechnung';
  const otherRule = { document_type: 'Beleg', paper_original: 'unclear', period_years: null, basis: '' };
  const retentionRules = [otherRule];
  const patches = [];
  await prepareWorkspace(page, {
    documentTypes: [{ id: 'utilities', name: typeName, area: 'finance', naming_template: '{betreff} {jahr}', usage_count: 0 }],
    retentionRules,
    retentionEnabled: true,
    mutateSettings: async ({ route, request, settings }) => {
      const patch = request.postDataJSON();
      patches.push(patch);
      if (patches.length === 1 || patches.length === 4) return route.fulfill({ status: 503, json: { error: { message: 'Vorübergehend nicht verfügbar.' } } });
      retentionRules.splice(0, retentionRules.length, ...patch.retention.rules);
      return route.fulfill({ json: settings });
    },
  });
  await page.locator('.sidebar-item--document-types').click();
  const workspace = page.locator('.panel-document-types');
  await workspace.locator('[data-type-id="utilities"]').click();
  const properties = workspace.getByRole('region', { name: 'Dateiname', exact: true });
  const retention = workspace.getByRole('region', { name: 'Aufbewahrung', exact: true });
  const recognition = workspace.getByRole('region', { name: 'KI-Erkennung', exact: true });
  await expect(properties.getByText('Nebenkostenabrechnung 2024', { exact: true })).toBeVisible();
  await expect(retention.getByText('Keine Regel hinterlegt', { exact: true })).toBeVisible();
  expect((await properties.boundingBox()).y).toBeLessThan((await retention.boundingBox()).y);
  expect((await retention.boundingBox()).y).toBeLessThan((await recognition.boundingBox()).y);
  await page.screenshot({ path: testInfo.outputPath('document-type-profile-rows.png'), animations: 'disabled' });

  await retention.getByRole('button', { name: 'Regel hinterlegen' }).click();
  const createRule = page.getByRole('dialog', { name: 'Regel hinterlegen' });
  await expect(createRule).toContainText(typeName);
  await createRule.getByRole('combobox', { name: 'Papieroriginal' }).press('Enter');
  await page.getByRole('option', { name: 'Scan reicht', exact: true }).click();
  await createRule.getByRole('combobox', { name: 'Frist' }).press('Enter');
  await page.getByRole('option', { name: '3 Jahre', exact: true }).click();
  const basis = createRule.getByRole('textbox', { name: 'Grundlage' });
  await basis.fill('Interne Vorgabe');
  await createRule.getByRole('button', { name: 'Übernehmen' }).click();
  await expect(createRule.getByRole('alert')).toHaveText('Vorübergehend nicht verfügbar.');
  await expect(basis).toHaveValue('Interne Vorgabe');
  await createRule.getByRole('button', { name: 'Übernehmen' }).click();
  await expect(createRule).toBeHidden();
  await expect(retention).toContainText('Scan reicht');
  await expect(retention).toContainText('3 Jahre');
  await expect(retention).toContainText('Interne Vorgabe');
  expect(patches[1].retention.rules).toEqual([otherRule, {
    document_type: typeName, paper_original: 'scan_sufficient', period_years: 3, basis: 'Interne Vorgabe',
  }]);

  await retention.getByRole('button', { name: 'Regel bearbeiten' }).click();
  const editRule = page.getByRole('dialog', { name: 'Regel bearbeiten' });
  await expect(editRule.getByRole('textbox', { name: 'Grundlage' })).toHaveValue('Interne Vorgabe');
  await editRule.getByRole('textbox', { name: 'Grundlage' }).fill('Aktualisierte Vorgabe');
  await editRule.getByRole('button', { name: 'Übernehmen' }).click();
  await expect(editRule).toBeHidden();
  await expect(retention).toContainText('Aktualisierte Vorgabe');
  expect(patches[2].retention.rules).toHaveLength(2);
  await page.setViewportSize({ width: 360, height: 820 });
  for (const section of [properties, retention]) {
    await expect.poll(() => section.evaluate(element => element.scrollWidth <= element.clientWidth + 1)).toBe(true);
  }
  await retention.scrollIntoViewIfNeeded();
  await page.screenshot({ path: testInfo.outputPath('document-type-profile-rule-mobile.png'), animations: 'disabled' });

  const deleteRule = retention.getByRole('button', { name: 'Regel löschen', exact: true });
  await deleteRule.click();
  const deletion = page.getByRole('dialog', { name: 'Aufbewahrungsregel löschen?' });
  await expect(deletion).toContainText(typeName);
  await deletion.getByRole('button', { name: 'Abbrechen' }).click();
  await expect(deleteRule).toBeFocused();
  expect(patches).toHaveLength(3);
  await deleteRule.click();
  await deletion.getByRole('button', { name: 'Regel löschen', exact: true }).click();
  await expect(deletion.getByRole('alert')).toHaveText('Vorübergehend nicht verfügbar.');
  expect(retentionRules).toHaveLength(2);
  await deletion.getByRole('button', { name: 'Regel löschen', exact: true }).click();
  await expect(deletion).toBeHidden();
  await expect(retention.getByText('Keine Regel hinterlegt', { exact: true })).toBeVisible();
  await expect(retention.getByRole('button', { name: 'Regel hinterlegen', exact: true })).toBeFocused();
  expect(retentionRules).toEqual([otherRule]);
});

test('retention rules can be removed while the assessment is disabled', async ({ page }) => {
  const otherRule = { document_type: 'Beleg', paper_original: 'unclear', period_years: null, basis: '' };
  const retentionRules = [
    { document_type: 'RECHNUNG', paper_original: 'keep', period_years: 10, basis: '' },
    { document_type: ' Rechnung ', paper_original: 'unclear', period_years: null, basis: '' },
    otherRule,
  ];
  await prepareWorkspace(page, {
    documentTypes: [{ id: 'invoice', name: 'Rechnung', usage_count: 1 }],
    retentionRules,
    mutateSettings: ({ route, request, settings }) => {
      retentionRules.splice(0, retentionRules.length, ...request.postDataJSON().retention.rules);
      return route.fulfill({ json: settings });
    },
  });
  await page.locator('.sidebar-item--document-types').click();
  const workspace = page.locator('.panel-document-types');
  await workspace.locator('[data-type-id="invoice"]').click();
  const retention = workspace.getByRole('region', { name: 'Aufbewahrung', exact: true });
  await expect(retention).toContainText('Die KI-Aufbewahrungsbewertung ist deaktiviert.');
  await retention.getByRole('button', { name: 'Regel löschen', exact: true }).click();
  await page.getByRole('dialog', { name: 'Aufbewahrungsregel löschen?' }).getByRole('button', { name: 'Regel löschen', exact: true }).click();
  await expect(retention.getByText('Keine Regel hinterlegt', { exact: true })).toBeVisible();
  expect(retentionRules).toEqual([otherRule]);
});

test('filename templates can be built without typing placeholder syntax', async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const legacyTemplate = 'Archiv {subject:short}_{date:dd.mm.yyyy} {unbekannt}';
  const types = [
    { id: 'invoice', name: 'Rechnung', area: 'finance', naming_template: null, usage_count: 1 },
    { id: 'legacy', name: 'Altbeleg', area: 'finance', naming_template: legacyTemplate, usage_count: 0 },
  ];
  const saved = [];
  await prepareWorkspace(page, {
    documentTypes: types,
    mutateDocumentTypes: ({ route, request }) => {
      const patch = request.postDataJSON();
      saved.push(patch);
      Object.assign(types[0], patch);
      return route.fulfill({ json: types[0] });
    },
  });
  await page.locator('.sidebar-item--document-types').click();
  const workspace = page.locator('.panel-document-types');
  await workspace.locator('[data-type-id="invoice"]').click();
  const builder = workspace.getByRole('group', { name: 'Dateiname', exact: true });
  const options = builder.getByRole('button', { name: 'Optionen für den Dateinamen' });
  await expect(builder.getByRole('textbox')).toHaveCount(0);
  await options.click();
  await page.getByText('Betreff und Datum', { exact: true }).click();
  await expect(builder.getByText('Rechnung 01.01.2024', { exact: true })).toBeVisible();
  await builder.getByRole('button', { name: 'Datum bearbeiten, Position 2' }).click();
  await page.getByText('2024-01-01', { exact: true }).click();
  const parts = builder.getByRole('list', { name: 'Bausteine in Reihenfolge' });
  const subject = parts.getByRole('button', { name: 'Betreff bearbeiten, Position 1' });
  const date = parts.getByRole('button', { name: 'Datum bearbeiten, Position 2' });
  const grip = date.locator('.filename-template__grip');
  await grip.scrollIntoViewIfNeeded();
  const from = await grip.boundingBox();
  const to = await subject.boundingBox();
  await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2);
  await page.mouse.down();
  await page.mouse.move(to.x + to.width / 4, to.y + to.height / 2, { steps: 12 });
  await page.mouse.up();
  const reordered = builder.getByText('2024-01-01 Rechnung', { exact: true });
  await expect(reordered).toBeVisible();
  await expect.poll(() => types[0].naming_template).toBe('{datum} {betreff}');
  expect((await reordered.boundingBox()).y).toBeGreaterThan((await parts.boundingBox()).y + (await parts.boundingBox()).height);

  await parts.getByRole('button', { name: 'Datum bearbeiten, Position 1' }).press('Alt+ArrowRight');
  await expect(builder.getByText('Rechnung 2024-01-01', { exact: true })).toBeVisible();
  await date.click();
  await page.getByText('Nach links', { exact: true }).click();

  await builder.getByRole('button', { name: 'Baustein hinzufügen' }).click();
  await page.getByText('Korrespondent', { exact: true }).click();
  await options.click();
  await page.getByText('Unterstrich', { exact: true }).click();
  await expect(builder.getByText('2024-01-01_Rechnung_Muster GmbH', { exact: true })).toBeVisible();
  await builder.getByRole('button', { name: 'Korrespondent bearbeiten, Position 3' }).click();
  await page.getByText('Entfernen', { exact: true }).click();
  await expect.poll(() => types[0].naming_template).toBe('{datum}_{betreff}');
  await page.screenshot({ path: testInfo.outputPath('document-type-filename-builder.png'), animations: 'disabled' });

  await builder.getByRole('button', { name: 'Baustein hinzufügen' }).click();
  const addMenu = page.getByRole('menu', { name: 'Baustein auswählen' });
  await expect(addMenu.getByRole('menuitem', { name: /^Betreff/ })).toHaveCount(0);
  await expect(addMenu.getByRole('menuitem', { name: /^Datum/ })).toHaveCount(0);
  await expect(addMenu.getByRole('menuitem')).toHaveCount(6);
  await page.keyboard.press('Escape');
  await builder.getByRole('button', { name: 'Datum bearbeiten, Position 1' }).click();
  await page.getByText('Entfernen', { exact: true }).click();
  await builder.getByRole('button', { name: 'Baustein hinzufügen' }).click();
  await expect(addMenu.getByRole('menuitem', { name: /^Datum/ })).toBeVisible();
  await addMenu.getByRole('menuitem', { name: /^Jahr/ }).click();
  await expect(builder.getByText('Rechnung_2024', { exact: true })).toBeVisible();
  await expect.poll(() => types[0].naming_template).toBe('{betreff}_{jahr}');

  await workspace.locator('[data-type-id="legacy"]').click();
  await expect(builder.getByRole('textbox', { name: 'Dateinamen-Vorlage' })).toHaveValue(legacyTemplate);
  await expect(builder.getByRole('status').filter({ hasText: 'keine Beispieldaten' })).toContainText('unbekannt');
  expect(saved.at(-1).naming_template).toBe('{betreff}_{jahr}');
  expect(types[1].naming_template).toBe(legacyTemplate);
});

test('duplicate filename fields can be repaired and cannot be saved through aliases or text editing', async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const types = [
    { id: 'invoice', name: 'Rechnung', area: 'finance', naming_template: '{betreff} {datum:dd.MM.yyyy} {subject}', usage_count: 1 },
    { id: 'memo', name: 'Merkblatt', area: 'finance', naming_template: null, usage_count: 0 },
  ];
  const saved = [];
  await prepareWorkspace(page, {
    documentTypes: types,
    mutateDocumentTypes: ({ route, request, path }) => {
      const type = types.find(item => path.endsWith(`/${item.id}`));
      const patch = request.postDataJSON();
      saved.push({ id: type.id, ...patch });
      Object.assign(type, patch);
      return route.fulfill({ json: type });
    },
  });
  await page.locator('.sidebar-item--document-types').click();
  const workspace = page.locator('.panel-document-types');
  await workspace.locator('[data-type-id="invoice"]').click();
  const builder = workspace.getByRole('group', { name: 'Dateiname', exact: true });
  await expect(builder.getByRole('alert')).toContainText('Betreff');
  expect(saved).toEqual([]);
  await builder.getByRole('button', { name: 'Doppelte entfernen', exact: true }).click();
  await expect.poll(() => types[0].naming_template).toBe('{betreff} {datum:dd.MM.yyyy}');
  await expect(builder.getByRole('alert')).toHaveCount(0);

  await builder.getByRole('button', { name: 'Optionen für den Dateinamen' }).click();
  await page.getByText('Als Text bearbeiten', { exact: true }).click();
  const template = builder.getByRole('textbox', { name: 'Dateinamen-Vorlage' });
  await template.fill('{subject} {betreff}');
  await expect(builder.getByRole('alert')).toContainText('Betreff');
  await workspace.locator('[data-type-id="memo"]').click();
  await expect(workspace.getByRole('heading', { name: 'Merkblatt', exact: true })).toBeVisible();
  expect(saved).toHaveLength(1);
  expect(types[0].naming_template).toBe('{betreff} {datum:dd.MM.yyyy}');
  await workspace.locator('[data-type-id="invoice"]').click();
  await builder.getByRole('button', { name: 'Optionen für den Dateinamen' }).click();
  await page.getByText('Als Text bearbeiten', { exact: true }).click();
  await expect(template).toHaveValue('{subject} {betreff}');
  await page.screenshot({ path: testInfo.outputPath('document-type-filename-duplicates.png'), animations: 'disabled' });
  await builder.getByRole('button', { name: 'Doppelte entfernen', exact: true }).click();
  await expect.poll(() => types[0].naming_template).toBe('{subject}');
  await expect(template).toHaveValue('{subject}');
  expect(saved).toHaveLength(2);
  expect(saved.every(patch => patch.id === 'invoice')).toBe(true);

  await builder.getByRole('button', { name: 'Optionen für den Dateinamen' }).click();
  await page.getByText('Bausteine verwenden', { exact: true }).click();
  await builder.getByRole('button', { name: 'Baustein hinzufügen' }).click();
  const addMenu = page.getByRole('menu', { name: 'Baustein auswählen' });
  await expect(addMenu.getByRole('menuitem', { name: /^Betreff/ })).toHaveCount(0);
  for (const [index, label] of ['Datum', 'Korrespondent', 'Dokumenttyp', 'Jahr', 'Monat', 'Betrag', 'Absender'].entries()) {
    if (index) await builder.getByRole('button', { name: 'Baustein hinzufügen' }).click();
    await addMenu.getByRole('menuitem', { name: new RegExp(`^${label}`) }).click();
    await expect(page.locator('[role="menu"][aria-label="Baustein auswählen"]')).toHaveCount(0);
  }
  await expect(builder.getByRole('button', { name: 'Baustein hinzufügen' })).toHaveCount(0);
  await expect(builder.getByRole('button', { name: 'Absender bearbeiten, Position 8' })).toBeFocused();
});

test('document types can be created with retry and deleted together from the directory', async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 430, height: 820 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const documentTypes = [{ id: 'memo', name: 'Merkblatt', area: 'finance', usage_count: 0 }];
  const deletes = [];
  const creates = [];
  let releaseCreate;
  await prepareWorkspace(page, {
    documentTypes,
    mutateDocumentTypes: async ({ route, request, path }) => {
      if (request.method() === 'POST') {
        const payload = request.postDataJSON();
        creates.push(payload);
        if (creates.length === 1) {
          await new Promise(resolve => { releaseCreate = resolve; });
          return route.fulfill({ status: 503, json: { error: { message: 'Vorübergehend nicht verfügbar' } } });
        }
        const created = { id: 'created', ...payload, area: 'other', naming_template: null, usage_count: 0 };
        documentTypes.push(created);
        return route.fulfill({ status: 201, json: created });
      }
      const id = path.split('/').at(-1);
      deletes.push(id);
      documentTypes.splice(documentTypes.findIndex(type => type.id === id), 1);
      return route.fulfill({ json: { ok: true } });
    },
  });

  await page.locator('.sidebar-item--document-types').click();
  const workspace = page.locator('.panel-document-types');
  await workspace.getByRole('button', { name: 'Alle Bereiche' }).click();
  await page.getByText('Sonstiges', { exact: true }).click();
  await expect(workspace.locator('[data-type-id="memo"]')).toHaveCount(0);
  await workspace.getByRole('textbox', { name: 'Dokumenttypen durchsuchen' }).fill('Neue Bescheinigung');
  await workspace.getByRole('button', { name: 'Neuer Dokumenttyp' }).click();
  const dialog = page.getByRole('dialog').filter({ has: page.getByRole('heading', { name: 'Dokumenttyp erstellen', exact: true }) });
  const name = dialog.getByRole('textbox', { name: 'Name', exact: true });
  await expect(name).toHaveValue('Neue Bescheinigung');
  const create = dialog.getByRole('button', { name: 'Erstellen' });
  await create.click();
  await expect(name).toHaveAttribute('readonly', '');
  await name.press('Enter');
  expect(creates).toEqual([{ name: 'Neue Bescheinigung' }]);
  releaseCreate();
  await expect(create).toBeEnabled();
  await expect(name).toHaveValue('Neue Bescheinigung');
  await create.click();
  await expect(workspace.getByRole('heading', { name: 'Neue Bescheinigung', exact: true })).toBeVisible();
  const documentsSection = workspace.getByRole('region', { name: 'Dokumente', exact: true });
  const emptyDocuments = documentsSection.locator('.pm-inline-empty-state');
  await expect(emptyDocuments).toHaveText('Keine Dokumente zugeordnet');
  await expect(emptyDocuments.locator('.pm-inline-empty-state__badge svg')).toBeVisible();
  const profile = workspace.getByRole('region', { name: 'Dateiname', exact: true });
  const profileHeader = workspace.locator('.document-types__profile-header');
  const areaButton = profileHeader.getByRole('button', { name: 'Bereich ändern: Sonstiges', exact: true });
  await expect(areaButton).toBeVisible();
  await areaButton.press('Enter');
  await expect(page.getByRole('menuitemradio', { name: 'Sonstiges', exact: true })).toHaveAttribute('aria-checked', 'true');
  await page.keyboard.press('Escape');
  await expect(areaButton).toBeFocused();
  await expect(profile.getByText('Keine Vorlage gesetzt.', { exact: true })).toHaveCount(0);
  expect(await profile.evaluate(element => element.scrollWidth <= element.clientWidth + 1)).toBe(true);
  const recognitionHint = workspace.getByRole('button', { name: 'Erkennungshinweis hinzufügen', exact: true });
  await recognitionHint.scrollIntoViewIfNeeded();
  await expect(recognitionHint).toBeInViewport();
  const retention = workspace.getByRole('region', { name: 'Aufbewahrung', exact: true });
  await retention.scrollIntoViewIfNeeded();
  await expect(retention).toBeInViewport();
  await expect(retention.getByText('Keine Regel hinterlegt', { exact: true })).toBeVisible();
  await expect(retention.locator('.type-retention__icon svg')).toBeVisible();
  expect(await retention.evaluate(element => element.scrollWidth <= element.clientWidth + 1)).toBe(true);
  await page.screenshot({ path: testInfo.outputPath('document-type-edit-mobile.png'), animations: 'disabled' });

  await workspace.getByRole('button', { name: 'Dokumenttypen', exact: true }).click();
  await workspace.getByRole('button', { name: 'Auswählen', exact: true }).click();
  await workspace.getByRole('button', { name: 'Alle auswählen', exact: true }).click();
  const batch = workspace.getByRole('toolbar', { name: 'Batch-Aktionen' });
  await expect(batch).toContainText('2 Dokumenttypen ausgewählt');
  await batch.getByRole('button', { name: 'Löschen', exact: true }).click();
  await page.getByRole('dialog').filter({ has: page.getByRole('heading', { name: 'Dokumenttypen löschen?', exact: true }) }).getByRole('button', { name: 'Dokumenttypen löschen' }).click();
  await expect(workspace.locator('[data-type-id="memo"], [data-type-id="created"]')).toHaveCount(0);
  const formerType = workspace.getByRole('region', { name: 'Typnamen außerhalb des Verzeichnisses' }).getByRole('button', { name: /^Beleg/ });
  await formerType.click();
  const noTargets = workspace.getByRole('region', { name: 'Dokumente mit Typ „Beleg“' }).locator('.pm-inline-empty-state');
  await expect(noTargets).toHaveText('Lege im Verzeichnis zuerst einen aktiven Dokumenttyp an.');
  await expect(noTargets.locator('.pm-inline-empty-state__badge svg')).toBeVisible();
  await workspace.getByRole('button', { name: 'Dokumenttypen', exact: true }).click();
  await workspace.getByRole('textbox', { name: 'Dokumenttypen durchsuchen' }).fill('Unbekannter Suchbegriff');
  await expect(workspace.getByRole('status').filter({ hasText: 'Noch keine Dokumenttypen' }))
    .toContainText('Lege über das Plus einen Dokumenttyp an.');
  expect(deletes).toEqual(['memo', 'created']);
});

test('document types workspace assigns individual and grouped documents and refreshes the counts', async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1440, height: 960 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const errors = collectApplicationErrors(page);
  const assignments = [];
  const types = [
    { id: 'invoice', name: 'Rechnung', area: 'finance', usage_count: 1 },
    { id: 'old', name: 'Archivtyp', area: null, usage_count: 1, is_active: false },
    { id: 'cert', name: 'Bescheinigung', area: null, usage_count: 52 },
    { id: 'receipt', name: 'Beleg', area: null, usage_count: 1 },
  ];
  const fixture = await prepareWorkspace(page, {
    documentTypes: types,
    includeUntyped: true,
    showFilenameSuffix: false,
    extraDocuments: [
      { display_name: 'Ein weiterer Beleg ohne Typ', document_type: '  ' },
      { display_name: 'Alter Reisekostenbeleg', document_type: 'Altbeleg' },
      { display_name: 'Alte Abrechnung', document_type: ' altbeleg ' },
      { display_name: 'Archiviertes Schreiben', document_type: 'Archivtyp' },
    ],
    mutateDocumentTypes: async ({ route, request, path, documents }) => {
      if (path !== '/api/document-types/assign') return route.fulfill({ status: 404, json: {} });
      const payload = request.postDataJSON();
      assignments.push(payload);
      if (assignments.length === 1) return route.fulfill({ status: 409, json: { error: { message: 'Zuordnung momentan nicht möglich.' } } });
      const target = types.find(type => type.id === payload.target_id);
      for (const doc of documents.filter(item => payload.document_ids.includes(item.id))) doc.document_type = target.name;
      for (const type of types) type.usage_count = documents.filter(doc => doc.document_type === type.name).length;
      return route.fulfill({ json: { ok: true } });
    },
  });
  await page.locator('.sidebar-item--document-types').click();
  const workspace = page.locator('.panel-document-types');
  const untyped = workspace.getByRole('button', { name: /^Ohne Dokumenttyp/ });
  const legacy = workspace.getByRole('region', { name: 'Typnamen außerhalb des Verzeichnisses' });
  await expect(legacy.getByRole('button')).toHaveCount(1);
  await expect(legacy.getByRole('button', { name: /^Altbeleg/i })).toContainText('2');
  await expect(workspace.getByRole('button', { name: /^Archivtyp/ })).toBeVisible();
  await expect(untyped).toContainText('2');
  await expect(untyped.locator('.corr-inbox__subtitle')).toHaveText('Dokumente zum Zuordnen');
  await expect(untyped.locator('.corr-inbox__count')).toHaveText('2');
  const baseColor = await untyped.evaluate(row => getComputedStyle(row).backgroundColor);
  const reviewDocument = '10000000-0000-4000-8000-000000000055';
  await page.route(`**/api/documents/${reviewDocument}/file?*`, route =>
    route.fulfill({ contentType: 'application/pdf', body: syntheticDocumentPdf() }));
  await untyped.press('Enter');
  const assignment = workspace.getByRole('region', { name: 'Dokumente ohne Dokumenttyp', exact: true });
  const title = assignment.getByRole('heading', { name: 'Ohne Dokumenttyp', exact: true });
  await expect(title).toBeFocused();
  await expect(untyped).toHaveAttribute('aria-pressed', 'true');
  expect(await untyped.evaluate(row => getComputedStyle(row).backgroundColor)).not.toBe(baseColor);
  await expect(assignment.getByText('2 Dokumente · zuordnen', { exact: true })).toBeVisible();
  expect((await assignment.boundingBox()).x).toBeGreaterThan((await untyped.boundingBox()).x);
  const card = assignment.getByRole('listitem', { name: 'Dokument ohne Typ', exact: true });
  await expect(card.locator('.assign-card__meta')).toContainText('Stadtwerke Leipzig');
  const thumbnail = card.getByRole('button', { name: 'Dokument ohne Typ groß anzeigen' });
  await thumbnail.click();
  const preview = workspace.getByRole('region', { name: 'Vorschau: Dokument ohne Typ' });
  await expect(preview.locator('.pdf-preview__page')).toHaveCount(2);
  await expect(untyped).toBeVisible();
  await preview.getByRole('button', { name: 'Vorschau schließen' }).click();
  await expect(thumbnail).toBeFocused();
  await page.screenshot({ path: testInfo.outputPath('document-type-assignment.png'), animations: 'disabled' });

  const target = card.getByRole('combobox', { name: 'Dokumenttyp', exact: true });
  async function expectFieldCentered(content) {
    const field = await card.locator('.type-assignment__field').boundingBox();
    const text = await content.boundingBox();
    const arrow = await card.locator('.v-autocomplete__menu-icon').boundingBox();
    const center = ({ y, height }) => y + height / 2;
    expect(Math.abs(center(text) - center(field))).toBeLessThanOrEqual(1);
    expect(Math.abs(center(arrow) - center(field))).toBeLessThanOrEqual(1);
  }
  await expectFieldCentered(target);
  await target.fill('Rechnung');
  await expectFieldCentered(target);
  await page.getByRole('option', { name: 'Rechnung', exact: true }).click();
  const submit = card.getByRole('button', { name: 'Zuordnen', exact: true });
  await submit.focus();
  await expectFieldCentered(card.locator('.v-autocomplete__selection'));
  await submit.click();
  await expect(assignment.getByRole('alert')).toContainText('Zuordnung momentan nicht möglich');
  await expect(submit).toBeEnabled();
  await submit.click();
  await expect(assignment.getByRole('status').filter({ hasText: '1 Dokument zugeordnet.' })).toHaveText('1 Dokument zugeordnet.');
  await expect(card).toHaveCount(0);
  await expect(untyped.locator('.corr-inbox__count')).toHaveText('1');
  await expect(workspace.locator('[data-type-id="invoice"]')).toContainText('2');
  expect(assignments[0]).toEqual(assignments[1]);
  expect(assignments[1]).toMatchObject({ source_document_type: null, target_id: 'invoice' });
  expect(fixture.requests.some(query => query.without_document_type === 'true')).toBe(true);

  await legacy.getByRole('button', { name: /^Altbeleg/i }).click();
  const legacyAssignment = workspace.getByRole('region', { name: /Dokumente mit Typ „Altbeleg“/i });
  await expect(legacyAssignment.getByRole('listitem')).toHaveCount(2);
  await legacyAssignment.getByRole('button', { name: 'Mehrere Dokumente zuordnen' }).click();
  const dialog = page.getByRole('dialog').filter({ has: page.getByRole('heading', { name: 'Mehrere Dokumente zuordnen', exact: true }) });
  await expect(dialog.getByRole('checkbox', { checked: true })).toHaveCount(2);
  const bulkTarget = dialog.getByRole('combobox', { name: 'Gemeinsamer Dokumenttyp' });
  await bulkTarget.fill('Rechnung');
  await page.getByRole('option', { name: 'Rechnung', exact: true }).click();
  await dialog.getByRole('button', { name: '2 Dokumente zuordnen', exact: true }).click();
  await expect(dialog).toBeHidden();
  const completedReview = legacyAssignment.getByRole('status').filter({ hasText: 'Keine offenen Zuordnungen.' });
  await expect(completedReview).toBeVisible();
  await expect(completedReview).toContainText('Neue Fälle erscheinen hier automatisch.');
  await expect(legacy).toHaveCount(0);
  await expect(workspace.locator('[data-type-id="invoice"]')).toContainText('4');
  expect(assignments[2].source_document_type.toLowerCase()).toBe('altbeleg');
  expect(assignments[2].document_ids).toHaveLength(2);
  await page.setViewportSize({ width: 430, height: 810 });
  await workspace.getByRole('button', { name: 'Dokumenttypen', exact: true }).click();
  await untyped.click();
  await expect(assignment.getByRole('listitem')).toHaveCount(1);
  expect(await assignment.evaluate(element => element.scrollWidth <= element.clientWidth + 1)).toBe(true);
  await page.screenshot({ path: testInfo.outputPath('document-type-assignment-mobile.png'), animations: 'disabled' });
  expect(errors).toEqual([]);
});

test('document type names edit inline and assigned types must be unlinked before deletion', async ({ page }) => {
  const documentTypes = [{ id: 'invoice', name: 'Rechnung', area: 'finance', usage_count: 1 }];
  const mutations = [];
  let failUnlink = true;
  await prepareWorkspace(page, {
    documentTypes,
    mutateDocumentTypes: async ({ route, request, path, documents }) => {
      const method = request.method();
      mutations.push(method === 'PATCH' ? request.postDataJSON() : `${method} ${path}`);
      const target = documentTypes[0];
      const assigned = documents.filter(doc => doc.document_type === target.name);
      if (method === 'PATCH') {
        target.name = request.postDataJSON().name;
        assigned.forEach(doc => { doc.document_type = target.name; });
        return route.fulfill({ json: target });
      }
      if (method === 'POST') {
        if (failUnlink) {
          failUnlink = false;
          return route.fulfill({ status: 503, json: { error: { message: 'Vorübergehend nicht verfügbar.' } } });
        }
        assigned.forEach(doc => { doc.document_type = null; });
        target.usage_count = 0;
        return route.fulfill({ json: { ok: true, count: assigned.length } });
      }
      documentTypes.length = 0;
      return route.fulfill({ json: { ok: true } });
    },
  });
  await page.locator('.sidebar-item--document-types').click();
  const workspace = page.locator('.panel-document-types');
  await workspace.locator('[data-type-id="invoice"]').click();
  const heading = name => workspace.getByRole('heading', { name, exact: true });
  const rename = workspace.getByRole('textbox', { name: 'Name des Dokumenttyps' });
  await heading('Rechnung').getByRole('button').click();
  await expect(rename).toBeFocused();
  await expect(rename).toHaveValue('Rechnung');
  expect(await rename.evaluate(input => input.selectionEnd - input.selectionStart)).toBe('Rechnung'.length);
  await rename.fill('Abgebrochen');
  await rename.press('Escape');
  await expect(heading('Rechnung').getByRole('button')).toBeFocused();
  expect(mutations).toEqual([]);

  await heading('Rechnung').getByRole('button').click();
  await rename.fill('Zahlungsbeleg');
  await rename.press('Tab');
  await expect(heading('Zahlungsbeleg')).toBeVisible();
  await expect(workspace.getByRole('list', { name: 'Dokumente vom Typ Zahlungsbeleg' }).getByRole('listitem')).toHaveCount(1);
  expect(mutations).toEqual([{ name: 'Zahlungsbeleg' }]);

  await workspace.getByRole('button', { name: 'Auswählen', exact: true }).click();
  await workspace.getByRole('button', { name: 'Alle auswählen', exact: true }).click();
  const batch = workspace.getByRole('toolbar', { name: 'Batch-Aktionen' });
  await expect(batch.getByRole('button', { name: 'Löschen', exact: true })).toBeDisabled();

  const unlink = workspace.getByRole('button', { name: 'Zuordnung lösen', exact: true });
  await unlink.click();
  const unlinkDialog = page.getByRole('dialog', { name: 'Dokumentzuordnungen lösen?' });
  await expect(unlinkDialog).toContainText('Die Dokumente bleiben erhalten.');
  await unlinkDialog.getByRole('button', { name: 'Abbrechen' }).click();
  await expect(unlink).toBeFocused();
  expect(mutations).toHaveLength(1);
  await unlink.click();
  const confirmUnlink = unlinkDialog.getByRole('button', { name: 'Zuordnungen lösen' });
  await confirmUnlink.click();
  await expect(unlinkDialog.getByRole('alert')).toHaveText('Vorübergehend nicht verfügbar.');
  await confirmUnlink.click();
  await expect(unlinkDialog).toBeHidden();
  const deleteButton = workspace.locator('.document-types__profile-header').getByRole('button', { name: 'Löschen', exact: true });
  await expect(deleteButton).toBeFocused();
  await expect(workspace.getByText('Keine Dokumente zugeordnet')).toBeVisible();
  await deleteButton.click();
  const deleteDialog = page.getByRole('dialog', { name: 'Dokumenttyp löschen?' });
  await expect(deleteDialog).toContainText('„Zahlungsbeleg“ wird dauerhaft gelöscht.');
  await deleteDialog.getByRole('button', { name: 'Löschen', exact: true }).click();
  await expect(deleteDialog).toBeHidden();
  await expect(workspace.getByRole('status', { name: /^Kein Dokumenttyp ausgewählt/ })).toBeVisible();
  await expect(workspace.getByRole('textbox', { name: 'Dokumenttypen durchsuchen' })).toBeFocused();
  await workspace.getByRole('button', { name: 'Ohne Dokumenttyp' }).click();
  await expect(workspace.getByRole('listitem', { name: /Jahresabrechnung Strom/ })).toBeVisible();
  expect(mutations).toEqual([
    { name: 'Zahlungsbeleg' },
    'POST /api/document-types/invoice/unlink-documents',
    'POST /api/document-types/invoice/unlink-documents',
    'DELETE /api/document-types/invoice',
  ]);
});

test('document type view has complete counts, pagination, animated groups and correspondent metadata', async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  const errors = collectApplicationErrors(page);
  const { requests } = await prepareWorkspace(page, { includeUntyped: true, reorderDetailTags: true });
  await page.getByRole('button', { name: 'Darstellung: Korrespondenten. Ändern', exact: true }).click();
  await page.getByRole('menuitemradio', { name: 'Dokumenttyp', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Suchfeld: Dokumenttyp', exact: true })).toBeVisible();
  const groups = page.locator('.doc-groups__group');
  await expect(groups.locator('.doc-groups__name')).toHaveText(['Beleg', 'Bescheinigung', 'Rechnung', 'Ohne Dokumenttyp']);
  await expect(groups.locator('.doc-groups__count')).toHaveText(['1 Dokument', '52 Dokumente', '1 Dokument', '1 Dokument']);
  const certificates = groups.nth(1);
  // Vor dem Klick mithören: Unter Last ist die kurze Animation danach schon vorbei.
  await certificates.locator('.doc-groups__reveal').evaluate(element => {
    element.addEventListener('transitionrun', event => {
      if (event.target === element && event.propertyName === 'grid-template-rows') element.dataset.animated = 'true';
    });
  });
  await certificates.locator('.doc-groups__heading').click();
  await expect(certificates.locator('.doc-groups__reveal')).toHaveAttribute('data-animated', 'true');
  await expect(certificates.locator('.doc-groups__document')).toHaveCount(50);
  await expect(certificates.locator('.doc-groups__title').first()).toHaveText('Beitragsbescheinigung 52');
  await expect(certificates.locator('.doc-groups__type').first()).toHaveText('KMTV');
  await certificates.getByRole('button', { name: 'Weitere Dokumente laden', exact: true }).click();
  await expect(certificates.locator('.doc-groups__document')).toHaveCount(52);
  expect(requests.some(request => request.document_type === 'Bescheinigung' && request.offset === '50')).toBe(true);
  await certificates.locator('.doc-groups__document').last().click();
  await expect(certificates.locator('.doc-groups__document').last()).toHaveAttribute('aria-pressed', 'true');
  await expect(certificates.locator('.doc-groups__unread')).toHaveCount(0);
  await expect(certificates.locator('.doc-groups__document')).toHaveCount(52);
  await certificates.locator('.doc-groups__heading').click();
  await expect(certificates.locator('.doc-groups__reveal')).toHaveJSProperty('inert', true);
  const invoice = groups.nth(2);
  await invoice.locator('.doc-groups__heading').click();
  await expect(invoice.locator('.doc-groups__type')).toHaveText('Stadtwerke Leipzig');
  await expect(invoice.locator('.doc-groups__tag')).toHaveText(['Jugend-Grundkurs', 'Tanzschule']);
  await invoice.locator('.doc-groups__document').click();
  await expect(page.locator('.details-drawer__subtitle')).toContainText('Jahresabrechnung Strom');
  await expect(invoice.locator('.doc-groups__tag')).toHaveText(['Jugend-Grundkurs', 'Tanzschule']);
  await page.screenshot({ path: testInfo.outputPath('document-types-desktop.png') });
  expect(errors).toEqual([]);
});

test('document type view remembers groups separately and supports type search, untyped documents and narrow columns', async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const { requests } = await prepareWorkspace(page, { includeUntyped: true, themeMode: 'dark' });
  await page.getByRole('button', { name: 'Darstellung: Korrespondenten. Ändern', exact: true }).click();
  await page.getByRole('menuitemradio', { name: 'Dokumenttyp', exact: true }).click();
  const group = name => page.locator('.doc-groups__group').filter({ has: page.locator('.doc-groups__name', { hasText: name }) });
  const invoice = group('Rechnung');
  const untyped = group('Ohne Dokumenttyp');
  await invoice.locator('.doc-groups__heading').click();
  await untyped.locator('.doc-groups__heading').click();
  await expect(untyped.locator('.doc-groups__title')).toHaveText('Dokument ohne Typ');
  await expect(untyped.locator('.doc-groups__full-name')).toHaveText('Typ noch nicht zugeordnet');
  expect(requests.some(request => request.without_document_type === 'true')).toBe(true);
  expect(await invoice.locator('.doc-groups__reveal').evaluate(element => element.getAnimations().length)).toBe(0);
  await page.reload();
  await expect(page.getByRole('button', { name: 'Darstellung: Dokumenttyp. Ändern', exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Suchfeld: Dokumenttyp', exact: true })).toBeVisible();
  await expect(invoice.locator('.doc-groups__heading')).toHaveAttribute('aria-expanded', 'true');
  await expect(untyped.locator('.doc-groups__heading')).toHaveAttribute('aria-expanded', 'true');
  const search = page.getByRole('textbox', { name: 'Diese Dokumentliste durchsuchen', exact: true });
  await search.fill('Rechnung');
  await expect(page.locator('.doc-groups__group')).toHaveCount(1);
  await expect.poll(() => requests.filter(request => request.q === 'Rechnung').at(-1)?.search_scope).toBe('document_type');
  await expect(invoice.locator('.doc-groups__heading')).toHaveAttribute('aria-expanded', 'true');
  await search.fill('');
  await expect(page.locator('.doc-groups__group')).toHaveCount(4);
  await expect(untyped.locator('.doc-groups__heading')).toHaveAttribute('aria-expanded', 'true');
  await page.getByRole('button', { name: 'Darstellung: Dokumenttyp. Ändern', exact: true }).click();
  await page.getByRole('menuitemradio', { name: 'Korrespondenten', exact: true }).click();
  await expect(group('Ohne Korrespondent').locator('.doc-groups__heading')).toHaveAttribute('aria-expanded', 'false');
  await page.getByRole('button', { name: 'Darstellung: Korrespondenten. Ändern', exact: true }).click();
  await page.getByRole('menuitemradio', { name: 'Dokumenttyp', exact: true }).click();
  await expect(untyped.locator('.doc-groups__heading')).toHaveAttribute('aria-expanded', 'true');
  await page.locator('.doc-groups').screenshot({ path: testInfo.outputPath('document-types-dark.png') });
  await page.locator('.doc-groups').evaluate(element => { element.style.width = '320px'; });
  expect(await page.locator('.doc-groups').evaluate(element => element.scrollWidth > element.clientWidth)).toBe(false);
  await page.locator('.doc-groups').screenshot({ path: testInfo.outputPath('document-types-narrow.png') });
  await invoice.locator('.doc-groups__heading').click();
  await page.reload();
  await expect(invoice.locator('.doc-groups__heading')).toHaveAttribute('aria-expanded', 'false');
  await expect(untyped.locator('.doc-groups__heading')).toHaveAttribute('aria-expanded', 'true');
});

test('correspondent view has complete groups, paged documents, keyboard toggles and opens documents beyond the list page', async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  const errors = collectApplicationErrors(page);
  const { requests, utility } = await prepareWorkspace(page);
  const groups = page.locator('.doc-groups__group');
  await expect(groups.locator('.doc-groups__name')).toHaveText(['KMTV', 'Stadtwerke Leipzig', 'Ohne Korrespondent']);
  await expect(groups.locator('.doc-groups__kind')).toHaveText(['Organisation', 'Organisation']);
  const club = groups.nth(0);
  await expect(club.locator('.doc-groups__count')).toContainText('52 Dokumente');
  await expect(club.locator('.doc-groups__documents')).toBeHidden();
  await club.locator('.doc-groups__heading').click();
  await expect(club.locator('.doc-groups__document')).toHaveCount(50);
  await expect(club.locator('.doc-groups__title').first()).toHaveText('Beitragsbescheinigung 52');
  await club.getByRole('button', { name: 'Weitere Dokumente laden', exact: true }).click();
  await expect(club.locator('.doc-groups__document')).toHaveCount(52);
  expect(requests.some(request => request.correspondent_id === clubId && request.offset === '50')).toBe(true);
  await club.locator('.doc-groups__document').last().click();
  await expect(club.locator('.doc-groups__document').last()).toHaveAttribute('aria-pressed', 'true');
  await expect(club.locator('.doc-groups__unread')).toHaveCount(0);
  await expect(club.locator('.doc-groups__document')).toHaveCount(52);
  await club.locator('.doc-groups__heading').click();
  await expect(club.locator('.doc-groups__reveal')).toHaveJSProperty('inert', true);
  await expect(club.locator('.doc-groups__documents')).toBeHidden();
  await page.keyboard.press('Enter');
  expect(await club.locator('.doc-groups__reveal').evaluate(element =>
    element.getAnimations().some(animation => animation.transitionProperty === 'grid-template-rows')
  )).toBe(true);
  await expect(club.locator('.doc-groups__documents')).toBeVisible();
  await club.locator('.doc-groups__heading').click();
  const utilityGroup = groups.nth(1);
  await utilityGroup.locator('.doc-groups__heading').click();
  await utilityGroup.getByRole('button', { name: /Jahresabrechnung Strom/ }).click();
  await expect(utilityGroup.locator('.doc-groups__document')).toHaveAttribute('aria-pressed', 'true');
  await expect(page.locator('.doc-groups__document--active')).toHaveCount(1);
  await expect(page.locator('.details-drawer__subtitle')).toContainText(utility.display_name);
  await page.screenshot({ path: testInfo.outputPath('correspondents-desktop.png') });
  await page.locator('.doc-groups__body').screenshot({ path: testInfo.outputPath('correspondents-cards.png') });
  await page.reload();
  await expect(page.getByRole('button', { name: 'Darstellung: Korrespondenten. Ändern', exact: true })).toBeVisible();
  await expect(utilityGroup.locator('.doc-groups__heading')).toHaveAttribute('aria-expanded', 'true');
  await expect(utilityGroup.locator('.doc-groups__document')).toHaveCount(1);
  await page.getByRole('button', { name: 'Darstellung: Korrespondenten. Ändern', exact: true }).click();
  await page.getByRole('menuitemradio', { name: 'Liste', exact: true }).click();
  await expect(page.locator('.document-list__rows')).toBeVisible();
  expect(errors).toEqual([]);
});

test('removed document views fall back to the list and the timeline defaults to year search', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  const { requests } = await prepareWorkspace(page);
  for (const mode of ['calendar', 'flow']) {
    await page.evaluate(value => localStorage.setItem('pm.documentViewMode', value), mode);
    await page.reload();
    await expect(page.locator('.document-list__rows')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Darstellung: Liste. Ändern', exact: true })).toBeVisible();
    expect(await page.evaluate(() => localStorage.getItem('pm.documentViewMode'))).toBe('list');
  }
  await expect(page.getByRole('button', { name: 'Cover-Ansicht öffnen', exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: 'Darstellung: Liste. Ändern', exact: true }).click();
  await expect(page.getByRole('menuitemradio')).toHaveText(['Liste', 'Zeitleiste', 'Korrespondenten', 'Dokumenttyp']);
  await page.getByRole('menuitemradio', { name: 'Zeitleiste', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Suchfeld: Jahr', exact: true })).toBeVisible();
  await expect(page.locator('.doc-timeline')).toBeVisible();
  await expect(page.locator('.doc-timeline__item').first()).toBeVisible();
  await page.reload();
  await expect(page.getByRole('button', { name: 'Darstellung: Zeitleiste. Ändern', exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Suchfeld: Jahr', exact: true })).toBeVisible();
  await expect(page.locator('.doc-timeline__item').first()).toBeVisible();
  const search = page.getByRole('textbox', { name: 'Diese Dokumentliste durchsuchen', exact: true });
  await search.fill('2026');
  await expect.poll(() => requests.filter(request => request.q === '2026').at(-1)?.search_scope).toBe('year');
  await expect(page.locator('.doc-timeline__item').first()).toBeVisible();
  await search.fill('2025');
  await expect.poll(() => requests.filter(request => request.q === '2025').at(-1)?.search_scope).toBe('year');
  await expect(page.locator('.doc-timeline__empty')).toBeVisible();
});

test('correspondent view defaults the search to correspondents on entry and reload', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  const { requests } = await prepareWorkspace(page);
  const search = page.getByRole('textbox', { name: 'Diese Dokumentliste durchsuchen', exact: true });
  await search.fill('Jahresabrechnung');
  await expect.poll(() => requests.filter(request => request.include_correspondent_groups === 'true'
    && request.q === 'Jahresabrechnung').at(-1)?.search_scope).toBe('correspondent');
  await expect(page.locator('.doc-groups__group')).toHaveCount(0);
  await expect(page.getByText('Keine Dokumente in dieser Auswahl', { exact: true })).toBeVisible();
  // The user can still deliberately search titles within this representation.
  await page.getByRole('button', { name: 'Suchfeld: Korrespondent', exact: true }).click();
  await page.locator('.pm-searchbar__menu .v-list-item').filter({ hasText: /^Titel$/ }).click();
  await expect(page.getByRole('button', { name: 'Suchfeld: Titel', exact: true })).toBeVisible();
  await expect(page.locator('.doc-groups__group')).toHaveCount(1);
  await expect.poll(() => requests.filter(request => request.include_correspondent_groups === 'true'
    && request.q === 'Jahresabrechnung').at(-1)?.search_scope).toBe('title');
  await page.getByRole('button', { name: 'Darstellung: Korrespondenten. Ändern', exact: true }).click();
  await page.getByRole('menuitemradio', { name: 'Liste', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Suchfeld: Alles', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Darstellung: Liste. Ändern', exact: true }).click();
  await page.getByRole('menuitemradio', { name: 'Korrespondenten', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Suchfeld: Korrespondent', exact: true })).toBeVisible();
  await expect(page.locator('.doc-groups__group')).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole('button', { name: 'Darstellung: Korrespondenten. Ändern', exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Suchfeld: Korrespondent', exact: true })).toBeVisible();
});

test('list view defaults to searching all fields on entry and reload', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  const { requests } = await prepareWorkspace(page);
  const search = page.getByRole('textbox', { name: 'Diese Dokumentliste durchsuchen', exact: true });
  await search.fill('Jahresabrechnung');
  await expect(page.getByText('Keine Dokumente in dieser Auswahl', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Darstellung: Korrespondenten. Ändern', exact: true }).click();
  await page.getByRole('menuitemradio', { name: 'Liste', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Suchfeld: Alles', exact: true })).toBeVisible();
  await expect(page.locator('.document-list__rows')).toContainText('Jahresabrechnung Strom');
  await expect.poll(() => requests.filter(request => request.q === 'Jahresabrechnung').at(-1)?.search_scope || 'all').toBe('all');
  await page.reload();
  await expect(page.getByRole('button', { name: 'Darstellung: Liste. Ändern', exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Suchfeld: Alles', exact: true })).toBeVisible();
});

test('opening a document keeps its visible tags and their order stable', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await prepareWorkspace(page, { reorderDetailTags: true });
  const utility = page.locator('.doc-groups__group').nth(1);
  await utility.locator('.doc-groups__heading').click();
  const document = utility.locator('.doc-groups__document');
  await expect(document).toHaveCount(1);
  const tags = document.locator('.doc-groups__tag');
  const initialTags = await tags.allTextContents();
  expect(initialTags).toHaveLength(2);
  const initialTitle = await document.locator('.doc-groups__title').textContent();
  await document.click();
  await expect(page.locator('.details-drawer__subtitle')).toContainText('Jahresabrechnung Strom');
  await expect(document).toHaveAttribute('aria-pressed', 'true');
  await expect(tags).toHaveText(initialTags);
  await expect(document.locator('.doc-groups__title')).toHaveText(initialTitle);
  await page.reload();
  await expect(tags).toHaveText(initialTags);
});

for (const { directory, headingSelector, rowSelector, workspaceOptions, expectedDelays } of [
  {
    directory: 'correspondents',
    headingSelector: '.corr-section__head',
    rowSelector: '.corr-row',
    workspaceOptions: {
      correspondents: [
        { id: 'collection', name: 'Sportvereine', kind: 'collection' },
        { id: clubId, name: 'Kieler Männer-Turnverein', kind: 'organization' },
        { id: 'person', name: 'Alex Bauer', kind: 'person' },
        { id: 'untyped', name: 'Stadtverwaltung', kind: null },
      ],
    },
    expectedDelays: [0, 44, 88, 132, 176, 220, 264, 308],
  },
  {
    directory: 'document-types',
    headingSelector: '.document-types__group-title',
    rowSelector: '.document-types__row',
    workspaceOptions: {
      documentTypes: [
        { id: 'receipt', name: 'Beleg', area: 'finance', usage_count: 1 },
        { id: 'invoice', name: 'Rechnung', area: 'finance', usage_count: 1 },
        { id: 'proof', name: 'Bescheinigung', area: null, usage_count: 52 },
      ],
    },
    expectedDelays: [0, 44, 88, 132, 176],
  },
]) {
  test(`the ${directory} directory reveals group headings and dividers before their entries`, async ({ page }) => {
    await page.emulateMedia({ reducedMotion: 'no-preference' });
    await page.setViewportSize({ width: 1440, height: 1000 });
    await prepareWorkspace(page, workspaceOptions);

    const [animationTimings] = await Promise.all([
      page.waitForFunction(({ selector, count }) => {
        const items = [...document.querySelectorAll(selector)];
        if (items.length !== count) return false;
        const timings = items.map(item => {
          const fade = item.getAnimations().find(animation => animation.effect.getKeyframes().at(-1).opacity === '1');
          const timing = fade?.effect.getTiming();
          return timing ? { delay: timing.delay, duration: timing.duration } : null;
        });
        return timings.some(Boolean) && timings;
      }, { selector: `${headingSelector}, ${rowSelector}`, count: expectedDelays.length }),
      page.locator(`.sidebar-item--${directory}`).click(),
    ]);
    expect(await animationTimings.jsonValue()).toEqual(expectedDelays.map(delay => ({ delay, duration: 400 })));

    const headings = page.locator(headingSelector);
    await expect(headings.first()).toHaveCSS('border-top-width', '0px');
    await expect(headings.nth(1)).toHaveCSS('border-top-width', '1px');
    await expect(headings.nth(1).locator('..')).toHaveCSS('border-top-width', '0px');
  });
}

test('the document search shows and clears the exact filter opened from a correspondent profile', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.setViewportSize({ width: 1440, height: 1000 });
  const { requests } = await prepareWorkspace(page);
  const correspondent = { id: utilityId, name: 'Stadtwerke Leipzig', kind: 'organization', usage_count: 1 };
  const member = { id: '30000000-0000-4000-8000-000000000003', name: 'Alex Bauer', kind: 'person', parent_id: utilityId };
  await page.route('**/api/correspondents?include_count=true', route => route.fulfill({ json: { items: [correspondent, member] } }));
  await page.route(`**/api/correspondents/${utilityId}/profile`, route => route.fulfill({
    json: { correspondent, document_count: 1, own_document_count: 1, members: [member], activity: [], relations: [] },
  }));

  const search = page.getByRole('textbox', { name: 'Diese Dokumentliste durchsuchen', exact: true });
  const chip = page.getByRole('search').getByRole('button', { name: 'Korrespondentenfilter entfernen: Stadtwerke Leipzig', exact: true });
  const groups = page.locator('.doc-groups__name');

  async function openFilteredDocuments() {
    await page.locator('.sidebar-item--correspondents').click();
    const workspace = page.locator('.panel-correspondents');
    await workspace.getByRole('tree').getByText('Stadtwerke Leipzig', { exact: true }).click();
    await workspace.getByRole('button', { name: 'In Dokumenten zeigen', exact: true }).click();
    await expect(chip).toBeVisible();
    await expect(search).toHaveValue('');
    await expect(groups).toHaveText(['Stadtwerke Leipzig']);
  }

  await openFilteredDocuments();
  expect(requests.some(request => request.correspondent_id === utilityId && request.correspondent_members === 'true' && !request.q)).toBe(true);
  const header = page.locator('.panel-middle__header').filter({ has: search });
  await expect(header.locator('.panel-middle__count')).toHaveText('1 Treffer');
  await expect(header.locator('.panel-middle__scope')).toHaveCount(0);
  expect(await chip.locator('span').evaluate(label => label.scrollWidth <= label.clientWidth)).toBe(true);
  const scopeButton = header.getByRole('button', { name: /^Suchfeld:/ });
  await scopeButton.click();
  await page.getByText('Nur direkt zugeordnete Dokumente', { exact: true }).click();
  await expect.poll(() => requests.some(request => request.correspondent_id === utilityId && !request.correspondent_members)).toBe(true);
  await search.fill('Stadtwerke');
  await expect.poll(() => requests.some(request => request.q === 'Stadtwerke' && request.correspondent_id === utilityId)).toBe(true);
  await scopeButton.click();
  await page.getByText(/^Alle Dokumente durchsuchen/).click();
  await expect(chip).toHaveCount(0);
  await scopeButton.click();
  await page.getByText(/^Nur in „Stadtwerke Leipzig/).click();
  await expect(chip).toBeVisible();
  await chip.click();
  await expect(chip).toHaveCount(0);
  await expect(search).toHaveValue('Stadtwerke');
  await expect.poll(() => requests.some(request => request.q === 'Stadtwerke' && !request.correspondent_id)).toBe(true);
  await search.clear();
  await expect(groups).toHaveCount(3);

  await openFilteredDocuments();
  await search.press('Backspace');
  await expect(chip).toHaveCount(0);
  await expect(groups).toHaveCount(3);
});

test('profile documents scroll horizontally, load the next page and open in the document preview', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  const { requests, utility } = await prepareWorkspace(page, { showFilenameSuffix: false });
  await page.route(`**/api/documents/${utility.id}/file?*`, route => route.fulfill({
    contentType: 'application/pdf',
    body: syntheticDocumentPdf(),
  }));
  Object.assign(utility, { amount: '42.00', currency: 'EUR', display_name: 'Jahresabrechnung Strom.PDF' });
  const correspondents = [
    { id: clubId, name: 'Kieler Männer-Turnverein', kind: 'organization', usage_count: 52 },
    { id: utilityId, name: 'Stadtwerke Leipzig', kind: 'organization', usage_count: 1 },
    { id: 'energy', name: 'Energie', kind: 'collection', usage_count: 0 },
  ];
  await page.route('**/api/correspondents?include_count=true', route => route.fulfill({ json: { items: correspondents } }));
  for (const correspondent of correspondents) {
    await page.route(`**/api/correspondents/${correspondent.id}/profile`, route => route.fulfill({ json: {
      correspondent, document_count: correspondent.usage_count, own_document_count: correspondent.usage_count,
      members: [], activity: [], relations: [],
    } }));
  }
  let failNextPage = true;
  await page.route('**/api/documents?*', route => {
    const params = new URL(route.request().url()).searchParams;
    if (failNextPage && params.get('correspondent_id') === clubId && params.get('offset') === '12') {
      failNextPage = false;
      return route.fulfill({ status: 503, json: {} });
    }
    return route.fallback();
  });

  await page.locator('.sidebar-item--correspondents').click();
  const workspace = page.locator('.panel-correspondents');
  const tree = workspace.getByRole('tree');
  await tree.getByText('Kieler Männer-Turnverein', { exact: true }).click();
  const rail = workspace.getByRole('list', { name: 'Dokumente von Kieler Männer-Turnverein' });
  await expect(rail.getByRole('listitem')).toHaveCount(12);
  // Eine Reihe: die vierte Karte steht rechts neben der ersten, nicht darunter.
  const [first, fourth] = await Promise.all([rail.getByRole('listitem').first().boundingBox(), rail.getByRole('listitem').nth(3).boundingBox()]);
  expect(Math.abs(fourth.y - first.y)).toBeLessThan(6);
  expect(fourth.x).toBeGreaterThan(first.x + first.width);
  await rail.evaluate(list => { list.scrollLeft = list.scrollWidth; });
  const error = workspace.getByRole('status').filter({ hasText: 'Weitere Dokumente konnten nicht geladen werden.' });
  await expect(error).toBeVisible();
  await expect(rail.getByRole('listitem')).toHaveCount(12);
  await error.getByRole('button', { name: 'Erneut versuchen' }).click();
  await expect(rail.getByRole('listitem')).toHaveCount(24);
  expect(requests.some(request => request.correspondent_id === clubId && request.correspondent_members === 'true'
    && request.sort === 'correspondent_date' && request.offset === '12')).toBe(true);
  await expect(workspace.getByRole('button', { name: 'Alle 52 anzeigen' })).toBeVisible();

  await tree.getByText('Stadtwerke Leipzig', { exact: true }).click();
  const grid = workspace.getByRole('list', { name: 'Dokumente von Stadtwerke Leipzig' });
  await expect(grid.getByRole('listitem')).toHaveCount(1);
  const documentCard = grid.getByRole('button', { name: /^Jahresabrechnung Strom/ });
  await expect(documentCard.getByText('Rechnung', { exact: true })).toHaveCSS('border-top-style', 'solid');
  await expect(documentCard.getByText('20.05.2026')).toBeVisible();
  await expect(documentCard).not.toContainText('42,00');
  expect(await grid.evaluate(list => list.scrollLeft)).toBe(0);
  // Ein einzelnes Dokument nimmt wie zwei oder drei ein Drittel der Reihe ein.
  const railWidth = (await grid.boundingBox()).width;
  expect((await grid.getByRole('listitem').first().boundingBox()).width).toBeCloseTo((railWidth - 24) / 3, 0);

  // Sammlungen zeigen statt des Dokumentrasters Mitglieder-Kacheln.
  await tree.getByText('Energie', { exact: true }).click();
  await expect(workspace.getByRole('heading', { name: 'Energie', exact: true })).toBeVisible();
  await expect(workspace.getByRole('region', { name: 'Dokumente', exact: true })).toHaveCount(0);
  await expect(workspace.getByRole('list', { name: 'Mitglieder von Energie' })).toBeVisible();
  await expect(workspace.getByRole('button', { name: 'Mitglied hinzufügen', exact: true })).toBeVisible();

  // Ein Klick auf eine Dokumentkachel (Lupe) öffnet eine große Vorschau als Overlay – nicht im Dokumentbereich.
  await tree.getByText('Stadtwerke Leipzig', { exact: true }).click();
  const tileButton = grid.getByRole('button', { name: 'Jahresabrechnung Strom groß anzeigen' });
  await expect(tileButton).toHaveCSS('cursor', 'zoom-in');
  await tileButton.click();
  const overlay = page.getByRole('region', { name: 'Vorschau: Jahresabrechnung Strom', exact: true });
  await expect(overlay).toBeVisible();
  await page.evaluate(async () => {
    const { useSettingsStore } = await import('/src/stores/settings.js');
    useSettingsStore().setDraftPatch({ ui: { showFilenameSuffix: true } });
  });
  await expect(page.getByRole('region', { name: 'Vorschau: Jahresabrechnung Strom.PDF', exact: true })).toBeVisible();
  await expect(grid.getByRole('button', { name: 'Jahresabrechnung Strom.PDF groß anzeigen', exact: true })).toBeVisible();
  await page.evaluate(async () => {
    const { useSettingsStore } = await import('/src/stores/settings.js');
    useSettingsStore().setDraftPatch({ ui: { showFilenameSuffix: false } });
  });
  const pages = overlay.locator('.pdf-preview__pages');
  await expect(pages.locator('.pdf-preview__page')).toHaveCount(2);
  await expect(pages).toBeVisible();
  await pages.hover();
  await page.mouse.wheel(0, 700);
  await expect.poll(() => pages.evaluate(element => element.scrollTop)).toBeGreaterThan(0);
  await expect(page.locator('.details-drawer__subtitle')).toHaveCount(0);
  await page.keyboard.press('Escape');
  await expect(overlay).toHaveCount(0);
  await expect(tileButton).toBeFocused();
});

test('alias and note placeholders expand to solid borders, and saved notes keep their border', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await prepareWorkspace(page);
  const correspondent = { id: utilityId, name: 'Stadtwerke Leipzig', kind: 'organization', aliases: [{ id: 'utility-alias', alias: 'SW Leipzig' }] };
  await page.route('**/api/correspondents?include_count=true', route => route.fulfill({ json: { items: [correspondent] } }));
  await page.route(`**/api/correspondents/${utilityId}/profile`, route => route.fulfill({
    json: { correspondent, document_count: 0, own_document_count: 0, members: [], activity: [], relations: [] },
  }));
  await page.route(`**/api/correspondents/${utilityId}`, route => {
    Object.assign(correspondent, route.request().postDataJSON());
    return route.fulfill({ json: correspondent });
  });

  await page.locator('.sidebar-item--correspondents').click();
  const workspace = page.locator('.panel-correspondents');
  await workspace.getByRole('tree').getByText('Stadtwerke Leipzig', { exact: true }).click();
  const aliasButton = workspace.getByRole('button', { name: 'Alias hinzufügen', exact: true });
  const noteButton = workspace.getByRole('button', { name: 'Notiz hinzufügen', exact: true });

  async function expectResize(selector, dimensions, action, grows = false) {
    const animation = page.waitForFunction(({ selector, dimensions, grows }) => {
      const field = document.querySelector(selector);
      if (!field || getComputedStyle(field).borderTopStyle !== (grows ? 'solid' : 'dashed')) return false;
      const animations = field.getAnimations();
      if (animations.some(animation => animation.animationName === 'pm-inline-add-in')) return false;
      return animations.some(animation => {
        const [start, end] = animation.effect.getKeyframes();
        return dimensions.every(dimension => grows
          ? parseFloat(end[dimension]) > parseFloat(start[dimension])
          : parseFloat(end[dimension]) < parseFloat(start[dimension]));
      });
    }, { selector, dimensions, grows }, { timeout: 3000 });
    await Promise.all([animation, action()]);
  }

  await expect(aliasButton).toHaveCSS('border-top-style', 'dashed');
  await expectResize('.pm-recog__add', ['width'], () => aliasButton.click(), true);
  const aliasInput = workspace.getByRole('textbox', { name: 'Weiteren Alias hinzufügen' });
  await expect(aliasInput).toBeFocused();
  await aliasInput.evaluate(input => Promise.all(input.form.getAnimations().map(animation => animation.finished)));
  await expectResize('.pm-recog__action', ['width'], () => workspace.getByRole('heading', { name: 'Aliase' }).click());
  await expect(aliasInput).toHaveCount(0);
  await expect(aliasButton).toBeVisible();

  const notePlaceholderWidth = (await noteButton.boundingBox()).width;
  await expect(noteButton).toHaveCSS('border-top-style', 'dashed');
  await expectResize('.corr-note--input', ['width', 'height'], () => noteButton.click(), true);
  const noteInput = workspace.getByRole('textbox', { name: 'Notiz zum Korrespondenten' });
  await expect(noteInput).toBeFocused();
  await noteInput.evaluate(input => Promise.all(input.getAnimations().map(animation => animation.finished)));
  const noteSection = workspace.getByRole('region', { name: 'Notiz', exact: true });
  const availableWidth = (await noteSection.boundingBox()).width;
  const initialEditorWidth = (await noteInput.boundingBox()).width;
  expect(initialEditorWidth).toBeGreaterThan(notePlaceholderWidth);
  expect(initialEditorWidth).toBeLessThan(availableWidth);
  await expectResize('.corr-note--empty', ['width', 'height'], () => noteInput.press('Escape'));
  await expect(noteInput).toHaveCount(0);
  await expect(noteButton).toBeFocused();

  const noteHeading = workspace.getByRole('heading', { name: 'Notiz', exact: true });
  await noteButton.click();
  await noteInput.evaluate(input => Promise.all(input.getAnimations().map(animation => animation.finished)));
  await noteInput.fill('LangerNotiztext'.repeat(80));
  expect((await noteInput.boundingBox()).width).toBeCloseTo(availableWidth, 0);
  expect(await noteInput.evaluate(input => input.scrollWidth - input.clientWidth)).toBeLessThanOrEqual(1);
  await noteInput.fill('Zählerstand im Dezember melden.');
  expect((await noteInput.boundingBox()).width).toBeLessThan(availableWidth);
  await noteHeading.click();
  const savedNote = workspace.getByRole('button', { name: 'Zählerstand im Dezember melden.', exact: true });
  await expect(savedNote).toHaveCSS('border-top-style', 'solid');
  // Eine gespeicherte Notiz ist getönt wie ein Alias, nur zurückhaltender (5 statt 9 % Akzent).
  const noteTint = await savedNote.evaluate(note => {
    const probe = note.parentElement.appendChild(document.createElement('span'));
    probe.style.background = 'color-mix(in srgb, var(--pm-accent) 5%, var(--pm-app-surface))';
    const color = getComputedStyle(probe).backgroundColor;
    probe.remove();
    return color;
  });
  await expect(savedNote).toHaveCSS('background-color', noteTint);
  await savedNote.evaluate(note => Promise.all(note.getAnimations().map(animation => animation.finished)));
  expect((await savedNote.boundingBox()).width).toBeLessThan(availableWidth);

  await expectResize('.corr-note--full-width', ['width'], () => savedNote.click(), true);
  await noteInput.evaluate(input => Promise.all(input.getAnimations().map(animation => animation.finished)));
  expect((await noteInput.boundingBox()).width).toBeCloseTo(availableWidth, 0);
  await noteInput.clear();
  await noteHeading.click();
  await expect(noteButton).toHaveCSS('border-top-style', 'dashed');
  await expect(noteButton).toHaveCSS('background-color', 'rgba(0, 0, 0, 0)');
});

for (const [themeMode, fieldBackground] of [['light', 'rgb(251, 252, 253)'], ['dark', 'rgb(40, 53, 59)']]) {
  test(`the correspondent name editor uses the ${themeMode} form palette`, async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 1000 });
    await prepareWorkspace(page, { themeMode });

    await page.locator('.sidebar-item--correspondents').click();
    const workspace = page.locator('.panel-correspondents');
    await workspace.getByRole('tree').getByText('Stadtwerke Leipzig', { exact: true }).click();
    await workspace.getByRole('button', { name: 'Stadtwerke Leipzig', exact: true }).click();
    const nameInput = workspace.getByRole('textbox', { name: 'Name des Korrespondenten' });
    await expect(nameInput).toBeFocused();
    await expect(nameInput).toHaveCSS('background-color', fieldBackground);
    const selection = await nameInput.evaluate(input => {
      const style = getComputedStyle(input, '::selection');
      return {
        text: input.value.slice(input.selectionStart, input.selectionEnd),
        foreground: style.color,
        background: style.backgroundColor,
        textColor: getComputedStyle(input).color,
      };
    });
    expect(selection.text).toBe('Stadtwerke Leipzig');
    expect(selection.foreground).toBe(selection.textColor);
    expect(selection.background).not.toBe('rgba(0, 0, 0, 0)');
  });
}

test('the directory handles open document assignments and only offers short names outside collections', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  const { utility } = await prepareWorkspace(page);
  const correspondents = [
    { id: utilityId, name: 'Stadtwerke Leipzig', kind: 'organization' },
    { id: 'energy', name: 'Energie', kind: 'collection', short_name: 'Altbestand' },
    { id: 'untyped', name: 'Unsortierter Kontakt', kind: null },
  ];
  await page.route('**/api/correspondents?include_count=true', route => route.fulfill({ json: { items: correspondents } }));
  for (const item of correspondents) {
    await page.route(`**/api/correspondents/${item.id}/profile`, route => route.fulfill({
      json: { correspondent: item, document_count: 0, own_document_count: 0, members: [], activity: [], relations: [] },
    }));
  }
  await page.route(`**/api/correspondents/${utilityId}`, route => {
    Object.assign(correspondents[0], route.request().postDataJSON());
    return route.fulfill({ json: correspondents[0] });
  });
  const classificationUpdates = [];
  await page.route('**/api/correspondents/untyped', route => {
    const payload = route.request().postDataJSON();
    classificationUpdates.push(payload);
    Object.assign(correspondents[2], payload);
    return route.fulfill({ json: correspondents[2] });
  });
  const unassigned = [
    { document_id: 'unassigned1', title: 'Garantiebeleg', sender: 'Stadtwerke-Leipzig', document_type: 'Rechnung', document_date: '2026-05-20' },
    { document_id: 'unassignedNew', title: 'Teilnahmebestätigung', sender: 'Nordlicht Akademie' },
    { document_id: 'unassigned2', title: 'Privater Beleg' },
  ];
  const assignments = [];
  const newCorrespondents = [];
  const academy = { id: 'academy', name: 'Nordlicht Akademie' };
  await page.route('**/api/correspondents', route => {
    expect(route.request().method()).toBe('POST');
    newCorrespondents.push(route.request().postDataJSON());
    correspondents.push(academy);
    return route.fulfill({ json: academy });
  });
  await page.route('**/api/correspondents/unresolved?*', route => route.fulfill({ json: { items: unassigned } }));
  await page.route('**/api/documents/unassigned1', route => {
    expect(route.request().method()).toBe('PATCH');
    assignments.push(route.request().postDataJSON());
    unassigned.shift();
    return route.fulfill({ json: {} });
  });
  await page.route('**/api/documents/unassignedNew', route => {
    expect(route.request().method()).toBe('PATCH');
    assignments.push(route.request().postDataJSON());
    unassigned.shift();
    return route.fulfill({ json: {} });
  });
  await page.route('**/api/documents/unassigned*/file?*', route => {
    expect(new URL(route.request().url()).searchParams.get('role')).toBe('searchable');
    return route.fulfill({ contentType: 'application/pdf', body: syntheticDocumentPdf() });
  });
  await page.route('**/api/correspondents/unresolved/unassigned2/ignore', route => {
    expect(route.request().method()).toBe('POST');
    unassigned.shift();
    return route.fulfill({ json: { ok: true } });
  });

  const utilityGroup = page.locator('.doc-groups__group').filter({ hasText: utility.correspondent_name });
  await utilityGroup.locator('.doc-groups__heading').click();
  await utilityGroup.getByRole('button', { name: /^Jahresabrechnung Strom/ }).press('Enter');
  await page.getByRole('button', { name: 'Dokumentdetails öffnen', exact: true }).click();
  const drawerMeta = page.locator('.details-drawer__meta-line');
  const drawerSpacing = await drawerMeta.evaluate(element => {
    const { columnGap, rowGap, marginTop } = getComputedStyle(element);
    const type = element.querySelector('.details-drawer__meta-part--type');
    return { columnGap, rowGap, marginTop, inset: getComputedStyle(type).paddingInlineEnd };
  });
  await page.getByRole('button', { name: 'Zu Korrespondenten wechseln', exact: true }).click();

  const workspace = page.locator('.panel-correspondents');
  await expect(workspace.getByRole('heading', { name: 'Stadtwerke Leipzig', exact: true })).toBeVisible();
  const profileMeta = workspace.locator('.corr-profile__meta');
  await expect(profileMeta).toHaveCSS('column-gap', drawerSpacing.columnGap);
  await expect(profileMeta).toHaveCSS('row-gap', drawerSpacing.rowGap);
  await expect(profileMeta).toHaveCSS('margin-top', drawerSpacing.marginTop);
  await expect(profileMeta.getByText('0 Dokumente', { exact: true })).toHaveCSS('padding-inline-end', drawerSpacing.inset);
  const affiliations = workspace.getByRole('region', { name: 'Zugehörigkeiten', exact: true });
  const emptyAffiliation = affiliations.getByRole('button', { name: 'Zugehörigkeit hinzufügen', exact: true });
  const addAlias = workspace.getByRole('button', { name: 'Alias hinzufügen', exact: true });
  await expect(emptyAffiliation).toHaveCSS('border-radius', '999px');
  await expect(emptyAffiliation).toHaveCSS('border-top-style', 'dashed');
  expect((await emptyAffiliation.boundingBox()).height).toBe((await addAlias.boundingBox()).height);
  expect((await emptyAffiliation.boundingBox()).width).toBeLessThan((await affiliations.boundingBox()).width);
  await expect(affiliations.getByText('Noch keine Zugehörigkeiten.')).toHaveCount(0);
  await workspace.getByRole('button', { name: 'Kurzname hinzufügen', exact: true }).click();
  const shortNameDialog = page.getByRole('dialog').filter({ has: page.getByRole('heading', { name: 'Kurzname bearbeiten' }) });
  await shortNameDialog.getByRole('textbox', { name: 'Kurzname' }).fill('SW Leipzig');
  await shortNameDialog.getByRole('button', { name: 'Speichern' }).click();
  await expect(workspace.getByRole('button', { name: 'Kurzname bearbeiten: SW Leipzig' })).toHaveText('SW Leipzig');
  await expect(workspace.getByRole('heading', { name: 'Stadtwerke Leipzig', exact: true })).toBeVisible();
  await workspace.getByRole('textbox', { name: 'Korrespondenten durchsuchen' }).fill('SW Leipzig');
  await expect(workspace.getByRole('treeitem')).toHaveCount(1);
  await workspace.getByRole('textbox', { name: 'Korrespondenten durchsuchen' }).clear();
  await workspace.getByRole('tree').getByText('Energie', { exact: true }).click();
  await expect(workspace.getByRole('heading', { name: 'Energie', exact: true })).toBeVisible();
  await expect(workspace.getByRole('button', { name: /^Kurzname/ })).toHaveCount(0);
  await expect(workspace.getByText('Altbestand', { exact: true })).toHaveCount(0);
  const members = workspace.getByRole('region', { name: 'Mitglieder', exact: true });
  await members.getByRole('button', { name: 'Mitglied hinzufügen', exact: true }).click();
  await expect(members.getByText('Noch keine Mitglieder.')).toHaveCount(0);
  const connectionMenu = page.getByRole('dialog', { name: 'Verbindung hinzufügen' });
  await expect(connectionMenu.getByRole('button', { name: /SW Leipzig/ })).toBeVisible();
  await expect(connectionMenu.getByRole('button', { name: /Unsortierter Kontakt/ })).toHaveCount(0);
  await page.keyboard.press('Escape');
  await expect(connectionMenu).toBeHidden();

  const untyped = workspace.getByRole('treeitem').filter({ hasText: 'Unsortierter Kontakt' });
  await expect(untyped).toHaveAttribute('draggable', 'false');
  await untyped.click();
  const classification = workspace.getByRole('region', { name: 'Einordnung', exact: true });
  await expect(classification.getByText('Dieser Eintrag hat noch keinen Typ.')).toHaveCount(0);
  const typePlaceholder = classification.getByRole('button', { name: 'Typ festlegen', exact: true });
  await expect(typePlaceholder).toHaveCSS('border-top-style', 'dashed');
  await expect(typePlaceholder).toHaveCSS('background-color', 'rgba(0, 0, 0, 0)');
  const notePlaceholder = workspace.getByRole('button', { name: 'Notiz hinzufügen', exact: true });
  expect((await typePlaceholder.boundingBox()).height).toBe((await notePlaceholder.boundingBox()).height);
  expect((await typePlaceholder.boundingBox()).width).toBeLessThan((await classification.boundingBox()).width);
  await typePlaceholder.click();
  const kindDialog = page.getByRole('dialog', { name: 'Typ festlegen', exact: true });
  await kindDialog.getByRole('radio', { name: 'Organisation', exact: true }).check();
  await kindDialog.getByRole('button', { name: 'Typ übernehmen' }).click();
  await expect(classification).toHaveCount(0);
  await affiliations.getByRole('button', { name: 'Zugehörigkeit hinzufügen', exact: true }).click();
  await connectionMenu.getByRole('button', { name: 'Richtung tauschen' }).click();
  await expect(connectionMenu.getByRole('button', { name: /SW Leipzig/ })).toHaveCount(0);
  await connectionMenu.getByRole('button', { name: /Energie/ }).click();
  const collectionTile = affiliations.getByRole('button', { name: /^Energie/ });
  await expect(collectionTile).toBeVisible();
  expect(classificationUpdates).toEqual([{ kind: 'organization' }, { parent_id: 'energy' }]);
  const addAffiliation = affiliations.getByRole('button', { name: 'Zugehörigkeit hinzufügen', exact: true });
  await expect(addAffiliation).toHaveCSS('background-color', 'rgba(0, 0, 0, 0)');
  await expect(addAffiliation).toHaveCSS('border-radius', '8px');
  const [addBounds, tileBounds] = await Promise.all([
    addAffiliation.boundingBox(),
    affiliations.getByRole('listitem').filter({ has: page.getByRole('button', { name: /^Energie/ }) }).boundingBox(),
  ]);
  expect(addBounds.y).toBeCloseTo(tileBounds.y, 1);
  expect(addBounds.x).toBeGreaterThan(tileBounds.x + tileBounds.width);
  expect(addBounds.width).toBeCloseTo(tileBounds.width, 1);
  expect(addBounds.height).toBeCloseTo(tileBounds.height, 1);

  await collectionTile.click();
  // Neues Mitglied ohne Dokumente: Kachel sichtbar, aber nicht aufklappbar.
  await expect(members.getByRole('listitem').filter({ hasText: 'Unsortierter Kontakt' })).toBeVisible();
  await expect(members.getByRole('button', { name: /^Unsortierter Kontakt.*aufklappen$/ })).toHaveCount(0);
  await expect(members.getByRole('button', { name: 'Zuordnung von Unsortierter Kontakt lösen' })).toBeAttached();
  const addMember = members.getByRole('button', { name: 'Mitglied hinzufügen', exact: true });
  await expect(addMember).toHaveCSS('background-color', 'rgba(0, 0, 0, 0)');
  await expect(addMember).toHaveCSS('border-top-style', 'dashed');

  const tree = workspace.getByRole('tree', { name: 'Korrespondenten' });
  const unassignedGroup = tree.getByRole('group', { name: 'Ohne Korrespondent', exact: true });
  await expect(tree.getByRole('group').first()).toHaveAttribute('aria-label', 'Ohne Korrespondent');
  const inboxRow = unassignedGroup.getByRole('treeitem', { name: 'Ohne Korrespondent', exact: true });
  await expect(unassignedGroup.getByRole('treeitem')).toHaveCount(1);
  await expect(inboxRow.locator('.corr-inbox__count')).toHaveText('3');
  await expect(tree.getByRole('treeitem', { name: 'Garantiebeleg', exact: true })).toHaveCount(0);
  await expect(workspace.getByRole('button', { name: 'Dokumente ohne Korrespondenten', exact: true })).toHaveCount(0);
  await inboxRow.press('Enter');
  const review = workspace.getByRole('region', { name: 'Dokumente ohne Korrespondenten', exact: true });
  await expect(tree).toBeVisible();
  await expect(inboxRow).toHaveAttribute('aria-selected', 'true');
  // Eine Seite wie „Mögliche Doppelte“: eine Karte pro Dokument, keine große Vorschau, kein Streifen.
  await expect(review.getByRole('heading', { name: 'Ohne Korrespondent', level: 1 })).toBeVisible();
  await expect(review.getByText('3 Dokumente · zuordnen', { exact: true })).toBeVisible();
  await expect(review.locator('.assign-card')).toHaveCount(3);
  await expect(review.locator('.pdf-preview')).toHaveCount(0);
  await expect(review.getByRole('listbox', { name: 'Offene Dokumente' })).toHaveCount(0);
  const garantie = review.getByRole('listitem', { name: 'Garantiebeleg', exact: true });
  await expect(garantie.getByRole('heading', { name: 'Garantiebeleg', exact: true })).toBeVisible();
  await expect(garantie.locator('.assign-card__meta')).toContainText('Rechnung');
  await expect(garantie.locator('.assign-card__meta')).toContainText('20.05.2026');
  const correspondent = garantie.getByRole('combobox', { name: 'Korrespondent', exact: true });
  const suggestionChip = garantie.getByText('Vorschlag', { exact: true });
  await expect(suggestionChip).toBeVisible();
  await correspondent.fill('Energie');
  await page.getByRole('option').filter({ hasText: 'Energie' }).click();
  await expect(suggestionChip).toHaveCount(0);
  await correspondent.fill('Stadtwerke');
  await page.getByRole('option').filter({ hasText: 'SW Leipzig' }).click();
  await expect(suggestionChip).toBeVisible();

  await garantie.getByRole('button', { name: 'Weitere Aktionen für Garantiebeleg' }).click();
  await page.getByText('Absender als Alias übernehmen', { exact: true }).click();
  await expect(correspondent).toBeFocused();
  await expect(suggestionChip).toHaveCount(0);
  await expect(garantie.getByRole('button', { name: 'Alias übernehmen und zuordnen' })).toBeDisabled();
  await garantie.getByRole('button', { name: 'Abbrechen', exact: true }).click();
  await expect(garantie.locator('.pm-metadata-value')).toContainText('SW Leipzig');
  await expect(garantie.getByText(/Erkannter Absender|Vorschlag anhand/)).toHaveCount(0);
  await garantie.getByRole('button', { name: 'Zuordnen', exact: true }).click();
  await expect(garantie).toHaveCount(0);
  await expect(review.locator('.assign-card')).toHaveCount(2);

  const course = review.getByRole('listitem', { name: 'Teilnahmebestätigung', exact: true });
  await expect(course.locator('.pm-metadata-value')).toContainText('Nordlicht Akademie');
  await expect(course.getByText('Vorschlag', { exact: true })).toBeVisible();
  expect(newCorrespondents).toEqual([]);
  await course.getByRole('button', { name: 'Anlegen und zuordnen', exact: true }).click();
  await expect(course).toHaveCount(0);
  expect(newCorrespondents).toEqual([{ name: academy.name }]);
  const privateCard = review.getByRole('listitem', { name: 'Privater Beleg', exact: true });
  await expect(privateCard.getByText('Vorschlag', { exact: true })).toHaveCount(0);
  await expect(privateCard.getByRole('button', { name: 'Zuordnen', exact: true })).toBeDisabled();
  expect(assignments).toEqual([{ correspondent_id: utilityId }, { correspondent_id: academy.id }]);
  await expect(inboxRow.locator('.corr-inbox__count')).toHaveText('1');

  const remainingRow = inboxRow;
  await expect(remainingRow).toHaveAttribute('aria-selected', 'true');
  await page.setViewportSize({ width: 820, height: 1000 });
  await expect(tree).toBeHidden();
  await review.getByRole('button', { name: 'Korrespondenten', exact: true }).click();
  await expect(tree).toBeVisible();
  await expect(remainingRow).toBeFocused();
  await remainingRow.click();
  await expect(privateCard).toBeVisible();
  await privateCard.getByRole('button', { name: 'Weitere Aktionen für Privater Beleg' }).click();
  await page.getByText('Bewusst ohne Korrespondent', { exact: true }).click();
  await expect(review.getByRole('status')).toContainText('Keine offenen Zuordnungen.');
  await review.getByRole('button', { name: 'Korrespondenten', exact: true }).click();
  await expect(unassignedGroup).toHaveCount(0);
});

test('remembers open and closed groups across view changes, searches and reloads', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await prepareWorkspace(page);
  const group = name => page.locator('.doc-groups__group').filter({
    has: page.locator('.doc-groups__name', { hasText: name }),
  });
  const utility = group('Stadtwerke Leipzig');
  const unassigned = group('Ohne Korrespondent');
  await utility.locator('.doc-groups__heading').click();
  await unassigned.locator('.doc-groups__heading').click();
  await expect(unassigned.locator('.doc-groups__document')).toHaveCount(1);
  await page.getByRole('button', { name: 'Darstellung: Korrespondenten. Ändern', exact: true }).click();
  await page.getByRole('menuitemradio', { name: 'Liste', exact: true }).click();
  await expect(page.locator('.document-list__rows')).toBeVisible();
  await page.getByRole('button', { name: 'Darstellung: Liste. Ändern', exact: true }).click();
  await page.getByRole('menuitemradio', { name: 'Korrespondenten', exact: true }).click();
  await expect(utility.locator('.doc-groups__heading')).toHaveAttribute('aria-expanded', 'true');
  await expect(unassigned.locator('.doc-groups__heading')).toHaveAttribute('aria-expanded', 'true');
  await expect(utility.locator('.doc-groups__document')).toHaveCount(1);
  const search = page.getByRole('textbox', { name: 'Diese Dokumentliste durchsuchen', exact: true });
  await search.fill('Stadtwerke');
  await expect(page.locator('.doc-groups__group')).toHaveCount(1);
  await expect(utility.locator('.doc-groups__heading')).toHaveAttribute('aria-expanded', 'true');
  await search.fill('');
  await expect(page.locator('.doc-groups__group')).toHaveCount(3);
  await expect(unassigned.locator('.doc-groups__heading')).toHaveAttribute('aria-expanded', 'true');
  await utility.locator('.doc-groups__heading').click();
  await page.reload();
  await expect(utility.locator('.doc-groups__heading')).toHaveAttribute('aria-expanded', 'false');
  await expect(unassigned.locator('.doc-groups__heading')).toHaveAttribute('aria-expanded', 'true');
  await expect(unassigned.locator('.doc-groups__document')).toHaveCount(1);
  await unassigned.locator('.doc-groups__heading').click();
  await page.reload();
  await expect(page.locator('.doc-groups__heading[aria-expanded="false"]')).toHaveCount(3);
});

test('a group can retry loading and unassigned documents stay separate', async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await prepareWorkspace(page, { failUtilityOnce: true, themeMode: 'dark' });
  const utility = page.locator('.doc-groups__group').nth(1);
  await utility.locator('.doc-groups__heading').click();
  await expect(utility.getByRole('alert')).toContainText('Dokumente konnten nicht geladen werden.');
  await utility.getByRole('button', { name: 'Erneut versuchen', exact: true }).click();
  await expect(utility.locator('.doc-groups__document')).toHaveCount(1);
  const unassigned = page.locator('.doc-groups__group').last();
  await unassigned.locator('.doc-groups__heading').click();
  await expect(unassigned.locator('.doc-groups__title')).toHaveText('Garantiebeleg Kaffeemaschine');
  await page.locator('.doc-groups').screenshot({ path: testInfo.outputPath('correspondents-dark.png') });
});

test('search narrows groups and narrow view has no horizontal overflow', async ({ page }, testInfo) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.setViewportSize({ width: 1440, height: 900 });
  await prepareWorkspace(page);
  await page.getByRole('textbox', { name: 'Diese Dokumentliste durchsuchen', exact: true }).fill('Stadtwerke');
  await expect(page.locator('.doc-groups__group')).toHaveCount(1);
  await expect(page.locator('.doc-groups__name')).toHaveText('Stadtwerke Leipzig');
  await page.locator('.doc-groups__heading').click();
  await expect(page.locator('.doc-groups__document')).toHaveCount(1);
  expect(await page.locator('.doc-groups__reveal').evaluate(element => element.getAnimations().length)).toBe(0);
  // Exercise the narrow list column independently of the desktop workspace shell.
  await page.locator('.doc-groups').evaluate(element => { element.style.width = '320px'; });
  expect(await page.locator('.doc-groups').evaluate(element => element.clientWidth)).toBe(320);
  const overflow = await page.locator('.doc-groups').evaluate(element => element.scrollWidth > element.clientWidth);
  expect(overflow).toBe(false);
  await page.locator('.doc-groups').screenshot({ path: testInfo.outputPath('correspondents-narrow.png') });
});

test('new correspondent detects exact aliases and can add alternative spellings', async ({ page }) => {
  await prepareWorkspace(page);
  const correspondent = { id: utilityId, name: 'Wiker Autoservice', kind: 'organization', aliases: [{ id: 'old', alias: 'Wiker Werkstatt' }] };
  await page.route('**/api/correspondents?include_count=true', route => route.fulfill({ json: { items: [correspondent] } }));
  await page.route(`**/api/correspondents/${utilityId}/profile`, route => route.fulfill({ json: { correspondent, document_count: 0, members: [], activity: [], relations: [] } }));
  let savedAlias;
  await page.route(`**/api/correspondents/${utilityId}/aliases`, route => {
    savedAlias = route.request().postDataJSON().alias;
    return route.fulfill({ json: { ...correspondent, aliases: [...correspondent.aliases, { id: 'new', alias: savedAlias }] } });
  });
  await page.locator('.sidebar-item--correspondents').click();
  await page.getByRole('button', { name: 'Neuer Korrespondent', exact: true }).click();
  const dialog = page.getByRole('dialog');
  const name = dialog.getByRole('textbox', { name: 'Name', exact: true });
  await name.fill('Wiker Werkstatt');
  await expect(dialog.getByText('Dieser Name ist bereits vorhanden.', { exact: true })).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Anlegen', exact: true })).toBeDisabled();
  const matches = dialog.getByRole('region', { name: 'Vorhandene Korrespondenten', exact: true });
  await name.fill('Wiker Autoservice GmbH');
  await expect(matches.getByText('„Wiker Autoservice“ ist bereits vorhanden – nur die Rechtsform unterscheidet sich.', { exact: true })).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Trotzdem anlegen', exact: true })).toBeEnabled();
  await name.fill('Wiker-Auto-Service');
  await expect(matches.getByText('1 ähnlicher Eintrag vorhanden', { exact: true })).toBeVisible();
  await expect(matches.getByText('Organisation · 0 Dokumente', { exact: true })).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Trotzdem anlegen', exact: true })).toBeEnabled();
  await expect(name).toHaveAttribute('autocomplete', 'off');
  // Safari AutoFill: no <form> that records submitted values, no contact-like field name.
  await expect(name).toHaveAttribute('name', 'pm-correspondent-search');
  await expect(dialog.locator('form')).toHaveCount(0);
  // Matches sit directly below the name in a single narrow column.
  const nameBox = await name.boundingBox();
  const matchesBox = await matches.boundingBox();
  expect(matchesBox.y).toBeGreaterThan(nameBox.y);
  expect(Math.abs(matchesBox.x - (await dialog.locator('.corr-create .v-field').first().boundingBox()).x)).toBeLessThan(2);
  expect((await dialog.locator('.corr-create-dialog').boundingBox()).width).toBeLessThanOrEqual(520);
  // Organisations can only belong to collections; without any the link stays away.
  const parentLink = dialog.getByRole('button', { name: 'Gehört zu …', exact: true });
  await expect(parentLink).toHaveCount(0);
  await dialog.getByRole('button', { name: 'Person', exact: true }).click();
  await expect(dialog.getByRole('combobox', { name: 'Gehört zu', exact: true })).toHaveCount(0);
  await parentLink.click();
  await expect(dialog.getByRole('combobox', { name: 'Gehört zu', exact: true })).toBeVisible();
  await page.getByRole('option', { name: 'Wiker Autoservice' }).click();
  await dialog.getByRole('button', { name: 'Organisation', exact: true }).click();
  await expect(name).toHaveValue('Wiker-Auto-Service');
  await page.setViewportSize({ width: 420, height: 900 });
  await expect(matches).toBeVisible();
  await dialog.getByRole('button', { name: 'Als Alias zu Wiker Autoservice hinzufügen', exact: true }).click();
  await expect(dialog).toBeHidden();
  expect(savedAlias).toBe('Wiker-Auto-Service');
});

test('enter in the name field creates the correspondent without a form submit', async ({ page }) => {
  await prepareWorkspace(page);
  await page.route('**/api/correspondents?include_count=true', route => route.fulfill({ json: { items: [] } }));
  let created;
  await page.route('**/api/correspondents', route => {
    if (route.request().method() !== 'POST') return route.fallback();
    created = route.request().postDataJSON();
    return route.fulfill({ json: { id: 'new-corr', name: created.name, kind: created.kind || 'organization', aliases: [] } });
  });
  await page.locator('.sidebar-item--correspondents').click();
  await page.getByRole('button', { name: 'Neuer Korrespondent', exact: true }).click();
  const dialog = page.getByRole('dialog');
  const name = dialog.getByRole('textbox', { name: 'Name', exact: true });
  await name.fill('Neue Firma');
  const shortName = dialog.getByRole('textbox', { name: 'Kurzname (optional)', exact: true });
  await expect(shortName).toHaveValue('');
  await name.fill('Neue Firma GmbH');
  await expect(shortName).toHaveValue('Neue Firma');
  await expect(dialog.getByText('Vorschlag ohne Rechtsform GmbH', { exact: true })).toBeVisible();
  await name.press('Enter');
  await expect.poll(() => created?.name).toBe('Neue Firma GmbH');
  expect(created.short_name).toBe('Neue Firma');
});

test('the short name can be edited, cleared or set for persons', async ({ page }) => {
  await prepareWorkspace(page);
  await page.route('**/api/correspondents?include_count=true', route => route.fulfill({ json: { items: [] } }));
  const created = [];
  await page.route('**/api/correspondents', route => {
    if (route.request().method() !== 'POST') return route.fallback();
    const body = route.request().postDataJSON();
    created.push(body);
    return route.fulfill({ json: { id: `new-${created.length}`, name: body.name, kind: body.kind, aliases: [] } });
  });
  await page.locator('.sidebar-item--correspondents').click();
  const open = async () => {
    await page.getByRole('button', { name: 'Neuer Korrespondent', exact: true }).click();
    return page.getByRole('dialog');
  };
  let dialog = await open();
  const shortName = () => dialog.getByRole('textbox', { name: 'Kurzname (optional)', exact: true });
  await dialog.getByRole('textbox', { name: 'Name', exact: true }).fill('Muster Versicherung AG');
  await expect(shortName()).toHaveValue('Muster Versicherung');
  // Clearing keeps the full name visible: no short name is stored.
  await shortName().fill('');
  await dialog.getByRole('textbox', { name: 'Name', exact: true }).fill('Muster Versicherung SE');
  await expect(shortName()).toHaveValue('');
  await dialog.getByRole('button', { name: 'Anlegen', exact: true }).click();
  await expect.poll(() => created.length).toBe(1);
  expect(created[0]).toMatchObject({ name: 'Muster Versicherung SE', kind: 'organization', short_name: null });

  dialog = await open();
  await dialog.getByRole('button', { name: 'Person', exact: true }).click();
  await dialog.getByRole('textbox', { name: 'Vorname', exact: true }).fill('Erika');
  await dialog.getByRole('textbox', { name: 'Nachname', exact: true }).fill('Mustermann');
  await shortName().fill('Oma');
  await dialog.getByRole('button', { name: 'Anlegen', exact: true }).click();
  await expect.poll(() => created.length).toBe(2);
  expect(created[1]).toMatchObject({ kind: 'person', first_name: 'Erika', last_name: 'Mustermann', short_name: 'Oma' });

  dialog = await open();
  await dialog.getByRole('button', { name: 'Sammlung', exact: true }).click();
  await expect(shortName()).toHaveCount(0);
});

test('the duplicates tile lists likely pairs and merges into the entry with more documents', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await prepareWorkspace(page);
  const small = { id: clubId, name: 'Vodafone', kind: 'organization', usage_count: 2, aliases: [], notes: 'Kundennr. 42' };
  const large = { id: utilityId, name: 'Vodafone GmbH', kind: 'organization', usage_count: 12, aliases: [] };
  const other = { id: '30000000-0000-4000-8000-000000000009', name: 'Vodafone Kabel', kind: 'organization', usage_count: 1, aliases: [] };
  let items = [small, large, other];
  let mergeRequest;
  await page.route('**/api/correspondents?include_count=true', route => route.fulfill({ json: { items } }));
  for (const entry of [small, large, other]) {
    await page.route(`**/api/correspondents/${entry.id}/profile`, route => route.fulfill({
      json: { correspondent: entry, document_count: entry.usage_count, own_document_count: entry.usage_count, members: [], activity: [], relations: [] },
    }));
  }
  await page.route(`**/api/correspondents/*/merge`, route => {
    mergeRequest = { target: route.request().url().split('/').at(-2), ...route.request().postDataJSON() };
    const merged = { ...large, usage_count: 14, aliases: [{ id: 'alias-1', alias: 'Vodafone' }] };
    items = [merged, other];
    return route.fulfill({ json: { correspondent: merged, documents: 2, aliases: 1, matchers: 0, relations: 0, members: 0, notes: 0 } });
  });

  await page.locator('.sidebar-item--correspondents').click();
  const workspace = page.locator('.panel-correspondents');
  const tile = workspace.getByRole('treeitem', { name: 'Mögliche Doppelte', exact: true });
  await expect(tile.locator('.corr-inbox__count')).toHaveText('1');
  await tile.click();
  await expect(tile).toHaveAttribute('aria-selected', 'true');
  const panel = workspace.getByRole('region', { name: 'Mögliche Doppelte', exact: true });
  const pairs = panel.getByRole('list', { name: 'Paare' }).getByRole('listitem');
  await expect(pairs).toHaveCount(1);
  await expect(pairs.first()).toContainText('Nur die Rechtsform unterscheidet sich');
  await expect(panel).not.toContainText('Vodafone Kabel');
  await pairs.first().getByRole('button', { name: 'Vodafone und Vodafone GmbH zusammenführen' }).click();

  const dialog = page.getByRole('dialog');
  await expect(dialog.getByRole('combobox', { name: 'Zusammenführen mit' })).toBeVisible();
  const keep = dialog.getByRole('radiogroup', { name: 'Bleibt erhalten', exact: true });
  await expect(keep.getByRole('radio', { name: /Vodafone GmbH/ })).toHaveAttribute('aria-checked', 'true');
  await expect(dialog.getByText('2 Dokumente von „Vodafone“ werden „Vodafone GmbH“ zugeordnet.', { exact: true })).toBeVisible();
  await expect(dialog.getByText('Die Notiz von „Vodafone“ wird angehängt.', { exact: true })).toBeVisible();
  await expect(dialog.getByText('„Vodafone“ wird danach gelöscht. Das lässt sich nicht rückgängig machen.', { exact: true })).toBeVisible();
  // Switching sides swaps the summary.
  await keep.getByRole('radio', { name: /^Vodafone 2 Dokumente/ }).click();
  await expect(dialog.getByText('12 Dokumente von „Vodafone GmbH“ werden „Vodafone“ zugeordnet.', { exact: true })).toBeVisible();
  await keep.getByRole('radio', { name: /Vodafone GmbH/ }).click();
  await dialog.getByRole('button', { name: 'Zusammenführen', exact: true }).click();

  await expect(dialog).toBeHidden();
  expect(mergeRequest).toEqual({ target: utilityId, source_id: clubId });
  await expect(workspace.getByRole('tree').getByText('Vodafone', { exact: true })).toHaveCount(0);
  // The duplicates view stays open and is now empty; the tile disappears.
  await expect(panel.getByText('Keine möglichen Doppelten.')).toBeVisible();
  await expect(tile).toHaveCount(0);
});

test('a pair marked as no duplicate stays hidden', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await prepareWorkspace(page);
  const items = [
    { id: clubId, name: 'Müller', kind: 'organization', usage_count: 1, aliases: [] },
    { id: utilityId, name: 'Müller GmbH', kind: 'organization', usage_count: 2, aliases: [] },
  ];
  await page.route('**/api/correspondents?include_count=true', route => route.fulfill({ json: { items } }));
  let patch;
  await page.route('**/api/settings', route => {
    if (route.request().method() !== 'PATCH') return route.fallback();
    patch = route.request().postDataJSON();
    return route.fulfill({ json: { ui: { start_view: 'all', theme_mode: 'light', ...patch.ui }, retention: { enabled: false } } });
  });
  await page.locator('.sidebar-item--correspondents').click();
  const workspace = page.locator('.panel-correspondents');
  const tile = workspace.getByRole('treeitem', { name: 'Mögliche Doppelte', exact: true });
  await tile.click();
  const panel = workspace.getByRole('region', { name: 'Mögliche Doppelte', exact: true });
  await panel.getByRole('button', { name: 'Müller und Müller GmbH: kein Doppel' }).click();
  await expect.poll(() => patch).toEqual({ ui: { correspondent_duplicate_dismissals: [[clubId, utilityId].sort().join('|')] } });
  await expect(panel.getByText('Keine möglichen Doppelten.')).toBeVisible();
  await expect(tile).toHaveCount(0);

  // Ausgeblendete Paare lassen sich ansehen und wieder anzeigen.
  await panel.getByRole('button', { name: 'Ausgeblendete Paare (1)' }).click();
  await expect(panel.getByText('1 Paar · als „Kein Doppel“ markiert')).toBeVisible();
  await expect(panel.getByRole('button', { name: 'Aufräumen …' })).toHaveCount(0);
  await panel.getByRole('button', { name: 'Müller und Müller GmbH wieder anzeigen' }).click();
  await expect.poll(() => patch).toEqual({ ui: { correspondent_duplicate_dismissals: [] } });
  await expect(panel.getByText('Keine ausgeblendeten Paare.')).toBeVisible();
  await panel.getByRole('button', { name: 'Offene anzeigen' }).click();
  await expect(panel.getByRole('button', { name: 'Müller und Müller GmbH: kein Doppel' })).toBeVisible();

  // „Aufräumen …“ öffnet den vorhandenen Aufräumen-Dialog.
  await panel.getByRole('button', { name: 'Aufräumen …' }).click();
  await expect(page.getByRole('dialog').filter({ hasText: 'Aufräumen' })).toBeVisible();
});

test('a card is assigned with the keyboard shortcut and a new spelling can be kept as alias', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await prepareWorkspace(page);
  const utility = { id: utilityId, name: 'Stadtwerke Leipzig', kind: 'organization', aliases: [] };
  await page.route('**/api/correspondents?include_count=true', route => route.fulfill({ json: { items: [utility] } }));
  let unassigned = [
    { document_id: 'bulk1', title: 'Abschlag Januar', sender: 'SWL Energie' },
    { document_id: 'bulk2', title: 'Abschlag Februar', sender: 'SWL Energie' },
    { document_id: 'bulk3', title: 'Notizzettel' },
  ];
  let hiddenDocs = [{ document_id: 'ignored1', title: 'Werbeprospekt' }];
  const restored = [];
  await page.route('**/api/correspondents/unresolved?*', route => {
    const hidden = new URL(route.request().url()).searchParams.get('hidden') === 'true';
    return route.fulfill({ json: { items: hidden ? hiddenDocs : unassigned } });
  });
  await page.route('**/api/correspondents/unresolved/*/ignore', route => {
    if (route.request().method() !== 'DELETE') return route.fallback();
    const id = new URL(route.request().url()).pathname.split('/').at(-2);
    restored.push(id);
    hiddenDocs = hiddenDocs.filter(doc => doc.document_id !== id);
    return route.fulfill({ json: { ok: true } });
  });
  const patched = [];
  await page.route('**/api/documents/bulk*', route => {
    if (route.request().method() !== 'PATCH') return route.fallback();
    const id = new URL(route.request().url()).pathname.split('/').at(-1);
    patched.push([id, route.request().postDataJSON().correspondent_id]);
    unassigned = unassigned.filter(item => item.document_id !== id);
    return route.fulfill({ json: {} });
  });
  await page.route('**/api/documents/bulk*/file?*', route => route.fulfill({ contentType: 'application/pdf', body: syntheticDocumentPdf() }));
  let alias;
  await page.route(`**/api/correspondents/${utilityId}/aliases`, route => {
    alias = route.request().postDataJSON().alias;
    return route.fulfill({ json: { ...utility, aliases: [{ id: 'a1', alias }] } });
  });

  await page.locator('.sidebar-item--correspondents').click();
  const workspace = page.locator('.panel-correspondents');
  await workspace.getByRole('treeitem', { name: 'Ohne Korrespondent', exact: true }).click();
  const review = workspace.getByRole('region', { name: 'Dokumente ohne Korrespondenten', exact: true });
  // Kopf: Sammelaktion für eindeutige Vorschläge – „SWL Energie“ passt noch zu keinem Eintrag.
  await expect(review.getByRole('button', { name: 'Alle Vorschläge übernehmen: Keine Vorschläge vorhanden' })).toBeDisabled();
  // Ausgeblendete ansehen und zurückholen.
  await review.getByRole('button', { name: 'Ausgeblendete (1)' }).click();
  await expect(review.getByText('1 Dokument · bewusst ohne Korrespondent')).toBeVisible();
  await review.getByRole('button', { name: 'Werbeprospekt zurückholen' }).click();
  await expect.poll(() => restored).toEqual(['ignored1']);
  await expect(review.getByText('Nichts ausgeblendet.')).toBeVisible();
  await review.getByRole('button', { name: 'Offene anzeigen' }).click();
  // Ohne Ausgeblendete bleibt der Button sichtbar, aber ausgegraut.
  await expect(review.getByRole('button', { name: 'Ausgeblendete (0)' })).toBeDisabled();

  const january = review.getByRole('listitem', { name: 'Abschlag Januar', exact: true });
  // Keine Mehrfachauswahl: jede Karte wird für sich zugeordnet.
  await expect(review.getByRole('checkbox')).toHaveCount(0);

  const correspondent = january.getByRole('combobox', { name: 'Korrespondent', exact: true });
  await correspondent.fill('Stadtwerke');
  await page.getByRole('option').filter({ hasText: 'Stadtwerke Leipzig' }).click();
  await expect(january.getByRole('button', { name: 'Zuordnen', exact: true })).toBeEnabled();
  await page.keyboard.press('ControlOrMeta+Enter');

  await expect.poll(() => patched).toEqual([['bulk1', utilityId]]);
  await expect(january).toHaveCount(0);
  await expect(review.locator('.assign-card')).toHaveCount(2);
  await expect(review.getByRole('listitem', { name: 'Abschlag Februar', exact: true })).toBeFocused();
  const toast = page.getByText('Dokument zugeordnet. „SWL Energie“ als Schreibweise von Stadtwerke Leipzig merken?');
  await expect(toast).toBeVisible();
  await page.getByRole('button', { name: 'Als Alias merken' }).click();
  await expect.poll(() => alias).toBe('SWL Energie');

  // Mit dem neuen Alias passt „Abschlag Februar“ eindeutig: die Sammelaktion übernimmt ihn.
  const bulk = review.getByRole('button', { name: 'Alle Vorschläge übernehmen (1)' });
  await expect(bulk).toBeVisible();
  await bulk.click();
  const dialog = page.getByRole('dialog').filter({ hasText: 'Alle Vorschläge übernehmen?' });
  await expect(dialog.getByText('Abschlag Februar')).toBeVisible();
  await expect(dialog.getByText('Stadtwerke Leipzig', { exact: true })).toBeVisible();
  await dialog.getByRole('button', { name: '1 Dokument zuordnen' }).click();
  await expect.poll(() => patched).toEqual([['bulk1', utilityId], ['bulk2', utilityId]]);
  await expect(review.getByRole('listitem', { name: 'Abschlag Februar', exact: true })).toHaveCount(0);

  // Das Vorschaubild öffnet eine große Vorschau als Overlay – nicht im Dokumentbereich.
  const thumb = review.getByRole('button', { name: 'Notizzettel groß anzeigen' });
  await thumb.click();
  const overlay = page.getByRole('region', { name: 'Vorschau: Notizzettel' });
  await expect(overlay).toBeVisible();
  // Nur über dem rechten Bereich: die Liste links bleibt frei.
  const [overlayBox, reviewBox] = await Promise.all([overlay.boundingBox(), review.boundingBox()]);
  expect(overlayBox.x).toBeGreaterThanOrEqual(reviewBox.x - 1);
  expect(overlayBox.width).toBeLessThanOrEqual(reviewBox.width + 1);
  await expect(overlay.locator('.pdf-preview__viewer--ready')).toBeVisible({ timeout: 10000 });
  await expect(review).toBeVisible();
  await expect(page.locator('.details-drawer__subtitle')).toHaveCount(0);
  await page.keyboard.press('Escape');
  await expect(overlay).toHaveCount(0);
  await expect(thumb).toBeFocused();
});

test('open documents prefer existing correspondents found in the text and offer similar ones', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await prepareWorkspace(page);
  const items = [
    { id: 'peters', name: 'Praxis Fr. Peters', kind: 'organization', aliases: [] },
    { id: 'hotel', name: 'Hotel Bürgerhof', kind: 'organization', aliases: [] },
    { id: 'netz', name: 'Stadtwerke Kiel Netz', kind: 'organization', aliases: [] },
    { id: 'ploen', name: 'Stadtwerke Plön', kind: 'organization', aliases: [] },
  ];
  await page.route('**/api/correspondents?include_count=true', route => route.fulfill({ json: { items } }));
  const suggestRequests = [];
  await page.route('**/api/correspondents/unresolved?*', route => {
    const params = new URL(route.request().url()).searchParams;
    if (params.get('hidden') === 'true') return route.fulfill({ json: { items: [] } });
    suggestRequests.push(params.get('suggest'));
    return route.fulfill({ json: { items: [
      {
        document_id: 'rx1', title: 'Privatrezept', sender: 'Dr. med. Andrea',
        suggestion: { correspondent_id: 'peters', name: 'Praxis Fr. Peters', matched_by: 'surname' }, similar: [],
      },
      {
        document_id: 'hb1', title: 'Rechnung Hotel', sender: 'Hotel Börgerhof', suggestion: null,
        similar: [{ correspondent_id: 'hotel', name: 'Hotel Bürgerhof', matched_by: 'similar' }],
      },
      {
        document_id: 'sw1', title: 'Abschlag Strom', sender: 'Stadtwerke Netz Kiel GmbH',
        suggestion: { correspondent_id: 'netz', name: 'Stadtwerke Kiel Netz', matched_by: 'similar' },
        similar: [{ correspondent_id: 'ploen', name: 'Stadtwerke Plön', matched_by: 'similar' }],
      },
    ] } });
  });

  await page.locator('.sidebar-item--correspondents').click();
  const workspace = page.locator('.panel-correspondents');
  await workspace.getByRole('treeitem', { name: 'Ohne Korrespondent', exact: true }).click();
  const review = workspace.getByRole('region', { name: 'Dokumente ohne Korrespondenten', exact: true });
  expect(suggestRequests).toContain('true');
  // Erst Dokumente mit vorhandenem Vorschlag, dann die neu anzulegenden.
  await expect(review.locator('.assign-card__title')).toHaveText(['Privatrezept', 'Abschlag Strom', 'Rechnung Hotel']);

  // Der im Dokument genannte, vorhandene Korrespondent wird vorgeschlagen – kein Anlegen.
  const rx = review.getByRole('listitem', { name: 'Privatrezept', exact: true });
  await expect(rx.locator('.pm-metadata-value')).toContainText('Praxis Fr. Peters');
  await expect(rx.locator('.assign-card__suggestion')).toHaveAttribute('title', 'Praxis Fr. Peters – Name im Dokument genannt');
  await expect(rx.getByRole('button', { name: 'Zuordnen', exact: true })).toBeEnabled();
  await expect(rx.getByRole('button', { name: 'Anlegen und zuordnen' })).toHaveCount(0);
  await expect(review.getByRole('button', { name: 'Alle Vorschläge übernehmen (2)' })).toBeEnabled();

  // Nur Namensähnlichkeit: der ähnlichste vorhandene wird mutig vorgeschlagen, weitere als Alternative.
  const power = review.getByRole('listitem', { name: 'Abschlag Strom', exact: true });
  await expect(power.locator('.pm-metadata-value')).toContainText('Stadtwerke Kiel Netz');
  await expect(power.locator('.assign-card__suggestion')).toHaveAttribute('title', 'Stadtwerke Kiel Netz – Name ähnlich zum erkannten Absender');
  await expect(power.getByRole('button', { name: 'Anlegen und zuordnen' })).toHaveCount(0);
  const alternatives = power.getByRole('group', { name: 'Alternativ:' });
  await expect(alternatives.getByRole('button')).toHaveText(['Stadtwerke Plön']);
  await review.getByRole('button', { name: 'Alle Vorschläge übernehmen (2)' }).click();
  const bulkDialog = page.getByRole('dialog').filter({ hasText: 'Alle Vorschläge übernehmen?' });
  await expect(bulkDialog.locator('.assign__bulk-guess')).toHaveCount(1);
  await expect(bulkDialog.locator('li').filter({ hasText: 'Abschlag Strom' }).locator('.assign__bulk-guess')).toHaveText('ähnlich');
  await bulkDialog.getByRole('button', { name: 'Abbrechen' }).click();
  await expect(bulkDialog).toHaveCount(0);

  // Nur Ähnliches gefunden: Anlegen bleibt möglich, das Vorhandene steht als Hinweis daneben.
  const hotel = review.getByRole('listitem', { name: 'Rechnung Hotel', exact: true });
  await expect(hotel.getByRole('button', { name: 'Anlegen und zuordnen' })).toBeVisible();
  const similar = hotel.getByRole('group', { name: 'Ähnlich vorhanden:' });
  await similar.getByRole('button', { name: 'Vorhandenen Korrespondenten wählen: Hotel Bürgerhof' }).click();
  await expect(hotel.locator('.pm-metadata-value')).toContainText('Hotel Bürgerhof');
  await expect(hotel.getByRole('button', { name: 'Zuordnen', exact: true })).toBeEnabled();
  await expect(similar).toHaveCount(0);
});

test('a successful assignment checks the card, flies the document to its correspondent and fills the progress', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await prepareWorkspace(page);
  const utility = { id: utilityId, name: 'Stadtwerke Leipzig', kind: 'organization', aliases: [] };
  await page.route('**/api/correspondents?include_count=true', route => route.fulfill({ json: { items: [utility] } }));
  let unassigned = [
    { document_id: 'bulk1', title: 'Abschlag Januar', sender: 'Stadtwerke Leipzig' },
    { document_id: 'bulk2', title: 'Abschlag Februar', sender: 'Stadtwerke Leipzig' },
  ];
  await page.route('**/api/correspondents/unresolved?*', route => {
    const hidden = new URL(route.request().url()).searchParams.get('hidden') === 'true';
    return route.fulfill({ json: { items: hidden ? [] : unassigned } });
  });
  await page.route('**/api/documents/bulk*', route => {
    if (route.request().method() !== 'PATCH') return route.fallback();
    const id = new URL(route.request().url()).pathname.split('/').at(-1);
    unassigned = unassigned.filter(item => item.document_id !== id);
    return route.fulfill({ json: {} });
  });

  await page.locator('.sidebar-item--correspondents').click();
  const workspace = page.locator('.panel-correspondents');
  await workspace.getByRole('treeitem', { name: 'Ohne Korrespondent', exact: true }).click();
  const review = workspace.getByRole('region', { name: 'Dokumente ohne Korrespondenten', exact: true });
  const target = workspace.locator(`[data-correspondent-id="${utilityId}"]`);
  await expect(target).toBeVisible();
  await expect(review.getByRole('progressbar')).toHaveCount(0);

  const january = review.getByRole('listitem', { name: 'Abschlag Januar', exact: true });
  await january.getByRole('button', { name: 'Zuordnen', exact: true }).click();
  // Erfolg: Karte bestätigt, das Vorschaubild fliegt zur Zeile links, die aufleuchtet.
  await expect(january).toHaveClass(/is-success/);
  await expect(january.getByRole('button', { name: 'Zugeordnet' })).toBeVisible();
  await expect(page.locator('.pm-assign-flight')).toHaveCount(1);
  await expect.poll(() => target.evaluate(row => row.getAnimations().length)).toBeGreaterThan(0);
  await expect(page.locator('.pm-assign-flight')).toHaveCount(0);
  await expect(january).toHaveCount(0);
  await expect(review.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '50');

  // Zuletzt: alles erledigt, der leere Zustand feiert kurz.
  const february = review.getByRole('listitem', { name: 'Abschlag Februar', exact: true });
  await february.getByRole('button', { name: 'Zuordnen', exact: true }).click();
  await expect(february).toHaveCount(0);
  await expect(review.locator('.assign__done--celebrate')).toBeVisible();
  await expect(review.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '100');
});

test('with reduced motion an assignment skips the flight', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await prepareWorkspace(page);
  const utility = { id: utilityId, name: 'Stadtwerke Leipzig', kind: 'organization', aliases: [] };
  await page.route('**/api/correspondents?include_count=true', route => route.fulfill({ json: { items: [utility] } }));
  let unassigned = [{ document_id: 'bulk1', title: 'Abschlag Januar', sender: 'Stadtwerke Leipzig' }];
  await page.route('**/api/correspondents/unresolved?*', route => route.fulfill({ json: { items: unassigned } }));
  await page.route('**/api/documents/bulk*', route => {
    if (route.request().method() !== 'PATCH') return route.fallback();
    unassigned = [];
    return route.fulfill({ json: {} });
  });
  await page.locator('.sidebar-item--correspondents').click();
  const workspace = page.locator('.panel-correspondents');
  await workspace.getByRole('treeitem', { name: 'Ohne Korrespondent', exact: true }).click();
  const review = workspace.getByRole('region', { name: 'Dokumente ohne Korrespondenten', exact: true });
  const flights = [];
  await page.exposeFunction('noteFlight', () => flights.push(1));
  await page.evaluate(() => new MutationObserver(records => {
    if (records.some(record => [...record.addedNodes].some(node => node.classList?.contains('pm-assign-flight')))) window.noteFlight();
  }).observe(document.body, { childList: true, subtree: true }));
  await review.getByRole('listitem', { name: 'Abschlag Januar', exact: true }).getByRole('button', { name: 'Zuordnen', exact: true }).click();
  await expect(review.getByRole('listitem', { name: 'Abschlag Januar', exact: true })).toHaveCount(0);
  expect(flights).toEqual([]);
  await expect(review.locator('.assign__done--celebrate')).toHaveCount(0);
});

test('cleanup fills in short names and deletes empty entries', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await prepareWorkspace(page);
  let items = [
    { id: utilityId, name: 'Vodafone GmbH', kind: 'organization', usage_count: 12, aliases: [] },
    { id: clubId, name: 'Vodafone', kind: 'organization', usage_count: 3, aliases: [] },
    { id: 'empty-1', name: 'Alte Hausverwaltung', kind: 'organization', usage_count: 0, aliases: [] },
    { id: 'empty-2', name: 'Testkontakt', kind: null, usage_count: 0, aliases: [] },
  ];
  await page.route('**/api/correspondents?include_count=true', route => route.fulfill({ json: { items } }));
  const patches = [];
  const deletes = [];
  await page.route(/\/api\/correspondents\/[^/?]+$/, route => {
    const id = new URL(route.request().url()).pathname.split('/').at(-1);
    if (route.request().method() === 'PATCH') {
      const body = route.request().postDataJSON();
      patches.push([id, body]);
      items = items.map(item => (item.id === id ? { ...item, ...body } : item));
      return route.fulfill({ json: items.find(item => item.id === id) });
    }
    if (route.request().method() === 'DELETE') {
      deletes.push(id);
      items = items.filter(item => item.id !== id);
      return route.fulfill({ json: { ok: true } });
    }
    return route.fallback();
  });

  await page.locator('.sidebar-item--correspondents').click();
  const cleanupButton = page.getByRole('button', { name: 'Aufräumen: 3 Vorschläge', exact: true });
  await cleanupButton.click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByRole('list', { name: 'Mögliche Doppelte' })).toHaveCount(0);

  const shortNames = dialog.getByRole('list', { name: 'Kurznamen nachtragen' });
  await expect(shortNames.getByRole('checkbox', { name: 'Kurzname Vodafone für Vodafone GmbH' })).toBeChecked();
  const shortCheckbox = shortNames.getByRole('checkbox');
  await shortCheckbox.uncheck();
  await expect(shortCheckbox).not.toBeChecked();
  await expect(dialog.getByRole('button', { name: '0 Kurznamen übernehmen' })).toBeDisabled();
  await shortCheckbox.focus();
  await page.keyboard.press('Space');
  await expect(shortCheckbox).toBeChecked();
  await dialog.getByRole('button', { name: '1 Kurzname übernehmen' }).click();
  await expect.poll(() => patches).toEqual([[utilityId, { short_name: 'Vodafone' }]]);
  await expect(shortNames).toHaveCount(0);

  const empties = dialog.getByRole('list', { name: 'Ohne Dokumente' });
  await expect(empties.getByRole('checkbox')).toHaveCount(2);
  const emptyCheckbox = empties.getByRole('checkbox', { name: 'Alte Hausverwaltung löschen', exact: true });
  await emptyCheckbox.check();
  await expect(emptyCheckbox).toBeChecked();
  await dialog.getByRole('button', { name: '1 Eintrag löschen …' }).click();
  await empties.getByText('Alte Hausverwaltung', { exact: true }).click();
  await expect(emptyCheckbox).not.toBeChecked();
  await expect(dialog.getByRole('button', { name: 'Löschen …', exact: true })).toBeDisabled();
  await dialog.getByRole('button', { name: 'Alle auswählen', exact: true }).click();
  await dialog.getByRole('button', { name: '2 Einträge löschen …' }).click();
  expect(deletes).toEqual([]);
  await dialog.getByRole('button', { name: '2 Einträge endgültig löschen' }).click();
  await expect.poll(() => deletes.sort()).toEqual(['empty-1', 'empty-2']);
  await expect(empties).toHaveCount(0);

  await dialog.getByRole('button', { name: 'Fertig', exact: true }).click();
  await expect(dialog).toBeHidden();
  await expect(cleanupButton).toHaveCount(0);
});

test('choosing a collection or organisation offers the more specific members of the document', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await prepareWorkspace(page);
  const items = [
    { id: 'bank', name: 'Bank', kind: 'collection', aliases: [] },
    { id: 'sparkasse', name: 'Förde Sparkasse AöR', short_name: 'Förde Sparkasse', kind: 'organization', parent_id: 'bank', aliases: [] },
    { id: 'volksbank', name: 'Volksbank', kind: 'organization', parent_id: 'bank', aliases: [] },
    { id: 'praxis', name: 'Praxis am Markt', kind: 'organization', aliases: [] },
    { id: 'berger', name: 'Anna Berger', kind: 'person', parent_id: 'praxis', aliases: [] },
  ];
  await page.route('**/api/correspondents?include_count=true', route => route.fulfill({ json: { items } }));
  await page.route('**/api/correspondents/unresolved?*', route => route.fulfill({ json: { items: [{ document_id: 'refine1', title: 'Kontoauszug März' }] } }));
  await page.route('**/api/documents/refine1/file?*', route => route.fulfill({ contentType: 'application/pdf', body: syntheticDocumentPdf() }));
  const requests = [];
  await page.route('**/api/correspondents/*/refinements?*', route => {
    const url = new URL(route.request().url());
    const id = url.pathname.split('/').at(-2);
    requests.push([id, url.searchParams.get('document_id')]);
    const byId = {
      bank: [{ ...items[1], mentioned: true }, { ...items[2], mentioned: false }],
      praxis: [{ ...items[4], mentioned: true }],
    };
    return route.fulfill({ json: { items: byId[id] || [] } });
  });

  await page.locator('.sidebar-item--correspondents').click();
  const workspace = page.locator('.panel-correspondents');
  await workspace.getByRole('treeitem', { name: 'Ohne Korrespondent', exact: true }).click();
  const drawer = workspace.getByRole('listitem', { name: 'Kontoauszug März', exact: true });
  const correspondent = drawer.getByRole('combobox', { name: 'Korrespondent', exact: true });
  await correspondent.fill('Bank');
  await page.getByRole('option').filter({ hasText: 'Bank · Sammlung' }).click();
  const hint = drawer.getByRole('group', { name: 'Sammlung – genauer:' });
  await expect(hint.getByRole('button')).toHaveCount(2);
  await expect(hint.getByRole('button').first()).toHaveAccessibleName('Genauer zuordnen: Förde Sparkasse (im Dokument genannt)');
  await hint.getByRole('button').first().click();
  await expect(drawer.locator('.pm-metadata-value')).toContainText('Förde Sparkasse');
  await expect(hint).toHaveCount(0);

  await correspondent.fill('Praxis');
  await page.getByRole('option').filter({ hasText: 'Praxis am Markt' }).click();
  const personHint = drawer.getByRole('group', { name: 'Genauer:' });
  await personHint.getByRole('button', { name: 'Genauer zuordnen: Anna Berger (im Dokument genannt)' }).click();
  await expect(drawer.locator('.pm-metadata-value')).toContainText('Anna Berger');
  expect(requests).toEqual([['bank', 'refine1'], ['praxis', 'refine1']]);
});

test('correspondent pickers find entries by their short name', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await prepareWorkspace(page);
  const items = [
    { id: 'aok', name: 'Allgemeine Ortskrankenkasse Nordwest', short_name: 'AOK', kind: 'organization', usage_count: 2, aliases: [] },
    { id: 'tk', name: 'Techniker Krankenkasse', short_name: 'TK', kind: 'organization', usage_count: 3, aliases: [] },
  ];
  await page.route('**/api/correspondents?include_count=true', route => route.fulfill({ json: { items } }));
  await page.route('**/api/correspondents/unresolved?*', route => route.fulfill({ json: { items: [{ document_id: 'short1', title: 'Beitragsbescheid' }] } }));
  await page.route('**/api/documents/short1/file?*', route => route.fulfill({ contentType: 'application/pdf', body: syntheticDocumentPdf() }));
  for (const entry of items) {
    await page.route(`**/api/correspondents/${entry.id}/profile`, route => route.fulfill({ json: { correspondent: entry, document_count: entry.usage_count, own_document_count: entry.usage_count, members: [], activity: [], relations: [] } }));
  }

  await page.locator('.sidebar-item--correspondents').click();
  const workspace = page.locator('.panel-correspondents');
  await workspace.getByRole('treeitem', { name: 'Ohne Korrespondent', exact: true }).click();
  const drawer = workspace.getByRole('listitem', { name: 'Beitragsbescheid', exact: true });
  await drawer.getByRole('combobox', { name: 'Korrespondent', exact: true }).fill('AOK');
  await expect(page.getByRole('option').filter({ hasText: 'AOK' })).toBeVisible();
  await expect(page.getByRole('option').filter({ hasText: 'TK' })).toHaveCount(0);
  await page.keyboard.press('Escape');

  // The list shows the short name, with the full name as a tooltip.
  const tkRow = workspace.getByRole('tree').getByText('TK', { exact: true });
  await expect(tkRow).toHaveAttribute('title', 'Techniker Krankenkasse');
  await expect(workspace.getByRole('tree').getByText('Techniker Krankenkasse', { exact: true })).toHaveCount(0);
  // The merge dialog searches the same way.
  await tkRow.click();
  await workspace.getByRole('button', { name: 'Zusammenführen …', exact: true }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('combobox', { name: 'Zusammenführen mit' }).fill('aok');
  const aokOption = page.getByRole('option').filter({ hasText: 'AOK' });
  await expect(aokOption).toContainText('Allgemeine Ortskrankenkasse Nordwest');
  await aokOption.click();
  await expect(dialog.locator('.corr-merge__selection')).toHaveText('AOK');
  await expect(dialog.getByRole('radio', { name: /AOK/ })).toBeVisible();
});

test('a collection uses the same short name in the tree, share band and member tile', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await prepareWorkspace(page);
  const collection = { id: 'fitness', name: 'Fitnessstudio', kind: 'collection' };
  const club = { id: clubId, name: 'Kieler Männer-Turnverein', short_name: 'KMTV', kind: 'organization', parent_id: collection.id };
  const gym = { id: 'gym', name: 'Kieser Training', kind: 'organization', parent_id: collection.id };
  await page.route('**/api/correspondents?include_count=true', route => route.fulfill({ json: { items: [collection, club, gym] } }));
  await page.route('**/api/correspondents/fitness/profile', route => route.fulfill({ json: {
    correspondent: collection, document_count: 2, own_document_count: 0,
    activity: [
      { correspondent_id: club.id, document_date: '2026-09-01' },
      { correspondent_id: gym.id, document_date: '2026-09-02' },
    ],
  } }));

  await page.locator('.sidebar-item--correspondents').click();
  const workspace = page.locator('.panel-correspondents');
  const tree = workspace.getByRole('tree');
  await tree.getByRole('button', { name: 'Mitglieder ausklappen' }).click();
  await tree.getByText('Fitnessstudio', { exact: true }).click();
  await expect(tree.getByText('KMTV', { exact: true })).toBeVisible();
  const legend = workspace.getByRole('list', { name: 'Anteil je Mitglied' });
  const tiles = workspace.getByRole('list', { name: 'Mitglieder von Fitnessstudio' });
  for (const section of [legend, tiles]) {
    await expect(section.getByText('KMTV', { exact: true })).toBeVisible();
    await expect(section.getByText('Kieser Training', { exact: true })).toBeVisible();
    await expect(section.getByText(club.name, { exact: true })).toHaveCount(0);
  }
  // Das Mitglied klappt an Ort und Stelle auf, von dort geht es ins Profil.
  await legend.getByRole('button', { name: /KMTV/ }).click();
  const memberDocuments = workspace.getByRole('region', { name: 'Dokumente von KMTV' });
  await expect(memberDocuments).toBeVisible();
  await memberDocuments.getByRole('button', { name: 'Profil öffnen' }).click();
  await expect(workspace.getByRole('heading', { name: club.name, exact: true })).toBeVisible();
  await expect(workspace.getByRole('button', { name: 'Kurzname bearbeiten: KMTV' })).toHaveText('KMTV');
});

test('documents assigned to a collection can be refined to a member or kept', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await prepareWorkspace(page);
  const items = [
    { id: 'bank', name: 'Bank', kind: 'collection', usage_count: 3, aliases: [] },
    { id: 'sparkasse', name: 'Förde Sparkasse', kind: 'organization', parent_id: 'bank', usage_count: 0, aliases: [] },
    { id: 'volksbank', name: 'Volksbank', kind: 'organization', parent_id: 'bank', usage_count: 0, aliases: [] },
  ];
  await page.route('**/api/correspondents?include_count=true', route => route.fulfill({ json: { items } }));
  let collectionDocs = [
    { document_id: 'coll1', title: 'Kontoauszug März', correspondent_id: 'bank', correspondent_name: 'Bank' },
    { document_id: 'coll2', title: 'Allgemeine Bedingungen', correspondent_id: 'bank', correspondent_name: 'Bank' },
    { document_id: 'coll3', title: 'Zahlungsbestätigung', correspondent_id: 'bank', correspondent_name: 'Bank' },
  ];
  const created = [];
  await page.route('**/api/correspondents', route => {
    if (route.request().method() !== 'POST') return route.fallback();
    const payload = route.request().postDataJSON();
    created.push(payload);
    const correspondent = { id: 'new-bank', kind: null, aliases: [], ...payload };
    items.push(correspondent);
    return route.fulfill({ json: correspondent });
  });
  await page.route('**/api/correspondents/collection-documents?*', route => route.fulfill({ json: { scanned: collectionDocs.length, unresolved: collectionDocs.length, include_deleted: false, items: collectionDocs } }));
  await page.route('**/api/documents/coll*/file?*', route => route.fulfill({ contentType: 'application/pdf', body: syntheticDocumentPdf() }));
  await page.route('**/api/correspondents/*/refinements?*', route => {
    const documentId = new URL(route.request().url()).searchParams.get('document_id');
    const mentioned = documentId === 'coll1';
    return route.fulfill({ json: { items: [{ ...items[1], mentioned }, { ...items[2], mentioned: false }] } });
  });
  const patched = [];
  await page.route('**/api/documents/coll*', route => {
    if (route.request().method() !== 'PATCH') return route.fallback();
    const id = new URL(route.request().url()).pathname.split('/').at(-1);
    patched.push([id, route.request().postDataJSON().correspondent_id]);
    collectionDocs = collectionDocs.filter(doc => doc.document_id !== id);
    return route.fulfill({ json: {} });
  });
  const kept = [];
  await page.route('**/api/correspondents/collection-documents/*/keep', route => {
    const id = new URL(route.request().url()).pathname.split('/').at(-2);
    kept.push(id);
    collectionDocs = collectionDocs.filter(doc => doc.document_id !== id);
    return route.fulfill({ json: { ok: true } });
  });

  await page.locator('.sidebar-item--correspondents').click();
  const workspace = page.locator('.panel-correspondents');
  const tile = workspace.getByRole('treeitem', { name: 'Genauer zuordnen', exact: true });
  await expect(tile.locator('.corr-inbox__count')).toHaveText('3');
  await tile.click();
  const review = workspace.getByRole('region', { name: 'Dokumente an Sammlungen', exact: true });
  await expect(review.getByRole('heading', { name: 'Genauer zuordnen', level: 1 })).toBeVisible();
  // Nur „Kontoauszug März“ nennt genau ein Mitglied.
  await expect(review.getByRole('button', { name: 'Genannte Mitglieder übernehmen (1)' })).toBeVisible();
  const first = review.getByRole('listitem', { name: 'Kontoauszug März', exact: true });
  await expect(first.locator('.assign-card__collection')).toHaveText('Bank');
  // The member named in the document is preselected as suggestion.
  await expect(first.locator('.pm-metadata-value')).toContainText('Förde Sparkasse');
  await expect(first.getByText('Vorschlag', { exact: true })).toBeVisible();
  await first.getByRole('button', { name: 'Zuordnen', exact: true }).click();
  await expect.poll(() => patched).toEqual([['coll1', 'sparkasse']]);
  await expect(first).toHaveCount(0);

  const payment = review.getByRole('listitem', { name: 'Zahlungsbestätigung', exact: true });
  const picker = payment.getByRole('combobox', { name: 'Korrespondent', exact: true });
  await picker.fill('Volksbank');
  await expect(page.getByRole('option').filter({ hasText: 'Volksbank' })).toHaveCount(1);
  await picker.fill('Neue Direktbank');
  await page.getByRole('option', { name: /„Neue Direktbank“ anlegen/ }).click();
  await expect(payment.getByRole('textbox', { name: 'Name des Korrespondenten' })).toHaveValue('Neue Direktbank');
  await payment.getByRole('button', { name: 'Anlegen und zuordnen', exact: true }).click();
  await expect.poll(() => patched).toEqual([['coll1', 'sparkasse'], ['coll3', 'new-bank']]);
  expect(created).toEqual([{ name: 'Neue Direktbank' }]);
  await expect(payment).toHaveCount(0);

  // Without a mentioned member the collection stays selected and cannot be "assigned" again.
  const second = review.getByRole('listitem', { name: 'Allgemeine Bedingungen', exact: true });
  await expect(second.getByRole('button', { name: 'Zuordnen', exact: true })).toBeDisabled();
  await expect(second.getByRole('group', { name: 'Sammlung – genauer:' }).getByRole('button')).toHaveCount(2);
  await second.getByRole('button', { name: 'Weitere Aktionen für Allgemeine Bedingungen' }).click();
  await page.getByText('Bei der Sammlung lassen', { exact: true }).click();
  await expect.poll(() => kept).toEqual(['coll2']);
  await expect(review.getByText('Alle Dokumente sind genauer zugeordnet.')).toBeVisible();
});
