<template>
  <div ref="root" class="filename-template" role="group" aria-labelledby="document-type-filename-label">
    <div class="filename-template__heading">
      <h2 id="document-type-filename-label">Dateiname</h2>
      <v-menu v-if="!showText || parsed.editable" location="bottom end" :offset="5" :min-width="0">
        <template #activator="{ props: menuProps }">
          <button
            v-bind="menuProps"
            type="button"
            class="filename-template__button filename-template__more"
            aria-label="Optionen für den Dateinamen"
          >
            <v-icon size="18" aria-hidden="true">mdi-dots-horizontal</v-icon>
          </button>
        </template>
        <v-list class="filename-template__menu" density="compact">
          <template v-if="!showText">
            <v-list-subheader>Vorlage wählen</v-list-subheader>
            <v-list-item
              v-for="preset in presets"
              :key="preset.value"
              :title="preset.label"
              :subtitle="preset.example"
              :active="preset.value === template"
              @click="choosePreset(preset.value)"
            />
            <template v-if="parsed.tokens.length > 1">
              <v-divider />
              <v-list-subheader>Trennzeichen</v-list-subheader>
              <v-list-item
                v-for="option in filenameSeparators"
                :key="option.value"
                :title="option.label"
                :active="option.value === parsed.separator"
                @click="saveParts(rawParts(), option.value)"
              />
            </template>
            <v-divider />
            <v-list-item prepend-icon="mdi-code-tags" title="Als Text bearbeiten" @click="openText" />
          </template>
          <v-list-item v-else title="Bausteine verwenden" @click="closeText" />
        </v-list>
      </v-menu>
    </div>

    <ol v-if="!showText" ref="partList" class="filename-template__parts" aria-label="Bausteine in Reihenfolge" role="list">
      <li v-for="(part, index) in parsed.tokens" :key="index" class="filename-template__item">
        <v-menu location="bottom start" :offset="5" :min-width="0">
          <template #activator="{ props: menuProps }">
            <button
              v-bind="menuProps"
              type="button"
              class="filename-template__button filename-template__part"
              :data-part-index="index"
              :aria-label="`${part.label} bearbeiten, Position ${index + 1}`"
              aria-keyshortcuts="Alt+ArrowLeft Alt+ArrowRight"
              @keydown.alt.left.prevent="reorderPart(index, index - 1)"
              @keydown.alt.right.prevent="reorderPart(index, index + 1)"
            >
              <span class="filename-template__grip" aria-hidden="true">
                <v-icon size="16">mdi-drag-vertical</v-icon>
              </span>
              {{ part.label }}
            </button>
          </template>
          <v-list class="filename-template__menu" density="compact">
            <template v-if="part.isDate">
              <v-list-subheader>Datumsformat</v-list-subheader>
              <v-list-item
                v-for="option in filenameDateFormats"
                :key="option.value"
                :active="option.value === part.format"
                :title="option.example"
                @click="setDateFormat(index, option.value)"
              />
              <v-divider />
            </template>
            <v-list-item prepend-icon="mdi-arrow-left" title="Nach links" :disabled="index === 0" @click="reorderPart(index, index - 1)" />
            <v-list-item prepend-icon="mdi-arrow-right" title="Nach rechts" :disabled="index === parsed.tokens.length - 1" @click="reorderPart(index, index + 1)" />
            <v-list-item class="text-error" prepend-icon="mdi-close" title="Entfernen" @click="removePart(index)" />
          </v-list>
        </v-menu>
      </li>
      <li v-show="fieldOptions.length" role="presentation">
        <v-menu
          v-model="addMenuOpen"
          location="bottom start"
          :offset="5"
          :min-width="0"
          :close-on-content-click="false"
          @after-leave="!fieldOptions.length && focusPart(parsed.tokens.length - 1)"
        >
          <template #activator="{ props: menuProps }">
            <button
              v-bind="menuProps"
              ref="addPartButton"
              type="button"
              class="filename-template__button filename-template__add"
              aria-label="Baustein hinzufügen"
            >
              <v-icon size="16" aria-hidden="true">mdi-plus</v-icon>
              Baustein
            </button>
          </template>
          <v-list class="filename-template__menu" density="compact" role="menu" aria-label="Baustein auswählen">
            <v-list-item
              v-for="field in fieldOptions"
              :key="field.key"
              role="menuitem"
              :title="field.label"
              :subtitle="field.example"
              @click="addPart(field)"
            />
          </v-list>
        </v-menu>
      </li>
    </ol>
    <v-textarea
      v-else
      ref="textField"
      v-model="template"
      class="filename-template__text"
      aria-label="Dateinamen-Vorlage"
      :maxlength="MAX_LENGTH"
      density="compact"
      variant="outlined"
      hide-details
      rows="1"
      max-rows="5"
      auto-grow
      spellcheck="false"
      placeholder="z. B. {betreff} {jahr}"
      @update:model-value="limitError = false"
    />
    <div v-if="parsed.preview.length" class="filename-template__preview">
      <span>Beispiel-Dateiname</span>
      <strong aria-live="polite">{{ parsed.preview[0].text }}</strong>
    </div>
    <div v-if="parsed.duplicates.length" class="filename-template__validation" role="alert">
      <span>Jeder Baustein ist nur einmal erlaubt. Doppelt: {{ parsed.duplicates.map(field => field.label).join(', ') }}.</span>
      <button v-if="parsed.editable" type="button" class="filename-template__button" @click="removeDuplicates">Doppelte entfernen</button>
    </div>
    <p v-for="warning in parsed.warnings" :key="warning" class="filename-template__note" role="status">{{ warning }}</p>
    <p v-if="showText && !parsed.editable" class="filename-template__note">
      Eigener Text, besondere Platzhalter und gemischte Trennzeichen lassen sich hier bearbeiten.
    </p>
    <p v-if="limitError" class="filename-template__error" role="alert">Die Vorlage darf höchstens {{ MAX_LENGTH }} Zeichen enthalten.</p>
  </div>
</template>

<script setup>
import Sortable from 'sortablejs';
import { computed, nextTick, ref, watch } from 'vue';
import {
  filenameDateFormats, filenameFields, filenamePresets, filenameSeparators, filenameToken, parseFilenameTemplate,
} from '../utils/filenameTemplate.js';

const props = defineProps({ typeName: { type: String, required: true } });
const template = defineModel({ type: String, required: true });
const MAX_LENGTH = 500;
const root = ref(null);
const partList = ref(null);
const textField = ref(null);
const addPartButton = ref(null);
const addMenuOpen = ref(false);
const parsed = computed(() => parseFilenameTemplate(template.value, props.typeName));
const preferredSeparator = ref(parsed.value.separator);
watch(parsed, value => {
  if (value.tokens.length > 1) preferredSeparator.value = value.separator;
});
const textMode = ref(!parsed.value.editable);
const showText = computed(() => textMode.value || !parsed.value.editable);
const limitError = ref(false);
const fieldOptions = computed(() => filenameFields
  .filter(field => !parsed.value.tokens.some(token => token.fieldKey === field.key))
  .map(field => ({
    ...field,
    example: parseFilenameTemplate(filenameToken(field.key, field.format), props.typeName).preview[0]?.text,
  })));
const presets = computed(() => filenamePresets.map(preset => ({
  ...preset,
  example: parseFilenameTemplate(preset.value, props.typeName).preview.map(part => part.text).join(''),
})));

watch(partList, (list, _, onCleanup) => {
  if (!list) return;
  const sortable = Sortable.create(list, {
    draggable: '.filename-template__item',
    handle: '.filename-template__grip',
    ghostClass: 'filename-template__item--ghost',
    animation: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 150,
    forceFallback: true,
    fallbackTolerance: 4,
    onEnd: onSortEnd,
  });
  onCleanup(() => sortable.destroy());
}, { flush: 'post' });

function onSortEnd({ from, item, oldIndex, newIndex, oldDraggableIndex, newDraggableIndex }) {
  if (oldIndex !== newIndex) {
    // Restore Vue's DOM order before changing the model.
    const siblings = [...from.children].filter(child => child !== item);
    from.insertBefore(item, siblings[oldIndex] ?? null);
  }
  if (oldDraggableIndex != null && newDraggableIndex != null) {
    reorderPart(oldDraggableIndex, newDraggableIndex);
  }
}

function rawParts() {
  return parsed.value.tokens.map(part => part.raw);
}

function saveParts(parts, separator = preferredSeparator.value) {
  const value = parts.join(separator);
  limitError.value = value.length > MAX_LENGTH;
  if (limitError.value) return false;
  preferredSeparator.value = separator;
  template.value = value;
  return true;
}

function focusPart(index) {
  nextTick(() => {
    const button = root.value?.querySelector(`[data-part-index="${index}"]`) ?? addPartButton.value;
    button?.focus();
  });
}

function choosePreset(value) {
  preferredSeparator.value = parseFilenameTemplate(value).separator;
  template.value = value;
  focusPart(0);
}

function addPart(field) {
  if (parsed.value.tokens.some(token => token.fieldKey === field.key)) return;
  if (saveParts([...rawParts(), filenameToken(field.key, field.format)])) addMenuOpen.value = false;
}

function removeDuplicates() {
  const seen = new Set();
  const parts = parsed.value.tokens.filter(part => {
    if (seen.has(part.fieldKey)) return false;
    seen.add(part.fieldKey);
    return true;
  }).map(part => part.raw);
  if (saveParts(parts)) focusPart(0);
}

function setDateFormat(index, format) {
  const parts = rawParts();
  parts[index] = filenameToken(parsed.value.tokens[index].key, format);
  saveParts(parts);
}

function reorderPart(from, to) {
  const parts = rawParts();
  if (from === to || from < 0 || from >= parts.length || to < 0 || to >= parts.length) return;
  const [part] = parts.splice(from, 1);
  parts.splice(to, 0, part);
  if (saveParts(parts)) focusPart(to);
}

function removePart(index) {
  const parts = rawParts();
  parts.splice(index, 1);
  if (saveParts(parts)) focusPart(Math.min(index, parts.length - 1));
}

async function openText() {
  textMode.value = true;
  limitError.value = false;
  await nextTick();
  textField.value?.focus();
}

function closeText() {
  textMode.value = false;
  focusPart(0);
}
</script>

<style scoped>
.filename-template {
  display: grid;
  gap: 8px;
  min-inline-size: 0;
}
.filename-template__heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  color: var(--pm-text);
  font-size: 0.95rem;
  font-weight: 650;
}
.filename-template__heading h2 { margin: 0; font: inherit; }
.filename-template__parts {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.filename-template__button {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  min-height: 32px;
  padding: 4px 8px;
  border: 1px solid transparent;
  border-radius: 7px;
  font-size: 0.79rem;
  text-align: start;
  cursor: pointer;
}
.filename-template__more {
  justify-content: center;
  min-width: 32px;
  padding-inline: 4px;
  color: var(--pm-muted);
}
.filename-template__part {
  padding-inline-start: 4px;
  background: color-mix(in srgb, var(--pm-accent) 10%, var(--pm-app-surface));
  border-color: color-mix(in srgb, var(--pm-accent) 16%, var(--pm-divider));
  color: var(--pm-accent-text);
  font-weight: 600;
}
.filename-template__grip {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 18px;
  min-height: 24px;
  color: var(--pm-muted);
  cursor: grab;
  touch-action: none;
}
.filename-template__item--ghost { opacity: 0.4; }
.filename-template__add {
  border-color: var(--pm-divider);
  border-style: dashed;
  color: var(--pm-accent-text);
}
.filename-template__button:hover,
.filename-template__button[aria-expanded="true"] {
  background: color-mix(in srgb, var(--pm-accent) 14%, var(--pm-app-surface));
  color: var(--pm-accent-text);
}
.filename-template__button:focus-visible { outline: 2px solid var(--pm-accent); outline-offset: 1px; }
.filename-template__menu :deep(.v-list-item__prepend > .v-list-item__spacer) { width: 8px; }
.filename-template__menu :deep(.text-error .v-list-item__prepend > .v-icon) { opacity: 1; }
.filename-template__text :deep(.v-field) { border-radius: 9px; background: var(--pm-metadata-field-bg); }
.filename-template__text :deep(textarea) { font-family: ui-monospace, monospace; font-size: 0.85rem; }
.filename-template__note,
.filename-template__error { margin: 0; color: var(--pm-muted); font-size: 0.8rem; }
.filename-template__error { color: var(--pm-error); }
.filename-template__preview {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2px 8px;
  color: var(--pm-muted);
  font-size: 0.75rem;
  overflow-wrap: anywhere;
}
.filename-template__preview strong { min-inline-size: 0; color: var(--pm-text); font-size: 0.8rem; font-weight: 500; }
.filename-template__validation { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 8px; color: var(--pm-error); font-size: 0.8rem; }
@media (pointer: coarse) {
  .filename-template__button { min-height: 44px; }
  .filename-template__more { min-width: 44px; }
  .filename-template__grip { min-width: 24px; min-height: 34px; }
}
</style>
