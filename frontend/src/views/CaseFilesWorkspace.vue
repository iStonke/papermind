<template>
  <section class="cases" aria-label="Dossiers">
    <CaseFileDetail v-if="fileId" :key="fileId" :file-id="fileId" :items="items"
      :category-names="categoryNames" :revision="revision" @edit="edit" @open="openFile"
      @back="openFile(null)" @updated="syncRow" @favorite="({ id, value }) => setFavorite(id, value)"
      @open-note="emit('open-note', $event)" @open-document="emit('open-document', $event)" />
    <template v-else>
    <PmListHeader v-model:search="filters.search" v-model:view-mode="mode" title="Dossiers"
      :search-disabled="!items.length" :view-modes="modes" search-label="Dossiers durchsuchen" search-placeholder="Dossiers durchsuchen …">
      <template v-if="items.length" #actions>
        <div class="case-status" role="group" aria-label="Dossierstatus">
          <button v-for="tab in tabs" :key="tab.value" type="button" :aria-pressed="filters.state === tab.value"
            @click="filters.state = tab.value">{{ tab.title }} <span>{{ tab.count }}</span></button>
        </div>
        <div v-if="favoriteCount || automaticCount" class="case-quick" role="group" aria-label="Schnellfilter">
          <button v-if="favoriteCount" type="button" :aria-pressed="filters.favorites" title="Nur Favoriten"
            @click="filters.favorites = !filters.favorites"><v-icon size="15">mdi-star-outline</v-icon> {{ favoriteCount }}</button>
          <button v-if="automaticCount" type="button" :aria-pressed="filters.kind === 'auto'" title="Nur automatische Dossiers"
            @click="filters.kind = filters.kind === 'auto' ? 'all' : 'auto'"><v-icon size="15">mdi-auto-fix</v-icon> {{ automaticCount }}</button>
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
            <v-select v-model="filters.kind" :items="kinds" label="Zuordnung" density="compact" variant="outlined" hide-details />
            <v-select v-model="filters.sort" :items="sorts" label="Sortierung" density="compact" variant="outlined" hide-details />
            <v-select v-model="filters.grouped" :items="groupings" label="Gruppierung" density="compact" variant="outlined" hide-details />
            <v-switch v-model="filters.favorites" label="Nur Favoriten" color="primary" density="compact" hide-details />
            <template v-if="adoption?.retired && !adoption.active">
              <v-divider />
              <v-btn variant="text" size="small" prepend-icon="mdi-folder-arrow-right-outline" class="justify-start"
                @click="adoptionRef?.restore()">Alte Ordner wieder einblenden</v-btn>
            </template>
          </v-card>
        </v-menu>
      </template>
      <template v-if="categories.length" #create>
        <CaseFileCreate ref="creator" :categories="categories" :initial-category="filters.category"
          @created="created" @closed="focusCreated" />
      </template>
    </PmListHeader>
    <div ref="directory" class="directory">
      <CaseFileAdoption ref="adoptionRef" />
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
          <article v-for="item in group.rows" :key="item.id" class="record"
            :class="{ favorite: item.is_favorite, nested: item.depth > 0 }"
            :style="{ '--accent': item.color, '--depth': item.depth || 0 }" @contextmenu="openMenu(item, $event)">
            <button type="button" class="open" :data-file-id="item.id" @click="openFile(item.id)" :aria-label="item.title + ' öffnen'">
              <span class="badge"><v-icon :icon="item.icon" :size="mode === 'compact' ? 17 : 23" /></span>
              <span class="identity">
                <small>
                  <span v-if="item.depth" class="branch" aria-hidden="true">↳ </span>{{ categoryNames.get(item.category) }}<template
                    v-if="item.parent_id && !item.depth && parentTitles.get(item.parent_id)"> · in {{ parentTitles.get(item.parent_id) }}</template>
                  <v-icon v-if="item.rules_enabled" class="auto" size="13" aria-label="Automatische Zuordnung aktiv"
                    title="Automatische Zuordnung aktiv">mdi-auto-fix</v-icon>
                </small>
                <strong>{{ item.title }}<v-icon v-if="item.rules_enabled && mode === 'compact'" class="auto" size="13"
                  aria-label="Automatische Zuordnung aktiv" title="Automatische Zuordnung aktiv">mdi-auto-fix</v-icon></strong>
              </span>
              <span class="state" :class="{ closed: item.closed }">{{ item.closed ? 'Abgeschlossen' : 'Aktiv' }}</span>
              <span v-if="item.description || item.previews?.length" class="body">
                <span v-if="item.description" class="description">{{ item.description }}</span>
                <span v-else class="description muted">{{ latestLabel(item) }}</span>
                <span v-if="item.previews?.length" class="stack" aria-hidden="true">
                  <CaseFilePaper v-for="doc in item.previews" :id="doc.document_id" :key="doc.document_id" :title="doc.title" />
                </span>
              </span>
              <span class="metrics">
                <span><v-icon size="16">mdi-file-document-outline</v-icon> {{ item.document_count }} {{ mode === 'compact' ? '' : item.document_count === 1 ? 'Dokument' : 'Dokumente' }}</span>
                <span v-if="mode !== 'compact'"><v-icon size="16">mdi-account-group-outline</v-icon> {{ item.participant_count }} Beteiligte</span>
                <span v-if="item.event_count && mode !== 'compact'">{{ item.event_count }} {{ item.event_count === 1 ? 'Ereignis' : 'Ereignisse' }}</span>
              </span>
              <span class="dates">{{ period(item) }}</span>
            </button>
            <v-btn class="star" :icon="item.is_favorite ? 'mdi-star' : 'mdi-star-outline'" variant="text" size="small"
              :aria-pressed="!!item.is_favorite" :aria-label="(item.is_favorite ? 'Favorit entfernen: ' : 'Als Favorit markieren: ') + item.title"
              @click="setFavorite(item.id, !item.is_favorite)" />
            <v-btn class="options" icon="mdi-dots-horizontal" variant="text" size="small"
              :aria-label="'Aktionen für ' + item.title" @click="openMenu(item, $event)" />
          </article>
        </div>
      </section>
    </div>
    <v-menu v-model="menu.open" :target="menu.target" location="bottom end" :offset="4">
      <v-list v-if="menu.item" density="compact" class="pm-menu" min-width="230">
        <v-list-item prepend-icon="mdi-folder-open-outline" title="Öffnen" @click="openFile(menu.item.id)" />
        <v-list-item :prepend-icon="menu.item.is_favorite ? 'mdi-star' : 'mdi-star-outline'"
          :title="menu.item.is_favorite ? 'Aus Favoriten entfernen' : 'Als Favorit markieren'"
          @click="setFavorite(menu.item.id, !menu.item.is_favorite)" />
        <v-divider />
        <v-list-item prepend-icon="mdi-pencil-outline" title="Bearbeiten" @click="edit(menu.item)" />
        <v-list-item prepend-icon="mdi-auto-fix" :title="menu.item.rules_enabled ? 'Regeln bearbeiten' : 'Automatisch zuordnen'"
          @click="edit(menu.item, { automation: true })" />
        <v-list-item :prepend-icon="menu.item.closed ? 'mdi-folder-clock-outline' : 'mdi-archive-outline'"
          :title="menu.item.closed ? 'Wieder aktivieren' : 'Abschließen'" @click="toggleClosed(menu.item)" />
        <v-divider />
        <v-list-item prepend-icon="mdi-delete-outline" title="Löschen" base-color="error" @click="confirmDelete(menu.item)" />
      </v-list>
    </v-menu>

    </template>
    <BaseDialog v-model="editor" title="Dossier bearbeiten"
      side-panel width="min(480px, 100vw)" max-width="100%" :icon="draft.icon" :loading="saving" :persistent="saving"
      primary-text="Speichern" :primary-disabled="!draft.title.trim() || invalidPeriod || !!rulesProblem" @primary="save">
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
        <v-select v-model="draft.default_view" :items="views" label="Beim Öffnen anzeigen"
          variant="outlined" density="comfortable" hide-details />
        <fieldset><legend>Symbol</legend>
          <button v-for="c in categories" :key="c.value" type="button" :aria-label="c.title" :title="c.title"
            :aria-pressed="draft.icon === c.icon" @click="draft.icon = c.icon"><v-icon size="20" :icon="c.icon" /></button>
        </fieldset>
        <fieldset><legend>Akzentfarbe</legend>
          <button v-for="c in categories" :key="c.value" type="button" :aria-label="'Farbe ' + c.color"
            :aria-pressed="draft.color === c.color" @click="draft.color = c.color"><span :style="{background: c.color}" /></button>
        </fieldset>
        <section class="automation" :class="{ expanded: auto.open }">
          <button type="button" class="automation-head" :aria-expanded="auto.open" aria-controls="case-automation"
            @click="auto.open = !auto.open">
            <v-icon size="19">mdi-auto-fix</v-icon>
            <span>Automatische Zuordnung</span>
            <small>{{ automationSummary }}</small>
            <v-icon size="18">{{ auto.open ? 'mdi-chevron-up' : 'mdi-chevron-down' }}</v-icon>
          </button>
          <div v-if="auto.open" id="case-automation" class="automation-body">
            <v-switch v-model="auto.enabled" color="primary" density="compact" hide-details inset
              label="Passende Dokumente automatisch aufnehmen" />
            <p class="hint">Neue und geänderte Dokumente, die die Regeln erfüllen, erscheinen ohne weiteres Zutun im Dossier.
              Manuell zugeordnete Dokumente bleiben unabhängig davon erhalten.</p>
            <template v-if="auto.enabled">
              <div class="match" role="group" aria-label="Trefferlogik">
                <button v-for="option in matchChoices" :key="option.value" type="button"
                  :aria-pressed="auto.matchOp === option.value" @click="setMatch(option.value)">{{ option.title }}</button>
              </div>
              <p v-if="auto.nested && !auto.dirty" class="hint">Diese Regeln enthalten verschachtelte Gruppen. Sie bleiben
                unverändert erhalten, solange du hier nichts änderst.</p>
              <SmartRuleEditor :model-value="auto.rules" stacked :tags="tagStore.tags"
                :categories="categoryStore.categoryNames" :correspondents="correspondentStore.correspondents"
                @update:model-value="setRules">
                <template #footer>
                  <span class="hits" role="status">
                    <v-progress-circular v-if="rulePreview.loading" indeterminate size="12" width="2" />
                    {{ hitLabel }}
                  </span>
                </template>
              </SmartRuleEditor>
              <small v-if="rulePreview.error" class="warning" role="alert">{{ rulePreview.error }}</small>
              <div v-if="rulePreview.items.length" class="matches">
                <h3>Vorschau</h3>
                <div v-for="doc in rulePreview.items" :key="doc.document_id" class="match-row">
                  <v-icon size="17">mdi-file-document-outline</v-icon>
                  <span><b>{{ doc.title }}</b><small>{{ [dateLabel(doc.document_date), doc.sender, doc.manual ? 'auch manuell zugeordnet' : ''].filter(Boolean).join(' · ') }}</small></span>
                  <v-btn icon="mdi-eye-off-outline" size="small" variant="text" :disabled="excluding"
                    :aria-label="'„' + doc.title + '“ ausschließen'" :title="'Ausschließen'" @click="exclude(doc)" />
                </div>
                <small v-if="rulePreview.total > rulePreview.items.length" class="more">
                  und {{ rulePreview.total - rulePreview.items.length }} weitere
                </small>
              </div>
            </template>
            <div v-if="exclusions.length" class="matches">
              <h3>Ausgeschlossene Dokumente <span>{{ exclusions.length }}</span></h3>
              <div v-for="doc in exclusions" :key="doc.document_id" class="match-row">
                <v-icon size="17">mdi-eye-off-outline</v-icon>
                <span><b>{{ doc.title }}</b><small>{{ [dateLabel(doc.document_date), doc.sender].filter(Boolean).join(' · ') }}</small></span>
                <v-btn icon="mdi-undo" size="small" variant="text" :disabled="excluding"
                  :aria-label="'„' + doc.title + '“ wieder aufnehmen'" title="Wieder aufnehmen" @click="restore(doc)" />
              </div>
            </div>
          </div>
        </section>
        <small v-if="rulesProblem && auto.enabled" class="warning" role="alert">{{ rulesProblem }}</small>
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
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue';
import { apiGet, apiPost, apiPut, apiDelete } from '../api/client.js';
import { dateLabel, groupFiles, possibleParents, period } from '../utils/caseFiles.js';
import { buildQueryDefinition, createRule, hasNestedGroups, rulesFromQuery } from '../utils/smartRules.js';
import { useTagStore } from '../stores/tags.js';
import { useCategoryStore } from '../stores/categories.js';
import { useCorrespondentStore } from '../stores/correspondents.js';
import SmartRuleEditor from '../components/SmartRuleEditor.vue';
import { useRoute, useRouter } from 'vue-router';
import { useSidebarStore } from '../stores/sidebar.js';
import { storeToRefs } from 'pinia';
import { useCaseFileStore } from '../stores/caseFiles.js';
import { useNotifications } from '../stores/notifications.js';
import CaseFilePaper from '../components/CaseFilePaper.vue';
import CaseFileAdoption from '../components/CaseFileAdoption.vue';
import CaseFileWelcome from '../components/CaseFileWelcome.vue';
import CaseFileCreate from '../components/CaseFileCreate.vue';
import CaseFileDetail from '../components/CaseFileDetail.vue';
import PmListHeader from '../components/PmListHeader.vue';
import PmEmptyState from '../components/PmEmptyState.vue';
import BaseDialog from '../components/BaseDialog.vue';

const emit = defineEmits(['open-note', 'open-document']);
const route = useRoute();
const router = useRouter();
const fileId = computed(() => route.params.fileId);
const revision = ref(0);
function openFile(id) {
  router.push({ name: 'case-files', params: { fileId: id || '' } });
}
const store = useCaseFileStore();
const { items, categories, adoption } = storeToRefs(store);
const adoptionRef = ref(null);
const { notify } = useNotifications();
function syncRow({ links, events, exclusions, documents_truncated, ...row }) {
  store.upsert(row);
}
// Zurück in der Übersicht: Zähler und Vorschaubilder leise auffrischen.
watch(fileId, (id, previous) => { if (!id && previous) store.load().catch(() => {}); });
const base = '/api/case-files';
const sidebar = useSidebarStore();
function updateTotal() {
  sidebar.sidebarCounts.case_files_total = items.value.length;
  sidebar.scheduleCounts();
}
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
  store.upsert(row);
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
const modes = [{ value: 'cards', label: 'Karten', icon: 'mdi-view-grid-outline' },
  { value: 'list', label: 'Liste', icon: 'mdi-view-list-outline' },
  { value: 'compact', label: 'Kompakt', icon: 'mdi-view-headline' }];
const statuses = [{ value: false, title: 'Aktiv' }, { value: true, title: 'Abgeschlossen' }];
const sorts = [{ value: 'updated', title: 'Zuletzt geändert' }, { value: 'name', title: 'Name A–Z' },
  { value: 'documents', title: 'Meiste Dokumente' }];
const kinds = [{ value: 'all', title: 'Alle Dossiers' }, { value: 'auto', title: 'Mit automatischer Zuordnung' },
  { value: 'manual', title: 'Nur manuell' }];
const groupings = [{ value: 'none', title: 'Keine' }, { value: 'category', title: 'Nach Kategorie' },
  { value: 'automation', title: 'Automatisch / Manuell' }, { value: 'hierarchy', title: 'Nach Haupt- und Unterdossiers' }];
// Ansicht und Filter bleiben über Sitzungen erhalten (ohne Suchbegriff).
const VIEW_KEY = 'pm.caseFiles.view.v1';
const DEFAULTS = { category: null, state: 'all', grouped: 'none', sort: 'updated', kind: 'all', favorites: false };
function restoreView() {
  try {
    const saved = JSON.parse(localStorage.getItem(VIEW_KEY)) || {};
    const filters = { ...DEFAULTS, ...saved.filters };
    // Nicht mehr angebotene Sortierungen (z. B. die frühere eigene Reihenfolge) fallen auf den Standard zurück.
    if (!sorts.some(option => option.value === filters.sort)) filters.sort = DEFAULTS.sort;
    return { mode: modes.some(m => m.value === saved.mode) ? saved.mode : 'cards', filters };
  } catch { return { mode: 'cards', filters: { ...DEFAULTS } }; }
}
const restored = restoreView();
const mode = ref(restored.mode);
const filters = reactive({ search: '', ...restored.filters });
watch(() => [mode.value, { ...filters }], () => {
  const { search, ...rest } = filters;
  try { localStorage.setItem(VIEW_KEY, JSON.stringify({ mode: mode.value, filters: rest })); } catch { /* optional */ }
}, { deep: true });
const customized = computed(() => Object.entries(DEFAULTS).some(([key, value]) => filters[key] !== value));
const menuLabel = computed(() => customized.value ? 'Filter und Sortierung angepasst' : 'Filter und Sortierung');
function resetOptions() { Object.assign(filters, DEFAULTS); }
const favoriteCount = computed(() => items.value.filter(item => item.is_favorite).length);
const automaticCount = computed(() => items.value.filter(item => item.rules_enabled).length);
const parentTitles = computed(() => new Map(items.value.map(item => [item.id, item.title])));
function latestLabel(item) {
  const doc = item.previews?.[0];
  return doc ? 'Zuletzt: ' + doc.title : '';
}
const menu = ref({ open: false, target: null, item: null });
function openMenu(item, event) {
  event.preventDefault();
  const target = event.type === 'contextmenu' ? [event.clientX, event.clientY] : event.currentTarget;
  menu.value = { open: true, target, item };
}
async function setFavorite(id, value) {
  try { await store.setFavorite(id, value); }
  catch (e) { notify({ type: 'error', message: e.message || 'Favorit konnte nicht gespeichert werden.' }); }
  if (fileId.value === id) revision.value++;
}
async function toggleClosed(item) {
  const { title, description, category, icon, color, parent_id, closed, starts_on, ends_on } = item;
  try {
    store.upsert(await apiPut(base + '/' + item.id,
      { title, description, category, icon, color, parent_id, closed: !closed, starts_on, ends_on }));
  } catch (e) { notify({ type: 'error', message: e.message || 'Status konnte nicht geändert werden.' }); }
}
const groups = computed(() => groupFiles(items.value, categories.value, filters));
const tabs = computed(() => {
  const closed = items.value.filter(item => item.closed).length;
  return [{ title: 'Alle', value: 'all', count: items.value.length },
    { title: 'Aktiv', value: 'active', count: items.value.length - closed },
    { title: 'Abgeschlossen', value: 'closed', count: closed }];
});
function resetFilters() { Object.assign(filters, { search: '', category: null, state: 'all', kind: 'all', favorites: false }); }
async function load() {
  loading.value = true;
  loadError.value = '';
  try {
    await store.load();
    sidebar.sidebarCounts.case_files_total = items.value.length;
  } catch (e) { loadError.value = e.message; }
  finally { loading.value = false; }
}
function edit(row, { automation = false, addRule = false } = {}) {
  editingId.value = row.id;
  const { title, description, category, icon, color, parent_id, closed, starts_on, ends_on, default_view } = row;
  draft.value = { title, description, category, icon, color, parent_id, closed, starts_on, ends_on,
    default_view: default_view || 'overview' };
  const hydrated = rulesFromQuery(row.rules_json);
  Object.assign(auto, { open: automation || !!row.rules_enabled, enabled: !!row.rules_enabled, matchOp: hydrated.matchOp,
    rules: hydrated.rules, stored: row.rules_json || null, nested: hasNestedGroups(row.rules_json), dirty: false });
  if (addRule) {
    // Ohne Regeln startet die Automatik mit ihrer leeren Startregel; sonst kommt eine weitere dazu.
    // Verschachtelte Regeln bleiben unangetastet, bis man sie hier selbst ändert.
    if (!auto.enabled) auto.enabled = true;
    else if (!auto.nested) Object.assign(auto, { rules: [...auto.rules, createRule()], dirty: true });
  }
  Object.assign(rulePreview, { loading: false, total: null, excluded: 0, manual: 0, items: [], error: '' });
  exclusions.value = [];
  exclusionsChanged = false;
  error.value = '';
  editor.value = true;
  if (automation) nextTick(() => setTimeout(() => document.querySelector('#case-automation')
    ?.closest('section')?.scrollIntoView({ block: 'start', behavior: 'smooth' }), 250));
  loadRuleSources();
  loadExclusions(row.id);
}

// Automatische Zuordnung: Regeln im Format der intelligenten Ordner.
const tagStore = useTagStore();
const categoryStore = useCategoryStore();
const correspondentStore = useCorrespondentStore();
const views = [{ value: 'overview', title: 'Überblick' }, { value: 'timeline', title: 'Chronologie' },
  { value: 'docs', title: 'Dokumente' }, { value: 'people', title: 'Beteiligte' }, { value: 'notes', title: 'Notizen' }];
const matchChoices = [{ value: 'AND', title: 'Alle Regeln erfüllt' }, { value: 'OR', title: 'Mindestens eine Regel' }];
const auto = reactive({ open: false, enabled: false, matchOp: 'AND', rules: [], stored: null, nested: false, dirty: false });
const rulePreview = reactive({ loading: false, total: null, excluded: 0, manual: 0, items: [], error: '' });
const exclusions = ref([]);
const excluding = ref(false);
let exclusionsChanged = false;
function loadRuleSources() {
  if (!tagStore.tags.length) tagStore.fetchTags().catch(() => {});
  categoryStore.ensureLoaded().catch(() => {});
  correspondentStore.ensureLoaded().catch(() => {});
}
function setRules(rules) { auto.rules = rules; auto.dirty = true; }
function setMatch(op) {
  if (auto.matchOp === op) return;
  auto.matchOp = op;
  auto.dirty = true;
}
// Unveränderte (ggf. verschachtelte) Regeln werden so gespeichert, wie sie sind.
const ruleQuery = computed(() => {
  if (!auto.dirty && auto.stored) return { query: auto.stored };
  try { return { query: buildQueryDefinition(auto.matchOp, auto.rules) }; }
  catch (e) { return { problem: e.message }; }
});
const rulesProblem = computed(() => auto.enabled ? ruleQuery.value.problem || '' : '');
const hitLabel = computed(() => {
  if (rulePreview.total == null) return rulePreview.loading ? 'Treffer werden gezählt …' : '';
  const hits = rulePreview.total === 1 ? '1 Treffer' : rulePreview.total + ' Treffer';
  return rulePreview.excluded ? hits + ' · ' + rulePreview.excluded + ' ausgeschlossen' : hits;
});
const automationSummary = computed(() => {
  if (!auto.enabled) return 'Aus';
  if (rulePreview.total == null) return 'Aktiv';
  return 'Aktiv · ' + (rulePreview.total === 1 ? '1 Treffer' : rulePreview.total + ' Treffer');
});
let previewTimer;
let previewController;
async function runPreview() {
  previewController?.abort();
  const query = ruleQuery.value.query;
  if (!editor.value || !auto.enabled || !query) {
    Object.assign(rulePreview, { loading: false, total: null, items: [], error: '' });
    return;
  }
  const controller = new AbortController();
  previewController = controller;
  rulePreview.loading = true;
  try {
    const data = await apiPost(base + '/' + editingId.value + '/rules/preview', { rules_json: query, limit: 6 },
      { signal: controller.signal });
    if (controller.signal.aborted) return;
    Object.assign(rulePreview, { total: data.total, excluded: data.excluded, manual: data.manual, items: data.items, error: '' });
  } catch (e) {
    if (!controller.signal.aborted) Object.assign(rulePreview, { total: null, items: [], error: e.message });
  } finally {
    if (!controller.signal.aborted) rulePreview.loading = false;
  }
}
watch(() => [editor.value, auto.enabled, ruleQuery.value], () => {
  clearTimeout(previewTimer);
  previewTimer = setTimeout(runPreview, 300);
});
async function loadExclusions(id) {
  try {
    const data = await apiGet(base + '/' + id + '/exclusions');
    if (editingId.value === id) exclusions.value = data.items;
  } catch { /* Die Liste ist optional; Speichern bleibt möglich. */ }
}
async function changeExclusion(run) {
  if (excluding.value) return;
  excluding.value = true;
  rulePreview.error = '';
  try {
    await run();
    exclusionsChanged = true;
    await Promise.all([loadExclusions(editingId.value), runPreview()]);
  } catch (e) { rulePreview.error = e.message; }
  finally { excluding.value = false; }
}
function exclude(doc) {
  return changeExclusion(() => apiPost(base + '/' + editingId.value + '/exclusions', { document_id: doc.document_id }));
}
function restore(doc) {
  return changeExclusion(() => apiDelete(base + '/' + editingId.value + '/exclusions/' + doc.document_id));
}
// Ausschlüsse wirken sofort; nach dem Schließen Zähler und Detail auffrischen.
watch(editor, async open => {
  if (open || !exclusionsChanged) return;
  exclusionsChanged = false;
  if (fileId.value) revision.value++;
  store.load().catch(() => { /* Anzeige bleibt beim letzten Stand. */ });
});
onBeforeUnmount(() => { clearTimeout(previewTimer); previewController?.abort(); });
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
    if (rulesProblem.value) return;
    const body = { ...draft.value, starts_on: draft.value.starts_on || null, ends_on: draft.value.ends_on || null,
      rules_enabled: auto.enabled };
    if (auto.dirty && ruleQuery.value.query) body.rules_json = ruleQuery.value.query;
    const row = await apiPut(base + '/' + editingId.value, body);
    store.upsert(row);
    // Regeländerungen verschieben Vorschaubilder; die Antwort enthält sie nicht.
    store.scheduleRefresh(0);
    if (!groups.value.some(group => group.rows.some(item => item.id === row.id))) resetFilters();
    if (fileId.value) revision.value++;
    editor.value = false;
  });
}
function remove() {
  return mutate(async () => {
    const id = target.value.id;
    await apiDelete(base + '/' + id);
    store.remove(id);
    updateTotal();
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
.identity { min-width: 0; grid-column: 2 / -1; padding-right: 64px; }
.identity .auto { margin-left: 5px; vertical-align: -2px; color: color-mix(in srgb, var(--accent) 75%, rgb(var(--v-theme-on-surface))); }
.branch { color: var(--muted); }
.identity small, .identity strong { display: block; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.identity small, .state, .dates, .metrics { color: var(--muted); font-size: .76rem; }
.identity strong { font-weight: 620; font-size: 1.03rem; margin-top: 2px; }
.body { grid-column: 1 / -1; grid-row: 2; align-self: stretch; display: flex; align-items: flex-start; gap: 14px; min-width: 0; }
.description.muted { font-style: italic; opacity: .85; }
/* Neueste Dokumente als leicht gefächerter Stapel. */
.stack { display: flex; margin-left: auto; padding: 2px 6px 0 0; }
.stack :deep(.paper) { width: 34px; margin-left: -14px; transform: rotate(calc((var(--i, 0) - 1) * 4deg)); }
.stack :deep(.paper:first-child) { margin-left: 0; z-index: 3; --i: 0; }
.stack :deep(.paper:nth-child(2)) { z-index: 2; --i: 1; }
.stack :deep(.paper:nth-child(3)) { z-index: 1; --i: 2; }
@media (prefers-reduced-motion: no-preference) {
  .stack :deep(.paper) { transition: transform 200ms ease, margin 200ms ease; }
  .record:hover .stack :deep(.paper) { margin-left: -8px; }
  .record:hover .stack :deep(.paper:first-child) { margin-left: 0; }
}
.description { flex: 1; min-width: 0; color: var(--muted); font-size: .88rem;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; overflow-wrap: anywhere; }
.state { grid-column: 3; grid-row: 4; display: flex; align-items: center; gap: 6px; }
.state::before { content: ''; width: 7px; height: 7px; border-radius: 50%; background: #2da47b; }
.state.closed::before { background: currentColor; }
.metrics { grid-column: 1 / -1; grid-row: 3; gap: 8px 14px; flex-wrap: wrap; padding-top: 10px; border-top: 1px solid var(--line); }
.metrics span { gap: 5px; }
.dates { grid-column: 1 / 3; grid-row: 4; }
.record .options { position: absolute; right: 10px; top: 16px; color: var(--muted); }
.record .star { position: absolute; right: 42px; top: 16px; color: var(--muted); opacity: 0; }
.record:is(:hover, :focus-within) .star, .record.favorite .star { opacity: 1; }
.record.favorite .star { color: #d49a1f; }
.case-quick { display: flex; gap: 4px; margin-right: 10px; }
.case-quick button {
  display: inline-flex; align-items: center; gap: 5px; height: 30px; padding: 0 10px; border-radius: 9px;
  color: var(--muted); font-size: .8rem; font-weight: 550; font-variant-numeric: tabular-nums;
  background: rgba(var(--v-theme-on-surface), .055);
}
.case-quick button:hover { color: rgb(var(--v-theme-on-surface)); }
.case-quick button[aria-pressed=true] { color: rgb(var(--v-theme-primary)); background: rgba(var(--v-theme-primary), .12); }
.list .record { border-radius: 12px; margin-bottom: 5px; }
.list .record, .compact .record { margin-left: calc(var(--depth, 0) * 24px); }
.list .open { min-height: 70px; padding: 10px 84px 10px 14px; grid-template-columns: auto minmax(0, 1fr) minmax(150px, 25%) 170px 106px; }
.list .identity, .list .metrics, .list .dates, .list .state { grid-area: auto; }
.list .identity { padding: 0; }
.list .metrics { border: 0; padding: 0; }
.list .body { display: none; }
.compact .record { border-radius: 10px; margin-bottom: 8px; }
.compact .open {
  min-height: 42px; padding: 4px 84px 4px 10px; gap: 10px;
  grid-template-columns: auto minmax(0, 1fr) 90px minmax(120px, 190px) 100px;
}
.compact .identity, .compact .metrics, .compact .dates, .compact .state { grid-area: auto; }
.compact .identity { padding: 0; }
.compact .identity small { display: none; }
.compact .identity strong { font-size: .92rem; margin: 0; }
.compact .badge { width: 30px; height: 30px; border-radius: 9px; }
.compact .metrics { border: 0; padding: 0; }
.compact .body { display: none; }
.compact .state { order: 2; }
.compact .record .options, .compact .record .star { top: 50%; transform: translateY(-50%); }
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
  .compact .open { grid-template-columns: auto minmax(0, 1fr) auto; }
  .compact .dates, .compact .state { display: none; }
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
/* Der Dialog wird teleportiert: nur --v-theme-* verwenden, keine .cases-Variablen. */
.automation { border: 1px solid rgba(var(--v-theme-on-surface), .12); border-radius: 14px; }
.automation.expanded { border-color: rgba(var(--v-theme-primary), .35); }
.automation-head {
  display: flex; align-items: center; gap: 9px; width: 100%; padding: 12px 14px; text-align: left;
  font-size: .92rem; font-weight: 600; border-radius: inherit;
}
.automation-head:hover { background: rgba(var(--v-theme-on-surface), .04); }
.automation-head span { white-space: nowrap; }
.automation-head small { margin: 0 0 0 auto; white-space: nowrap; font-weight: 500; font-size: .78rem; color: rgba(var(--v-theme-on-surface), .62); }
.automation-body { display: grid; gap: 12px; padding: 0 14px 14px; }
.fields .automation-body small { margin-top: 0; }
.hint { font-size: .8rem; color: rgba(var(--v-theme-on-surface), .66); margin: 0; }
.match { display: flex; padding: 3px; gap: 2px; border-radius: 10px; background: rgba(var(--v-theme-on-surface), .055); }
.match button { flex: 1; height: 30px; border-radius: 8px; font-size: .82rem; font-weight: 550; color: rgba(var(--v-theme-on-surface), .7); }
.match button[aria-pressed=true] { color: rgb(var(--v-theme-primary)); background: rgb(var(--v-theme-surface)); box-shadow: 0 1px 5px #101c321a; }
.hits { display: inline-flex; align-items: center; gap: 6px; margin-left: auto; font-size: .78rem; color: rgba(var(--v-theme-on-surface), .66); }
.matches { display: grid; gap: 2px; }
.matches h3 { font-size: .8rem; font-weight: 600; margin-bottom: 4px; color: rgba(var(--v-theme-on-surface), .72); }
.matches h3 span { font-weight: 500; padding-left: 4px; }
.match-row { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; gap: 10px; padding: 4px 0 4px 4px; }
.match-row > .v-icon { color: rgba(var(--v-theme-on-surface), .5); }
.match-row b, .match-row small { display: block; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.match-row b { font-size: .86rem; font-weight: 550; }
.match-row small, .matches .more { font-size: .75rem; color: rgba(var(--v-theme-on-surface), .6); }
</style>
