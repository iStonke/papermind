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

for (const hasEvents of [true, false]) {
  test(`an ${hasEvents ? 'existing' : 'empty'} dossier creates a note inline in its overview`, async ({ page }) => {
    await page.setViewportSize({ width: 1400, height: 900 });
    const file = {
      id: 'case-1', title: 'Wohnung', category: 'general', icon: 'mdi-folder-outline', color: '#5B6E9A',
      default_view: 'overview', document_count: 0, links: [{ id: 'legacy-link', related_id: 'legacy-dossier' }],
      events: hasEvents ? [{ id: 'event-1', title: 'Einzug', occurred_on: '2026-09-10' }] : [],
    };
    const base = `/api/case-files/${file.id}`;
    const creations = [];
    const assignments = [];
    await page.route(url => url.pathname.startsWith('/api/'), route => {
      const request = route.request();
      const { pathname } = new URL(request.url());
      if (pathname === '/api/case-files') return route.fulfill({ json: { categories: [], items: [file] } });
      if (pathname === base) return route.fulfill({ json: file });
      if (pathname === base + '/facts') return route.fulfill({ json: { facts: [] } });
      if (pathname === base + '/summary') return route.fulfill({ json: { summary: null } });
      if (pathname === '/api/notes' && request.method() === 'POST') {
        creations.push(request.postDataJSON());
        return route.fulfill({ json: { id: 'note-1', ...creations.at(-1) }, status: 201 });
      }
      if (pathname === base + '/links' && request.method() === 'POST') {
        assignments.push(request.postDataJSON());
        if (hasEvents && assignments.length === 1) return route.fulfill({ json: { detail: 'Vorübergehender Fehler' }, status: 503 });
        file.links.push({ id: 'link-1', note_id: 'note-1', title: 'Schlüssel', note_text: 'Übergabe am Montag' });
        return route.fulfill({ json: {}, status: 201 });
      }
      return route.fulfill({ json: { items: [] } });
    });

    await openWorkspace(page);
    await page.getByRole('button', { name: /Wohnung öffnen/ }).click();
    const trigger = page.getByRole('button', { name: /^Neue Notiz/ });
    const composer = page.getByRole('form', { name: 'Neue Notiz' });
    await expect(page.getByRole('button', { name: 'Dossier verknüpfen' })).toHaveCount(0);
    await trigger.click();
    await expect(trigger).toHaveAttribute('aria-expanded', 'true');
    await expect(composer.getByRole('textbox', { name: 'Titel' })).toBeFocused();
    await expect(page.getByRole('dialog')).toHaveCount(0);
    await composer.getByRole('button', { name: 'Abbrechen' }).click();
    await expect(composer).toBeHidden();
    await expect(trigger).toBeFocused();
    expect(creations).toHaveLength(0);

    await trigger.click();
    await composer.getByRole('textbox', { name: 'Titel' }).fill('Schlüssel');
    await composer.getByRole('textbox', { name: 'Notiz', exact: true }).fill('Übergabe am Montag');
    await composer.getByRole('button', { name: 'Speichern' }).click();
    if (hasEvents) {
      await expect(composer.getByRole('alert')).toHaveText('Die Notiz wurde gespeichert. Die Zuordnung ist fehlgeschlagen.');
      await composer.getByRole('button', { name: 'Zuordnen', exact: true }).click();
    }
    await expect(composer).toBeHidden();
    await expect(page.getByRole('button', { name: 'Überblick', exact: true })).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByRole('button', { name: 'Schlüssel', exact: true })).toBeVisible();
    await page.getByRole('button', { name: /^Notizen/ }).click();
    await expect(page.locator('.case-notes-list')).toContainText('Übergabe am Montag');
    expect(creations).toEqual([{
      title: 'Schlüssel',
      body_json: { type: 'doc', content: [{ type: 'paragraph', content: [{ type: 'text', text: 'Übergabe am Montag' }] }] },
    }]);
    expect(assignments).toEqual(Array(hasEvents ? 2 : 1).fill({ kind: 'note', target_id: 'note-1' }));
  });
}

for (const hasEvents of [true, false]) {
  test(`an ${hasEvents ? 'existing' : 'empty'} dossier creates a timeline event inline in its overview`, async ({ page }) => {
    await page.setViewportSize({ width: hasEvents ? 1400 : 490, height: 900 });
    const file = {
      id: 'case-1', title: 'Wohnung', category: 'general', icon: 'mdi-folder-outline', color: '#5B6E9A',
      default_view: 'overview', document_count: 0, links: [],
      events: hasEvents ? [{ id: 'event-1', title: 'Einzug', occurred_on: '2026-09-10' }] : [],
    };
    const base = `/api/case-files/${file.id}`;
    const submissions = [];
    await page.route(url => url.pathname.startsWith('/api/'), route => {
      const request = route.request();
      const { pathname } = new URL(request.url());
      if (pathname === '/api/case-files') return route.fulfill({ json: { categories: [], items: [file] } });
      if (pathname === base) return route.fulfill({ json: file });
      if (pathname === base + '/facts') return route.fulfill({ json: { facts: [] } });
      if (pathname === base + '/summary') return route.fulfill({ json: { summary: null } });
      if (pathname === base + '/events' && request.method() === 'POST') {
        submissions.push(request.postDataJSON());
        if (hasEvents && submissions.length === 1) return route.fulfill({ json: { detail: 'Vorübergehender Fehler' }, status: 503 });
        const event = { id: 'event-2', ...submissions.at(-1) };
        file.events.push(event);
        return route.fulfill({ json: event, status: 201 });
      }
      return route.fulfill({ json: { items: [] } });
    });

    await openWorkspace(page);
    await page.getByRole('button', { name: /Wohnung öffnen/ }).click();
    const trigger = page.getByRole('button', { name: /^Ereignis anlegen/ });
    await trigger.click();
    const composer = page.getByRole('form', { name: 'Neues Ereignis' });
    const title = composer.getByRole('textbox', { name: 'Titel' });
    await expect(trigger).toHaveAttribute('aria-expanded', 'true');
    await expect(title).toBeFocused();
    await expect(page.getByRole('dialog')).toHaveCount(0);
    if (hasEvents) {
      const precedingButton = await composer.evaluate(form => form.closest('.case-entry').previousElementSibling.id);
      expect(precedingButton).toBe(await trigger.getAttribute('id'));
    }

    const save = composer.getByRole('button', { name: 'Speichern' });
    await expect(save).toBeDisabled();
    await title.fill('Schlüsselübergabe');
    await composer.getByLabel('Datum', { exact: true }).fill('2026-09-18');
    const body = hasEvents ? 'Schlüssel bei der Verwaltung abgeholt' : '';
    if (body) await composer.getByRole('textbox', { name: 'Beschreibung' }).fill(body);
    await save.click();
    if (hasEvents) {
      await expect(composer.getByRole('alert')).toBeVisible();
      await expect(title).toHaveValue('Schlüsselübergabe');
      await save.click();
    }
    await expect(composer).toBeHidden();
    await expect(page.getByRole('button', { name: 'Überblick', exact: true })).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByText('Schlüsselübergabe', { exact: true })).toBeVisible();
    await page.getByRole('button', { name: /^Chronologie/ }).click();
    const entry = page.locator('article').filter({ hasText: 'Schlüsselübergabe' });
    await expect(entry).toContainText('18.09.2026');
    if (body) await expect(entry).toContainText(body);
    expect(submissions).toEqual(Array(hasEvents ? 2 : 1).fill({ title: 'Schlüsselübergabe', body, occurred_on: '2026-09-18' }));
  });
}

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

test('participants reuse the member tiles with a document panel below the row', async ({ page }) => {
  await page.setViewportSize({ width: 1600, height: 1000 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const senders = { Stadtbau: 8, 'Nordstrom Energie': 5, 'Kanzlei Berger': 2, 'Hausrat Direkt': 1 };
  const links = Object.entries(senders).flatMap(([sender, count]) => Array.from({ length: count }, (_, index) => ({
    id: `${sender}-${index}`, document_id: `doc-${sender}-${index}`, title: `${sender} Schreiben ${index + 1}`, origin: 'manual',
    sender, sender_id: sender, document_type: 'Brief', document_date: `${2026 - index}-02-01`,
  })));
  links.push({ id: 'person', correspondent_id: 'mk', title: 'Mara Klein', role: 'Hausmeisterdienst' });
  const file = {
    id: 'case-1', title: 'Wohnung', category: 'general', icon: 'mdi-folder-outline', color: '#5B6E9A',
    default_view: 'people', document_count: 16, links, events: [],
  };
  await page.route(url => url.pathname.startsWith('/api/'), route => {
    const { pathname } = new URL(route.request().url());
    if (pathname === '/api/case-files') return route.fulfill({ json: { categories: [], items: [file] } });
    if (pathname === '/api/case-files/case-1') return route.fulfill({ json: file });
    if (pathname === '/api/case-files/case-1/facts') return route.fulfill({ json: { facts: [] } });
    if (pathname === '/api/correspondents') return route.fulfill({ json: { items: [{ id: 'mk', name: 'Mara Klein', kind: 'person' }] } });
    if (pathname.endsWith('/thumbnail')) return route.fulfill({ contentType: 'image/svg+xml', body: `<svg xmlns="http://www.w3.org/2000/svg" width="420" height="594"><rect width="420" height="594" fill="#fff" stroke="#ccc"/><path d="M40 60h160M40 130h340M40 150h340M40 170h300M40 230h340M40 250h260" stroke="#999" stroke-width="6"/></svg>` });
    if (pathname.endsWith('/file')) return route.fulfill({ contentType: 'application/pdf', body: syntheticDocumentPdf() });
    return route.fulfill({ json: { items: [] } });
  });
  await openWorkspace(page);
  await page.getByRole('button', { name: /Wohnung öffnen/ }).click();

  const list = page.getByRole('list', { name: 'Beteiligte', exact: true });
  await expect(list.locator('.cmt__name-text')).toHaveText(['Stadtbau', 'Nordstrom Energie', 'Kanzlei Berger', 'Hausrat Direkt', 'Mara Klein']);
  await expect(page.getByRole('complementary', { name: 'Lese-Ansicht' })).toHaveCount(0);
  await expect(page.getByRole('list', { name: 'Anteil je Mitglied' })).toHaveCount(0);
  await expect(list.getByRole('button', { name: 'Rolle bearbeiten für Mara Klein' })).toHaveText('Hausmeisterdienst');
  await expect(list.getByRole('button', { name: /Zuordnung von .* lösen/ })).toHaveCount(1);
  await expect(list.locator('.cmt')).toHaveCount(5);
  await expect(page.getByRole('button', { name: 'Beteiligte hinzufügen' })).toHaveCount(1);

  await list.getByRole('button', { name: 'Nordstrom Energie: 5 Dokumente aufklappen' }).click();
  const panel = page.getByRole('region', { name: 'Dokumente von Nordstrom Energie' });
  await expect(panel.locator('.cdg-doc')).toHaveCount(5);
  const [listBox, panelBox] = [await list.boundingBox(), await panel.boundingBox()];
  expect(Math.abs(listBox.width - panelBox.width)).toBeLessThan(2);

  // Rolle bearbeiten lässt das Panel offen; eine andere Kachel wechselt die Person.
  await list.getByRole('button', { name: 'Rolle hinzufügen für Nordstrom Energie' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Abbrechen' }).click();
  await expect(panel).toBeVisible();
  await list.getByRole('button', { name: 'Kanzlei Berger: 2 Dokumente aufklappen' }).click();
  const office = page.getByRole('region', { name: 'Dokumente von Kanzlei Berger' });
  const fans = () => page.evaluate(() => document.getAnimations().filter(animation => animation.id === 'doc-fan').length);
  expect(await fans()).toBe(0); // reduzierte Bewegung
  await office.getByRole('button', { name: 'Kanzlei Berger Schreiben 2 groß anzeigen' }).click();
  await expect(page.getByRole('region', { name: 'Vorschau: Kanzlei Berger Schreiben 2' })).toBeVisible();
  await page.keyboard.press('Escape');

  // Mehrere Dokumente fächern beim Öffnen auf und landen an ihrem Platz, ein einzelnes nicht.
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  await list.getByRole('button', { name: 'Stadtbau: 8 Dokumente aufklappen' }).click();
  await expect.poll(fans).toBe(8);
  // Auch voll aufgefächert (samt Überschwingen) bleibt alles in der Schublade.
  const outside = await page.evaluate(() => {
    const running = document.getAnimations().filter(animation => animation.id?.startsWith('doc-fan'));
    const { left } = document.querySelector('.cmt-panel').getBoundingClientRect();
    let worst = 0;
    for (const time of [250, 320, 400]) {
      running.forEach(animation => { animation.pause(); animation.currentTime = time; });
      for (const sheet of document.querySelectorAll('.cdg-doc__page img')) worst = Math.max(worst, left - sheet.getBoundingClientRect().left);
    }
    running.forEach(animation => animation.play());
    return worst;
  });
  expect(outside).toBe(0);
  await expect.poll(fans).toBe(0);
  const sheets = page.getByRole('region', { name: 'Dokumente von Stadtbau' }).locator('.cdg-doc__page');
  expect(await sheets.evaluateAll(all => all.map(sheet => getComputedStyle(sheet).transform))).toEqual(Array(8).fill('none'));
  await list.getByRole('button', { name: 'Hausrat Direkt: 1 Dokument aufklappen' }).click();
  await expect(page.getByRole('region', { name: 'Dokumente von Hausrat Direkt' })).toBeVisible();
  expect(await fans()).toBe(0);
});

test('dossier note suggestions stay in the sidebar on wide and narrow layouts', async ({ page }) => {
  await page.setViewportSize({ width: 1600, height: 900 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const file = {
    id: 'case-1', title: 'Wohnung', category: 'general', icon: 'mdi-folder-outline', color: '#5B6E9A',
    default_view: 'notes', document_count: 0, events: [],
    links: [{ id: 'link-1', note_id: 'note-1', title: 'Umzugsplan' }],
  };
  const base = `/api/case-files/${file.id}`;
  const suggestion = { note_id: 'note-2', title: 'Übergabe', snippet: 'Schlüssel bei der Übergabe', reason: 'Passend zum Titel' };
  const assignments = [];
  await page.route(url => url.pathname.startsWith('/api/'), route => {
    const request = route.request();
    const { pathname, searchParams } = new URL(request.url());
    if (pathname === '/api/case-files') return route.fulfill({ json: { categories: [], items: [file] } });
    if (pathname === base) return route.fulfill({ json: file });
    if (pathname === base + '/facts') return route.fulfill({ json: { facts: [] } });
    if (pathname === base + '/summary') return route.fulfill({ json: { summary: null } });
    if (pathname === base + '/suggestions' && searchParams.get('kind') === 'note') {
      return route.fulfill({ json: { items: assignments.length ? [] : [suggestion] } });
    }
    if (pathname === base + '/links' && request.method() === 'POST') {
      assignments.push(request.postDataJSON());
      file.links.push({ id: 'link-2', note_id: suggestion.note_id, title: suggestion.title });
      return route.fulfill({ json: {}, status: 201 });
    }
    return route.fulfill({ json: { items: [] } });
  });

  await openWorkspace(page);
  await page.getByRole('button', { name: /Wohnung öffnen/ }).click();
  const list = page.locator('.case-notes-list');
  const reader = page.getByRole('complementary', { name: 'Lese-Ansicht' });
  const section = page.getByRole('region', { name: 'Passende Notizen' });
  await expect(reader.getByRole('region', { name: 'Passende Notizen' })).toContainText('Übergabe');
  await expect(section).toHaveCount(1);
  await expect(reader.getByRole('heading', { name: 'Auf einen Blick' })).toHaveCount(0);

  await page.setViewportSize({ width: 540, height: 900 });
  await expect(reader).toHaveCount(0);
  await expect(section).toHaveCount(0);
  const trigger = page.getByRole('button', { name: 'Passende Notizen', exact: true });
  await trigger.click();
  const panel = page.getByRole('dialog', { name: 'Passende Notizen' });
  await expect(panel.getByRole('region', { name: 'Passende Notizen' })).toContainText('Übergabe');
  await expect(section).toHaveCount(1);
  await panel.getByRole('button', { name: 'Übergabe zuordnen' }).click();
  await expect(panel.getByText('Keine passenden Notizen')).toBeVisible();
  expect(assignments).toEqual([{ kind: 'note', target_id: 'note-2' }]);
  await panel.getByRole('button', { name: 'Dialog schließen' }).click();
  await expect(panel).toBeHidden();
  await expect(trigger).toBeFocused();
  await expect(list.getByText('Übergabe', { exact: true })).toBeVisible();
});

test('the chronology removes archive suggestions after the first document is linked', async ({ page }) => {
  await page.setViewportSize({ width: 1600, height: 900 });
  const file = {
    id: 'case-1', title: 'Wohnung', category: 'general', icon: 'mdi-folder-outline', color: '#5B6E9A',
    default_view: 'timeline', document_count: 0, links: [],
    events: [{ id: 'event-1', title: 'Einzug', occurred_on: '2026-09-10' }],
  };
  const first = { document_id: 'doc-1', title: 'Mietvertrag', document_date: '2026-09-01', reason: 'Passend zum Titel' };
  const second = { document_id: 'doc-2', title: 'Nebenkosten', document_date: '2026-09-02', reason: 'Passend zur Kategorie' };
  const base = `/api/case-files/${file.id}`;
  let suggestionReads = 0;
  await page.route(url => url.pathname.startsWith('/api/'), route => {
    const request = route.request();
    const { pathname } = new URL(request.url());
    if (pathname === '/api/case-files') return route.fulfill({ json: { categories: [], items: [file] } });
    if (pathname === base) return route.fulfill({ json: file });
    if (pathname === base + '/facts') return route.fulfill({ json: { facts: [] } });
    if (pathname === base + '/summary') return route.fulfill({ json: { summary: null } });
    if (pathname === base + '/suggestions') {
      suggestionReads++;
      return route.fulfill({ json: { items: file.document_count ? [second] : [first, second] } });
    }
    if (pathname === base + '/links' && request.method() === 'POST') {
      expect(request.postDataJSON()).toEqual({ kind: 'document', target_id: first.document_id });
      file.links.push({ ...first, id: 'link-1', origin: 'manual' });
      file.document_count = 1;
      return route.fulfill({ json: {}, status: 201 });
    }
    return route.fulfill({ json: { items: [] } });
  });

  await openWorkspace(page);
  await page.getByRole('button', { name: /Wohnung öffnen/ }).click();
  await expect(page.getByText('Einzug', { exact: true })).toBeVisible();
  const suggestions = page.getByRole('region', { name: 'Passende Dokumente', exact: true });
  await expect(suggestions.getByText('Nebenkosten', { exact: true })).toBeVisible();
  await suggestions.getByRole('button', { name: 'Mietvertrag zuordnen' }).click();
  await expect(suggestions).toHaveCount(0);
  await expect(page.getByText('Mietvertrag', { exact: true })).toBeVisible();
  expect(suggestionReads).toBe(1);

  await page.getByRole('button', { name: /^Dokumente/ }).click();
  const reader = page.getByRole('complementary', { name: 'Lese-Ansicht' });
  await expect(reader.getByRole('region', { name: 'Passende Dokumente', exact: true })).toContainText('Nebenkosten');
});

async function openFavorites(page, count = 9) {
  const items = Array.from({ length: count }, (_, index) => ({
    id: `case-${index}`, title: `Dossier ${index}`, category: 'general', icon: 'mdi-folder-outline', color: '#5B6E9A',
    is_favorite: [1, 5, 7].includes(index), document_count: index, participant_count: 1, previews: [],
    updated_at: `2026-01-${20 - index}`,
  }));
  const categories = [{ value: 'general', title: 'Allgemein', icon: 'mdi-folder-outline', color: '#5B6E9A' }];
  await page.route(url => url.pathname.startsWith('/api/'), route => route.fulfill({
    json: new URL(route.request().url()).pathname === '/api/case-files' ? { categories, items } : { items: [] },
  }));
  await openWorkspace(page);
  await expect(page.locator('.record')).toHaveCount(count);
  await expect.poll(() => page.evaluate(() => document.querySelector('.directory').getAnimations({ subtree: true }).length)).toBe(0);
  return page.getByRole('button', { name: '3', exact: true });
}
const layer = '.filter-shuffle-layer';

test('switching to favorites shuffles the cards and matches the filter button color', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  const toggle = await openFavorites(page);
  // Klick und Messung im selben Seitenaufruf, damit der Zwischenstand nicht verpasst wird.
  const during = await toggle.evaluate(async button => {
    button.click();
    await new Promise(requestAnimationFrame);
    const moving = document.querySelector('[data-file-id="case-5"]').closest('.record');
    return { ghosts: document.querySelectorAll('.filter-shuffle-layer .record').length,
      moving: moving.getAnimations().length, inert: document.querySelector('.filter-shuffle-layer').inert };
  });
  expect(during).toEqual({ ghosts: 6, moving: 1, inert: true });
  await expect(page.locator(layer)).toHaveCount(0);
  await expect(page.locator('.record')).toHaveCount(3);
  const filter = page.getByRole('button', { name: 'Filter und Sortierung angepasst' });
  const background = await filter.evaluate(el => getComputedStyle(el).backgroundColor);
  await expect(toggle).toHaveCSS('background-color', background);
  await expect(toggle).toHaveCSS('color', await filter.evaluate(el => getComputedStyle(el).color));

  // Schnelles Hin und Her lässt keine Kopien oder halbtransparenten Karten zurück.
  for (let i = 0; i < 5; i++) await toggle.click();
  await expect(page.locator(layer)).toHaveCount(0);
  await expect(page.locator('.record')).toHaveCount(9);
  await expect.poll(() => page.evaluate(() => [...document.querySelectorAll('.record')]
    .every(el => !el.getAnimations().length && getComputedStyle(el).opacity === '1'))).toBe(true);
});

test('the favorites switch stays still with reduced motion', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const toggle = await openFavorites(page);
  const animated = await toggle.evaluate(async button => {
    button.click();
    await new Promise(requestAnimationFrame);
    return document.querySelectorAll('.filter-shuffle-layer').length
      + [...document.querySelectorAll('.record')].flatMap(el => el.getAnimations()).length;
  });
  expect(animated).toBe(0);
  await expect(page.locator('.record')).toHaveCount(3);
});

test('every visible card takes part when the view changes, also after scrolling', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  await page.setViewportSize({ width: 1500, height: 1000 });
  await openFavorites(page, 30);
  const change = async (label, scroll) => {
    await page.getByRole('button', { name: /Ändern$/ }).click();
    const option = page.locator('.v-overlay--active .v-list-item').filter({ hasText: label });
    await expect(option).toBeVisible();
    return option.evaluate(async (item, scroll) => {
      const frame = () => new Promise(requestAnimationFrame);
      const root = document.querySelector('.directory');
      root.scrollTop = scroll;
      await frame(); await frame();
      item.click();
      for (let i = 0; i < 6; i++) await frame();
      const view = root.getBoundingClientRect();
      const visible = [...document.querySelectorAll('.record')].filter(el => {
        const rect = el.getBoundingClientRect();
        return rect.bottom > view.top && rect.top < view.bottom;
      });
      return { visible: visible.length, still: visible.filter(el => !el.getAnimations().length).length };
    }, scroll);
  };
  for (const [label, scroll] of [['Kompakt', 0], ['Liste', 0], ['Karten', 0], ['Kompakt', 9999]]) {
    const result = await change(label, scroll);
    expect(result.visible, label).toBeGreaterThan(10);
    expect(result.still, label).toBe(0);
    await expect.poll(() => page.evaluate(() => document.querySelector('.directory').getAnimations({ subtree: true }).length)).toBe(0);
  }
});

test('the rules panel shows matches directly and flags blank conditions', async ({ page }) => {
  const file = {
    id: 'case-1', title: 'Verkehr', description: '', category: 'general', icon: 'mdi-folder-outline', color: '#5B6E9A',
    default_view: 'overview', document_count: 0, previews: [], links: [], events: [], rules_enabled: true,
    rules_json: { version: 1, group: { op: 'AND', rules: [{ field: 'document_type', op: 'equals', value: 'Ordnungswidrigkeit' }] } },
  };
  const previews = [];
  await page.route(url => url.pathname.startsWith('/api/'), route => {
    const path = new URL(route.request().url()).pathname;
    if (path === '/api/case-files') return route.fulfill({ json: { categories: [], items: [file] } });
    if (path === '/api/case-files/case-1/rules/preview') {
      const { group } = route.request().postDataJSON().rules_json;
      previews.push(group);
      const none = group.rules.length > 1 && group.op === 'AND';
      return route.fulfill({ json: { total: none ? 0 : 12, excluded: 0, manual: 0, items: none ? [] : [
        { document_id: 'd1', title: 'Anhörungsbogen', document_date: '2026-11-14', sender: 'Bußgeldstelle' },
        { document_id: 'd2', title: 'Bußgeldbescheid', document_date: '2026-10-02', sender: 'Stadtverwaltung' },
      ] } });
    }
    if (path === '/api/document-types' || path === '/api/tags') return route.fulfill({ json: [] });
    return route.fulfill({ json: { items: [] } });
  });
  await openWorkspace(page);
  await page.getByRole('button', { name: /Verkehr öffnen/ }).click({ button: 'right' });
  await page.getByText('Regeln bearbeiten', { exact: true }).click();
  const editor = page.getByRole('dialog').filter({ hasText: 'Dossier bearbeiten' });
  const matches = editor.getByRole('region', { name: 'Passende Dokumente' });
  await expect(matches.getByText('12 Treffer', { exact: true })).toBeVisible();
  await expect(matches.getByText('Anhörungsbogen', { exact: true })).toBeVisible();
  await expect(matches.getByText('und 10 weitere')).toBeVisible();
  await expect(editor.getByRole('group', { name: 'Es müssen zutreffen' })).toHaveCount(0);

  await editor.getByRole('button', { name: 'Bedingung', exact: true }).click();
  await page.locator('.pm-menu').getByText('Titel', { exact: true }).click();
  await expect(editor.getByText('zählt noch nicht mit')).toBeVisible();
  await expect(matches.getByText('12 Treffer', { exact: true })).toBeVisible();

  await editor.getByPlaceholder('Wert', { exact: true }).fill('Parken');
  await expect(editor.getByText('zählt noch nicht mit')).toHaveCount(0);
  await expect(matches.getByText(/Noch passt kein Dokument/)).toBeVisible();
  const any = editor.getByRole('button', { name: 'Mindestens eine', exact: true });
  await any.click();
  await expect(any).toHaveAttribute('aria-pressed', 'true');
  await expect(matches.getByText('Bußgeldbescheid', { exact: true })).toBeVisible();
  await expect.poll(() => previews.at(-1).op).toBe('OR');
});
