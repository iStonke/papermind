<template>
  <div class="mail-settings">
    <SettingsInfoCard icon="mdi-email-outline" title="Mail-Inbox"
      subtitle="PDF-Anhänge aus deinem iCloud-Postfach direkt im Import auswählen." />

    <div v-if="!ready" class="mail-state" role="status">
      <template v-if="busy">
        <v-progress-circular indeterminate size="18" width="2" aria-label="Konfiguration laden" />
        <span>Verbindung wird geladen…</span>
      </template>
      <template v-else>
        <v-icon size="20">mdi-alert-circle-outline</v-icon>
        <span>{{ message || 'Die Mail-Konfiguration ist nicht erreichbar.' }}</span>
        <v-btn class="mail-btn" variant="text" size="small" @click="load">Erneut versuchen</v-btn>
      </template>
    </div>

    <template v-else>
      <section class="mail-section" :aria-label="connected ? 'Verbindung' : 'Einrichten'">
        <div class="mail-section__title">{{ connected ? 'Verbindung' : 'Einrichten' }}</div>
        <form class="mail-card" @submit.prevent="save">
          <!-- Eingerichtet (oder serverseitig verwaltet): Konto-Zeile, darunter immer die Zugangsdaten. -->
          <div v-if="connected" class="mail-account">
            <span class="mail-account__icon">
              <v-icon size="22">mdi-email-outline</v-icon>
              <span class="mail-account__lamp" aria-hidden="true" />
            </span>
            <span class="mail-account__body">
              <span class="mail-account__name">{{ savedLogin || 'iCloud-Postfach' }}</span>
              <span class="mail-account__meta">{{ accountMeta }}</span>
            </span>
            <div v-if="!managed && !confirm" class="mail-account__actions">
              <v-btn icon="mdi-link-off" variant="text" size="small" :disabled="busy"
                aria-label="Verbindung trennen" title="Verbindung trennen" @click="confirm = true" />
            </div>
          </div>

          <ol v-if="!connected" class="mail-steps">
            <li>
              <span class="mail-steps__title">App-Passwort erstellen</span>
              <span class="mail-steps__text">
                Im <a href="https://account.apple.com/" target="_blank" rel="noopener noreferrer">Apple Account</a>
                unter „Anmeldung und Sicherheit“ → „App-spezifische Passwörter“.
              </span>
            </li>
            <li>
              <span class="mail-steps__title">Zugangsdaten eingeben</span>
              <span class="mail-steps__text">PaperMind prüft die Verbindung vor dem Speichern.</span>
            </li>
          </ol>

          <template v-if="showForm">
            <div class="mail-fields" :class="{ 'is-edit': connected }">
              <v-text-field v-model.trim="login" label="iCloud-Adresse" variant="outlined"
                density="comfortable" autocomplete="off" autocapitalize="none" :spellcheck="false"
                :disabled="busy" maxlength="254" hide-details />
              <v-text-field v-model="password" type="password" label="App-spezifisches Passwort"
                variant="outlined" density="comfortable" autocomplete="new-password" maxlength="128"
                :class="{ 'is-stored': connected }" :placeholder="connected ? '••••••••••••••••' : 'xxxx-xxxx-xxxx-xxxx'"
                :persistent-placeholder="connected"
                :title="connected ? 'Gespeichert. Zum Ändern ein neues App-Passwort eingeben.' : undefined"
                :disabled="busy" hide-details />
              <p v-if="connected" class="mail-hint">
                Ein neues App-Passwort erstellst du im
                <a href="https://account.apple.com/" target="_blank" rel="noopener noreferrer">Apple Account</a>.
              </p>
            </div>
            <v-alert v-if="message && failed" class="mail-form-alert" variant="tonal" density="compact"
              type="warning" role="status">{{ message }}</v-alert>
            <div v-if="!confirm" class="mail-card__footer">
              <v-btn v-if="connected && dirty" class="mail-btn" variant="text" :disabled="busy" @click="revert">
                Abbrechen
              </v-btn>
              <v-btn v-else-if="reset" class="mail-btn" variant="text" color="error" :disabled="busy"
                @click="disconnect">Gespeicherte Daten entfernen</v-btn>
              <v-spacer />
              <v-btn type="submit" class="mail-btn" color="primary" variant="flat" :loading="busy"
                :disabled="busy || !login || !password.trim()">
                {{ connected ? 'Prüfen und speichern' : 'Verbinden' }}
              </v-btn>
            </div>
          </template>

          <div v-if="confirm" class="mail-card__footer mail-card__footer--danger" role="alertdialog"
            aria-label="Verbindung trennen">
            <span>Zugangsdaten aus PaperMind entfernen?</span>
            <div class="mail-card__buttons">
              <v-btn class="mail-btn" variant="text" size="small" :disabled="busy" @click="confirm = false">
                Abbrechen
              </v-btn>
              <v-btn class="mail-btn" color="error" variant="tonal" size="small" :loading="busy"
                @click="disconnect">Trennen</v-btn>
            </div>
          </div>
        </form>
        <p class="mail-note">
          PaperMind liest dein Postfach nur. Mails werden weder verschoben noch gelöscht.
        </p>
      </section>

      <v-alert v-if="message && failed && !showForm" class="mail-message" variant="tonal" density="compact"
        type="warning" role="status">{{ message }}</v-alert>
    </template>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue';
import { apiFetch } from '../api/client.js';
import SettingsInfoCard from './SettingsInfoCard.vue';
import { mailAccountState, setMailAccountConfigured } from '../composables/useMailAccount.js';

const login = ref('');
const password = ref('');
const savedLogin = ref('');
const saved = ref(false);
const reset = ref(false);
const managed = ref(false);
const ready = ref(false);
const busy = ref(false);
const confirm = ref(false);
const checkedNow = ref(false);
const message = ref('');
const failed = ref(false);
const controller = new AbortController();

const connected = computed(() => managed.value || (saved.value && !reset.value));
const showForm = computed(() => !managed.value);
const dirty = computed(() => login.value !== savedLogin.value || Boolean(password.value));
const accountMeta = computed(() => {
  if (managed.value) return 'iCloud · auf dem Server verwaltet';
  return checkedNow.value ? 'iCloud · Verbindung gerade geprüft' : 'iCloud · verbunden';
});

async function run(method, success, body) {
  if (busy.value) return;
  busy.value = true;
  message.value = '';
  failed.value = false;
  try {
    const data = await apiFetch('/api/import/mail/settings', {
      method, body, signal: controller.signal, timeoutMs: 45000,
    });
    success(data);
  } catch (error) {
    failed.value = true;
    message.value = error.status === 422 && error.code === 'VALIDATION_ERROR' ? 'Prüfe deine iCloud-Adresse und das App-Passwort.'
      : error.message || 'Die Mail-Konfiguration ist nicht erreichbar.';
  } finally {
    busy.value = false;
  }
}
function load() {
  return run('GET', data => {
    login.value = savedLogin.value = data.login || '';
    saved.value = Boolean(data.login);
    managed.value = Boolean(data.managed);
    reset.value = Boolean(data.reset);
    setMailAccountConfigured(mailAccountState(data));
    ready.value = true;
    if (reset.value) {
      failed.value = true;
      message.value = 'Die gespeicherte Verbindung muss neu eingerichtet werden.';
    }
  });
}
function revert() {
  login.value = savedLogin.value;
  password.value = '';
  message.value = '';
  failed.value = false;
}
function save() {
  if (managed.value || !login.value || !password.value.trim()) return;
  return run('PUT', () => {
    password.value = '';
    savedLogin.value = login.value;
    saved.value = true;
    reset.value = false;
    checkedNow.value = true;
    setMailAccountConfigured(true);
  }, JSON.stringify({ login: login.value, password: password.value }));
}
function disconnect() {
  return run('DELETE', () => {
    login.value = savedLogin.value = password.value = '';
    saved.value = reset.value = confirm.value = checkedNow.value = false;
    setMailAccountConfigured(false);
  });
}
onMounted(load);
onBeforeUnmount(() => {
  controller.abort();
  password.value = '';
});
</script>

<style scoped>
.mail-settings { max-width: 600px; }
.mail-section { display: grid; gap: 8px; margin-top: 20px; }
.mail-section__title {
  color: rgba(var(--v-theme-on-surface), 0.48);
  font-size: 0.7rem;
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}
.mail-card {
  overflow: hidden;
  border: 1px solid rgba(var(--v-theme-on-surface), 0.09);
  border-radius: 12px;
  background: rgba(var(--v-theme-surface), 0.56);
}
.mail-btn { text-transform: none; letter-spacing: 0; }

/* Konto-Zeile */
.mail-account { display: flex; align-items: center; gap: 12px; min-height: 66px; padding: 10px 12px; }
.mail-account__icon {
  position: relative;
  display: flex;
  flex: none;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 40px;
  border-radius: 10px;
  background: rgba(var(--v-theme-primary), 0.12);
  color: rgb(var(--v-theme-primary));
}
.mail-account__lamp {
  position: absolute;
  right: -2px;
  bottom: -2px;
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: rgb(var(--v-theme-success));
  box-shadow: 0 0 0 2px rgb(var(--v-theme-surface)), 0 0 6px rgba(var(--v-theme-success), 0.7);
}
.mail-account__body { display: flex; flex: 1; min-width: 0; flex-direction: column; gap: 2px; }
.mail-account__name { overflow: hidden; font-size: 0.9rem; font-weight: 620; text-overflow: ellipsis; white-space: nowrap; }
.mail-account__meta { color: rgba(var(--v-theme-on-surface), 0.55); font-size: 0.76rem; }
.mail-account__actions { display: flex; flex: none; align-items: center; gap: 4px; }

.mail-card__footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  border-top: 1px solid rgba(var(--v-theme-on-surface), 0.08);
  background: rgba(var(--v-theme-on-surface), 0.025);
}
.mail-card__footer--danger { font-size: 0.84rem; }
.mail-card__footer--danger > span { flex: 1 1 240px; }
.mail-card__buttons { display: flex; gap: 6px; margin-left: auto; }

/* Formular */
.mail-steps {
  display: grid;
  gap: 12px;
  margin: 0;
  padding: 16px 16px 4px;
  list-style: none;
  counter-reset: mail-step;
}
.mail-steps li {
  position: relative;
  display: grid;
  gap: 2px;
  padding-left: 34px;
  counter-increment: mail-step;
}
.mail-steps li::before {
  position: absolute;
  top: 0;
  left: 0;
  display: grid;
  place-items: center;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: rgba(var(--v-theme-primary), 0.14);
  color: rgb(var(--v-theme-primary));
  font-size: 0.72rem;
  font-weight: 700;
  content: counter(mail-step);
}
.mail-steps__title { font-size: 0.88rem; font-weight: 620; }
.mail-steps__text, .mail-hint, .mail-note {
  color: rgba(var(--v-theme-on-surface), 0.62);
  font-size: 0.8rem;
  line-height: 1.5;
}
.mail-fields { display: grid; gap: 12px; padding: 16px; }
.mail-steps + .mail-fields { padding-left: 50px; }
.mail-fields.is-edit { padding-top: 14px; border-top: 1px solid rgba(var(--v-theme-on-surface), 0.08); }
.mail-hint { margin: -2px 0 0; }
/* Gespeichertes Passwort: Die Punkte wirken wie ein gefülltes Feld, bis man es zum Ersetzen fokussiert. */
.is-stored :deep(input::placeholder) { color: rgb(var(--v-theme-on-surface)); opacity: 1; letter-spacing: .12em; }
.is-stored:focus-within :deep(input::placeholder) { opacity: .38; }
.mail-form-alert { margin: 0 16px 16px; }
.mail-note { margin: 2px 2px 0; }
.mail-settings a { color: rgb(var(--v-theme-primary)); }
.mail-message { margin-top: 16px; }

.mail-state {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 20px;
  color: rgba(var(--v-theme-on-surface), 0.7);
  font-size: 0.86rem;
}

@media (max-width: 560px) {
  .mail-steps + .mail-fields { padding-left: 16px; }
}
</style>
