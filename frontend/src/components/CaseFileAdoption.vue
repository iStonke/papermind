<template>
  <!-- Hinweis, solange alte Ordner neben den Dossiers bestehen -->
  <div v-if="state?.active" class="adoption-banner" :class="{ complete: state.complete }" role="status">
    <v-icon size="20">{{ state.complete ? 'mdi-check-circle-outline' : 'mdi-folder-sync-outline' }}</v-icon>
    <div class="adoption-banner__text">
      <strong>Ordner in Dossiers übernommen</strong>
      <span>{{ summary }}</span>
    </div>
    <v-btn variant="tonal" size="small" color="primary" @click="open = true">Abgleich ansehen</v-btn>
  </div>

  <BaseDialog v-model="open" title="Ordner und Dossiers abgleichen" icon="mdi-folder-sync-outline"
    width="min(760px, 100vw)" max-width="100%" scrollable :loading="busy"
    :primary-text="state?.active ? 'Ordnerbereich entfernen' : 'Schließen'"
    :primary-disabled="!!state?.active && !state.complete" @primary="primary">
    <div class="adoption">
      <p class="adoption__intro">
        Jeder intelligente Ordner wurde als Dossier mit denselben Regeln angelegt. Verglichen wird Dokument für
        Dokument: Erst wenn alle Ordner übereinstimmen, lässt sich der alte Ordnerbereich entfernen.
        Die Ordner werden dabei nur ausgeblendet, nicht gelöscht.
      </p>
      <div v-if="error" class="adoption__error" role="alert">{{ error }}</div>
      <div class="adoption__toolbar">
        <span class="adoption__score" :class="{ ok: state?.complete }">
          {{ state?.matching ?? 0 }} von {{ state?.active ?? 0 }} stimmen überein
        </span>
        <v-btn v-if="unadopted" size="small" variant="text" prepend-icon="mdi-folder-plus-outline"
          :disabled="busy" @click="run(store.adoptMissing)">Fehlende übernehmen</v-btn>
        <v-btn size="small" variant="text" prepend-icon="mdi-refresh" :disabled="busy"
          @click="run(store.loadAdoption)">Neu prüfen</v-btn>
      </div>
      <table class="adoption__table">
        <thead>
          <tr><th>Ordner</th><th class="num">Dokumente</th><th>Dossier</th><th class="num">Dokumente</th><th>Status</th></tr>
        </thead>
        <tbody>
          <template v-for="item in state?.items || []" :key="item.folder_id">
            <tr :class="'state-' + item.state">
              <td class="name">{{ item.name }}</td>
              <td class="num">{{ item.folder_count ?? '–' }}</td>
              <td>
                <button v-if="item.case_file_id" type="button" class="adoption__link"
                  @click="openFile(item.case_file_id)">{{ item.case_file_title }}</button>
                <span v-else class="muted">nicht vorhanden</span>
              </td>
              <td class="num">{{ item.file_count ?? '–' }}</td>
              <td><span class="adoption__state">
                <v-icon size="15">{{ STATES[item.state].icon }}</v-icon>{{ STATES[item.state].label }}
              </span></td>
            </tr>
            <tr v-if="item.missing_count || item.extra_count" class="adoption__detail">
              <td colspan="5">
                <p v-if="item.missing_count">
                  <strong>Fehlt im Dossier ({{ item.missing_count }}):</strong> {{ names(item.missing, item.missing_count) }}
                </p>
                <p v-if="item.extra_count">
                  <strong>Zusätzlich im Dossier ({{ item.extra_count }}):</strong> {{ names(item.extra, item.extra_count) }}
                </p>
              </td>
            </tr>
          </template>
        </tbody>
      </table>
      <p v-if="state?.active && !state.complete" class="adoption__hint">
        Abweichungen entstehen, wenn ein Ordner oder sein Dossier nach der Übernahme geändert wurde, etwa durch
        ausgeschlossene oder manuell zugeordnete Dokumente. Gleiche das Dossier an und prüfe erneut.
      </p>
    </div>
  </BaseDialog>
</template>

<script setup>
// Abgleich der übernommenen intelligenten Ordner mit ihren Dossiers (Etappe 3).
import { computed, onMounted, ref, watch } from 'vue';
import { storeToRefs } from 'pinia';
import { useRoute, useRouter } from 'vue-router';
import BaseDialog from './BaseDialog.vue';
import { useCaseFileStore } from '../stores/caseFiles.js';
import { useSidebarStore } from '../stores/sidebar.js';
import { useNotifications } from '../stores/notifications.js';
import { useDocumentTitles } from '../composables/useDocumentTitles.js';

const { formatFilename } = useDocumentTitles();

const STATES = {
  ok: { label: 'Stimmt überein', icon: 'mdi-check-circle-outline' },
  mismatch: { label: 'Abweichung', icon: 'mdi-alert-circle-outline' },
  unadopted: { label: 'Nicht übernommen', icon: 'mdi-folder-alert-outline' },
  invalid: { label: 'Regel ungültig', icon: 'mdi-alert-outline' },
};

const store = useCaseFileStore();
const sidebar = useSidebarStore();
const { notify } = useNotifications();
const route = useRoute();
const router = useRouter();
const { adoption: state, adoptionBusy: busy } = storeToRefs(store);
const open = ref(false);
const error = ref('');

const unadopted = computed(() => (state.value?.items || []).some((item) => item.state === 'unadopted'));
const summary = computed(() => {
  const value = state.value;
  if (!value) return '';
  if (value.complete) return 'Alle ' + value.active + ' Ordner stimmen überein – der alte Ordnerbereich kann entfernt werden.';
  return value.matching + ' von ' + value.active + ' Ordnern stimmen überein.';
});

function names(items, total) {
  const list = items.map((doc) => formatFilename(doc.title) || 'Ohne Titel').join(', ');
  return total > items.length ? list + ' und ' + (total - items.length) + ' weitere' : list;
}

async function run(action) {
  error.value = '';
  try {
    return await action();
  } catch (e) {
    error.value = e?.message || 'Der Abgleich ist fehlgeschlagen.';
    return null;
  }
}

async function refreshFolders() {
  await Promise.allSettled([sidebar.fetchSavedSearches(), sidebar.fetchCounts()]);
}

async function primary() {
  if (!state.value?.active) { open.value = false; return; }
  const result = await run(store.retireFolders);
  if (!result) return;
  await refreshFolders();
  open.value = false;
  notify({ type: 'success', message: 'Der alte Ordnerbereich wurde entfernt. Die Ordner lassen sich über die Dossier-Optionen wieder einblenden.' });
}

async function restore() {
  const result = await run(store.restoreFolders);
  if (!result) {
    notify({ type: 'error', message: error.value });
    return;
  }
  await refreshFolders();
  notify({ type: 'success', message: 'Die Ordner sind wieder in der Seitenleiste.' });
}

function openFile(id) {
  open.value = false;
  router.push({ name: 'case-files', params: { fileId: id } });
}

// Die Seitenleiste verlinkt mit ?abgleich=1 direkt auf den Dialog.
watch(() => route.query.abgleich, (value) => {
  if (!value) return;
  open.value = true;
  const { abgleich, ...query } = route.query;
  router.replace({ query });
}, { immediate: true });
watch(open, (value) => { if (value) run(store.loadAdoption); });
onMounted(() => { if (!state.value) store.loadAdoption().catch(() => {}); });

defineExpose({ restore });
</script>

<style scoped>
.adoption-banner {
  display: flex; align-items: center; gap: 12px; margin: 0 0 18px; padding: 12px 14px; border-radius: 14px;
  background: rgba(var(--v-theme-primary), .07); border: 1px solid rgba(var(--v-theme-primary), .18);
  color: rgb(var(--v-theme-on-surface));
}
.adoption-banner > .v-icon { color: rgb(var(--v-theme-primary)); }
.adoption-banner.complete { background: rgba(var(--v-theme-success), .08); border-color: rgba(var(--v-theme-success), .25); }
.adoption-banner.complete > .v-icon { color: rgb(var(--v-theme-success)); }
.adoption-banner__text { display: flex; flex-direction: column; flex: 1; min-width: 0; font-size: .88rem; }
.adoption-banner__text span { opacity: .72; }

/* Teleportierter Dialog: nur --v-theme-*-Tokens verfügbar. */
.adoption { display: flex; flex-direction: column; gap: 12px; font-size: .88rem; }
.adoption__intro, .adoption__hint { margin: 0; opacity: .76; line-height: 1.45; }
.adoption__error { padding: 8px 12px; border-radius: 10px; color: rgb(var(--v-theme-error)); background: rgba(var(--v-theme-error), .08); }
.adoption__toolbar { display: flex; align-items: center; gap: 4px; }
.adoption__score { margin-right: auto; font-weight: 600; }
.adoption__score.ok { color: rgb(var(--v-theme-success)); }
.adoption__table { width: 100%; border-collapse: collapse; }
.adoption__table th {
  text-align: left; font-size: .74rem; font-weight: 600; text-transform: uppercase; letter-spacing: .03em;
  opacity: .6; padding: 0 8px 6px;
}
.adoption__table td { padding: 8px; border-top: 1px solid rgba(var(--v-theme-on-surface), .08); vertical-align: top; }
.adoption__table .num { text-align: right; font-variant-numeric: tabular-nums; width: 90px; }
.adoption__table .name { font-weight: 550; }
.adoption__table .muted { opacity: .55; }
.adoption__link { color: rgb(var(--v-theme-primary)); text-align: left; }
.adoption__link:hover { text-decoration: underline; }
.adoption__state { display: inline-flex; align-items: center; gap: 5px; white-space: nowrap; }
.state-ok .adoption__state { color: rgb(var(--v-theme-success)); }
.state-mismatch .adoption__state, .state-unadopted .adoption__state { color: rgb(var(--v-theme-warning)); }
.state-invalid .adoption__state { color: rgb(var(--v-theme-error)); }
.adoption__detail td { border-top: 0; padding-top: 0; font-size: .82rem; opacity: .8; }
.adoption__detail p { margin: 0 0 2px; }
</style>
