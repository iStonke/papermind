<template>
  <div class="sf-rule-editor">
    <div class="sf-rules__list" :class="{ 'sf-rules__list--stacked': stacked, 'sf-rules__list--slim': slim }">
      <v-expand-transition group>
      <div v-for="rule in modelValue" :key="rule.id" class="sf-rule-row"
        :class="{ 'sf-rule-row--invalid': rule.id === invalidId, 'sf-rule-row--range': rule.op === 'between' }">
        <template v-if="slim">
          <!-- Schlank: Feld und Vergleich als Textauswahl, die Regel liest sich wie ein Satz. -->
          <v-menu :model-value="fieldMenu === rule.id" location="bottom start" :offset="4"
            @update:model-value="fieldMenu = $event ? rule.id : null">
            <template #activator="{ props: menuProps }">
              <button v-bind="menuProps" type="button" class="sf-pick" :disabled="disabled" aria-label="Feld wählen">
                {{ labelOf(fieldOptions, rule.field) }}<v-icon size="16">mdi-chevron-down</v-icon>
              </button>
            </template>
            <v-list density="compact" class="pm-menu" max-height="320">
              <v-list-item v-for="option in fieldOptions" :key="option.value" :title="option.label"
                :active="option.value === rule.field" @click="setRuleField(rule.id, option.value)" />
            </v-list>
          </v-menu>
          <v-menu location="bottom start" :offset="4">
            <template #activator="{ props: menuProps }">
              <button v-bind="menuProps" type="button" class="sf-pick sf-pick--op" :disabled="disabled" aria-label="Vergleich wählen">
                {{ labelOf(operatorOptions(rule.field), rule.op) }}<v-icon size="16">mdi-chevron-down</v-icon>
              </button>
            </template>
            <v-list density="compact" class="pm-menu">
              <v-list-item v-for="option in operatorOptions(rule.field)" :key="option.value" :title="option.label"
                :active="option.value === rule.op" @click="setRuleOp(rule.id, option.value)" />
            </v-list>
          </v-menu>
          <!-- Leere Bedingungen fließen nicht in die Treffer ein; das soll man sehen. -->
          <span class="sf-rule-row__note">{{ modelValue.length > 1 && rule.id !== invalidId && isBlankRule(rule) ? 'zählt noch nicht mit' : '' }}</span>
        </template>
        <template v-else>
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
        </template>

        <div v-if="!slim || !isNoValueOp(rule.op)" class="sf-rule-row__value">
          <template v-if="isNoValueOp(rule.op)">
            <div class="sf-rule-row__empty">Kein Wert nötig</div>
          </template>

          <template v-else-if="rule.op === 'between'">
            <div class="sf-range">
              <v-text-field
                :model-value="rule.from"
                type="date"
                v-bind="control('Von')"
                @update:model-value="setRuleRange(rule.id, 'from', $event)"
              />
              <v-text-field
                :model-value="rule.to"
                type="date"
                v-bind="control('Bis')"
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
              v-bind="control('Werte')"
              @update:model-value="setRuleValues(rule.id, $event)"
            />
          </template>

          <template v-else-if="rule.field === 'ocr_status'">
            <v-select
              :model-value="rule.value"
              :items="ocrStatusOptions"
              item-title="label"
              item-value="value"
              v-bind="control('Status')"
              @update:model-value="setRuleValue(rule.id, $event)"
            />
          </template>

          <template v-else-if="rule.field === 'is_favorite'">
            <v-select
              :model-value="rule.value"
              :items="favoriteOptions"
              item-title="label"
              item-value="value"
              v-bind="control('Favorit')"
              @update:model-value="setRuleValue(rule.id, $event)"
            />
          </template>

          <template v-else-if="rule.field === 'tags'">
            <v-combobox
              :model-value="rule.value"
              :items="tagOptions"
              v-bind="control('Tag')"
              @update:model-value="setRuleValue(rule.id, $event)"
            />
          </template>

          <template v-else-if="rule.field === 'document_type' || rule.field === 'category'">
            <v-combobox
              :model-value="rule.value"
              :items="categoryOptions"
              v-bind="control('Dokumenttyp')"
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
              v-bind="control('Korrespondent')"
              @update:model-value="setRuleValue(rule.id, $event)"
            />
          </template>

          <template v-else-if="isDateField(rule.field)">
            <v-text-field
              :model-value="rule.value"
              type="date"
              v-bind="control('Datum')"
              @update:model-value="setRuleValue(rule.id, $event)"
            />
          </template>

          <template v-else>
            <v-text-field
              :model-value="rule.value"
              v-bind="control('Wert')"
              @update:model-value="setRuleValue(rule.id, $event)"
            />
          </template>
        </div>

        <v-btn
          icon="mdi-close"
          size="small"
          variant="text"
          :disabled="modelValue.length <= 1 || disabled"
          :class="{ 'sf-remove--hidden': slim && modelValue.length <= 1 }"
          aria-label="Regel entfernen"
          @click="removeRule(rule.id)"
        />
      </div>
      </v-expand-transition>
    </div>
    <div class="sf-rules__footer">
      <button v-if="slim" type="button" class="sf-add-link" :disabled="disabled" @click="addRule">
        <v-icon size="16">mdi-plus</v-icon> Bedingung
      </button>
      <v-btn v-else class="sf-add-btn" variant="tonal" color="primary" prepend-icon="mdi-plus" :size="stacked ? 'small' : 'default'"
        :disabled="disabled" @click="addRule">
        Regel hinzufügen
      </v-btn>
      <slot name="footer" />
    </div>
  </div>
</template>

<script setup>
// Regelzeilen der automatischen Dossier-Zuordnung; v-model ist die Liste der UI-Regeln
// (siehe utils/smartRules.js). Die Trefferlogik UND/ODER verwaltet der Aufrufer.
import { computed, ref } from 'vue';
import { correspondentDisplayName } from '../utils/correspondentHierarchy.js';
import { createCorrespondentItemFilter } from '../utils/correspondentFilter.js';
import { useSettingsStore } from '../stores/settings.js';
import {
  FAVORITE_OPTIONS, FIELD_OPTIONS, OCR_STATUS_OPTIONS, createRule, isBlankRule, isDateField, isListOp, isNoValueOp,
  operatorOptions, withField, withOp
} from '../utils/smartRules.js';

const props = defineProps({
  modelValue: { type: Array, required: true },
  tags: { type: Array, default: () => [] },
  categories: { type: Array, default: () => [] },
  correspondents: { type: Array, default: () => [] },
  stacked: { type: Boolean, default: false },
  /** Schlanke Darstellung: Feld/Vergleich als Textauswahl, darunter der Wert in voller Breite. */
  slim: { type: Boolean, default: false },
  /** Regel, die beim Speichern unvollständig war (wird markiert). */
  invalidId: { type: String, default: null },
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

const fieldMenu = ref(null);
function labelOf(options, value) {
  return options.find((option) => option.value === value)?.label || value;
}
// Gemeinsame Eingabe-Eigenschaften; schlank ohne Rahmen und Beschriftung, nur mit Platzhalter.
function control(label) {
  return props.slim
    ? { density: 'comfortable', variant: 'solo-filled', flat: true, hideDetails: true, placeholder: label }
    : { density: 'comfortable', variant: 'outlined', hideDetails: true, label };
}

function update(ruleId, change) {
  emit('update:modelValue', props.modelValue.map((rule) => (rule.id === ruleId ? change(rule) : rule)));
}

function addRule() {
  const rule = createRule();
  emit('update:modelValue', [...props.modelValue, rule]);
  // Schlank: Die neue Bedingung beginnt mit der Feldauswahl.
  if (props.slim) setTimeout(() => { fieldMenu.value = rule.id; }, 0);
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

/* Schlank: Feld · Vergleich · Entfernen, darunter der Wert in voller Breite.
   Abstände stecken in der Zeile, damit sie beim Ein- und Ausklappen mitgleiten. */
.sf-rule-editor:has(.sf-rules__list--slim) { gap: 0; }
.sf-rules__list--slim { gap: 0; }
.sf-rules__list--slim .sf-rule-row {
  grid-template-columns: auto auto minmax(0, 1fr) auto;
  gap: 4px 2px;
  align-items: center;
  padding-bottom: 18px;
}
.sf-rules__list--slim .sf-rule-row__value { grid-column: 1 / -1; grid-row: 2; }
.sf-rules__list--slim .expand-transition-enter-active,
.sf-rules__list--slim .expand-transition-leave-active {
  transition: height var(--pm-duration-normal, 210ms) ease, opacity var(--pm-duration-normal, 210ms) ease !important;
}
.sf-rules__list--slim .expand-transition-enter-from,
.sf-rules__list--slim .expand-transition-leave-to { opacity: 0; }
.sf-rule-row__note {
  overflow: hidden;
  padding-inline: 6px;
  font-size: 0.75rem;
  text-align: right;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: rgba(var(--v-theme-on-surface), 0.6);
}
.sf-pick {
  display: inline-flex;
  align-items: center;
  gap: 1px;
  height: 32px;
  padding: 0 4px 0 8px;
  border-radius: 8px;
  font-size: 0.88rem;
  font-weight: 600;
  white-space: nowrap;
  color: rgb(var(--v-theme-on-surface));
}
/* Feldname bündig mit dem Wertfeld darunter. */
.sf-pick:first-child { margin-left: -8px; }
.sf-pick--op { font-weight: 500; color: rgba(var(--v-theme-on-surface), 0.7); }
.sf-pick:hover:not(:disabled), .sf-pick[aria-expanded='true'] { background: rgba(var(--v-theme-on-surface), 0.06); }
.sf-pick .v-icon { opacity: 0.55; }
.sf-remove--hidden { visibility: hidden; }
.sf-rules__list--slim .sf-rule-row > .v-btn { color: rgba(var(--v-theme-on-surface), 0.55); }
.sf-rules__list--slim .sf-rule-row > .v-btn:is(:hover, :focus-visible) { color: rgb(var(--v-theme-on-surface)); }
.sf-rule-row--invalid .sf-rule-row__value :deep(.v-field) {
  box-shadow: inset 0 0 0 1px rgb(var(--v-theme-error));
}
.sf-add-link {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 8px;
  margin-left: -8px;
  border-radius: 8px;
  font-size: 0.84rem;
  font-weight: 600;
  color: rgb(var(--v-theme-primary));
}
.sf-add-link:hover:not(:disabled) { background: rgba(var(--v-theme-primary), 0.08); }
@media (max-width: 760px) {
  .sf-rules__list:not(.sf-rules__list--slim) .sf-rule-row {
    grid-template-columns: 1fr;
    gap: 8px;
  }

  .sf-rules__list--stacked .sf-rule-row__value {
    grid-column: auto;
    grid-row: auto;
  }
}
</style>
