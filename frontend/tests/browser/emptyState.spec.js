import { expect, test } from '@playwright/test';

async function mount(page, props = {}, appClass = '') {
  await page.route('**/__empty-state', route => route.fulfill({ contentType: 'text/html', body: '<div id="app"></div>' }));
  await page.goto('/__empty-state');
  await page.evaluate(async args => (await import('/tests/browser/fixtures/emptyState.js')).mount(...args), [props, appClass]);
  await expect(page.locator('.pm-empty-state')).toBeVisible();
}
const animations = page => page.locator('.pm-empty-state').evaluate(el => el.getAnimations({ subtree: true }).length);

test('ghost rows breathe around a steady row with the icon', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  await mount(page);
  const rows = page.locator('.pm-empty-state__row');
  await expect(rows).toHaveCount(3);
  // Nach dem Einblenden bleibt nur das ruhige Atmen der beiden Nachbarzeilen.
  await expect.poll(() => animations(page)).toBe(2);
  expect(await rows.evaluateAll(els => els.map(el => el.getAnimations().length))).toEqual([1, 0, 1]);
  // Das Symbol darf die Füllung der Geisterlinien nicht erben.
  await expect(page.locator('.pm-empty-state__icon')).toHaveCSS('background-color', 'rgba(0, 0, 0, 0)');
});

for (const [name, reducedMotion, props, appClass] of [
  ['reduced motion', 'reduce', {}, ''],
  ['disabled app animations', 'no-preference', {}, 'pm-no-animations'],
  ['animated=false', 'no-preference', { animated: false, shape: 'page' }, ''],
  ['animated=false on a profile', 'no-preference', { animated: false, shape: 'profile' }, ''],
  ['reduced motion on a profile', 'reduce', { shape: 'profile' }, ''],
  ['disabled app animations on a profile', 'no-preference', { shape: 'profile' }, 'pm-no-animations'],
]) {
  test(`stays still with ${name}`, async ({ page }) => {
    await page.emulateMedia({ reducedMotion });
    await mount(page, props, appClass);
    expect(await animations(page)).toBe(0);
  });
}

for (const shape of ['page', 'note', 'profile']) {
  test(`${shape} breathes as one calm piece`, async ({ page }) => {
    await page.emulateMedia({ reducedMotion: 'no-preference' });
    await mount(page, { shape, size: 'lg' });
    await expect.poll(() => animations(page)).toBe(1);
    await expect(page.locator('.pm-empty-state__icon')).toBeVisible();
  });
}
