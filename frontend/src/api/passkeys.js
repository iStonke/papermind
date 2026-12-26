import { apiDelete, apiFetch, apiGet, apiPatch, apiPost } from './client.js';

const LOGIN_TIMEOUT_MS = 10_000;
const loginOptions = { handleUnauthorized: false, timeoutMs: LOGIN_TIMEOUT_MS };

/** GET – öffentliche Auskunft: { origin, in_use }. */
export const fetchPasskeyConfig = () => apiFetch('/api/auth/passkeys/config', loginOptions);

/** POST – Anmeldung beginnen: { challenge_id, public_key }. */
export const startPasskeyLogin = () => apiPost('/api/auth/passkeys/login/options', {}, loginOptions);

/** POST – Anmeldung abschließen, liefert Token + Benutzer wie das Passwort-Login. */
export const finishPasskeyLogin = (challengeId, credential) =>
  apiPost('/api/auth/passkeys/login', { challenge_id: challengeId, credential }, loginOptions);

/** GET – eigene Passkeys. */
export const listPasskeys = () => apiGet('/api/auth/passkeys');

/** POST – neuen Passkey beginnen; das Passwort bestätigt die Person. */
export const startPasskeyRegistration = (password) =>
  apiPost('/api/auth/passkeys/register/options', { password });

/** POST – neuen Passkey speichern. */
export const finishPasskeyRegistration = (challengeId, credential, name) =>
  apiPost('/api/auth/passkeys', { challenge_id: challengeId, credential, name });

export const renamePasskey = (id, name) => apiPatch(`/api/auth/passkeys/${id}`, { name });

export const removePasskey = (id) => apiDelete(`/api/auth/passkeys/${id}`);
