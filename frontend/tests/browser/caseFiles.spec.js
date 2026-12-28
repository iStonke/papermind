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

test('the chronology creates and edits events directly below their actions', async ({ page }) => {
  const file = {
    id: 'case-1', title: 'Wohnung', category: 'general', icon: 'mdi-folder-outline', color: '#5B6E9A',
    default_view: 'timeline', document_count: 0, links: [], events: [],
  };
  const base = `/api/case-files/${file.id}`;
  const saves = [];
  await page.route(url => url.pathname.startsWith('/api/'), route => {
    const request = route.request();
    const { pathname } = new URL(request.url());
    if (pathname === '/api/case-files') return route.fulfill({ json: { categories: [], items: [file] } });
    if (pathname === base) return route.fulfill({ json: file });
    if (pathname === base + '/facts') return route.fulfill({ json: { facts: [] } });
    if (pathname === base + '/summary') return route.fulfill({ json: { summary: null } });
    if (pathname.startsWith(base + '/events') && ['POST', 'PUT'].includes(request.method())) {
      const event = { id: 'event-1', ...request.postDataJSON() };
      saves.push({ method: request.method(), pathname });
      file.events = [event];
      return route.fulfill({ json: event });
    }
    return route.fulfill({ json: { items: [] } });
  });

  await openWorkspace(page);
  await page.getByRole('button', { name: /Wohnung öffnen/ }).click();
  const create = page.getByRole('form', { name: 'Neues Ereignis' });
  await page.getByRole('button', { name: /^Ereignis festhalten/ }).click();
  await expect(create).toBeVisible();
  await create.getByRole('textbox', { name: 'Titel' }).fill('Einzug');
  await create.getByLabel('Datum', { exact: true }).fill('2026-09-10');
  await create.getByRole('button', { name: 'Speichern' }).click();
  const entry = page.locator('article').filter({ hasText: 'Einzug' });
  await expect(entry).toContainText('10.09.2026');

  const add = page.getByRole('button', { name: 'Ereignis hinzufügen', exact: true });
  await add.click();
  await expect(page.locator('.timeline-toolbar-form').getByRole('form', { name: 'Neues Ereignis' })).toBeVisible();
  await create.getByRole('button', { name: 'Abbrechen' }).click();
  await expect(add).toBeFocused();

  const pencil = entry.getByRole('button', { name: 'Ereignis bearbeiten', exact: true });
  await pencil.click();
  const edit = page.getByRole('form', { name: 'Ereignis bearbeiten' });
  const title = edit.getByRole('textbox', { name: 'Titel' });
  await expect(title).toBeFocused();
  await expect(title).toHaveValue('Einzug');
  await expect(entry.locator('xpath=following-sibling::*[1]').getByRole('form', { name: 'Ereignis bearbeiten' })).toBeVisible();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await title.fill('Schlüsselübergabe');
  await edit.getByLabel('Datum', { exact: true }).fill('2025-11-18');
  await edit.getByRole('textbox', { name: 'Beschreibung' }).fill('Schlüssel im Büro abgeholt.');
  await edit.getByRole('button', { name: 'Speichern' }).click();
  const updated = page.locator('article').filter({ hasText: 'Schlüsselübergabe' });
  await expect(updated).toContainText('18.11.2025');
  await expect(updated).toContainText('Schlüssel im Büro abgeholt.');
  await expect(updated.getByRole('button', { name: 'Ereignis bearbeiten' })).toBeFocused();
  expect(saves).toEqual([
    { method: 'POST', pathname: base + '/events' },
    { method: 'PUT', pathname: base + '/events/event-1' },
  ]);
});

test('the dossier note pane edits and saves rich text from a single toolbar', async ({ page }) => {
  await page.setViewportSize({ width: 1600, height: 900 });
  const notes = [
    { id: 'note-1', title: 'Übergabe', text: 'Schlüssel', revision: 1 },
    { id: 'note-2', title: 'Zähler', text: 'Strom ablesen', revision: 1 },
  ].map(note => ({
    ...note,
    body_json: { type: 'doc', content: [
      { type: 'paragraph', content: [{ type: 'text', text: note.text, marks: [{ type: 'bold' }] }] },
    ] },
  }));
  const file = {
    id: 'case-1', title: 'Wohnung', category: 'general', icon: 'mdi-folder-outline', color: '#5B6E9A',
    default_view: 'notes', document_count: 0, events: [],
  };
  const base = `/api/case-files/${file.id}`;
  const patches = [];
  await page.route(url => url.pathname.startsWith('/api/'), route => {
    const request = route.request();
    const { pathname } = new URL(request.url());
    if (pathname === '/api/case-files') return route.fulfill({ json: { categories: [], items: [file] } });
    if (pathname === base) return route.fulfill({ json: {
      ...file, links: notes.map(note => ({ id: 'link-' + note.id, note_id: note.id, title: note.title, note_text: note.text })),
    } });
    if (pathname === base + '/facts') return route.fulfill({ json: { facts: [] } });
    if (pathname === base + '/summary') return route.fulfill({ json: { summary: null } });
    const note = notes.find(item => pathname === '/api/notes/' + item.id);
    if (note && request.method() === 'PATCH') {
      const patch = request.postDataJSON();
      patches.push({ id: note.id, ...patch });
      Object.assign(note, { title: patch.title, body_json: patch.body_json, revision: note.revision + 1 });
    }
    if (note) return route.fulfill({ json: note });
    return route.fulfill({ json: { items: [] } });
  });

  await openWorkspace(page);
  await page.getByRole('button', { name: /Wohnung öffnen/ }).click();
  const list = page.locator('.case-notes-list');
  await list.getByRole('button', { name: /^Übergabe/ }).click();
  const reader = page.getByRole('complementary', { name: 'Lese-Ansicht' });
  const title = reader.getByRole('textbox', { name: 'Titel der Notiz' });
  const editor = reader.locator('.tiptap');
  await expect(title).toHaveValue('Übergabe');
  await expect(editor.locator('strong')).toHaveText('Schlüssel');

  const bar = reader.locator('.doc-overlay__bar');
  const format = bar.getByRole('button', { name: 'Formatierung und Layout' });
  const insert = bar.getByRole('button', { name: 'Einfügen' });
  const actions = bar.getByRole('button', { name: 'Aktionen' });
  await expect(bar.getByRole('toolbar')).toHaveCount(1);
  await expect(reader.getByRole('toolbar')).toHaveCount(1);
  await expect(bar.getByText('Notiz', { exact: true })).toHaveCount(0);
  await expect(bar.locator('.doc-overlay__steps, .doc-overlay__counter')).toHaveCount(0);
  const closeButton = bar.getByRole('button', { name: 'Vorschau schließen' });
  const closeBox = await closeButton.boundingBox();
  const writingPane = await reader.locator('.doc-overlay__text--editor').boundingBox();
  const formatBox = await format.boundingBox();
  expect(Math.abs(formatBox.x - writingPane.x)).toBeLessThan(1);
  expect(Math.abs(closeBox.x + closeBox.width - (writingPane.x + writingPane.width))).toBeLessThan(1);

  await bar.getByRole('button', { name: 'Vollbild' }).click();
  const expandedPane = page.getByRole('region', { name: 'Notiz bearbeiten: Übergabe' });
  await expect(expandedPane.getByRole('toolbar')).toBeVisible();
  await expect(expandedPane.getByRole('textbox', { name: 'Titel der Notiz' })).toHaveValue('Übergabe');
  await expandedPane.getByRole('button', { name: 'Vollbild verlassen' }).click();
  await expect(format).toBeVisible();
  await format.press('ArrowDown');
  const formatMenu = bar.getByRole('menu', { name: 'Formatierung und Layout' });
  await expect(formatMenu.getByRole('menuitemcheckbox', { name: 'Fett' })).toBeFocused();
  await expect(formatMenu.getByRole('menuitemradio', { name: '2 Spalten' })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(format).toBeFocused();
  await expect(formatMenu).toBeHidden();
  await insert.click();
  const insertMenu = bar.getByRole('menu', { name: 'Einfügen' });
  await expect(insertMenu.getByRole('menuitem', { name: 'Tabelle' })).toBeVisible();
  await expect(insertMenu.getByRole('menuitem', { name: 'Mitschrift' })).toBeVisible();
  await insert.click();

  await actions.click();
  await page.getByText('Suchen und ersetzen', { exact: true }).click();
  const search = reader.getByRole('textbox', { name: 'Suchbegriff in dieser Notiz' });
  await expect(search).toBeFocused();
  await search.fill('Schlüssel');
  await search.press('Escape');
  await expect(search).toBeHidden();
  await expect(title).toBeVisible();

  await title.fill('Schlüsselübergabe');
  await editor.locator('strong').click();
  await editor.press('ControlOrMeta+ArrowRight');
  await page.keyboard.insertText(' am Montag');
  await expect.poll(() => patches.length).toBeGreaterThan(0);
  expect(patches.at(-1)).toMatchObject({ id: 'note-1', title: 'Schlüsselübergabe', base_revision: 1 });
  expect(JSON.stringify(patches.at(-1).body_json)).toContain('"type":"bold"');
  await expect(list.getByRole('button', { name: /^Schlüsselübergabe/ })).toContainText('am Montag');

  await format.click();
  await formatMenu.getByRole('menuitem', { name: 'Überschrift 2' }).click();
  await expect(editor.locator('h2')).toHaveText('Schlüssel am Montag');
  await expect(editor).toBeFocused();
  await actions.click();
  await page.getByText('Rückgängig', { exact: true }).click();
  await expect(editor.locator('h2')).toHaveCount(0);
  await expect(editor).toBeFocused();
  await expect(page.getByText('Wiederholen', { exact: true })).toBeHidden();
  await actions.click();
  await page.getByText('Wiederholen', { exact: true }).click();
  await expect(editor.locator('h2')).toHaveText('Schlüssel am Montag');

  await list.getByRole('button', { name: /^Zähler/ }).click();
  await expect(title).toHaveValue('Zähler');
  await expect(editor).toContainText('Strom ablesen');
  expect(patches.filter(patch => patch.id === 'note-2')).toEqual([]);
  await title.fill('Energiezähler');
  await reader.getByRole('button', { name: 'Vorschau schließen' }).click();
  await expect(list.getByRole('button', { name: /^Energiezähler/ })).toBeVisible();
  expect(patches.at(-1)).toMatchObject({ id: 'note-2', title: 'Energiezähler', base_revision: 1 });

  await page.setViewportSize({ width: 360, height: 800 });
  await expect(reader).toHaveCount(0);
  await list.getByRole('button', { name: /^Energiezähler/ }).click();
  const narrowPane = page.getByRole('region', { name: 'Notiz bearbeiten: Energiezähler' });
  const narrowBar = narrowPane.locator('.doc-overlay__bar');
  const narrowTitle = narrowPane.getByRole('textbox', { name: 'Titel der Notiz' });
  await expect(narrowBar.getByRole('toolbar')).toBeVisible();
  await expect(narrowTitle).toHaveValue('Energiezähler');
  await narrowBar.getByRole('button', { name: 'Formatierung und Layout' }).click();
  const narrowMenu = narrowBar.getByRole('menu');
  await expect(narrowMenu).toBeVisible();
  const menuBox = await narrowMenu.boundingBox();
  const paneBox = await narrowPane.boundingBox();
  expect(menuBox.x).toBeGreaterThanOrEqual(paneBox.x);
  expect(menuBox.x + menuBox.width).toBeLessThanOrEqual(paneBox.x + paneBox.width);
});

for (const hasNotes of [true, false]) {
  test(`new note opens a blank dossier editor on a ${hasNotes ? 'wide' : 'narrow'} screen`, async ({ page }) => {
    await page.setViewportSize({ width: hasNotes ? 1600 : 540, height: 900 });
    const file = {
      id: 'case-1', title: 'Wohnung', category: 'general', icon: 'mdi-folder-outline', color: '#5B6E9A',
      default_view: 'notes', document_count: 0, events: [],
      links: hasNotes ? [{ id: 'link-1', note_id: 'note-1', title: 'Übergabeprotokoll' }] : [],
    };
    const base = `/api/case-files/${file.id}`;
    const note = {
      id: 'note-2', title: '', revision: 1, created_at: '2026-09-10T08:00:00Z',
      body_json: { type: 'doc', content: [{ type: 'paragraph' }] },
    };
    const creations = [];
    const assignments = [];
    const edits = [];
    await page.route(url => url.pathname.startsWith('/api/'), route => {
      const request = route.request();
      const { pathname } = new URL(request.url());
      if (pathname === '/api/case-files') return route.fulfill({ json: { categories: [], items: [file] } });
      if (pathname === base) return route.fulfill({ json: file });
      if (pathname === base + '/facts') return route.fulfill({ json: { facts: [] } });
      if (pathname === base + '/summary') return route.fulfill({ json: { summary: null } });
      if (pathname === '/api/notes' && request.method() === 'POST') {
        creations.push(request.postDataJSON());
        return route.fulfill({ json: note, status: 201 });
      }
      if (pathname === '/api/notes/note-1') {
        return route.fulfill({ json: { ...note, id: 'note-1', title: 'Übergabeprotokoll' } });
      }
      if (pathname === base + '/links' && request.method() === 'POST') {
        assignments.push(request.postDataJSON());
        if (hasNotes && assignments.length === 1) return route.fulfill({ json: { detail: 'Vorübergehender Fehler' }, status: 503 });
        const link = { id: 'link-2', note_id: note.id };
        file.links.unshift({ ...link, title: 'Ohne Titel', note_created: note.created_at });
        return route.fulfill({ json: link, status: 201 });
      }
      if (pathname === '/api/notes/' + note.id && request.method() === 'PATCH') {
        const patch = request.postDataJSON();
        edits.push(patch);
        Object.assign(note, { title: patch.title, body_json: patch.body_json, revision: note.revision + 1 });
        return route.fulfill({ json: note });
      }
      return route.fulfill({ json: { items: [] } });
    });

    await openWorkspace(page);
    await page.getByRole('button', { name: /Wohnung öffnen/ }).click();
    const trigger = page.getByRole('button', { name: /^Neue Notiz/ });
    if (hasNotes) {
      await page.getByRole('button', { name: /^Übergabeprotokoll/ }).click();
      await expect(page.getByRole('textbox', { name: 'Titel der Notiz' })).toHaveValue('Übergabeprotokoll');
      const failedAssignment = page.waitForResponse(response => new URL(response.url()).pathname === base + '/links');
      await trigger.click();
      expect((await failedAssignment).status()).toBe(503);
      await expect(page.getByRole('region', { name: 'Notiz bearbeiten: Übergabeprotokoll' })).toBeVisible();
    }
    await trigger.click();
    const pane = page.getByRole('region', { name: 'Notiz bearbeiten: Ohne Titel' });
    if (hasNotes) await expect(page.getByRole('complementary', { name: 'Lese-Ansicht' }).getByRole('region', { name: 'Notiz bearbeiten: Ohne Titel' })).toBeVisible();
    const title = pane.getByRole('textbox', { name: 'Titel der Notiz' });
    const body = pane.locator('.tiptap');
    await expect(title).toHaveValue('');
    await expect(body).toHaveText('');
    await expect(body).toBeFocused();
    await expect(page.getByRole('dialog')).toHaveCount(0);
    expect(creations).toEqual([{}]);
    expect(assignments).toEqual(Array(hasNotes ? 2 : 1).fill({ kind: 'note', target_id: 'note-2' }));

    await page.keyboard.insertText('Schlüssel im Büro abholen.');
    await expect.poll(() => edits.length).toBeGreaterThan(0);
    expect(edits.at(-1)).toMatchObject({ base_revision: 1 });
    await expect(page.locator('.case-notes-list')).toContainText('Schlüssel im Büro abholen.');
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

test('one dossier participant shows documents directly and keeps participant actions', async ({ page }) => {
  const documentTitle = 'Übergabeprotokoll und zusätzliche Hinweise zur Wohnung im Dezember';
  const role = 'Vermittlung und Verwaltung der langfristigen Finanzierung für alle Wohneinheiten';
  const base = {
    category: 'general', icon: 'mdi-folder-outline', color: '#5B6E9A', default_view: 'people', events: [],
  };
  const withDocument = {
    ...base, id: 'case-1', title: 'Wohnung', document_count: 1,
    links: [{
      id: 'link-1', document_id: 'doc-1', title: documentTitle, origin: 'manual',
      sender: 'Nordbau', sender_id: 'office', document_date: '2026-02-01',
    }],
  };
  const withoutDocuments = {
    ...base, id: 'case-2', title: 'Hausverwaltung', document_count: 0,
    links: [{ id: 'link-2', correspondent_id: 'manager', title: 'Bank', role }],
  };
  const files = [withDocument, withoutDocuments];
  await page.route(url => url.pathname.startsWith('/api/'), route => {
    const { pathname } = new URL(route.request().url());
    if (pathname === '/api/case-files') return route.fulfill({ json: { categories: [], items: files } });
    const file = files.find(item => pathname === '/api/case-files/' + item.id);
    if (file) return route.fulfill({ json: file });
    if (pathname.endsWith('/file')) return route.fulfill({ contentType: 'application/pdf', body: syntheticDocumentPdf() });
    return route.fulfill({ json: { items: [] } });
  });

  await openWorkspace(page);
  await page.getByRole('button', { name: 'Wohnung öffnen', exact: true }).click();
  const panel = page.getByRole('region', { name: 'Dokumente von Nordbau' });
  const document = panel.getByRole('button', { name: documentTitle + ' groß anzeigen' });
  await expect(document).toBeVisible();
  const title = document.getByText(documentTitle, { exact: true });
  await expect(title).toHaveCSS('display', 'block');
  expect(await title.evaluate(element => element.scrollHeight <= element.clientHeight)).toBe(true);
  await expect(page.getByRole('list', { name: 'Beteiligte', exact: true })).toHaveCount(0);
  await expect(panel.getByRole('button', { name: 'Rolle hinzufügen für Nordbau' })).toBeVisible();
  await expect(panel.getByRole('button', { name: 'Profil öffnen' })).toBeVisible();
  await expect(panel.getByRole('button', { name: 'Zuordnung von Nordbau lösen' })).toHaveCount(0);
  await document.click();
  await expect(page.getByRole('region', { name: 'Vorschau: ' + documentTitle })).toBeVisible();
  await page.keyboard.press('Escape');

  await page.getByRole('button', { name: 'Dossiers', exact: true }).click();
  await page.setViewportSize({ width: 390, height: 900 });
  await page.getByRole('button', { name: 'Hausverwaltung öffnen', exact: true }).click();
  const emptyPanel = page.getByRole('region', { name: 'Dokumente von Bank' });
  await expect(emptyPanel.getByText('Keine Dokumente.', { exact: true })).toBeVisible();
  const roleLabel = emptyPanel.getByRole('button', { name: 'Rolle bearbeiten für Bank' }).getByText(role, { exact: true });
  await expect(roleLabel).toHaveCSS('white-space', 'normal');
  expect(await roleLabel.evaluate(element => element.scrollWidth <= element.clientWidth)).toBe(true);
  await expect(emptyPanel.getByRole('button', { name: 'Zuordnung von Bank lösen' })).toBeVisible();
  await expect(page.getByRole('list', { name: 'Beteiligte', exact: true })).toHaveCount(0);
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
  await page.setViewportSize({ width: 1600, height: 640 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const file = {
    id: 'case-1', title: 'Wohnung', category: 'general', icon: 'mdi-folder-outline', color: '#5B6E9A',
    default_view: 'notes', document_count: 0, events: [],
    links: [{ id: 'link-1', note_id: 'note-1', title: 'Umzugsplan' }],
  };
  const base = `/api/case-files/${file.id}`;
  const suggestion = { note_id: 'note-2', title: 'Übergabe', snippet: 'Schlüssel bei der Übergabe', reason: 'Passend zum Titel' };
  const suggestions = [suggestion, ...Array.from({ length: 10 }, (_, index) => ({
    ...suggestion, note_id: `match-${index}`, title: `Notizvorschlag ${index + 1}`,
  }))];
  const assignments = [];
  await page.route(url => url.pathname.startsWith('/api/'), route => {
    const request = route.request();
    const { pathname, searchParams } = new URL(request.url());
    if (pathname === '/api/case-files') return route.fulfill({ json: { categories: [], items: [file] } });
    if (pathname === base) return route.fulfill({ json: file });
    if (pathname === base + '/facts') return route.fulfill({ json: { facts: [] } });
    if (pathname === base + '/summary') return route.fulfill({ json: { summary: null } });
    if (pathname === base + '/suggestions' && searchParams.get('kind') === 'note') {
      return route.fulfill({ json: { items: assignments.length ? [] : suggestions } });
    }
    if (pathname === '/api/notes/note-1') return route.fulfill({ json: {
      id: 'note-1', title: 'Umzugsplan', revision: 1,
      body_json: { type: 'doc', content: [{ type: 'paragraph' }] },
    } });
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

  expect(await reader.evaluate(element => {
    element.scrollTop = element.scrollHeight;
    return element.scrollTop;
  })).toBeGreaterThan(0);
  await list.getByRole('button', { name: /^Umzugsplan/ }).click();
  await expect(reader.getByRole('textbox', { name: 'Titel der Notiz' })).toHaveValue('Umzugsplan');
  await expect(section).toBeHidden();
  expect(await reader.evaluate(element => {
    element.scrollTop = element.scrollHeight;
    return element.scrollTop;
  })).toBe(0);
  await reader.getByRole('button', { name: 'Vorschau schließen' }).click();
  await expect(section.getByText('Übergabe', { exact: true })).toBeVisible();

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

test('dossiers reveal on first entry and stay visible on view changes and return from detail', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  await page.setViewportSize({ width: 1500, height: 1000 });
  await page.addInitScript(() => {
    window.dossierReveals = 0;
    const animate = Element.prototype.animate;
    Element.prototype.animate = function (keyframes, options) {
      if (this.matches('.directory .record') && keyframes[0]?.opacity === 0 && keyframes.at(-1)?.opacity === 1) {
        window.dossierReveals++;
      }
      return animate.call(this, keyframes, options);
    };
  });
  await openFavorites(page, 30);
  const revealCount = await page.evaluate(() => window.dossierReveals);
  expect(revealCount).toBeGreaterThan(0);

  for (const [label, mode] of [['Kompakt', 'compact'], ['Liste', 'list'], ['Karten', 'cards']]) {
    await page.getByRole('button', { name: /Ändern$/ }).click();
    const option = page.locator('.v-overlay--active .v-list-item').filter({ hasText: label });
    await option.click();
    const record = page.locator('.records.' + mode + ' .record').first();
    await expect(record).toHaveCSS('opacity', '1');
  }

  await page.getByRole('button', { name: 'Dossier 1 öffnen', exact: true }).click();
  await expect(page.locator('.directory')).toHaveCount(0);
  await page.getByRole('button', { name: 'Dossiers', exact: true }).click();
  await expect(page.locator('.record').first()).toHaveCSS('opacity', '1');
  expect(await page.evaluate(() => window.dossierReveals)).toBe(revealCount);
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

test('the chronology is one continuous line that grows with scrolling', async ({ page }) => {
  await page.setViewportSize({ width: 1000, height: 760 });
  const events = Array.from({ length: 18 }, (_, index) => ({
    id: 'event-' + index, title: 'Eintrag ' + (index + 1), body: index % 4 ? '' : 'Kurze Beschreibung zum Eintrag.',
    occurred_on: `${2026 - Math.floor(index / 6)}-${String(12 - (index % 6) * 2).padStart(2, '0')}-10`,
  }));
  const file = {
    id: 'case-1', title: 'Wohnung', category: 'general', icon: 'mdi-folder-outline', color: '#5B6E9A',
    default_view: 'timeline', document_count: 0, links: [], events,
  };
  await page.route(url => url.pathname.startsWith('/api/'), route => {
    const { pathname } = new URL(route.request().url());
    if (pathname === '/api/case-files') return route.fulfill({ json: { categories: [], items: [file] } });
    if (pathname === '/api/case-files/case-1') return route.fulfill({ json: file });
    if (pathname.endsWith('/facts')) return route.fulfill({ json: { facts: [] } });
    if (pathname.endsWith('/summary')) return route.fulfill({ json: { summary: null } });
    return route.fulfill({ json: { items: [] } });
  });
  await openWorkspace(page);
  await page.getByRole('button', { name: /Wohnung öffnen/ }).click();
  const track = page.locator('.track');
  const line = track.locator('.track-line');
  const height = () => line.evaluate(el => el.offsetHeight);
  const trackHeight = () => track.evaluate(el => el.clientHeight);
  const last = track.locator('article').last();
  await expect(track).toHaveCount(1);
  await expect(track.getByRole('heading', { level: 2 })).toHaveText(['2026', '2025', '2024']);
  await expect(track.getByRole('button', { name: /^20\d\d/ })).toHaveCount(0);
  await expect(track.locator('article').first()).toHaveCSS('opacity', '1');
  await expect(last).toHaveCSS('opacity', '0');
  expect(await height()).toBeLessThan(await trackHeight() - 100);

  await last.scrollIntoViewIfNeeded();
  await expect(last).toHaveCSS('opacity', '1');
  await expect(track.locator('[data-grow="waiting"]')).toHaveCount(0);
  await expect.poll(async () => await trackHeight() - await height()).toBeLessThan(20);

  await page.getByRole('button', { name: 'Älteste zuerst' }).click();
  await expect(track.getByRole('heading', { level: 2 })).toHaveText(['2024', '2025', '2026']);
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.getByRole('button', { name: 'Neueste zuerst' }).click();
  await expect(track.locator('[data-grow="waiting"]')).toHaveCount(0);
  await expect(track.locator('article').last()).toHaveCSS('opacity', '1');
  expect(await trackHeight() - await height()).toBeLessThan(20);
});

test('the reading column centers its content on every tab', async ({ page }) => {
  await page.setViewportSize({ width: 1600, height: 900 });
  const file = {
    id: 'case-1', title: 'Auto', category: 'general', icon: 'mdi-folder-outline', color: '#5B6E9A',
    default_view: 'timeline', document_count: 1, events: [],
    links: [
      { id: 'link-1', document_id: 'doc-1', title: 'Rechnung', document_date: '2026-04-30', origin: 'manual' },
      { id: 'link-2', note_id: 'note-1', title: 'Übergabe', note_text: 'Schlüssel', origin: 'manual' },
    ],
  };
  const suggestion = { id: 'other-1', title: 'Versicherung', reason: 'Gleicher Beteiligter', day: '2026-01-01' };
  await page.route(url => url.pathname.startsWith('/api/'), route => {
    const { pathname } = new URL(route.request().url());
    if (pathname === '/api/case-files') return route.fulfill({ json: { categories: [], items: [file] } });
    if (pathname === '/api/case-files/case-1') return route.fulfill({ json: file });
    if (pathname.endsWith('/facts')) return route.fulfill({ json: { facts: [] } });
    if (pathname.endsWith('/summary')) return route.fulfill({ json: { summary: null } });
    if (pathname.endsWith('/suggestions')) return route.fulfill({ json: { items: [suggestion] } });
    return route.fulfill({ json: { items: [] } });
  });
  await openWorkspace(page);
  await page.getByRole('button', { name: /Auto öffnen/ }).click();
  const reader = page.getByRole('complementary', { name: 'Lese-Ansicht' });
  for (const [tab, heading] of [['Chronologie', 'Auf einen Blick'], ['Dokumente', 'Passende Dokumente'], ['Notizen', 'Passende Notizen']]) {
    await page.locator('nav').getByRole('button', { name: new RegExp('^' + tab) }).click();
    await expect(reader.getByRole('heading', { name: heading })).toBeVisible();
    const gaps = await reader.evaluate(el => {
      const outer = el.getBoundingClientRect();
      const inner = el.querySelector('.facts > *').getBoundingClientRect();
      return { left: inner.left - outer.left - el.clientLeft, right: outer.left + el.clientLeft + el.clientWidth - inner.right };
    });
    expect(Math.abs(gaps.left - gaps.right), tab + JSON.stringify(gaps)).toBeLessThanOrEqual(1);
  }
});

for (const width of [1400, 800]) {
  test(`the facts tab is a card deck next to its summary at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.emulateMedia({ reducedMotion: 'reduce' });
    const file = {
      id: 'case-1', title: 'Auto', category: 'general', icon: 'mdi-folder-outline', color: '#5B6E9A', created_at: '2026-01-02',
      default_view: 'facts', document_count: 7, events: [],
      links: [{ id: 'link-1', document_id: 'doc-2026', title: 'Rechnung', document_date: '2026-04-30', origin: 'manual' }],
    };
    const fact = (year, name, kind, label, value) => {
      const key = `doc-${year}:${name}`;
      return { key, keys: [key], kind, label, value, hidden: false, claim_ids: [], text: `${label} ${value}`, quotes: [`${label} ${value}`],
        sources: [{ id: 'doc-' + year, title: `Rechnung ${year}.pdf`, date: year + '-04-30', page: 2, quotes: [`${label}: ${value} laut ${year}`] }] };
    };
    const facts = {
      coverage: { documents: 7, evaluated: 7, pending: 0, requested: 0, no_text: 0 }, extraction: { available: true, schedule: 'night' },
      facts: [2026, 2025, 2024, 2023, 2022, 2021, 2020].flatMap(year => [
        fact(year, 'cover', 'amount', 'Versicherungssumme', '100 Mio. €'), fact(year, 'sum', 'amount', 'Jahresbeitrag', `${year - 1900},00 €`),
        fact(year, 'date', 'date', 'Fällig am', '15.05.' + year)]),
    };
    const text = 'Der Beitrag betrug 124,00 € und zuletzt 126,00 €.';
    const anchor = (value, year) => ({ start: text.indexOf(value), end: text.indexOf(value) + value.length, fact_key: `doc-${year}:sum` });
    const briefing = {
      status: 'idle', stale: false, can_generate: true, model: 'lokal:7b', created_at: '2026-12-21T09:00:00Z', evidence: {},
      briefing: { headline: 'KFZ-Dossier im Überblick', rejected: [], sections: [{ key: 'costs', title: 'Laufende Kosten', fact_keys: [],
        sentences: [{ text, fact_keys: ['doc-2024:sum'], anchors: [anchor('124,00 €', 2024), anchor('126,00 €', 2026)] }] }] },
    };
    let state = briefing;
    const posts = [];
    await page.route(url => url.pathname.startsWith('/api/'), route => {
      const request = route.request();
      const { pathname } = new URL(request.url());
      if (pathname === '/api/case-files') return route.fulfill({ json: { categories: [], items: [file] } });
      if (pathname === '/api/case-files/case-1') return route.fulfill({ json: file });
      if (request.method() === 'POST') {
        const body = request.postDataJSON();
        posts.push([pathname.split('/').slice(4).join('/'), body]);
        if (pathname.endsWith('/briefing')) {
          state = { ...briefing, status: 'running', stage: 'assign' };
          return route.fulfill({ json: state });
        }
        facts.facts.find(item => item.key === body.key).hidden = true;
      }
      if (pathname.includes('/facts')) return route.fulfill({ json: facts });
      if (pathname.endsWith('/briefing')) return route.fulfill({ json: state });
      if (pathname.endsWith('/summary')) return route.fulfill({ json: { summary: null } });
      return route.fulfill({ json: { items: [] } });
    });
    await openWorkspace(page);
    await page.getByRole('button', { name: /Auto öffnen/ }).click();
    await page.locator('nav').getByRole('button', { name: /^Fakten/ }).click();
    const deck = page.getByRole('region', { name: 'Fakten', exact: true });
    const front = deck.locator('.card[data-pose="0"]');
    // Geschlossene Menüs bleiben ausgeblendet im DOM.
    const menu = page.locator('.pm-menu:visible');
    const summary = page.getByRole('region', { name: 'Zusammenfassung' });

    // Hauptwert ist der Beitrag, nicht die Versicherungssumme.
    await expect(front.locator('.main')).toHaveText(/126,00 €\s*Jahresbeitrag/);
    await expect(deck.locator('.pager output')).toHaveText('1 von 7');
    // Breit in der Seitenleiste des Dossiers, schmal unter den Karten; Kernsätze über das Dossier selbst fehlen.
    await expect(page.locator('.reader').getByRole('region', { name: 'Zusammenfassung' })).toHaveCount(width >= 1400 ? 1 : 0);
    await expect(summary).toHaveCount(1);
    await expect(summary.getByText('KFZ-Dossier')).toHaveCount(0);
    await expect(summary.getByRole('status')).toHaveText('Aus allen 7 Dokumenten · ausgewertet am 21.12.2026');
    await expect(summary.locator('.is-current')).toHaveText('126,00 €');

    // Register, Pfeiltasten und „Älter“.
    await deck.getByRole('button', { name: '2025', exact: true }).click();
    await expect(front.locator('.main')).toContainText('125,00 €');
    await page.keyboard.press('ArrowLeft');
    await expect(deck.locator('.pager output')).toHaveText('1 von 7');
    await deck.getByRole('button', { name: 'Ältere Jahre' }).click();
    await menu.getByText('2021', { exact: true }).click();
    await expect(front.locator('.main')).toContainText('121,00 €');
    await expect(deck.getByRole('button', { name: 'Ältere Jahre, gewählt 2021' })).toBeVisible();

    // Ein Wert der Zusammenfassung holt seine Karte samt Beleg nach vorn.
    await summary.getByRole('button', { name: '124,00 €' }).click();
    await expect(front.locator('.main')).toHaveAttribute('aria-expanded', 'true');
    await expect(front.getByText('„Jahresbeitrag: 124,00 € laut 2024“')).toBeVisible();
    await expect(summary.locator('.is-current')).toHaveText('124,00 €');

    // Die Vorschau öffnet in der Seitenleiste und blättert mit den Karten mit.
    if (width >= 1400) {
      await front.getByRole('button', { name: /Dokument öffnen/ }).click();
      const preview = page.locator('.reader .doc-overlay');
      await expect(preview).toHaveAttribute('aria-label', /Rechnung 2024/);
      await deck.getByRole('button', { name: 'Nächste Karte' }).click();
      await expect(preview).toHaveAttribute('aria-label', /Rechnung 2023/);
      await page.keyboard.press('ArrowLeft');
      await expect(front.locator('.main')).toContainText('124,00 €');
      await expect(preview).toHaveAttribute('aria-label', /Rechnung 2024/);
      await preview.press('Escape');
      await expect(preview).toHaveCount(0);
      await expect(summary).toBeVisible();
    }

    await deck.getByRole('searchbox').fill('15.05.2022');
    await expect(front.locator('.main')).toContainText('122,00 €');
    await expect(deck.locator('.pager')).toHaveCount(0);
    await deck.getByRole('searchbox').press('Escape');

    // Ohne Auswahl gilt das Menü der ganzen Karte, melden lässt sich nur ein einzelner Wert.
    await front.getByRole('button', { name: 'Weitere Aktionen' }).click();
    await expect(menu.locator('.danger')).toHaveClass(/v-list-item--disabled/);
    await page.keyboard.press('Escape');
    await expect(menu).toHaveCount(0);
    await front.getByRole('button', { name: /Fällig am/ }).click();
    await front.getByRole('button', { name: 'Weitere Aktionen' }).click();
    await menu.getByText('Ausblenden', { exact: true }).click();
    await expect(front.getByRole('button', { name: /Fällig am/ })).toHaveCount(0);
    expect(posts).toEqual([['facts/hidden', { key: 'doc-2026:date' }]]);
    await expect(menu).toHaveCount(0);
    await front.getByRole('button', { name: 'Weitere Aktionen' }).click();
    await menu.getByText('Ausblenden', { exact: true }).click();
    await expect(deck.locator('.pager output')).toHaveText('1 von 6');
    await expect(menu).toHaveCount(0);

    await front.getByRole('button', { name: 'Weitere Aktionen' }).click();
    await menu.getByText('Ausgeblendete anzeigen').click();
    await expect(deck.getByRole('region', { name: 'Ausgeblendete Fakten' }).getByRole('listitem')).toHaveCount(3);
    await expect(menu).toHaveCount(0);
    await front.getByRole('button', { name: 'Weitere Aktionen' }).click();
    await menu.getByText('Neu auswerten').click();
    await expect(summary.getByRole('status')).toHaveText('Die Fakten werden Themen zugeordnet …');
    state = { ...briefing, stale: true };
    await expect(summary.getByRole('button', { name: 'Aktualisieren' })).toBeVisible();
  });
}
