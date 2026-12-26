<template>
  <div class="passkeys">
    <div v-if="loading" class="passkeys__state">
      <v-progress-circular indeterminate size="20" width="2" />
      <span>Passkeys werden geladen …</span>
    </div>

    <div v-else-if="error" class="passkeys__state passkeys__state--error" role="alert">{{ error }}</div>

    <template v-else>
      <ul v-if="passkeys.length" class="passkeys__list" aria-label="Angelegte Passkeys">
        <li v-for="passkey in passkeys" :key="passkey.id" class="passkeys__row">
          <v-icon size="22" class="passkeys__icon">mdi-fingerprint</v-icon>
          <form v-if="editingId === passkey.id" class="passkeys__rename" @submit.prevent="saveName(passkey)">
            <v-text-field
              v-model="editName"
              label="Name"
              variant="outlined"
              density="compact"
              rounded="lg"
              maxlength="80"
              autofocus
              hide-details
              @keydown.esc.stop.prevent="editingId = null"
            />
            <v-btn
              type="submit"
              variant="text"
              color="primary"
              size="small"
              class="passkeys__btn"
              :loading="savingName"
              :disabled="!editName.trim()"
            >
              Speichern
            </v-btn>
          </form>
          <template v-else>
            <div class="passkeys__info">
              <div class="passkeys__name">{{ passkey.name }}</div>
              <div class="passkeys__sub">{{ usage(passkey) }}</div>
            </div>
            <v-btn
              icon="mdi-pencil-outline"
              variant="text"
              size="small"
              :aria-label="`${passkey.name} umbenennen`"
              @click="startRename(passkey)"
            />
            <v-btn
              icon="mdi-trash-can-outline"
              variant="text"
              size="small"
              :aria-label="`${passkey.name} entfernen`"
              @click="askRemove(passkey)"
            />
          </template>
        </li>
      </ul>

      <p v-if="availability === 'off'" class="passkeys__hint">
        Passkeys sind auf diesem Server nicht eingerichtet.
      </p>
      <p v-else-if="availability === 'address'" class="passkeys__hint">
        Passkeys funktionieren nur unter einer festen Adresse.
        <a :href="config.origin">{{ config.origin.replace(/^https?:\/\//, '') }} öffnen</a>
      </p>
      <p v-else-if="availability === 'browser'" class="passkeys__hint">
        Dieser Browser unterstützt keine Passkeys.
      </p>

      <template v-else>
        <p v-if="!passkeys.length && !adding" class="passkeys__hint">
          Melde dich mit Face ID oder Touch ID an, statt dein Passwort einzugeben.
          Das Passwort funktioniert weiterhin.
        </p>

        <form v-if="adding" class="passkeys__form" @submit.prevent="add">
          <v-text-field
            v-model="password"
            label="Aktuelles Passwort"
            type="password"
            variant="outlined"
            color="primary"
            density="compact"
            rounded="lg"
            autocomplete="current-password"
            autofocus
            hide-details="auto"
            :error-messages="passwordError"
            @update:model-value="passwordError = ''"
          />
          <v-text-field
            v-model="name"
            label="Name des Passkeys"
            variant="outlined"
            color="primary"
            density="compact"
            rounded="lg"
            maxlength="80"
            hide-details="auto"
          />
          <div class="passkeys__actions">
            <v-btn variant="text" class="passkeys__btn" :disabled="saving" @click="adding = false">Abbrechen</v-btn>
            <v-btn
              type="submit"
              variant="flat"
              color="primary"
              class="passkeys__btn"
              :loading="saving"
              :disabled="!password || !name.trim()"
            >
              Passkey erstellen
            </v-btn>
          </div>
        </form>
        <div v-else class="passkeys__actions">
          <v-btn
            variant="tonal"
            color="primary"
            size="small"
            prepend-icon="mdi-plus"
            class="passkeys__btn"
            @click="startAdd"
          >
            Passkey hinzufügen
          </v-btn>
        </div>
      </template>
    </template>

    <DestructiveDialog
      v-model="removeOpen"
      max-width="460"
      title="Passkey entfernen?"
      :header-subtitle="removeTarget?.name || ''"
      primary-text="Entfernen"
      secondary-text="Zurück"
      :loading="removing"
      @primary="confirmRemove"
    >
      <p class="passkeys__copy">
        Die Anmeldung damit ist dann nicht mehr möglich. Auf deinem Gerät bleibt der Eintrag bestehen,
        bis du ihn dort in der Passwort-Verwaltung löschst.
      </p>
    </DestructiveDialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue';

import DestructiveDialog from '../DestructiveDialog.vue';
import {
  fetchPasskeyConfig,
  finishPasskeyRegistration,
  listPasskeys,
  removePasskey,
  renamePasskey,
  startPasskeyRegistration,
} from '../../api/passkeys.js';
import { notifyError, useNotifications } from '../../stores/notifications';
import { formatDateTime } from '../../utils/dates';
import { deviceInfo } from '../../utils/deviceInfo.js';
import { createPasskey, isPasskeyCancelled, isPasskeyDuplicate, passkeyAvailability } from '../../utils/passkeys.js';

const { notify } = useNotifications();

const config = ref(null);
const passkeys = ref([]);
const loading = ref(true);
const error = ref('');
const availability = computed(() => passkeyAvailability(config.value));

const adding = ref(false);
const saving = ref(false);
const password = ref('');
const passwordError = ref('');
const name = ref('');

const editingId = ref(null);
const editName = ref('');
const savingName = ref(false);

const removeOpen = ref(false);
const removeTarget = ref(null);
const removing = ref(false);

function usage(passkey) {
  return passkey.last_used_at
    ? `zuletzt benutzt ${formatDateTime(passkey.last_used_at)}`
    : `angelegt ${formatDateTime(passkey.created_at)}, noch nicht benutzt`;
}

async function load() {
  try {
    [config.value, passkeys.value] = await Promise.all([fetchPasskeyConfig(), listPasskeys()]);
  } catch {
    error.value = 'Passkeys konnten nicht geladen werden.';
  } finally {
    loading.value = false;
  }
}

function startAdd() {
  password.value = '';
  passwordError.value = '';
  name.value = deviceInfo(navigator.userAgent).label;
  adding.value = true;
}

async function add() {
  if (saving.value || !password.value || !name.value.trim()) return;
  saving.value = true;
  try {
    let started;
    try {
      started = await startPasskeyRegistration(password.value);
    } catch (err) {
      if (err?.status !== 400) throw err;
      passwordError.value = 'Das Passwort ist falsch.';
      return;
    }
    const credential = await createPasskey(started.public_key);
    passkeys.value.push(await finishPasskeyRegistration(started.challenge_id, credential, name.value.trim()));
    password.value = '';
    adding.value = false;
    notify({ type: 'success', message: 'Passkey hinzugefügt.' });
  } catch (err) {
    // Abbrechen lässt das Formular einfach offen.
    if (isPasskeyCancelled(err)) return;
    if (isPasskeyDuplicate(err)) {
      notify({ type: 'info', message: 'Auf diesem Gerät gibt es bereits einen Passkey für dein Konto.' });
      adding.value = false;
      return;
    }
    notifyError(err, 'Der Passkey konnte nicht hinzugefügt werden.');
  } finally {
    saving.value = false;
  }
}

function startRename(passkey) {
  editingId.value = passkey.id;
  editName.value = passkey.name;
}

async function saveName(passkey) {
  const next = editName.value.trim();
  if (!next || savingName.value) return;
  if (next === passkey.name) {
    editingId.value = null;
    return;
  }
  savingName.value = true;
  try {
    Object.assign(passkey, await renamePasskey(passkey.id, next));
    editingId.value = null;
  } catch (err) {
    notifyError(err, 'Der Name konnte nicht gespeichert werden.');
  } finally {
    savingName.value = false;
  }
}

function askRemove(passkey) {
  removeTarget.value = passkey;
  removeOpen.value = true;
}

async function confirmRemove() {
  removing.value = true;
  try {
    await removePasskey(removeTarget.value.id);
    passkeys.value = passkeys.value.filter((passkey) => passkey.id !== removeTarget.value.id);
    removeOpen.value = false;
    notify({ type: 'success', message: 'Passkey entfernt.' });
  } catch (err) {
    notifyError(err, 'Der Passkey konnte nicht entfernt werden.');
  } finally {
    removing.value = false;
  }
}

onMounted(load);
</script>

<style scoped>
.passkeys {
  max-width: 460px;
  margin-inline: 0;
}
.passkeys__state {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 6px 0;
  font-size: 0.85rem;
  color: rgba(var(--v-theme-on-surface), 0.6);
}
.passkeys__state--error {
  color: rgb(var(--v-theme-error));
}
.passkeys__list {
  margin: 0 0 12px;
  padding: 0;
  list-style: none;
}
.passkeys__row {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 52px;
  padding: 6px 0;
}
.passkeys__row + .passkeys__row {
  border-top: 1px solid rgba(var(--v-theme-on-surface), 0.08);
}
.passkeys__icon {
  flex: 0 0 auto;
  color: rgb(var(--v-theme-primary));
}
.passkeys__info {
  flex: 1 1 auto;
  min-width: 0;
}
.passkeys__name {
  overflow: hidden;
  font-size: 0.86rem;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.passkeys__sub {
  font-size: 0.74rem;
  color: rgba(var(--v-theme-on-surface), 0.6);
}
.passkeys__rename {
  display: flex;
  flex: 1 1 auto;
  align-items: center;
  gap: 8px;
}
.passkeys__hint,
.passkeys__copy {
  margin: 0 0 12px;
  font-size: 0.85rem;
  line-height: 1.45;
  color: rgba(var(--v-theme-on-surface), 0.68);
}
.passkeys__hint a {
  color: rgb(var(--v-theme-primary));
}
.passkeys__form {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.passkeys__actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
.passkeys__btn {
  font-weight: 600;
  letter-spacing: normal;
  text-transform: none;
  border-radius: 10px;
}
</style>
