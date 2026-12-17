<template>
  <v-btn class="list-header-btn pm-header-icon-btn case-trigger" icon color="primary"
    variant="tonal" :aria-expanded="headerOpen" aria-haspopup="dialog"
    :aria-label="buttonLabel" :title="buttonLabel" :disabled="saving" @click="open($event.currentTarget, null, true)">
    <v-icon size="20">mdi-plus</v-icon>
  </v-btn>
  <v-overlay v-model="visible" ref="overlay" class="case-create-overlay" :target="anchor" location-strategy="connected"
    :location="fromHeader ? 'bottom end' : 'bottom start'" origin="auto" :offset="9"
    :scrim="false" scroll-strategy="reposition" persistent no-click-animation
    :width="360" max-width="calc(100vw - 28px)" transition="case-pop" content-class="case-pop-content"
    @click:outside="outside" @keydown.esc="cancel" @after-leave="emit('closed')">
    <form class="new-case" role="dialog" aria-label="Neues Dossier"
      :style="{ '--accent': category.color }" @submit.prevent="submit" @keydown.esc.stop="cancel">
      <label for="case-name">Neues Dossier</label>
      <input id="case-name" ref="nameField" v-model="title" type="text" aria-label="Name des Dossiers"
        placeholder="Name des Dossiers" maxlength="160" autocomplete="off" :disabled="saving" required />
      <v-menu v-model="menu" location="bottom start" :offset="6" max-height="340" max-width="calc(100vw - 32px)">
        <template #activator="{ props: trigger }">
          <button v-bind="trigger" class="category" type="button" :disabled="saving" :aria-label="'Kategorie: ' + category.title">
            <v-icon :icon="category.icon" size="17" /><span>{{ category.title }}</span><v-icon size="16">mdi-chevron-down</v-icon>
          </button>
        </template>
        <v-list class="pm-menu" density="compact" aria-label="Kategorie wählen">
          <v-list-item v-for="option in categories" :key="option.value" :title="option.title"
            :active="option.value === category.value" @click="category = option">
            <template #prepend><v-icon :icon="option.icon" :color="option.color" size="19" /></template>
            <template v-if="option.value === category.value" #append><v-icon size="17">mdi-check</v-icon></template>
          </v-list-item>
        </v-list>
      </v-menu>
      <p v-if="error" role="alert">{{ error }}</p>
      <div class="actions">
        <v-btn type="button" variant="text" :disabled="saving" @click="cancel">Abbrechen</v-btn>
        <v-btn type="submit" variant="flat" color="primary" rounded="lg" :loading="saving"
          :disabled="!title.trim() || saving">Anlegen</v-btn>
      </div>
    </form>
  </v-overlay>
</template>

<script setup>
import { computed, nextTick, ref, shallowRef, watch } from 'vue';
import { apiPost } from '../api/client.js';

const props = defineProps({ categories: { type: Array, required: true }, initialCategory: String });
const emit = defineEmits(['created', 'closed']);
const anchor = shallowRef(null);
const fromHeader = ref(false);
const visible = ref(false);
const overlay = ref(null);
const headerOpen = computed(() => visible.value && fromHeader.value);
const buttonLabel = computed(() => headerOpen.value ? 'Dossieranlage schließen' : 'Neues Dossier');
const initial = () => props.categories.find(c => c.value === (props.initialCategory || 'general')) || props.categories[0];
const category = ref(initial());
const title = ref('');
const nameField = ref(null);
const saving = ref(false);
const menu = ref(false);
const error = ref('');
let resetOnOpen = true;

function outside(event) {
  // Vuetify delivers outside clicks after the new trigger has handled the click.
  if (!saving.value && !anchor.value?.contains(event.target)) visible.value = false;
}

async function open(trigger, preset, header = false) {
  if (saving.value) return;
  if (visible.value && anchor.value === trigger) {
    visible.value = false;
    return;
  }
  anchor.value = trigger;
  fromHeader.value = header;
  menu.value = false;
  if (preset) {
    if (resetOnOpen) title.value = '';
    category.value = preset;
    error.value = '';
    resetOnOpen = false;
  }
  if (visible.value) {
    await nextTick();
    overlay.value?.updateLocation?.();
    nameField.value?.focus({ preventScroll: true });
  } else {
    visible.value = true;
  }
}
defineExpose({ open });
watch(visible, async shown => {
  menu.value = false;
  if (!shown) return;
  if (resetOnOpen) {
    title.value = '';
    category.value = initial();
    error.value = '';
    resetOnOpen = false;
  }
  await nextTick();
  nameField.value?.focus({ preventScroll: true });
});

function cancel() {
  if (menu.value) { menu.value = false; return; }
  if (saving.value) return;
  resetOnOpen = true;
  visible.value = false;
  anchor.value?.focus({ preventScroll: true });
}
async function submit() {
  if (!title.value.trim() || saving.value || menu.value) return;
  saving.value = true;
  error.value = '';
  try {
    const row = await apiPost('/api/case-files', { title: title.value.trim(), category: category.value.value });
    resetOnOpen = true;
    visible.value = false;
    emit('created', row);
  } catch (e) {
    error.value = e.message || 'Dossier konnte nicht angelegt werden.';
  } finally { saving.value = false; }
}
</script>

<style scoped>
.case-trigger .v-icon { transition: transform 200ms cubic-bezier(.2,.8,.25,1); }
.case-trigger[aria-expanded=true] .v-icon { transform: rotate(45deg); }
.new-case {
  display: flex; flex-direction: column; gap: 12px; padding: 20px;
  max-height: min(85dvh, 100%); overflow-y: auto;
  background: rgb(var(--v-theme-surface)); color: rgb(var(--v-theme-on-surface));
  border: 1px solid rgba(var(--v-theme-on-surface), .1); border-radius: 19px;
  box-shadow: 0 12px 40px #101c3226, 0 2px 6px #101c320d;
}
label { font-size: 1rem; font-weight: 620; }
input {
  width: 100%; padding: 10px 12px; border-radius: 11px; font: inherit; color: inherit;
  background: rgba(var(--v-theme-on-surface), .045); border: 1px solid transparent;
  caret-color: rgb(var(--v-theme-primary));
}
input:focus { outline: none; border-color: rgba(var(--v-theme-primary), .6); box-shadow: 0 0 0 3px rgba(var(--v-theme-primary), .09); }
.category {
  display: inline-flex; align-items: center; gap: 7px; align-self: flex-start; max-width: 100%;
  border-radius: 20px; padding: 6px 10px; font-size: .83rem; font-weight: 550;
  background: color-mix(in srgb, var(--accent) 11%, transparent);
  color: color-mix(in srgb, var(--accent) 62%, rgb(var(--v-theme-on-surface)));
}
.category span { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.category:hover { background: color-mix(in srgb, var(--accent) 18%, transparent); }
.actions { display: flex; justify-content: flex-end; gap: 6px; margin-top: 5px; flex-wrap: wrap; }
p { color: rgb(var(--v-theme-error)); font-size: .84rem; }
</style>

<style>
.case-create-overlay.v-overlay--active { background-color: rgb(20 24 28 / 14%); }
@media (prefers-reduced-motion: no-preference) {
  .case-create-overlay { transition: background-color var(--pm-duration-fast, 140ms) ease; }
  @starting-style {
    .case-create-overlay.v-overlay--active { background-color: transparent; }
  }
}
.case-pop-enter-active { transition: opacity 150ms ease-out, transform 200ms cubic-bezier(.2,.8,.25,1); }
.case-pop-leave-active { transition: opacity 125ms ease-in, transform 155ms ease-in; }
.case-pop-enter-from, .case-pop-leave-to { opacity: 0; transform: translateY(-4px) scale(.96); }

.pm-no-animations .case-trigger .v-icon, .pm-no-animations .case-pop-content { transition: none; }
@media (prefers-reduced-motion: reduce) {
  .case-trigger .v-icon, .case-pop-content { transition: none !important; }
}
</style>
