<template>
  <Transition name="case-entry" @after-enter="titleField?.focus()">
    <div v-if="open" class="case-entry">
      <div class="case-entry__clip">
        <form class="case-entry__form" :aria-label="label" @submit.prevent="emit('save')"
          @keydown.esc.stop="emit('cancel')">
          <v-text-field ref="titleField" v-model="draft.title" label="Titel" maxlength="160"
            variant="outlined" density="compact" hide-details :disabled="saving || created" />
          <v-text-field v-if="event" v-model="draft.occurred_on" label="Datum" type="date"
            variant="outlined" density="compact" hide-details :disabled="saving" />
          <v-textarea v-model="draft.body" :label="event ? 'Beschreibung' : 'Notiz'" rows="3" maxlength="10000"
            variant="outlined" density="compact" hide-details :disabled="saving || created" />
          <p v-if="error" class="case-entry__error" role="alert">{{ error }}</p>
          <div class="case-entry__actions">
            <v-btn type="button" variant="text" size="small" :disabled="saving" @click="emit('cancel')">
              Abbrechen
            </v-btn>
            <v-btn type="submit" variant="tonal" size="small" :loading="saving"
              :disabled="saving || !draft.title.trim() || !(event ? draft.occurred_on : draft.body.trim())">
              {{ created ? 'Zuordnen' : 'Speichern' }}
            </v-btn>
          </div>
        </form>
      </div>
    </div>
  </Transition>
</template>

<script setup>
import { computed, ref } from 'vue';

const props = defineProps({ open: Boolean, event: Boolean, editing: Boolean, saving: Boolean, created: Boolean, error: String });
const label = computed(() => props.editing ? 'Ereignis bearbeiten' : props.event ? 'Neues Ereignis' : 'Neue Notiz');
const draft = defineModel({ type: Object, required: true });
const emit = defineEmits(['save', 'cancel']);
const titleField = ref(null);
</script>

<style scoped>
.case-entry { display: grid; grid-template-rows: 1fr; min-width: 0; }
.case-entry__clip { min-height: 0; }
.case-entry__form {
  display: grid; gap: 10px; margin: 6px 0 10px; padding: 12px; text-align: left;
  border: 1px solid var(--line); border-radius: 12px; background: var(--wash);
}
.case-entry__actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 6px; }
.case-entry__error { color: rgb(var(--v-theme-error)); font-size: .83rem; }
.case-entry-enter-active, .case-entry-leave-active {
  transition: grid-template-rows var(--pm-duration-normal, 210ms) ease, opacity 150ms ease;
}
.case-entry-enter-active .case-entry__clip, .case-entry-leave-active .case-entry__clip { overflow: hidden; }
.case-entry-enter-from, .case-entry-leave-to { grid-template-rows: 0fr; opacity: 0; }
.case-entry-leave-active { pointer-events: none; }
:global(.pm-no-animations) :is(.case-entry-enter-active, .case-entry-leave-active) { transition: none; }
@media (prefers-reduced-motion: reduce) {
  .case-entry-enter-active, .case-entry-leave-active { transition: none; }
}
</style>
