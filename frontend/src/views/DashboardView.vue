<template>
  <section class="dashboard" aria-label="Übersicht">
    <div class="dashboard__scroll">
      <!-- 1) Kopfzeile -->
      <header class="dash-head">
        <div class="dash-head__intro">
          <h1 class="dash-head__greeting">{{ greeting }}</h1>
          <p class="dash-head__meta">{{ headMeta }}</p>
        </div>
        <div class="dash-head__actions">
          <button
            v-if="showImportAction"
            type="button"
            class="dash-btn dash-btn--quick dash-btn--import"
            @click="emit('import-document')"
          >
            <v-icon size="16">mdi-tray-arrow-down</v-icon>
            Dokument importieren
            <span v-if="mailNews.attachments" class="dash-btn__news" :title="mailNewsLabel(mailNews)"
              :aria-label="mailNewsLabel(mailNews)">{{ mailNews.attachments }} neu</span>
          </button>
          <button
            v-if="showNoteAction"
            type="button"
            class="dash-btn dash-btn--quick dash-btn--note"
            @click="emit('create-note')"
          >
            <v-icon size="16">mdi-note-plus-outline</v-icon>
            Notiz schreiben
          </button>
          <button
            type="button"
            class="dash-btn"
            :class="{ 'dash-btn--primary': editing }"
            @click="onWidgetAction"
          >
            <v-icon size="15">{{ editing ? 'mdi-check' : 'mdi-view-dashboard-edit-outline' }}</v-icon>
            {{ editing ? 'Fertig' : 'Anpassen' }}
          </button>
        </div>
      </header>

      <!-- Hintergrundläufe, die wiederholt fehlschlagen (nur Administratoren) -->
      <div v-if="backgroundWarnings.length" class="dash-warning" role="status" data-background-warning>
        <v-icon size="18" class="dash-warning__icon">mdi-alert-outline</v-icon>
        <div class="dash-warning__text">
          <div v-for="warning in backgroundWarnings" :key="warning.key" class="dash-warning__line">
            <strong>{{ warning.label }}</strong> {{ warning.text }}
            <span v-if="warning.error" class="dash-warning__error">{{ warning.error }}</span>
          </div>
        </div>
        <button type="button" class="dash-btn dash-warning__action" @click="ui.openSettings('background')">
          Ansehen
        </button>
      </div>

      <!-- Leerer Zustand -->
      <div v-if="isEmpty" class="dash-empty">
        <div class="dash-empty__icon"><v-icon size="34">mdi-view-dashboard-outline</v-icon></div>
        <h2 class="dash-empty__title">Noch keine Dokumente</h2>
        <p class="dash-empty__text">Sobald du dein erstes Dokument ablegst, erscheinen hier Kennzahlen und Auswertungen.</p>
      </div>

      <!--
        Phase 2: Konfigurierbares Board. Die Widgets (components/dashboard/,
        gespeist aus der Registry) liegen in einem gridstack-Raster, das sich im
        Bearbeitungsmodus verschieben/skalieren lässt; Layout wird gemerkt.
      -->
      <DashboardBoard ref="dashboardBoard" v-show="!isEmpty" v-model:editing="editing" />
    </div>
  </section>
</template>

<script setup>
import { mailNewsLabel, useMailNews } from '../composables/useMailNews.js';
import { computed, onBeforeUnmount, onMounted, provide, ref } from 'vue';
import { storeToRefs } from 'pinia';
import { useAuthStore } from '../stores/auth.js';
import { useDashboardStore } from '../stores/dashboard.js';
import { useSettingsStore } from '../stores/settings.js';
import { useUiStore } from '../stores/ui.js';
import { getBackgroundWarnings } from '../api/system.js';
import { DASHBOARD_ACTIONS } from '../components/dashboard/dashboardShared.js';
import DashboardBoard from '../components/dashboard/DashboardBoard.vue';
import '../components/dashboard/dashboard.css';

const emit = defineEmits([
  'import-document',
  'create-note',
  'open-document',
  'attention-select',
  'open-correspondent',
  'show-all-recent',
  'search-term',
  'year-select',
]);

const dashboardStore = useDashboardStore();
const settingsStore = useSettingsStore();
const auth = useAuthStore();
const ui = useUiStore();
const { overview, hasLoadedOnce } = storeToRefs(dashboardStore);

// Hinweis bei wiederholt fehlgeschlagenen Hintergrundläufen (Reiter „Hintergrund“ ist admin-only).
const backgroundWarnings = ref([]);
async function loadBackgroundWarnings() {
  if (!auth.isAdmin) return;
  try {
    const data = await getBackgroundWarnings();
    backgroundWarnings.value = Array.isArray(data?.warnings) ? data.warnings : [];
  } catch {
    backgroundWarnings.value = [];
  }
}

// Bearbeitungsmodus des Boards (Umschalter sitzt in der Kopfzeile).
const editing = ref(false);
const dashboardBoard = ref(null);

function openWidgetManager() {
  dashboardBoard.value?.openManager();
}

function onWidgetAction() {
  if (editing.value) {
    editing.value = false;
    return;
  }
  openWidgetManager();
}

// Host-Aktionen: die Widgets lesen ihre Daten selbst aus dem Store und melden
// Interaktionen über diesen provide/inject-Kanal zurück, der sie auf die
// bestehenden Component-Events des Elternteils (DocumentsWorkspace) abbildet.
provide(DASHBOARD_ACTIONS, {
  openCorrespondent: (correspondent = null) => emit('open-correspondent', correspondent),
  openDocument: (id) => emit('open-document', id),
  attentionSelect: (key) => emit('attention-select', key),
  showAllRecent: () => emit('show-all-recent'),
  searchTerm: (term) => emit('search-term', term),
  yearSelect: (payload) => emit('year-select', payload),
});

function refreshAfterNoteSave() {
  void dashboardStore.fetchOverview();
}

onMounted(() => {
  window.addEventListener('papermind:note-content-saved', refreshAfterNoteSave);
  void dashboardStore.fetchOverview();
  void loadBackgroundWarnings();
});

onBeforeUnmount(() => {
  window.removeEventListener('papermind:note-content-saved', refreshAfterNoteSave);
});

const isEmpty = computed(() => hasLoadedOnce.value && overview.value.stats.documents_total === 0);
const mailNews = useMailNews();
const showImportAction = computed(() => settingsStore.settings.ui.dashboard_show_import_action !== false);
const showNoteAction = computed(() => settingsStore.settings.ui.dashboard_show_note_action !== false);

// ── Kopfzeile ───────────────────────────────────────────────────────────────
const userGreetingName = computed(() => {
  const name = auth.user?.display_name || auth.username;
  return String(name || '').trim();
});

const greeting = computed(() => {
  const h = new Date().getHours();
  const part = h < 5 ? 'Gute Nacht' : h < 11 ? 'Guten Morgen' : h < 18 ? 'Guten Tag' : 'Guten Abend';
  return userGreetingName.value ? `${part}, ${userGreetingName.value}!` : part;
});

const headMeta = computed(() =>
  new Date().toLocaleDateString('de-DE', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })
);
</script>

<style scoped>
.dash-warning {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 16px;
  padding: 10px 12px 10px 14px;
  border-radius: 12px;
  border: 1px solid color-mix(in srgb, var(--pm-warning) 45%, transparent);
  background: color-mix(in srgb, var(--pm-warning) 10%, transparent);
  font-size: 13px;
  line-height: 1.45;
  flex: none;
}

.dash-warning__icon {
  color: var(--pm-warning);
  flex: none;
}

.dash-warning__text {
  flex: 1;
  min-width: 0;
}

.dash-warning__error {
  display: block;
  font-size: 12px;
  opacity: 0.75;
  word-break: break-word;
}

.dash-warning__action {
  flex: none;
}
</style>
