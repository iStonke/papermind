<template>
  <BaseDialog
    v-model="dialogOpen"
    max-width="820"
    width="min(820px, calc(100vw - 96px))"
    scrollable
    :title="dialogTitle"
    :header-subtitle="dialogHeaderSubtitle"
    :description="dialogDescription"
    primary-text="Speichern"
    secondary-text="Abbrechen"
    :loading="loading"
    :primary-disabled="isSaveDisabled"
    @primary="submit"
    @close="handleClose"
  >
    <div class="sf-editor">
      <div class="sf-top-row">
        <v-text-field
          v-model="name"
          class="sf-top-row__name"
          label="Name"
          density="comfortable"
          variant="outlined"
          hide-details
        />

        <v-select
          v-model="matchOp"
          class="sf-top-row__match"
          label="Trefferlogik"
          density="comfortable"
          variant="outlined"
          hide-details
          :items="matchOptions"
          item-title="label"
          item-value="value"
        />
      </div>

      <section class="sf-rules">
        <div class="sf-rules__header">
          <span>Regeln</span>
        </div>

        <SmartRuleEditor
          v-model="rules"
          :tags="tags"
          :categories="categories"
          :correspondents="correspondents"
        >
          <template #footer>
            <span class="sf-count sf-count--rules">
              <v-progress-circular v-if="preview.loading" indeterminate size="12" width="2" class="sf-count__spinner" />
              Treffer: {{ previewDisplayTotal }}
            </span>
          </template>
        </SmartRuleEditor>
      </section>
    </div>

    <template #footer>
      <div class="sf-footer">
        <div class="sf-footer__actions">
          <v-btn variant="text" :disabled="loading" @click="cancel">Abbrechen</v-btn>
          <v-btn
            variant="tonal"
            color="primary"
            :loading="loading"
            :disabled="isSaveDisabled || loading"
            @click="submit"
          >
            Speichern
          </v-btn>
        </div>
      </div>
    </template>
  </BaseDialog>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import { authHeaders } from '../api/client.js';
import BaseDialog from './BaseDialog.vue';
import SmartRuleEditor from './SmartRuleEditor.vue';
import { MATCH_OPTIONS, buildQueryDefinition as buildRuleQuery, createRule, normalizeScalar, rulesFromQuery } from '../utils/smartRules.js';

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  loading: { type: Boolean, default: false },
  mode: { type: String, default: 'create' },
  folder: { type: Object, default: null },
  tags: { type: Array, default: () => [] },
  categories: { type: Array, default: () => [] },
  correspondents: { type: Array, default: () => [] },
  apiBaseUrl: { type: String, default: '' }
});

const emit = defineEmits(['update:modelValue', 'close', 'save']);

const dialogOpen = computed({
  get: () => props.modelValue,
  set: (value) => emit('update:modelValue', value)
});

const dialogTitle = computed(() => (props.mode === 'edit' ? 'Ordner bearbeiten' : 'Intelligenten Ordner erstellen'));
const dialogHeaderSubtitle = computed(() =>
  'Dieser Ordner aktualisiert sich automatisch anhand deiner Regeln.'
);
const dialogDescription = computed(() => '');

const matchOptions = MATCH_OPTIONS;

const name = ref('');
const matchOp = ref('AND');
const rules = ref([createRule()]);
const editorError = ref('');
const preview = ref({
  loading: false,
  total: null,
  error: ''
});

const normalizedNameValue = computed(() => normalizeScalar(name.value));
const hasName = computed(() => normalizedNameValue.value.length > 0);
const previewDisplayTotal = computed(() =>
  typeof preview.value.total === 'number' && Number.isFinite(preview.value.total) ? String(preview.value.total) : '0'
);

let previewTimer = null;

function parseResponseError(response, fallbackMessage) {
  return response
    .json()
    .then((payload) => payload?.error?.message || fallbackMessage)
    .catch(() => fallbackMessage);
}

function buildQueryDefinition() {
  return buildRuleQuery(matchOp.value, rules.value);
}

function buildSavePayload() {
  return {
    name: normalizedNameValue.value,
    query_json: buildQueryDefinition()
  };
}

const hasDefinedRules = computed(() => {
  try {
    buildQueryDefinition();
    return true;
  } catch {
    return false;
  }
});

const isSaveDisabled = computed(() => !hasName.value || !hasDefinedRules.value);

async function runPreview() {
  if (!props.modelValue) {
    return;
  }

  let queryJson;
  try {
    queryJson = buildQueryDefinition();
    editorError.value = '';
  } catch (error) {
    preview.value = {
      loading: false,
      total: null,
      error: String(error?.message || 'Regeln sind unvollständig.')
    };
    return;
  }

  preview.value = {
    ...preview.value,
    loading: true,
    error: ''
  };

  try {
    const response = await fetch(`${props.apiBaseUrl}/api/smart-folders/preview`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...authHeaders() },
      body: JSON.stringify({
        query_json: queryJson,
        count_only: true
      })
    });

    if (!response.ok) {
      throw new Error(await parseResponseError(response, 'Treffer konnten nicht berechnet werden.'));
    }

    const payload = await response.json();
    preview.value = {
      loading: false,
      total: Number(payload?.total || 0),
      error: ''
    };
  } catch (error) {
    preview.value = {
      loading: false,
      total: null,
      error: String(error?.message || 'Treffer konnten nicht berechnet werden.')
    };
  }
}

function schedulePreview() {
  if (previewTimer) {
    window.clearTimeout(previewTimer);
  }
  previewTimer = window.setTimeout(() => {
    previewTimer = null;
    void runPreview();
  }, 300);
}

function hydrateFromFolder(folder) {
  editorError.value = '';
  preview.value = {
    loading: false,
    total: null,
    error: ''
  };

  name.value = normalizeScalar(folder?.name || '');
  const hydrated = rulesFromQuery(folder?.query_json);
  matchOp.value = hydrated.matchOp;
  rules.value = hydrated.rules;
  schedulePreview();
}

function submit() {
  if (isSaveDisabled.value) {
    editorError.value = '';
    return;
  }

  try {
    const payload = buildSavePayload();
    editorError.value = '';
    emit('save', payload);
  } catch (error) {
    editorError.value = String(error?.message || 'Regeln sind unvollständig.');
  }
}

function handleClose() {
  emit('close');
}

function cancel() {
  dialogOpen.value = false;
  handleClose();
}

watch(
  () => props.modelValue,
  (open) => {
    if (!open) {
      return;
    }
    hydrateFromFolder(props.folder);
  }
);

watch(
  () => props.folder,
  (folder) => {
    if (!props.modelValue) {
      return;
    }
    hydrateFromFolder(folder);
  },
  { deep: true }
);

watch(
  () => [name.value, matchOp.value, rules.value],
  () => {
    if (!props.modelValue) {
      return;
    }
    schedulePreview();
  },
  { deep: true }
);

onBeforeUnmount(() => {
  if (previewTimer) {
    window.clearTimeout(previewTimer);
  }
});
</script>

<style scoped>
.sf-editor {
  display: grid;
  gap: 14px;
}

.sf-top-row {
  display: grid;
  grid-template-columns: minmax(0, 7fr) minmax(0, 3fr);
  gap: 10px;
  align-items: start;
}

.sf-rules {
  border: 1px solid rgba(var(--v-theme-on-surface), 0.12);
  border-radius: 14px;
  padding: 12px;
  display: grid;
  gap: 10px;
}

.sf-rules__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  font-size: 0.85rem;
  font-weight: 600;
  opacity: 0.78;
}

.sf-count {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 0.78rem;
  font-weight: 500;
  color: rgba(var(--v-theme-on-surface), 0.62);
}

.sf-count__spinner {
  flex: 0 0 auto;
}

.sf-count--rules {
  margin-left: auto;
}

.sf-footer {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 12px;
}

.sf-footer__actions {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

@media (max-width: 760px) {
  .sf-top-row {
    grid-template-columns: 1fr;
  }

  .sf-footer {
    flex-direction: column;
    align-items: stretch;
    gap: 10px;
  }

  .sf-footer__actions {
    justify-content: flex-end;
    flex-wrap: wrap;
  }

  .sf-count--rules {
    width: 100%;
    justify-content: flex-end;
  }
}
</style>
