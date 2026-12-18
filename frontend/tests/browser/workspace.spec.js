import { expect, test } from '@playwright/test';
import { syntheticDocumentPdf } from './fixtures/syntheticDocumentPdf.js';

async function clickDocumentTurn(page, back = false) {
  await page.locator('.document-flip').hover({ position: { x: 12, y: 12 } });
  await page.getByRole('button', { name: back ? 'Zurück zum Dokument' : 'Dokument wenden – Zusammenhänge anzeigen', exact: true }).click();
}

const docId = '10000000-0000-4000-8000-000000000001';
const user = { id: '20000000-0000-4000-8000-000000000001', username: 'review', is_admin: true, is_active: true };

async function mockApi(page, { rememberDetails = true, initialDrawerExpanded = true } = {}) {
  let loggedIn = false;
  const patches = [];
  const imports = [];
  const correspondents = [];
  const settings = {
    ui: {
      start_view: 'all', drawerRememberState: rememberDetails,
      dashboard_show_import_action: true, dashboard_show_note_action: true,
    },
    retention: { enabled: false },
  };
  const document = {
    id: docId, original_filename: 'Prüfbeleg.pdf', display_name: 'Prüfbeleg',
    notes: '', document_date: null, status: 'ready', ocr_status: 'not_started',
    text_source: 'none', embedding_status: 'not_started', is_deleted: false,
    is_unread: false, tags: [], files: [], jobs: [], flags: {}, page_count: 0,
    created_at: '2026-09-01T10:00:00Z', updated_at: '2026-09-01T10:00:00Z',
  };
  const tokens = () => ({
    user, access_token: `test.${Buffer.from(JSON.stringify({ exp: Math.floor(Date.now() / 1000) + 3600 })).toString('base64url')}.test`,
    token_type: 'bearer', expires_in: 3600,
  });
  await page.route('**/api/**', async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (!path.startsWith('/api/')) return route.continue();
    const json = (body, status = 200) => route.fulfill({ status, json: body });
    if (path === '/api/auth/login') {
      if (request.postDataJSON().password !== 'valid-password') return json({ error: { message: 'Ungültige Zugangsdaten' } }, 401);
      loggedIn = true;
      return json(tokens());
    }
    if (path === '/api/auth/logout') {
      loggedIn = false;
      return route.fulfill({ status: 204 });
    }
    if (path === '/api/auth/refresh' || path === '/api/auth/renew') return loggedIn ? json(tokens()) : json({}, 401);
    if (path === '/api/auth/me') return loggedIn ? json(user) : json({}, 401);
    if (path === '/api/auth/file-token') return json({ token: 'file-token', expires_in: 300 });
    if (path === '/api/settings') {
      if (request.method() === 'PATCH') {
        const patch = request.postDataJSON();
        settings.ui = { ...settings.ui, ...(patch.ui || {}) };
        settings.retention = { ...settings.retention, ...(patch.retention || {}) };
      }
      return json(settings);
    }
    if (path === '/api/documents') return json({ items: [document], total: 1, limit: 100, offset: 0 });
    if (path === `/api/documents/${docId}`) {
      if (request.method() === 'PATCH') {
        const patch = request.postDataJSON();
        patches.push(patch);
        Object.assign(document, patch);
        if ('correspondent_id' in patch) document.correspondent_name = correspondents.find(item => item.id === patch.correspondent_id)?.name || null;
        const corrected = Object.keys(patch).filter(field => ['document_type', 'document_date', 'correspondent_id', 'recipient', 'amount', 'currency'].includes(field));
        if (corrected.length) document.flags = { ...document.flags, manual_metadata_fields: [...new Set([...(document.flags?.manual_metadata_fields || []), ...corrected])] };
      }
      return json(document);
    }
    if (path === '/api/import/source') {
      imports.push('source');
      return json({ items: [{ source_file_id: 'source-1', original_name: 'Import.pdf', page_count: 1 }] });
    }
    if (path === '/api/import/commit') {
      imports.push(request.postDataJSON());
      return json({ created: [{ id: docId, document_id: docId }], errors: [] });
    }
    if (path === '/api/import/inbox/events') return route.fulfill({ status: 200, contentType: 'text/event-stream', body: ': connected\n\n' });
    if (path === '/api/import/inbox') return json({ items: [], pending_count: 0, scanner_jobs: [] });
    if (path === '/api/sidebar/counts') return json({ total_count: 1, all_count: 1 });
    if (path === '/api/correspondents') return json({ items: correspondents });
    if (path.startsWith('/api/notes') || ['/api/tags', '/api/document-types', '/api/saved-searches', '/api/smart-folders', '/api/scanners'].includes(path)) return json([]);
    if (path.includes('/annotations')) return json([]);
    if (path === '/api/documents/statuses') return json({ items: [] });
    return json({});
  });
  await page.addInitScript(expanded => {
    if (localStorage.getItem('pm.drawerExpanded') === null) {
      localStorage.setItem('pm.drawerExpanded', expanded ? '1' : '0');
    }
  }, initialDrawerExpanded);
  return { patches, imports, document, settings, correspondents };
}

async function login(page, path = '/') {
  await page.goto('/login');
  await page.getByLabel('Benutzername oder E-Mail').fill('review');
  await page.getByLabel('Passwort', { exact: true }).fill('valid-password');
  await page.getByRole('button', { name: 'Anmelden', exact: true }).click();
  await expect(page).toHaveURL(path);
  await expect(page.getByRole('button', { name: 'Einstellungen', exact: true }).first()).toBeVisible();
}

const startViews = [
  { label: 'Übersicht', value: 'dashboard', path: '/', selector: '.workspace--dashboard' },
  { label: 'Dossiers', value: 'case-files', path: '/dossiers', selector: '.panel-dossiers' },
  { label: 'Alle Dokumente', value: 'all', path: '/', selector: `[data-document-id="${docId}"]` },
  { label: 'Alle Notizen', value: 'notes', path: '/', selector: '.workspace--notes' },
];

for (const { label, value, path, selector } of startViews) {
  test(`start page setting opens ${label} after login`, async ({ page }) => {
    const { settings } = await mockApi(page);
    settings.ui.start_view = value === 'all' ? 'dashboard' : 'all';
    await login(page);
    await page.getByRole('button', { name: 'Einstellungen', exact: true }).first().click();
    await page.getByRole('tab', { name: 'Darstellung', exact: true }).click();

    const select = page.getByRole('combobox', { name: 'Startseite', exact: true });
    await select.press('ArrowDown');
    await expect(page.getByRole('option')).toHaveText(startViews.map(option => option.label));
    const saved = page.waitForResponse(response =>
      new URL(response.url()).pathname === '/api/settings' && response.request().method() === 'PATCH'
    );
    await page.getByRole('option', { name: label, exact: true }).click();
    expect(await (await saved).json()).toMatchObject({ ui: { start_view: value } });

    await page.getByRole('button', { name: 'Dialog schließen', exact: true }).click();
    await page.getByRole('button', { name: 'Konto', exact: true }).click();
    await page.getByText('Abmelden', { exact: true }).click();
    await expect(page).toHaveURL('/login');
    await login(page, path);
    await expect(page.locator(selector)).toBeVisible();
  });
}

test('Wissen displays stored AI results beside OCR without changing fields or starting analysis', async ({ page }) => {
  const { document, patches } = await mockApi(page);
  Object.assign(document, { ocr_status: 'done', text_source: 'ocr', ai_status: 'done', ai_summary: 'Kurzfassung des Prüfbelegs.',
    page_count: 1, document_type: 'Beitragsrechnung',
    ai_document_type: 'Rechnung', ai_document_date: '2026-10-30', ai_sender: 'KMTV', ai_amount: 0, ai_currency: 'EUR', ai_processed_at: '2026-10-30T10:00:00Z' });
  let analyses = 0;
  await page.route(`**/api/documents/${docId}/ai-metadata`, route => { analyses++; return route.fulfill({ json: {} }); });
  await login(page);
  await page.locator(`[data-document-id="${docId}"]`).click();
  const chip = page.getByRole('button', { name: 'Wissen zum Dokument anzeigen', exact: true });
  const ocr = page.getByRole('button', { name: 'OCR-Details anzeigen', exact: true });
  const meta = page.locator('.details-drawer__meta-line');
  const type = meta.locator(':scope > :first-child');
  await expect(type).toHaveText('Beitragsrechnung');
  await expect(type.locator(':scope > .v-icon:first-child')).toBeVisible();
  const fontWeight = await meta.getByText('1 Seite', { exact: true }).evaluate(el => getComputedStyle(el).fontWeight);
  await expect(chip).toHaveCSS('font-weight', fontWeight);
  await expect(ocr).toHaveCSS('font-weight', fontWeight);
  await chip.click();
  const dialog = page.getByRole('dialog', { name: 'Wissen', exact: true });
  await expect(dialog).toContainText('Kurzfassung des Prüfbelegs.');
  await expect(dialog).toContainText('KMTV');
  await expect(dialog).toContainText('0,00');
  await expect(dialog.getByRole('heading', { name: 'Offene Angaben', exact: true })).toBeVisible();
  await expect(page.locator('.preview-layout__drawer')).toHaveClass(/pm-drawer--expanded/);
  expect(await chip.evaluate(el => {
    const dot = el.closest('.document-knowledge-anchor').nextElementSibling;
    return dot?.classList.contains('details-drawer__meta-dot') && dot.nextElementSibling?.classList.contains('ocr-details-anchor');
  })).toBe(true);
  expect(analyses).toBe(0);
  expect(patches).toHaveLength(0);
  await dialog.getByRole('button', { name: 'Wissen schließen', exact: true }).click();
  await page.getByRole('button', { name: 'OCR-Details anzeigen', exact: true }).hover();
  await page.locator('.details-drawer__meta-line').screenshot({ path: '/tmp/papermind-status-chip-spacing.png', animations: 'disabled' });
});

test('header date opens date details without toggling the drawer or changing document metadata', async ({ page }) => {
  const { document, patches } = await mockApi(page);
  Object.assign(document, { page_count: 1, document_date: '2018-10-16', created_at: '2026-08-24T13:05:00Z', updated_at: '2026-11-01T13:00:00Z' });
  await login(page);
  await page.locator(`[data-document-id="${docId}"]`).click();
  const trigger = page.getByRole('button', { name: 'Datumsangaben anzeigen', exact: true });
  await trigger.click();
  const dialog = page.getByRole('dialog', { name: 'Datumsangaben', exact: true });
  await expect(dialog).toContainText('16.10.2018');
  await expect(dialog.locator('dt')).toHaveText(['Hinzugefügt am', 'Dokumentdatum', 'Zuletzt geändert']);
  await expect(page.locator('.preview-layout__drawer')).toHaveClass(/pm-drawer--expanded/);
  expect(patches).toHaveLength(0);
  await dialog.getByRole('button', { name: 'Datumsangaben schließen', exact: true }).click();
  await expect(trigger).toBeFocused();
});

test('Wissen updates from a completed metadata request even when no fields were filled', async ({ page }) => {
  const { document } = await mockApi(page);
  Object.assign(document, { ai_status: 'pending', ocr_status: 'done', text_source: 'ocr' });
  let release, started = false;
  const pending = new Promise(resolve => { release = resolve; });
  await page.route(`**/api/documents/${docId}/ai-metadata`, async route => {
    started = true; await pending;
    Object.assign(document, { ai_status: 'done', ai_summary: 'Neu erkannte Kurzfassung.', ai_sender: 'Nordlicht Akademie', ai_processed_at: '2026-10-30T10:00:00Z' });
    return route.fulfill({ json: {} });
  });
  try {
    await login(page);
    await page.locator(`[data-document-id="${docId}"]`).click();
    await page.getByRole('button', { name: 'Wissen zum Dokument anzeigen', exact: true }).click();
    const dialog = page.getByRole('dialog', { name: 'Wissen', exact: true });
    await dialog.getByRole('button', { name: /mit KI ergänzen$/ }).click();
    await expect.poll(() => started).toBe(true);
    await expect(dialog).toContainText('Wird ausgewertet');
    release();
    await expect(dialog).toContainText('Neu erkannte Kurzfassung.');
    await expect(dialog).toContainText('Nordlicht Akademie');
    await expect(dialog).toContainText('Abgeschlossen');
    await expect(dialog.getByRole('button', { name: /mit KI ergänzen$/ })).toBeEnabled();
  } finally { release(); }
});

test('knowledge completion uses the AI endpoint, preserves filled fields and updates the open popover to five of five', async ({ page }) => {
  const { document, patches } = await mockApi(page);
  Object.assign(document, { ocr_status: 'done', text_source: 'ocr', ai_status: 'done', ai_summary: 'Vorhandene Kurzfassung.',
    document_type: 'Rechnung', correspondent_id: '30000000-0000-4000-8000-000000000001',
    tags: [{ id: '40000000-0000-4000-8000-000000000001', name: 'Bestand' }], notes: 'Manuelle Notiz' });
  let release, requests = 0;
  const pending = new Promise(resolve => { release = resolve; });
  await page.route(`**/api/documents/${docId}/ai-metadata`, async route => {
    expect(route.request().method()).toBe('POST');
    requests++; await pending;
    return route.fulfill({ json: { display_name: 'Anderer Titel', document_date: '2026-10-30', document_type: 'Vertrag',
      correspondent_id: '30000000-0000-4000-8000-000000000002', tags: ['Neue Tags'], notes: 'Andere Notiz' } });
  });
  try {
    await login(page);
    await page.locator(`[data-document-id="${docId}"]`).click();
    await expect(page.locator('.details-drawer__meta-line')).not.toContainText('Daten vervollständigen');
    const chip = page.getByRole('button', { name: 'Wissen zum Dokument anzeigen', exact: true });
    await expect(chip).toContainText('1 offen');
    await chip.click();
    const dialog = page.getByRole('dialog', { name: 'Wissen', exact: true });
    const meter = dialog.getByRole('meter', { name: 'Vollständigkeit der Dokumentangaben' });
    await expect(meter).toHaveAttribute('aria-valuenow', '4');
    await dialog.getByRole('button', { name: /mit KI ergänzen$/ }).click();
    await expect.poll(() => requests).toBe(1);
    const busy = dialog.getByRole('button', { name: 'Angaben werden ergänzt …', exact: true });
    await expect(dialog).toBeVisible();
    await expect(busy).toBeDisabled();
    await busy.dispatchEvent('click');
    expect(requests).toBe(1);
    release();
    await expect(meter).toHaveAttribute('aria-valuenow', '5');
    await expect(dialog.getByRole('button', { name: /Angaben.*ergänz/ })).toHaveCount(0);
    await expect(dialog).toBeVisible();
    await expect(chip).not.toContainText('offen');
    await expect(meter).toBeFocused();
    expect(document.document_date).toBe('2026-10-30');
    expect(document.display_name).toBe('Prüfbeleg');
    expect(document.document_type).toBe('Rechnung');
    expect(document.correspondent_id).toBe('30000000-0000-4000-8000-000000000001');
    expect(document.tags.map(tag => tag.name)).toEqual(['Bestand']);
    expect(document.notes).toBe('Manuelle Notiz');
    expect(patches.length).toBeGreaterThan(0);
  } finally { release(); }
});

test('a failed knowledge completion stays open and can retry the same AI action', async ({ page }) => {
  await mockApi(page);
  let requests = 0;
  await page.route(`**/api/documents/${docId}/ai-metadata`, route => {
    requests++;
    return requests === 1
      ? route.fulfill({ status: 500, json: { error: { message: 'KI momentan nicht erreichbar.' } } })
      : route.fulfill({ json: {} });
  });
  await login(page);
  await page.locator(`[data-document-id="${docId}"]`).click();
  await page.getByRole('button', { name: 'Wissen zum Dokument anzeigen', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: 'Wissen', exact: true });
  await dialog.getByRole('button', { name: /mit KI ergänzen$/ }).click();
  await expect(dialog.getByRole('alert')).toHaveText('KI momentan nicht erreichbar.');
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole('button', { name: /mit KI ergänzen$/ })).toBeEnabled();
  await dialog.getByRole('button', { name: /mit KI ergänzen$/ }).click();
  await expect.poll(() => requests).toBe(2);
  await expect(dialog.getByRole('alert')).toHaveCount(0);
  await expect(dialog.getByRole('button', { name: /mit KI ergänzen$/ })).toBeEnabled();
});

test('a late knowledge result does not fill or mark a different selected document as running', async ({ page }) => {
  const { document, patches } = await mockApi(page);
  Object.assign(document, { ai_status: 'pending' });
  const second = { ...document, id: '10000000-0000-4000-8000-000000000002', display_name: 'Zweites Dokument', original_filename: 'Zweites Dokument.pdf' };
  await page.route('**/api/documents?**', route => route.fulfill({ json: { items: [document, second], total: 2 } }));
  await page.route(`**/api/documents/${second.id}`, route => route.fulfill({ json: second }));
  let release, started = false;
  const pending = new Promise(resolve => { release = resolve; });
  await page.route(`**/api/documents/${docId}/ai-metadata`, async route => {
    started = true; await pending;
    return route.fulfill({ json: { display_name: 'Nur Dokument A', document_date: '2026-10-30', notes: 'Nur für A', tags: [] } });
  });
  try {
    await login(page);
    await page.locator(`[data-document-id="${docId}"]`).click();
    await page.getByRole('button', { name: 'Wissen zum Dokument anzeigen', exact: true }).click();
    await page.getByRole('dialog', { name: 'Wissen', exact: true }).getByRole('button', { name: /mit KI ergänzen$/ }).click();
    await expect.poll(() => started).toBe(true);
    await page.locator(`[data-document-id="${second.id}"]`).click();
    await page.getByRole('button', { name: 'Wissen zum Dokument anzeigen', exact: true }).click();
    const dialog = page.getByRole('dialog', { name: 'Wissen', exact: true });
    await expect(dialog).toContainText('Noch nicht ausgewertet');
    release();
    await expect(dialog.getByRole('button', { name: /mit KI ergänzen$/ })).toBeEnabled();
    await expect(page.locator('.details-drawer__subtitle')).toHaveText('Zweites Dokument');
    await expect(dialog).not.toContainText('Nur Dokument A');
    expect(patches).toHaveLength(0);
  } finally { release(); }
});

test('OCR status opens details without toggling the drawer and can start a new recognition', async ({ page }) => {
  const { document } = await mockApi(page);
  Object.assign(document, { ocr_status: 'done', text_source: 'ocr', ocr_quality_status: 'warning', ocr_confidence_score: 72.4,
    ocr_processing_seconds: 14, ocr_quality_message: 'Einige Zeichen sind unsicher.', text_content: 'Text des Prüfbelegs.' });
  let requests = 0;
  await page.route(`**/api/documents/${docId}/ocr`, route => {
    requests++;
    Object.assign(document, { status: 'processing', ocr_status: 'queued', ocr_quality_status: null, ocr_confidence_score: null,
      jobs: [{ type: 'OCR', status: 'queued', created_at: '2026-10-30T10:00:00Z' }] });
    return route.fulfill({ json: document });
  });
  await login(page);
  await page.locator(`[data-document-id="${docId}"]`).click();
  await page.getByRole('button', { name: 'OCR-Details anzeigen', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: 'Texterkennung', exact: true });
  await expect(dialog.getByRole('meter')).toHaveAttribute('aria-valuenow', '72.4');
  await expect(dialog).toContainText('Einige Zeichen sind unsicher.');
  await expect(page.locator('.preview-layout__drawer')).toHaveClass(/pm-drawer--expanded/);
  await dialog.getByRole('button', { name: 'Erneut erkennen', exact: true }).click();
  await expect.poll(() => requests).toBe(1);
  await expect(dialog).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'OCR-Details anzeigen', exact: true })).toContainText('OCR läuft');
  await page.getByRole('button', { name: 'OCR-Details anzeigen', exact: true }).click();
  await expect(dialog.getByRole('button', { name: 'Erneut erkennen', exact: true })).toBeDisabled();
  await expect(dialog.getByRole('meter')).toHaveCount(0);
});

test('stored OCR assessments appear in the header and popover without starting recognition', async ({ page }) => {
  const { document } = await mockApi(page);
  Object.assign(document, { ocr_status: 'done', text_source: 'ocr', ocr_quality_status: null, ocr_confidence_score: null,
    flags: { ocr: { quality: { status: 'warning', confidence_score: 69.4, message: 'Gespeicherte Qualitätsbewertung.' } } } });
  let requests = 0;
  await page.route(`**/api/documents/${docId}/ocr`, route => { requests++; return route.fulfill({ json: document }); });
  await login(page);
  await page.locator(`[data-document-id="${docId}"]`).click();
  const chip = page.getByRole('button', { name: 'OCR-Details anzeigen', exact: true });
  await expect(chip).toContainText('OCR unsicher');
  await chip.click();
  const dialog = page.getByRole('dialog', { name: 'Texterkennung', exact: true });
  await expect(dialog.getByRole('meter')).toHaveAttribute('aria-valuenow', '69.4');
  await expect(dialog).toContainText('Gespeicherte Qualitätsbewertung.');
  expect(requests).toBe(0);
});

test('a late OCR restart response cannot replace another selected document', async ({ page }) => {
  const { document } = await mockApi(page);
  Object.assign(document, { ocr_status: 'done', text_source: 'ocr' });
  const second = { ...document, id: '10000000-0000-4000-8000-000000000002', display_name: 'Zweites Dokument', original_filename: 'Zweites Dokument.pdf' };
  await page.route('**/api/documents?**', route => route.fulfill({ json: { items: [document, second], total: 2 } }));
  await page.route(`**/api/documents/${second.id}`, route => route.fulfill({ json: second }));
  let release, started = false;
  const pending = new Promise(resolve => { release = resolve; });
  await page.route(`**/api/documents/${docId}/ocr`, async route => {
    started = true;
    await pending;
    return route.fulfill({ json: { ...document, ocr_status: 'queued', status: 'processing' } });
  });
  try {
    await login(page);
    await page.locator(`[data-document-id="${docId}"]`).click();
    await page.getByRole('button', { name: 'OCR-Details anzeigen', exact: true }).click();
    await page.getByRole('dialog', { name: 'Texterkennung', exact: true }).getByRole('button', { name: 'Erneut erkennen und bewerten', exact: true }).click();
    await expect.poll(() => started).toBe(true);
    await page.locator(`[data-document-id="${second.id}"]`).click();
    await expect(page.locator('.details-drawer__subtitle')).toHaveText('Zweites Dokument');
    const response = page.waitForResponse(response => response.url().endsWith(`/${docId}/ocr`));
    release();
    await response;
    await page.getByRole('button', { name: 'OCR-Details anzeigen', exact: true }).click();
    await expect(page.getByRole('dialog', { name: 'Texterkennung', exact: true }).getByRole('button', { name: 'Erneut erkennen und bewerten', exact: true })).toBeEnabled();
    await expect(page.locator('.details-drawer__subtitle')).toHaveText('Zweites Dokument');
    await expect(page.locator(`[data-document-id="${second.id}"]`)).toHaveClass(/document-row--active/);
  } finally { release(); }
});

test('a failed OCR restart preserves the existing result and offers another attempt', async ({ page }) => {
  const { document } = await mockApi(page);
  Object.assign(document, { ocr_status: 'done', text_source: 'ocr', ocr_quality_status: 'good', ocr_confidence_score: 95 });
  await page.route(`**/api/documents/${docId}/ocr`, route => route.fulfill({ status: 500, json: { error: { message: 'Texterkennung momentan nicht erreichbar.' } } }));
  await login(page);
  await page.locator(`[data-document-id="${docId}"]`).click();
  await page.getByRole('button', { name: 'OCR-Details anzeigen', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: 'Texterkennung', exact: true });
  await dialog.getByRole('button', { name: 'Erneut erkennen', exact: true }).click();
  await expect(page.getByText('Texterkennung momentan nicht erreichbar.', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'OCR-Details anzeigen', exact: true }).click();
  await expect(dialog.getByRole('meter')).toHaveAttribute('aria-valuenow', '95');
  await expect(dialog.getByRole('button', { name: 'Erneut erkennen', exact: true })).toBeEnabled();
});

for (const rememberDetails of [true, false]) {
  test(`document details preserve manual state across documents and areas only when remembering is ${rememberDetails}`, async ({ page }) => {
    const { document } = await mockApi(page, { rememberDetails, initialDrawerExpanded: false });
    const second = { ...document, id: '10000000-0000-4000-8000-000000000002', display_name: 'Zweites Dokument', original_filename: 'Zweites Dokument.pdf' };
    await page.route('**/api/documents?**', route => route.fulfill({ json: { items: [document, second], total: 2, limit: 100, offset: 0 } }));
    await page.route(`**/api/documents/${second.id}`, route => route.fulfill({ json: second }));
    await login(page);
    const documentRow = page.locator(`[data-document-id="${docId}"]`);
    const drawer = page.locator('.preview-layout__drawer');
    const returnToDocuments = async () => {
      await page.getByText('Alle Dokumente', { exact: true }).first().click();
      await documentRow.click();
      await expect(drawer).toBeVisible();
      await expect(drawer).toHaveClass(rememberDetails ? /pm-drawer--expanded/ : /pm-drawer--collapsed/);
    };
    await documentRow.click();
    await page.locator('.details-drawer__subtitle').click();
    await expect(drawer).toHaveClass(/pm-drawer--expanded/);

    const secondRow = page.locator(`[data-document-id="${second.id}"]`);
    await secondRow.click();
    await expect(drawer).toHaveClass(rememberDetails ? /pm-drawer--expanded/ : /pm-drawer--collapsed/);
    if (!rememberDetails) await page.locator('.details-drawer__subtitle').click();
    await expect(drawer).toHaveClass(/pm-drawer--expanded/);
    await secondRow.click();
    await expect(drawer).toHaveClass(/pm-drawer--expanded/);
    await documentRow.click();
    await expect(drawer).toHaveClass(rememberDetails ? /pm-drawer--expanded/ : /pm-drawer--collapsed/);
    if (!rememberDetails) await page.locator('.details-drawer__subtitle').click();

    await page.getByRole('button', { name: 'Alle Tags anzeigen', exact: true }).click();
    await expect(page.getByLabel('Tagliste durchsuchen')).toBeVisible();
    await returnToDocuments();
    if (!rememberDetails) await page.locator('.details-drawer__subtitle').click();
    await page.getByText('Alle Notizen', { exact: true }).first().click();
    await expect(page.locator('.notes-ws__heading')).toHaveText('Notizen');
    await returnToDocuments();

    if (rememberDetails) {
      await page.route('**/api/documents?**', route => {
        const url = new URL(route.request().url());
        if (url.searchParams.get('recent_imports') === 'true') return route.fulfill({ json: { items: [], total: 0 } });
        return route.fallback();
      });
      await page.getByText('Zuletzt hinzugefügt', { exact: true }).first().click();
      await expect(page.locator('[data-document-id]')).toHaveCount(0);
      await returnToDocuments();
      expect(await page.evaluate(() => localStorage.getItem('pm.drawerExpanded'))).toBe('1');
      await page.reload();
      await documentRow.click();
      await expect(drawer).toHaveClass(/pm-drawer--expanded/);
      await page.locator('.details-drawer__subtitle').click();
      await page.getByRole('button', { name: 'Alle Tags anzeigen', exact: true }).click();
      await page.getByText('Alle Dokumente', { exact: true }).first().click();
      await documentRow.click();
      await expect(drawer).toHaveClass(/pm-drawer--collapsed/);
      expect(await page.evaluate(() => localStorage.getItem('pm.drawerExpanded'))).toBe('0');
      await page.reload();
      await documentRow.click();
      await expect(drawer).toHaveClass(/pm-drawer--collapsed/);
    }
  });
}

test('drawer pin shares the automatic minimization preference and remembers both open and closed states', async ({ page }) => {
  const { document, settings } = await mockApi(page, { rememberDetails: false, initialDrawerExpanded: false });
  const second = { ...document, id: '10000000-0000-4000-8000-000000000002', display_name: 'Zweites Dokument' };
  await page.route('**/api/documents?**', route => route.fulfill({ json: { items: [document, second], total: 2 } }));
  await page.route(`**/api/documents/${second.id}`, route => route.fulfill({ json: second }));
  await login(page);
  // The development-only onboarding launcher overlaps the collapsed controls.
  await page.addStyleTag({ content: '.onboarding-dev-launcher { display:none !important; }' });
  const firstRow = page.locator(`[data-document-id="${docId}"]`);
  const secondRow = page.locator(`[data-document-id="${second.id}"]`);
  await firstRow.click();
  const drawer = page.locator('.preview-layout__drawer');
  const pin = page.getByRole('button', { name: 'Schubladenposition merken', exact: true });
  await expect(pin).toHaveAttribute('aria-pressed', 'false');
  await page.getByRole('button', { name: 'Dokumentdetails öffnen', exact: true }).click();
  await pin.click();
  await expect(pin).toHaveAttribute('aria-pressed', 'true');
  expect(settings.ui.drawerRememberState).toBe(true);
  await page.locator('.details-drawer__subtitle').hover();
  await expect(pin).toHaveCSS('background-color', 'rgba(0, 0, 0, 0)');
  await expect(pin.locator('.v-btn__overlay')).toHaveCSS('opacity', '0');
  await expect(drawer).toHaveClass(/pm-drawer--expanded/);
  const position = await pin.evaluate(el => ({ pin: el.getBoundingClientRect().right, arrow: el.nextElementSibling.getBoundingClientRect().left }));
  expect(position.pin).toBeLessThanOrEqual(position.arrow);
  await page.locator('.details-command-bar').screenshot({ path: '/tmp/papermind-drawer-pin.png', animations: 'disabled' });
  await secondRow.click();
  await expect(drawer).toHaveClass(/pm-drawer--expanded/);
  await page.getByRole('button', { name: 'Dokumentdetails schließen', exact: true }).click();
  await firstRow.click();
  await expect(drawer).toHaveClass(/pm-drawer--collapsed/);
  expect(await page.evaluate(() => localStorage.getItem('pm.drawerExpanded'))).toBe('0');
  await page.reload();
  await page.addStyleTag({ content: '.onboarding-dev-launcher { display:none !important; }' });
  await firstRow.click();
  await expect(pin).toHaveAttribute('aria-pressed', 'true');
  await expect(drawer).toHaveClass(/pm-drawer--collapsed/);

  await page.getByRole('button', { name: 'Einstellungen', exact: true }).first().click();
  const documentsGroup = page.locator('.pm-settings-nav__group').filter({ has: page.locator('.pm-settings-nav__group-label', { hasText: /^Dokumente$/ }) });
  await documentsGroup.getByRole('tab', { name: 'Allgemein', exact: true }).click();
  const autoMinimize = page.getByRole('checkbox', { name: 'Dokumentendetails automatisch minimieren', exact: true });
  await expect(autoMinimize).not.toBeChecked();
  await autoMinimize.click();
  await expect.poll(() => settings.ui.drawerRememberState).toBe(false);
  await page.getByRole('dialog').getByRole('button', { name: 'Dialog schließen', exact: true }).click();
  await expect(pin).toHaveAttribute('aria-pressed', 'false');
  await page.getByRole('button', { name: 'Dokumentdetails öffnen', exact: true }).click();
  await secondRow.click();
  await expect(drawer).toHaveClass(/pm-drawer--collapsed/);
  await pin.click();
  await expect(pin).toHaveAttribute('aria-pressed', 'true');
  await expect(drawer).toHaveClass(/pm-drawer--collapsed/);
  await pin.click();
  await expect(pin).toHaveAttribute('aria-pressed', 'false');
  expect(settings.ui.drawerRememberState).toBe(false);
});

test('failed drawer pin saves retain the current preference and drawer state', async ({ page }) => {
  await mockApi(page, { rememberDetails: false });
  await login(page);
  await page.addStyleTag({ content: '.onboarding-dev-launcher { display:none !important; }' });
  await page.locator(`[data-document-id="${docId}"]`).click();
  await page.getByRole('button', { name: 'Dokumentdetails öffnen', exact: true }).click();
  await page.route('**/api/settings', async route => {
    if (route.request().method() !== 'PATCH') return route.fallback();
    return route.fulfill({ status: 500, json: { error: { message: 'Speichern fehlgeschlagen' } } });
  });
  const pin = page.getByRole('button', { name: 'Schubladenposition merken', exact: true });
  await pin.click();
  await expect(page.getByText('Speichern fehlgeschlagen', { exact: true })).toBeVisible();
  await expect(pin).toHaveAttribute('aria-pressed', 'false');
  await expect(pin).toBeEnabled();
  await expect(page.locator('.preview-layout__drawer')).toHaveClass(/pm-drawer--expanded/);
});

test('turning a document and leaving its area preserves the remembered details state', async ({ page }) => {
  await mockApi(page);
  await page.route('**/api/documents/*/file?**', route => route.fulfill({ contentType: 'application/pdf', body: syntheticDocumentPdf() }));
  await login(page);
  const row = page.locator(`[data-document-id="${docId}"]`);
  await row.click();
  await expect(page.locator('.preview-layout__drawer')).toHaveClass(/pm-drawer--expanded/);
  await page.evaluate(() => {
    window.originalDrawerControls = [...document.querySelectorAll('.details-pin-btn, .details-chevron-btn')];
  });
  await clickDocumentTurn(page);
  await expect(page.locator('.document-flip')).not.toHaveClass(/document-flip--turning/);
  await expect(page.locator('.document-flip__heading p')).toHaveText('Prüfbeleg · 2 Seiten');
  await expect(page.locator('.preview-layout__drawer')).toHaveClass(/pm-drawer--collapsed/);
  const drawer = page.locator('.preview-layout__drawer');
  await expect(drawer).toHaveAttribute('inert', '');
  await expect(drawer).toHaveAttribute('aria-disabled', 'true');
  await expect(page.getByRole('button', { name: 'Dokumentdetails öffnen', exact: true })).toHaveCount(0);
  await page.getByRole('region', { name: 'Zusammenhänge zum Dokument' }).hover({ position: { x: 20, y: 20 } });
  await expect(drawer).not.toBeVisible();
  await expect(drawer).toHaveCSS('opacity', '0');
  await expect(drawer).toHaveCSS('height', '0px');
  const header = page.locator('.details-drawer__header');
  // Even a synthetic click cannot bypass the inactive drawer's event guard.
  await header.dispatchEvent('click');
  await expect(page.locator('.document-flip')).toHaveClass(/document-flip--back/);
  await expect(drawer).toHaveClass(/pm-drawer--collapsed/);
  expect(await drawer.evaluate(el => { el.querySelector('button')?.focus(); return el.contains(document.activeElement); })).toBe(false);
  expect(await page.evaluate(() => localStorage.getItem('pm.drawerExpanded'))).toBe('1');
  // Freeze only the return turn, so the controls must already travel with the
  // drawer while interaction stays locked. Their DOM instances must survive.
  await page.evaluate(() => {
    const animate = Element.prototype.animate;
    Element.prototype.animate = function (frames, options) {
      const effect = animate.call(this, frames, options);
      if (this.matches('.document-flip__card')) {
        Element.prototype.animate = animate;
        effect.pause(); effect.currentTime = options.duration / 2;
      }
      return effect;
    };
  });
  await page.keyboard.press('Escape');
  await expect(page.locator('.preview-layout__drawer')).toHaveClass(/pm-drawer--expanded/);
  await expect(drawer).toHaveCSS('opacity', '1');
  await expect(page.locator('.document-flip')).toHaveClass(/document-flip--turning/);
  await expect(page.getByRole('button', { name: 'Schubladenposition merken', exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Dokumentdetails schließen', exact: true })).toBeVisible();
  await expect(drawer).toHaveAttribute('inert', '');
  expect(await page.evaluate(() => {
    const controls = [...document.querySelectorAll('.details-pin-btn, .details-chevron-btn')];
    return controls.length === 2 && controls.every((el, i) => el === window.originalDrawerControls[i]);
  })).toBe(true);
  await page.evaluate(() => {
    for (const selector of ['.document-flip__card', '.document-flip__paper', '.document-flip__reverse']) {
      document.querySelector(selector).getAnimations().forEach(effect => effect.finish());
    }
  });
  await expect(drawer).not.toHaveAttribute('inert', '');
  await expect(drawer).toHaveCSS('opacity', '1');
  await expect(page.getByRole('button', { name: 'Dokumentdetails schließen', exact: true })).toBeVisible();
  await expect(row).toHaveClass(/document-row--active/);
  await clickDocumentTurn(page);
  await expect(page.locator('.preview-layout__drawer')).toHaveClass(/pm-drawer--collapsed/);
  await page.getByText('Alle Notizen', { exact: true }).first().click();
  await expect(page.locator('.notes-ws__heading')).toHaveText('Notizen');
  await page.getByText('Alle Dokumente', { exact: true }).first().click();
  await row.click();
  await expect(page.locator('.preview-layout__drawer')).toHaveClass(/pm-drawer--expanded/);
  await expect(page.locator('.document-flip')).not.toHaveClass(/document-flip--back/);
  expect(await page.evaluate(() => localStorage.getItem('pm.drawerExpanded'))).toBe('1');
});

test('selecting another document keeps its back and ignores superseded connection responses', async ({ page }) => {
  await mockApi(page);
  const docs = ['A', 'B', 'C'].map((label, index) => ({
    id: `10000000-0000-4000-8000-${String(index + 1).padStart(12, '0')}`,
    original_filename: `Dokument ${label}.pdf`, display_name: `Dokument ${label}`,
    correspondent_name: `Absender ${label}`,
    notes: '', document_date: null, status: 'ready', ocr_status: 'not_started',
    text_source: 'none', embedding_status: 'not_started', is_deleted: false,
    is_unread: false, tags: [], files: [], jobs: [], flags: {}, page_count: 1,
    created_at: '2026-10-01T10:00:00Z', updated_at: '2026-10-01T10:00:00Z',
  }));
  const releases = [];
  let oldFinished = 0;
  await page.route('**/api/**', async route => {
    const url = new URL(route.request().url());
    const json = body => route.fulfill({ json: body });
    if (url.pathname === '/api/documents') return json({ items: docs, total: 3, limit: 100, offset: 0 });
    if (url.pathname === '/api/notes' && url.searchParams.get('document_id')) {
      const doc = docs.find(item => item.id === url.searchParams.get('document_id'));
      if (doc) return json({ items: [{ id: `note-${doc.id}`, title: `Notiz zu ${doc.display_name}` }] });
    }
    const doc = docs.find(item => url.pathname.startsWith(`/api/documents/${item.id}`));
    if (!doc) return route.fallback();
    if (url.pathname.endsWith('/file')) return route.fulfill({ contentType: 'application/pdf', body: syntheticDocumentPdf() });
    if (url.pathname.endsWith('/related')) {
      if (doc.id === docs[1].id) await new Promise(resolve => releases.push(resolve));
      await json({ items: [{ id: `related-${doc.id}`, title: `Verbindung zu ${doc.display_name}`, same_correspondent: true, shared_tags: [] }] });
      if (doc.id === docs[1].id) oldFinished++;
      return;
    }
    if (url.pathname.endsWith('/learn-highlights')) return json({ items: [{ id: `highlight-${doc.id}`, note_id: `note-${doc.id}`, quote: `Markierung zu ${doc.display_name}`, color: 'important', page: 1 }] });
    if (url.pathname === `/api/documents/${doc.id}`) return json(doc);
    return route.fallback();
  });
  try {
    await login(page);
    const row = index => page.locator(`[data-document-id="${docs[index].id}"]`);
    await row(0).click();
    await clickDocumentTurn(page);
    const reverse = page.getByRole('region', { name: 'Zusammenhänge zum Dokument' });
    await expect(reverse.getByRole('button', { name: /Verbindung zu Dokument A/ })).toBeVisible();
    await row(1).click();
    await expect.poll(() => releases.length).toBeGreaterThan(0);
    await expect(page.locator('.document-flip')).toHaveClass(/document-flip--back/);
    await expect(reverse.locator('.document-flip__heading p')).toHaveText('Dokument B · Absender B · 1 Seite');
    await expect(reverse.getByRole('button', { name: /Notiz zu Dokument A/ })).toHaveCount(0);
    await row(2).click();
    await expect(reverse.locator('.document-flip__heading p')).toHaveText('Dokument C · Absender C · 1 Seite');
    for (const title of ['Verbindung zu Dokument C', 'Notiz zu Dokument C', 'Markierung zu Dokument C']) {
      await expect(reverse.getByRole('button', { name: new RegExp(title) })).toBeVisible();
    }
    releases.splice(0).forEach(resolve => resolve());
    await expect.poll(() => oldFinished).toBeGreaterThan(0);
    await expect(reverse.getByRole('button', { name: /Verbindung zu Dokument C/ })).toBeVisible();
    await expect(reverse.getByText('Verbindung zu Dokument B', { exact: true })).toHaveCount(0);
    const drawer = page.locator('.preview-layout__drawer');
    await expect(drawer).toHaveAttribute('inert', '');
    await expect(drawer).not.toBeVisible();
    await expect(drawer).toHaveCSS('height', '0px');
    await expect(page.locator('.details-chevron-btn')).toBeHidden();
    await expect(page.locator('.details-pin-btn')).toBeHidden();
    await expect(page.locator('.document-flip__live .pdf-preview--document-ready')).toBeAttached();
    await clickDocumentTurn(page, true);
    await expect(page.locator('.document-flip')).not.toHaveClass(/document-flip--turning|document-flip--back/);
    await expect(row(2)).toHaveClass(/document-row--active/);
    await expect(page.locator('.details-drawer__subtitle')).toHaveText('Dokument C');
    await expect(drawer).not.toHaveAttribute('inert', '');
    await row(0).click();
    await expect(page.locator('.document-flip')).not.toHaveClass(/document-flip--back/);
  } finally { releases.splice(0).forEach(resolve => resolve()); }
});

async function openTrashWithMixedItems(page) {
  await mockApi(page);
  const documents = [1, 2].map(index => ({
    id: `trash-doc-${index}`, original_filename: `Papierkorb-Dokument ${index}.pdf`,
    display_name: `Papierkorb-Dokument ${index}`, document_date: null,
    status: 'ready', ocr_status: 'not_started', embedding_status: 'not_started',
    text_source: 'none', is_deleted: true, is_unread: false,
    tags: [], files: [], jobs: [], flags: {}, page_count: 0,
    created_at: '2026-10-01T10:00:00Z', updated_at: '2026-10-19T10:00:00Z',
  }));
  const notes = [1, 2].map(index => ({
    id: `trash-note-${index}`, title: `Papierkorb-Notiz ${index}`,
    preview: `Inhalt der Notiz ${index}`, is_deleted: true, is_template: false,
    tags: [], revision: 1, collection_id: null, notebook_id: null,
    created_at: '2026-10-01T10:00:00Z', updated_at: '2026-10-19T10:00:00Z',
    deleted_at: '2026-10-19T10:00:00Z',
    body_json: { type: 'doc', content: [{ type: 'paragraph', content: [{ type: 'text', text: `Inhalt der Notiz ${index}` }] }] },
  }));
  await page.route('**/api/**', route => {
    const url = new URL(route.request().url());
    const json = body => route.fulfill({ json: body });
    if (url.pathname === '/api/sidebar/counts') return json({ all_documents: 1, trash_count: 4 });
    if (url.pathname === '/api/documents' && url.searchParams.get('in_trash') === 'true') {
      return json({ items: documents, total: documents.length, offset: 0 });
    }
    const document = documents.find(item => url.pathname === `/api/documents/${item.id}`);
    if (document) return json(document);
    if (url.pathname === '/api/notes' && url.searchParams.get('in_trash') === 'true') {
      return json({ items: notes, total: notes.length, has_more: false });
    }
    const note = notes.find(item => url.pathname === `/api/notes/${item.id}`);
    if (note) return json(note);
    return route.fallback();
  });
  await login(page);
  await page.locator('.sidebar-foot__actions').getByRole('button', { name: 'Weitere Aktionen', exact: true }).click();
  await page.locator('.sidebar-foot__more-menu').getByText('Papierkorb', { exact: false }).click();
  await expect(page.locator('[data-document-id="trash-doc-1"]')).toBeVisible();
  await expect(page.locator('[data-trash-note-id="trash-note-2"]')).toBeVisible();
}

test('trash keeps one selection when switching between documents and notes', async ({ page }) => {
  await openTrashWithMixedItems(page);
  const document = page.locator('[data-document-id="trash-doc-1"]');
  const firstNote = page.locator('[data-trash-note-id="trash-note-1"]');
  const secondNote = page.locator('[data-trash-note-id="trash-note-2"]');
  const selected = page.locator('.document-row--active, .document-row--selected');

  await document.click();
  await expect(document).toHaveClass(/document-row--active/);
  await firstNote.click();
  await expect(firstNote).toHaveClass(/document-row--active/);
  await expect(selected).toHaveCount(1);
  await expect(page.locator('.note-preview__title')).toHaveText('Papierkorb-Notiz 1');

  await secondNote.focus();
  await secondNote.press('Space');
  await expect(secondNote).toHaveClass(/document-row--active/);
  await expect(selected).toHaveCount(1);
  await expect(page.locator('.note-preview__title')).toHaveText('Papierkorb-Notiz 2');

  await document.focus();
  await document.press('Enter');
  await expect(document).toHaveClass(/document-row--active/);
  await expect(selected).toHaveCount(1);
  await expect(page.locator('.note-preview')).toHaveCount(0);
});

test('trash treats Cmd and Ctrl clicks as single selection', async ({ page }) => {
  await openTrashWithMixedItems(page);
  const selected = page.locator('.document-row--active, .document-row--selected');
  const firstDocument = page.locator('[data-document-id="trash-doc-1"]');
  const secondDocument = page.locator('[data-document-id="trash-doc-2"]');
  const note = page.locator('[data-trash-note-id="trash-note-1"]');

  await firstDocument.click();
  await secondDocument.click({ modifiers: ['Meta'] });
  await expect(secondDocument).toHaveClass(/document-row--active/);
  await expect(selected).toHaveCount(1);
  await expect(page.getByRole('toolbar', { name: 'Batch-Aktionen' })).toHaveCount(0);

  // macOS verwendet echte Ctrl-Klicks für das Kontextmenü. Den normalen
  // Browser-Klick mit Ctrl separat auslösen, um auch diesen Auswahlpfad zu prüfen.
  await note.dispatchEvent('click', { ctrlKey: true });
  await expect(note).toHaveClass(/document-row--active/);
  await expect(selected).toHaveCount(1);
  await firstDocument.dispatchEvent('click', { ctrlKey: true });
  await expect(firstDocument).toHaveClass(/document-row--active/);
  await expect(selected).toHaveCount(1);
  await expect(page.getByRole('toolbar', { name: 'Batch-Aktionen' })).toHaveCount(0);
});

test('failed login stays usable, successful login opens workspace', async ({ page }) => {
  await mockApi(page);
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.goto('/login');
  await page.getByLabel('Benutzername oder E-Mail').fill('review');
  await page.getByLabel('Passwort', { exact: true }).fill('wrong-password');
  await page.getByRole('button', { name: 'Anmelden', exact: true }).click();
  await expect(page.getByRole('alert')).toBeVisible();
  await login(page);
  await expect(page.getByText('Prüfbeleg', { exact: true }).first()).toBeVisible();
  await expect(page.getByText('Zuletzt bearbeitet', { exact: true }).first()).toBeVisible();
  await expect(page.getByText('Angepinnt', { exact: true }).first()).toBeVisible();
  await page.getByText('Zuletzt bearbeitet', { exact: true }).first().click();
  await expect(page.locator('.notes-ws__heading')).toHaveText('Zuletzt bearbeitet', { timeout: 15_000 });
  await page.getByText('Angepinnt', { exact: true }).first().click();
  await expect(page.locator('.notes-ws__heading')).toHaveText('Angepinnt');
  await expect(page.locator('.sidebar-foot__actions').getByRole('button', { name: /in Bearbeitung|fehlgeschlagen/ })).toHaveCount(0);
  expect(errors).toEqual([]);
});

test('sidebar footer shows activity only while work is running and keeps shortcuts in overflow', async ({ page }, testInfo) => {
  await mockApi(page);
  await page.route('**/api/jobs/activity', async (route) => {
    await route.fulfill({ json: {
      jobs: [{
        id: 'job-1', document_id: docId, document_title: 'Prüfbeleg',
        status: 'running', type: 'OCR',
      }],
      ocr_backlog: { total: 1, done: 0, pending: 1, failed: 0 },
      backup: null,
    } });
  });
  await login(page);

  const footerActions = page.locator('.sidebar-foot__actions');
  await expect(footerActions.locator(':scope > .v-btn')).toHaveCount(3);
  const activityButton = footerActions.getByRole('button', { name: /1 Vorgang\/Vorgänge in Bearbeitung/ });
  await expect(activityButton).toBeVisible();
  await expect(footerActions.getByRole('button', { name: 'Einstellungen', exact: true })).toBeVisible();

  await activityButton.click();
  const activityPanel = page.locator('.activity-card');
  await expect(activityPanel).toBeVisible();
  const [activityButtonBox, activityPanelBox] = await Promise.all([
    activityButton.boundingBox(),
    activityPanel.boundingBox(),
  ]);
  expect(activityPanelBox.y + activityPanelBox.height).toBeLessThanOrEqual(activityButtonBox.y + 4);
  await page.keyboard.press('Escape');

  const moreButton = footerActions.getByRole('button', { name: 'Weitere Aktionen', exact: true });
  await moreButton.click();
  const overflowMenu = page.locator('.sidebar-foot__more-menu');
  await expect(overflowMenu).toBeVisible();
  await expect(overflowMenu.getByText('Tastenkürzel', { exact: true })).toBeVisible();
  await expect(overflowMenu.getByText('Aktivität', { exact: true })).toHaveCount(0);
  await expect(overflowMenu.getByText('Papierkorb', { exact: false })).toBeVisible();
  await page.waitForTimeout(250); // Overlay-Transition vor dem visuellen Snapshot abschließen.
  await page.screenshot({ path: testInfo.outputPath('sidebar-footer-overflow.png') });
});

test('Lernraum keeps one navigable path from course to focused learning', async ({ page }) => {
  await mockApi(page);
  const courseId = '30000000-0000-4000-8000-000000000001';
  const sheetId = '40000000-0000-4000-8000-000000000001';
  const course = {
    id: courseId, title: 'Computergrafik', session_count: 1, sheet_count: 1, card_count: 2,
    proficiency: { total: 2, strong: 1, medium: 0, weak: 0, open: 1 },
  };
  const sheet = {
    id: sheetId, course_id: courseId, session_id: 'session-1', title: 'Rasterisierung',
    status: 'in_progress', is_favorite: false, card_count: 2, kind_summary: 'gemischt',
  };
  const cards = [
    { id: 'card-1', sheet_id: sheetId, kind: 'fakt', front: 'Was ist ein Fragment?', back: 'Ein Kandidat für ein Pixel.', status: 'open' },
    { id: 'card-2', sheet_id: sheetId, kind: 'verstaendnis', front: 'Warum wird gerastert?', back: 'Um Geometrie auf Pixel abzubilden.', status: 'strong' },
  ];
  let sheetDeleted = false;

  await page.route('**/api/learn/**', async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body) => route.fulfill({ status: 200, json: body });
    if (path === '/api/learn/courses') return json({ items: [course] });
    if (path === `/api/learn/courses/${courseId}` && request.method() === 'PATCH') {
      Object.assign(course, request.postDataJSON());
      return json(course);
    }
    if (path === `/api/learn/courses/${courseId}/board`) return json({ course, sessions: [{ id: 'session-1', title: 'Vorlesung 1', sheets: sheetDeleted ? [] : [sheet] }], loose_sheets: [] });
    if (path === '/api/learn/sheets') return json({ items: sheetDeleted ? [] : [sheet] });
    if (path === `/api/learn/sheets/${sheetId}` && request.method() === 'PATCH') {
      Object.assign(sheet, request.postDataJSON());
      return json(sheet);
    }
    if (path === `/api/learn/sheets/${sheetId}` && request.method() === 'DELETE') {
      sheetDeleted = true;
      return json({ ok: true });
    }
    if (path === `/api/learn/sheets/${sheetId}/cards`) return json({ items: cards });
    if (path === '/api/learn/markers') return json({ items: [] });
    if (path.startsWith('/api/learn/cards/') && path.endsWith('/review')) return json({ ...cards[0], status: request.postDataJSON().status });
    return json({});
  });

  await login(page);
  await page.goto('/lernen');
  const crumbs = page.locator('.lr-crumbs');
  const titleBox = () => page.locator('.lr-title').evaluate((element) => {
    const { left, top } = element.getBoundingClientRect();
    return { left, top };
  });
  await expect(page.getByRole('heading', { name: 'Lernraum', exact: true })).toBeVisible();
  await expect(page.locator('.lr-header-progress')).toBeVisible();
  await expect(crumbs.locator('[aria-current="page"]')).toHaveText('Startseite');
  const homeTitle = await titleBox();
  await expect(page.getByRole('button', { name: 'Kurs anlegen', exact: true })).toHaveCount(0);

  // Kurs: Brotkrumen führen zurück, Fortschritt sitzt im Kopf, Lernen startet je Lernblatt.
  await page.getByRole('button', { name: 'Kurs „Computergrafik“ öffnen' }).click();
  await expect(page).toHaveURL(new RegExp(`course=${courseId}`));
  await expect(page.getByRole('heading', { name: 'Computergrafik', exact: true })).toBeVisible();
  await expect(crumbs.getByRole('button', { name: 'Startseite', exact: true })).toBeVisible();
  expect(await titleBox()).toEqual(homeTitle);
  await expect(page.locator('.lr-header-progress')).toBeVisible();
  await expect(page.locator('.lr-course-overview')).toHaveCount(0);
  await expect(page.locator('.lr-sheet-tile').getByRole('button', { name: 'Jetzt lernen', exact: true })).toBeVisible();
  await page.locator('.lr-title-edit').click();
  await expect(page.locator('.lr-title-input')).toHaveValue('Computergrafik');
  await page.locator('.lr-title-input').fill('Grafik Grundlagen');
  await page.locator('.lr-title-input').press('Enter');
  await expect(page.getByRole('heading', { name: 'Grafik Grundlagen', exact: true })).toBeVisible();
  await page.getByRole('button', { name: '„Rasterisierung“ umbenennen' }).click();
  await page.getByLabel('Lernblattname').fill('Rastergrafik');
  await page.getByLabel('Lernblattname').press('Enter');
  await expect(page.locator('.lr-sheet-tile .lr-course-name')).toHaveText('Rastergrafik');

  // Lernblatt: eine Ebene tiefer, Brotkrume führt zum Kurs zurück.
  await page.getByRole('button', { name: 'Lernblatt „Rastergrafik“ öffnen' }).click();
  await expect(page).toHaveURL(new RegExp(`sheet=${sheetId}`));
  await expect(page.getByRole('heading', { name: 'Rastergrafik', exact: true })).toBeVisible();
  expect(await titleBox()).toEqual(homeTitle);
  await crumbs.getByRole('button', { name: 'Grafik Grundlagen', exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`course=${courseId}$`));

  // Fokussiertes Lernen mit definiertem Rückweg zum Lernblatt.
  await page.locator('.lr-sheet-tile').getByRole('button', { name: 'Jetzt lernen', exact: true }).click();
  await expect(page.locator('.lr-learning-focus')).toBeVisible();
  await expect(page.locator('.lr-focus-card-face--front').getByText('Was ist ein Fragment?', { exact: true })).toBeVisible();
  await expect(page).toHaveURL(/learn=1/);
  await page.locator('.lr-focus-exit').click();
  await page.locator('.lr-learn-exit-confirm').click();
  await expect(page.locator('.lr-learning-focus')).toHaveCount(0);
  await expect(page).toHaveURL(new RegExp(`sheet=${sheetId}`));
  await expect(page).not.toHaveURL(/learn=1/);

  await crumbs.getByRole('button', { name: 'Grafik Grundlagen', exact: true }).click();
  page.once('dialog', (dialog) => dialog.accept());
  await page.getByRole('button', { name: '„Rastergrafik“ löschen' }).click();
  await expect(page.locator('.lr-sheet-tile')).toHaveCount(0);
});

test('title-sorted notes form one alphabetical list without date headings', async ({ page }) => {
  await mockApi(page);
  await page.addInitScript(() => {
    localStorage.setItem('pm-notes-list-preferences-v1', JSON.stringify({ sortMode: 'title' }));
  });
  await page.route(/^.*\/api\/notes(?:\?.*)?$/, async (route) => {
    await route.fulfill({ json: { items: [
      {
        id: '30000000-0000-4000-8000-000000000010', title: 'Zulu', preview: 'Neue Notiz',
        created_at: '2026-09-20T10:00:00Z', updated_at: '2026-09-20T10:00:00Z', is_favorite: false,
      },
      {
        id: '30000000-0000-4000-8000-000000000011', title: 'Alpha', preview: 'Ältere Notiz',
        created_at: '2026-09-01T10:00:00Z', updated_at: '2026-09-01T10:00:00Z', is_favorite: false,
      },
    ] } });
  });
  await login(page);

  await page.getByText('Alle Notizen', { exact: true }).click();
  await expect(page.locator('.notes-ws__item-title')).toHaveText(['Alpha', 'Zulu']);
  await expect(page.locator('.notes-ws__group-heading')).toHaveCount(0);

  const showListButton = page.getByRole('button', { name: 'Notizenliste einblenden' });
  if (await showListButton.isVisible()) await showListButton.click();
  const viewMenuButton = page.getByRole('button', { name: 'Titel · Auto', exact: true });
  await viewMenuButton.click();
  await expect(page.getByText('Sortieren nach', { exact: true })).toBeVisible();
  await expect(page.getByText('Gruppieren', { exact: true })).toBeVisible();
  await page.getByText('Nach Notizbuch', { exact: true }).click();
  await expect(page.locator('.list-action-toolbar__action-btn').filter({ hasText: 'Titel · Notizbuch' })).toBeVisible();
});

test('notes support recently-opened sorting plus notebook and pinned groups', async ({ page }) => {
  await mockApi(page);
  await page.addInitScript(() => {
    if (!localStorage.getItem('pm-notes-list-preferences-v1')) {
      localStorage.setItem('pm-notes-list-preferences-v1', JSON.stringify({
        sortMode: 'opened', grouping: 'none',
      }));
    }
  });
  const notes = [
    {
      id: '30000000-0000-4000-8000-000000000020', title: 'Alpha', preview: 'Angepinnt',
      notebook_id: 'notebook-work', is_favorite: false,
      created_at: '2026-09-01T10:00:00Z', updated_at: '2026-09-20T10:00:00Z',
      last_opened_at: '2026-09-21T10:00:00Z',
    },
    {
      id: '30000000-0000-4000-8000-000000000021', title: 'Bravo', preview: 'Zuletzt geöffnet',
      notebook_id: 'notebook-private', is_favorite: false,
      created_at: '2026-09-02T10:00:00Z', updated_at: '2026-09-18T10:00:00Z',
      last_opened_at: '2026-09-24T10:00:00Z',
    },
    {
      id: '30000000-0000-4000-8000-000000000022', title: 'Charlie', preview: 'Ohne Ablage',
      notebook_id: null, is_favorite: false,
      created_at: '2026-09-03T10:00:00Z', updated_at: '2026-09-19T10:00:00Z',
      last_opened_at: '2026-09-23T10:00:00Z',
    },
  ];
  await page.route(/^.*\/api\/notes(?:\?.*)?$/, async (route) => {
    await route.fulfill({ json: { items: notes } });
  });
  await page.route(/^.*\/api\/notes\/notebooks(?:\?.*)?$/, async (route) => {
    await route.fulfill({ json: { items: [
      { id: 'notebook-work', name: 'Arbeit', note_count: 1 },
      { id: 'notebook-private', name: 'Privat', note_count: 1 },
    ] } });
  });
  await login(page);

  await page.getByText('Alle Notizen', { exact: true }).click();
  await expect(page.locator('.notes-ws__item-title')).toHaveText(['Bravo', 'Charlie', 'Alpha']);

  await page.evaluate(() => localStorage.setItem('pm-notes-list-preferences-v1', JSON.stringify({
    sortMode: 'title', grouping: 'notebook',
  })));
  await page.reload();
  await page.getByText('Alle Notizen', { exact: true }).click();
  const showNotebookGroups = page.getByRole('button', { name: 'Notizenliste einblenden' });
  if (await showNotebookGroups.isVisible()) await showNotebookGroups.click();
  await expect(page.locator('.notes-ws__group-heading')).toHaveText(['Arbeit', 'Privat', 'Ohne Notizbuch']);

  // Eine früher gespeicherte Favoriten-Gruppierung gibt es nicht mehr (Notizen
  // kennen nur Pins): Sie fällt auf „Automatisch" zurück, ohne Favoriten-Block.
  await page.evaluate(() => localStorage.setItem('pm-notes-list-preferences-v1', JSON.stringify({
    sortMode: 'title', grouping: 'favorites',
  })));
  await page.reload();
  await page.getByText('Alle Notizen', { exact: true }).click();
  const showFallbackGroups = page.getByRole('button', { name: 'Notizenliste einblenden' });
  if (await showFallbackGroups.isVisible()) await showFallbackGroups.click();
  await expect(page.locator('.notes-ws__item-title')).toHaveText(['Alpha', 'Bravo', 'Charlie']);
  await expect(page.locator('.notes-ws__group-heading', { hasText: 'Favoriten' })).toHaveCount(0);

  // Die angepinnte Notiz steht in jeder Gruppierung als eigener Block ganz oben.
  notes[2].pinned_at = '2026-09-25T10:00:00Z';
  await page.evaluate(() => localStorage.setItem('pm-notes-list-preferences-v1', JSON.stringify({
    sortMode: 'title', grouping: 'notebook',
  })));
  await page.reload();
  await page.getByText('Alle Notizen', { exact: true }).click();
  const showPinnedGroups = page.getByRole('button', { name: 'Notizenliste einblenden' });
  if (await showPinnedGroups.isVisible()) await showPinnedGroups.click();
  await expect(page.locator('.notes-ws__group-heading')).toHaveText(['Angepinnt', 'Arbeit', 'Privat']);
  await expect(page.locator('.notes-ws__item-title').first()).toHaveText('Charlie');
  await expect(page.locator('.notes-ws__item-pin').first()).toHaveAttribute('aria-pressed', 'true');
});

test('command palette finds and opens individual notes', async ({ page }) => {
  await mockApi(page);
  const noteId = '30000000-0000-4000-8000-000000000030';
  const note = {
    id: noteId, title: 'Projektgedanke', preview: 'Ideen für die nächste Etappe',
    body_json: { type: 'doc', content: [{ type: 'paragraph', content: [{ type: 'text', text: 'Ideen für die nächste Etappe' }] }] },
    notebook_id: 'notebook-ideas', is_favorite: false, pinned_at: '2026-09-22T10:00:00Z',
    created_at: '2026-09-01T10:00:00Z', updated_at: '2026-09-20T10:00:00Z',
    last_opened_at: '2026-09-23T10:00:00Z',
  };
  await page.route(/^.*\/api\/notes(?:\?.*)?$/, async (route) => {
    await route.fulfill({ json: { items: [note] } });
  });
  await page.route(/^.*\/api\/notes\/notebooks(?:\?.*)?$/, async (route) => {
    await route.fulfill({ json: { items: [{ id: 'notebook-ideas', name: 'Ideen', note_count: 1 }] } });
  });
  await page.route(`**/api/notes/${noteId}`, async (route) => {
    await route.fulfill({ json: note });
  });
  await page.route(`**/api/notes/${noteId}/opened`, async (route) => {
    await route.fulfill({ json: { id: noteId, last_opened_at: '2026-09-24T10:00:00Z' } });
  });
  await login(page);

  await page.keyboard.press('Control+K');
  const palette = page.getByRole('dialog', { name: 'Befehle und Suche' });
  await expect(palette).toBeVisible();
  await palette.getByRole('combobox', { name: 'Aktion oder Suche' }).fill('Projektgedanke');
  await expect(palette.getByText('Notizen', { exact: true })).toBeVisible();
  await expect(palette.getByText('Angepinnt · Ideen', { exact: true })).toBeVisible();
  await palette.getByText('Projektgedanke', { exact: true }).click();

  await expect(page.getByRole('textbox', { name: 'Titel der Notiz' })).toHaveValue('Projektgedanke');
  await expect(page.getByRole('region', { name: 'Notizbereich' })).toContainText('Ideen für die nächste Etappe');
});

test('command palette creates a new note and focuses its editor', async ({ page }) => {
  await mockApi(page);
  const noteId = '30000000-0000-4000-8000-000000000031';
  let createRequests = 0;
  const createdNote = {
    id: noteId, title: '', preview: '',
    body_json: { type: 'doc', content: [{ type: 'paragraph' }] },
    notebook_id: null, collection_id: null, is_favorite: false,
    created_at: '2026-09-24T11:00:00Z', updated_at: '2026-09-24T11:00:00Z',
    last_opened_at: null,
  };
  await page.route(/^.*\/api\/notes(?:\?.*)?$/, async (route) => {
    if (route.request().method() === 'POST') {
      createRequests += 1;
      return route.fulfill({ json: createdNote });
    }
    return route.fulfill({ json: { items: [] } });
  });
  await page.route(`**/api/notes/${noteId}/opened`, async (route) => {
    await route.fulfill({ json: { id: noteId, last_opened_at: '2026-09-24T11:00:01Z' } });
  });
  await login(page);

  await page.keyboard.press('Control+K');
  const palette = page.getByRole('dialog', { name: 'Befehle und Suche' });
  await palette.getByRole('combobox', { name: 'Aktion oder Suche' }).fill('Neue Notiz erstellen');
  await palette.getByText('Neue Notiz erstellen', { exact: true }).click();

  await expect.poll(() => createRequests).toBe(1);
  await expect(page.getByRole('textbox', { name: 'Titel der Notiz' })).toHaveValue('');
  await expect(page.locator('.tiptap[contenteditable="true"]')).toBeFocused();
});

test('dashboard header offers colored import and note quick actions', async ({ page }) => {
  await mockApi(page);
  const noteId = '30000000-0000-4000-8000-000000000032';
  let createRequests = 0;
  const createdNote = {
    id: noteId, title: '', preview: '',
    body_json: { type: 'doc', content: [{ type: 'paragraph' }] },
    notebook_id: null, collection_id: null, is_favorite: false,
    created_at: '2026-09-24T12:00:00Z', updated_at: '2026-09-24T12:00:00Z',
    last_opened_at: null,
  };
  await page.route(/^.*\/api\/notes(?:\?.*)?$/, async (route) => {
    if (route.request().method() === 'POST') {
      createRequests += 1;
      return route.fulfill({ json: createdNote });
    }
    return route.fulfill({ json: { items: [] } });
  });
  await page.route(`**/api/notes/${noteId}/opened`, async (route) => {
    await route.fulfill({ json: { id: noteId, last_opened_at: '2026-09-24T12:00:01Z' } });
  });
  await login(page);
  await page.getByText('Übersicht', { exact: true }).first().click();

  const actions = page.locator('.dash-head__actions');
  const importButton = actions.getByRole('button', { name: 'Dokument importieren', exact: true });
  const noteButton = actions.getByRole('button', { name: 'Notiz schreiben', exact: true });
  await expect(importButton).toBeVisible();
  await expect(noteButton).toBeVisible();
  await expect(importButton).toHaveClass(/dash-btn--import/);
  await expect(noteButton).toHaveClass(/dash-btn--note/);

  await actions.getByRole('button', { name: 'Anpassen', exact: true }).click();
  const widgetDialog = page.getByRole('dialog');
  const importToggle = widgetDialog.getByRole('switch', { name: 'Dokument importieren' });
  await expect(importToggle).toHaveAttribute('aria-checked', 'true');
  await importToggle.click();
  await expect(importButton).toHaveCount(0);
  await expect(noteButton).toHaveCount(1);
  await expect(importToggle).toHaveAttribute('aria-checked', 'false');
  await importToggle.click();
  await page.keyboard.press('Escape');
  await expect(importButton).toBeVisible();

  await importButton.click();
  await expect(page.getByRole('dialog').getByText('Importieren', { exact: true }).first()).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog').getByText('Importieren', { exact: true })).toHaveCount(0);

  await noteButton.click();
  await expect.poll(() => createRequests).toBe(1);
  await expect(page.locator('.tiptap[contenteditable="true"]')).toBeFocused();
});

test('global search opens the selected result in its list when cleared', async ({ page }, testInfo) => {
  await mockApi(page);
  const selectedDocId = '10000000-0000-4000-8000-000000000002';
  const listDocuments = [
    { id: docId, original_filename: 'Prüfbeleg.pdf', display_name: 'Prüfbeleg' },
    { id: selectedDocId, original_filename: 'Prüfbericht.pdf', display_name: 'Prüfbericht', snippet: 'Prüf-<mark>bericht</mark> bestätigt' },
  ].map((doc) => ({
    ...doc, notes: '', document_date: null, status: 'ready', ocr_status: 'not_started',
    text_source: 'none', embedding_status: 'not_started', is_deleted: false,
    is_unread: false, tags: [], files: [], jobs: [], flags: {}, page_count: 0,
    created_at: '2026-09-01T10:00:00Z', updated_at: '2026-09-01T10:00:00Z',
  }));
  await page.route(/^.*\/api\/documents(?:\?.*)?$/, async (route) => {
    await route.fulfill({ json: { items: listDocuments, total: listDocuments.length, limit: 100, offset: 0 } });
  });
  await page.route(`**/api/documents/${selectedDocId}`, async (route) => {
    await route.fulfill({ json: listDocuments[1] });
  });
  await page.route(/^.*\/api\/notes(?:\?.*)?$/, async (route) => {
    await route.fulfill({ json: { items: [{
      id: '30000000-0000-4000-8000-000000000001', title: 'Prüfnotiz', preview: 'Prüfbeleg erklärt',
      created_at: '2026-09-01T10:00:00Z', updated_at: '2026-09-01T10:00:00Z',
    }] } });
  });
  await page.route('**/api/notes/30000000-0000-4000-8000-000000000001', async (route) => {
    await route.fulfill({ json: {
      id: '30000000-0000-4000-8000-000000000001', title: 'Prüfnotiz',
      body_json: { type: 'doc', content: [{ type: 'paragraph', content: [{ type: 'text', text: 'Prüfbeleg erklärt' }] }] },
      created_at: '2026-09-01T10:00:00Z', updated_at: '2026-09-01T10:00:00Z',
    } });
  });
  await login(page);

  await page.getByPlaceholder('Überall suchen …').fill('Prüf');
  await expect(page.getByRole('heading', { name: 'Suchergebnisse' })).toBeVisible();
  const resultsHeader = page.locator('.global-results__header');
  await expect(resultsHeader.locator('.panel-middle__heading')).toHaveText('Suchergebnisse');
  await expect(resultsHeader.locator('.panel-middle__count')).toContainText('Treffer');
  await expect(resultsHeader.locator('input')).toHaveCount(0);
  await expect(page.getByRole('heading', { name: /Dokumente/ })).toBeVisible();
  await expect(page.getByRole('heading', { name: /Notizen/ })).toBeVisible();
  await expect(page.getByRole('region', { name: 'Globale Suchergebnisse' }).getByText('Prüfnotiz')).toBeVisible();
  const selectedSnippet = page.getByRole('region', { name: 'Globale Suchergebnisse' }).locator('.global-results__snippet').filter({ hasText: 'Prüf-bericht bestätigt' });
  await expect(selectedSnippet.locator('mark')).toHaveText('bericht');
  await expect(selectedSnippet).not.toContainText('<mark>');
  await page.getByRole('button', { name: 'Standard', exact: true }).click();
  await page.getByText('Name Z–A', { exact: true }).click();
  await expect(page.locator('.global-results__group').first().locator('li').first()).toContainText('Prüfbericht');
  await page.getByRole('button', { name: 'Alle Treffer', exact: true }).click();
  await page.getByText('Notizen', { exact: true }).last().click();
  await expect(page.getByRole('heading', { name: /Dokumente/ })).toHaveCount(0);
  await expect(page.getByRole('heading', { name: /Notizen/ })).toBeVisible();
  await expect(page.locator('.global-results__header .panel-middle__count')).toContainText('1 Treffer');
  await page.getByRole('button', { name: 'Notizen', exact: true }).click();
  await page.getByText('Alle Treffer', { exact: true }).last().click();
  await page.getByRole('button', { name: /^Prüfbericht/ }).click();
  // Dokumenttreffer nutzen das reguläre Vorschau-Panel inkl. Detailschublade.
  await expect(page.getByRole('region', { name: 'Suchtreffer-Vorschau' })).toHaveCount(0);
  await expect(page.getByRole('region', { name: 'PDF Vorschau' })).toBeVisible();
  await expect(page.getByPlaceholder('Dokumentname…')).toHaveValue('Prüfbericht');
  await expect(page.locator('.global-results__open')).toHaveCount(0);
  await page.screenshot({ path: testInfo.outputPath('global-search-split.png') });
  await page.getByPlaceholder('Überall suchen …').fill('');
  await expect(page.getByLabel('Diese Dokumentliste durchsuchen')).toBeVisible();
  await expect(page.getByPlaceholder('Überall suchen …')).toHaveValue('');
  await expect(page.getByRole('heading', { name: 'Suchergebnisse' })).toHaveCount(0);
  await expect(page.locator(`.document-row--active[data-document-id="${selectedDocId}"]`)).toBeVisible();
  await expect(page.getByPlaceholder('Dokumentname…')).toHaveValue('Prüfbericht');
  await expect(page.getByRole('region', { name: 'PDF Vorschau' })).toBeVisible();

  await page.getByText('Alle Notizen', { exact: true }).click();
  const showNotesList = page.getByRole('button', { name: 'Notizenliste einblenden' });
  await expect(showNotesList).toBeVisible();
  await showNotesList.click();
  await page.getByLabel('Notizen durchsuchen', { exact: true }).fill('Prüf');
  await expect(page.getByText('Prüfnotiz')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Suchergebnisse' })).toHaveCount(0);

  await page.getByPlaceholder('Überall suchen …').fill('Prüf');
  await page.getByRole('region', { name: 'Globale Suchergebnisse' }).getByRole('button', { name: /^Prüfnotiz/ }).click();
  const preview = page.getByRole('region', { name: 'Suchtreffer-Vorschau' });
  await expect(preview.getByText('Notiz · Nur-Lese-Vorschau')).toBeVisible();
  await expect(preview).toContainText('Prüfbeleg erklärt');
  await page.screenshot({ path: testInfo.outputPath('global-search-note-preview.png') });
  await page.locator('.sidebar-search__field .v-field__clearable').click();
  await expect(page.getByRole('heading', { name: 'Suchergebnisse' })).toHaveCount(0);
  await expect(page.getByRole('textbox', { name: 'Titel der Notiz' })).toHaveValue('Prüfnotiz');
  await expect(page.getByRole('region', { name: 'Notizbereich' })).toContainText('Prüfbeleg erklärt');
  await expect(page.locator('.notes-ws__item.is-active[data-note-id="30000000-0000-4000-8000-000000000001"]')).toBeVisible();
});

test('global tag and document type results lead to their filtered lists', async ({ page }) => {
  await mockApi(page);
  await page.route(/^.*\/api\/tags(?:\?.*)?$/, async (route) => {
    await route.fulfill({ json: { items: [{ id: 'tag-1', name: 'Rechnung', usage_count: 1 }] } });
  });
  await page.route(/^.*\/api\/document-types(?:\?.*)?$/, async (route) => {
    await route.fulfill({ json: { items: [{ id: 'type-1', name: 'Rechnungstyp', usage_count: 1 }] } });
  });
  await login(page);

  await page.getByPlaceholder('Überall suchen …').fill('Rechnung');
  await expect(page.getByRole('heading', { name: 'Suchergebnisse' })).toBeVisible();
  await page.locator('.global-results__chip', { has: page.locator('.global-results__chip-label', { hasText: /^Rechnung$/ }) }).click();
  await page.getByPlaceholder('Überall suchen …').fill('');
  await expect(page.getByLabel('Tagliste durchsuchen')).toHaveValue('Rechnung');
  await expect(page.locator('.tag-row').filter({ hasText: 'Rechnung' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Suchergebnisse' })).toHaveCount(0);

  await page.getByPlaceholder('Überall suchen …').fill('Rechnungstyp');
  await expect(page.getByRole('heading', { name: 'Suchergebnisse' })).toBeVisible();
  await page.locator('.global-results__chip', { has: page.locator('.global-results__chip-label', { hasText: /^Rechnungstyp$/ }) }).click();
  await page.getByPlaceholder('Überall suchen …').fill('');
  await expect(page.getByLabel('Dokumenttypenliste durchsuchen')).toHaveValue('Rechnungstyp');
  await expect(page.locator('.tag-row').filter({ hasText: 'Rechnungstyp' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Suchergebnisse' })).toHaveCount(0);
});

test('note settings use the standard PaperMind header and grouped live preview', async ({ page }) => {
  await mockApi(page);
  await login(page);
  await page.getByRole('button', { name: 'Einstellungen', exact: true }).first().click();
  const nav = page.getByRole('tablist', { name: 'Einstellungskategorien' });
  const notesGroup = nav.locator('.pm-settings-nav__group').filter({ hasText: 'Notizen' });
  for (const name of ['Allgemein', 'Textdarstellung', 'Abstände', 'Textersetzung']) {
    await expect(notesGroup.getByRole('tab', { name, exact: true })).toBeVisible();
  }
  const preview = page.locator('.notes-settings-preview');

  await notesGroup.getByRole('tab', { name: 'Allgemein', exact: true }).click();
  await expect(page.getByText('Standardansicht und Sortierung deiner Notizen.')).toBeVisible();
  await expect(page.getByText('Standardansicht', { exact: true })).toBeVisible();
  await expect(preview).toHaveCount(0);

  await notesGroup.getByRole('tab', { name: 'Textdarstellung', exact: true }).click();
  await expect(page.getByText('Schreibbreite, Schrift und Lesekomfort anpassen.')).toBeVisible();
  await expect(preview).toContainText('Eine klare Überschrift');

  await notesGroup.getByRole('tab', { name: 'Abstände', exact: true }).click();
  await expect(page.getByText('Abstände und Gliederung', { exact: true })).toBeVisible();
  await expect(page.getByText('Abstand vor Überschriften', { exact: true })).toBeVisible();
  await expect(page.getByText('Abstand bei Inhaltsblöcken', { exact: true })).toBeVisible();
  await expect(preview).toContainText('Eine klare Überschrift');
});

test('document edits autosave and remain after reload', async ({ page }, testInfo) => {
  const { patches } = await mockApi(page);
  await login(page);
  await page.locator(`[data-document-id="${docId}"]`).click();
  const name = page.getByPlaceholder('Dokumentname…');
  if (!(await name.isVisible())) await page.getByRole('button', { name: 'Dokumentdetails öffnen', exact: true }).click();
  await expect(name).toHaveValue('Prüfbeleg');
  await name.fill('Gespeicherter Beleg');
  await expect.poll(() => patches.some((patch) => patch.display_name === 'Gespeicherter Beleg')).toBe(true);
  await expect(page.getByRole('tab')).toHaveText(['Überblick', 'Notizen', 'Ähnliche Dokumente']);
  await page.getByRole('tab', { name: 'Notizen', exact: true }).click();
  const notesPanel = page.getByRole('tabpanel', { name: 'Notizen', exact: true });
  await expect(notesPanel.locator('.pm-metadata-label, .doc-notes')).toHaveCount(0);
  await page.getByRole('textbox', { name: 'Notizen', exact: true }).fill('Eine dauerhaft gespeicherte Dokumentnotiz.');
  await page.getByRole('textbox', { name: 'Notizen', exact: true }).blur();
  await expect.poll(() => patches.some(patch => patch.notes === 'Eine dauerhaft gespeicherte Dokumentnotiz.')).toBe(true);
  await page.reload();
  await expect(page.getByText('Gespeicherter Beleg', { exact: true }).first()).toBeVisible();
  await page.locator(`[data-document-id="${docId}"]`).click();
  await page.getByRole('tab', { name: 'Notizen', exact: true }).click();
  await expect(page.getByRole('textbox', { name: 'Notizen', exact: true })).toHaveValue('Eine dauerhaft gespeicherte Dokumentnotiz.');
  await page.screenshot({ path: testInfo.outputPath('workspace.png') });
});

test('updated note editor accepts text and restores it after reload', async ({ page }) => {
  await mockApi(page);
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.goto('/dev/notes');
  await page.getByRole('button', { name: '＋ Neue Notiz', exact: true }).click();
  const editor = page.locator('.tiptap[contenteditable="true"]');
  await expect(editor).toBeVisible();
  await editor.fill('Notiz nach dem Editor-Update');
  await expect(page.getByText('Gespeichert', { exact: true })).toBeVisible();
  await page.reload();
  await expect(editor).toContainText('Notiz nach dem Editor-Update');
  expect(errors).toEqual([]);
});

const noteImportCollectionId = '50000000-0000-4000-8000-000000000001';
const archiveCollectionId = '50000000-0000-4000-8000-000000000002';
const noteImportArchive = title => ({ format:'papermind-note', version:1,
  source_id:'50000000-0000-4000-8000-000000000010', title,
  body_json:{type:'doc',content:[{type:'paragraph',content:[{type:'text',text:'Importierter Inhalt'}]}]},
  revision:1,is_template:false,created_at:'2026-10-22T10:00:00Z',updated_at:'2026-10-22T10:00:00Z',
  tags:[],collection:{name:'Archivsammlung'},notebook:null,history:[],images:[],
});

async function openNotesForArchiveImport(page,{allCollections=false}={}) {
  await mockApi(page);
  await page.addInitScript(({collectionId,allCollections})=>{
    localStorage.setItem('pm-notes-active-collection-v1',collectionId);
    localStorage.setItem('pm-notes-all-collections-v1',allCollections?'1':'0');
    localStorage.setItem('pm-notes-list-collapsed','0');
  },{collectionId:noteImportCollectionId,allCollections});
  const notes=[{id:'50000000-0000-4000-8000-000000000011',title:'Vorhandene Notiz',collection_id:noteImportCollectionId,
    notebook_id:null,is_template:false,is_deleted:false,revision:1,tags:[],preview:'Ausgangsnotiz',
    body_json:{type:'doc',content:[{type:'paragraph',content:[{type:'text',text:'Ausgangsnotiz'}]}]},
    created_at:'2026-10-22T09:00:00Z',updated_at:'2026-10-22T09:00:00Z'}];
  const uploads=[];
  await page.route('**/api/notes**',async route=>{
    const request=route.request(),url=new URL(request.url()),path=url.pathname;
    const json=body=>route.fulfill({json:body});
    if(path==='/api/notes/collections') return json({items:[
      {id:noteImportCollectionId,name:'Arbeit',note_count:notes.filter(note=>note.collection_id===noteImportCollectionId).length},
      {id:archiveCollectionId,name:'Archivsammlung',note_count:notes.filter(note=>note.collection_id===archiveCollectionId).length},
    ]});
    if(path==='/api/notes/notebooks') return json({items:[]});
    if(path==='/api/notes/import') {
      const form=await new Response(request.postDataBuffer(),{headers:{'Content-Type':request.headers()['content-type']}}).formData();
      // WebKit omits file bytes from intercepted multipart requests. The file
      // name identifies the synthetic archive; collection_id is read on the wire.
      const archive=noteImportArchive(form.get('file').name.replace(/\.papermind\.json$/,'')),collectionId=form.get('collection_id');
      uploads.push({collectionId,title:archive.title});
      const note={...notes[0],id:`50000000-0000-4000-8000-${String(20+uploads.length).padStart(12,'0')}`,
        title:archive.title,body_json:archive.body_json,collection_id:collectionId||archiveCollectionId};
      notes.push(note);return json(note);
    }
    if(path==='/api/notes') return json({items:notes.filter(note=>(!url.searchParams.has('collection_id')||note.collection_id===url.searchParams.get('collection_id'))
      && Boolean(note.is_template)===(url.searchParams.get('templates')==='true')),has_more:false});
    const note=notes.find(note=>path===`/api/notes/${note.id}`||path===`/api/notes/${note.id}/opened`);
    if(note) return json(path.endsWith('/opened')?{id:note.id,last_opened_at:'2026-10-22T12:00:00Z'}:note);
    return route.fallback();
  });
  await login(page);await page.getByText('Alle Notizen',{exact:true}).click();
  await expect(page.getByRole('textbox',{name:'Titel der Notiz',exact:true})).toHaveValue('Vorhandene Notiz');
  return {uploads,notes};
}

test('note archive file selection imports into the currently opened collection',async({page})=>{
  const {uploads,notes}=await openNotesForArchiveImport(page);
  await page.locator('.note-workspace-editor__more-btn').click();
  const chooser=page.waitForEvent('filechooser');
  await page.getByRole('menuitem',{name:'Notiz importieren',exact:true}).click();
  await (await chooser).setFiles({name:'Aus dem Archiv.papermind.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(noteImportArchive('Aus dem Archiv')))});
  await expect.poll(()=>uploads).toEqual([{collectionId:noteImportCollectionId,title:'Aus dem Archiv'}]);
  await expect(page.getByRole('textbox',{name:'Titel der Notiz',exact:true})).toHaveValue('Aus dem Archiv');
  expect(notes.at(-1).collection_id).toBe(noteImportCollectionId);
  await expect(page.locator('.notes-ws__collection-switch .notes-ws__collection-name')).toHaveText('Arbeit');
});

test('dropping several note archives places every note in the opened collection',async({page})=>{
  const {uploads}=await openNotesForArchiveImport(page);
  const transfer=await page.evaluateHandle(archives=>{
    const transfer=new DataTransfer();
    for(const archive of archives) transfer.items.add(new File([JSON.stringify(archive)],`${archive.title}.papermind.json`,{type:'application/json'}));
    return transfer;
  },[noteImportArchive('Erste Notiz'),noteImportArchive('Zweite Notiz')]);
  await page.locator('.notes-ws__list-dropzone').dispatchEvent('drop',{dataTransfer:transfer});
  await expect.poll(()=>uploads).toEqual([{collectionId:noteImportCollectionId,title:'Erste Notiz'},{collectionId:noteImportCollectionId,title:'Zweite Notiz'}]);
  await expect(page.getByRole('textbox',{name:'Titel der Notiz',exact:true})).toHaveValue('Zweite Notiz');
  await expect(page.locator('.notes-ws__collection-switch .notes-ws__collection-name')).toHaveText('Arbeit');
});

test('note archive import in all collections keeps the archived collection',async({page})=>{
  const {uploads}=await openNotesForArchiveImport(page,{allCollections:true});
  await page.locator('input[accept=".papermind.json,application/json"]').setInputFiles({name:'In der Archivsammlung.papermind.json',mimeType:'application/json',
    buffer:Buffer.from(JSON.stringify(noteImportArchive('In der Archivsammlung')))});
  await expect.poll(()=>uploads).toEqual([{collectionId:null,title:'In der Archivsammlung'}]);
  await expect(page.getByRole('textbox',{name:'Titel der Notiz',exact:true})).toHaveValue('In der Archivsammlung');
  await expect(page.locator('.notes-ws__collection-switch .notes-ws__collection-name')).toHaveText('Alle Sammlungen');
});

test('dropping a PDF uploads and commits the selected pages', async ({ page }) => {
  const { imports } = await mockApi(page);
  await login(page);
  const transfer = await page.evaluateHandle(() => {
    const transfer = new DataTransfer();
    transfer.items.add(new File(['%PDF-1.4\n%%EOF'], 'Import.pdf', { type: 'application/pdf' }));
    return transfer;
  });
  await page.locator('.docs-list-dropzone').dispatchEvent('drop', { dataTransfer: transfer });
  await expect.poll(() => imports.length).toBe(2);
  expect(imports[1].documents[0].pages).toEqual([{ source_file_id: 'source-1', page_index: 0, rotation: 0 }]);
});

async function mockAvailableImportPages(page, initialCount = 3) {
  await mockApi(page);
  const sourceId = '30000000-0000-4000-8000-000000000001';
  const state = { count:initialCount, extraCount:0, failure:false, scanning:false, jobs:[], sourceType:'scanner', extraSourceType:'scanner', calls:0, mutations:[], discardedIds:[] };
  await page.route('**/api/import/inbox?*', route => {
    state.calls++;
    return route.fulfill(state.failure ? {status:503,json:{error:{message:'Temporär nicht verfügbar'}}} : {json:{
      items:[...(state.count ? [{ id:'available-pdf',source_file_id:sourceId,source_revision:'ready-1',source_type:state.sourceType,is_assigned_to_me:true,
        original_name:'Bereitgestellte PDF.pdf',page_count:state.count,preview_url:'/api/available-pdf-preview' }] : []),
        ...(state.extraCount ? [{id:'new-pdf',source_file_id:'30000000-0000-4000-8000-000000000002',source_revision:'new-1',source_type:state.extraSourceType,
          is_assigned_to_me:true,original_name:'Neue Seiten.pdf',page_count:state.extraCount,preview_url:'/api/available-pdf-preview'}] : [])],
      pending_count:state.count+state.extraCount,scan_jobs:state.jobs,scanning:state.scanning,scanner:{id:'scanner-ready',name:'Scanner'},
    }});
  });
  await page.route('**/api/import/inbox/claim', route => {state.mutations.push('claim');return route.fulfill({json:{}});});
  await page.route('**/api/import/inbox/discard', route => {
    state.mutations.push('discard');state.discardedIds.push(...route.request().postDataJSON().item_ids);
    if(state.discardedIds.includes('available-pdf')) state.count=0;
    if(state.discardedIds.includes('new-pdf')) state.extraCount=0;
    return route.fulfill({json:{pending_count:state.count+state.extraCount}});
  });
  await page.route('**/api/import/source/*/file', route => route.fulfill({status:404}));
  await page.route('**/api/import/source/*/color-preview?*', route => route.fulfill({status:404}));
  await page.route('**/api/import/stages/*/suggest-title', route => route.fulfill({json:{status:'ready',suggestion:'',meta:{analysis_pending:false}}}));
  await page.route('**/api/available-pdf-preview', route => route.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="200" height="280"><rect width="200" height="280" fill="white"/><text x="18" y="50">Verfügbare PDF</text></svg>'}));
  await login(page);
  return state;
}

async function refreshAvailableImportPages(page) {
  const response=page.waitForResponse(response=>new URL(response.url()).pathname==='/api/import/inbox');
  await page.evaluate(()=>document.dispatchEvent(new Event('visibilitychange')));
  await response;
}

test('available inbox pages disappear immediately and can be restored after closing the import', async ({ page }) => {
  const state = await mockAvailableImportPages(page, 3);
  await page.getByRole('button', { name: 'Importieren – 3 verfügbare Seiten', exact: true }).click();
  const remove = page.getByRole('button', { name: '3 verfügbare Seiten entfernen', exact: true });
  await expect(remove).toHaveAttribute('title', '3 verfügbare Seiten entfernen');
  await page.clock.install();
  await page.clock.pauseAt(await page.evaluate(() => Date.now() + 1000));
  await remove.click();
  await expect(page.locator('.isd-dropzone__available-pages')).toHaveCount(0);
  await expect(page.locator('.isd-dropzone__available-badge')).toHaveCount(0);
  await expect(page.locator('.isd-page-card')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Rückgängig', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Dialog schließen', exact: true }).click();
  await page.clock.runFor(400);
  await expect(page.locator('.isd-card')).toHaveCount(0);
  await page.clock.runFor(8000);
  expect(state.mutations).toEqual([]);
  await page.getByRole('button', { name: 'Rückgängig', exact: true }).click();
  await page.clock.runFor(1000);
  await page.getByRole('button', { name: 'Importieren – 3 verfügbare Seiten', exact: true }).click();
  await page.clock.runFor(400);
  await expect(remove).toBeVisible();
  expect(state.mutations).toEqual([]);
});

test('available pages list and open only scanner sources from a mixed inbox', async ({ page }) => {
  const state = await mockAvailableImportPages(page, 3);
  state.sourceType = 'shortcut';
  state.extraCount = 2;
  await refreshAvailableImportPages(page);
  await page.getByRole('button', { name: 'Importieren – 2 verfügbare Seiten', exact: true }).click();
  await expect(page.getByRole('button', { name: '2 verfügbare Seiten öffnen', exact: true })).toBeVisible();
  await page.getByRole('button', { name: '2 verfügbare Seiten öffnen', exact: true }).click();
  await expect(page.locator('.isd-page-card')).toHaveCount(2);
  await page.getByRole('button', { name: 'Dialog schließen', exact: true }).click();
  await expect(page.locator('.isd-card')).toHaveCount(0);
  await page.getByRole('button', { name: 'Importieren – 2 verfügbare Seiten', exact: true }).click();
  await expect(page.getByRole('button', { name: '2 verfügbare Seiten öffnen', exact: true })).toBeVisible();
  expect(state.mutations).toEqual([]);
});

test('available inbox removal expires on the captured snapshot and leaves newly arriving pages intact', async ({ page }) => {
  const state = await mockAvailableImportPages(page, 3);
  await page.getByRole('button', { name: 'Importieren – 3 verfügbare Seiten', exact: true }).click();
  await page.clock.install();
  await page.clock.pauseAt(await page.evaluate(() => Date.now() + 1000));
  await page.getByRole('button', { name: '3 verfügbare Seiten entfernen', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Rückgängig', exact: true })).toBeVisible();
  state.extraCount = 2;
  await refreshAvailableImportPages(page);
  await page.clock.runFor(9000);
  await expect(page.getByRole('button', { name: '2 verfügbare Seiten öffnen', exact: true })).toBeVisible();
  expect(state.mutations).toEqual([]);
  await page.clock.runFor(1000);
  await expect.poll(() => state.discardedIds).toEqual(['available-pdf']);
  await page.clock.runFor(400);
  await expect(page.getByRole('button', { name: 'Rückgängig', exact: true })).toHaveCount(0);
  await expect(page.getByRole('button', { name: '2 verfügbare Seiten öffnen', exact: true })).toBeVisible();
  expect(state.extraCount).toBe(2);
  expect(state.mutations).toEqual(['discard']);
});

test('scan failures replace pending feedback inside the import without a duplicate toast',async({page})=>{
  const state=await mockAvailableImportPages(page,0);
  await page.getByRole('button',{name:'Importieren',exact:true}).click();
  state.scanning=true;await refreshAvailableImportPages(page);
  await expect(page.locator('.isd-dropzone [role="status"]')).toContainText('Seite wird gescannt');
  state.scanning=false;
  const rawError='Der Scanvorgang hat das Zeitlimit überschritten.';
  state.jobs=[{id:'failed-scan',state:'error',error_kind:'timeout',error:rawError,created_at:new Date(Date.now()+100).toISOString()}];
  await refreshAvailableImportPages(page);
  await expect(page.locator('.import-scan-error')).toContainText('Zeitlimit überschritten');
  await expect(page.locator('.isd-dropzone [role="status"]')).toHaveCount(0);
  await expect(page.getByText(rawError,{exact:true})).toHaveCount(0);
  await expect(page.getByRole('button',{name:'PDFs auswählen Eine oder mehrere PDF-Dateien',exact:true})).toBeVisible();
  await page.getByRole('button',{name:'Erneut scannen',exact:true}).click();
  await expect(page.locator('.import-scan-error')).toHaveCount(0);
});

test('closed import and new background PDFs share the explicit available pages entry',async({page})=>{
  const state=await mockAvailableImportPages(page,3);
  await page.getByRole('button',{name:'Importieren – 3 verfügbare Seiten',exact:true}).click();
  await page.getByRole('button',{name:'3 verfügbare Seiten öffnen',exact:true}).click();
  await expect(page.locator('.isd-page-card')).toHaveCount(3);
  await page.getByRole('button',{name:'Dialog schließen',exact:true}).click();
  await expect(page.locator('.isd-card')).toHaveCount(0);
  state.extraCount=2;await refreshAvailableImportPages(page);
  await page.getByRole('button',{name:'Importieren – 5 verfügbare Seiten',exact:true}).click();
  const available=page.getByRole('button',{name:'5 verfügbare Seiten öffnen',exact:true});
  await expect(available).toBeVisible();await refreshAvailableImportPages(page);
  await expect(page.locator('.isd-page-card')).toHaveCount(0);
  await available.click();await expect(page.locator('.isd-page-card')).toHaveCount(5);
  expect(state.mutations).toEqual([]);
});

test('a new scan stays separate from the closed import and replaces only that saved draft on close',async({page})=>{
  const state=await mockAvailableImportPages(page,3);
  await page.getByRole('button',{name:'Importieren – 3 verfügbare Seiten',exact:true}).click();
  await page.getByRole('button',{name:'3 verfügbare Seiten öffnen',exact:true}).click();
  await expect(page.locator('.isd-page-card')).toHaveCount(3);
  await page.getByRole('button',{name:'Dialog schließen',exact:true}).click();
  await expect(page.locator('.isd-card')).toHaveCount(0);
  await page.getByRole('button',{name:'Importieren – 3 verfügbare Seiten',exact:true}).click();
  await expect(page.getByRole('button',{name:'3 verfügbare Seiten öffnen',exact:true})).toBeVisible();
  state.scanning=true;await refreshAvailableImportPages(page);
  state.extraSourceType='scanner';state.extraCount=2;state.scanning=false;await refreshAvailableImportPages(page);
  await expect(page.locator('.isd-page-card')).toHaveCount(2);
  await expect(page.getByRole('button',{name:'Importieren – 5 verfügbare Seiten',exact:true})).toBeVisible();
  await page.getByRole('button',{name:'Dialog schließen',exact:true}).click();
  await expect(page.locator('.isd-card')).toHaveCount(0);
  await expect.poll(()=>state.discardedIds).toEqual(['available-pdf']);
  await page.getByRole('button',{name:'Importieren – 2 verfügbare Seiten',exact:true}).click();
  await page.getByRole('button',{name:'2 verfügbare Seiten öffnen',exact:true}).click();
  await expect(page.locator('.isd-page-card')).toHaveCount(2);
});

test('available pages show their badge only on the source tile and load through that choice',async({page})=>{
  const state=await mockAvailableImportPages(page,3);
  const badge=page.locator('.isd-dropzone__available-pages .v-badge__badge');
  const trigger=page.getByRole('button',{name:'Importieren – 3 verfügbare Seiten',exact:true});
  await expect(trigger.locator('.v-badge')).toHaveCount(0);
  await expect(page.locator('.import-availability-badge')).toHaveCount(0);
  await expect(badge).toHaveCount(0);await trigger.click();
  await expect(page.locator('.isd-dropzone')).toBeVisible();
  const available=page.getByRole('button',{name:'3 verfügbare Seiten öffnen',exact:true});
  await expect(available).toBeVisible();
  await expect(badge).toHaveText('3');
  await expect(page.locator('.isd-dropzone__actions button strong')).toHaveText(['Scannen','PDFs auswählen','Verfügbare Seiten']);
  await refreshAvailableImportPages(page);
  await expect(available).toBeVisible();await expect(page.locator('.isd-page-card')).toHaveCount(0);
  const availableRect=await available.boundingBox();
  const scrollRect=await page.locator('.isd-grid-scroll').boundingBox();
  expect(availableRect.y+availableRect.height).toBeLessThanOrEqual(scrollRect.y+scrollRect.height);
  await page.screenshot({path:'/private/tmp/papermind-available-import-pages-light.png',animations:'disabled'});
  await page.emulateMedia({colorScheme:'dark'});
  await expect(page.locator('.isd-card')).toHaveClass(/v-theme--dark/);
  await page.screenshot({path:'/private/tmp/papermind-available-import-pages-dark.png',animations:'disabled'});
  await available.click();await expect(page.locator('.isd-page-card')).toHaveCount(3);
  await expect(page.locator('.isd-dropzone')).toHaveCount(0);await expect(badge).toHaveCount(0);
  expect(state.mutations).toEqual([]);
  await page.getByRole('button',{name:'Dialog schließen',exact:true}).click();
  await expect(page.locator('.isd-card')).toHaveCount(0);
  await expect(badge).toHaveCount(0);expect(state.mutations).toEqual([]);
  await trigger.click();await expect(available).toBeVisible();await expect(badge).toHaveText('3');
  await expect(page.locator('.isd-page-card')).toHaveCount(0);
  await available.click();await expect(page.locator('.isd-page-card')).toHaveCount(3);
  await page.getByRole('button',{name:'Dialog schließen',exact:true}).click();
  await expect(page.locator('.isd-card')).toHaveCount(0);
  await page.reload();await expect(badge).toHaveCount(0);
  await trigger.click();await expect(available).toBeVisible();await expect(badge).toHaveText('3');
  await available.click();await expect(page.locator('.isd-page-card')).toHaveCount(3);
  expect(state.mutations).toEqual([]);
});

test('the plus button starts with source choices after reloading an unfinished import',async({page})=>{
  await mockAvailableImportPages(page,3);
  const trigger=page.getByRole('button',{name:'Importieren – 3 verfügbare Seiten',exact:true});
  await trigger.click();
  await page.getByRole('button',{name:'3 verfügbare Seiten öffnen',exact:true}).click();
  await page.getByRole('dialog').getByLabel('Dokumentname',{exact:true}).fill('Unfertiger Import');
  await expect.poll(()=>page.evaluate(async owner=>(await import('/src/utils/importDraftStorage.js')).importDraftStorage(owner).then(draft=>draft?.documents[0]?.title),user.id)).toBe('Unfertiger Import');
  await page.reload();
  await expect(trigger).toBeVisible();
  await trigger.click();
  await expect(page.locator('.isd-dropzone')).toBeVisible();
  await expect(page.locator('.isd-page-card')).toHaveCount(0);
  await refreshAvailableImportPages(page);
  await expect(page.locator('.isd-dropzone')).toBeVisible();
  await page.getByRole('button',{name:'3 verfügbare Seiten öffnen',exact:true}).click();
  await expect(page.getByRole('dialog').getByLabel('Dokumentname',{exact:true})).toHaveValue('Unfertiger Import');
  await expect(page.locator('.isd-page-card')).toHaveCount(3);
});

test('existing pages stay on the start screen even while the scanner is still reporting activity',async({page})=>{
  const state=await mockAvailableImportPages(page,3);
  state.sourceType='scanner';state.scanning=true;await refreshAvailableImportPages(page);
  await page.getByRole('button',{name:'Importieren – 3 verfügbare Seiten',exact:true}).click();
  await expect(page.locator('.isd-dropzone')).toBeVisible();
  await refreshAvailableImportPages(page);
  await expect(page.locator('.isd-page-card')).toHaveCount(0);
  state.extraSourceType='scanner';state.extraCount=2;await refreshAvailableImportPages(page);
  await expect(page.locator('.isd-dropzone__available-pages')).toBeHidden();
  await expect(page.locator('.isd-page-card')).toHaveCount(0);
  state.scanning=false;
  await page.getByRole('button',{name:'Scan abbrechen',exact:true}).click();
  await page.getByRole('button',{name:'5 verfügbare Seiten öffnen',exact:true}).click();
  await expect(page.locator('.isd-page-card')).toHaveCount(5);
  expect(state.mutations).toEqual([]);
});

test('a fresh scan keeps preexisting background PDFs behind the available pages choice',async({page})=>{
  const state=await mockAvailableImportPages(page,3);
  await page.getByRole('button',{name:'Importieren – 3 verfügbare Seiten',exact:true}).click();
  state.scanning=true;await refreshAvailableImportPages(page);
  state.extraSourceType='scanner';state.extraCount=2;state.scanning=false;await refreshAvailableImportPages(page);
  await expect(page.locator('.isd-page-card')).toHaveCount(2);
  await refreshAvailableImportPages(page);
  await expect(page.locator('.isd-page-card')).toHaveCount(2);
  await expect(page.getByRole('button',{name:'Importieren – 5 verfügbare Seiten',exact:true})).toBeVisible();
});

test('background page availability updates while the empty import is open and stale pages disappear',async({page})=>{
  const state=await mockAvailableImportPages(page,0);
  await page.getByRole('button',{name:'Importieren',exact:true}).click();
  await expect(page.locator('.isd-dropzone')).toBeVisible();
  await expect(page.locator('.isd-dropzone__available-pages')).toHaveCount(0);
  state.count=1;await refreshAvailableImportPages(page);
  const available=page.getByRole('button',{name:'1 verfügbare Seite öffnen',exact:true});
  await expect(available).toBeVisible();await expect(available).toContainText('1 Seite wartet auf den Import');
  await expect(page.locator('.isd-page-card')).toHaveCount(0);
  state.count=0;await available.click();
  await expect(page.locator('.isd-dropzone__available-pages')).toHaveCount(0);
  await expect(page.locator('.isd-dropzone')).toBeVisible();
  await expect(page.locator('.isd-dropzone__available-pages .v-badge__badge')).toHaveCount(0);
  expect(state.mutations).toEqual([]);
});

test('pages from an active scan still arrive directly in the open import',async({page})=>{
  const state=await mockAvailableImportPages(page,0);
  await page.getByRole('button',{name:'Importieren',exact:true}).click();
  await expect(page.locator('.isd-dropzone')).toBeVisible();
  state.scanning=true;await refreshAvailableImportPages(page);
  state.sourceType='scanner';state.count=2;state.scanning=false;await refreshAvailableImportPages(page);
  await expect(page.locator('.isd-page-card')).toHaveCount(2);
  await expect(page.locator('.isd-dropzone')).toHaveCount(0);
  expect(state.mutations).toEqual([]);
});

test('a failed background page request leaves the source choice retryable and closing preserves the inbox',async({page})=>{
  const state=await mockAvailableImportPages(page,2);
  await page.getByRole('button',{name:'Importieren – 2 verfügbare Seiten',exact:true}).click();
  const available=page.getByRole('button',{name:'2 verfügbare Seiten öffnen',exact:true});
  await expect(available).toBeVisible();state.failure=true;
  const failed=page.waitForResponse(response=>new URL(response.url()).pathname==='/api/import/inbox'&&response.status()===503);
  await available.click();await failed;await expect(available).toBeEnabled();await expect(available).toHaveAttribute('aria-busy','false');
  await expect(page.locator('.isd-page-card')).toHaveCount(0);
  await page.getByRole('button',{name:'Dialog schließen',exact:true}).click();
  await expect(page.locator('.isd-card')).toHaveCount(0);expect(state.mutations).toEqual([]);
  state.failure=false;await page.getByRole('button',{name:'Importieren – 2 verfügbare Seiten',exact:true}).click();
  await page.getByRole('button',{name:'2 verfügbare Seiten öffnen',exact:true}).click();
  await expect(page.locator('.isd-page-card')).toHaveCount(2);
});

test('closing the import during a background page request does not reopen it',async({page})=>{
  await mockAvailableImportPages(page,2);
  const trigger=page.getByRole('button',{name:'Importieren – 2 verfügbare Seiten',exact:true});
  await trigger.click();
  const available=page.getByRole('button',{name:'2 verfügbare Seiten öffnen',exact:true});
  await expect(available).toBeVisible();
  let heldRequest;
  const holdRequest=route=>{heldRequest=route;};
  await page.route('**/api/import/inbox?*',holdRequest);
  await available.click();await expect.poll(()=>Boolean(heldRequest)).toBe(true);
  await page.getByRole('button',{name:'Dialog schließen',exact:true}).click();
  await expect(page.locator('.isd-card')).toHaveCount(0);
  const response=page.waitForResponse(response=>new URL(response.url()).pathname==='/api/import/inbox');
  await heldRequest.fallback();await (await response).finished();
  await page.unroute('**/api/import/inbox?*',holdRequest);
  // Wait for the request handler and Vue update to finish, then reopen manually.
  await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
  await expect(page.locator('.isd-card')).toHaveCount(0);
  await trigger.click();await expect(available).toBeVisible();
  await expect(page.locator('.isd-page-card')).toHaveCount(0);
});

for(const width of [430,320]) test(`available pages stay reachable on the import start screen at ${width}px`,async({page})=>{
  await mockAvailableImportPages(page,4);
  await page.getByRole('button',{name:'Importieren – 4 verfügbare Seiten',exact:true}).click();
  await expect(page.locator('.isd-dropzone')).toBeVisible();
  await page.setViewportSize({width,height:900});
  const available=page.getByRole('button',{name:'4 verfügbare Seiten öffnen',exact:true});
  await available.scrollIntoViewIfNeeded();await expect(available).toBeVisible();
  const rect=await available.boundingBox();expect(rect.x).toBeGreaterThanOrEqual(0);expect(rect.x+rect.width).toBeLessThanOrEqual(width);expect(rect.height).toBeGreaterThanOrEqual(44);
  await available.click();await expect(page.locator('.isd-page-card')).toHaveCount(4);
});

test('Wissen corrections persist and update the overview without changing untouched fields', async ({ page }) => {
  const { document, patches, correspondents } = await mockApi(page);
  const senderId = '30000000-0000-4000-8000-000000000001';
  correspondents.push({ id: senderId, name: 'KMTV' });
  Object.assign(document, { ocr_status: 'done', ai_status: 'done', document_type: 'Rechnung', document_date: '2026-01-01',
    ai_document_type: 'Rechnung', ai_document_date: '2026-01-01', ai_recipient: 'Alt', ai_amount: 12.5, ai_currency: 'EUR', notes: 'Manuelle Notiz' });
  await login(page);
  await page.locator(`[data-document-id="${docId}"]`).click();
  await page.getByRole('button', { name: 'Wissen zum Dokument anzeigen', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: 'Wissen', exact: true });
  await dialog.getByRole('button', { name: 'Angaben bearbeiten', exact: true }).click();
  await dialog.getByLabel('Dokumenttyp', { exact: true }).fill('Beitragsrechnung');
  await dialog.getByLabel('Dokumentdatum', { exact: true }).fill('2026-02-12');
  await dialog.getByLabel('Korrespondent', { exact: true }).selectOption(senderId);
  await dialog.getByLabel('Empfänger', { exact: true }).fill('Korrigiert');
  await dialog.getByLabel('Betrag', { exact: true }).fill('225,00');
  await dialog.getByRole('button', { name: 'Speichern', exact: true }).click();
  await expect(dialog.locator('.document-knowledge__compact-primary')).toContainText('225,00');
  await expect(dialog.locator('.document-knowledge__compact-primary')).toContainText('12.02.2026');
  expect(patches).toEqual([{ document_type: 'Beitragsrechnung', document_date: '2026-02-12', correspondent_id: senderId, recipient: 'Korrigiert', amount: 225 }]);
  expect(document.ai_amount).toBe(12.5);
  expect(document.notes).toBe('Manuelle Notiz');
  await dialog.getByRole('button', { name: 'Wissen schließen', exact: true }).click();
  await expect(page.locator('.pm-metadata-fields').getByLabel('Dokumentdatum', { exact: true })).toHaveValue('12.02.2026');
  await page.reload();
  await page.locator(`[data-document-id="${docId}"]`).click();
  await page.getByRole('button', { name: 'Wissen zum Dokument anzeigen', exact: true }).click();
  await expect(dialog.locator('.document-knowledge__compact-primary')).toContainText('225,00');
  await expect(dialog.locator('.document-knowledge__compact-parties')).toContainText('Korrigiert');
  await expect(dialog.locator('.document-knowledge__compact-parties')).toContainText('KMTV');
});

test('cleared knowledge corrections stay empty when AI completion suggests the rejected values again', async ({ page }) => {
  const { document, patches, correspondents } = await mockApi(page);
  const senderId = '30000000-0000-4000-8000-000000000001';
  correspondents.push({ id: senderId, name: 'KMTV' });
  Object.assign(document, { ocr_status: 'done', ai_status: 'done', document_type: 'Rechnung', document_date: '2026-01-01',
    correspondent_id: senderId, correspondent_name: 'KMTV', ai_document_type: 'Rechnung', ai_document_date: '2026-01-01', ai_sender: 'KMTV' });
  await page.route(`**/api/documents/${docId}/ai-metadata`, route => route.fulfill({ json: {
    document_type: 'Rechnung', document_date: '2026-01-01', correspondent_id: senderId, tags: []
  } }));
  await login(page);
  await page.locator(`[data-document-id="${docId}"]`).click();
  await page.getByRole('button', { name: 'Wissen zum Dokument anzeigen', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: 'Wissen', exact: true });
  await dialog.getByRole('button', { name: 'Angaben bearbeiten', exact: true }).click();
  await dialog.getByLabel('Dokumenttyp', { exact: true }).fill('');
  await dialog.getByLabel('Dokumentdatum', { exact: true }).fill('');
  await dialog.getByLabel('Korrespondent', { exact: true }).selectOption('');
  await dialog.getByRole('button', { name: 'Speichern', exact: true }).click();
  await expect(dialog.locator('.document-knowledge__compact-primary')).toHaveCount(0);
  await expect(dialog.locator('.document-knowledge__compact-parties')).toHaveCount(0);
  await dialog.getByRole('button', { name: /mit KI ergänzen$/ }).click();
  await expect(dialog.getByRole('button', { name: /mit KI ergänzen$/ })).toBeEnabled();
  expect(patches).toEqual([{ document_type: null, document_date: null, correspondent_id: null }]);
  expect(document.document_type).toBeNull();
  expect(document.document_date).toBeNull();
  expect(document.correspondent_id).toBeNull();
});

for (const theme of ['light', 'dark']) {
  test(`minimal retention shows the reason directly and saves or discards edits in ${theme}`, async ({ page }) => {
    const { document, settings } = await mockApi(page);
    settings.retention.enabled = true;
    settings.ui.theme_mode = theme;
    document.document_date = '2023-01-01';
    let record = { document_id: docId, status: 'manual', period_years: 6, paper_original: 'keep', reason: 'Unterschriebenes Original.', retain_until: '2029-01-01' };
    const saves = [];
    await page.route(`**/api/documents/${docId}/retention`, route => {
      if (route.request().method() === 'PUT') {
        const patch = route.request().postDataJSON();
        saves.push(patch);
        record = { ...record, ...patch, retain_until: '2033-01-01' };
      }
      return route.fulfill({ json: record });
    });
    await login(page);
    await page.addStyleTag({ content: '.onboarding-dev-launcher { display:none !important; }' });
    await page.locator(`[data-document-id="${docId}"]`).click();
    await page.getByRole('tab', { name: 'Aufbewahrung', exact: true }).click();
    const panel = page.getByRole('tabpanel', { name: 'Aufbewahrung', exact: true });
    const original = panel.getByRole('switch', { name: 'Original behalten', exact: true });
    const save = panel.getByRole('button', { name: 'Speichern', exact: true });
    const duration = panel.getByRole('combobox', { name: 'Aufbewahrungsdauer', exact: true });
    await expect(duration).toHaveValue('6 Jahre · 01.01.2029');
    const reason = panel.getByLabel('Begründung', { exact: true });
    await expect(reason).toBeVisible();
    await expect(save).toHaveCount(0);
    const shortHeight = (await reason.boundingBox()).height;
    await reason.fill(Array.from({ length: 8 }, (_, index) => `Begründung Zeile ${index + 1}`).join('\n'));
    await expect.poll(async () => (await reason.boundingBox()).height).toBeGreaterThan(shortHeight + 80);
    await expect.poll(() => reason.evaluate(el => el.scrollHeight - el.clientHeight)).toBeLessThanOrEqual(1);
    await panel.screenshot({ path: `/tmp/papermind-retention-growing-reason-${theme}.png`, animations: 'disabled' });
    await reason.fill('Unterschriebenes Original.');
    await expect.poll(async () => (await reason.boundingBox()).height).toBeLessThan(shortHeight + 4);
    await expect(save).toHaveCount(0);
    await panel.screenshot({ path: `/tmp/papermind-retention-minimal-${theme}.png`, animations: 'disabled' });
    await original.click();
    await expect(save).toBeVisible();
    await panel.getByRole('button', { name: 'Verwerfen', exact: true }).click();
    await expect(original).toHaveAttribute('aria-checked', 'true');
    await expect(save).toHaveCount(0);
    expect(saves).toHaveLength(0);
    await panel.locator('.v-select .v-field').click();
    await expect(page.getByRole('option')).toHaveText(['Unklar', 'Keine Aufbewahrungspflicht', '3 Jahre · 01.01.2026', '6 Jahre · 01.01.2029', '10 Jahre · 01.01.2033', '30 Jahre · 01.01.2053', 'Unbegrenzt']);
    await page.getByRole('listbox').screenshot({ path: `/tmp/papermind-retention-dates-dropdown-${theme}.png`, animations: 'disabled' });
    await page.getByRole('option', { name: '10 Jahre · 01.01.2033', exact: true }).click();
    await expect(duration).toHaveValue('10 Jahre · 01.01.2033');
    await panel.getByLabel('Begründung', { exact: true }).fill('Manuelle Anpassung');
    await original.click();
    await save.click();
    await expect(save).toHaveCount(0);
    expect(saves).toEqual([{ status: 'manual', period_years: 10, paper_original: 'scan_sufficient', reason: 'Manuelle Anpassung' }]);
    await expect(panel.getByLabel('Begründung', { exact: true })).toHaveValue('Manuelle Anpassung');
    await expect(panel.locator('.retention-toggle-row__value')).toHaveText('Original behalten');
  });
}

test('minimal retention keeps AI proposals reviewable and accepts them without duplicate summaries', async ({ page }) => {
  const { document, settings } = await mockApi(page);
  settings.retention.enabled = true;
  document.document_date = '2023-01-01';
  let record = { document_id: docId, status: 'suggested', period_years: 6, paper_original: 'keep', reason: 'KI-Vorschlag prüfen.', retain_until: '2029-01-01' };
  let accepts = 0;
  let suggestions = 0;
  let releaseSuggestion;
  const pendingSuggestion = new Promise(resolve => { releaseSuggestion = resolve; });
  await page.route(`**/api/documents/${docId}/retention/suggest`, async route => {
    suggestions++;
    await pendingSuggestion;
    record = { ...record, status: 'suggested' };
    return route.fulfill({ json: record });
  });
  let releaseAccept;
  const pendingAccept = new Promise(resolve => { releaseAccept = resolve; });
  await page.route(`**/api/documents/${docId}/retention`, route => route.fulfill({ json: record }));
  await page.route(`**/api/documents/${docId}/retention/accept`, async route => {
    accepts++;
    await pendingAccept;
    record = { ...record, status: 'accepted' };
    return route.fulfill({ json: record });
  });
  await login(page);
  await page.addStyleTag({ content: '.onboarding-dev-launcher { display:none !important; }' });
  await page.locator(`[data-document-id="${docId}"]`).click();
  await page.getByRole('tab', { name: 'Aufbewahrung', exact: true }).click();
  const panel = page.getByRole('tabpanel', { name: 'Aufbewahrung', exact: true });
  const accept = panel.locator('.retention-form__actions').getByRole('button', { name: 'Übernehmen', exact: true });
  await expect(accept).toBeVisible();
  await expect(panel.getByRole('button', { name: 'Speichern', exact: true })).toHaveCount(0);
  await expect(panel.getByLabel('Begründung', { exact: true })).toHaveValue('KI-Vorschlag prüfen.');
  await panel.screenshot({ path: '/tmp/papermind-retention-footer-accept.png', animations: 'disabled' });
  await page.locator('.preview-layout__drawer').screenshot({ path: '/tmp/papermind-retention-drawer-spacing.png', animations: 'disabled' });
  await panel.getByLabel('Begründung', { exact: true }).fill('Korrigierter Vorschlag');
  await expect(accept).toHaveCount(0);
  await expect(panel.getByRole('button', { name: 'Speichern', exact: true })).toBeVisible();
  await panel.getByRole('button', { name: 'Verwerfen', exact: true }).click();
  await expect(panel.getByLabel('Begründung', { exact: true })).toHaveValue('KI-Vorschlag prüfen.');
  await expect(accept).toBeVisible();
  expect(accepts).toBe(0);
  await accept.click();
  await expect(accept).toBeDisabled();
  await expect(panel.getByRole('button', { name: 'Speichern', exact: true })).toHaveCount(0);
  releaseAccept();
  await expect(panel.getByRole('button', { name: 'Übernehmen', exact: true })).toHaveCount(0);
  await expect(panel.getByRole('button', { name: 'Mit KI prüfen', exact: true })).toBeVisible();
  expect(accepts).toBe(1);
  const suggest = panel.getByRole('button', { name: 'Mit KI prüfen', exact: true });
  await suggest.click();
  await expect(suggest).toBeDisabled();
  await expect(suggest).toHaveAttribute('aria-busy', 'true');
  await expect(suggest.locator('.v-btn__content')).toHaveCSS('opacity', '1');
  await expect(suggest.locator('.v-progress-circular')).toBeVisible();
  await suggest.screenshot({ path: '/tmp/papermind-retention-suggest-loading.png', animations: 'disabled' });
  releaseSuggestion();
  await expect(suggest).toHaveCount(0);
  await expect(accept).toBeVisible();
  expect(suggestions).toBe(1);
});

test('no retention is saved distinctly from unknown and unlimited while keeping the original choice', async ({ page }) => {
  const { document, settings } = await mockApi(page);
  settings.retention.enabled = true;
  document.document_date = '2023-01-01';
  let record = { document_id: docId, status: 'manual', period_years: 6, paper_original: 'keep', reason: 'Freiwillig behalten', retain_until: '2029-01-01' };
  const saves = [];
  await page.route(`**/api/documents/${docId}/retention`, route => {
    if (route.request().method() === 'PUT') {
      const patch = route.request().postDataJSON();
      saves.push(patch);
      record = { ...record, ...patch, retain_until: null };
    }
    return route.fulfill({ json: record });
  });
  await login(page);
  await page.addStyleTag({ content: '.onboarding-dev-launcher { display:none !important; }' });
  await page.locator(`[data-document-id="${docId}"]`).click();
  await page.getByRole('tab', { name: 'Aufbewahrung', exact: true }).click();
  const panel = page.getByRole('tabpanel', { name: 'Aufbewahrung', exact: true });
  const duration = panel.getByRole('combobox', { name: 'Aufbewahrungsdauer', exact: true });
  for (const [index, label, value] of [[0, 'Keine Aufbewahrungspflicht', 0], [1, 'Unbegrenzt', -1], [2, 'Unklar', null]]) {
    await panel.locator('.v-select .v-field').click();
    await page.getByRole('option', { name: label, exact: true }).click();
    await expect(duration).toHaveValue(label);
    await expect(panel.getByRole('switch', { name: 'Original behalten', exact: true })).toHaveAttribute('aria-checked', 'true');
    await panel.getByRole('button', { name: 'Speichern', exact: true }).click();
    await expect(panel.getByRole('button', { name: 'Speichern', exact: true })).toHaveCount(0);
    expect(saves[index]).toMatchObject({ period_years: value, paper_original: 'keep', status: 'manual' });
    if (index === 0) {
      await page.reload();
      await page.addStyleTag({ content: '.onboarding-dev-launcher { display:none !important; }' });
      await page.locator(`[data-document-id="${docId}"]`).click();
      await page.getByRole('tab', { name: 'Aufbewahrung', exact: true }).click();
      await expect(duration).toHaveValue('Keine Aufbewahrungspflicht');
      await panel.screenshot({ path: '/tmp/papermind-no-retention.png', animations: 'disabled' });
    }
  }
});

test('Cover-Ansicht browses pages and follows document connections without leaving the library', async ({ page }) => {
  const { document } = await mockApi(page);
  const correspondentId = '30000000-0000-4000-8000-000000000001';
  Object.assign(document, { display_name: 'Jahresabrechnung 2025', document_type: 'Abrechnung',
    correspondent_id: correspondentId, correspondent_name: 'Stadtwerke Nord', document_date: '2025-12-31' });
  const second = { ...document, id: '10000000-0000-4000-8000-000000000002', display_name: 'Jahresabrechnung 2024' };
  const third = { ...document, id: '10000000-0000-4000-8000-000000000003', display_name: 'Abschlagsplan', document_type: 'Schreiben' };
  const linked = { ...document, id: '10000000-0000-4000-8000-000000000004', display_name: 'Tarifübersicht', document_type: 'Informationsblatt' };
  const facetQueries = [];

  await page.route(url => url.pathname === '/api/documents', route => {
    const query = new URL(route.request().url()).searchParams;
    const type = query.get('document_type');
    const correspondent = query.get('correspondent_id');
    const offset = Number(query.get('offset'));
    if (type || correspondent) {
      facetQueries.push([type, correspondent]);
      const items = type ? [document, second] : [document, second, third];
      return route.fulfill({ json: { items, total: items.length, offset } });
    }
    return route.fulfill({ json: { items: offset ? [third] : [document, second], total: 3, offset } });
  });
  for (const item of [second, third, linked]) {
    await page.route(`**/api/documents/${item.id}`, route => route.fulfill({ json: item }));
  }
  await page.route(`**/api/documents/${docId}/related?**`, route => route.fulfill({ json: { items: [
    { id: second.id, title: second.display_name, same_series: true, same_correspondent: true, same_type: true },
  ], total: 1, has_more: false } }));
  await page.route(`**/api/documents/${docId}/annotations`, route => route.fulfill({ json: { items: [
    { id: 'link-1', document_id: docId, target_document_id: linked.id, target_document_title: linked.display_name, kind: 'link', page: 2 },
  ] } }));
  await page.route('**/api/documents/*/file?**', route => route.fulfill({ contentType: 'application/pdf', body: syntheticDocumentPdf() }));
  await page.route(`**/api/documents/${docId}/favorite`, route => route.fulfill({ json: { ...document, is_favorite: true } }));

  await login(page);
  await page.getByRole('button', { name: 'Cover-Ansicht öffnen' }).click();
  const flow = page.locator('.document-flow');
  const connections = flow.getByRole('region', { name: 'Dokumentverbindungen' });
  const next = flow.getByRole('button', { name: 'Nächstes Dokument' });
  const previous = flow.getByRole('button', { name: 'Vorheriges Dokument' });
  await expect(flow.getByRole('heading', { name: document.display_name })).toBeVisible();
  await expect(connections.getByRole('button', { name: /Jahresabrechnung 2024.*Gleiche Serie/ })).toBeVisible();
  await expect(page.locator('.panel-right')).toHaveCount(0);
  await next.click();
  await expect(flow.getByRole('heading', { name: second.display_name })).toBeVisible();
  await next.click();
  await expect(flow.getByRole('heading', { name: third.display_name })).toBeVisible();
  await expect(next).toBeDisabled();
  await previous.press('ArrowLeft');
  await expect(flow.getByRole('heading', { name: second.display_name })).toBeVisible();
  await previous.click();
  await expect(flow.getByRole('heading', { name: document.display_name })).toBeVisible();

  await connections.getByRole('button', { name: /Korrespondent Stadtwerke Nord/ }).click();
  await expect(connections.getByRole('button', { name: /Abschlagsplan/ })).toBeVisible();
  await connections.getByRole('button', { name: /Dokumenttyp Abrechnung/ }).click();
  await expect(connections.getByRole('button', { name: /Jahresabrechnung 2024/ })).toBeVisible();
  await expect(connections.getByRole('button', { name: /Abschlagsplan/ })).toHaveCount(0);
  expect(facetQueries).toEqual([[null, correspondentId], ['Abrechnung', null]]);

  await connections.getByRole('button', { name: 'PDF-Links' }).click();
  await connections.getByRole('button', { name: /Tarifübersicht.*Seite 2/ }).click();
  await expect(flow.getByRole('heading', { name: linked.display_name })).toBeVisible();
  await expect(flow.getByText('Über Verbindung geöffnet')).toBeVisible();
  await connections.getByRole('button', { name: 'Zurück zum vorherigen Bezug' }).click();
  await expect(flow.getByRole('heading', { name: document.display_name })).toBeVisible();
  await flow.getByRole('button', { name: 'Favorit', exact: true }).click();
  await expect(flow.getByRole('button', { name: 'Favorit', exact: true })).toHaveAttribute('aria-pressed', 'true');
  await flow.getByRole('button', { name: 'Details', exact: true }).click();
  await expect(page.locator('.panel-right')).toBeVisible();
  await flow.getByRole('button', { name: 'Details schließen' }).click();
  await expect(page.locator('.panel-right')).toHaveCount(0);
  await flow.getByRole('button', { name: 'PDF öffnen', exact: true }).click();
  await expect(page).toHaveURL(/reader=1/);
  await page.getByRole('button', { name: 'Lesemodus schließen' }).click();
  await expect(page).not.toHaveURL(/reader=1/);
  await page.reload();
  await expect(flow.getByRole('heading', { name: document.display_name })).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await expect(flow.locator('.document-flow__cover--current')).toHaveCSS('transition-duration', '0s');
  const contentFits = await flow.evaluate(element => element.scrollWidth <= element.clientWidth);
  expect(contentFits).toBe(true);
  await page.getByRole('button', { name: 'Darstellung: Cover-Ansicht. Ändern' }).click();
  await page.getByRole('menuitemradio', { name: 'Liste', exact: true }).click();
  await expect(flow).toHaveCount(0);
  await expect(page.locator(`[data-document-id="${docId}"]`)).toBeVisible();
});
