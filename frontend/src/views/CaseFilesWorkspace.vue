<template>
  <section class="cases" aria-label="Dossiers">
    <CaseFileDetail v-if="fileId" :key="fileId" :file-id="fileId" :items="items"
      :category-names="categoryNames" :revision="revision" @edit="edit" @open="openFile"
      @back="openFile(null)" @updated="syncRow" @open-note="emit('open-note', $event)" />
    <template v-else>
    <PmListHeader v-model:search="filters.search" v-model:view-mode="mode" title="Dossiers"
      :search-disabled="!items.length" :view-modes="modes" search-label="Dossiers durchsuchen" search-placeholder="Dossiers durchsuchen …">
      <template v-if="items.length" #actions>
        <div class="case-status" role="group" aria-label="Dossierstatus">
          <button v-for="tab in tabs" :key="tab.value" type="button" :aria-pressed="filters.state === tab.value"
            @click="filters.state = tab.value">{{ tab.title }} <span>{{ tab.count }}</span></button>
        </div>
        <v-menu location="bottom end" :offset="8" :close-on-content-click="false">
          <template #activator="{ props }">
            <v-btn v-bind="props" class="pm-header-icon-btn" icon color="primary"
              :variant="customized ? 'flat' : 'tonal'" :title="menuLabel" :aria-label="menuLabel">
              <v-icon size="20">mdi-tune-variant</v-icon>
            </v-btn>
          </template>
          <v-card class="case-options" width="310" max-width="calc(100vw - 24px)" rounded="lg">
            <div class="d-flex align-center justify-space-between">
              <strong>Filter &amp; Sortierung</strong>
              <v-btn size="small" variant="text" color="primary" :disabled="!customized"
                @click="resetOptions">Zurücksetzen</v-btn>
            </div>
            <v-select v-model="filters.state" :items="tabs" label="Status" density="compact"
              :item-title="tab => tab.title + ' (' + tab.count + ')'" variant="outlined" hide-details />
            <v-select v-model="filters.category" :items="categories" placeholder="Alle Kategorien" persistent-placeholder
              label="Kategorie" clearable density="compact" variant="outlined" hide-details />
            <v-select v-model="filters.sort" :items="sorts" label="Sortierung" density="compact" variant="outlined" hide-details />
            <v-switch v-model="filters.grouped" label="Nach Kategorie gruppieren" color="primary" density="compact" hide-details />
          </v-card>
        </v-menu>
      </template>
      <template v-if="categories.length" #create>
        <CaseFileCreate ref="creator" :categories="categories" :initial-category="filters.category"
          @created="created" @closed="focusCreated" />
      </template>
    </PmListHeader>
    <div ref="directory" class="directory">
      <div v-if="loading" class="center" role="status"><v-progress-circular indeterminate size="24" aria-label="Laden" /></div>
      <PmEmptyState v-else-if="loadError" icon="mdi-information-outline" title="Dossiers nicht verfügbar" :subtitle="loadError">
        <v-btn variant="text" color="primary" @click="load">Erneut versuchen</v-btn>
      </PmEmptyState>
      <CaseFileWelcome v-else-if="!items.length" :categories="categories" @create="(anchor, category) => creator?.open(anchor, category)" />
      <PmEmptyState v-else-if="!groups.length" icon="mdi-folder-search-outline" title="Keine passenden Dossiers">
        <v-btn variant="text" @click="resetFilters">Filter zurücksetzen</v-btn>
      </PmEmptyState>
      <section v-for="group in groups" :key="group.title" class="collection">
        <h2 v-if="group.title">{{ group.title }} <span>{{ group.rows.length }}</span></h2>
        <div :class="['records', mode]">
          <article v-for="item in group.rows" :key="item.id" class="record" :style="{ '--accent': item.color }">
            <button type="button" class="open" :data-file-id="item.id" @click="openFile(item.id)" :aria-label="item.title + ' öffnen'">
              <span class="badge"><v-icon :icon="item.icon" size="23" /></span>
              <span class="identity">
                <small>{{ categoryNames.get(item.category) }}</small>
                <strong>{{ item.title }}</strong>
              </span>
              <span class="state" :class="{ closed: item.closed }">{{ item.closed ? 'Abgeschlossen' : 'Aktiv' }}</span>
              <span v-if="item.description" class="description">{{ item.description }}</span>
              <span class="metrics">
                <span><v-icon size="16">mdi-file-document-outline</v-icon> {{ item.document_count }} {{ item.document_count === 1 ? 'Dokument' : 'Dokumente' }}</span>
                <span><v-icon size="16">mdi-account-group-outline</v-icon> {{ item.participant_count }} Beteiligte</span>
                <span v-if="item.event_count">{{ item.event_count }} {{ item.event_count === 1 ? 'Ereignis' : 'Ereignisse' }}</span>
              </span>
              <span class="dates">{{ period(item) }}</span>
            </button>
            <v-menu>
              <template #activator="{ props }">
                <v-btn v-bind="props" class="options" icon="mdi-dots-horizontal" variant="text" size="small"
                  :aria-label="'Aktionen für ' + item.title" />
              </template>
              <v-list density="compact" class="pm-menu">
                <v-list-item prepend-icon="mdi-pencil-outline" title="Bearbeiten" @click="edit(item)" />
                <v-list-item prepend-icon="mdi-delete-outline" title="Löschen" base-color="error" @click="confirmDelete(item)" />
              </v-list>
            </v-menu>
          </article>
        </div>
      </section>
    </div>

    </template>
    <BaseDialog v-model="editor" title="Dossier bearbeiten"
      side-panel width="min(480px, 100vw)" max-width="100%" :icon="draft.icon" :loading="saving" :persistent="saving"
      primary-text="Speichern" :primary-disabled="!draft.title.trim() || invalidPeriod" @primary="save">
      <div class="fields">
        <v-text-field v-model="draft.title" label="Bezeichnung" placeholder="z. B. Wohnung Auberg" maxlength="160"
          variant="outlined" density="comfortable" hide-details @keydown.enter.prevent="save" />
        <div class="pair">
          <v-select :model-value="draft.category" :items="categories" label="Kategorie" variant="outlined"
            density="comfortable" hide-details @update:model-value="chooseCategory" />
          <v-select v-model="draft.closed" :items="statuses" label="Status" variant="outlined" density="comfortable" hide-details />
        </div>
        <v-textarea v-model="draft.description" label="Beschreibung" rows="3" maxlength="10000" variant="outlined" hide-details />
        <div class="pair">
          <v-text-field v-model="draft.starts_on" type="date" label="Beginn" clearable density="comfortable" variant="outlined" hide-details />
          <v-text-field v-model="draft.ends_on" type="date" label="Ende" clearable density="comfortable" variant="outlined" hide-details />
        </div>
        <small :class="{ warning: invalidPeriod }">{{ invalidPeriod ? 'Das Ende liegt vor dem Beginn.' : 'Leere Datumsfelder werden aus Dokumenten und Ereignissen abgeleitet.' }}</small>
        <v-select v-if="parents.length" v-model="draft.parent_id" :items="parents" item-value="id" clearable
          label="Übergeordnetes Dossier" variant="outlined" density="comfortable" hide-details />
        <fieldset><legend>Symbol</legend>
          <button v-for="c in categories" :key="c.value" type="button" :aria-label="c.title" :title="c.title"
            :aria-pressed="draft.icon === c.icon" @click="draft.icon = c.icon"><v-icon size="20" :icon="c.icon" /></button>
        </fieldset>
        <fieldset><legend>Akzentfarbe</legend>
          <button v-for="c in categories" :key="c.value" type="button" :aria-label="'Farbe ' + c.color"
            :aria-pressed="draft.color === c.color" @click="draft.color = c.color"><span :style="{background: c.color}" /></button>
        </fieldset>
        <small v-if="error" class="warning" role="alert">{{ error }}</small>
      </div>
    </BaseDialog>
    <BaseDialog v-model="deleting" title="Dossier löschen?" variant="destructive" primary-text="Löschen"
      :persistent="saving" :loading="saving" @primary="remove">
      <p>„{{ target?.title }}“ und seine Ereignisse werden gelöscht. Dokumente, Notizen, Kontakte und untergeordnete Dossiers bleiben erhalten.</p>
      <p v-if="error" role="alert" class="warning">{{ error }}</p>
    </BaseDialog>
  </section>
</template>

<script setup>
import { computed, nextTick, onMounted, reactive, ref } from 'vue';
import { apiGet, apiPut, apiDelete } from '../api/client.js';
import { groupFiles, possibleParents, period } from '../utils/caseFiles.js';
import { useRoute, useRouter } from 'vue-router';
import { useSidebarStore } from '../stores/sidebar.js';
import CaseFileWelcome from '../components/CaseFileWelcome.vue';
import CaseFileCreate from '../components/CaseFileCreate.vue';
import CaseFileDetail from '../components/CaseFileDetail.vue';
import PmListHeader from '../components/PmListHeader.vue';
import PmEmptyState from '../components/PmEmptyState.vue';
import BaseDialog from '../components/BaseDialog.vue';

const emit = defineEmits(['open-note']);
const route = useRoute();
const router = useRouter();
const fileId = computed(() => route.params.fileId);
const revision = ref(0);
function openFile(id) {
  router.push({ name: 'case-files', params: { fileId: id || '' } });
}
function syncRow({ links, events, ...row }) {
  items.value = items.value.map(item => item.id === row.id ? row : item);
}
const base = '/api/case-files';
const items = ref([]);
const sidebar = useSidebarStore();
function updateTotal() {
  sidebar.sidebarCounts.case_files_total = items.value.length;
  sidebar.scheduleCounts();
}
const categories = ref([]);
const categoryNames = computed(() => new Map(categories.value.map(c => [c.value, c.title])));
const loading = ref(true);
const loadError = ref('');
const saving = ref(false);
const error = ref('');
const editor = ref(false);
const creator = ref(null);
const directory = ref(null);
let createdId;
function created(row) {
  createdId = row.id;
  items.value = [row, ...items.value];
  updateTotal();
  if (!groups.value.some(group => group.rows.some(item => item.id === row.id))) resetFilters();
}
async function focusCreated() {
  await nextTick();
  if (!createdId) return;
  const button = directory.value?.querySelector('[data-file-id="' + CSS.escape(createdId) + '"]');
  createdId = null;
  button?.scrollIntoView({ block: 'nearest' });
  button?.focus({ preventScroll: true });
}
const deleting = ref(false);
const target = ref(null);
const editingId = ref(null);
const draft = ref({ title: '' });
const parents = computed(() => possibleParents(items.value, editingId.value));
const invalidPeriod = computed(() => !!(draft.value.starts_on && draft.value.ends_on && draft.value.starts_on > draft.value.ends_on));
const mode = ref('cards');
const modes = [{ value: 'cards', label: 'Karten', icon: 'mdi-view-grid-outline' },
  { value: 'list', label: 'Liste', icon: 'mdi-view-list-outline' }];
const statuses = [{ value: false, title: 'Aktiv' }, { value: true, title: 'Abgeschlossen' }];
const sorts = [{ value: 'updated', title: 'Zuletzt geändert' }, { value: 'name', title: 'Name A–Z' }];
const filters = reactive({ search: '', category: null, state: 'all', grouped: false, sort: 'updated' });
const customized = computed(() => Boolean(filters.category || filters.state !== 'all' || filters.grouped || filters.sort !== 'updated'));
const menuLabel = computed(() => customized.value ? 'Filter und Sortierung angepasst' : 'Filter und Sortierung');
function resetOptions() { Object.assign(filters, { category: null, state: 'all', grouped: false, sort: 'updated' }); }
const groups = computed(() => groupFiles(items.value, categories.value, filters));
const tabs = computed(() => {
  const closed = items.value.filter(item => item.closed).length;
  return [{ title: 'Alle', value: 'all', count: items.value.length },
    { title: 'Aktiv', value: 'active', count: items.value.length - closed },
    { title: 'Abgeschlossen', value: 'closed', count: closed }];
});
function resetFilters() { Object.assign(filters, { search: '', category: null, state: 'all' }); }
async function load() {
  loading.value = true;
  loadError.value = '';
  try {
    const data = await apiGet(base);
    categories.value = data.categories;
    items.value = data.items;
    sidebar.sidebarCounts.case_files_total = items.value.length;
  } catch (e) { loadError.value = e.message; }
  finally { loading.value = false; }
}
function edit(row) {
  editingId.value = row.id;
  const { title, description, category, icon, color, parent_id, closed, starts_on, ends_on } = row;
  draft.value = { title, description, category, icon, color, parent_id, closed, starts_on, ends_on };
  error.value = '';
  editor.value = true;
}
function chooseCategory(value) {
  const old = categories.value.find(c => c.value === draft.value.category);
  const next = categories.value.find(c => c.value === value);
  if (draft.value.icon === old.icon) draft.value.icon = next.icon;
  if (draft.value.color === old.color) draft.value.color = next.color;
  draft.value.category = value;
}
function confirmDelete(row) {
  target.value = row;
  error.value = '';
  deleting.value = true;
}
async function mutate(action) {
  if (saving.value) return;
  saving.value = true;
  error.value = '';
  try { await action(); }
  catch (e) { error.value = e.message; }
  finally { saving.value = false; }
}
function save() {
  if (!draft.value.title.trim() || invalidPeriod.value) return;
  return mutate(async () => {
    const body = { ...draft.value, starts_on: draft.value.starts_on || null, ends_on: draft.value.ends_on || null };
    const row = await apiPut(base + '/' + editingId.value, body);
    items.value = [row, ...items.value.filter(item => item.id !== row.id)];
    if (!groups.value.some(group => group.rows.some(item => item.id === row.id))) resetFilters();
    if (fileId.value) revision.value++;
    editor.value = false;
  });
}
function remove() {
  return mutate(async () => {
    const id = target.value.id;
    await apiDelete(base + '/' + id);
    items.value = items.value.filter(row => row.id !== id);
    updateTotal();
    for (const item of items.value) if (item.parent_id === id) item.parent_id = null;
    deleting.value = false;
    if (!items.value.length) resetFilters();
  });
}
onMounted(load);
</script>

<style scoped>
.cases {
  --line: rgba(var(--v-theme-on-surface), .10);
  --muted: rgba(var(--v-theme-on-surface), .68);
  display: flex; flex-direction: column; min-height: 0; container-type: inline-size;
}
.cases :deep(.pm-list-header) { justify-content: flex-start; }
.cases :deep(.pm-list-header__title) { flex-shrink: 0; }
.cases :deep(.pm-searchbar--header) { max-width: 420px; min-width: 0; }
.cases :deep(.pm-list-header__actions) { margin-left: auto; }
.case-status { display: none; }
@container (min-width: 880px) {
  .case-status {
    display: flex; padding: 3px; margin-right: 10px; gap: 2px; border-radius: 11px;
    background: rgba(var(--v-theme-on-surface), .055);
  }
  .case-status button {
    display: flex; align-items: center; gap: 7px; padding: 0 clamp(10px, 1.2cqw, 18px);
    height: 30px; border-radius: 8px; color: var(--muted); font-size: .83rem; font-weight: 550;
  }
  .case-status span { font-size: .76rem; font-variant-numeric: tabular-nums; }
  .case-status button:hover { color: rgb(var(--v-theme-on-surface)); }
  .case-status button[aria-pressed=true] {
    color: rgb(var(--v-theme-primary)); background: rgb(var(--v-theme-surface)); box-shadow: 0 1px 5px #101c321a;
  }
}
/* Titel und Aktionen lassen ab 450 px genug Platz für die aktive Suche. */
@container (min-width: 450px) {
  .cases :deep(.pm-list-header--search-focused .pm-list-header__title) {
    max-width: 40% !important;
    opacity: 1;
    margin-right: 14px;
    pointer-events: auto;
  }
}
@container (max-width: 350px) {
  .cases :deep(.pm-list-header__title) { display: none; }
}
.case-options { display: grid; gap: 16px; padding: 14px 16px; font-size: .9rem; }
.metrics, .metrics span, .collection h2 { display: flex; align-items: center; }
.collection h2 span { padding-left: 5px; font-variant-numeric: tabular-nums; font-size: .77rem; opacity: .8; }
.directory { display: block; overflow-anchor: none; overflow: auto; min-height: 0; flex: 1; padding: clamp(14px, 2.3cqw, 32px); scrollbar-width: thin; }
.directory > .pm-empty-state, .center { min-height: 100%; }
.center, .badge { display: grid; place-items: center; }
.collection + .collection { margin-top: 28px; }
.collection h2 { font-size: .94rem; font-weight: 600; margin-bottom: 12px; gap: 5px; }
.collection h2::after { content: ''; height: 1px; background: var(--line); flex: 1; margin-left: 10px; }
.cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 318px), 1fr)); gap: 16px; }
.record { position: relative; border: 1px solid var(--line); background: rgb(var(--v-theme-surface)); min-width: 0; }
.cards .record {
  border-radius: 18px; box-shadow: 0 3px 12px #11224006;
  background: linear-gradient(135deg, color-mix(in srgb, var(--accent) 7%, transparent), transparent 58%), rgb(var(--v-theme-surface));
}
.open {
  display: grid; width: 100%; height: 100%; padding: 19px; gap: 12px;
  grid-template-columns: auto minmax(0, 1fr) auto; align-items: center;
  text-align: left; border-radius: inherit; color: inherit;
}
.cards .open { grid-template-rows: auto 1fr auto auto; min-height: 194px; }
.record:hover, .record:focus-within { border-color: color-mix(in srgb, var(--accent) 58%, transparent); }
.badge {
  width: 44px; height: 44px; border-radius: 13px;
  background: color-mix(in srgb, var(--accent) 13%, transparent);
  color: color-mix(in srgb, var(--accent) 80%, rgb(var(--v-theme-on-surface)));
}
.identity { min-width: 0; grid-column: 2 / -1; padding-right: 32px; }
.identity small, .identity strong { display: block; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.identity small, .state, .dates, .metrics { color: var(--muted); font-size: .76rem; }
.identity strong { font-weight: 620; font-size: 1.03rem; margin-top: 2px; }
.description { grid-column: 1 / -1; grid-row: 2; align-self: start; color: var(--muted); font-size: .88rem;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; overflow-wrap: anywhere; }
.state { grid-column: 3; grid-row: 4; display: flex; align-items: center; gap: 6px; }
.state::before { content: ''; width: 7px; height: 7px; border-radius: 50%; background: #2da47b; }
.state.closed::before { background: currentColor; }
.metrics { grid-column: 1 / -1; grid-row: 3; gap: 8px 14px; flex-wrap: wrap; padding-top: 10px; border-top: 1px solid var(--line); }
.metrics span { gap: 5px; }
.dates { grid-column: 1 / 3; grid-row: 4; }
.record .options { position: absolute; right: 10px; top: 16px; color: var(--muted); }
.list .record { border-radius: 12px; margin-bottom: 5px; }
.list .open { min-height: 70px; padding: 10px 52px 10px 14px; grid-template-columns: auto minmax(0, 1fr) minmax(150px, 25%) 170px 106px; }
.list .identity, .list .metrics, .list .dates, .list .state { grid-area: auto; }
.list .identity { padding: 0; }
.list .metrics { border: 0; padding: 0; }
.list .description { display: none; }
.list .state { order: 2; }
.fields { display: grid; grid-template-columns: minmax(0, 1fr); gap: 16px; padding-top: 6px; }
.pair { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.fields small { margin-top: -9px; }
.warning { color: rgb(var(--v-theme-error)); }
fieldset { border: 0; min-width: 0; display: grid; grid-template-columns: repeat(8, minmax(0, 1fr)); gap: 5px 0; }
legend { font-size: .8rem; margin-bottom: 4px; }
fieldset button { display: grid; place-items: center; width: min(100%, 38px); height: 36px; border-radius: 9px; }
fieldset span { width: 18px; height: 18px; border-radius: 50%; }
fieldset button:hover { background: rgba(var(--v-theme-on-surface), .07); }
fieldset button[aria-pressed=true] { box-shadow: inset 0 0 0 2px rgb(var(--v-theme-primary)); }
@container (max-width: 900px) {
  .list .open { grid-template-columns: auto minmax(0, 1fr) auto; gap: 4px 10px; }
  .list .dates { grid-column: 2; }
  .list .metrics { display: none; }
  .list .state { grid-column: 3; grid-row: 1; }
}
@container (max-width: 640px) {
  .list .state { grid-row: 2; }
  .list .open { padding-right: 40px; }
  .cards .open { padding: 14px; }
}
@media (max-width: 520px) { .pair { grid-template-columns: minmax(0, 1fr); } }
</style>
