<template>
  <!-- Dokumenttyp erstellen -->
  <BaseDialog
    v-model="isCreateOpen"
    max-width="420"
    title="Dokumenttyp erstellen"
    header-subtitle="Neuen Dokumenttyp für die Organisation anlegen."
    primary-text="Erstellen"
    secondary-text="Abbrechen"
    :loading="isCategoryMutationRunning"
    :persistent="isCategoryMutationRunning"
    @primary="submitCreate"
    @close="closeCreate"
  >
    <v-text-field
      v-model="createName"
      label="Name"
      :maxlength="VOCAB_NAME_MAX_LENGTH"
      :readonly="isCategoryMutationRunning"
      density="comfortable"
      variant="outlined"
      hide-details
      @keydown="handleCreateShortcut"
    />
  </BaseDialog>

</template>

<script setup>
import { ref } from 'vue';
import { storeToRefs } from 'pinia';
import BaseDialog from './BaseDialog.vue';
import { useCategoryStore } from '../stores/categories';
import { logDevError, useNotifications } from '../stores/notifications';
import { SHORTCUT_ACTIONS, handleShortcut } from '../keyboard/shortcuts';

const VOCAB_NAME_MAX_LENGTH = 30;

// ── Store ────────────────────────────────────────────────────────────────────

const categoryStore = useCategoryStore();
const { isCategoryMutationRunning } = storeToRefs(categoryStore);
const { notify } = useNotifications();

// ── Emits ────────────────────────────────────────────────────────────────────

const emit = defineEmits(['category-mutated']);

// ── Hilfsfunktionen ──────────────────────────────────────────────────────────

function normalizeCategoryInput(value) {
  return String(value || '').replace(/\s+/g, ' ').trim();
}

// ── Create ───────────────────────────────────────────────────────────────────

const isCreateOpen = ref(false);
const createName = ref('');

function openCreate(name = '') {
  createName.value = name;
  isCreateOpen.value = true;
}

function closeCreate() {
  isCreateOpen.value = false;
  createName.value = '';
}

async function submitCreate() {
  if (isCategoryMutationRunning.value) return;
  const normalized = normalizeCategoryInput(createName.value);
  if (!normalized) {
    notify({ type: 'warning', message: 'Dokumenttyp-Name darf nicht leer sein.' });
    return;
  }
  try {
    const result = await categoryStore.createCategoryByName(normalized);
    if (!result.ok) {
      return;
    }
    closeCreate();
    emit('category-mutated', { action: 'created', id: result.id });
  } catch (error) {
    logDevError(error, 'store-notified');
  }
}

function handleCreateShortcut(event) {
  handleShortcut(event, SHORTCUT_ACTIONS.PRIMARY, submitCreate, { ignoreEditable: false });
}

// ── Public API ───────────────────────────────────────────────────────────────

defineExpose({ openCreate });
</script>
