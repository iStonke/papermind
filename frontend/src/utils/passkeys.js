/**
 * Brücke zwischen der JSON-API und WebAuthn im Browser.
 *
 * Der Server überträgt Binärwerte als base64url, der Browser erwartet und
 * liefert ArrayBuffer. Die gleichnamigen Browser-Helfer (parse…FromJSON/toJSON)
 * fehlen älteren Safari-Versionen, daher die kurze eigene Umwandlung.
 */

export function fromBase64Url(value) {
  const base64 = String(value).replace(/-/g, '+').replace(/_/g, '/');
  const binary = atob(base64 + '='.repeat((4 - (base64.length % 4)) % 4));
  return Uint8Array.from(binary, (char) => char.charCodeAt(0));
}

export function toBase64Url(buffer) {
  let binary = '';
  for (const byte of new Uint8Array(buffer)) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

const decodeIds = (list) => (list || []).map((entry) => ({ ...entry, id: fromBase64Url(entry.id) }));

export function decodeCreationOptions(options) {
  return {
    ...options,
    challenge: fromBase64Url(options.challenge),
    user: { ...options.user, id: fromBase64Url(options.user.id) },
    excludeCredentials: decodeIds(options.excludeCredentials),
  };
}

export function decodeRequestOptions(options) {
  return {
    ...options,
    challenge: fromBase64Url(options.challenge),
    allowCredentials: decodeIds(options.allowCredentials),
  };
}

const RESPONSE_FIELDS = ['clientDataJSON', 'attestationObject', 'authenticatorData', 'signature', 'userHandle'];

export function encodeCredential(credential) {
  const response = {};
  for (const field of RESPONSE_FIELDS) {
    if (credential.response[field]) response[field] = toBase64Url(credential.response[field]);
  }
  return {
    id: credential.id,
    rawId: toBase64Url(credential.rawId),
    type: credential.type,
    response,
    clientExtensionResults: {},
  };
}

/**
 * Lassen sich Passkeys hier benutzen?
 * 'ready' · 'off' (Server ohne Adresse) · 'address' (andere Adresse nötig) ·
 * 'browser' (Browser kann es nicht).
 */
export function passkeyAvailability(config, { origin, supported } = {}) {
  if (!config?.origin) return 'off';
  if (config.origin !== (origin ?? window.location.origin)) return 'address';
  return (supported ?? typeof window.PublicKeyCredential === 'function') ? 'ready' : 'browser';
}

export async function createPasskey(options) {
  return encodeCredential(await navigator.credentials.create({ publicKey: decodeCreationOptions(options) }));
}

export async function requestPasskey(options) {
  return encodeCredential(await navigator.credentials.get({ publicKey: decodeRequestOptions(options) }));
}

/** Abgebrochen oder abgelaufen: Der Browser unterscheidet das bewusst nicht. */
export const isPasskeyCancelled = (error) => ['NotAllowedError', 'AbortError'].includes(error?.name);

/** Dieses Gerät hat bereits einen Passkey für das Konto. */
export const isPasskeyDuplicate = (error) => error?.name === 'InvalidStateError';
