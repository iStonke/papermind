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

/** Zeichnet je Bild auf, wo das fliegende Blatt ist und was darunter zu sehen ist. */
async function recordFlights(page) {
  await page.addInitScript(() => {
    window.flights = [];
    let layer = null;
    const box = (element) => { const r = element.getBoundingClientRect(); return { x: r.x, y: r.y, w: r.width, h: r.height }; };
    const watch = () => {
      const now = document.querySelector('.pm-auth-flight');
      if (now && now !== layer) window.flights.push([]);
      layer = now;
      const sheet = now?.querySelector('.figure__edge--sheet');
      if (sheet) {
        const target = document.querySelector('.login__figure, .app-loading__figure, .sidebar-brand__mark');
        window.flights.at(-1).push({
          ...box(sheet),
          name: box(now.querySelector('.pm-auth-flight__name')),
          page: Number(getComputedStyle(document.getElementById('app')).opacity),
          at: target?.className.split(' ')[0],
          doubled: target ? getComputedStyle(target).visibility === 'visible' : false,
        });
      }
      requestAnimationFrame(watch);
    };
    requestAnimationFrame(watch);
  });
}
const landed = (page) => expect(page.locator('html')).not.toHaveClass(/pm-auth-transition/);
const sheetBox = (page, place) => page.locator(`${place} .figure__edge--sheet`).evaluate((element) => {
  const r = element.getBoundingClientRect();
  return { x: r.x, y: r.y, w: r.width, h: r.height };
});
function expectFlight(frames, target) {
  const last = frames.at(-1);
  for (const key of ['x', 'y', 'w', 'h']) expect(Math.abs(last[key] - target[key]), key).toBeLessThan(3);
  // Nie zwei Blätter zugleich, und der Schriftzug fährt nicht durchs Gesicht.
  expect(frames.filter((f) => f.doubled && f.page > 0)).toEqual([]);
  expect(frames.filter((f) => f.name.x < f.x + f.w - 2 && f.name.x + f.name.w > f.x + 2
    && f.name.y < f.y + f.h * 0.9 && f.name.y + f.name.h > f.y)).toEqual([]);
  // Gewechselt wird erst, wenn die alte Seite fort ist.
  const change = frames.findIndex((f) => f.at !== frames[0].at);
  expect(change).toBeGreaterThan(2);
  expect(frames[change].page).toBeLessThan(0.2);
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
    await recordFlights(page);
    await page.goto('/login');
    await name(page).fill('anna');
    await password(page).fill('geheim12');
    await password(page).press('Enter');
    await expect(figure(page)).toHaveClass(/is-reading/);
    await expect(figure(page)).toHaveClass(/is-happy/);
    await expect(page).toHaveURL('/');
    await expect(page.locator('.sidebar-brand')).toBeVisible();
    await expect(page.locator('.papermind-app')).toHaveClass(new RegExp(`v-theme--${theme}`));
    await landed(page);
    expectFlight(await page.evaluate(() => window.flights[0]), await sheetBox(page, '.sidebar-brand__mark'));
    await expect(page.locator('#app')).toHaveCSS('opacity', '1');

    await page.getByRole('button', { name: 'Konto', exact: true }).click();
    await page.evaluate(() => {
      // Die Startseite darf beim Ausblenden nicht schon geleert sein.
      window.emptied = false;
      const watch = () => {
        const visible = Number(getComputedStyle(document.getElementById('app')).opacity) > 0;
        if (visible && document.querySelector('.sidebar-brand') && !document.body.innerText.includes('Anna')) window.emptied = true;
        requestAnimationFrame(watch);
      };
      watch();
    });
    await page.getByText('Abmelden', { exact: true }).click();
    await expect(page).toHaveURL('/login');
    await expect(page.locator('.login')).toHaveClass(new RegExp(`v-theme--${theme}`));
    await expect(name(page)).toHaveValue('');
    await landed(page);
    const flights = await page.evaluate(() => window.flights);
    expect(flights).toHaveLength(2);
    expectFlight(flights[1], await sheetBox(page, '.login__figure'));
    expect(await page.evaluate(() => window.emptied)).toBe(false);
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
  await page.getByLabel('Zeitlupe').check();
  await name(page).fill('anna');
  await password(page).fill('geheim12');
  await submit(page).click();
  await expect(page.locator('.pm-auth-flight')).toBeAttached();
  await expect(page.locator('.sidebar-brand')).toBeAttached();
  await page.mouse.click(640, 400);
  await expect(page.locator('.pm-auth-flight')).toHaveCount(0, { timeout: 500 });
  await landed(page);
  await expect(page.locator('#app')).toHaveCSS('opacity', '1');
  await expect(page.locator('.sidebar-brand__mark')).toBeVisible();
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
    await recordFlights(page);
    await page.reload({ waitUntil: 'commit' });
    await expect(page.locator('.app-loading .figure')).toHaveClass(/is-reading/);
    await expect(page.locator('.app-loading__content')).toHaveCSS('opacity', '1');
    await page.waitForTimeout(500);
    load();
    await expect(page.locator('.sidebar-brand')).toBeVisible();
    await expect(page.locator('.app-loading')).toHaveCount(0);
    await landed(page);
    const flights = await page.evaluate(() => window.flights);
    expect(flights).toHaveLength(1);
    expectFlight(flights[0], await sheetBox(page, '.sidebar-brand__mark'));
  });
}

test('the slow motion switch slows the flight down and is remembered', async ({ page }) => {
  await mockApi(page);
  await page.goto('/login');
  await expect(page.getByLabel('Zeitlupe')).not.toBeChecked();
  await page.getByLabel('Zeitlupe').check();
  await page.reload();
  await expect(page.getByLabel('Zeitlupe')).toBeChecked();
  await name(page).fill('anna');
  await password(page).fill('geheim12');
  await submit(page).click();
  await expect(page.locator('.pm-auth-flight')).toBeAttached();
  await page.waitForTimeout(2500);
  await expect(page.locator('.pm-auth-flight')).toBeAttached();
  await landed(page);
});
