<template>
  <section class="cases" aria-label="Dossiers">
    <CaseFileDetail v-if="fileId" :key="fileId" :file-id="fileId" :items="items"
      :category-names="categoryNames" :revision="revision" @edit="edit" @open="openFile"
      @back="openFile(null)" @updated="syncRow" @favorite="({ id, value }) => setFavorite(id, value)"
      @open-note="emit('open-note', $event)" @open-document="emit('open-document', $event)" />
    <template v-else>
    <PmListHeader v-model:search="filters.search" v-model:view-mode="mode" title="Dossiers"
      :search-disabled="!items.length" :view-modes="modes" search-label="Dossiers durchsuchen" search-placeholder="Dossiers durchsuchen …">
      <template #actions>
        <div v-if="favoriteCount" class="case-quick" role="group" aria-label="Schnellfilter">
          <button v-if="favoriteCount" type="button" :aria-pressed="filters.favorites" title="Nur Favoriten"
            @click="filters.favorites = !filters.favorites"><v-icon size="15">mdi-star-outline</v-icon> {{ favoriteCount }}</button>
        </div>
        <v-menu v-if="items.length" location="bottom end" :offset="8" :close-on-content-click="false">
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
          :suggestions="suggestions" @created="created" @closed="focusCreated" @suggest="reviewSuggestion" />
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
            :class="{ favorite: item.is_favorite }"
            :style="{ '--accent': item.color }" @contextmenu="openMenu(item, $event)">
            <button type="button" class="open" :data-file-id="item.id" @click="openFile(item.id)"
              :aria-label="item.title + ' öffnen' + (item.rules_enabled ? ', automatische Zuordnung aktiv' : '') + (dueHint(item) ? ', ' + dueHint(item).label : '')">
              <span class="badge"><v-icon :icon="item.icon" :size="mode === 'compact' ? 17 : 23" /></span>
              <span class="identity">
                <small>{{ categoryNames.get(item.category) }}</small>
                <span class="title-row">
                  <strong>{{ item.title }}</strong>
                  <span v-if="dueHint(item)" class="due-hint" :class="dueHint(item).tone" :title="dueHint(item).title">
                    <v-icon size="13">{{ dueHint(item).icon }}</v-icon>{{ dueHint(item).label }}
                  </span>
                </span>
              </span>
              <span v-if="item.description || item.status?.lead || item.previews?.length" class="body">
                <span v-if="item.description" class="description">{{ item.description }}</span>
                <!-- Ohne eigene Beschreibung: der erste Satz des „Stand der Dinge“. -->
                <span v-else-if="item.status?.lead" class="description" title="Stand der Dinge">{{ item.status.lead }}</span>
                <span v-else class="description muted">{{ latestLabel(item) }}</span>
                <span v-if="item.previews?.length" class="stack" aria-hidden="true">
                  <CaseFilePaper v-for="doc in item.previews" :id="doc.document_id" :key="doc.document_id" :title="formatFilename(doc.title)" />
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
        <v-divider />
        <v-list-item prepend-icon="mdi-delete-outline" title="Löschen" base-color="error" @click="confirmDelete(menu.item)" />
      </v-list>
    </v-menu>

    </template>
    <BaseDialog v-model="editor" :title="editingId ? 'Dossier bearbeiten' : 'Dossier aus Vorschlag anlegen'"
      side-panel width="min(480px, 100vw)" max-width="100%" :icon="draft.icon" :loading="saving" :persistent="saving"
      :primary-text="editingId ? 'Speichern' : 'Dossier anlegen'"
      :secondary-text="editingId ? 'Abbrechen' : 'Zurück zu Vorschlägen'"
      :primary-disabled="!draft.title.trim()" @primary="save" @secondary="returnToSuggestions">
      <div class="fields">
        <nav class="edit-tabs" role="tablist" aria-label="Bereiche">
          <button v-for="tab in editTabs" :id="'case-edit-tab-' + tab.value" :key="tab.value" type="button" role="tab"
            :aria-selected="editTab === tab.value" :aria-controls="'case-edit-' + tab.value" @click="editTab = tab.value">
            {{ tab.title }}
          </button>
        </nav>
        <v-text-field v-if="!editingId" v-model="draft.title" label="Bezeichnung" maxlength="160"
          variant="outlined" density="comfortable" hide-details />
        <div v-if="editTab === 'general'" id="case-edit-general" class="edit-panel" role="tabpanel"
          aria-labelledby="case-edit-tab-general">
        <v-text-field v-if="editingId" v-model="draft.title" label="Bezeichnung" placeholder="z. B. Wohnung Auberg" maxlength="160"
          variant="outlined" density="comfortable" hide-details @keydown.enter.prevent="save" />
        <div class="pair pair--category">
          <v-select :model-value="draft.category" :items="categories" label="Kategorie" variant="outlined"
            density="comfortable" hide-details @update:model-value="chooseCategory" />
          <v-select v-model="draft.default_view" :items="views" label="Beim Öffnen anzeigen"
            variant="outlined" density="comfortable" hide-details />
        </div>
        <v-textarea v-model="draft.description" label="Beschreibung" rows="3" maxlength="10000" variant="outlined" hide-details />
        <fieldset><legend>Symbol</legend>
          <button v-for="c in categories" :key="c.value" type="button" :aria-label="c.title" :title="c.title"
            :aria-pressed="draft.icon === c.icon" @click="draft.icon = c.icon"><v-icon size="20" :icon="c.icon" /></button>
        </fieldset>
        <fieldset><legend>Akzentfarbe</legend>
          <button v-for="c in categories" :key="c.value" type="button" :aria-label="'Farbe ' + c.color"
            :aria-pressed="draft.color === c.color" @click="draft.color = c.color"><span :style="{background: c.color}" /></button>
        </fieldset>
        </div>
        <!-- Schalter = auf/zu; eingeschaltet stehen die Bedingungen direkt darunter. -->
        <section v-else id="case-edit-rules" class="automation edit-panel" role="tabpanel" aria-labelledby="case-edit-tab-rules"
          :class="{ expanded: auto.enabled }">
          <component :is="editingId ? 'label' : 'div'" class="automation-head">
            <v-icon size="19">mdi-auto-fix</v-icon>
            <span><b>Automatische Zuordnung</b><small>Passende Dokumente landen automatisch hier.</small></span>
            <v-switch v-if="editingId" v-model="auto.enabled" color="primary" density="compact" hide-details inset
              aria-label="Automatische Zuordnung" />
          </component>
          <div v-if="auto.enabled" class="automation-body">
              <p v-if="auto.rules.length > 1" class="match">Dokumente, die
                <v-menu location="bottom start" :offset="4">
                  <template #activator="{ props: menuProps }">
                    <button v-bind="menuProps" type="button">{{ auto.matchOp === 'OR' ? 'mindestens eine' : 'alle' }}<v-icon
                      size="15">mdi-chevron-down</v-icon></button>
                  </template>
                  <v-list density="compact" class="pm-menu">
                    <v-list-item v-for="option in matchChoices" :key="option.value" :title="option.title"
                      :active="auto.matchOp === option.value" @click="setMatch(option.value)" />
                  </v-list>
                </v-menu>
                {{ auto.matchOp === 'OR' ? 'Bedingung erfüllen' : 'Bedingungen erfüllen' }}</p>
              <p v-if="auto.nested && !auto.dirty" class="hint">Diese Regeln enthalten verschachtelte Gruppen. Sie bleiben
                unverändert erhalten, solange du hier nichts änderst.</p>
              <SmartRuleEditor :model-value="auto.rules" slim :invalid-id="showRuleProblem ? ruleQuery.problemId : null"
                :tags="tagStore.tags" :categories="categoryStore.categoryNames" :correspondents="correspondentStore.correspondents"
                @update:model-value="setRules">
                <template #footer>
                  <button v-if="rulePreview.total" type="button" class="hits" :aria-expanded="auto.showMatches"
                    @click="auto.showMatches = !auto.showMatches">
                    <v-progress-circular v-if="rulePreview.loading" indeterminate size="12" width="2" />
                    {{ hitLabel }}<v-icon size="16">{{ auto.showMatches ? 'mdi-chevron-up' : 'mdi-chevron-down' }}</v-icon>
                  </button>
                  <span v-else class="hits" role="status">
                    <v-progress-circular v-if="rulePreview.loading" indeterminate size="12" width="2" />
                    {{ hitLabel }}
                  </span>
                </template>
              </SmartRuleEditor>
              <small v-if="showRuleProblem && rulesProblem" class="warning" role="alert">{{ rulesProblem }}</small>
              <small v-if="rulePreview.error" class="warning" role="alert">{{ rulePreview.error }}</small>
              <div v-if="auto.showMatches && rulePreview.items.length" class="matches">
                <div v-for="doc in rulePreview.items" :key="doc.document_id" class="match-row">
                  <v-icon size="17">mdi-file-document-outline</v-icon>
                  <span><b>{{ formatFilename(doc.title) }}</b><small>{{ [dateLabel(doc.document_date), doc.sender, doc.manual ? 'auch manuell zugeordnet' : ''].filter(Boolean).join(' · ') }}</small></span>
                  <v-btn v-if="editingId" icon="mdi-eye-off-outline" size="small" variant="text" :disabled="excluding"
                    :aria-label="'„' + formatFilename(doc.title) + '“ ausschließen'" :title="'Ausschließen'" @click="exclude(doc)" />
                </div>
                <small v-if="rulePreview.total > rulePreview.items.length" class="more">
                  und {{ rulePreview.total - rulePreview.items.length }} weitere
                </small>
              </div>
            <div v-if="exclusions.length" class="matches">
              <h3>Ausgeschlossene Dokumente <span>{{ exclusions.length }}</span></h3>
              <div v-for="doc in exclusions" :key="doc.document_id" class="match-row">
                <v-icon size="17">mdi-eye-off-outline</v-icon>
                <span><b>{{ formatFilename(doc.title) }}</b><small>{{ [dateLabel(doc.document_date), doc.sender].filter(Boolean).join(' · ') }}</small></span>
                <v-btn icon="mdi-undo" size="small" variant="text" :disabled="excluding"
                  :aria-label="'„' + formatFilename(doc.title) + '“ wieder aufnehmen'" title="Wieder aufnehmen" @click="restore(doc)" />
              </div>
            </div>
          </div>
        </section>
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
import { dateLabel, groupFiles, period } from '../utils/caseFiles.js';
import { useDocumentTitles } from '../composables/useDocumentTitles.js';
import { buildQueryDefinition, createRule, hasNestedGroups, isBlankRule, rulesFromQuery } from '../utils/smartRules.js';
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
// Dossier-Vorschläge aus dem Archiv: still vorab geladen und im „Neues Dossier“-
// Fenster angezeigt, nur wenn es welche gibt. Fehler blenden sie einfach aus.
const suggestions = ref([]);
let suggestionRequest;
let suggestionTimer;
async function refreshSuggestions() {
  suggestionRequest?.abort();
  const controller = new AbortController();
  suggestionRequest = controller;
  try {
    const data = await apiGet('/api/case-files/suggestions', { signal: controller.signal });
    if (!controller.signal.aborted) suggestions.value = data.items || [];
  } catch { if (!controller.signal.aborted) suggestions.value = []; }
}
function scheduleSuggestions() {
  clearTimeout(suggestionTimer);
  suggestionTimer = setTimeout(refreshSuggestions, 800);
}
// Neue, gelöschte oder geänderte Dossiers können Vorschläge erledigen oder neue ermöglichen.
watch(() => store.items.map(item => item.id + (item.rules_enabled ? JSON.stringify(item.rules_json) : '')).join('|'),
  scheduleSuggestions);
watch(fileId, id => { if (!id) scheduleSuggestions(); });
onMounted(refreshSuggestions);
onBeforeUnmount(() => { clearTimeout(suggestionTimer); suggestionRequest?.abort(); });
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
const { formatFilename } = useDocumentTitles();
// Bearbeiten-Dialog: Stammdaten und automatische Zuordnung getrennt.
const editTabs = [{ value: 'general', title: 'Allgemein' }, { value: 'rules', title: 'Regeln' }];
const editTab = ref('general');
const modes = [{ value: 'cards', label: 'Karten', icon: 'mdi-view-grid-outline' },
  { value: 'list', label: 'Liste', icon: 'mdi-view-list-outline' },
  { value: 'compact', label: 'Kompakt', icon: 'mdi-view-headline' }];
const sorts = [{ value: 'updated', title: 'Zuletzt geändert' }, { value: 'name', title: 'Name A–Z' },
  { value: 'documents', title: 'Meiste Dokumente' }];
const kinds = [{ value: 'all', title: 'Alle Dossiers' }, { value: 'auto', title: 'Mit automatischer Zuordnung' },
  { value: 'manual', title: 'Nur manuell' }];
const groupings = [{ value: 'none', title: 'Keine' }, { value: 'category', title: 'Nach Kategorie' },
  { value: 'automation', title: 'Automatisch / Manuell' }];
// Ansicht und Filter bleiben über Sitzungen erhalten (ohne Suchbegriff).
const VIEW_KEY = 'pm.caseFiles.view.v1';
const DEFAULTS = { category: null, grouped: 'none', sort: 'updated', kind: 'all', favorites: false };
function restoreView() {
  try {
    const saved = JSON.parse(localStorage.getItem(VIEW_KEY)) || {};
    // Nur bekannte Einstellungen übernehmen; entfallene (z. B. Status) werden verworfen.
    const filters = { ...DEFAULTS };
    for (const key of Object.keys(DEFAULTS)) if (saved.filters && key in saved.filters) filters[key] = saved.filters[key];
    // Nicht mehr angebotene Sortierungen und Gruppierungen fallen auf den Standard zurück.
    if (!sorts.some(option => option.value === filters.sort)) filters.sort = DEFAULTS.sort;
    if (!groupings.some(option => option.value === filters.grouped)) filters.grouped = DEFAULTS.grouped;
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
/** Hinweis an der Karte: überfällige Punkte (rot) oder eine Frist in den nächsten sieben Tagen (gelb). */
function dueHint(item) {
  const status = item.status;
  if (!status) return null;
  if (status.overdue) {
    return { tone: 'is-overdue', icon: 'mdi-alert-circle-outline', label: status.overdue + ' überfällig',
      title: status.overdue === 1 ? 'Ein offener Punkt ist überfällig' : status.overdue + ' offene Punkte sind überfällig' };
  }
  if (!status.next_due) return null;
  const [y, m, d] = status.next_due.split('-').map(Number);
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const days = Math.round((new Date(y, m - 1, d) - today) / 86_400_000);
  if (days > 7) return null;
  const label = days <= 0 ? 'Frist heute' : days === 1 ? 'Frist morgen' : `Frist in ${days} Tagen`;
  return { tone: 'is-soon', icon: 'mdi-calendar-clock', label,
    title: 'Nächste Frist: ' + new Date(y, m - 1, d).toLocaleDateString('de-DE') };
}
function latestLabel(item) {
  const doc = item.previews?.[0];
  return doc ? 'Zuletzt: ' + formatFilename(doc.title) : '';
}
const menu = ref({ open: false, target: null, item: null });
function openMenu(item, event) {
  event.preventDefault();
  const target = event.type === 'contextmenu' ? [event.clientX, event.clientY] : event.currentTarget;
  menu.value = { open: true, target, item };
}
// Die Detailansicht schaltet den Stern selbst sofort um; neu geladen wird sie
// nur nach einem Fehler, damit der gespeicherte Stand zurückkommt (kein Ladebalken).
async function setFavorite(id, value) {
  try { await store.setFavorite(id, value); }
  catch (e) {
    notify({ type: 'error', message: e.message || 'Favorit konnte nicht gespeichert werden.' });
    if (fileId.value === id) revision.value++;
  }
}
const groups = computed(() => groupFiles(items.value, categories.value, filters));
function resetFilters() { Object.assign(filters, { search: '', category: null, kind: 'all', favorites: false }); }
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
  const { title, description, category, icon, color, default_view } = row;
  draft.value = { title, description, category, icon, color,
    default_view: default_view || 'overview' };
  const hydrated = rulesFromQuery(row.rules_json);
  Object.assign(auto, { open: automation || !!row.rules_enabled, enabled: !!row.rules_enabled, matchOp: hydrated.matchOp,
    rules: hydrated.rules, stored: row.rules_json || null, nested: hasNestedGroups(row.rules_json), dirty: false,
    showMatches: !row.id });
  if (addRule) {
    // Ohne Regeln startet die Automatik mit ihrer leeren Startregel; sonst kommt eine weitere dazu.
    // Verschachtelte Regeln bleiben unangetastet, bis man sie hier selbst ändert.
    if (!auto.enabled) auto.enabled = true;
    else if (!auto.nested) Object.assign(auto, { rules: [...auto.rules, createRule()], dirty: true });
  }
  Object.assign(rulePreview, { loading: false, total: null, excluded: 0, manual: 0, items: [], error: '' });
  showRuleProblem.value = false;
  exclusions.value = [];
  exclusionsChanged = false;
  error.value = '';
  editTab.value = automation ? 'rules' : 'general';
  editor.value = true;
  loadRuleSources();
  if (row.id) loadExclusions(row.id);
}

function reviewSuggestion(suggestion) {
  const { icon, color } = categories.value.find(category => category.value === 'general');
  edit({ ...suggestion, id: null, category: 'general', description: '', icon, color, rules_enabled: true },
    { automation: true });
}

function returnToSuggestions() {
  if (!editingId.value) nextTick(() => creator.value?.openFromHeader());
}

// Automatische Zuordnung: Regeln im Format der intelligenten Ordner.
const tagStore = useTagStore();
const categoryStore = useCategoryStore();
const correspondentStore = useCorrespondentStore();
const views = [{ value: 'overview', title: 'Überblick' }, { value: 'timeline', title: 'Chronologie' },
  { value: 'docs', title: 'Dokumente' }, { value: 'people', title: 'Beteiligte' }, { value: 'notes', title: 'Notizen' },
  { value: 'last', title: 'Zuletzt' }];
const matchChoices = [{ value: 'AND', title: 'Alle Bedingungen' }, { value: 'OR', title: 'Mindestens eine Bedingung' }];
const auto = reactive({ open: false, enabled: false, matchOp: 'AND', rules: [], stored: null, nested: false, dirty: false,
  showMatches: false });
// Unvollständige Bedingungen werden erst nach einem Speicherversuch markiert.
const showRuleProblem = ref(false);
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
  // Ganz leere Bedingungen (z. B. gerade hinzugefügt) zählen nicht mit.
  const filled = auto.rules.filter(rule => !isBlankRule(rule));
  if (!filled.length) return { problem: 'Mindestens eine Bedingung braucht einen Wert.', problemId: auto.rules[0]?.id || null };
  try { return { query: buildQueryDefinition(auto.matchOp, filled) }; }
  catch (e) {
    const index = Number(/Regel (\d+)/.exec(e.message)?.[1]) - 1;
    return { problem: e.message.replace(/^Regel \d+:?\s*/, ''), problemId: filled[index]?.id || null };
  }
});
const rulesProblem = computed(() => auto.enabled ? ruleQuery.value.problem || '' : '');
const hitLabel = computed(() => {
  if (rulePreview.total == null) return rulePreview.loading ? 'Treffer werden gezählt …' : '';
  const hits = rulePreview.total === 1 ? '1 Treffer' : rulePreview.total + ' Treffer';
  return rulePreview.excluded ? hits + ' · ' + rulePreview.excluded + ' ausgeschlossen' : hits;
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
    const path = editingId.value ? base + '/' + editingId.value : base;
    const data = await apiPost(path + '/rules/preview', { rules_json: query, limit: 6 },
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
  previewController?.abort();
  clearTimeout(previewTimer);
  if (!editingId.value) {
    const pending = editor.value && auto.enabled && !!ruleQuery.value.query;
    Object.assign(rulePreview, { loading: pending, total: null, items: [], error: '' });
  }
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
  if (!draft.value.title.trim()) return;
  if (rulesProblem.value) { showRuleProblem.value = true; editTab.value = 'rules'; return; }
  return mutate(async () => {
    const body = { ...draft.value, rules_enabled: auto.enabled };
    if ((!editingId.value || auto.dirty) && ruleQuery.value.query) body.rules_json = ruleQuery.value.query;
    if (!editingId.value) {
      created(await apiPost(base, body));
      store.scheduleRefresh(0);
      editor.value = false;
      focusCreated();
      return;
    }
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
  display: flex; flex-direction: column; min-height: 0; container: cases / inline-size;
}
.cases :deep(.pm-list-header) { justify-content: flex-start; }
.cases :deep(.pm-list-header__title) { flex-shrink: 0; }
.cases :deep(.pm-searchbar--header) { max-width: 420px; min-width: 0; }
.cases :deep(.pm-list-header__actions) { margin-left: auto; }
/* Titel und Aktionen lassen ab 450 px genug Platz für die aktive Suche. */
@container cases (min-width: 450px) {
  .cases :deep(.pm-list-header--search-focused .pm-list-header__title) {
    max-width: 40% !important;
    opacity: 1;
    margin-right: 14px;
    pointer-events: auto;
  }
}
@container cases (max-width: 350px) {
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
  position: relative; width: 44px; height: 44px; border-radius: 13px;
  background: color-mix(in srgb, var(--accent) 13%, transparent);
  color: color-mix(in srgb, var(--accent) 80%, rgb(var(--v-theme-on-surface)));
  box-shadow: inset 0 0 0 1.5px color-mix(in srgb, var(--accent) 72%, transparent);
}
.identity { min-width: 0; grid-column: 2 / -1; padding-right: 64px; }
.identity small, .identity strong { display: block; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.identity small, .dates, .metrics { color: var(--muted); font-size: .76rem; }
.identity strong { font-weight: 620; font-size: 1.03rem; margin-top: 2px; }
.title-row { display: flex; align-items: center; gap: 8px; min-width: 0; }
.title-row strong { min-width: 0; }
/* Karten: Der Titel hat Vorrang; der Fristhinweis rutscht bei Platzmangel darunter. */
.cards .title-row { flex-wrap: wrap; row-gap: 4px; }
.due-hint {
  flex: none; display: inline-flex; align-items: center; gap: 4px; height: 20px; padding: 0 8px;
  border-radius: 999px; font-size: .72rem; font-weight: 650; white-space: nowrap;
}
.due-hint.is-overdue { color: rgb(var(--v-theme-error)); background: rgba(var(--v-theme-error), .12); }
.due-hint.is-soon {
  color: color-mix(in srgb, rgb(var(--v-theme-warning)) 70%, rgb(var(--v-theme-on-surface)));
  background: rgba(var(--v-theme-warning), .16);
}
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
.metrics { grid-column: 1 / -1; grid-row: 3; gap: 8px 14px; flex-wrap: wrap; padding-top: 10px; border-top: 1px solid var(--line); }
.metrics span { gap: 5px; }
.dates { grid-column: 1 / -1; grid-row: 4; }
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
.list .record { border-radius: 12px; margin-bottom: 8px; }
.list .open { min-height: 70px; padding: 10px 84px 10px 14px; grid-template-columns: auto minmax(0, 1fr) minmax(150px, 25%) 170px; }
.list .identity, .list .metrics, .list .dates { grid-area: auto; }
.list .identity { padding: 0; }
.list .metrics { border: 0; padding: 0; }
.list .body { display: none; }
.compact .record { border-radius: 10px; margin-bottom: 8px; }
.compact .open {
  min-height: 42px; padding: 4px 84px 4px 10px; gap: 10px;
  grid-template-columns: auto minmax(0, 1fr) 90px minmax(120px, 190px);
}
.compact .identity, .compact .metrics, .compact .dates { grid-area: auto; }
.compact .identity { padding: 0; }
.compact .identity small { display: none; }
.compact .identity strong { font-size: .92rem; margin: 0; }
.compact .badge { width: 30px; height: 30px; border-radius: 9px; }
.compact .metrics { border: 0; padding: 0; }
.compact .body { display: none; }
.compact .record .options, .compact .record .star,
.list .record .options, .list .record .star { top: 50%; transform: translateY(-50%); }
.fields { display: grid; grid-template-columns: minmax(0, 1fr); gap: 16px; padding-top: 6px; }
.pair { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
/* Kategorienamen sind länger als die Ansichtsnamen. */
.pair--category { grid-template-columns: minmax(0, 1.4fr) minmax(0, 1fr); }
.fields small { margin-top: -14px; }
.warning { color: rgb(var(--v-theme-error)); }
fieldset { border: 0; min-width: 0; display: grid; grid-template-columns: repeat(8, minmax(0, 1fr)); gap: 5px 0; }
legend { font-size: .8rem; margin-bottom: 6px; }
fieldset button { display: grid; place-items: center; width: min(100%, 38px); height: 36px; border-radius: 9px; }
fieldset span { width: 18px; height: 18px; border-radius: 50%; }
fieldset button:hover { background: rgba(var(--v-theme-on-surface), .07); }
fieldset button[aria-pressed=true] { box-shadow: inset 0 0 0 2px rgb(var(--v-theme-primary)); }
@container cases (max-width: 900px) {
  .compact .open { grid-template-columns: auto minmax(0, 1fr) auto; }
  .compact .dates { display: none; }
  .list .open { grid-template-columns: auto minmax(0, 1fr); gap: 4px 10px; }
  .list .dates { grid-column: 2; }
  .list .metrics { display: none; }
  /* Kachel über Titel- und Datumszeile, damit sie vertikal mittig sitzt. */
  .list .badge { grid-row: span 2; }
}
@container cases (max-width: 640px) {
  .list .open { padding-right: 40px; }
  .cards .open { padding: 14px; }
}
/* Breite Fenster: kompakte und Listen-Ansicht zweispaltig, zeilenweise je Gruppe.
   Der Zeileninhalt richtet sich nach der Breite der einzelnen Zeile (Container „rec“). */
.records.compact .record, .records.list .record { container: rec / inline-size; }
@container cases (min-width: 1000px) {
  .records.compact { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); column-gap: 16px; align-items: start; }
  .compact .open { grid-template-columns: auto minmax(0, 1fr) auto auto; }
}
@container cases (min-width: 1100px) {
  .records.list { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); column-gap: 16px; align-items: start; }
  .list .open { grid-template-columns: auto minmax(0, 1fr) auto auto; }
  .list .metrics { flex-direction: column; align-items: flex-start; gap: 2px; }
}
/* Schmale Zeilen: Titel hat Vorrang vor Datum bzw. Kennzahlen. */
@container rec (max-width: 660px) {
  .compact .open { grid-template-columns: auto minmax(0, 1fr) auto; }
  .compact .dates { display: none; }
}
@container rec (max-width: 700px) {
  .list .open { grid-template-columns: auto minmax(0, 1fr); gap: 4px 10px; }
  .list .metrics { display: none; }
  .list .dates { grid-column: 2; }
  /* Kachel über Titel- und Datumszeile, damit sie vertikal mittig sitzt. */
  .list .badge { grid-row: span 2; }
}
@media (max-width: 520px) { .pair { grid-template-columns: minmax(0, 1fr); } }
/* Der Dialog wird teleportiert: nur --v-theme-* verwenden, keine .cases-Variablen. */
.edit-tabs {
  position: sticky; top: 0; z-index: 2; display: flex; gap: 22px; margin: -24px 0 8px; padding-top: 6px;
  border-bottom: 1px solid rgba(var(--v-theme-on-surface), .12); background: rgb(var(--v-theme-surface));
}
.edit-tabs button {
  display: inline-flex; align-items: center; gap: 7px; padding: 6px 1px 10px; margin-bottom: -1px;
  border-bottom: 2px solid transparent; font-size: .9rem; font-weight: 560; color: rgba(var(--v-theme-on-surface), .62);
}
.edit-tabs button:hover { color: rgb(var(--v-theme-on-surface)); }
.edit-tabs button[aria-selected=true] { color: rgb(var(--v-theme-on-surface)); border-bottom-color: rgb(var(--v-theme-primary)); }
.edit-panel { display: grid; grid-template-columns: minmax(0, 1fr); gap: 22px; }
.automation { display: grid; gap: 0; }
.automation-head { display: flex; align-items: center; gap: 12px; width: 100%; padding: 2px 0 14px; }
label.automation-head { cursor: pointer; }
.automation.expanded .automation-head { border-bottom: 1px solid rgba(var(--v-theme-on-surface), .08); }
.automation-head > .v-icon { color: rgba(var(--v-theme-on-surface), .7); }
.automation-head span { display: grid; flex: 1; min-width: 0; }
.automation-head b { font-size: .92rem; font-weight: 620; }
.automation-head small { font-size: .78rem; color: rgba(var(--v-theme-on-surface), .62); }
.fields .automation-head small { margin-top: 0; }
.automation-head .v-switch { flex: none; }
.automation-body { display: grid; gap: 10px; padding: 14px 0 4px; }
.fields .automation-body small { margin-top: 0; }
.hint { font-size: .8rem; color: rgba(var(--v-theme-on-surface), .66); margin: 0; }
.match { margin: 0; font-size: .84rem; color: rgba(var(--v-theme-on-surface), .7); }
.match button { display: inline-flex; align-items: center; padding: 1px 4px 1px 6px; border-radius: 6px; font-weight: 650; color: rgb(var(--v-theme-primary)); }
.match button:hover, .match button[aria-expanded=true] { background: rgba(var(--v-theme-primary), .08); }
.hits { display: inline-flex; align-items: center; gap: 4px; margin-left: auto; padding: 4px 6px; border-radius: 8px; font-size: .8rem; color: rgba(var(--v-theme-on-surface), .66); }
button.hits:hover { background: rgba(var(--v-theme-on-surface), .05); color: rgb(var(--v-theme-on-surface)); }
.matches { display: grid; gap: 2px; }
.matches h3 { font-size: .8rem; font-weight: 600; margin-bottom: 4px; color: rgba(var(--v-theme-on-surface), .72); }
.matches h3 span { font-weight: 500; padding-left: 4px; }
.match-row { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; gap: 10px; padding: 4px 0 4px 4px; }
.match-row > .v-icon { color: rgba(var(--v-theme-on-surface), .5); }
.match-row b, .match-row small { display: block; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.match-row b { font-size: .86rem; font-weight: 550; }
.match-row small, .matches .more { font-size: .75rem; color: rgba(var(--v-theme-on-surface), .6); }
</style>
