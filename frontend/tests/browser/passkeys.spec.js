import { expect, test } from '@playwright/test';

// WebAuthn lehnt IP-Adressen ab, daher hier localhost statt 127.0.0.1.
const useLocalhost = (baseURL) => baseURL.replace('127.0.0.1', 'localhost');
const CHALLENGE = 'AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8';
const USER_ID = 'AAECAwQFBgcICQoLDA0ODw';

async function addAuthenticator(page, verified = true) {
  const session = await page.context().newCDPSession(page);
  await session.send('WebAuthn.enable');
  const { authenticatorId } = await session.send('WebAuthn.addVirtualAuthenticator', {
    options: {
      protocol: 'ctap2', transport: 'internal', hasResidentKey: true,
      hasUserVerification: true, isUserVerified: verified, automaticPresenceSimulation: true,
    },
  });
  return { session, authenticatorId };
}

const loginOptions = { challenge_id: 'c-login', public_key: { challenge: CHALLENGE, rpId: 'localhost', userVerification: 'required', timeout: 3000 } };
const creationOptions = {
  challenge_id: 'c-register',
  public_key: {
    challenge: CHALLENGE, rp: { id: 'localhost', name: 'PaperMind' }, user: { id: USER_ID, name: 'anna', displayName: 'Anna' },
    pubKeyCredParams: [{ type: 'public-key', alg: -7 }], excludeCredentials: [], timeout: 3000,
    authenticatorSelection: { residentKey: 'required', requireResidentKey: true, userVerification: 'required' },
  },
};

/** Kleiner API-Ersatz; `state` hält fest, was der Browser wirklich sendet. */
async function mockApi(page, state) {
  await page.route('**/api/**', async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (!path.startsWith('/api/')) return route.continue();
    const body = request.postDataJSON?.() ?? null;
    if (path === '/api/auth/passkeys/config') return route.fulfill({ json: state.config });
    if (path === '/api/auth/passkeys/login/options') return route.fulfill({ json: loginOptions });
    if (path === '/api/auth/passkeys/login') {
      state.login = body;
      return state.loginError
        ? route.fulfill({ status: 401, json: { error: { code: state.loginError, message: 'x' } } })
        : route.fulfill({ json: { access_token: 'token', expires_in: 3600, refresh_expires_in: 9, user: { id: 'u', username: 'anna' } } });
    }
    if (path === '/api/auth/passkeys/register/options') {
      return body.password === 'richtig'
        ? route.fulfill({ json: creationOptions })
        : route.fulfill({ status: 400, json: { error: { code: 'BAD_REQUEST', message: 'x' } } });
    }
    if (path === '/api/auth/passkeys' && request.method() === 'GET') return route.fulfill({ json: state.passkeys });
    if (path === '/api/auth/passkeys') {
      state.created = body;
      return route.fulfill({ status: 201, json: { id: 'p1', name: body.name, backed_up: true, created_at: '2026-12-23T08:00:00Z', last_used_at: null } });
    }
    if (path === '/api/auth/passkeys/p1') {
      state.changes.push(request.method());
      return route.fulfill({ json: request.method() === 'PATCH' ? { ...state.passkeys[0], id: 'p1', name: body.name } : { ok: true } });
    }
    return route.fulfill({ status: 401, json: {} });
  });
}

const newState = (origin, extra = {}) => ({ config: { origin, in_use: true }, passkeys: [], changes: [], ...extra });

async function openAccountView(page, origin) {
  await page.route('**/__passkeys', route => route.fulfill({ contentType: 'text/html', body: '<html><body><div id="app"></div></body></html>' }));
  await page.goto(`${origin}/__passkeys`);
  await page.evaluate(async () => (await import('/tests/browser/fixtures/passkeys.js')).mountPasskeys());
}

test('add a passkey, then sign in with it', async ({ page, baseURL }) => {
  const origin = useLocalhost(baseURL);
  const state = newState(origin);
  await mockApi(page, state);
  const { session, authenticatorId } = await addAuthenticator(page);

  await openAccountView(page, origin);
  await page.getByRole('button', { name: 'Passkey hinzufügen' }).click();
  await page.getByLabel('Aktuelles Passwort').fill('falsch');
  await page.getByRole('button', { name: 'Passkey erstellen' }).click();
  await expect(page.getByText('Das Passwort ist falsch.')).toBeVisible();
  await page.getByLabel('Aktuelles Passwort').fill('richtig');
  await page.getByLabel('Name des Passkeys').fill('MacBook');
  await page.getByRole('button', { name: 'Passkey erstellen' }).click();
  await expect(page.getByRole('list', { name: 'Angelegte Passkeys' })).toContainText('MacBook');
  expect(state.created).toMatchObject({ challenge_id: 'c-register', name: 'MacBook', credential: { type: 'public-key' } });
  expect(state.created.credential.response.attestationObject).toMatch(/^[\w-]+$/);
  const { credentials } = await session.send('WebAuthn.getCredentials', { authenticatorId });
  expect(credentials).toHaveLength(1);

  await page.goto(`${origin}/login?redirect=/login`);
  await page.getByRole('button', { name: 'Mit Passkey anmelden' }).click();
  await expect.poll(() => state.login?.credential.id).toBe(state.created.credential.id);
  expect(state.login.credential.response.userHandle).toBe(USER_ID);
  expect(state.login.credential.response.signature).toMatch(/^[\w-]+$/);
});

test('rename and remove a passkey', async ({ page, baseURL }) => {
  const origin = useLocalhost(baseURL);
  const state = newState(origin, {
    passkeys: [{ id: 'p1', name: 'Safari · macOS', backed_up: true, created_at: '2026-12-23T08:00:00Z', last_used_at: null }],
  });
  await mockApi(page, state);
  await openAccountView(page, origin);
  await page.getByRole('button', { name: 'Safari · macOS umbenennen' }).click();
  await page.getByLabel('Name', { exact: true }).fill('iPhone');
  await page.getByRole('button', { name: 'Speichern' }).click();
  await page.getByRole('button', { name: 'iPhone entfernen' }).click();
  await page.getByRole('button', { name: 'Entfernen', exact: true }).click();
  await expect(page.getByText('Das Passwort funktioniert weiterhin.')).toBeVisible();
  expect(state.changes).toEqual(['PATCH', 'DELETE']);
});

test('login explains a removed passkey and stays quiet when cancelled', async ({ page, baseURL }) => {
  const origin = useLocalhost(baseURL);
  const state = newState(origin, { loginError: 'PASSKEY_UNKNOWN' });
  await mockApi(page, state);
  const { session, authenticatorId } = await addAuthenticator(page);
  await openAccountView(page, origin);
  await page.getByRole('button', { name: 'Passkey hinzufügen' }).click();
  await page.getByLabel('Aktuelles Passwort').fill('richtig');
  await page.getByRole('button', { name: 'Passkey erstellen' }).click();
  await expect(page.getByRole('list', { name: 'Angelegte Passkeys' })).toBeVisible();

  await page.goto(`${origin}/login`);
  const button = page.getByRole('button', { name: 'Mit Passkey anmelden' });
  await button.click();
  await expect(page.getByRole('alert')).toContainText('Passkey nicht bekannt');

  await session.send('WebAuthn.setUserVerified', { authenticatorId, isUserVerified: false });
  state.login = null;
  await button.click();
  await expect(page.getByRole('alert')).toHaveCount(0);
  await expect(button).toBeEnabled({ timeout: 8000 });
  expect(state.login).toBeNull();
  await expect(page.getByRole('alert')).toHaveCount(0);
});

test('passkeys are not offered where they cannot work', async ({ page, baseURL }) => {
  const origin = useLocalhost(baseURL);
  const state = newState('https://papermind.fritz.box');
  await mockApi(page, state);
  await page.goto(`${origin}/login`);
  await expect(page.getByRole('button', { name: 'Anmelden', exact: true })).toBeVisible();
  await page.waitForLoadState('networkidle');
  await expect(page.getByRole('button', { name: 'Mit Passkey anmelden' })).toHaveCount(0);

  await openAccountView(page, origin);
  await expect(page.getByRole('link', { name: 'papermind.fritz.box öffnen' })).toHaveAttribute('href', 'https://papermind.fritz.box');
  await expect(page.getByRole('button', { name: 'Passkey hinzufügen' })).toHaveCount(0);
});
