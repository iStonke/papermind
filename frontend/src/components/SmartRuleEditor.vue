<template>
  <div class="sf-rule-editor">
    <div class="sf-rules__list" :class="{ 'sf-rules__list--stacked': stacked }">
      <div v-for="rule in modelValue" :key="rule.id" class="sf-rule-row">
        <v-select
          :model-value="rule.field"
          density="comfortable"
          variant="outlined"
          hide-details
          :items="fieldOptions"
          item-title="label"
          item-value="value"
          @update:model-value="setRuleField(rule.id, $event)"
        />

        <v-select
          :model-value="rule.op"
          density="comfortable"
          variant="outlined"
          hide-details
          :items="operatorOptions(rule.field)"
          item-title="label"
          item-value="value"
          @update:model-value="setRuleOp(rule.id, $event)"
        />

        <div class="sf-rule-row__value">
          <template v-if="isNoValueOp(rule.op)">
            <div class="sf-rule-row__empty">Kein Wert nötig</div>
          </template>

          <template v-else-if="rule.op === 'between'">
            <div class="sf-range">
              <v-text-field
                :model-value="rule.from"
                type="date"
                density="comfortable"
                variant="outlined"
                hide-details
                label="Von"
                @update:model-value="setRuleRange(rule.id, 'from', $event)"
              />
              <v-text-field
                :model-value="rule.to"
                type="date"
                density="comfortable"
                variant="outlined"
                hide-details
                label="Bis"
                @update:model-value="setRuleRange(rule.id, 'to', $event)"
              />
            </div>
          </template>

          <template v-else-if="isListOp(rule.op)">
            <v-combobox
              :model-value="rule.values"
              :items="listValueOptions(rule.field)"
              item-title="title"
              item-value="value"
              :return-object="false"
              :custom-filter="correspondentFilter"
              multiple
              chips
              closable-chips
              density="comfortable"
              variant="outlined"
              hide-details
              label="Werte"
              @update:model-value="setRuleValues(rule.id, $event)"
            />
          </template>

          <template v-else-if="rule.field === 'ocr_status'">
            <v-select
              :model-value="rule.value"
              :items="ocrStatusOptions"
              item-title="label"
              item-value="value"
              density="comfortable"
              variant="outlined"
              hide-details
              label="Status"
              @update:model-value="setRuleValue(rule.id, $event)"
            />
          </template>

          <template v-else-if="rule.field === 'is_favorite'">
            <v-select
              :model-value="rule.value"
              :items="favoriteOptions"
              item-title="label"
              item-value="value"
              density="comfortable"
              variant="outlined"
              hide-details
              label="Favorit"
              @update:model-value="setRuleValue(rule.id, $event)"
            />
          </template>

          <template v-else-if="rule.field === 'tags'">
            <v-combobox
              :model-value="rule.value"
              :items="tagOptions"
              density="comfortable"
              variant="outlined"
              hide-details
              label="Tag"
              @update:model-value="setRuleValue(rule.id, $event)"
            />
          </template>

          <template v-else-if="rule.field === 'document_type' || rule.field === 'category'">
            <v-combobox
              :model-value="rule.value"
              :items="categoryOptions"
              density="comfortable"
              variant="outlined"
              hide-details
              label="Dokumenttyp"
              @update:model-value="setRuleValue(rule.id, $event)"
            />
          </template>

          <template v-else-if="rule.field === 'correspondent'">
            <v-combobox
              :model-value="rule.value"
              :items="correspondentOptions"
              item-title="title"
              item-value="value"
              :return-object="false"
              :custom-filter="correspondentFilter"
              density="comfortable"
              variant="outlined"
              hide-details
              label="Korrespondent"
              @update:model-value="setRuleValue(rule.id, $event)"
            />
          </template>

          <template v-else-if="isDateField(rule.field)">
            <v-text-field
              :model-value="rule.value"
              type="date"
              density="comfortable"
              variant="outlined"
              hide-details
              label="Datum"
              @update:model-value="setRuleValue(rule.id, $event)"
            />
          </template>

          <template v-else>
            <v-text-field
              :model-value="rule.value"
              density="comfortable"
              variant="outlined"
              hide-details
              label="Wert"
              @update:model-value="setRuleValue(rule.id, $event)"
            />
          </template>
        </div>

        <v-btn
          icon="mdi-close"
          size="small"
          variant="text"
          :disabled="modelValue.length <= 1 || disabled"
          aria-label="Regel entfernen"
          @click="removeRule(rule.id)"
        />
      </div>
    </div>
    <div class="sf-rules__footer">
      <v-btn class="sf-add-btn" variant="tonal" color="primary" prepend-icon="mdi-plus" :size="stacked ? 'small' : 'default'"
        :disabled="disabled" @click="addRule">
        Regel hinzufügen
      </v-btn>
      <slot name="footer" />
    </div>
  </div>
</template>

<script setup>
// Regelzeilen des intelligenten Ordners; v-model ist die Liste der UI-Regeln
// (siehe utils/smartRules.js). Die Trefferlogik UND/ODER verwaltet der Aufrufer.
import { computed } from 'vue';
import { correspondentDisplayName } from '../utils/correspondentHierarchy.js';
import { createCorrespondentItemFilter } from '../utils/correspondentFilter.js';
import { useSettingsStore } from '../stores/settings.js';
import {
  FAVORITE_OPTIONS, FIELD_OPTIONS, OCR_STATUS_OPTIONS, createRule, isDateField, isListOp, isNoValueOp,
  operatorOptions, withField, withOp
} from '../utils/smartRules.js';

const props = defineProps({
  modelValue: { type: Array, required: true },
  tags: { type: Array, default: () => [] },
  categories: { type: Array, default: () => [] },
  correspondents: { type: Array, default: () => [] },
  stacked: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false }
});
const emit = defineEmits(['update:modelValue']);

const settingsStore = useSettingsStore();
const fieldOptions = FIELD_OPTIONS;
const ocrStatusOptions = OCR_STATUS_OPTIONS;
const favoriteOptions = FAVORITE_OPTIONS;

const tagOptions = computed(() => {
  const values = (props.tags || []).map((tag) => String(tag?.name || tag || '').trim()).filter(Boolean);
  return [...new Set(values)].sort((a, b) => a.localeCompare(b, 'de-DE', { sensitivity: 'base' }));
});

const categoryOptions = computed(() => {
  const values = (props.categories || [])
    .map((category) => (typeof category === 'string' ? category.trim() : String(category?.name || '').trim()))
    .filter(Boolean);
  return [...new Set(values)].sort((a, b) => a.localeCompare(b, 'de-DE', { sensitivity: 'base' }));
});

// Die Regel vergleicht den Namen; gesucht werden kann auch über Kurzname/Aliase.
const correspondentOptions = computed(() => {
  const byName = new Map();
  for (const correspondent of props.correspondents || []) {
    const entry = typeof correspondent === 'string' ? { name: correspondent } : correspondent;
    const name = String(entry?.name || entry?.title || '').trim();
    if (name && !byName.has(name)) byName.set(name, { ...entry, name, title: correspondentDisplayName(entry) || name, value: name });
  }
  return [...byName.values()].sort((a, b) => a.title.localeCompare(b.title, 'de-DE', { sensitivity: 'base' }));
});
const correspondentFilter = createCorrespondentItemFilter(() => settingsStore.settings?.ui?.correspondent_search_aliases !== false);

function listValueOptions(field) {
  if (field === 'tags') return tagOptions.value;
  if (field === 'document_type' || field === 'category') return categoryOptions.value;
  if (field === 'correspondent') return correspondentOptions.value;
  return [];
}

function update(ruleId, change) {
  emit('update:modelValue', props.modelValue.map((rule) => (rule.id === ruleId ? change(rule) : rule)));
}

function addRule() {
  emit('update:modelValue', [...props.modelValue, createRule()]);
}

function removeRule(ruleId) {
  if (props.modelValue.length <= 1) return;
  emit('update:modelValue', props.modelValue.filter((rule) => rule.id !== ruleId));
}

function setRuleField(ruleId, field) {
  update(ruleId, (rule) => withField(rule, field));
}

function setRuleOp(ruleId, op) {
  update(ruleId, (rule) => withOp(rule, op));
}

function setRuleValue(ruleId, nextValue) {
  update(ruleId, (rule) => ({ ...rule, value: String(nextValue ?? '').trim() }));
}

function setRuleValues(ruleId, nextValues) {
  const values = Array.isArray(nextValues) ? nextValues.map((item) => String(item || '').trim()).filter(Boolean) : [];
  update(ruleId, (rule) => ({ ...rule, values }));
}

function setRuleRange(ruleId, key, nextValue) {
  if (key !== 'from' && key !== 'to') return;
  update(ruleId, (rule) => ({ ...rule, [key]: String(nextValue ?? '').trim() }));
}
</script>

<style scoped>
.sf-rule-editor {
  display: grid;
  gap: 10px;
}

.sf-rules__list {
  display: grid;
  gap: 10px;
}

.sf-rule-row {
  display: grid;
  grid-template-columns: minmax(165px, 1fr) minmax(165px, 0.95fr) minmax(0, 1.8fr) auto;
  gap: 8px;
  align-items: start;
}

/* Schmale Seitenleiste: Feld + Operator nebeneinander, Wert darunter. */
.sf-rules__list--stacked {
  gap: 0;
}

.sf-rules__list--stacked .sf-rule-row {
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) auto;
  padding: 10px 0;
}

.sf-rules__list--stacked .sf-rule-row + .sf-rule-row {
  border-top: 1px solid rgba(var(--v-theme-on-surface), 0.08);
}

.sf-rules__list--stacked .sf-rule-row__value {
  grid-column: 1 / 3;
  grid-row: 2;
}

.sf-rule-row__value {
  min-width: 0;
}

.sf-rule-row__empty {
  min-height: 40px;
  display: flex;
  align-items: center;
  padding: 0 10px;
  border: 1px dashed rgba(var(--v-theme-on-surface), 0.22);
  border-radius: 8px;
  font-size: 0.83rem;
  opacity: 0.75;
}

.sf-range {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}

.sf-add-btn {
  justify-self: flex-start;
}

.sf-rules__footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}

@media (max-width: 760px) {
  .sf-rule-row {
    grid-template-columns: 1fr;
    gap: 8px;
  }

  .sf-rules__list--stacked .sf-rule-row__value {
    grid-column: auto;
    grid-row: auto;
  }
}
</style>
