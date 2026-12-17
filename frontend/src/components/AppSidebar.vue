<template>
  <aside ref="rootRef" class="panel panel-left">
    <div v-if="$slots.head" class="sidebar-head">
      <slot name="head" />
    </div>

    <div class="sidebar-scroll" @mouseleave="scheduleFlyoutClose">
    <!-- Übersicht: Startseite, steht allein über allen Rubriken -->
    <v-list nav density="compact" class="views-list views-list--standalone" @mouseenter="onRailSectionEnter(null, $event)">
      <SidebarItem
        item-class="sidebar-item--primary sidebar-item--plain-label"
        :active="isViewActive('dashboard')"
        @click="emit('select-view', 'dashboard')"
      >
        <template #icon>
          <v-icon size="18">mdi-view-dashboard-outline</v-icon>
        </template>
        Übersicht
      </SidebarItem>
    </v-list>

    <v-divider v-if="hasWorkspaceEntries" class="sidebar-section-divider" />

    <!-- Arbeitsbereiche: quellenübergreifende Orte, keine Datenquellen -->
    <v-list v-if="hasWorkspaceEntries" nav density="compact" class="views-list" @mouseenter="onRailSectionEnter('arbeitsbereiche', $event)">
      <div class="sidebar-section-header sidebar-section-header--static">
        <div class="sidebar-section-label">Arbeitsbereiche</div>
      </div>

      <SidebarItem
        v-if="showCaseFiles"
        item-class="sidebar-item--primary sidebar-item--plain-label"
        :active="caseFilesActive && !(activeCaseFileId && dossierTreeVisible)"
        :count="sidebarCounts.case_files_total"
        :action-mode="hasDossierTree && !collapsed ? 'hover-active' : 'never'"
        @click="openCaseFiles()"
      >
        <template #icon><v-icon size="18">mdi-folder-clock-outline</v-icon></template>
        Dossiers
        <template v-if="hasDossierTree && !collapsed" #action>
          <button type="button" class="sidebar-dossier-toggle" :aria-expanded="!dossiersCollapsed"
            :aria-label="dossiersCollapsed ? 'Dossiers einblenden' : 'Dossiers ausblenden'"
            @click.stop="toggleSection('dossiers')">
            <v-icon size="14">{{ dossiersCollapsed ? 'mdi-chevron-right' : 'mdi-chevron-down' }}</v-icon>
          </button>
        </template>
      </SidebarItem>

      <!-- Dossierbaum: Favoriten oben, darunter alle aktiven Dossiers in eigener Reihenfolge -->
      <div v-if="dossierTreeVisible" class="sidebar-dossiers">
        <template v-if="dossierTree.favorites.length">
          <div class="sidebar-dossiers__label"><v-icon size="11">mdi-star</v-icon> Favoriten</div>
          <SidebarCaseFileTree :nodes="dossierTree.favorites" label="Favorisierte Dossiers" :active-id="activeCaseFileId"
            :expanded="openDossiers" @open="openCaseFile" @toggle="toggleDossier" @reorder="reorderDossiers" />
          <div v-if="dossierTree.roots.length" class="sidebar-dossiers__label">Alle</div>
        </template>
        <SidebarCaseFileTree v-if="dossierTree.roots.length" :nodes="dossierTree.roots" label="Dossiers"
          :active-id="activeCaseFileId" :expanded="openDossiers"
          @open="openCaseFile" @toggle="toggleDossier" @reorder="reorderDossiers" />
      </div>

      <SidebarItem
        v-if="settingsStore.settings.ui.sidebar_show_chat !== false"
        item-class="sidebar-item--primary sidebar-item--plain-label sidebar-item--chat"
        :active="chatActive && !dossiersActive"
        @click="emit('open-chat')"
      >
        <template #icon>
          <v-icon size="18">mdi-brain</v-icon>
        </template>
        Wissen
      </SidebarItem>

      <SidebarItem
        v-if="settingsStore.settings.ui.sidebar_show_lernraum !== false"
        item-class="sidebar-item--primary sidebar-item--plain-label sidebar-item--lernraum"
        :active="lernraumActive"
        :count="openLearningMarkerCount"
        @click="openLernraum()"
      >
        <template #icon>
          <v-icon size="18">mdi-cards-outline</v-icon>
        </template>
        Lernraum
      </SidebarItem>

    </v-list>

    <v-divider class="sidebar-section-divider sidebar-section-divider--after-uebersicht" />

    <template v-for="(section, idx) in sidebarLayout" :key="section.key">
      <v-divider v-if="idx > 0" class="sidebar-section-divider" />

    <!-- Dokumente: Rubrik mit Bestand + Filteransichten -->
    <v-list v-if="section.key === 'dokumente'" nav density="compact" class="views-list" @mouseenter="onRailSectionEnter('dokumente', $event)">
      <div
        class="sidebar-section-header"
        :class="{ 'sidebar-section-header--collapsed': dokumenteCollapsed }"
        @click="toggleSection('dokumente')"
      >
        <div class="sidebar-section-label">Dokumente</div>
        <div class="sidebar-section-header-actions">
          <button
            type="button"
            class="sidebar-section-toggle"
            :aria-label="dokumenteCollapsed ? 'Bereich einblenden' : 'Bereich ausblenden'"
            tabindex="-1"
            @click.stop="toggleSection('dokumente')"
          >
            <v-icon size="13" class="sidebar-section-toggle-icon">mdi-chevron-down</v-icon>
          </button>
        </div>
      </div>

      <div class="sidebar-section-drawer" :class="{ 'sidebar-section-drawer--collapsed': dokumenteCollapsed }">
        <div class="sidebar-section-content">
            <SidebarItem
              ref="allDocumentsItemRef"
              item-class="sidebar-item--primary sidebar-item--plain-label"
              :active="isViewActive('all')"
              :count="allDocumentsSidebarCount"
              :pulse-key="allDocumentsPulseKey"
              @click="emit('select-view', 'all')"
            >
              <template #icon>
                <v-icon size="18">mdi-book-open-page-variant-outline</v-icon>
              </template>
              Alle Dokumente
            </SidebarItem>

            <SidebarItem
              v-if="settingsStore.settings.ui.sidebar_show_recent !== false"
              item-class="sidebar-item--secondary sidebar-item--imports"
              :active="isViewActive('imports')"
              count-class="sidebar-item-count--quiet"
              :count="importsSidebarCount"
              @click="emit('select-view', 'imports')"
            >
              <template #icon>
                <v-icon size="18">mdi-tray-arrow-down</v-icon>
              </template>
              Zuletzt hinzugefügt
            </SidebarItem>

            <SidebarItem
              v-if="favoritesSidebarCount > 0"
              item-class="sidebar-item--secondary sidebar-item--favorites"
              :active="isViewActive('favorites')"
              count-class="sidebar-item-count--quiet"
              :count="favoritesSidebarCount"
              @click="emit('select-view', 'favorites')"
            >
              <template #icon>
                <v-icon size="18">mdi-star-outline</v-icon>
              </template>
              Favoriten
            </SidebarItem>

            <SidebarItem
              v-if="settingsStore.settings.ui.sidebar_show_untagged !== false && untaggedSidebarCount > 0"
              item-class="sidebar-item--secondary"
              :active="isViewActive('untagged')"
              count-class="sidebar-item-count--quiet"
              :count="untaggedSidebarCount"
              @click="emit('select-view', 'untagged')"
            >
              <template #icon>
                <v-icon size="18">mdi-tag-off-outline</v-icon>
              </template>
              Ohne Tags
            </SidebarItem>

            <SidebarItem
              v-if="settingsStore.settings.ui.sidebar_show_no_text !== false && noTextSidebarCount > 0"
              item-class="sidebar-item--secondary"
              :active="isViewActive('no_text')"
              count-class="sidebar-item-count--quiet"
              :count="noTextSidebarCount"
              @click="emit('select-view', 'no_text')"
            >
              <template #icon>
                <v-icon size="18">mdi-text-box-remove-outline</v-icon>
              </template>
              Nicht durchsuchbar
            </SidebarItem>

            <SidebarItem
              item-class="sidebar-item--secondary sidebar-item--correspondents"
              :active="isViewActive('correspondents')"
              count-class="sidebar-item-count--quiet"
              :count="correspondentsSidebarCount || null"
              @click="emit('select-view', 'correspondents')"
            >
              <template #icon>
                <v-icon size="18">mdi-account-group-outline</v-icon>
              </template>
              Korrespondenten
            </SidebarItem>

            <SidebarItem
              item-class="sidebar-item--secondary sidebar-item--document-types"
              :active="isViewActive('categories')"
              count-class="sidebar-item-count--quiet"
              :count="categories.length || null"
              @click="emit('select-view', 'categories')"
            >
              <template #icon>
                <v-icon size="18">mdi-file-document-multiple-outline</v-icon>
              </template>
              Dokumenttypen
            </SidebarItem>
        </div>
      </div>
    </v-list>

    <!-- Notizen -->
    <v-list v-else-if="section.key === 'notizen'" nav density="compact" class="views-list" @mouseenter="onRailSectionEnter('notizen', $event)">
      <div
        class="sidebar-section-header"
        :class="{ 'sidebar-section-header--collapsed': notizenCollapsed }"
        @click="toggleSection('notizen')"
      >
        <div class="sidebar-section-label">Notizen</div>
        <div class="sidebar-section-header-actions">
          <button
            type="button"
            class="sidebar-section-toggle"
            :aria-label="notizenCollapsed ? 'Bereich einblenden' : 'Bereich ausblenden'"
            tabindex="-1"
            @click.stop="toggleSection('notizen')"
          >
            <v-icon size="13" class="sidebar-section-toggle-icon">mdi-chevron-down</v-icon>
          </button>
        </div>
      </div>

      <div class="sidebar-section-drawer" :class="{ 'sidebar-section-drawer--collapsed': notizenCollapsed }">
        <div class="sidebar-section-content">
            <SidebarItem
              item-class="sidebar-item--primary sidebar-item--plain-label"
              :active="isNoteViewActive('all')"
              :count="notesSidebarCount"
              @click="emit('select-view', 'notes')"
            >
              <template #icon>
                <v-icon size="18">mdi-note-outline</v-icon>
              </template>
              Alle Notizen
            </SidebarItem>
            <SidebarItem
              item-class="sidebar-item--primary sidebar-item--plain-label"
              :active="isNoteViewActive('thoughts')"
              :count="thoughtSidebarCount"
              @click="emit('select-view', 'notes_thoughts')"
            >
              <template #icon><v-icon size="18">mdi-thought-bubble-outline</v-icon></template>
              Gedanken
            </SidebarItem>

            <SidebarItem
              item-class="sidebar-item--secondary"
              :active="isNoteViewActive('recent')"
              count-class="sidebar-item-count--quiet"
              :count="recentNotesSidebarCount"
              @click="emit('select-view', 'notes_recent')"
            >
              <template #icon>
                <v-icon size="18">mdi-clock-edit-outline</v-icon>
              </template>
              Zuletzt bearbeitet
            </SidebarItem>

            <SidebarItem
              item-class="sidebar-item--secondary"
              :active="isNoteViewActive('pinned')"
              count-class="sidebar-item-count--quiet"
              :count="pinnedNotesSidebarCount"
              @click="emit('select-view', 'notes_pinned')"
            >
              <template #icon>
                <v-icon size="18">mdi-pin-outline</v-icon>
              </template>
              Angepinnt
            </SidebarItem>
        </div>
      </div>
    </v-list>

    <!-- Ordner -->
    <v-list v-else-if="section.key === 'ordner'" nav density="compact" class="views-list" @mouseenter="onRailSectionEnter('ordner', $event)">
      <div
        class="sidebar-section-header sidebar-section-header--title-action"
        :class="{ 'sidebar-section-header--collapsed': ordnerCollapsed }"
      >
        <v-menu location="bottom start" :offset="6">
          <template #activator="{ props: menuProps }">
            <button
              v-bind="menuProps"
              type="button"
              class="sidebar-section-label sidebar-section-label--action"
              aria-label="Alle Ordner anzeigen"
              title="Alle Ordner anzeigen"
            >
              Ordner
            </button>
          </template>
          <v-list class="pm-menu sidebar-all-folders-menu" density="compact" min-width="250" max-width="340">
            <v-list-subheader>Alle Ordner</v-list-subheader>
            <v-list-item v-if="!sortedFolderItems.length" title="Noch keine Ordner" />
            <v-list-item
              v-for="savedSearch in sortedFolderItems"
              v-else
              :key="`all-folder-${savedSearch.id}`"
              :active="!dossiersActive && !chatActive && activeSavedSearchId === savedSearch.id"
              :title="savedSearch.name"
              @click="emit('open-saved-search', savedSearch.id)"
            >
              <template #prepend>
                <v-icon size="17">{{ folderSidebarIcon(savedSearch, activeSavedSearchId === savedSearch.id) }}</v-icon>
              </template>
              <template #append>
                <span class="sidebar-rail-flyout__count">{{ sidebarStore.savedSearchCount(savedSearch.id) }}</span>
              </template>
            </v-list-item>
          </v-list>
        </v-menu>
        <div class="sidebar-section-header-actions sidebar-section-header-actions--folders">
          <button
            type="button"
            class="sidebar-section-toggle"
            :aria-label="ordnerCollapsed ? 'Bereich einblenden' : 'Bereich ausblenden'"
            tabindex="-1"
            @click.stop="toggleSection('ordner')"
          >
            <v-icon size="13" class="sidebar-section-toggle-icon">mdi-chevron-down</v-icon>
          </button>
        </div>
      </div>

      <div class="sidebar-section-drawer" :class="{ 'sidebar-section-drawer--collapsed': ordnerCollapsed }">
        <div class="sidebar-section-content">
          <!-- Ordner leben in Dossiers weiter; der Bereich bleibt bis zum Abgleich sichtbar. -->
          <SidebarItem
            item-class="sidebar-item--secondary sidebar-item--folder-adoption"
            @click="openFolderAdoption"
          >
            <template #icon>
              <v-icon size="18">mdi-folder-sync-outline</v-icon>
            </template>
            In Dossiers übernommen
          </SidebarItem>

          <SidebarItem
            v-for="savedSearch in visibleFolderItems"
            :key="savedSearch.id"
            item-class="sidebar-item--secondary"
            :active="!dossiersActive && !chatActive && activeSavedSearchId === savedSearch.id"
            :count="sidebarStore.savedSearchCount(savedSearch.id)"
            action-mode="hover-active"
            @click="emit('open-saved-search', savedSearch.id)"
          >
            <template #icon>
              <v-icon size="18">{{ folderSidebarIcon(savedSearch, activeSavedSearchId === savedSearch.id) }}</v-icon>
            </template>
            {{ savedSearch.name }}
            <template #action>
              <v-menu location="bottom end">
                <template #activator="{ props }">
                  <v-btn
                    class="sidebar-folder-menu-btn"
                    icon="mdi-dots-horizontal"
                    size="small"
                    density="comfortable"
                    variant="text"
                    v-bind="props"
                    aria-label="Ordner-Menü"
                    @click.stop
                  />
                </template>
                <v-list density="compact">
                  <v-list-item @click.stop="emit('edit-folder', savedSearch)">
                    <template #prepend>
                      <v-icon size="16">mdi-pencil-outline</v-icon>
                    </template>
                    <v-list-item-title>Bearbeiten</v-list-item-title>
                  </v-list-item>
                  <v-list-item class="menu-item--danger" @click.stop="emit('delete-folder', savedSearch)">
                    <template #prepend>
                      <v-icon size="16">mdi-trash-can-outline</v-icon>
                    </template>
                    <v-list-item-title>Löschen…</v-list-item-title>
                  </v-list-item>
                </v-list>
              </v-menu>
            </template>
          </SidebarItem>
        </div>
      </div>
    </v-list>

    <!-- Tags -->
    <v-list v-else-if="section.key === 'tags'" nav density="compact" class="views-list" @mouseenter="onRailSectionEnter('tags', $event)">
      <div
        class="sidebar-section-header sidebar-section-header--title-action"
        :class="{ 'sidebar-section-header--collapsed': tagsCollapsed }"
      >
        <button
          type="button"
          class="sidebar-section-label sidebar-section-label--action"
          aria-label="Alle Tags anzeigen"
          title="Alle Tags anzeigen"
          @click="emit('open-tags-view')"
        >
          Tags
        </button>
        <div class="sidebar-section-header-actions">
          <button
            type="button"
            class="sidebar-section-toggle"
            :aria-label="tagsCollapsed ? 'Bereich einblenden' : 'Bereich ausblenden'"
            tabindex="-1"
            @click.stop="toggleSection('tags')"
          >
            <v-icon size="13" class="sidebar-section-toggle-icon">mdi-chevron-down</v-icon>
          </button>
        </div>
      </div>

      <div class="sidebar-section-drawer" :class="{ 'sidebar-section-drawer--collapsed': tagsCollapsed }">
        <div class="sidebar-section-content">
          <SidebarItem
            v-if="collapsed"
            item-class="sidebar-item--plain-label"
            :active="!dossiersActive && !chatActive && isTagView"
            :count="totalTagsSidebarCount"
            @click="emit('open-tags-view')"
          >
            <template #icon>
              <v-icon size="18">mdi-tag-multiple-outline</v-icon>
            </template>
            Alle Tags
          </SidebarItem>

          <div v-if="!collapsed && topTagQuicklinks.length" class="sidebar-chips">
            <button
              v-for="tag in topTagQuicklinks"
              :key="tag.id"
              type="button"
              class="sidebar-chip"
              :class="{ 'sidebar-chip--active': !dossiersActive && !chatActive && !isTagView && activeTagId === tag.id }"
              @click="emit('apply-tag-filter', tag.id)"
            >
              <span class="sidebar-chip__label">{{ tag.name }}</span>
              <span class="sidebar-chip__count">{{ sidebarStore.tagCount(tag.id, tag.usage_count ?? 0) }}</span>
            </button>
          </div>
        </div>
      </div>
    </v-list>

    <!-- Kategorien -->
    <v-list v-else-if="section.key === 'kategorien'" nav density="compact" class="views-list" @mouseenter="onRailSectionEnter('kategorien', $event)">
      <div
        class="sidebar-section-header"
        :class="{ 'sidebar-section-header--collapsed': kategorienCollapsed }"
        @click="toggleSection('kategorien')"
      >
        <div class="sidebar-section-label">Dokumenttypen</div>
        <div class="sidebar-section-header-actions">
          <button
            type="button"
            class="sidebar-section-icon-action"
            aria-label="Alle Dokumenttypen anzeigen"
            @click.stop="emit('open-categories-view')"
          >
            <v-icon size="15">mdi-view-grid-outline</v-icon>
          </button>
          <button
            type="button"
            class="sidebar-section-toggle"
            :aria-label="kategorienCollapsed ? 'Bereich einblenden' : 'Bereich ausblenden'"
            tabindex="-1"
            @click.stop="toggleSection('kategorien')"
          >
            <v-icon size="13" class="sidebar-section-toggle-icon">mdi-chevron-down</v-icon>
          </button>
        </div>
      </div>

      <div class="sidebar-section-drawer" :class="{ 'sidebar-section-drawer--collapsed': kategorienCollapsed }">
        <div class="sidebar-section-content">
          <SidebarItem
            v-if="collapsed"
            item-class="sidebar-item--plain-label"
            :active="!dossiersActive && !chatActive && isCategoryView"
            :count="totalCategoriesSidebarCount"
            @click="emit('open-categories-view')"
          >
            <template #icon>
              <v-icon size="18">mdi-file-document-multiple-outline</v-icon>
            </template>
            Alle Dokumenttypen
          </SidebarItem>

          <div v-if="!collapsed" class="sidebar-chips">
            <button
              v-for="category in topCategoryQuicklinks"
              :key="category.id"
              type="button"
              class="sidebar-chip"
              :class="{ 'sidebar-chip--active': !dossiersActive && !chatActive && !isCategoryView && activeCategoryName === category.name }"
              @click="emit('apply-category-filter', category.name)"
            >
              <span class="sidebar-chip__label">{{ category.name }}</span>
              <span class="sidebar-chip__count">{{ Number(category.usage_count || 0) }}</span>
            </button>
          </div>
        </div>
      </div>
    </v-list>
    </template>

    </div>

    <!-- Rail-Flyout (Vorlage 6b): Sektion öffnet sich beim Hover -->
    <div
      v-if="collapsed && railFlyoutSection"
      class="sidebar-rail-flyout"
      :style="{ top: railFlyoutTop + 'px' }"
      @mouseenter="keepFlyoutOpen"
      @mouseleave="scheduleFlyoutClose"
    >
      <div class="sidebar-rail-flyout__arrow"></div>
      <div class="sidebar-rail-flyout__title">{{ flyoutTitle }}</div>
      <button
        v-for="row in flyoutRows"
        :key="row.id"
        type="button"
        class="sidebar-rail-flyout__row"
        :class="{ 'sidebar-rail-flyout__row--active': row.active, 'sidebar-rail-flyout__row--sub': row.sub }"
        :style="row.color ? { '--row-accent': row.color } : undefined"
        @click="runFlyout(row)"
      >
        <v-icon size="17" class="sidebar-rail-flyout__icon">{{ row.icon }}</v-icon>
        <span class="sidebar-rail-flyout__label">{{ row.label }}</span>
        <span
          v-if="row.count !== null && row.count !== undefined"
          class="sidebar-rail-flyout__count"
        >{{ row.count }}</span>
      </button>
      <div v-if="flyoutChips.length" class="sidebar-chips sidebar-chips--flyout">
        <button
          v-for="chip in flyoutChips"
          :key="chip.id"
          type="button"
          class="sidebar-chip"
          :class="{ 'sidebar-chip--active': chip.active }"
          @click="runFlyout(chip)"
        >
          <span class="sidebar-chip__label">{{ chip.name }}</span>
          <span class="sidebar-chip__count">{{ chip.count }}</span>
        </button>
      </div>
    </div>

    <div v-if="$slots.foot" class="sidebar-foot">
      <slot name="foot" />
    </div>
  </aside>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { storeToRefs } from 'pinia';
import { useSidebarStore } from '../stores/sidebar.js';
import { useTagStore } from '../stores/tags.js';
import { useCategoryStore } from '../stores/categories.js';
import { useSettingsStore } from '../stores/settings.js';
import { normalizeSidebarSections } from '../utils/settingsApi.js';
import { useNotesStore } from '../stores/notes.js';
import { useLearnStore } from '../stores/learn.js';
import { useCorrespondentStore } from '../stores/correspondents.js';
import SidebarItem from './SidebarItem.vue';
import SidebarCaseFileTree from './SidebarCaseFileTree.vue';
import { useCaseFileStore } from '../stores/caseFiles.js';
import { useNotifications } from '../stores/notifications.js';
import { sidebarTree } from '../utils/caseFiles.js';

// ── Props & Emits ──────────────────────────────────────────────────────────
const props = defineProps({
  activeView:        { type: String,  default: 'all' },
  activeNoteView:    { type: String,  default: 'all' },
  activeSavedSearchId: { type: String,  default: null },
  activeTagId:       { type: String,  default: null },
  isTagView:         { type: Boolean, default: false },
  activeCategoryName: { type: String,  default: null },
  isCategoryView:    { type: Boolean, default: false },
  collapsed:         { type: Boolean, default: false },
  chatActive:        { type: Boolean, default: false },
  dossiersActive:    { type: Boolean, default: false },
  allDocumentsPulseKey: { type: Number, default: 0 },
});

const emit = defineEmits([
  'select-view',
  'open-chat',
  'open-saved-search',
  'create-folder',
  'edit-folder',
  'delete-folder',
  'open-tags-view',
  'apply-tag-filter',
  'open-categories-view',
  'apply-category-filter',
]);

// ── Stores ─────────────────────────────────────────────────────────────────
const sidebarStore  = useSidebarStore();
const tagStore      = useTagStore();
const categoryStore = useCategoryStore();
const settingsStore = useSettingsStore();
const correspondentStore = useCorrespondentStore();
const correspondentsSidebarCount = computed(() => correspondentStore.correspondents.length);
const learnStore    = useLearnStore();

const { sidebarCounts, savedSearches } = storeToRefs(sidebarStore);
const { tags }                         = storeToRefs(tagStore);
const { categories }                   = storeToRefs(categoryStore);
const { openMarkers }                  = storeToRefs(learnStore);

const showCaseFiles = computed(() => settingsStore.settings.ui.sidebar_show_case_files !== false);
const caseFilesActive = computed(() => route.name === 'case-files');
function openCaseFiles() { router.push({ name: 'case-files' }); }
// Rubrik „Arbeitsbereiche" nur zeigen, wenn mindestens ein Bereich eingeblendet ist.
const hasWorkspaceEntries = computed(() => {
  const ui = settingsStore.settings.ui;
  return showCaseFiles.value || ui.sidebar_show_chat !== false || ui.sidebar_show_lernraum !== false;
});

// Lernraum ist ein eigener Bereich mit eigener Route – anders als die
// Bibliotheks-Ansichten (select-view) navigiert die Leiste hier direkt.
const route = useRoute();
const router = useRouter();
const lernraumActive = computed(() => route.name === 'lernraum');
const openLearningMarkerCount = computed(() => openMarkers.value.length);
function openLernraum() { router.push({ name: 'lernraum' }).catch(() => {}); }

function refreshOpenLearningMarkers() {
  void learnStore.fetchOpenMarkers();
}

onMounted(() => {
  window.addEventListener('papermind:note-content-saved', refreshOpenLearningMarkers);
  refreshOpenLearningMarkers();
  void categoryStore.ensureLoaded();
});

onBeforeUnmount(() => {
  window.removeEventListener('papermind:note-content-saved', refreshOpenLearningMarkers);
});

// ── Konfigurierbare Sektionen (Reihenfolge + Sichtbarkeit) ──────────────────
const orderedSidebarSections = computed(() =>
  normalizeSidebarSections(settingsStore.settings.ui.sidebar_sections)
    .filter((section) => section.visible !== false)
    // Intelligente Ordner gehen in Dossiers auf: ohne verbliebene Ordner entfällt der Bereich.
    .filter((section) => section.key !== 'ordner' || savedSearches.value.length > 0)
);

// Die beiden Hauptbereiche folgen der persönlichen Reihenfolge; darunter
// bleiben die weiteren Sektionen in ihrer unabhängig konfigurierbaren Reihenfolge.
const sidebarLayout = computed(() => [
  ...(settingsStore.settings.ui.sidebar_primary_order === 'documents_first'
    ? [{ key: 'dokumente' }, { key: 'notizen' }]
    : [{ key: 'notizen' }, { key: 'dokumente' }]),
  ...orderedSidebarSections.value.map((section) => ({ key: section.key })),
]);

function clampSidebarMax(value, fallback = 5) {
  const parsed = Math.round(Number(value));
  if (!Number.isFinite(parsed)) return fallback;
  return Math.min(50, Math.max(0, parsed));
}

const maxSidebarTags = computed(() => clampSidebarMax(settingsStore.settings.ui.sidebar_max_tags));
const maxSidebarCategories = computed(() => clampSidebarMax(settingsStore.settings.ui.sidebar_max_categories));
const maxSidebarFolders = computed(() => clampSidebarMax(settingsStore.settings.ui.sidebar_max_folders));

// ── Collapsible sections ───────────────────────────────────────────────────
function loadCollapsed(key) {
  try { return localStorage.getItem(`pm-sidebar-collapsed-${key}`) === 'true'; } catch { return false; }
}

function saveCollapsed(key, value) {
  try { localStorage.setItem(`pm-sidebar-collapsed-${key}`, String(value)); } catch { /* ignore */ }
}

const notizenCollapsed    = ref(loadCollapsed('notizen'));
const dokumenteCollapsed  = ref(loadCollapsed('dokumente'));
const ordnerCollapsed     = ref(loadCollapsed('ordner'));
const tagsCollapsed       = ref(loadCollapsed('tags'));
const kategorienCollapsed = ref(loadCollapsed('kategorien'));
const dossiersCollapsed   = ref(loadCollapsed('dossiers'));

const sectionStates = {
  notizen:    notizenCollapsed,
  dokumente:  dokumenteCollapsed,
  ordner:     ordnerCollapsed,
  tags:       tagsCollapsed,
  kategorien: kategorienCollapsed,
  dossiers:   dossiersCollapsed,
};

// ── Dossiers ───────────────────────────────────────────────────────────────
const caseFileStore = useCaseFileStore();
const { notify } = useNotifications();
const dossierTree = computed(() => sidebarTree(caseFileStore.items));
const hasDossierTree = computed(() => dossierTree.value.favorites.length + dossierTree.value.roots.length > 0);
const dossierTreeVisible = computed(() => showCaseFiles.value && !props.collapsed && !dossiersCollapsed.value && hasDossierTree.value);
const activeCaseFileId = computed(() => (caseFilesActive.value && route.params.fileId) || null);
const OPEN_DOSSIERS_KEY = 'pm-sidebar-open-dossiers';
function loadOpenDossiers() {
  try { return new Set(JSON.parse(localStorage.getItem(OPEN_DOSSIERS_KEY)) || []); } catch { return new Set(); }
}
const openDossiers = ref(loadOpenDossiers());
function saveOpenDossiers() {
  try { localStorage.setItem(OPEN_DOSSIERS_KEY, JSON.stringify([...openDossiers.value])); } catch { /* ignore */ }
}
function toggleDossier(id) {
  const next = new Set(openDossiers.value);
  if (!next.delete(id)) next.add(id);
  openDossiers.value = next;
  saveOpenDossiers();
}
// Das geöffnete Dossier bleibt im Baum sichtbar: Elternknoten aufklappen.
watch([activeCaseFileId, () => caseFileStore.items], ([id]) => {
  if (!id) return;
  const byId = new Map(caseFileStore.items.map((item) => [item.id, item]));
  const next = new Set(openDossiers.value);
  let parent = byId.get(id)?.parent_id;
  while (parent && byId.has(parent) && !next.has(parent)) { next.add(parent); parent = byId.get(parent).parent_id; }
  if (next.size !== openDossiers.value.size) { openDossiers.value = next; saveOpenDossiers(); }
});
function openFolderAdoption() {
  router.push({ name: 'case-files', params: { fileId: '' }, query: { abgleich: '1' } }).catch(() => {});
}
function openCaseFile(id) { router.push({ name: 'case-files', params: { fileId: id } }).catch(() => {}); }
async function reorderDossiers(ids) {
  try { await caseFileStore.reorder(ids); }
  catch (e) { notify({ type: 'error', message: e.message || 'Reihenfolge konnte nicht gespeichert werden.' }); }
}
watch(showCaseFiles, (show) => { if (show) caseFileStore.ensureLoaded().catch(() => {}); }, { immediate: true });
// Geänderte Dokumente verschieben Dossierzähler: mit den Seitenleistenzählern abgleichen.
watch(sidebarCounts, () => caseFileStore.scheduleRefresh());

function toggleSection(key) {
  const state = sectionStates[key];
  if (!state) return;
  state.value = !state.value;
  saveCollapsed(key, state.value);
}

// ── Helpers ────────────────────────────────────────────────────────────────
const tagNameCollator = new Intl.Collator('de-DE', { sensitivity: 'base', numeric: true });

function normalizeTagInput(value) {
  return String(value || '').replace(/\s+/g, ' ').trim();
}

function resolveFolderKind(folder) {
  const explicitKind = String(
    folder?.folder_type || folder?.kind || folder?.type || folder?.category || ''
  ).trim().toLocaleLowerCase('de-DE');

  if (explicitKind) {
    if (['manual', 'folder', 'static'].includes(explicitKind)) return 'manual';
    if (['smart', 'smart_folder', 'smart-folder', 'intelligent', 'query'].includes(explicitKind)) return 'smart';
  }
  if (folder?.is_manual === true || folder?.isManual === true) return 'manual';
  if (folder?.is_smart  === true || folder?.isSmart  === true) return 'smart';
  if (folder?.query_json && typeof folder.query_json === 'object') return 'smart';
  return 'smart';
}

function isSmartFolderItem(folder) {
  return resolveFolderKind(folder) === 'smart';
}

function folderSidebarIcon(folder, isActive = false) {
  return isActive ? 'mdi-folder' : 'mdi-folder-outline';
}

// ── Navigation helpers ─────────────────────────────────────────────────────
function isViewActive(viewKey) {
  if (lernraumActive.value) return false;
  if (props.dossiersActive || props.chatActive) return false;
  if (props.isTagView || props.activeSavedSearchId) return false;
  if (viewKey === 'all') {
    // Bei aktivem Tag-Filter NICHT „Alle Dokumente" markieren – der Tag bleibt aktiv.
    return props.activeView === 'all' && !props.activeTagId && !props.activeCategoryName;
  }
  if (viewKey === 'imports')   return props.activeView === 'imports';
  if (viewKey === 'untagged')  return props.activeView === 'untagged';
  if (viewKey === 'favorites') return props.activeView === 'favorites';
  if (viewKey === 'no_text')   return props.activeView === 'no_text';
  if (viewKey === 'trash')     return props.activeView === 'trash';
  return props.activeView === viewKey;
}

function isNoteViewActive(viewKey) {
  return isViewActive('notes') && props.activeNoteView === viewKey;
}

// ── Computed counts ────────────────────────────────────────────────────────
const allDocumentsSidebarCount = computed(() => Number(sidebarCounts.value.all_documents || 0));
const importsSidebarCount = computed(
  () => Number(sidebarCounts.value.imports?.recent_total || sidebarCounts.value.imports?.imported || 0)
);
const untaggedSidebarCount  = computed(() => Number(sidebarCounts.value.untagged       || 0));
const favoritesSidebarCount = computed(() => Number(sidebarCounts.value.favorites_count || 0));
const noTextSidebarCount    = computed(() => Number(sidebarCounts.value.no_text_count   || 0));
// Notizen aus dem Store (Backend). Beim ersten Mount laden, damit der Zähler stimmt.
const notesStore = useNotesStore();
onMounted(() => notesStore.ensureLoaded().then(() => notesStore.refreshGlobalThoughtRoomCount()).catch(() => {}));
onMounted(() => { void correspondentStore.ensureLoaded(); });
const thoughtSidebarCount = computed(() => notesStore.globalThoughtRoomCount);
const notesSidebarCount = computed(() => notesStore.notes.length);
const recentNotesSidebarCount = computed(() => Math.min(notesStore.allNotes.length, 10));
const pinnedNotesSidebarCount = computed(
  () => notesStore.allNotes.filter((note) => note.pinned_at).length
);

const sortedTagsByName = computed(() =>
  [...tags.value].sort((l, r) =>
    tagNameCollator.compare(normalizeTagInput(l?.name || ''), normalizeTagInput(r?.name || ''))
  )
);

const sidebarTagsByName = computed(() =>
  sortedTagsByName.value.filter((tag) => sidebarStore.tagCount(tag.id, tag.usage_count ?? 0) > 0)
);

const topTagQuicklinks = computed(() =>
  [...sidebarTagsByName.value]
    .sort((l, r) => {
      const lc = sidebarStore.tagCount(l.id, l.usage_count ?? 0);
      const rc = sidebarStore.tagCount(r.id, r.usage_count ?? 0);
      if (lc !== rc) return rc - lc;
      return tagNameCollator.compare(normalizeTagInput(l?.name || ''), normalizeTagInput(r?.name || ''));
    })
    .slice(0, maxSidebarTags.value)
);

const totalTagsSidebarCount = computed(() => {
  const tagsWithAssignments = Object.values(sidebarCounts.value.tags || {})
    .filter((v) => Number(v || 0) > 0).length;
  if (tagsWithAssignments > 0 || tags.value.length === 0) return tagsWithAssignments;
  return sidebarTagsByName.value.length;
});

const sortedFolderItems = computed(() =>
  [...savedSearches.value].sort((l, r) => {
    const lw = isSmartFolderItem(l) ? 1 : 0;
    const rw = isSmartFolderItem(r) ? 1 : 0;
    if (lw !== rw) return lw - rw;
    return tagNameCollator.compare(normalizeTagInput(l?.name || ''), normalizeTagInput(r?.name || ''));
  })
);

const visibleFolderItems = computed(() =>
  sortedFolderItems.value.slice(0, maxSidebarFolders.value)
);

// ── Kategorien (Dokumenttypen) ──────────────────────────────────────────────
const activeCategories = computed(() =>
  categories.value.filter((category) => category?.is_active !== false)
);

const topCategoryQuicklinks = computed(() =>
  [...activeCategories.value]
    .filter((category) => Number(category?.usage_count || 0) > 0)
    .sort((l, r) => {
      const lc = Number(l?.usage_count || 0);
      const rc = Number(r?.usage_count || 0);
      if (lc !== rc) return rc - lc;
      return tagNameCollator.compare(normalizeTagInput(l?.name || ''), normalizeTagInput(r?.name || ''));
    })
    .slice(0, maxSidebarCategories.value)
);

const totalCategoriesSidebarCount = computed(() => {
  const used = activeCategories.value.filter((category) => Number(category?.usage_count || 0) > 0).length;
  if (used > 0 || activeCategories.value.length === 0) return used;
  return activeCategories.value.length;
});

// ── Rail-Flyout (Vorlage 6b) ────────────────────────────────────────────────
const rootRef = ref(null);
const allDocumentsItemRef = ref(null);
const railFlyoutSection = ref(null);
const railFlyoutTop = ref(0);
let flyoutCloseTimer = null;

const flyoutTitle = computed(() => ({
  arbeitsbereiche: 'Arbeitsbereiche',
  dokumente: 'Dokumente',
  notizen: 'Notizen',
  ordner: 'Ordner',
  tags: 'Tags',
  kategorien: 'Dokumenttypen',
}[railFlyoutSection.value] || ''));

const flyoutRows = computed(() => {
  const ui = settingsStore.settings.ui;
  switch (railFlyoutSection.value) {
    case 'arbeitsbereiche': {
      const rows = [];
      if (showCaseFiles.value) {
        rows.push({
          id: 'case-files', icon: 'mdi-folder-clock-outline', label: 'Dossiers',
          count: sidebarCounts.value.case_files_total, active: caseFilesActive.value && !activeCaseFileId.value,
          run: openCaseFiles,
        });
        // Kompakt: Favoriten und oberste Ebene, ohne Unterdossiers.
        for (const { item } of [...dossierTree.value.favorites, ...dossierTree.value.roots].slice(0, 12)) {
          rows.push({
            id: 'case-file-' + item.id, icon: item.icon, color: item.color, sub: true, label: item.title,
            count: item.document_count, active: activeCaseFileId.value === item.id, run: () => openCaseFile(item.id),
          });
        }
      }
      if (ui.sidebar_show_chat !== false) rows.push({
        id: 'chat', icon: 'mdi-brain', label: 'Wissen',
        count: null, active: props.chatActive && !props.dossiersActive, run: () => emit('open-chat'),
      });
      if (ui.sidebar_show_lernraum !== false) rows.push({
        id: 'lernraum', icon: 'mdi-cards-outline', label: 'Lernraum',
        count: openLearningMarkerCount.value, active: lernraumActive.value, run: () => openLernraum(),
      });
      return rows;
    }
    case 'dokumente': {
      const rows = [{
        id: 'all', icon: 'mdi-book-open-page-variant-outline', label: 'Alle Dokumente',
        count: allDocumentsSidebarCount.value, active: isViewActive('all'),
        run: () => emit('select-view', 'all'),
      }];
      if (ui.sidebar_show_recent !== false) rows.push({
        id: 'imports', icon: 'mdi-tray-arrow-down', label: 'Zuletzt hinzugefügt',
        count: importsSidebarCount.value, active: isViewActive('imports'),
        run: () => emit('select-view', 'imports'),
      });
      if (favoritesSidebarCount.value > 0) rows.push({
        id: 'favorites', icon: 'mdi-star-outline', label: 'Favoriten',
        count: favoritesSidebarCount.value, active: isViewActive('favorites'),
        run: () => emit('select-view', 'favorites'),
      });
      if (ui.sidebar_show_untagged !== false && untaggedSidebarCount.value > 0) rows.push({
        id: 'untagged', icon: 'mdi-tag-off-outline', label: 'Ohne Tags',
        count: untaggedSidebarCount.value, active: isViewActive('untagged'),
        run: () => emit('select-view', 'untagged'),
      });
      if (ui.sidebar_show_no_text !== false && noTextSidebarCount.value > 0) rows.push({
        id: 'no_text', icon: 'mdi-text-box-remove-outline', label: 'Nicht durchsuchbar',
        count: noTextSidebarCount.value, active: isViewActive('no_text'),
        run: () => emit('select-view', 'no_text'),
      });
      rows.push({
        id: 'correspondents', icon: 'mdi-account-group-outline', label: 'Korrespondenten',
        count: correspondentsSidebarCount.value || null, active: isViewActive('correspondents'),
        run: () => emit('select-view', 'correspondents'),
      });
      rows.push({
        id: 'categories', icon: 'mdi-file-document-multiple-outline', label: 'Dokumenttypen',
        count: categories.value.length || null, active: isViewActive('categories'),
        run: () => emit('select-view', 'categories'),
      });
      return rows;
    }
    case 'notizen':
      return [
        {
          id: 'notes', icon: 'mdi-note-outline', label: 'Alle Notizen',
          count: notesSidebarCount.value, active: isNoteViewActive('all'),
          run: () => emit('select-view', 'notes'),
        },
        {
          id: 'notes_thoughts', icon: 'mdi-thought-bubble-outline', label: 'Gedanken',
          count: thoughtSidebarCount.value, active: isNoteViewActive('thoughts'),
          run: () => emit('select-view', 'notes_thoughts'),
        },
        {
          id: 'notes_recent', icon: 'mdi-clock-edit-outline', label: 'Zuletzt bearbeitet',
          count: recentNotesSidebarCount.value, active: isNoteViewActive('recent'),
          run: () => emit('select-view', 'notes_recent'),
        },
        {
          id: 'notes_pinned', icon: 'mdi-pin-outline', label: 'Angepinnt',
          count: pinnedNotesSidebarCount.value, active: isNoteViewActive('pinned'),
          run: () => emit('select-view', 'notes_pinned'),
        },
      ];
    case 'ordner': {
      const rows = [{
        id: 'adoption', icon: 'mdi-folder-sync-outline', label: 'In Dossiers übernommen',
        count: null, active: false, run: openFolderAdoption,
      }];
      for (const folder of sortedFolderItems.value) {
        rows.push({
          id: folder.id,
          icon: folderSidebarIcon(folder, props.activeSavedSearchId === folder.id),
          label: folder.name,
          count: sidebarStore.savedSearchCount(folder.id),
          active: !props.dossiersActive && !props.chatActive && props.activeSavedSearchId === folder.id,
          run: () => emit('open-saved-search', folder.id),
        });
      }
      return rows;
    }
    case 'tags':
      return [{
        id: 'all-tags', icon: 'mdi-view-grid-outline', label: 'Alle Tags',
        count: totalTagsSidebarCount.value, active: !props.dossiersActive && !props.chatActive && props.isTagView,
        run: () => emit('open-tags-view'),
      }];
    case 'kategorien':
      return [{
        id: 'all-cats', icon: 'mdi-view-grid-outline', label: 'Alle Dokumenttypen',
        count: totalCategoriesSidebarCount.value, active: !props.dossiersActive && !props.chatActive && props.isCategoryView,
        run: () => emit('open-categories-view'),
      }];
    default:
      return [];
  }
});

const flyoutChips = computed(() => {
  if (railFlyoutSection.value === 'tags') {
    return topTagQuicklinks.value.map((tag) => ({
      id: tag.id, name: tag.name,
      count: sidebarStore.tagCount(tag.id, tag.usage_count ?? 0),
      active: !props.dossiersActive && !props.chatActive && !props.isTagView && props.activeTagId === tag.id,
      run: () => emit('apply-tag-filter', tag.id),
    }));
  }
  if (railFlyoutSection.value === 'kategorien') {
    return topCategoryQuicklinks.value.map((category) => ({
      id: category.id, name: category.name,
      count: Number(category.usage_count || 0),
      active: !props.dossiersActive && !props.chatActive && !props.isCategoryView && props.activeCategoryName === category.name,
      run: () => emit('apply-category-filter', category.name),
    }));
  }
  return [];
});

function onRailSectionEnter(key, evt) {
  if (!props.collapsed) return;
  if (flyoutCloseTimer) { clearTimeout(flyoutCloseTimer); flyoutCloseTimer = null; }
  const asideEl = rootRef.value;
  const listEl = evt?.currentTarget;
  if (asideEl && listEl) {
    const asideRect = asideEl.getBoundingClientRect();
    const listRect = listEl.getBoundingClientRect();
    railFlyoutTop.value = Math.max(8, Math.round(listRect.top - asideRect.top));
  }
  railFlyoutSection.value = key;
}

function scheduleFlyoutClose() {
  if (!props.collapsed) return;
  if (flyoutCloseTimer) clearTimeout(flyoutCloseTimer);
  flyoutCloseTimer = setTimeout(() => { railFlyoutSection.value = null; }, 160);
}

function keepFlyoutOpen() {
  if (flyoutCloseTimer) { clearTimeout(flyoutCloseTimer); flyoutCloseTimer = null; }
}

function runFlyout(item) {
  item?.run?.();
  railFlyoutSection.value = null;
  if (flyoutCloseTimer) { clearTimeout(flyoutCloseTimer); flyoutCloseTimer = null; }
}

function getAllDocumentsFlightTarget() {
  return allDocumentsItemRef.value?.getFlightTarget?.() || null;
}

defineExpose({ getAllDocumentsFlightTarget });

onBeforeUnmount(() => {
  if (flyoutCloseTimer) clearTimeout(flyoutCloseTimer);
});
</script>

<style scoped>
.sidebar-head {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 14px 16px 10px;
}

/* ── Section Header ───────────────────────────────────────────────────── */
.sidebar-section-header {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  min-height: 0;
  padding: 8px 10px 5px;
  margin-bottom: 4px;
  cursor: pointer;
  border-radius: 8px;
  user-select: none;
  gap: 8px;
  transition: background var(--pm-duration-fast) var(--pm-easing), margin-bottom var(--pm-duration-fast) var(--pm-easing);
}

.sidebar-section-header:hover {
  background: var(--pm-sidebar-hover);
}

.sidebar-section-header--title-action {
  cursor: default;
}

/* Statischer Kopf, nicht einklappbar (z. B. Arbeitsbereiche). */
.sidebar-section-header--static {
  cursor: default;
}

.sidebar-section-header--static:hover {
  background: transparent;
}

.sidebar-section-header-actions {
  display: inline-flex;
  align-items: center;
  justify-content: flex-end;
  flex: 0 0 auto;
  gap: 5px;
  margin-inline-start: auto;
  min-width: 0;
  opacity: 0;
  transform: translateX(3px);
  pointer-events: none;
  transition:
    opacity var(--pm-duration-fast) var(--pm-easing),
    transform var(--pm-duration-fast) var(--pm-easing);
}

.sidebar-section-header:hover .sidebar-section-header-actions,
.sidebar-section-header:focus-within .sidebar-section-header-actions {
  opacity: 1;
  transform: translateX(0);
  pointer-events: auto;
}

.sidebar-section-header-actions--folders {
  flex-basis: auto;
}

.sidebar-section-label--action {
  padding: 3px 2px;
  border: 0;
  border-radius: 4px;
  background: transparent;
  cursor: pointer;
  text-align: left;
  transition: color var(--pm-duration-fast) var(--pm-easing), opacity var(--pm-duration-fast) var(--pm-easing);
}

.sidebar-section-label--action:hover,
.sidebar-section-label--action:focus-visible {
  color: var(--pm-sidebar-text);
  opacity: 0.9;
}

.sidebar-section-label--action:focus-visible {
  outline: 2px solid rgba(var(--v-theme-primary), 0.7);
  outline-offset: 2px;
}

.sidebar-all-folders-menu {
  max-height: min(60vh, 440px);
  overflow-y: auto;
}

.sidebar-section-icon-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 22px;
  padding: 0;
  border: 0;
  border-radius: 7px;
  background: transparent;
  color: var(--pm-muted);
  cursor: pointer;
  transition: background var(--pm-duration-fast) var(--pm-easing), color var(--pm-duration-fast) var(--pm-easing);
}

.sidebar-section-icon-action:hover {
  background: var(--pm-sidebar-hover);
  color: var(--pm-sidebar-text);
}

.sidebar-section-icon-action:focus-visible {
  outline: 2px solid rgba(var(--v-theme-primary), 0.7);
  outline-offset: 1px;
}

@media (hover: none) {
  .sidebar-section-header-actions {
    opacity: 1;
    transform: none;
    pointer-events: auto;
  }
}

/* ── Zähler-Chip (nur im eingeklappten Zustand) ───────────────────────── */
.sidebar-section-count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 18px;
  height: 18px;
  padding: 0 6px;
  font-size: 0.68rem;
  font-weight: 600;
  line-height: 1;
  color: var(--pm-sidebar-chip-count);
  background: var(--pm-sidebar-chip-bg);
  border: 1px solid transparent;
  border-radius: 999px;
  white-space: nowrap;
  user-select: none;
  transition: color var(--pm-duration-fast) var(--pm-easing), background var(--pm-duration-fast) var(--pm-easing), border-color var(--pm-duration-fast) var(--pm-easing);
}

.sidebar-section-header:hover .sidebar-section-count {
  color: var(--pm-sidebar-chip-text);
  background: color-mix(in srgb, var(--pm-sidebar-chip-bg) 80%, var(--pm-sidebar-text));
}

/* ── Toggle button ────────────────────────────────────────────────────── */
.sidebar-section-toggle {
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  margin-left: 0;
  width: 20px;
  height: 20px;
  padding: 0;
  border: none;
  background: none;
  border-radius: 4px;
  cursor: pointer;
  color: var(--pm-sidebar-muted);
  opacity: 0.55;
  pointer-events: auto;
  transition: opacity var(--pm-duration-fast) var(--pm-easing), background var(--pm-duration-fast) var(--pm-easing), color var(--pm-duration-fast) var(--pm-easing);
}

.sidebar-section-header:hover .sidebar-section-toggle,
.sidebar-section-header:focus-within .sidebar-section-toggle,
.sidebar-section-header--collapsed .sidebar-section-toggle {
  opacity: 0.86;
}

.sidebar-section-toggle:hover {
  background: var(--pm-sidebar-hover);
  color: var(--pm-sidebar-text);
}

.sidebar-section-toggle:focus-visible {
  outline: 2px solid rgba(var(--v-theme-primary), 0.7);
  outline-offset: 1px;
  opacity: 1;
  pointer-events: auto;
}

/* ── Chevron rotation ─────────────────────────────────────────────────── */
.sidebar-section-toggle-icon {
  display: block;
  transition: transform var(--pm-duration-normal) var(--pm-easing);
}

.sidebar-section-header--collapsed .sidebar-section-toggle-icon {
  transform: rotate(-90deg);
}

/* ── Drawer animation ─────────────────────────────────────────────────── */
.sidebar-section-drawer {
  max-height: var(--pm-sidebar-section-open-height, 420px);
  overflow: hidden;
  opacity: 1;
  transition:
    max-height var(--pm-duration-normal) var(--pm-easing),
    opacity var(--pm-duration-fast) var(--pm-easing);
}

.sidebar-section-drawer--collapsed {
  max-height: 0;
  opacity: 0;
}

.sidebar-section-header--collapsed {
  margin-bottom: 0;
}

.sidebar-section-content {
  overflow: hidden;
  visibility: visible;
  transition: visibility 0s linear 0s;
}

/* Eingeklappte Items aus Tab-Reihenfolge entfernen */
.sidebar-section-drawer--collapsed .sidebar-section-content {
  visibility: hidden;
  transition: visibility 0s linear 0.24s;
}

/* ── Chip-Wolke (Tags & Dokumenttypen, Vorlage 6a) ────────────────────── */
.sidebar-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 5px 10px 6px;
}

/* Chips in der dunklen Seitenleiste: einheitlicher Sidebar-Chip-Ton (Kontur). */
.sidebar-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  max-width: 100%;
  padding: 4px 9px;
  border: 1px solid transparent;
  border-radius: 8px;
  background: var(--pm-sidebar-chip-bg);
  color: var(--pm-sidebar-chip-text);
  font-size: 0.78rem;
  font-weight: 500;
  line-height: 1.35;
  cursor: pointer;
  transition: background-color var(--pm-duration-slow, 340ms) var(--pm-easing), border-color var(--pm-duration-slow, 340ms) var(--pm-easing), color var(--pm-duration-slow, 340ms) var(--pm-easing);
}

.sidebar-chip:hover {
  background: color-mix(in srgb, var(--pm-sidebar-chip-bg) 82%, var(--pm-sidebar-text));
}

.sidebar-chip__label {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.sidebar-chip__count {
  flex: none;
  font-size: 0.68rem;
  font-weight: 600;
  color: var(--pm-sidebar-chip-count);
  font-variant-numeric: tabular-nums;
  transition: color var(--pm-duration-slow, 340ms) var(--pm-easing);
}

.sidebar-chip--active {
  background: color-mix(in srgb, var(--pm-accent) 16%, transparent);
  border-color: color-mix(in srgb, var(--pm-accent) 42%, transparent);
  color: var(--pm-accent);
}

.sidebar-chip--active .sidebar-chip__count {
  color: var(--pm-accent);
}

.sidebar-chip:focus-visible {
  outline: 2px solid color-mix(in srgb, var(--pm-accent) 55%, transparent);
  outline-offset: 1px;
}

/* ── Rail-Flyout (Vorlage 6b) ─────────────────────────────────────────── */
.sidebar-rail-flyout {
  position: absolute;
  left: calc(100% + 6px);
  z-index: 60;
  width: 216px;
  padding: 8px;
  background: var(--pm-app-surface-raised);
  border: 1px solid color-mix(in srgb, var(--pm-text) 13%, transparent);
  border-radius: 12px;
  box-shadow: 0 18px 44px rgba(0, 0, 0, 0.5);
  animation: sidebar-flyout-in 0.14s ease;
}

@keyframes sidebar-flyout-in {
  from { opacity: 0; transform: translateX(-4px); }
  to   { opacity: 1; transform: translateX(0); }
}

.sidebar-rail-flyout__arrow {
  position: absolute;
  left: -5px;
  top: 18px;
  width: 10px;
  height: 10px;
  background: var(--pm-app-surface-raised);
  border-left: 1px solid color-mix(in srgb, var(--pm-text) 13%, transparent);
  border-bottom: 1px solid color-mix(in srgb, var(--pm-text) 13%, transparent);
  transform: rotate(45deg);
}

.sidebar-rail-flyout__title {
  font-size: 0.66rem;
  font-weight: 600;
  letter-spacing: 0.09em;
  text-transform: uppercase;
  color: var(--pm-muted);
  padding: 5px 8px 6px;
}

.sidebar-rail-flyout__row {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 7px 9px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: var(--pm-text);
  cursor: pointer;
  text-align: left;
  font-size: 0.82rem;
  transition: background-color var(--pm-duration-slow, 340ms) var(--pm-easing);
}

.sidebar-rail-flyout__icon,
.sidebar-rail-flyout__label,
.sidebar-rail-flyout__count {
  transition: color var(--pm-duration-slow, 340ms) var(--pm-easing);
}

.sidebar-rail-flyout__row:hover {
  background: rgba(var(--v-theme-on-surface), 0.06);
}

.sidebar-rail-flyout__icon {
  flex: none;
  color: var(--pm-muted) !important;
}

.sidebar-rail-flyout__label {
  flex: 1 1 auto;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.sidebar-rail-flyout__count {
  flex: none;
  font-size: 0.72rem;
  font-weight: 600;
  color: var(--pm-muted);
  font-variant-numeric: tabular-nums;
}

.sidebar-rail-flyout__row--active {
  background: color-mix(in srgb, var(--pm-accent) 12%, transparent);
  box-shadow: none;
}

.sidebar-rail-flyout__row--active .sidebar-rail-flyout__label,
.sidebar-rail-flyout__row--active .sidebar-rail-flyout__count,
.sidebar-rail-flyout__row--active .sidebar-rail-flyout__icon {
  color: var(--pm-accent) !important;
}

.sidebar-chips--flyout {
  padding: 6px 4px 2px;
}

/* Dossiers: eingerückte Unterliste unter dem Eintrag „Dossiers". */
.sidebar-rail-flyout__row--sub { padding-left: 22px; }
.sidebar-rail-flyout__row--sub .sidebar-rail-flyout__icon {
  color: color-mix(in srgb, var(--row-accent) 80%, var(--pm-text)) !important;
}

.sidebar-dossiers {
  padding: 0 0 4px 8px;
}

.sidebar-dossiers__label {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 6px 10px 2px;
  font-size: 0.68rem;
  font-weight: 600;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--pm-sidebar-muted);
}

.sidebar-dossier-toggle {
  display: grid;
  place-items: center;
  width: 22px;
  height: 22px;
  border-radius: 6px;
  color: var(--pm-sidebar-muted);
}

.sidebar-dossier-toggle:hover {
  color: var(--pm-sidebar-text);
  background: var(--pm-sidebar-hover);
}

/* Chips im weißen Rail-Flyout tragen den hellen Inhalts-Chip-Ton (nicht den
   dunklen Sidebar-Ton), da der Flyout ein heller, angehobener Popover ist. */
.sidebar-chips--flyout .sidebar-chip {
  background: var(--pm-chip-bg);
  color: var(--pm-chip-text);
}

.sidebar-chips--flyout .sidebar-chip:hover {
  background: color-mix(in srgb, var(--pm-chip-bg) 82%, var(--pm-chip-text));
}

.sidebar-chips--flyout .sidebar-chip__count {
  color: var(--pm-chip-count);
}

.sidebar-chips--flyout .sidebar-chip--active {
  background: color-mix(in srgb, var(--pm-accent) 16%, transparent);
  color: var(--pm-accent);
}

.sidebar-chips--flyout .sidebar-chip--active .sidebar-chip__count {
  color: var(--pm-accent);
}

/* Touch-Geräte: Toggle immer sichtbar */
@media (hover: none) {
  .sidebar-section-toggle {
    opacity: 1;
    pointer-events: auto;
  }
}
</style>
