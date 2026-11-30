<template>
  <section class="type-properties" aria-labelledby="document-type-filename-label">
    <DocumentTypeFilenameTemplate v-model="template" :type-name="typeName" />
    <RecordSaveStatus v-if="saveState !== 'invalid'" :state="saveState" @retry="save" />
    <p v-if="saveState === 'saving'" class="type-properties__status" role="status">
      Wird gespeichert …
    </p>
  </section>
  <slot name="retention" />
  <section class="type-properties type-properties__recognition" aria-labelledby="document-type-recognition-title">
    <PmInfoHeading title="KI-Erkennung" heading-id="document-type-recognition-title" info-label="Wie wird der Erkennungshinweis verwendet?">
      <p>Die KI berücksichtigt den Hinweis bei der Klassifizierung. Beschreibe typische Merkmale, an denen sie diesen Dokumenttyp erkennen kann.</p>
    </PmInfoHeading>
    <textarea
      v-if="isEditingHint"
      ref="hintInputRef"
      v-model="hintDraft"
      class="type-properties__hint type-properties__hint--input"
      :class="{ 'type-properties__hint--full-width': recognitionHint }"
      cols="28"
      rows="3"
      maxlength="1000"
      aria-label="Erkennungshinweis"
      :readonly="isSavingHint"
      @keydown.esc.prevent="!isSavingHint && closeHint(true)"
      @keydown.meta.enter.prevent="commitHint"
      @keydown.ctrl.enter.prevent="commitHint"
      @blur="commitHint"
    />
    <button
      v-else
      ref="hintButtonRef"
      type="button"
      class="type-properties__hint"
      :class="{ 'type-properties__hint--empty': !recognitionHint }"
      :disabled="isSavingHint"
      @click="startHint"
    >
      <template v-if="recognitionHint">{{ recognitionHint }}</template>
      <template v-else>
        <v-icon size="16" aria-hidden="true">mdi-plus</v-icon>
        <span>Erkennungshinweis hinzufügen</span>
      </template>
    </button>
    <p v-if="!isActive" class="type-properties__status">Die KI verwendet Hinweise aktiver Dokumenttypen.</p>
  </section>
</template>

<script setup>
import { nextTick, ref } from 'vue';
import { animateInlinePlaceholderResize } from '../utils/inlinePlaceholderMotion.js';
import DocumentTypeFilenameTemplate from './DocumentTypeFilenameTemplate.vue';
import PmInfoHeading from './PmInfoHeading.vue';
import RecordSaveStatus from './RecordSaveStatus.vue';

const props = defineProps({
  editor: { type: Object, required: true },
  typeId: { type: String, required: true },
  typeName: { type: String, required: true },
  recognitionHint: { type: String, default: '' },
  isActive: { type: Boolean, default: true },
});

const template = props.editor.field('template');
const saveState = props.editor.state;
const save = () => props.editor.save();

const isEditingHint = ref(false);
const isSavingHint = ref(false);
const hintDraft = ref('');
const hintInputRef = ref(null);
const hintButtonRef = ref(null);

function startHint() {
  if (isSavingHint.value) return;
  const bounds = hintButtonRef.value?.getBoundingClientRect();
  hintDraft.value = props.recognitionHint;
  isEditingHint.value = true;
  nextTick(() => {
    animateInlinePlaceholderResize(hintInputRef.value, bounds);
    hintInputRef.value?.focus();
  });
}

function closeHint(restoreFocus = false) {
  const bounds = hintInputRef.value?.getBoundingClientRect();
  const id = props.typeId;
  isEditingHint.value = false;
  nextTick(() => {
    if (props.editor.selectedId.value !== id) return;
    animateInlinePlaceholderResize(hintButtonRef.value, bounds);
    if (restoreFocus) hintButtonRef.value?.focus();
  });
}

async function commitHint(event) {
  if (!isEditingHint.value || isSavingHint.value) return;
  const id = props.typeId;
  const hint = hintDraft.value.trim();
  const restoreFocus = event.type === 'keydown';
  if (hint === props.recognitionHint.trim()) {
    closeHint(restoreFocus);
    return;
  }
  isSavingHint.value = true;
  try {
    await props.editor.updateRecognitionHint(id, hint);
    if (props.editor.selectedId.value === id) closeHint(restoreFocus);
  } catch {
    // Der Store meldet den Fehler. Die Eingabe bleibt zum erneuten Speichern offen.
  } finally {
    isSavingHint.value = false;
  }
}

</script>

<style scoped>
.type-properties {
  container-type: inline-size;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 10px;
  padding-top: 18px;
  border-top: 1px solid var(--pm-divider);
}
.type-properties :deep(.v-field) { border-radius: 9px; background: var(--pm-metadata-field-bg); }
.type-properties > .pm-info-heading { margin-bottom: 0; }
.type-properties__status { margin: 0; color: var(--pm-muted); font-size: 0.75rem; }
.type-properties__hint {
  box-sizing: border-box;
  display: block;
  width: fit-content;
  max-width: 100%;
  min-height: 38px;
  padding: 8px 10px;
  border: 1px solid var(--pm-divider);
  border-radius: 8px;
  background: none;
  color: var(--pm-text);
  font: inherit;
  font-size: 0.86rem;
  line-height: 1.45;
  text-align: start;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  cursor: text;
}
button.type-properties__hint:where(:not(.type-properties__hint--empty)) {
  border-color: color-mix(in srgb, var(--pm-divider) 65%, transparent);
  background: color-mix(in srgb, var(--pm-accent) 5%, var(--pm-app-surface));
}
.type-properties__hint:hover { border-color: color-mix(in srgb, var(--pm-accent) 45%, var(--pm-divider)); }
.type-properties__hint--empty {
  display: flex;
  align-items: center;
  gap: 8px;
  border-style: dashed;
  border-color: color-mix(in srgb, var(--pm-muted) 45%, var(--pm-divider));
  color: var(--pm-muted);
  cursor: pointer;
}
.type-properties__hint--empty:hover { color: var(--pm-text); }
.type-properties__hint--empty .v-icon { color: var(--pm-accent-text); }
.type-properties__hint:disabled { cursor: default; }
button.type-properties__hint:focus-visible { outline: 2px solid var(--pm-accent); outline-offset: 2px; }
.type-properties__hint--input {
  width: auto;
  min-width: min(28ch, 100%);
  min-height: 76px;
  border-color: var(--pm-accent);
  outline: none;
  resize: vertical;
  field-sizing: content;
}
.type-properties__hint--full-width { width: 100%; }
@media (pointer: coarse) {
  .type-properties__hint--empty { min-height: 44px; }
}
</style>
