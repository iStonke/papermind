import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';

const source = await readFile(new URL('../src/views/LoginView.vue', import.meta.url), 'utf8');

test('login errors use a compact, quiet presentation while remaining accessible', () => {
  assert.match(source, /class="login-alert" role="alert" aria-live="assertive"/);
  assert.match(source, /\.login-alert__title \{[^}]*color: var\(--pm-login-error\)/);
  assert.match(source, /\.login-alert__text \{[^}]*color: var\(--pm-muted\)/);
  assert.doesNotMatch(source, /<v-alert/);
});

test('login fields replace the browser autofill yellow and do not trigger iOS zoom', () => {
  assert.match(source, /input:-webkit-autofill \{[^}]*box-shadow: inset 0 0 0 100px var\(--pm-login-field\)/s);
  assert.match(source, /\.login__field input \{[^}]*font-size: 16px;/s);
});

test('password managers can tell signing in from registering', () => {
  assert.match(source, /autocomplete="username"/);
  assert.match(source, /isRegisterMode \? 'new-password' : 'current-password'/);
});
