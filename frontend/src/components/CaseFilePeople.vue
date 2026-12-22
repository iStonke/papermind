<!--
  CaseFilePeople — Beteiligte eines Dossiers im Muster der Mitglieder einer
  Sammlung (Korrespondenten): gleich große Kacheln und ein Panel mit den
  Dokumenten unter der Kachelzeile. Es zählen nur Dokumente des Dossiers.
-->
<template>
  <div class="case-people">
    <CollectionMemberTiles :collection-id="fileId" label="Beteiligte" :summaries="summaries"
      :documents="documents" frameless fan @remove="emit('unlink', find($event).link)"
      @open-profile="emit('open-profile', { id: $event, name: find($event).title })"
      @open-document="openDocument">
      <template #footer="{ entry }">
        <button type="button" class="case-people__role" :class="{ 'is-empty': !entry.role }"
          :aria-label="(entry.role ? 'Rolle bearbeiten für ' : 'Rolle hinzufügen für ') + entry.name"
          :title="entry.role || 'Rolle hinzufügen'" @click="emit('edit-role', find(entry.id))">
          <v-icon size="14" aria-hidden="true">{{ entry.role ? 'mdi-pencil-outline' : 'mdi-plus' }}</v-icon>
          <span>{{ entry.role || 'Rolle hinzufügen' }}</span>
        </button>
      </template>
    </CollectionMemberTiles>
  </div>
</template>

<script setup>
import { computed, onMounted } from 'vue';
import { participantSummaries } from '../utils/caseFiles.js';
import { useCorrespondentStore } from '../stores/correspondents.js';
import CollectionMemberTiles from './CollectionMemberTiles.vue';

const props = defineProps({ fileId: { type: String, required: true }, people: { type: Array, required: true } });
const emit = defineEmits(['open', 'edit-role', 'unlink', 'open-profile']);

// Der Store liefert nur die Art (Person/Organisation) für das Symbol.
const correspondentStore = useCorrespondentStore();
onMounted(() => { correspondentStore.ensureLoaded().catch(() => {}); });

const find = id => props.people.find(person => person.id === id);
const summaries = computed(() => participantSummaries(props.people, id => correspondentStore.findById(id)?.kind));
const documents = computed(() => Object.fromEntries(props.people.map(person =>
  [person.id, person.documents.map(doc => ({ ...doc, id: doc.document_id }))])));
function openDocument(id) {
  const row = props.people.flatMap(person => person.documents).find(doc => doc.document_id === id);
  if (row) emit('open', row);
}
</script>

<style scoped>
/* Im Dossier trägt dessen Farbe Auswahl und Symbole. */
.case-people { --pm-accent: var(--accent); --pm-accent-text: var(--ink); --cmt-min: 230px; padding: 4px 0 8px; }
.case-people__role {
  display: flex; align-items: center; gap: 5px; max-width: 100%; padding: 2px 6px; margin-left: -6px; border-radius: 6px;
  color: var(--ink); font-size: .78rem; font-weight: 600; line-height: 1.4;
}
.case-people__role span { min-width: 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.case-people__role.is-empty { color: var(--pm-muted); font-weight: 450; }
.case-people__role:hover { background: var(--pm-list-hover); }
.case-people__role:focus-visible { outline: 2px solid var(--pm-accent); outline-offset: -1px; }
</style>
