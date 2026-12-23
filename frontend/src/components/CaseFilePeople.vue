<!--
  CaseFilePeople — Beteiligte eines Dossiers im Muster der Mitglieder einer
  Sammlung (Korrespondenten). Bei genau einem Beteiligten erscheinen die
  Dokumente direkt. Es zählen nur Dokumente des Dossiers.
-->
<template>
  <div class="case-people">
    <section v-if="singlePerson" :aria-label="`Dokumente von ${singlePerson.title}`">
      <header class="case-people__head">
        <div class="case-people__identity">
          <h2>{{ singlePerson.title }}</h2>
          <button type="button" class="case-people__role" :class="{ 'is-empty': !singlePerson.role }"
            :aria-label="(singlePerson.role ? 'Rolle bearbeiten für ' : 'Rolle hinzufügen für ') + singlePerson.title"
            @click="emit('edit-role', singlePerson)">
            <v-icon size="14" aria-hidden="true">{{ singlePerson.role ? 'mdi-pencil-outline' : 'mdi-plus' }}</v-icon>
            <span>{{ singlePerson.role || 'Rolle hinzufügen' }}</span>
          </button>
        </div>
        <div class="case-people__actions">
          <v-btn variant="text" size="small" append-icon="mdi-arrow-right"
            @click="emit('open-profile', { id: singlePerson.id, name: singlePerson.title })">Profil öffnen</v-btn>
          <v-btn v-if="singlePerson.link" icon="mdi-close" variant="text" size="small"
            :aria-label="`Zuordnung von ${singlePerson.title} lösen`"
            :title="`Zuordnung von ${singlePerson.title} lösen`" @click="emit('unlink', singlePerson.link)" />
        </div>
      </header>
      <CorrespondentDocumentGrid size="compact" :documents="documents[singlePerson.id]" external-preview frameless wrap-titles
        :label="`Dokumente von ${singlePerson.title}`" @open-document="openDocument" />
    </section>
    <CollectionMemberTiles v-else :collection-id="fileId" label="Beteiligte" :summaries="summaries"
      :documents="documents" frameless fan @remove="emit('unlink', find($event).link)"
      @open-profile="emit('open-profile', { id: $event, name: find($event).title })"
      @open-document="openDocument">
      <template #footer="{ entry }">
        <button type="button" class="case-people__role case-people__role--tile" :class="{ 'is-empty': !entry.role }"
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
import CorrespondentDocumentGrid from './CorrespondentDocumentGrid.vue';

const props = defineProps({ fileId: { type: String, required: true }, people: { type: Array, required: true } });
const emit = defineEmits(['open', 'edit-role', 'unlink', 'open-profile']);

// Der Store liefert nur die Art (Person/Organisation) für das Symbol.
const correspondentStore = useCorrespondentStore();
onMounted(() => { correspondentStore.ensureLoaded().catch(() => {}); });

const find = id => props.people.find(person => person.id === id);
const singlePerson = computed(() => props.people.length === 1 ? props.people[0] : null);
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
.case-people__head {
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
  gap: 8px 16px; margin-bottom: 12px;
}
.case-people__identity { flex: 1 1 16rem; min-width: 0; }
.case-people__head h2 { font-size: 1.05rem; font-weight: 650; overflow-wrap: anywhere; }
.case-people__actions { display: flex; align-items: center; gap: 4px; }
.case-people__role {
  display: flex; align-items: center; gap: 5px; max-width: 100%; padding: 2px 6px; margin-left: -6px; border-radius: 6px;
  color: var(--ink); font-size: .78rem; font-weight: 600; line-height: 1.4; text-align: start;
}
.case-people__role span { min-width: 0; white-space: normal; overflow-wrap: anywhere; }
.case-people__role--tile span { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.case-people__role.is-empty { color: var(--pm-muted); font-weight: 450; }
.case-people__role:hover { background: var(--pm-list-hover); }
.case-people__role:focus-visible { outline: 2px solid var(--pm-accent); outline-offset: -1px; }
</style>
