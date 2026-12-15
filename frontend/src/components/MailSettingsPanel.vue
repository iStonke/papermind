<template>
  <div>
    <SettingsInfoCard icon="mdi-email-outline" title="Mail-Inbox"
      subtitle="PDF-Anhänge aus deinem iCloud-Postfach einschließlich Unterordnern im Import auswählen.">
      <template v-if="ready" #actions>
        <v-chip size="small" :color="saved ? 'success' : undefined">
          {{ saved ? 'Eingerichtet' : 'Nicht eingerichtet' }}
        </v-chip>
      </template>
    </SettingsInfoCard>
    <v-progress-linear v-if="!ready && busy" indeterminate aria-label="Konfiguration laden" />
    <form v-if="ready" class="mail-form" @submit.prevent="save">
      <v-text-field v-model.trim="login" label="iCloud-Adresse oder Benutzername"
        variant="outlined" density="comfortable" autocomplete="off" autocapitalize="none"
        :spellcheck="false" :disabled="busy || managed" maxlength="254" hide-details />
      <p v-if="managed">Diese Verbindung wird auf dem Server verwaltet.</p>
      <template v-else>
        <!-- A stored password is never sent back: the dots are only a placeholder. -->
        <v-text-field v-model="password" type="password" label="App-spezifisches Passwort"
          variant="outlined" density="comfortable" autocomplete="new-password" maxlength="128"
          :class="{ 'is-stored': stored }" :placeholder="stored ? '••••••••••••••••' : undefined"
          :persistent-placeholder="stored" :title="stored ? 'Gespeichert. Zum Ändern ein neues App-Passwort eingeben.' : undefined"
          :disabled="busy" hide-details />
        <p>Erstelle für PaperMind ein eigenes Passwort in deinem
          <a href="https://account.apple.com/" target="_blank" rel="noopener noreferrer">Apple Account</a>
          unter „Anmeldung und Sicherheit“. Deine Mails bleiben unverändert.</p>
        <div class="mail-actions">
          <v-btn v-if="saved || reset" variant="text" color="error" :disabled="busy"
            @click="confirm = true">Verbindung trennen</v-btn>
          <v-spacer />
          <v-btn type="submit" color="primary" variant="flat" :loading="busy"
            :disabled="busy || !login || !password.trim() || confirm">Prüfen und speichern</v-btn>
        </div>
        <div v-if="confirm" class="mail-actions">
          <span>Zugangsdaten aus PaperMind entfernen?</span>
          <v-btn variant="text" :disabled="busy" @click="confirm = false">Abbrechen</v-btn>
          <v-btn color="error" variant="tonal" :disabled="busy" @click="disconnect">Entfernen</v-btn>
        </div>
      </template>
    </form>
    <v-alert v-if="message" class="mt-4" variant="tonal" density="compact"
      :type="failed ? 'warning' : 'success'" role="status">{{ message }}</v-alert>
    <v-btn v-if="!ready && !busy" variant="text" @click="load">Erneut versuchen</v-btn>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue';
import { apiFetch } from '../api/client.js';
import SettingsInfoCard from './SettingsInfoCard.vue';

const login = ref('');
const password = ref('');
const saved = ref(false);
const reset = ref(false);
const managed = ref(false);
const ready = ref(false);
const busy = ref(false);
const confirm = ref(false);
const message = ref('');
const failed = ref(false);
const controller = new AbortController();
const stored = computed(() => saved.value && !reset.value);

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
    message.value = error.status === 422 && error.code === 'VALIDATION_ERROR' ? 'Prüfe deinen Benutzernamen und das App-Passwort.'
      : error.message || 'Die Mail-Konfiguration ist nicht erreichbar.';
  } finally {
    busy.value = false;
  }
}
function load() {
  return run('GET', data => {
    login.value = data.login;
    saved.value = Boolean(data.login);
    managed.value = data.managed;
    reset.value = data.reset;
    ready.value = true;
    if (reset.value) {
      failed.value = true;
      message.value = 'Die gespeicherte Verbindung muss neu eingerichtet werden.';
    }
  });
}
function save() {
  if (managed.value || confirm.value || !login.value || !password.value.trim()) return;
  return run('PUT', () => {
    password.value = '';
    saved.value = true;
    reset.value = false;
    message.value = 'Verbindung geprüft und gespeichert.';
  }, JSON.stringify({ login: login.value, password: password.value }));
}
function disconnect() {
  return run('DELETE', () => {
    login.value = password.value = '';
    saved.value = reset.value = confirm.value = false;
    message.value = 'Zugangsdaten aus PaperMind entfernt.';
  });
}
onMounted(load);
onBeforeUnmount(() => {
  controller.abort();
  password.value = '';
});
</script>

<style scoped>
.mail-form { display: grid; gap: 16px; max-width: 560px; margin-top: 24px; }
.mail-form p { font-size: .875rem; line-height: 1.55; color: rgba(var(--v-theme-on-surface), .75); }
.mail-form a { color: rgb(var(--v-theme-primary)); }
/* Stored password: the dots read like a filled field until the user focuses it to replace it. */
.is-stored :deep(input::placeholder) { color: rgb(var(--v-theme-on-surface)); opacity: 1; letter-spacing: .12em; }
.is-stored:focus-within :deep(input::placeholder) { opacity: .38; }
.mail-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
</style>
