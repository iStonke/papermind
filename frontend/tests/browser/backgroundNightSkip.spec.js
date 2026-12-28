import { expect, test } from '@playwright/test';

async function mount(page, { open = false } = {}) {
  const state = { skipped: false, fail: false, calls: [] };
  const overview = () => ({
    night_window: '03:00–06:00 Uhr', night_start_hour: 3, night_end_hour: 6, wiki_lint_fix: true,
    night_open: open, night_skipped: state.skipped,
    night_next_at: state.skipped ? '2026-12-30T03:00:00' : '2026-12-29T03:00:00',
    generated_at: new Date().toISOString(),
    lanes: [{ key: 'wiki_lint', label: 'Wissensprüfung', description: 'Prüft Fakten.', group: 'runs', state: 'idle', last: {},
      next: { at: state.skipped ? '2026-12-30T03:00:00' : '2026-12-29T03:00:00' } }],
  });
  await page.route(/^https?:\/\/[^/]+\/api\//, route => {
    const path = new URL(route.request().url()).pathname;
    if (path === '/api/system/background/night-skip') {
      if (state.fail) return route.fulfill({ status: 500, json: { error: { message: 'Speichern fehlgeschlagen' } } });
      const body = route.request().postDataJSON();
      state.calls.push(body);
      state.skipped = body.skip;
    }
    return route.fulfill({ json: path.startsWith('/api/system/background') ? overview() : { items: [] } });
  });
  await page.route('**/__night-skip', route => route.fulfill({
    contentType: 'text/html', body: '<div id="app" class="papermind-app"></div>',
  }));
  await page.goto('/__night-skip');
  await page.evaluate(async () => {
    await (await import('/tests/browser/fixtures/trashRetentionSettings.js')).mountTrashRetentionSettings();
  });
  await page.getByRole('tab', { name: 'Hintergrund', exact: true }).click();
  return state;
}

test('the next night can be skipped once and restored', async ({ page }, testInfo) => {
  const state = await mount(page);
  const card = page.locator('[data-night-window]');
  await card.getByRole('button', { name: 'Nächste Nacht aussetzen', exact: true }).click();
  await expect(card).toContainText('Nächste Nacht ausgesetzt · wieder ab Mi., 30.12., 03:00 Uhr');
  await expect(page.locator('.background-panel')).toContainText('03:00–06:00 Uhr (ausgesetzt)');
  await page.screenshot({ path: testInfo.outputPath('skipped.png'), animations: 'disabled' });
  await card.getByRole('button', { name: 'Rückgängig', exact: true }).click();
  await expect(card.getByRole('button', { name: 'Nächste Nacht aussetzen', exact: true })).toBeVisible();
  await expect(card).not.toContainText('wieder ab');
  await page.screenshot({ path: testInfo.outputPath('normal.png'), animations: 'disabled' });
  expect(state.calls).toEqual([{ skip: true }, { skip: false }]);
});

test('a running night can be ended for today and failures stay visible', async ({ page }) => {
  const state = await mount(page, { open: true });
  const card = page.locator('[data-night-window]');
  const end = card.getByRole('button', { name: 'Für heute beenden', exact: true });
  state.fail = true;
  await end.click();
  await expect(page.getByRole('alert')).toContainText('Speichern fehlgeschlagen');
  await expect(end).toBeEnabled();
  state.fail = false;
  await end.click();
  await expect(card).toContainText('Für heute beendet · wieder ab Mi., 30.12., 03:00 Uhr');
});
