<template>
  <section class="document-types panel" :class="{ 'document-types--selected': requestedType || review || unusedOpen }" aria-label="Dokumenttypen">
    <div ref="directoryRef" class="document-types__directory">
      <PmListHeader
        ref="listHeaderRef"
        v-model:search="search"
        title="Dokumenttypen"
        search-label="Dokumenttypen durchsuchen"
        create-label="Neuer Dokumenttyp"
        @create="createType"
      />
      <ListActionToolbar
        :actions="toolbarActions"
        :selection-mode="selecting"
        :selection-count="selection.size"
        :selection-disabled="!visibleTypes.length"
        @action-select="setListOption"
        @toggle-selection="toggleSelection"
        @select-all="selection = new Set(visibleTypes.map(type => type.id))"
      />

      <div v-if="categoryStore.isLoading && !categoryStore.isLoaded" class="document-types__status" role="status">
        <v-progress-circular indeterminate size="22" width="2" color="primary" />
        Dokumenttypen werden geladen …
      </div>
      <div v-else-if="!categoryStore.isLoaded" class="document-types__status" role="status">
        Dokumenttypen konnten nicht geladen werden.
        <button type="button" class="document-types__link" @click="categoryStore.fetchCategories()">Erneut versuchen</button>
      </div>
      <div
        v-else
        v-list-reveal="{ selector: '.document-types__group-title, .document-types__row', fullSteps: Infinity, speed: 1.25 }"
        class="document-types__groups"
        :class="{ 'document-types__groups--empty': showDirectoryEmptyState }"
      >
        <div v-if="reviewError" class="document-types__review-error" role="alert">
          Zuordnungen konnten nicht geladen werden.
          <button type="button" class="document-types__link" @click="loadReviewGroups">Erneut versuchen</button>
        </div>
        <div v-if="unusedTypes.length && !selecting" class="document-types__review-entry">
          <button
            ref="unusedTileRef"
            type="button"
            class="corr-inbox__row document-types__review-button"
            :class="{ 'is-selected': unusedOpen }"
            aria-label="Ungenutzte Dokumenttypen"
            :aria-description="`${unusedTypes.length} Dokumenttypen ohne Dokumente`"
            :aria-pressed="unusedOpen"
            @click="openUnusedTypes"
          >
            <span class="corr-inbox__icon" aria-hidden="true"><v-icon size="20">mdi-alert-circle-outline</v-icon></span>
            <span class="corr-inbox__text">
              <span class="corr-inbox__title">Ungenutzte Dokumenttypen</span>
              <span class="corr-inbox__subtitle">Dokumenttypen ohne Dokumente</span>
            </span>
            <span class="corr-inbox__count" aria-hidden="true">{{ unusedTypes.length }}</span>
            <v-icon class="corr-inbox__chevron" size="18" aria-hidden="true">mdi-chevron-right</v-icon>
          </button>
        </div>
        <div v-if="unassignedGroup && !selecting" class="document-types__review-entry">
          <button
            type="button"
            class="corr-inbox__row document-types__review-button"
            :class="{ 'is-selected': review?.key === unassignedGroup.key }"
            :aria-label="unassignedGroup.label"
            :aria-description="`${documentCountLabel(unassignedGroup.count)} zum Zuordnen`"
            :aria-pressed="review?.key === unassignedGroup.key"
            :data-type-id="unassignedGroup.key"
            @click="openReview(unassignedGroup)"
          >
            <span class="corr-inbox__icon" aria-hidden="true"><v-icon size="20">mdi-inbox-outline</v-icon></span>
            <span class="corr-inbox__text">
              <span class="corr-inbox__title">{{ unassignedGroup.label }}</span>
              <span class="corr-inbox__subtitle">Dokumente zum Zuordnen</span>
            </span>
            <span class="corr-inbox__count" aria-hidden="true">{{ unassignedGroup.count }}</span>
            <v-icon class="corr-inbox__chevron" size="18" aria-hidden="true">mdi-chevron-right</v-icon>
          </button>
        </div>
        <section v-if="missingTypes.length && !selecting" class="document-types__group" aria-label="Typnamen außerhalb des Verzeichnisses">
          <h2 class="document-types__group-title">Typnamen außerhalb des Verzeichnisses</h2>
          <ul class="document-types__rows">
            <li v-for="group in missingTypes" :key="group.key" class="document-types__row document-types__legacy-entry">
              <button
                type="button"
                class="corr-inbox__row document-types__review-button"
                :class="{ 'is-selected': review?.key === group.key }"
                :aria-label="group.label"
                :aria-description="`${documentCountLabel(group.count)} zum Zuordnen`"
                :aria-pressed="review?.key === group.key"
                :data-type-id="group.key"
                @click="openReview(group)"
              >
                <span class="corr-inbox__icon" aria-hidden="true"><v-icon size="20">mdi-alert-circle-outline</v-icon></span>
                <span class="corr-inbox__text">
                  <span class="corr-inbox__title document-types__label" :title="group.label">{{ group.label }}</span>
                  <span class="corr-inbox__subtitle">Dokumente zum Neuordnen</span>
                </span>
                <span class="corr-inbox__count" aria-hidden="true">{{ group.count }}</span>
                <v-icon class="corr-inbox__chevron" size="18" aria-hidden="true">mdi-chevron-right</v-icon>
              </button>
            </li>
          </ul>
        </section>
        <PmEmptyState
          v-if="showDirectoryEmptyState"
          v-bind="directoryEmptyState"
          class="document-types__empty"
          role="status"
        />
        <section v-for="section in sections" :key="section.key" class="document-types__group" :aria-label="section.label">
          <h2 class="document-types__group-title document-types__group-title--collapsible">
            <button
              type="button"
              class="document-types__group-toggle"
              :aria-expanded="!collapsedAreas.has(section.key)"
              :aria-controls="`document-type-area-${section.key}`"
              @click="toggleArea(section.key)"
            >
              <span>{{ section.label }}</span>
              <v-icon size="16" aria-hidden="true">{{ collapsedAreas.has(section.key) ? 'mdi-chevron-right' : 'mdi-chevron-down' }}</v-icon>
            </button>
          </h2>
          <ul v-show="!collapsedAreas.has(section.key)" :id="`document-type-area-${section.key}`" class="document-types__rows">
            <li v-for="type in section.items" :key="type.id" class="document-types__row">
              <button
                type="button"
                class="document-types__type"
                :class="{ 'is-selected': isRowSelected(type.id) }"
                :aria-pressed="isRowSelected(type.id)"
                :data-type-id="type.id"
                @click="activateType(type.id)"
              >
                <span v-if="selecting" class="document-types__checkbox" aria-hidden="true">
                  <v-icon v-if="selection.has(type.id)" size="13">mdi-check</v-icon>
                </span>
                <v-icon v-else size="18" aria-hidden="true">mdi-file-document-outline</v-icon>
                <span class="document-types__label" :title="type.name">{{ type.name }}</span>
                <v-icon
                  v-if="['error', 'invalid'].includes(editor.stateFor(type.id))"
                  class="document-types__save-error"
                  size="15"
                  aria-label="Nicht gespeichert"
                  title="Nicht gespeichert"
                >mdi-alert-circle-outline</v-icon>
                <span class="document-types__count" :aria-label="documentCountLabel(usageCount(type))">
                  {{ usageCount(type) }}
                </span>
              </button>
            </li>
          </ul>
        </section>
      </div>
      <BatchActionsBar
        v-if="selecting"
        :count="selection.size"
        singular-label="Dokumenttyp"
        plural-label="Dokumenttypen"
        :actions="batchActions"
        :title="hasProtectedBatchTypes ? 'Der Dokumenttyp „Sonstiges“ kann nicht gelöscht werden.' : hasAssignedBatchTypes ? 'Löse zuerst die Dokumentzuordnungen der ausgewählten Typen.' : undefined"
        @delete="emit('delete-types', selectedTypes)"
      />
    </div>

    <div class="document-types__profile">
      <div v-if="unusedOpen" key="unused-types" class="document-types__review-profile">
        <UnusedDocumentTypes
          ref="unusedRef"
          :types="unusedTypes"
          :area-label="documentTypeAreaLabel"
          :is-protected="categoryStore.isProtectedCategory"
          :delete-type="deleteUnusedType"
          :busy="categoryStore.isCategoryMutationRunning"
          @open="activateType"
        >
          <template #back>
            <button ref="reviewBackRef" type="button" class="document-types__link document-types__back document-types__review-back" @click="backToDirectory">
              <v-icon size="16" aria-hidden="true">mdi-arrow-left</v-icon>
              Dokumenttypen
            </button>
          </template>
        </UnusedDocumentTypes>
      </div>
      <div v-else-if="review" :key="`review-${review.key}`" class="document-types__review-profile">
        <DocumentTypeAssignment
          ref="reviewRef"
          :label="review.label"
          :source-type="review.document_type"
          :assign-documents="assignDocuments"
          :target-types="assignableTypes"
          :documents="documents"
          :total="documentTotal ?? groupCounts.get(review.key) ?? 0"
          :loading="isLoading && !documentOffset"
          :loading-more="isLoading && !!documentOffset"
          :failed="failed && !documentOffset"
          :load-more-failed="failed && !!documentOffset"
          @load-more="loadDocuments"
        >
          <template #back>
            <button ref="reviewBackRef" type="button" class="document-types__link document-types__back document-types__review-back" @click="backToDirectory">
              <v-icon size="16" aria-hidden="true">mdi-arrow-left</v-icon>
              Dokumenttypen
            </button>
          </template>
        </DocumentTypeAssignment>
      </div>
      <div v-else key="type-profile" class="document-types__profile-view" :aria-busy="isProfileSwitching">
        <div v-if="!selected && isProfileSwitching" class="document-types__status document-types__profile-loading" role="status" aria-label="Dokumenttyp wird geladen">
          <v-progress-circular indeterminate size="22" width="2" color="primary" />
        </div>
        <PmEmptyState
          v-else-if="!selected"
          class="document-types__profile-empty"
          icon="mdi-file-document-outline"
          title="Kein Dokumenttyp ausgewählt"
          shape="profile"
          size="lg"
          role="status"
          aria-label="Kein Dokumenttyp ausgewählt. Wähle einen Eintrag aus der Liste, um sein Profil zu öffnen."
        />
        <template v-else>
          <header class="document-types__profile-header" :inert="isProfileSwitching">
            <button ref="backRef" type="button" class="document-types__link document-types__back" @click="backToDirectory">
              <v-icon size="16" aria-hidden="true">mdi-arrow-left</v-icon>
              Dokumenttypen
            </button>
            <div class="document-types__icon" aria-hidden="true">
              <v-icon size="23">mdi-file-document-outline</v-icon>
            </div>
            <div class="document-types__heading">
              <input
                v-if="isRenaming"
                ref="renameInputRef"
                v-model="renameValue"
                class="document-types__name document-types__name-input"
                type="text"
                maxlength="30"
                aria-label="Name des Dokumenttyps"
                @keydown.enter="submitRenameOnEnter"
                @keydown.esc.prevent="cancelRename(true)"
                @blur="commitRename()"
              >
              <h1 v-else class="document-types__name">
                <button
                  ref="profileNameRef"
                  type="button"
                  class="document-types__name-button"
                  :title="`Namen bearbeiten: ${selected.name}`"
                  :disabled="profileActionSaving || renameSaving"
                  @click="startRename"
                >{{ selected.name }}</button>
              </h1>
              <div class="document-types__meta">
                <v-menu
                  :key="selected.id"
                  ref="areaMenuRef"
                  v-model="areaMenuOpen"
                  location="bottom start"
                  :offset="5"
                  :close-on-content-click="false"
                  @after-leave="restoreAreaFocus"
                >
                  <template #activator="{ props: menuProps }">
                    <button
                      v-bind="menuProps"
                      type="button"
                      class="document-types__area-button"
                      :aria-label="`Bereich ändern: ${documentTypeAreaLabel(editingArea)}`"
                      :title="`Bereich ändern: ${documentTypeAreaLabel(editingArea)}`"
                      :disabled="profileActionSaving || renameSaving"
                    >
                      <v-icon size="14" aria-hidden="true">mdi-folder-outline</v-icon>
                      <span>{{ documentTypeAreaLabel(editingArea) }}</span>
                      <v-icon size="13" aria-hidden="true">mdi-chevron-down</v-icon>
                    </button>
                  </template>
                  <v-list class="document-types__area-menu" density="compact" min-width="208" role="menu" aria-label="Bereich auswählen">
                    <v-list-subheader>Bereich</v-list-subheader>
                    <v-list-item
                      v-for="option in documentTypeAreas"
                      :key="option.value"
                      role="menuitemradio"
                      :aria-checked="editingArea === option.value"
                      :active="editingArea === option.value"
                      :title="option.label"
                      @click="setProfileArea(option.value)"
                    >
                      <template #append>
                        <v-icon v-if="editingArea === option.value" size="16" aria-hidden="true">mdi-check</v-icon>
                      </template>
                    </v-list-item>
                    <v-divider />
                    <v-list-item
                      class="document-types__area-settings"
                      role="menuitem"
                      prepend-icon="mdi-cog-outline"
                      title="Bereiche verwalten"
                      @click="openAreaSettings"
                    />
                  </v-list>
                </v-menu>
              </div>
            </div>
            <v-btn
              ref="profileActionRef"
              class="pm-header-icon-btn document-types__profile-action"
              variant="outlined"
              :icon="profileAction.icon"
              :disabled="profileActionSaving || renameSaving || categoryStore.isCategoryMutationRunning || (profileAction.kind === 'delete' && categoryStore.isProtectedCategory(selected))"
              :aria-label="profileAction.label"
              aria-haspopup="dialog"
              :title="profileAction.kind === 'delete' && categoryStore.isProtectedCategory(selected) ? 'Der Dokumenttyp „Sonstiges“ kann nicht gelöscht werden.' : profileAction.label"
              @click="openProfileAction"
            />
          </header>
          <div ref="profileScrollRef" class="document-types__content" :inert="isProfileSwitching">
              <section aria-labelledby="document-type-documents-title">
                <div class="document-types__section-header">
                  <h2 id="document-type-documents-title">Dokumente</h2>
                  <button
                    v-if="(documentTotal ?? usageCount(selected)) > 0"
                    type="button"
                    class="document-types__link document-types__show-all"
                    @click="emit('show-documents', selected.name)"
                  >
                    Alle Dokumente anzeigen
                    <v-icon size="15" aria-hidden="true">mdi-arrow-right</v-icon>
                  </button>
                </div>
                <CorrespondentDocumentGrid
                  :key="selected.id"
                  layout="row"
                  preview-container=".document-types__profile"
                  :label="`Dokumente vom Typ ${selected.name}`"
                  :documents="documents"
                  :total="documentTotal ?? 0"
                  :loading-more="isLoading && !!documentOffset"
                  :failed="failed && !documentOffset"
                  :load-more-failed="failed && !!documentOffset"
                  @load-more="loadDocuments"
                  @retry="loadDocuments"
                />
              </section>
              <DocumentTypeProperties
                :key="selected.id"
                :type-id="selected.id"
                :editor="editor"
                :type-name="selected.name"
                :recognition-hint="selected.prompt_hint ?? ''"
                :is-active="selected.is_active !== false"
              >
                <template #retention>
                  <DocumentTypeRetention
                    :type-name="selected.name"
                    :rule="findDocumentTypeRetentionRule(retention.rules, selected.name)"
                    :enabled="retention.enabled"
                    :is-active="selected.is_active !== false"
                    :previous-type="previousRetentionType"
                    :can-manage="canManageRetention"
                    :save-rule="saveRetentionRule"
                    @open-settings="emit('open-retention-settings')"
                  />
                </template>
              </DocumentTypeProperties>
          </div>
        </template>
      </div>
    </div>
    <CategoryDialogs ref="dialogsRef" @category-mutated="onCategoryMutated" />
    <BaseDialog
      :model-value="Boolean(pendingProfileAction)"
      :title="profileActionTitle"
      :aria-label="profileActionTitle"
      :description="profileActionDescription"
      :variant="isUnlinkAction ? 'confirm' : 'destructive'"
      :icon="isUnlinkAction ? 'mdi-link-off' : 'mdi-trash-can-outline'"
      :primary-text="isUnlinkAction ? 'Zuordnungen lösen' : 'Löschen'"
      :primary-disabled="!isUnlinkAction && directDocumentCount > 0"
      :loading="profileActionSaving"
      :persistent="profileActionSaving"
      @update:model-value="closeProfileAction"
      @primary="applyProfileAction"
    >
      <p v-if="profileActionError" class="document-types__action-error" role="alert">{{ profileActionError }}</p>
    </BaseDialog>
  </section>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { listDocuments } from '../api/documents.js';
import BatchActionsBar from '../components/BatchActionsBar.vue';
import BaseDialog from '../components/BaseDialog.vue';
import CategoryDialogs from '../components/CategoryDialogs.vue';
import CorrespondentDocumentGrid from '../components/CorrespondentDocumentGrid.vue';
import DocumentTypeAssignment from '../components/DocumentTypeAssignment.vue';
import UnusedDocumentTypes from '../components/UnusedDocumentTypes.vue';
import DocumentTypeProperties from '../components/DocumentTypeProperties.vue';
import DocumentTypeRetention from '../components/DocumentTypeRetention.vue';
import ListActionToolbar from '../components/ListActionToolbar.vue';
import PmEmptyState from '../components/PmEmptyState.vue';
import PmListHeader from '../components/PmListHeader.vue';
import { vListReveal } from '../directives/listReveal.js';
import { useCategoryStore } from '../stores/categories.js';
import { mapApiError } from '../stores/notifications.js';
import { findDocumentTypeRetentionRule } from '../utils/retentionRules.js';
import { documentTypeGroupKey, prepareDocumentTypeGroups } from '../workspaces/documents/documentTypeView.js';

const props = defineProps({
  selectedId: { type: String, default: null },
  editor: { type: Object, required: true },
  assignDocuments: { type: Function, required: true },
  assignmentsRevision: { type: Number, required: true },
  previousRetentionType: { type: String, default: '' },
  retention: { type: Object, required: true },
  saveRetentionRule: { type: Function, required: true },
  canManageRetention: Boolean,
});
const emit = defineEmits(['update:selectedId', 'show-documents', 'category-mutated', 'delete-types', 'open-retention-settings', 'open-area-settings']);

const PAGE_SIZE = 12;
const SORT_OPTIONS = [
  { value: 'name_asc', label: 'Name A–Z' },
  { value: 'name_desc', label: 'Name Z–A' },
  { value: 'usage_desc', label: 'Meist genutzt' },
  { value: 'usage_asc', label: 'Wenig genutzt' },
];
const USAGE_OPTIONS = [
  { value: 'all', label: 'Alle Typen' },
  { value: 'used', label: 'Genutzte Typen' },
  { value: 'unused', label: 'Leere Typen' },
];
const categoryStore = useCategoryStore();
const documentTypeAreas = computed(() => categoryStore.areaOptions);
const documentTypeAreaLabel = key => categoryStore.areaLabel(key || categoryStore.defaultAreaKey) || 'Bereich auswählen';
const AREA_OPTIONS = computed(() => [
  { value: 'all', label: 'Alle Bereiche' },
  ...documentTypeAreas.value,
]);

const directoryRef = ref(null);
const listHeaderRef = ref(null);
const backRef = ref(null);
const reviewBackRef = ref(null);
const reviewRef = ref(null);
const profileScrollRef = ref(null);
const dialogsRef = ref(null);
const search = ref('');
const sort = ref('name_asc');
const usage = ref('all');
const area = ref('all');
const collapsedAreas = ref(new Set());
const selecting = ref(false);
const selection = ref(new Set());
const review = ref(null);
const unusedOpen = ref(false);
const unusedTileRef = ref(null);
const unusedRef = ref(null);
const groups = ref([]);
const reviewLoaded = ref(false);
const reviewError = ref(false);
const categoryKeys = computed(() => new Set(categoryStore.categories.map(type => documentTypeGroupKey(type.name))));
const assignableTypes = computed(() => categoryStore.sortedCategories.filter(type => type.is_active !== false));
const unassignedGroup = computed(() => groups.value.find(group => group.unassigned));
const groupCounts = computed(() => new Map(groups.value.map(group => [group.key, group.count])));
function usageCount(type) {
  const groupCount = reviewLoaded.value ? groupCounts.value.get(documentTypeGroupKey(type.name)) : undefined;
  return groupCount ?? type.usage_count ?? 0;
}
const unusedTypes = computed(() => categoryStore.sortedCategories.filter(type => (
  (reviewLoaded.value || type.usage_count != null) && usageCount(type) === 0
)));
const missingTypes = computed(() => {
  const query = search.value.trim().toLocaleLowerCase('de-DE');
  return groups.value.filter(group => !group.unassigned && !categoryKeys.value.has(group.key)
    && group.name.toLocaleLowerCase('de-DE').includes(query));
});
const displayedProfileId = ref(null);
const requestedType = computed(() => categoryStore.findById(props.selectedId));
const selected = computed(() => categoryStore.findById(displayedProfileId.value));
const isProfileSwitching = computed(() => Boolean(requestedType.value) && displayedProfileId.value !== props.selectedId);
const editingArea = props.editor.field('area', null);
const areaMenuOpen = ref(false);
const areaMenuRef = ref(null);
let areaFocusId = null;
watch(() => selected.value?.id, (id, previousId) => {
  areaFocusId = null;
  areaMenuOpen.value = false;
  if (!id && previousId && props.selectedId === previousId && !categoryStore.findById(previousId)) {
    props.editor.forget(previousId);
    void backToDirectory();
  }
  props.editor.select(selected.value);
}, { immediate: true });

function setProfileArea(value) {
  areaMenuOpen.value = false;
  if (!selected.value || isProfileSwitching.value || profileActionSaving.value || renameSaving.value) return;
  const { id } = selected.value;
  areaFocusId = id;
  if (editingArea.value === value) return;
  editingArea.value = value;
  void props.editor.save(id);
}

function restoreAreaFocus() {
  if (areaFocusId === selected.value?.id) areaMenuRef.value?.activatorEl?.focus({ preventScroll: true });
  areaFocusId = null;
}

async function openAreaSettings() {
  areaMenuOpen.value = false;
  await props.editor.flush();
  emit('open-area-settings');
}

onBeforeUnmount(() => props.editor.select(null));
const toolbarActions = computed(() => [
  { key: 'sort', icon: 'mdi-sort', value: sort.value, label: SORT_OPTIONS.find(option => option.value === sort.value).label, options: SORT_OPTIONS, collapsible: true },
  { key: 'usage', icon: 'mdi-filter-variant', value: usage.value, label: USAGE_OPTIONS.find(option => option.value === usage.value).label, options: USAGE_OPTIONS, active: usage.value !== 'all', collapsible: true },
  { key: 'area', icon: 'mdi-folder-outline', value: area.value, label: AREA_OPTIONS.value.find(option => option.value === area.value)?.label || 'Alle Bereiche', options: AREA_OPTIONS.value, active: area.value !== 'all', collapsible: true },
]);
watch(AREA_OPTIONS, options => {
  if (!options.some(option => option.value === area.value)) area.value = 'all';
});

const visibleTypes = computed(() => {
  const query = search.value.trim().toLocaleLowerCase('de-DE');
  const filtered = categoryStore.sortedCategories.filter(type => {
    const used = usageCount(type) > 0;
    if ((usage.value === 'used' && !used) || (usage.value === 'unused' && used)) return false;
    if (area.value !== 'all' && area.value !== (type.area || categoryStore.defaultAreaKey)) return false;
    return type.name.toLocaleLowerCase('de-DE').includes(query);
  });
  if (sort.value === 'name_desc') return filtered.reverse();
  if (sort.value === 'usage_desc') return filtered.sort((a, b) => usageCount(b) - usageCount(a));
  if (sort.value === 'usage_asc') return filtered.sort((a, b) => usageCount(a) - usageCount(b));
  return filtered;
});

const sections = computed(() => {
  const byArea = new Map(documentTypeAreas.value.map(area => [area.value, { key: area.value, label: area.label, items: [] }]));
  for (const type of visibleTypes.value) {
    byArea.get(type.area || categoryStore.defaultAreaKey)?.items.push(type);
  }
  return [...byArea.values()].filter(section => section.items.length);
});
function toggleArea(key) {
  if (collapsedAreas.value.has(key)) collapsedAreas.value.delete(key);
  else collapsedAreas.value.add(key);
}
function revealTypeArea(id) {
  const type = categoryStore.findById(id);
  if (type) collapsedAreas.value.delete(type.area || categoryStore.defaultAreaKey);
}
watch(search, query => {
  if (query.trim()) sections.value.forEach(section => collapsedAreas.value.delete(section.key));
});
watch(area, key => { if (key !== 'all') collapsedAreas.value.delete(key); });
const showDirectoryEmptyState = computed(() => !sections.value.length && (
  selecting.value || (!unassignedGroup.value && !missingTypes.value.length)
));
const directoryEmptyState = computed(() => categoryStore.categories.length
  ? { icon: 'mdi-magnify', title: 'Keine passenden Dokumenttypen', subtitle: 'Passe die Suche oder die Filter an.' }
  : { icon: 'mdi-file-document-multiple-outline', title: 'Noch keine Dokumenttypen', subtitle: 'Lege über das Plus einen Dokumenttyp an.' });

const selectedTypes = computed(() => visibleTypes.value.filter(type => selection.value.has(type.id)));
const hasProtectedBatchTypes = computed(() => selectedTypes.value.some(categoryStore.isProtectedCategory));
const hasAssignedBatchTypes = computed(() => selectedTypes.value.some(type => type.id === selected.value?.id
  ? directDocumentCount.value > 0
  : usageCount(type) > 0));
const batchActions = computed(() => [{
  key: 'delete', label: 'Löschen', icon: 'mdi-trash-can-outline', color: 'error',
  disabled: hasProtectedBatchTypes.value || hasAssignedBatchTypes.value || profileActionSaving.value || renameSaving.value || categoryStore.isCategoryMutationRunning,
}]);
watch(visibleTypes, () => {
  if (!selection.value.size) return;
  if ([...selection.value].every(id => !categoryStore.findById(id))) selecting.value = false;
  selection.value = new Set(selectedTypes.value.map(type => type.id));
});

function setListOption({ action, value }) {
  if (action === 'sort') sort.value = value;
  if (action === 'usage') usage.value = value;
  if (action === 'area') area.value = value;
}

async function openUnusedTypes() {
  review.value = null;
  emit('update:selectedId', null);
  await nextTick();
  unusedOpen.value = true;
  await nextTick();
  unusedRef.value?.focusTitle();
}

async function deleteUnusedType(id) {
  const type = categoryStore.findById(id);
  if (!type || usageCount(type) > 0 || categoryStore.isProtectedCategory(type)) {
    throw new Error('Dieser Dokumenttyp kann nicht gelöscht werden.');
  }
  props.editor.cancelScheduled(id);
  try {
    await props.editor.waitForSave(id);
    await categoryStore.deleteCategory(id, { reportError: false });
    props.editor.forget(id);
    onCategoryMutated({ action: 'deleted', id });
  } catch (error) {
    props.editor.schedule(id);
    if (error?.status === 409) await Promise.all([categoryStore.fetchCategories(), loadReviewGroups()]);
    throw error;
  }
}

function documentCountLabel(count) {
  return `${count} ${count === 1 ? 'Dokument' : 'Dokumente'}`;
}

function isRowSelected(id) {
  return selecting.value ? selection.value.has(id) : props.selectedId === id;
}

function toggleSelection() {
  selecting.value = !selecting.value;
  selection.value = new Set();
}

function activateType(id) {
  if (selecting.value) {
    if (selection.value.has(id)) selection.value.delete(id);
    else selection.value.add(id);
    return;
  }
  unusedOpen.value = false;
  review.value = null;
  emit('update:selectedId', id);
}

async function openReview(group) {
  unusedOpen.value = false;
  emit('update:selectedId', null);
  review.value = group;
  await nextTick();
  if (reviewBackRef.value?.getClientRects().length) reviewBackRef.value.focus();
  else reviewRef.value?.focusTitle();
}

async function backToDirectory() {
  const key = review.value?.key ?? props.selectedId;
  revealTypeArea(props.selectedId);
  const row = unusedOpen.value ? unusedTileRef.value : key && directoryRef.value?.querySelector(`[data-type-id="${CSS.escape(key)}"]`);
  unusedOpen.value = false;
  review.value = null;
  emit('update:selectedId', null);
  await nextTick();
  if (row?.isConnected) row.focus();
  else listHeaderRef.value?.focusSearch();
}

function createType() {
  selecting.value = false;
  selection.value.clear();
  const name = search.value.trim();
  dialogsRef.value?.openCreate(categoryStore.findByName(name) ? '' : name.slice(0, 30));
}

function onCategoryMutated(change) {
  if (change.action === 'created') {
    revealTypeArea(change.id);
    search.value = '';
    usage.value = 'all';
    area.value = 'all';
    void activateType(change.id);
  }
  emit('category-mutated', change);
}

const documents = ref([]);
const documentTotal = ref(null);
const documentOffset = ref(0);
const isLoading = ref(false);
const failed = ref(false);
const directDocumentCount = computed(() => selected.value ? documentTotal.value ?? usageCount(selected.value) : 0);
const profileAction = computed(() => directDocumentCount.value > 0
  ? { kind: 'unlink', label: 'Zuordnung lösen', icon: 'mdi-link-off' }
  : { kind: 'delete', label: 'Löschen', icon: 'mdi-trash-can-outline' });
const profileActionRef = ref(null);
const pendingProfileAction = ref(null);
const profileActionSaving = ref(false);
const profileActionError = ref('');
const isUnlinkAction = computed(() => pendingProfileAction.value?.kind === 'unlink');
const profileActionTitle = computed(() => isUnlinkAction.value ? 'Dokumentzuordnungen lösen?' : 'Dokumenttyp löschen?');
const profileActionDescription = computed(() => {
  const action = pendingProfileAction.value;
  if (!action) return '';
  return action.kind === 'unlink'
    ? `Alle direkten Dokumentzuordnungen zu „${action.name}“ werden gelöst. Die Dokumente bleiben erhalten.`
    : `„${action.name}“ wird dauerhaft gelöscht.`;
});
const profileNameRef = ref(null);
const renameInputRef = ref(null);
const renameValue = ref('');
const isRenaming = ref(false);
const renameSaving = ref(false);

async function startRename() {
  if (!selected.value || isProfileSwitching.value || renameSaving.value || profileActionSaving.value) return;
  renameValue.value = selected.value.name;
  isRenaming.value = true;
  await nextTick();
  renameInputRef.value?.focus();
  renameInputRef.value?.select();
}

function cancelRename(restoreFocus = false) {
  isRenaming.value = false;
  if (restoreFocus) nextTick(() => profileNameRef.value?.focus());
}

function submitRenameOnEnter(event) {
  if (event.isComposing) return;
  event.preventDefault();
  void commitRename(true);
}

async function commitRename(restoreFocus = false) {
  if (!isRenaming.value || !selected.value) return;
  const { id, name } = selected.value;
  const nextName = renameValue.value.replace(/\s+/g, ' ').trim();
  cancelRename();
  if (nextName && nextName !== name) {
    renameSaving.value = true;
    try {
      await props.editor.rename(id, nextName);
    } catch {
      // Der Store meldet den Fehler. Der gespeicherte Name bleibt sichtbar.
    } finally {
      renameSaving.value = false;
    }
  }
  if (restoreFocus && selected.value?.id === id) nextTick(() => profileNameRef.value?.focus());
}

function openProfileAction() {
  if (!selected.value || isProfileSwitching.value || renameSaving.value || profileActionSaving.value || categoryStore.isCategoryMutationRunning) return;
  if (profileAction.value.kind === 'delete' && categoryStore.isProtectedCategory(selected.value)) return;
  const { id, name } = selected.value;
  pendingProfileAction.value = { id, name, kind: profileAction.value.kind };
  profileActionError.value = '';
}

function closeProfileAction() {
  if (profileActionSaving.value) return;
  pendingProfileAction.value = null;
  nextTick(() => profileActionRef.value?.$el?.focus());
}

async function applyProfileAction() {
  const action = pendingProfileAction.value;
  if (!action || action.id !== props.selectedId || profileActionSaving.value || categoryStore.isCategoryMutationRunning) return;
  const unlink = action.kind === 'unlink';
  if (!unlink && (directDocumentCount.value || categoryStore.isProtectedCategory(selected.value))) return;
  profileActionSaving.value = true;
  profileActionError.value = '';
  if (!unlink) props.editor.cancelScheduled(action.id);
  try {
    if (unlink) {
      await categoryStore.unlinkDocuments(action.id);
      if (action.id === selected.value?.id) documentTotal.value = 0;
      onCategoryMutated({ action: 'unlinked', id: action.id });
    } else {
      await props.editor.waitForSave(action.id);
      await categoryStore.deleteCategory(action.id, { reportError: false });
      onCategoryMutated({ action: 'deleted', id: action.id });
    }
  } catch (error) {
    if (!unlink) props.editor.schedule(action.id);
    profileActionError.value = mapApiError(error, unlink
      ? 'Dokumentzuordnungen konnten nicht gelöst werden.'
      : 'Der Dokumenttyp konnte nicht gelöscht werden.');
    if (error?.status === 409) {
      if (action.id === selected.value?.id) resetDocumentPage();
      void loadReviewGroups();
    }
    return;
  } finally {
    profileActionSaving.value = false;
  }
  if (unlink) closeProfileAction();
  else {
    pendingProfileAction.value = null;
    if (props.selectedId === action.id) await backToDirectory();
  }
}

watch(() => props.selectedId, id => {
  if (id) unusedOpen.value = false;
  areaMenuOpen.value = false;
  areaFocusId = null;
  cancelRename();
  if (!profileActionSaving.value) pendingProfileAction.value = null;
});

let profileController;
let groupsController;
const documentSource = computed(() => review.value
  ? { key: review.value.key, name: review.value.document_type }
  : requestedType.value && { key: requestedType.value.id, name: requestedType.value.name });

function resetDocumentPage() {
  profileController?.abort();
  profileController = new AbortController();
  if (review.value || !requestedType.value) {
    documents.value = [];
    documentTotal.value = null;
    displayedProfileId.value = null;
  }
  documentOffset.value = 0;
  isLoading.value = false;
  failed.value = false;
  void loadDocuments();
}

watch([() => documentSource.value?.key, () => documentSource.value?.name], resetDocumentPage, { immediate: true });

async function loadDocuments() {
  const source = documentSource.value;
  if (!source || isLoading.value) return;
  const { signal } = profileController;
  const offset = documentOffset.value;
  const switching = !review.value && displayedProfileId.value !== source.key;
  const params = new URLSearchParams({
    sort: 'correspondent_date',
    order: 'desc',
    limit: String(PAGE_SIZE),
    offset: String(offset),
    include_total: String(offset === 0),
  });
  if (source.name) params.set('document_type', source.name);
  else params.set('without_document_type', 'true');
  isLoading.value = true;
  failed.value = false;
  try {
    const result = await listDocuments(params.toString(), { signal });
    if (signal.aborted) return;
    const items = result.items ?? [];
    const previousDocuments = offset ? documents.value : [];
    const seen = new Set(previousDocuments.map(document => document.id));
    documents.value = [...previousDocuments, ...items.filter(document => !seen.has(document.id))];
    documentOffset.value += items.length;
    if (result.total != null) documentTotal.value = result.total;
    if (items.length < PAGE_SIZE) documentTotal.value = documentOffset.value;
    if (!review.value) displayedProfileId.value = source.key;
  } catch {
    if (!signal.aborted) {
      if (!offset) {
        documents.value = [];
        documentTotal.value = null;
        if (!review.value) displayedProfileId.value = source.key;
      }
      failed.value = true;
    }
  } finally {
    if (!signal.aborted) isLoading.value = false;
  }
  if (switching && !signal.aborted) {
    await nextTick();
    if (signal.aborted) return;
    if (profileScrollRef.value) profileScrollRef.value.scrollTop = 0;
    if (backRef.value?.getClientRects().length) backRef.value.focus();
  }
}

async function loadReviewGroups() {
  groupsController?.abort();
  groupsController = new AbortController();
  const { signal } = groupsController;
  reviewError.value = false;
  try {
    const response = await listDocuments('limit=1&include_total=false&include_document_type_groups=true', { signal });
    if (!signal.aborted) {
      groups.value = prepareDocumentTypeGroups(response.document_type_groups);
      reviewLoaded.value = true;
    }
  } catch {
    if (!signal.aborted) reviewError.value = true;
  }
}

watch(() => props.assignmentsRevision, () => {
  resetDocumentPage();
  void loadReviewGroups();
});

watch(() => categoryStore.categories.map(type => type.name).sort().join('\0'), () => {
  void loadReviewGroups();
});

onMounted(() => {
  if (!categoryStore.isLoading) void categoryStore.fetchCategories();
  void loadReviewGroups();
});
onBeforeUnmount(() => {
  profileController?.abort();
  groupsController?.abort();
});
</script>

<style scoped>
.document-types {
  display: grid;
  grid-template-columns: clamp(360px, 40%, 460px) minmax(0, 1fr);
  min-height: 0;
  min-width: 0;
  overflow: hidden;
  background: var(--pm-app-surface);
}
.document-types__directory,
.document-types__profile,
.document-types__review-profile,
.document-types__profile-view {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
}
.document-types__directory { position: relative; border-inline-end: 1px solid var(--pm-divider); }
.document-types__profile { position: relative; }
.document-types__profile-view { flex: 1; }
.document-types__profile-loading { flex: 1; justify-content: center; }
.document-types__profile-empty { flex: 1; min-height: 0; background: var(--pm-viewer-surface); }
.document-types__review-profile { position: relative; flex: 1; }
.document-types__status {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 40px 20px;
  color: var(--pm-muted);
  font-size: 0.86rem;
  text-align: center;
}
.document-types__empty { flex: 1; min-height: 0; height: auto; }
.document-types__review-entry { padding-block: 12px 6px; }
.document-types__review-entry + .document-types__review-entry { padding-top: 0; }
.document-types__review-button { width: 100%; text-align: start; }
.document-types__legacy-entry + .document-types__legacy-entry { margin-top: 6px; }
.document-types__review-error { padding: 8px 12px; color: var(--pm-muted); font-size: 0.83rem; }
.document-types__groups { flex: 1 1 auto; min-height: 0; overflow-y: auto; padding: 4px 12px 20px; }
.document-types__groups--empty { display: flex; flex-direction: column; padding: 0; }
:is(.document-types__review-entry, .document-types__group) + .document-types__group { margin-top: 6px; }
:is(.document-types__review-entry, .document-types__group) + .document-types__group > .document-types__group-title {
  border-top: 1px solid var(--pm-divider);
}
.document-types__group-title {
  margin: 0;
  padding: 18px 14px 8px;
  color: var(--pm-muted);
  font-size: 0.72rem;
  font-weight: 650;
  letter-spacing: 0.1em;
  text-transform: uppercase;
}
.document-types__rows { list-style: none; margin: 0; padding: 0; }
.document-types__group-title--collapsible { padding: 0; }
.document-types__group-toggle {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
  min-height: 44px;
  padding: 14px 14px 10px;
  border: 0;
  border-radius: 6px;
  background: none;
  color: inherit;
  font: inherit;
  letter-spacing: inherit;
  text-transform: inherit;
  text-align: start;
  cursor: pointer;
}
.document-types__group-toggle:hover { background: var(--pm-row-hover); }
.document-types__group-toggle:focus-visible { outline: 2px solid var(--pm-accent); outline-offset: -2px; }
.document-types__type {
  position: relative;
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  min-height: 40px;
  padding: 0 14px 0 16px;
  border: 1px solid transparent;
  border-radius: 8px;
  background: none;
  color: var(--pm-list-title);
  font: inherit;
  font-size: 0.9rem;
  text-align: start;
  cursor: pointer;
}
.document-types__type > .v-icon { flex: none; color: var(--pm-accent-text); }
.document-types__type > .document-types__save-error { color: rgb(var(--v-theme-error)); }
.document-types__checkbox {
  display: grid;
  place-items: center;
  flex: none;
  width: 18px;
  height: 18px;
  border: 1px solid var(--pm-divider);
  border-radius: 4px;
  color: var(--pm-accent-text);
}
.document-types__type:hover {
  background-color: var(--pm-list-hover);
  box-shadow: inset 0 0 0 1px var(--pm-list-hover-ring);
}
.document-types__type.is-selected {
  background-color: var(--pm-list-card-selected);
  box-shadow: var(--pm-list-card-shadow);
}
.document-types__type.is-selected::before {
  content: '';
  position: absolute;
  inset: 7px auto 7px 6px;
  width: 3px;
  border-radius: 4px;
  background: var(--pm-list-accent);
}
.document-types__type:focus-visible,
.document-types__link:focus-visible { outline: 2px solid var(--pm-accent); outline-offset: -2px; }
.document-types__label { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.document-types__count { min-width: 28px; color: var(--pm-muted); text-align: end; font-variant-numeric: tabular-nums; }

.document-types__profile-header {
  flex: none;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 14px;
  min-height: calc(57px + var(--notes-meta-row-height, 36px));
  padding: 10px clamp(18px, 3vw, 40px);
  border-bottom: 1px solid var(--pm-divider);
}
.document-types__icon {
  flex: none;
  display: grid;
  place-items: center;
  width: 46px;
  height: 46px;
  border-radius: 13px;
  background: color-mix(in srgb, var(--pm-accent) 14%, transparent);
  color: var(--pm-accent-text);
}
.document-types__heading { flex: 1; min-width: 0; }
.document-types__name {
  margin: 0;
  color: var(--pm-text);
  font-size: clamp(1.25rem, 2.5vw, 1.9rem);
  font-weight: 650;
  line-height: 1.2;
}
.document-types__name-button {
  max-width: 100%;
  margin: 0 -6px;
  padding: 1px 6px;
  overflow: hidden;
  border: 1px solid transparent;
  border-radius: 8px;
  background: none;
  color: inherit;
  font: inherit;
  text-align: start;
  overflow-wrap: anywhere;
  cursor: text;
  transition: background-color var(--pm-duration-fast, 140ms) var(--pm-easing), border-color var(--pm-duration-fast, 140ms) var(--pm-easing);
}
.document-types__name-button:hover:not(:disabled) { background: var(--pm-row-hover); }
.document-types__name-button:focus-visible { outline: none; border-color: var(--pm-accent); }
.document-types__name-input {
  display: block;
  box-sizing: border-box;
  field-sizing: content;
  min-width: min(2ch, 100%);
  max-width: calc(100% + 12px);
  margin: 0 -6px;
  padding: 1px 6px;
  border: 1px solid var(--pm-accent);
  border-radius: 8px;
  outline: none;
  background: var(--pm-metadata-field-bg);
  caret-color: var(--pm-accent-text);
  font-family: inherit;
}
.document-types__name-input::selection {
  background: color-mix(in srgb, var(--pm-accent) 24%, var(--pm-metadata-field-bg));
  color: var(--pm-text);
}
.document-types__meta { display: flex; margin-block-start: 3px; min-width: 0; }
.document-types__area-button {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  min-height: 26px;
  max-width: 100%;
  padding: 2px 7px;
  margin-inline-start: -8px;
  border: 1px solid transparent;
  border-radius: 999px;
  background: none;
  color: var(--pm-muted);
  font: inherit;
  font-size: 0.82rem;
  line-height: 1.3;
  text-align: start;
  cursor: pointer;
}
.document-types__area-button > span { min-width: 0; overflow-wrap: anywhere; }
.document-types__area-button:hover:not(:disabled),
.document-types__area-button[aria-expanded="true"] {
  border-color: color-mix(in srgb, currentColor 55%, transparent);
  background: color-mix(in srgb, currentColor 8%, transparent);
}
.document-types__area-button:focus-visible { outline: 2px solid var(--pm-accent); outline-offset: 2px; }
.document-types__profile-action { border-color: var(--pm-divider); color: var(--pm-muted); }
.document-types__action-error { margin: 12px 0 0; color: var(--pm-error); }
.document-types__content {
  display: flex;
  flex-direction: column;
  gap: 22px;
  flex: 1 1 auto;
  min-height: 0;
  overflow-y: auto;
  padding: 22px clamp(16px, 3vw, 40px) 40px;
}
.document-types__section-header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px 12px;
  min-height: 32px;
  margin-bottom: 8px;
}
.document-types__section-header h2 { margin: 0; color: var(--pm-text); font-size: 0.95rem; font-weight: 650; }
.document-types__link {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  min-height: 32px;
  border: 0;
  border-radius: 6px;
  background: none;
  color: var(--pm-accent-text);
  font: inherit;
  font-size: 0.83rem;
  font-weight: 600;
  cursor: pointer;
}
.document-types__link:hover { text-decoration: underline; }
.document-types__show-all { margin-inline-start: auto; }
.document-types__area-menu { padding-block-end: 0; }
.document-types__area-settings { min-height: 48px; }
.document-types__area-settings :deep(.v-list-item__prepend > .v-list-item__spacer) { width: 8px; }
.document-types__back { display: none; }

@media (max-width: 900px) {
  .document-types { grid-template-columns: minmax(0, 1fr); }
  .document-types__directory { border-inline-end: 0; }
  .document-types:not(.document-types--selected) .document-types__profile,
  .document-types--selected .document-types__directory { display: none; }
  .document-types__back { display: inline-flex; flex-basis: 100%; }
  .document-types__review-back { flex-basis: auto; align-self: flex-start; margin: 4px 16px; }
  .document-types__profile-header { padding-block: 12px; }
}
@media (pointer: coarse) {
  .document-types__type,
  .document-types__area-button,
  .document-types__link { min-height: 44px; }
}
</style>
<style scoped src="../theme/documentReviewEntry.css"></style>
