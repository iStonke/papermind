<template>
  <section class="assign unused-types" aria-label="Ungenutzte Dokumenttypen">
    <slot name="back" />
    <header class="assign__head">
      <span class="assign__icon" aria-hidden="true"><v-icon size="22">mdi-alert-circle-outline</v-icon></span>
      <div class="assign__heading">
        <h1 ref="titleRef" class="assign__title" tabindex="-1">Ungenutzte Dokumenttypen</h1>
        <p class="assign__subtitle">{{ types.length }} {{ types.length === 1 ? 'Dokumenttyp' : 'Dokumenttypen' }} ohne Dokumente</p>
      </div>
      <button v-if="types.length" type="button" class="assign__link unused-types__select" :aria-pressed="selecting" :disabled="locked || (!selecting && !selectableTypes.length)" @click="toggleSelecting">{{ selecting ? 'Fertig' : 'Auswählen' }}</button>
    </header>
    <div class="assign__scroll">
      <div v-if="selecting" class="unused-types__selection-controls">
        <button type="button" class="assign__link" :disabled="locked" @click="toggleAll">{{ selectedTypes.length === selectableTypes.length ? 'Auswahl aufheben' : 'Alle auswählen' }}</button>
      </div>
      <ul v-if="types.length" class="assign__list unused-types__list" aria-label="Dokumenttypen ohne Dokumente">
        <li v-for="type in types" :key="type.id" class="assign-card unused-types__card" :class="{ 'unused-types__card--selected': selection.has(type.id) }" :aria-label="type.name">
          <input v-if="selecting" type="checkbox" class="unused-types__checkbox" :aria-label="`${type.name} auswählen`" :checked="selection.has(type.id)" :disabled="locked || isProtected(type)" @change="setSelected(type.id, $event.target.checked)">
          <span v-else class="unused-types__icon" aria-hidden="true"><v-icon size="18">mdi-file-document-outline</v-icon></span>
          <div class="assign-card__heading">
            <h2 class="assign-card__title unused-types__name">
              <button type="button" class="unused-types__open" :aria-label="`${type.name} öffnen`" :title="type.name" :disabled="locked" @click="emit('open', type.id)">
                <span>{{ type.name }}</span><v-icon size="14" aria-hidden="true">mdi-chevron-right</v-icon>
              </button>
            </h2>
            <p class="assign-card__meta">{{ areaLabel(type.area) }}<span v-if="isProtected(type)">&nbsp;· Geschützt</span></p>
          </div>
          <v-btn v-if="!selecting" :data-delete-type="type.id" class="pm-header-icon-btn unused-types__delete" variant="outlined" icon="mdi-trash-can-outline" :aria-label="`${type.name} löschen`" :title="isProtected(type) ? 'Der Dokumenttyp „Sonstiges“ kann nicht gelöscht werden.' : `${type.name} löschen`" :disabled="locked || isProtected(type)" @click="requestDelete([type])" />
        </li>
      </ul>
      <PmEmptyState v-else icon="mdi-check-circle-outline" title="Keine ungenutzten Dokumenttypen" subtitle="Alle Dokumenttypen werden verwendet." role="status" />
    </div>
    <BatchActionsBar v-if="selecting" :count="selectedTypes.length" singular-label="Dokumenttyp" plural-label="Dokumenttypen" :actions="batchActions" @delete="requestDelete(selectedTypes)" />
    <BaseDialog v-model="deleteOpen" :title="deleteTitle" :aria-label="deleteTitle" :description="deleteDescription" variant="destructive" primary-text="Löschen" :primary-disabled="!targets.length" :loading="saving" :persistent="saving" @primary="confirmDelete">
      <ul v-if="targets.length > 1" class="unused-types__confirmation" aria-label="Zu löschende Dokumenttypen">
        <li v-for="type in targets" :key="type.id">{{ type.name }}</li>
      </ul>
      <p v-if="error" class="unused-types__error" role="alert">{{ error }}</p>
    </BaseDialog>
  </section>
</template>

<script setup>
import { computed, nextTick, ref, watch } from 'vue';
import BaseDialog from './BaseDialog.vue';
import BatchActionsBar from './BatchActionsBar.vue';
import PmEmptyState from './PmEmptyState.vue';
import { mapApiError } from '../stores/notifications.js';

const props = defineProps({
  types: { type: Array, required: true },
  areaLabel: { type: Function, required: true },
  isProtected: { type: Function, required: true },
  deleteType: { type: Function, required: true },
  busy: Boolean,
});
const emit = defineEmits(['open']);
const titleRef = ref(null);
const selecting = ref(false);
const selection = ref(new Set());
const targets = ref([]);
const deleteOpen = ref(false);
const saving = ref(false);
const error = ref('');
const locked = computed(() => saving.value || props.busy);
const selectableTypes = computed(() => props.types.filter(type => !props.isProtected(type)));
const selectedTypes = computed(() => selectableTypes.value.filter(type => selection.value.has(type.id)));
const batchActions = computed(() => [{ key: 'delete', label: 'Löschen', icon: 'mdi-trash-can-outline', color: 'error', disabled: locked.value }]);
const deleteTitle = computed(() => targets.value.length === 1 ? 'Dokumenttyp löschen?' : 'Dokumenttypen löschen?');
const deleteDescription = computed(() => targets.value.length === 1
  ? `„${targets.value[0].name}“ wird dauerhaft gelöscht.`
  : `${targets.value.length} Dokumenttypen werden dauerhaft gelöscht.`);

watch(selectableTypes, types => {
  const available = new Set(types.map(type => type.id));
  selection.value = new Set([...selection.value].filter(id => available.has(id)));
});

function toggleSelecting() {
  selecting.value = !selecting.value;
  selection.value = new Set();
}
function setSelected(id, checked) {
  if (locked.value || !selectableTypes.value.some(type => type.id === id)) return;
  if (checked) selection.value.add(id);
  else selection.value.delete(id);
}
function toggleAll() {
  if (locked.value) return;
  selection.value = selectedTypes.value.length === selectableTypes.value.length ? new Set() : new Set(selectableTypes.value.map(type => type.id));
}
function requestDelete(types) {
  if (locked.value || !types.length || types.some(type => props.isProtected(type))) return;
  targets.value = [...types];
  error.value = '';
  deleteOpen.value = true;
}

async function confirmDelete() {
  if (locked.value || !targets.value.length) return;
  saving.value = true;
  let completed = 0;
  try {
    while (targets.value.length) {
      const type = props.types.find(type => type.id === targets.value[0].id);
      if (!type || props.isProtected(type)) throw new Error('Die Auswahl hat sich geändert. Bitte erneut prüfen.');
      await props.deleteType(type.id);
      targets.value = targets.value.slice(1);
      selection.value.delete(type.id);
      completed += 1;
    }
    deleteOpen.value = false;
    if (!selectedTypes.value.length) selecting.value = false;
    await nextTick();
    titleRef.value?.focus({ preventScroll: true });
  } catch (cause) {
    const message = mapApiError(cause, 'Der Dokumenttyp konnte nicht gelöscht werden.');
    error.value = completed ? `${completed} gelöscht. ${message} Die übrigen Einträge bleiben ausgewählt.` : message;
    // An entry may have acquired documents while this dialog was open.
    const available = new Set(selectableTypes.value.map(type => type.id));
    targets.value = targets.value.filter(type => available.has(type.id));
  } finally {
    saving.value = false;
  }
}
defineExpose({ focusTitle: () => titleRef.value?.focus({ preventScroll: true }) });
</script>

<style scoped src="../theme/documentReviewPanel.css"></style>
<style scoped src="../theme/documentReviewCard.css"></style>
<style scoped>
.unused-types .assign__title { overflow-wrap: anywhere; }
.unused-types__list { gap: 8px; }
.unused-types__card { grid-template-columns: 28px minmax(0, 1fr) auto; align-items: center; gap: 10px; min-height: 64px; padding: 10px 12px; }
.unused-types__card--selected { border-color: var(--pm-accent); background: color-mix(in srgb, var(--pm-accent) 5%, var(--pm-app-surface)); }
.unused-types__icon { display: grid; place-items: center; width: 28px; height: 28px; border-radius: 7px; color: var(--pm-accent-text); background: color-mix(in srgb, var(--pm-accent) 10%, transparent); }
.unused-types__name { font-size: 0.9rem; }
.unused-types__open { display: flex; align-items: center; gap: 6px; min-width: 0; max-width: 100%; min-height: 24px; border: 0; border-radius: 3px; background: none; color: inherit; font: inherit; text-align: start; cursor: pointer; }
.unused-types__open span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.unused-types__open .v-icon { flex: none; color: var(--pm-muted); }
.unused-types__open:hover:not(:disabled) { color: var(--pm-accent-text); }
.unused-types__open:focus-visible { outline: 2px solid var(--pm-accent); outline-offset: 2px; }
.unused-types__delete { color: var(--pm-muted); border-color: var(--pm-divider); }
.unused-types__select { flex: none; }
.unused-types__selection-controls { margin: -6px 0 10px; }
.unused-types__checkbox { justify-self: center; width: 18px; height: 18px; accent-color: var(--pm-accent); cursor: pointer; }
.unused-types__checkbox:disabled { cursor: default; }
.unused-types__confirmation { max-height: 220px; overflow-y: auto; margin: 0 0 14px; padding-left: 20px; font-size: 0.9rem; }
.unused-types__confirmation li + li { margin-top: 4px; }
.unused-types__error { margin: 0; color: var(--pm-error); font-size: 0.86rem; }
@media (max-width: 600px) {
  .unused-types .assign__head { display: grid; grid-template-columns: 46px minmax(0, 1fr); gap: 8px 14px; }
  .unused-types__select { grid-column: 2; justify-self: start; padding-inline: 0; }
}
</style>
