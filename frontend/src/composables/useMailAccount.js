import { readonly, ref } from 'vue';
import { apiFetch } from '../api/client.js';

// Whether a mail account was stored successfully (or is managed on the server).
// null = not known yet. Import entry points only offer the Mail-Inbox when true.
const configured = ref(null);
let pending = null;

export function mailAccountState(data) {
  return Boolean(data?.managed || (data?.login && !data?.reset));
}

export function setMailAccountConfigured(value) {
  configured.value = Boolean(value);
}

// Reads only the stored settings (no IMAP login), so it is cheap enough for every dialog opening.
export function refreshMailAccount() {
  pending ??= apiFetch('/api/import/mail/settings', { timeoutMs: 15000 })
    .then(data => { configured.value = mailAccountState(data); })
    .catch(() => { /* Keep the last known state: a failed check must not flicker the entry. */ })
    .finally(() => { pending = null; });
  return pending;
}

export function useMailAccount() {
  return readonly(configured);
}
