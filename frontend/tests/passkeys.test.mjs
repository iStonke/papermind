import assert from 'node:assert/strict';
import test from 'node:test';

import {
  decodeCreationOptions,
  decodeRequestOptions,
  encodeCredential,
  fromBase64Url,
  isPasskeyCancelled,
  isPasskeyDuplicate,
  passkeyAvailability,
  toBase64Url,
} from '../src/utils/passkeys.js';
import { deviceInfo } from '../src/utils/deviceInfo.js';

test('base64url survives a round trip for every length and byte', () => {
  for (const length of [0, 1, 2, 3, 4, 32, 256]) {
    const bytes = Uint8Array.from({ length }, (_, index) => 255 - index);
    const encoded = toBase64Url(bytes.buffer);
    assert.doesNotMatch(encoded, /[+/=]/);
    assert.deepEqual(fromBase64Url(encoded), bytes);
  }
});

test('server options become the binary values WebAuthn expects', () => {
  const creation = decodeCreationOptions({
    challenge: 'AQID', rp: { id: 'papermind.fritz.box' }, user: { id: 'BAU', name: 'a' },
    excludeCredentials: [{ id: 'Bg', type: 'public-key' }],
  });
  assert.deepEqual(creation.challenge, Uint8Array.of(1, 2, 3));
  assert.deepEqual(creation.user, { id: Uint8Array.of(4, 5), name: 'a' });
  assert.deepEqual(creation.excludeCredentials, [{ id: Uint8Array.of(6), type: 'public-key' }]);
  assert.equal(creation.rp.id, 'papermind.fritz.box');
  assert.deepEqual(decodeRequestOptions({ challenge: 'AQID' }).allowCredentials, []);
});

test('credentials are sent as JSON and leave out empty fields', () => {
  const encoded = encodeCredential({
    id: 'AQI', rawId: Uint8Array.of(1, 2).buffer, type: 'public-key',
    response: { clientDataJSON: Uint8Array.of(3).buffer, signature: Uint8Array.of(4).buffer, userHandle: null },
  });
  assert.deepEqual(encoded, {
    id: 'AQI', rawId: 'AQI', type: 'public-key', clientExtensionResults: {},
    response: { clientDataJSON: 'Aw', signature: 'BA' },
  });
});

test('passkeys are only offered where they can work', () => {
  const config = { origin: 'https://papermind.fritz.box' };
  const here = { origin: 'https://papermind.fritz.box', supported: true };
  assert.equal(passkeyAvailability(config, here), 'ready');
  assert.equal(passkeyAvailability({ origin: null }, here), 'off');
  assert.equal(passkeyAvailability(null, here), 'off');
  assert.equal(passkeyAvailability(config, { ...here, origin: 'https://papermind.local' }), 'address');
  assert.equal(passkeyAvailability(config, { ...here, supported: false }), 'browser');
});

test('cancelling is told apart from an existing passkey and real errors', () => {
  assert.equal(isPasskeyCancelled({ name: 'NotAllowedError' }), true);
  assert.equal(isPasskeyCancelled(new Error('x')), false);
  assert.equal(isPasskeyDuplicate({ name: 'InvalidStateError' }), true);
});

test('device names stay readable', () => {
  const safari = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/27.0 Safari/605.1.15';
  assert.deepEqual(deviceInfo(safari), { label: 'Safari · macOS', icon: 'mdi-monitor' });
  assert.equal(deviceInfo('').label, 'Unbekannter Browser');
});
