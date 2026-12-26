import { expect, test } from '@playwright/test';

const user = { id: 'u', username: 'anna', display_name: 'Anna' };
const tokens = { access_token: 'token', expires_in: 3600, refresh_expires_in: 9, user };

async function mockApi(page, { loginStatus = 200, theme = 'light', delay = 0 } = {}) {
  const state = { loginStatus, registered: null, loggedIn: false };
  await page.route('**/api/**', async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (!path.startsWith('/api/')) return route.continue();
    if (path === '/api/auth/login' || path === '/api/auth/register') {
      if (delay) await new Promise((resolve) => { setTimeout(resolve, delay); });
      if (state.loginStatus !== 200) return route.fulfill({ status: state.loginStatus, json: { error: { message: 'x' } } });
      if (path.endsWith('register')) state.registered = request.postDataJSON();
      state.loggedIn = true;
      return route.fulfill({ json: tokens });
    }
    if (path === '/api/auth/logout') { state.loggedIn = false; return route.fulfill({ json: {} }); }
    if (path === '/api/auth/passkeys/config') return route.fulfill({ json: { origin: null, in_use: false } });
    if (!state.loggedIn) return route.fulfill({ status: 401, json: {} });
    if (path === '/api/auth/refresh') return route.fulfill({ json: tokens });
    if (path === '/api/auth/me') return route.fulfill({ json: user });
    if (path === '/api/auth/file-token') return route.fulfill({ json: { token: 'f', expires_in: 300 } });
    if (path === '/api/settings') return route.fulfill({ json: { ui: { theme_mode: theme, start_view: 'dashboard' } } });
    return route.fulfill({ json: { items: [], total: 0 } });
  });
  return state;
}

const figure = (page) => page.locator('.figure');
const name = (page) => page.getByLabel('Benutzername oder E-Mail');
const password = (page) => page.getByLabel('Passwort', { exact: true });
const submit = (page) => page.getByRole('button', { name: 'Anmelden', exact: true });

test('the figure looks away from the password and peeks when it is shown', async ({ page }) => {
  await mockApi(page);
  await page.goto('/login');
  await expect(name(page)).toBeFocused();
  await expect(figure(page)).toHaveClass(/is-open/);
  await password(page).fill('geheim12');
  await expect(figure(page)).toHaveClass(/is-closed/);
  await page.getByRole('button', { name: 'Passwort anzeigen' }).click();
  await expect(figure(page)).toHaveClass(/is-peeking/);
  await expect(password(page)).toBeFocused();
  await expect(password(page)).toHaveAttribute('type', 'text');
});

test('incomplete input moves the cursor, a wrong password is explained and hidden again', async ({ page }) => {
  await mockApi(page, { loginStatus: 401 });
  await page.goto('/login');
  await password(page).fill('falsch12');
  await submit(page).click();
  await expect(name(page)).toBeFocused();
  await name(page).fill('anna');
  await password(page).focus();
  await page.getByRole('button', { name: 'Passwort anzeigen' }).click();
  await password(page).press('Enter');
  await expect(page.getByRole('alert')).toContainText('Benutzername oder Passwort ist falsch.');
  await expect(figure(page)).toHaveClass(/is-puzzled/);
  await expect(password(page)).toBeFocused();
  await expect(password(page)).toHaveAttribute('type', 'password');
  await password(page).fill('neu');
  await expect(page.getByRole('alert')).toHaveCount(0);
});

test('switching to registration glides open and back without leftovers', async ({ page }) => {
  const state = await mockApi(page);
  await page.goto('/login');
  await name(page).fill('anna');
  const before = (await submit(page).boundingBox()).y;
  await page.getByRole('button', { name: 'Konto erstellen' }).click();
  // Unterwegs liegt der Knopf zwischen Anfang und Ende, er springt nicht.
  const moving = page.locator('.login__submit');
  const positions = [];
  for (let i = 0; i < 8; i += 1) { positions.push((await moving.boundingBox()).y); await page.waitForTimeout(40); }
  await page.waitForTimeout(500);
  const after = (await moving.boundingBox()).y;
  expect(after).toBeGreaterThan(before + 60);
  expect(positions.some((y) => y > before + 3 && y < after - 3)).toBe(true);

  await expect(page.getByLabel('Benutzername', { exact: true })).toHaveValue('anna');
  await password(page).fill('geheim12');
  await page.getByLabel('Passwort wiederholen').fill('geheim1');
  await page.getByLabel('Passwort wiederholen').press('Enter');
  await expect(page.getByRole('alert')).toContainText('Passwörter stimmen nicht überein');
  await page.getByLabel('Passwort wiederholen').fill('geheim12');
  await expect(figure(page)).toHaveClass(/is-pleased/);

  await page.getByRole('button', { name: 'Schon ein Konto? Anmelden' }).click();
  await expect(page.getByLabel('Passwort wiederholen')).toHaveCount(0);
  await expect(password(page)).toHaveValue('');
  expect(state.registered).toBeNull();
});

for (const theme of ['light', 'dark']) {
  test(`signing in leads straight to the start page, signing out back (${theme})`, async ({ page }) => {
    await mockApi(page, { theme, delay: 200 });
    const errors = [];
    page.on('pageerror', (error) => errors.push(error.message));
    // Festhalten, was der Browser nach dem Wechsel tatsächlich einblendet.
    await page.addInitScript(() => {
      window.revealed = [];
      const start = document.startViewTransition.bind(document);
      document.startViewTransition = (change) => {
        const transition = start(change);
        transition.updateCallbackDone.then(() => {
          window.revealed.push(['.app-loading', '.sidebar-brand', '.login__figure'].find((s) => document.querySelector(s)));
        });
        return transition;
      };
    });
    await page.goto('/login');
    await name(page).fill('anna');
    await password(page).fill('geheim12');
    await password(page).press('Enter');
    await expect(figure(page)).toHaveClass(/is-reading/);
    await expect(figure(page)).toHaveClass(/is-happy/);
    await expect(page).toHaveURL('/');
    await expect(page.locator('.sidebar-brand')).toBeVisible();
    await expect(page.locator('.papermind-app')).toHaveClass(new RegExp(`v-theme--${theme}`));
    await expect(page.locator('html')).not.toHaveClass(/pm-auth-transition/);
    expect(await page.evaluate(() => window.revealed)).toEqual(['.sidebar-brand']);

    await page.getByRole('button', { name: 'Konto', exact: true }).click();
    await page.getByText('Abmelden', { exact: true }).click();
    await expect(page).toHaveURL('/login');
    await expect(page.locator('.login')).toHaveClass(new RegExp(`v-theme--${theme}`));
    await expect(name(page)).toHaveValue('');
    await expect.poll(() => page.evaluate(() => window.revealed)).toEqual(['.sidebar-brand', '.login__figure']);
    expect(errors).toEqual([]);
  });
}

test('reduced motion switches without any animation', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await mockApi(page);
  await page.goto('/login');
  await expect(name(page)).toBeVisible();
  expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
  await name(page).fill('anna');
  await password(page).fill('geheim12');
  await submit(page).click();
  await expect(page).toHaveURL('/');
});

test('registration fits small phones by scrolling, never sideways', async ({ page }) => {
  await mockApi(page);
  await page.setViewportSize({ width: 320, height: 568 });
  await page.goto('/login');
  await page.getByRole('button', { name: 'Konto erstellen' }).click();
  await page.waitForTimeout(600);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
  await page.getByRole('button', { name: 'Schon ein Konto? Anmelden' }).scrollIntoViewIfNeeded();
  await expect(page.getByRole('button', { name: 'Schon ein Konto? Anmelden' })).toBeInViewport();
});

test('the start page never claims to be empty before the first answer', async ({ page }) => {
  await mockApi(page);
  await page.route('**/api/settings', (route) => route.fulfill({ json: { ui: { theme_mode: 'light', start_view: 'all' } } }));
  let answer;
  const held = new Promise((resolve) => { answer = resolve; });
  await page.route(/\/api\/documents\?/, async (route) => { await held; await route.fulfill({ json: { items: [], total: 0 } }); });
  await page.goto('/login');
  await name(page).fill('anna');
  await password(page).fill('geheim12');
  await submit(page).click();
  await expect(page.locator('.sidebar-brand')).toBeVisible();
  await page.waitForTimeout(600);
  await expect(page.getByText('Noch keine Dokumente vorhanden')).toHaveCount(0);
  answer();
  await expect(page.getByText('Noch keine Dokumente vorhanden')).toBeVisible();
});

test('on a slow connection the figure waits instead of a second loading screen', async ({ page }) => {
  await mockApi(page);
  await page.route('**/src/views/DocumentsWorkspace.vue*', async (route) => {
    await new Promise((resolve) => { setTimeout(resolve, 4000); });
    await route.continue();
  });
  await page.goto('/login');
  await name(page).fill('anna');
  await password(page).fill('geheim12');
  await submit(page).click();
  await page.waitForTimeout(3500);
  await expect(figure(page)).toHaveClass(/is-happy/);
  await expect(page.locator('.app-loading')).toHaveCount(0);
  await expect(page.locator('.sidebar-brand')).toBeVisible({ timeout: 10_000 });
});

test('an impatient click ends the transition at once', async ({ page }) => {
  await mockApi(page);
  await page.goto('/login');
  await page.addStyleTag({ content: '::view-transition-group(*), ::view-transition-old(*), ::view-transition-new(*) { animation-duration: 20s !important; }' });
  await name(page).fill('anna');
  await password(page).fill('geheim12');
  await submit(page).click();
  await expect.poll(() => page.evaluate(() => document.getAnimations().some((a) => a.effect?.pseudoElement?.startsWith('::view-transition')))).toBe(true);
  await page.mouse.click(640, 400);
  await expect(page.locator('html')).not.toHaveClass(/pm-auth-transition/, { timeout: 2000 });
});

for (const mode of ['light', 'dark']) {
  test(`reloading shows the same face and lets it glide into the ${mode} app`, async ({ page }) => {
    await mockApi(page);
    await page.addInitScript((theme) => localStorage.setItem('pm-boot-theme-mode', theme), mode);
    await page.goto('/login');
    await name(page).fill('anna');
    await password(page).fill('geheim12');
    await submit(page).click();
    await expect(page.locator('.sidebar-brand')).toBeVisible();

    let load;
    const held = new Promise((resolve) => { load = resolve; });
    await page.route('**/src/views/DocumentsWorkspace.vue*', async (route) => { await held; await route.continue(); });
    await page.addInitScript(() => {
      window.flights = 0;
      const start = document.startViewTransition.bind(document);
      document.startViewTransition = (update) => { window.flights += 1; return start(update); };
    });
    await page.reload({ waitUntil: 'commit' });
    await expect(page.locator('.app-loading .figure')).toHaveClass(/is-reading/);
    await expect(page.locator('.app-loading__content')).toHaveCSS('opacity', '1');
    await page.waitForTimeout(500);
    load();
    await expect(page.locator('.sidebar-brand')).toBeVisible();
    await expect(page.locator('.app-loading')).toHaveCount(0);
    expect(await page.evaluate(() => window.flights)).toBe(1);
  });
}
