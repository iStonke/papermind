<template>
  <section class="type-retention" aria-labelledby="document-type-retention-title">
    <PmInfoHeading
      title="Aufbewahrung"
      heading-id="document-type-retention-title"
      info-label="Wie wird die Aufbewahrungsregel verwendet?"
    >
      <p>Die globale Regel dient der KI als Standardvorgabe für diesen Dokumenttyp. Die tatsächlich gespeicherte Aufbewahrung steht in den Details des jeweiligen Dokuments.</p>
    </PmInfoHeading>

    <div class="type-retention__card">
      <div class="type-retention__head">
        <span class="type-retention__icon" aria-hidden="true"><v-icon size="17">mdi-archive-outline</v-icon></span>
        <div class="type-retention__summary">
          <p class="type-retention__status">{{ rule ? 'Regel hinterlegt' : 'Keine Regel hinterlegt' }}</p>
          <span v-if="rule">Standardvorgabe für diesen Dokumenttyp</span>
        </div>
        <div v-if="canManage" class="type-retention__actions">
          <button
            ref="actionRef"
            type="button"
            class="type-retention__action"
            :aria-haspopup="canEditRule ? 'dialog' : undefined"
            :disabled="deleting"
            @click="openAction"
          >
            {{ canEditRule ? (rule ? 'Regel bearbeiten' : 'Regel hinterlegen') : 'Aufbewahrungseinstellungen' }}
          </button>
          <button
            v-if="rule"
            ref="deleteRef"
            type="button"
            class="type-retention__delete"
            aria-label="Regel löschen"
            title="Regel löschen"
            aria-haspopup="dialog"
            :disabled="saving || deleting"
            @click="openDelete"
          >
            <v-icon size="17" aria-hidden="true">mdi-trash-can-outline</v-icon>
          </button>
        </div>
      </div>

      <dl v-if="rule" class="type-retention__details">
        <div>
          <dt>Papieroriginal</dt>
          <dd>{{ paperLabel }}</dd>
        </div>
        <div>
          <dt>Frist</dt>
          <dd>{{ retentionPeriodLabel(rule.period_years) }}</dd>
        </div>
        <div v-if="rule.basis" class="type-retention__basis">
          <dt>Grundlage</dt>
          <dd>{{ rule.basis }}</dd>
        </div>
      </dl>
    </div>

    <p v-if="!enabled" class="type-retention__note">Die KI-Aufbewahrungsbewertung ist deaktiviert.</p>
    <p v-if="previousType" class="type-retention__note" role="status">
      Für „{{ previousType }}“ gibt es eine globale Aufbewahrungsregel.
      <button v-if="canEditRule" type="button" class="type-retention__link" @click="emit('open-settings')">Einstellungen öffnen</button>
      <template v-else>{{ canManage ? 'Prüfe sie in den Aufbewahrungseinstellungen.' : 'Ein Administrator kann sie in den Einstellungen prüfen.' }}</template>
    </p>

    <BaseDialog
      :model-value="editing"
      :title="editTitle"
      :aria-label="editTitle"
      :header-subtitle="typeName"
      primary-text="Übernehmen"
      icon="mdi-archive-outline"
      max-width="440"
      :loading="saving"
      :persistent="saving"
      :primary-disabled="!canEditRule"
      @update:model-value="closeEdit"
      @primary="submitEdit"
    >
      <div class="type-retention__editor">
        <v-select
          v-model="draft.paper_original"
          :items="retentionPaperItems"
          label="Papieroriginal"
          variant="outlined"
          density="compact"
          hide-details
          :readonly="saving"
        />
        <v-select
          v-model="draft.period_years"
          :items="retentionPeriodItems"
          label="Frist"
          variant="outlined"
          density="compact"
          hide-details
          :readonly="saving"
        />
        <v-text-field
          v-model="draft.basis"
          label="Grundlage"
          variant="outlined"
          density="compact"
          hide-details
          maxlength="200"
          :readonly="saving"
        />
        <p v-if="errorMessage" class="type-retention__error" role="alert">{{ errorMessage }}</p>
      </div>
    </BaseDialog>

    <BaseDialog
      :model-value="deleteOpen"
      title="Aufbewahrungsregel löschen?"
      aria-label="Aufbewahrungsregel löschen?"
      :description="`Die globale Aufbewahrungsregel für „${typeName}“ wird gelöscht.`"
      variant="destructive"
      primary-text="Regel löschen"
      max-width="440"
      :loading="deleting"
      :persistent="deleting"
      :primary-disabled="!canManage || !rule"
      @update:model-value="closeDelete"
      @primary="submitDelete"
    >
      <p v-if="deleteError" class="type-retention__error" role="alert">{{ deleteError }}</p>
    </BaseDialog>
  </section>
</template>

<script setup>
import { computed, nextTick, ref } from 'vue';
import { mapApiError } from '../stores/notifications.js';
import { retentionPaperItems, retentionPeriodItems, retentionPeriodLabel } from '../utils/retentionRules.js';
import BaseDialog from './BaseDialog.vue';
import PmInfoHeading from './PmInfoHeading.vue';

const props = defineProps({
  typeName: { type: String, required: true },
  rule: { type: Object, default: null },
  enabled: Boolean,
  isActive: Boolean,
  canManage: Boolean,
  previousType: { type: String, default: '' },
  saveRule: { type: Function, required: true },
});
const emit = defineEmits(['open-settings']);
const paperLabel = computed(() => retentionPaperItems.find(item => item.value === props.rule?.paper_original)?.title ?? 'Unklar');
const canEditRule = computed(() => props.canManage && props.enabled && (Boolean(props.rule) || props.isActive));
const actionRef = ref(null);
const editing = ref(false);
const editTitle = ref('');
const saving = ref(false);
const errorMessage = ref('');
const draft = ref({});
const deleteRef = ref(null);
const deleteOpen = ref(false);
const deleting = ref(false);
const deleteError = ref('');

function openAction() {
  if (!canEditRule.value) {
    emit('open-settings');
    return;
  }
  editTitle.value = props.rule ? 'Regel bearbeiten' : 'Regel hinterlegen';
  errorMessage.value = '';
  draft.value = {
    paper_original: props.rule?.paper_original ?? 'unclear',
    period_years: props.rule?.period_years ?? null,
    basis: props.rule?.basis ?? '',
  };
  editing.value = true;
}

function closeEdit() {
  if (saving.value) return;
  editing.value = false;
  nextTick(() => actionRef.value?.focus());
}

async function submitEdit() {
  if (!editing.value || saving.value || !canEditRule.value) return;
  saving.value = true;
  errorMessage.value = '';
  try {
    await props.saveRule(props.typeName, { ...draft.value, basis: draft.value.basis.trim() });
  } catch (error) {
    errorMessage.value = mapApiError(error, 'Die Aufbewahrungsregel konnte nicht gespeichert werden.');
    return;
  } finally {
    saving.value = false;
  }
  closeEdit();
}

function openDelete() {
  if (!props.canManage || !props.rule || saving.value || deleting.value) return;
  deleteError.value = '';
  deleteOpen.value = true;
}

function closeDelete() {
  if (deleting.value) return;
  deleteOpen.value = false;
  nextTick(() => (deleteRef.value ?? actionRef.value)?.focus());
}

async function submitDelete() {
  if (!deleteOpen.value || deleting.value || saving.value || !props.canManage || !props.rule) return;
  deleting.value = true;
  deleteError.value = '';
  try {
    await props.saveRule(props.typeName, null);
  } catch (error) {
    deleteError.value = mapApiError(error, 'Die Aufbewahrungsregel konnte nicht gelöscht werden.');
    return;
  } finally {
    deleting.value = false;
  }
  closeDelete();
}
</script>

<style scoped>
.type-retention { container-type: inline-size; }
.type-retention__card {
  padding: 12px 14px;
  border: 1px solid var(--pm-divider);
  border-radius: 12px;
  background: var(--pm-metadata-field-bg);
}
.type-retention__head {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: 8px 10px;
}
.type-retention__icon {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border-radius: 9px;
  background: color-mix(in srgb, var(--pm-accent) 12%, transparent);
  color: var(--pm-accent-text);
}
.type-retention__summary { display: grid; gap: 2px; }
.type-retention__status { margin: 0; color: var(--pm-text); font-size: 0.88rem; font-weight: 400; }
.type-retention__summary span { color: var(--pm-muted); font-size: 0.78rem; }
.type-retention__actions { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; justify-self: end; }
.type-retention__delete {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border: 1px solid var(--pm-divider);
  border-radius: 8px;
  color: var(--pm-muted);
  cursor: pointer;
}
.type-retention__delete:hover:not(:disabled) { color: var(--pm-error); border-color: var(--pm-error); }
.type-retention__delete:disabled { cursor: default; }
.type-retention__details {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px 20px;
  margin: 10px 0 0;
  padding: 10px 0 0;
  border-top: 1px solid var(--pm-divider);
}
.type-retention__details dt { margin-bottom: 2px; color: var(--pm-muted); font-size: 0.78rem; }
.type-retention__details dd {
  margin: 0;
  color: var(--pm-text);
  font-size: 0.9rem;
  font-weight: 650;
  overflow-wrap: anywhere;
}
.type-retention__basis { grid-column: 1 / -1; }
.type-retention__basis dd { font-weight: 400; }
.type-retention__note { margin: 8px 0 0; color: var(--pm-muted); font-size: 0.8rem; }
.type-retention__action,
.type-retention__link {
  min-height: 32px;
  color: var(--pm-accent-text);
  font-size: 0.8rem;
  font-weight: 650;
  cursor: pointer;
}
.type-retention__action {
  padding: 4px 10px;
  border-radius: 8px;
  background: color-mix(in srgb, var(--pm-accent) 12%, transparent);
  text-align: start;
  overflow-wrap: anywhere;
}
.type-retention__action:hover { background: color-mix(in srgb, var(--pm-accent) 20%, transparent); }
.type-retention__link { text-decoration: underline; }
.type-retention__action:focus-visible,
.type-retention__delete:focus-visible,
.type-retention__link:focus-visible { outline: 2px solid var(--pm-accent); outline-offset: 2px; }
.type-retention__editor { display: grid; gap: 12px; }
.type-retention__error { margin: 0; color: var(--pm-error); }
@container (max-width: 430px) {
  .type-retention__head { grid-template-columns: auto minmax(0, 1fr); }
  .type-retention__actions { grid-column: 2; justify-self: start; }
}
@media (pointer: coarse) {
  .type-retention__action, .type-retention__link { min-height: 44px; }
  .type-retention__delete { width: 44px; height: 44px; }
}
</style>
