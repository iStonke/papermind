<template>
  <div class="type-area-settings">
    <div v-if="store.areaLoadError" role="alert" class="type-area-settings__error">
      {{ store.areaLoadError }}
      <v-btn variant="text" @click="store.fetchAreas()">Erneut laden</v-btn>
    </div>
    <ul v-else class="type-area-settings__list" aria-label="Bereiche verwalten">
      <li v-for="area in store.areas" :key="area.key" class="type-area-settings__row">
        <v-icon size="20" aria-hidden="true">mdi-folder-outline</v-icon>
        <div class="type-area-settings__name">
          <span>{{ area.name }}</span>
          <small>{{ usage(area.key) === 1 ? '1 Dokumenttyp' : `${usage(area.key)} Dokumenttypen` }}</small>
        </div>
        <v-btn icon="mdi-pencil-outline" variant="text" size="small" :aria-label="`${area.name} umbenennen`" :disabled="busy || store.isLoading" @click="openName(area)" />
        <v-btn icon="mdi-trash-can-outline" variant="text" size="small" :aria-label="`${area.name} löschen`" :disabled="busy || store.isLoading || store.areas.length < 2" :title="store.areas.length < 2 ? 'Mindestens ein Bereich muss erhalten bleiben.' : 'Bereich löschen'" @click="openDelete(area)" />
      </li>
      <li class="type-area-settings__add-row">
        <button class="type-area-settings__add" type="button" :disabled="busy || store.isLoading" @click="openName()">
          <v-icon size="20" aria-hidden="true">mdi-plus</v-icon>
          <span>Bereich hinzufügen</span>
        </button>
      </li>
    </ul>
    <p v-if="store.areas.length === 1" class="type-area-settings__caption">Mindestens ein Bereich muss erhalten bleiben.</p>
  </div>
  <BaseDialog v-model="nameOpen" :title="editingKey ? 'Bereich umbenennen' : 'Bereich hinzufügen'" :primary-text="editingKey ? 'Speichern' : 'Hinzufügen'" :loading="busy" :persistent="busy" max-width="440" @primary="saveName">
    <v-text-field v-model="name" label="Bereichsname" maxlength="60" variant="outlined" density="comfortable" :readonly="busy" hide-details autofocus @keydown.enter.prevent="saveName" />
    <p v-if="error" class="type-area-settings__error" role="alert">{{ error }}</p>
  </BaseDialog>
  <BaseDialog v-model="deleteOpen" title="Bereich löschen?" :header-subtitle="target ? `Der Bereich „${target.name}“ wird gelöscht.` : ''" primary-text="Bereich löschen" variant="destructive" :loading="busy" :persistent="busy" :primary-disabled="usedTarget > 0 && !replacement" max-width="480" @primary="confirmDelete">
    <template v-if="usedTarget">
      <p class="type-area-settings__delete-hint">Wähle einen Zielbereich für {{ usedTarget }} {{ usedTarget === 1 ? 'Dokumenttyp' : 'Dokumenttypen' }}.</p>
      <v-select v-model="replacement" :items="replacementOptions" item-title="label" item-value="value" label="Dokumenttypen verschieben nach" variant="outlined" density="comfortable" :disabled="busy" hide-details />
    </template>
    <p v-if="error" class="type-area-settings__error" role="alert">{{ error }}</p>
  </BaseDialog>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue';
import BaseDialog from './BaseDialog.vue';
import { useCategoryStore } from '../stores/categories.js';
import { mapApiError } from '../stores/notifications.js';

const store = useCategoryStore();
const nameOpen = ref(false);
const deleteOpen = ref(false);
const editingKey = ref(null);
const name = ref('');
const error = ref('');
const busy = ref(false);
const target = ref(null);
const replacement = ref(null);
const usage = key => store.categories.filter(type => (type.area || store.defaultAreaKey) === key).length;
const usedTarget = computed(() => target.value ? usage(target.value.key) : 0);
const replacementOptions = computed(() => store.areaOptions.filter(area => area.value !== target.value?.key));
onMounted(() => store.fetchCategories());

function openName(area = null) {
  editingKey.value = area?.key ?? null;
  name.value = area?.name ?? '';
  error.value = '';
  nameOpen.value = true;
}

async function saveName() {
  if (busy.value) return;
  const value = name.value.replace(/\s+/g, ' ').trim();
  error.value = value.length < 2 ? 'Der Bereich muss mindestens 2 Zeichen enthalten.'
    : value.toLocaleLowerCase('de-DE') === 'ohne bereich' ? 'Bitte einen eigenen Bereichsnamen verwenden.'
      : store.areas.some(area => area.key !== editingKey.value && area.name.toLocaleLowerCase('de-DE') === value.toLocaleLowerCase('de-DE')) ? 'Ein Bereich mit diesem Namen existiert bereits.' : '';
  if (error.value) return;
  busy.value = true;
  try {
    if (editingKey.value) await store.renameArea(editingKey.value, value);
    else await store.addArea(value);
    nameOpen.value = false;
  } catch (cause) { error.value = mapApiError(cause, 'Bereich konnte nicht gespeichert werden.'); }
  finally { busy.value = false; }
}

function openDelete(area) {
  target.value = area;
  replacement.value = null;
  error.value = '';
  deleteOpen.value = true;
}

async function confirmDelete() {
  if (busy.value || !target.value || (usedTarget.value && !replacement.value)) return;
  busy.value = true;
  try {
    await store.deleteArea(target.value.key, replacement.value);
    deleteOpen.value = false;
  } catch (cause) {
    error.value = mapApiError(cause, 'Bereich konnte nicht gelöscht werden.');
    await store.fetchCategories();
  }
  finally { busy.value = false; }
}
</script>

<style scoped>
.type-area-settings { display: grid; gap: 18px; min-width: 0; }
.type-area-settings__add {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  min-height: 52px;
  padding: 14px;
  border: 0;
  background: transparent;
  color: var(--pm-accent-text);
  font: inherit;
  font-size: 0.9rem;
  text-align: start;
  cursor: pointer;
}
.type-area-settings__add:hover:not(:disabled) { background: color-mix(in srgb, var(--pm-accent) 6%, transparent); }
.type-area-settings__add:focus-visible { outline: 2px solid var(--pm-accent); outline-offset: -3px; }
.type-area-settings__add:disabled { opacity: 0.5; cursor: default; }
.type-area-settings__list { padding: 0; margin: 0; list-style: none; border: 1px solid var(--pm-divider); border-radius: 12px; overflow: hidden; }
.type-area-settings__row { display: flex; align-items: center; gap: 10px; padding: 12px 14px; }
.type-area-settings__row + li { border-top: 1px solid var(--pm-divider); }
.type-area-settings__row > .v-icon { color: var(--pm-accent-text); }
.type-area-settings__name { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.type-area-settings__name span { display: block; color: var(--pm-text); font-size: 0.9rem; }
.type-area-settings__name small { display: block; margin-top: 2px; color: var(--pm-muted); font-size: 0.76rem; }
.type-area-settings__error { margin-top: 12px; color: rgb(var(--v-theme-error)); font-size: 0.85rem; }
.type-area-settings__caption { margin: 0; color: var(--pm-muted); font-size: 0.8rem; }
.type-area-settings__delete-hint { margin: 0 0 14px; }
</style>
