import { expect, test } from '@playwright/test';

const user = { id: '20000000-0000-4000-8000-000000000001', username: 'review', is_admin: true, is_active: true };

async function open(page, { scanner = null, quick, mode = 'light' } = {}) {
  let loggedIn = false;
  const scans = [];
  const ui = { start_view: 'all', theme_mode: mode, ...(quick ? { sidebar_quick_actions: quick } : {}) };
  const tokens = () => ({
    user, access_token: `test.${Buffer.from(JSON.stringify({ exp: Math.floor(Date.now() / 1000) + 3600 })).toString('base64url')}.test`,
    token_type: 'bearer', expires_in: 3600,
  });
  await page.route('**/api/**', async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (!path.startsWith('/api/')) return route.continue();
    const json = (body, status = 200) => route.fulfill({ status, json: body });
    if (path === '/api/auth/login') { loggedIn = true; return json(tokens()); }
    if (path === '/api/auth/refresh' || path === '/api/auth/renew') return loggedIn ? json(tokens()) : json({}, 401);
    if (path === '/api/auth/me') return loggedIn ? json(user) : json({}, 401);
    if (path === '/api/auth/file-token') return json({ token: 'file-token', expires_in: 300 });
    if (path === '/api/settings') {
      if (request.method() === 'PATCH') Object.assign(ui, request.postDataJSON().ui);
      return json({ ui });
    }
    if (/\/api\/scanners\/.+\/scan$/.test(path)) { scans.push(request.postDataJSON().command); return json({}); }
    if (path === '/api/import/inbox/events') return route.fulfill({ status: 200, contentType: 'text/event-stream', body: ': connected\n\n' });
    if (path === '/api/import/inbox') return json({ items: [], pending_count: 0, scanner_jobs: [], scanner });
    if (path === '/api/documents') return json({ items: [], total: 0, limit: 100, offset: 0 });
    if (path === '/api/correspondents') return json({ items: [] });
    if (path.startsWith('/api/notes') || ['/api/tags', '/api/document-types', '/api/saved-searches', '/api/scanners'].includes(path)) return json([]);
    return json({});
  });
  await page.goto('/login');
  await page.getByLabel('Benutzername oder E-Mail').fill('review');
  await page.getByLabel('Passwort', { exact: true }).fill('valid-password');
  await page.getByRole('button', { name: 'Anmelden', exact: true }).click();
  await expect(page.locator('.sidebar-search')).toBeVisible({ timeout: 15_000 });
  // Während des Anmelde-Übergangs nimmt die Seite noch keine Klicks an.
  await expect(page.locator('html')).not.toHaveClass(/pm-auth-transition/);
  return { ui, scans };
}

const bar = page => page.getByRole('group', { name: 'Schnellaktionen' });

test('quick actions sit below the search and open import and thought capture', async ({ page }) => {
  await open(page);
  await expect(bar(page).getByRole('button')).toHaveCount(5);
  const search = await page.locator('.sidebar-search').boundingBox();
  expect((await bar(page).boundingBox()).y).toBeGreaterThanOrEqual(search.y + search.height);

  const overview = bar(page).getByRole('button').first();
  await expect(overview).toHaveAccessibleName('Übersicht');
  await expect(page.locator('.sidebar-scroll').getByText('Übersicht', { exact: true })).toHaveCount(0);
  await page.locator('.sidebar-scroll').getByText('Dossiers', { exact: true }).click();
  await expect(page).toHaveURL(/\/dossiers$/);
  await expect(overview).not.toHaveAttribute('aria-current', 'page');
  await overview.click();
  await expect(page.getByRole('region', { name: 'Übersicht' })).toBeVisible();
  await expect(overview).toHaveAttribute('aria-current', 'page');

  await page.mouse.move(0, 0);
  const activeColors = await overview.evaluate(async (button) => {
    await Promise.all(button.getAnimations().map(animation => animation.finished));
    const style = getComputedStyle(button);
    return { background: style.backgroundColor, icon: style.color };
  });
  await overview.hover();
  await expect(overview).not.toHaveCSS('background-color', activeColors.background);
  await expect(overview).toHaveCSS('color', activeColors.icon);

  await bar(page).getByRole('button', { name: 'Gedanke festhalten' }).click();
  await expect(page.locator('.pm-palette input')).toHaveValue('+ ');
  await page.keyboard.press('Escape');
  await bar(page).getByRole('button', { name: 'Importieren' }).click();
  await expect(page.locator('.isd-shell, .isd-card, [class^="isd-"]').first()).toBeVisible();
});

test('scan opens the import and requests exactly one page', async ({ page }) => {
  const { scans } = await open(page, { scanner: { id: 'scanner-1', name: 'LiDE 400' } });
  const scan = bar(page).getByRole('button', { name: 'Scannen' });
  await expect(scan).not.toHaveAttribute('aria-disabled', 'true');
  await scan.click();
  await expect.poll(() => scans).toEqual(['page']);
  await expect(page.locator('[class^="isd-"]').first()).toBeVisible();
});

test('scan without scanner explains itself and sends nothing', async ({ page }) => {
  const { scans } = await open(page);
  const scan = bar(page).getByRole('button', { name: 'Scannen' });
  await expect(scan).toHaveAttribute('aria-disabled', 'true');
  await expect(scan).toHaveAttribute('title', /kein Scanner verfügbar/);
  await scan.click({ force: true });
  await expect(page.getByText('Kein Scanner verfügbar.', { exact: false })).toBeVisible();
  expect(scans).toEqual([]);
});

test('context menu edits selection and order, collapsed flyout adds search', async ({ page }) => {
  const { ui } = await open(page);
  await bar(page).click({ button: 'right' });
  const editor = page.getByRole('dialog', { name: 'Schnellaktionen anpassen' });
  await expect(editor.getByText('Immer zuerst', { exact: true })).toBeVisible();
  await expect(editor.getByRole('checkbox', { name: 'Übersicht' })).toHaveCount(0);
  await editor.getByRole('checkbox', { name: 'Scannen' }).uncheck();
  await editor.getByRole('checkbox', { name: 'Wissen fragen' }).check();
  await expect.poll(() => ui.sidebar_quick_actions).toEqual(['import', 'note', 'thought', 'chat']);
  await editor.getByRole('button', { name: /Neue Notiz verschieben/ }).press('ArrowUp');
  await expect.poll(() => ui.sidebar_quick_actions).toEqual(['note', 'import', 'thought', 'chat']);

  const grip = await editor.getByRole('button', { name: /Gedanke festhalten verschieben/ }).boundingBox();
  const target = await editor.getByRole('button', { name: /Neue Notiz verschieben/ }).boundingBox();
  await page.mouse.move(grip.x + 12, grip.y + 14);
  await page.mouse.down();
  await page.mouse.move(target.x + 12, target.y + 20, { steps: 8 });
  await page.mouse.move(target.x + 12, target.y + 4, { steps: 8 });
  await page.mouse.up();
  await expect.poll(() => ui.sidebar_quick_actions).toEqual(['thought', 'note', 'import', 'chat']);
  await expect(bar(page).getByRole('button').first()).toHaveAccessibleName('Übersicht');
  await expect(bar(page).getByRole('button').nth(1)).toHaveAccessibleName('Gedanke festhalten');

  await editor.getByRole('checkbox', { name: 'Globale Suche' }).check();
  await expect(editor.getByRole('checkbox', { name: 'Scannen' })).toBeDisabled();
  await editor.getByRole('checkbox', { name: 'Globale Suche' }).uncheck();
  await page.keyboard.press('Escape');

  await page.getByRole('button', { name: 'Seitenleiste einklappen' }).click();
  await bar(page).getByRole('button', { name: 'Übersicht', exact: true }).click();
  await expect(page.getByRole('region', { name: 'Übersicht' })).toBeVisible();
  await bar(page).getByRole('button', { name: 'Weitere Schnellaktionen' }).click();
  await page.locator('.v-list-item', { hasText: 'Globale Suche' }).click();
  await expect(page.locator('.pm-palette input')).toBeVisible();
});

test('overview stays visible with an empty selection and settings can add other actions', async ({ page }) => {
  const { ui } = await open(page, { quick: [] });
  await expect(bar(page).getByRole('button')).toHaveCount(1);
  await expect(bar(page).getByRole('button').first()).toHaveAccessibleName('Übersicht');
  await page.getByRole('button', { name: 'Einstellungen', exact: true }).first().click();
  await page.locator('.pm-settings-overlay').getByText('Seitenleiste', { exact: true }).first().click();
  await page.getByRole('checkbox', { name: 'Neue Notiz' }).check();
  await expect.poll(() => ui.sidebar_quick_actions).toEqual(['note']);
  await expect(bar(page).getByRole('button')).toHaveCount(2);
  await expect(bar(page).getByRole('button').first()).toHaveAccessibleName('Übersicht');
});

// Randbild jeder Animation messen: Öffnen am Anfang, Schließen am Ende.
async function recordEdges(page, selector) {
  await page.evaluate((sel) => {
    const animate = Element.prototype.animate;
    window.__grow = null;
    window.__shrink = null;
    Element.prototype.animate = function patched(frames, options) {
      const animation = animate.call(this, frames, options);
      if (this.matches(sel)) {
        const closing = options.fill === 'forwards';
        animation.pause();
        animation.currentTime = closing ? options.duration : 0;
        const { x, y, width, height } = this.getBoundingClientRect();
        window[closing ? '__shrink' : '__grow'] = { x, y, width, height };
        animation.currentTime = 0;
        animation.play();
      }
      return animation;
    };
  }, selector);
}

for (const [name, selector] of [['Importieren', '.v-dialog > .v-overlay__content'], ['Gedanke festhalten', '.pm-palette']]) {
  test(`window opened by "${name}" grows out of its button and returns to it`, async ({ page }) => {
    await open(page);
    const trigger = bar(page).getByRole('button', { name });
    const button = await trigger.boundingBox();
    await recordEdges(page, selector);
    // Zweiter Durchgang: Das Schließen darf keine Reste hinterlassen.
    for (let round = 0; round < 2; round += 1) {
      await page.evaluate(() => { window.__grow = null; window.__shrink = null; });
      await trigger.click();
      await expect.poll(() => page.evaluate(() => window.__grow)).not.toBeNull();
      await expect(page.locator(selector)).toBeVisible();
      await page.waitForTimeout(450);
      const box = await page.locator(selector).boundingBox();
      expect(box.width).toBeGreaterThan(400);
      await page.keyboard.press('Escape');
      await expect(page.locator(selector)).toBeHidden();
      const edges = await page.evaluate(() => [window.__grow, window.__shrink]);
      for (const edge of edges) {
        for (const side of ['x', 'y', 'width', 'height']) expect(Math.abs(edge[side] - button[side])).toBeLessThan(2);
      }
    }
  });
}

test('windows opened elsewhere and reduced motion keep the plain transition', async ({ page }) => {
  await open(page);
  await recordEdges(page, '.pm-palette');
  await page.evaluate(() => window.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', metaKey: true, ctrlKey: false, bubbles: true })));
  await page.waitForTimeout(300);
  expect(await page.evaluate(() => window.__grow)).toBeNull();
  await page.keyboard.press('Escape');
  await expect(page.locator('.pm-palette')).toHaveCount(0);
  expect(await page.evaluate(() => window.__shrink)).toBeNull();

  await page.emulateMedia({ reducedMotion: 'reduce' });
  await bar(page).getByRole('button', { name: 'Gedanke festhalten' }).click();
  await expect(page.locator('.pm-palette input')).toHaveValue('+ ');
  expect(await page.evaluate(() => window.__grow)).toBeNull();
});

// Farbe eines freien Punkts der Seitenleiste im fertigen Bild.
async function dimmed(page) {
  await page.waitForTimeout(600);
  const png = (await page.screenshot({ clip: { x: 6, y: 160, width: 2, height: 2 } })).toString('base64');
  return page.evaluate(async (data) => {
    const image = new Image();
    image.src = `data:image/png;base64,${data}`;
    await image.decode();
    const context = document.createElement('canvas').getContext('2d');
    context.drawImage(image, 0, 0);
    return [...context.getImageData(0, 0, 1, 1).data].slice(0, 3);
  }, png);
}

for (const mode of ['light', 'dark']) {
  test(`all dialogs dim the ${mode} app equally`, async ({ page }) => {
    await open(page, { mode });
    const plain = await dimmed(page);
    await bar(page).getByRole('button', { name: 'Importieren' }).click();
    const standard = await dimmed(page);
    expect(standard[0]).toBeLessThan(plain[0] - 5);
    await page.keyboard.press('Escape');
    await expect(page.locator('.v-dialog.v-overlay--active')).toHaveCount(0);

    await bar(page).getByRole('button', { name: 'Gedanke festhalten' }).click();
    const palette = await dimmed(page);
    await page.keyboard.press('Escape');
    await expect(page.locator('.pm-palette')).toHaveCount(0);

    // Direkt eingebundener v-dialog ohne BaseDialog.
    await page.getByRole('button', { name: /Onboarding/i }).first().click();
    const onboarding = await dimmed(page);
    for (const color of [palette, onboarding]) {
      color.forEach((value, i) => expect(Math.abs(value - standard[i])).toBeLessThanOrEqual(3));
    }
  });
}

for (const height of [800, 600]) {
  test(`the collapsed sidebar keeps account and settings on screen at ${height}px`, async ({ page }) => {
    await page.setViewportSize({ width: 1280, height });
    await open(page);
    await page.getByRole('button', { name: 'Seitenleiste einklappen' }).click();
    await expect(page.locator('.workspace--rail:not(.workspace--sidebar-transitioning)')).toBeVisible();
    await expect(page.locator('.sidebar-account')).toBeInViewport({ ratio: 1 });
    await expect(page.locator('.sidebar-foot__rail-settings')).toBeInViewport({ ratio: 1 });
    expect((await page.locator('.panel-left').boundingBox()).height).toBe(height);
    // Der mittlere Teil bleibt durch Scrollen vollständig erreichbar.
    const last = page.locator('.sidebar-scroll .v-list-item').last();
    await last.scrollIntoViewIfNeeded();
    await expect(last).toBeInViewport({ ratio: 1 });
    const scroll = await page.locator('.sidebar-scroll').evaluate((element) => ({ top: element.scrollTop, wide: element.scrollWidth - element.clientWidth }));
    expect(scroll.top).toBeGreaterThan(0);
    expect(scroll.wide).toBeLessThanOrEqual(0);
    await page.locator('.sidebar-account').click();
    await expect(page.getByText('Abmelden', { exact: true })).toBeInViewport();
  });
}
