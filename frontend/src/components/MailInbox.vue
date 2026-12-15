<template>
  <section class="mail-inbox" aria-label="Mail-Inbox" @click.stop @drop.stop.prevent @dragover.stop.prevent
    @keydown="onKeydown">
    <div v-if="missing" class="mail-empty">
      <PmEmptyState icon="mdi-email-outline" title="Kein Mail-Konto verbunden"
        subtitle="Verbinde iCloud Mail, um PDF-Anhänge zu importieren.">
        <v-btn ref="setup" variant="text" color="primary" @click="ui.openSettings('mail_inbox')">
          Mail-Konto einrichten
        </v-btn>
      </PmEmptyState>
    </div>
    <template v-else>
      <div class="mail-tools">
        <v-text-field ref="search" v-model="query" placeholder="Absender, Betreff, Datei"
          aria-label="Geladene Anhänge durchsuchen" prepend-inner-icon="mdi-magnify"
          density="compact" variant="outlined" rounded="lg" clearable hide-details />
        <nav class="mail-tabs" aria-label="Dokumentstatus">
          <button v-for="tab in mailTabs" :key="tab" type="button" :aria-pressed="active === tab"
            @click="active = tab">{{ tab }}<span v-if="totals[tab]">{{ totals[tab] }}</span></button>
        </nav>
        <v-menu v-if="folders.length > 2" location="bottom end">
          <template #activator="{ props: menu }">
            <button v-bind="menu" type="button" class="mail-folder-btn" :class="{ 'is-filtered': folderFilter }"
              :aria-label="'Ordner filtern: ' + folderLabel">
              <v-icon size="16" aria-hidden="true">mdi-folder-outline</v-icon>
              <span>{{ folderLabel }}</span>
              <v-icon size="16" aria-hidden="true">mdi-chevron-down</v-icon>
            </button>
          </template>
          <v-list density="compact" class="mail-folder-menu" :selected="[folderFilter]" mandatory
            @update:selected="([value]) => { folderFilter = value ?? ''; }">
            <v-list-item v-for="folder in folders" :key="folder.value" :value="folder.value" :title="folder.title">
              <template #append><span class="mail-folder-count">{{ folderCounts[folder.value] || '' }}</span></template>
            </v-list-item>
          </v-list>
        </v-menu>
      </div>
      <div v-if="notice" class="mail-band" :class="'is-' + notice.tone" role="status" aria-live="polite">
        <v-icon size="17" aria-hidden="true">{{ notice.icon }}</v-icon>
        <span class="mail-band-text" :title="notice.detail">{{ notice.text }}</span>
        <v-btn v-if="notice.action" variant="text" size="small" :disabled="busy" @click="notice.run">{{ notice.action }}</v-btn>
        <v-btn v-if="notice.dismiss" icon="mdi-close" variant="text" size="x-small" aria-label="Hinweis schließen"
          @click="dismissNotice(notice)" />
      </div>
      <div v-if="active === 'Offen' && ballastOffer" class="mail-band is-offer" role="status">
        <v-icon size="17" aria-hidden="true">mdi-autorenew</v-icon>
        <span class="mail-band-text">{{ ballastOffer.label }} kam in {{ ballastOffer.mails }} Mails. Künftig automatisch ignorieren?</span>
        <v-btn variant="text" size="small" :disabled="busy" @click="declineOffer">Nicht fragen</v-btn>
        <v-btn variant="tonal" size="small" color="primary" :disabled="busy" @click="acceptOffer">Immer ignorieren</v-btn>
      </div>
      <div v-if="active === 'Erledigt'" class="mail-done-filters" role="group" aria-label="Erledigte filtern">
        <button type="button" :aria-pressed="!doneFilter" @click="doneFilter = ''">Alle</button>
        <button v-for="filter in doneFilters" :key="filter" type="button" :aria-pressed="doneFilter === filter"
          @click="doneFilter = filter">{{ filter }}<span v-if="totals[filter]">{{ totals[filter] }}</span></button>
      </div>
      <v-progress-linear v-if="busy && items.length" indeterminate aria-label="Laden" color="primary" height="2" />
      <div ref="list" class="mail-list" :aria-busy="busy">
        <div v-if="busy && !items.length" class="mail-skeleton" aria-label="Mails werden geladen">
          <div v-for="n in 3" :key="n" class="mail-skeleton-card">
            <span class="mail-skeleton-thumb" /><span class="mail-skeleton-lines"><i /><i /><i /></span>
          </div>
        </div>
        <section v-for="[title, entries] in groups" :key="title">
          <button type="button" class="mail-group" :aria-expanded="!collapsed.has(title)" @click="toggle(title)">
            <v-icon size="16">{{ collapsed.has(title) ? 'mdi-chevron-right' : 'mdi-chevron-down' }}</v-icon>
            {{ title }} <span>{{ entries.length }}</span>
          </button>
          <div v-if="!collapsed.has(title) && active === 'Offen'">
            <article v-for="mail in entries" :key="mail.key" class="mail-row"
              :class="{ 'is-new': mail.isNew, 'is-selected': mail.open.some(isSelected) }">
              <div class="mail-body">
                <div class="mail-head" @click="toggleMail(mail)">
                  <span class="mail-top">
                    <span v-if="mail.isNew" class="mail-new" role="img" aria-label="Neu"></span>
                    <span class="mail-from" :title="mail.first.sender">{{ mail.first.from }}</span>
                    <span v-if="showFolder" class="mail-folder" :title="mail.first.label">{{ mail.first.label }}</span>
                    <time class="mail-date" :datetime="mail.first.date" :title="fullDate(mail.first.date)">
                      {{ relativeMailDate(mail.first.date) }}
                    </time>
                  </span>
                  <span class="mail-subject" :title="mail.first.subject">{{ mail.first.subject?.trim() || 'Ohne Betreff' }}</span>
                </div>
                <ul class="mail-attachments" :class="{ 'is-multi': mail.attachments.length > 1 }">
                  <li v-for="item in mail.attachments" :key="rowKey(item)" v-mail-preview="item"
                    class="mail-attachment" :data-key="rowKey(item)" :data-status="mailStatus(item)">
                    <span class="mail-check">
                      <input v-if="matchesTab(item, 'Offen')" :id="'mail-att-' + rowKey(item)" v-model="selected"
                        type="checkbox" :value="item" :disabled="busy" />
                      <v-icon v-else-if="item.document_id" size="18" class="mail-state is-archived"
                        aria-label="Archiviert">mdi-check-circle-outline</v-icon>
                      <v-icon v-else size="17" class="mail-state" aria-label="Ignoriert">mdi-eye-off-outline</v-icon>
                    </span>
                    <button type="button" class="mail-page" :aria-label="'Vorschau: ' + item.name" title="Vorschau (↵)"
                      @click="openViewer(item)">
                      <img v-if="item.thumb" :src="item.thumb" alt="" />
                      <v-icon v-else size="18" class="mail-pdf" aria-hidden="true">mdi-file-pdf-box</v-icon>
                    </button>
                    <label v-if="matchesTab(item, 'Offen')" class="mail-file" :for="'mail-att-' + rowKey(item)">
                      <span class="mail-name" :title="item.name">{{ item.name }}</span>
                      <v-icon v-if="(item.previewFailed || item.unverified) && !item.checked" size="15"
                        class="mail-unverified" title="Archivstatus ungeprüft" aria-label="Archivstatus ungeprüft">
                        mdi-help-circle-outline
                      </v-icon>
                    </label>
                    <span v-else class="mail-file">
                      <span class="mail-name" :title="item.name">{{ item.name }}</span>
                      <button v-if="item.document_id" class="mail-link" type="button" @click="emit('open-document', item.document_id)">
                        Archiviert · öffnen
                      </button>
                      <span v-else class="mail-note">{{ item.by_rule ? 'Automatisch ignoriert' : 'Ignoriert' }}</span>
                    </span>
                    <span class="mail-facts">{{ facts(item) }}</span>
                  </li>
                </ul>
              </div>
            </article>
          </div>
          <div v-else-if="!collapsed.has(title)" class="mail-done-list">
            <div v-for="item in entries" :key="rowKey(item)" class="mail-done-row"
              :data-key="rowKey(item)" :data-status="mailStatus(item)">
              <span class="mail-done-main">
                <span class="mail-from" :title="item.sender">{{ item.from }}</span>
                <span class="mail-name" :title="item.name">{{ item.name }}</span>
              </span>
              <button v-if="item.document_id" class="mail-link" type="button" @click="emit('open-document', item.document_id)">
                <v-icon size="14">mdi-check-circle-outline</v-icon> Archiviert · öffnen
              </button>
              <button v-else class="mail-link is-restore" type="button" :disabled="busy || item.stateUnavailable"
                :title="item.by_rule ? 'Automatisch ignoriert: alle Anhänge mit diesem Namen von diesem Absender wieder anzeigen' : undefined"
                @click="ignore(item)">
                <v-icon size="14">mdi-restore</v-icon> {{ item.by_rule ? 'Regel aufheben' : 'Wiederherstellen' }}
              </button>
              <time class="mail-date" :datetime="item.date" :title="fullDate(item.date)">{{ relativeMailDate(item.date) }}</time>
            </div>
          </div>
        </section>
        <div v-if="emptyState" class="mail-empty-state" role="status">
          <PmEmptyState :icon="emptyState.icon" :title="emptyState.title" :subtitle="emptyState.subtitle">
            <v-btn v-if="emptyState.action" variant="text" color="primary" @click="emptyState.run">{{ emptyState.action }}</v-btn>
          </PmEmptyState>
        </div>
        <div v-if="items.length && !loadErrors.length && (hiddenMails > 0 || pending.length)" class="mail-more-row">
          <span class="mail-more-info">
            {{ shownMailKeys.size }} {{ shownMailKeys.size === 1 ? 'Mail' : 'Mails' }} angezeigt<template
              v-if="hiddenMails > 0"> · {{ hiddenMails }} weitere geladen</template>
          </span>
          <v-btn variant="tonal" size="small" :loading="busy" :disabled="busy" prepend-icon="mdi-chevron-down"
            @click="showMore">Ältere Mails anzeigen</v-btn>
        </div>
      </div>
      <v-dialog :model-value="!!viewer" max-width="880" scrollable @update:model-value="value => !value && closeViewer()">
        <v-card v-if="viewer" class="mail-viewer" aria-label="Anhangvorschau" @keydown="onViewerKeydown">
          <header class="mail-viewer-head">
            <div class="mail-viewer-title">
              <strong :title="viewer.item.name">{{ viewer.item.name }}</strong>
              <small>{{ viewer.item.from }} · {{ relativeMailDate(viewer.item.date) }}</small>
            </div>
            <span class="mail-viewer-position">{{ viewerPosition }}</span>
            <v-btn icon="mdi-close" variant="text" size="small" aria-label="Vorschau schließen" @click="closeViewer" />
          </header>
          <div class="mail-viewer-stage">
            <v-btn class="mail-viewer-flip" icon="mdi-chevron-left" variant="tonal" size="small" aria-label="Vorherige Seite"
              :disabled="viewer.page <= 0" @click="flip(-1)" />
            <img v-if="viewer.url" :src="viewer.url" :alt="'Seite ' + (viewer.page + 1) + ' von ' + viewer.item.name" />
            <p v-else-if="viewer.failed" class="mail-viewer-failed">Vorschau nicht verfügbar.</p>
            <v-progress-circular v-else indeterminate color="primary" aria-label="Seite wird geladen" />
            <v-btn class="mail-viewer-flip" icon="mdi-chevron-right" variant="tonal" size="small" aria-label="Nächste Seite"
              :disabled="!viewer.item.pages || viewer.page >= viewer.item.pages - 1" @click="flip(1)" />
          </div>
          <footer class="mail-viewer-foot">
            <span class="mail-viewer-page">Seite {{ viewer.page + 1 }} von {{ viewer.item.pages || '…' }}</span>
            <span class="mail-viewer-keys">← → blättern · ↑ ↓ Anhang wechseln</span>
            <template v-if="matchesTab(viewer.item, 'Offen')">
              <v-btn v-if="!viewer.item.stateUnavailable" variant="text" :disabled="busy" @click="ignore(viewer.item)">Ignorieren</v-btn>
              <v-btn variant="tonal" :disabled="busy" @click="toggleItem(viewer.item)">
                {{ isSelected(viewer.item) ? 'Abwählen' : 'Auswählen' }}
              </v-btn>
              <v-btn color="primary" variant="flat" :disabled="busy || disabled" @click="take([viewer.item])">Nur diesen übernehmen</v-btn>
            </template>
            <v-btn v-else-if="viewer.item.document_id" variant="tonal" color="success"
              @click="emit('open-document', viewer.item.document_id)">Archiviert · öffnen</v-btn>
            <v-btn v-else-if="!viewer.item.stateUnavailable" variant="tonal" :disabled="busy" @click="ignore(viewer.item)">
              Wiederherstellen
            </v-btn>
          </footer>
        </v-card>
      </v-dialog>
    </template>
  </section>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import {
  doneFilters, formatSelectionSize, formatMailSize, groupMails, mailBytes, mailGroups, mailKey, mailStatus, mailTabs,
  matchesTab, relativeMailDate, inTab, settledBucket,
} from '../utils/mailStatus.js';
import { useMailPreviews } from '../composables/useMailPreviews.js';
import PmEmptyState from './PmEmptyState.vue';
import { useUiStore } from '../stores/ui.js';
import { useNotifications } from '../stores/notifications';
import { markMailNewsSeen } from '../composables/useMailNews.js';
import { apiFetch } from '../api/client.js';

const MAX_BYTES = 75 * 1024 * 1024;
const WARN_BYTES = 60 * 1024 * 1024;
const props = defineProps({ disabled: Boolean });
const emit = defineEmits(['files', 'close', 'open-document']);
const ui = useUiStore();
const { notify } = useNotifications();
const missing = ref(false);
const setup = ref(null);
const search = ref(null);
const list = ref(null);
watch(() => ui.settingsOpen, (open, wasOpen) => {
  if (wasOpen && !open && (missing.value || loadErrors.value.length)) reload();
});
const items = ref([]);
const selected = ref([]);
const query = ref('');
const busy = ref(false);
const error = ref('');
const loadErrors = ref([]);
const stateWarning = ref('');
const stateIssue = ref('');
const noticeDismissed = ref('');
const inbox = { folder: 'INBOX', label: 'Posteingang', before: 0, validity: 0 };
const pending = ref([inbox]);
const controller = new AbortController();
const folderFilter = ref('');
const folders = computed(() => [
  { title: 'Alle Ordner', value: '' },
  ...Array.from(new Map(items.value.map(item => [item.folder, item.label])),
    ([value, title]) => ({ value, title })),
]);
const results = computed(() => items.value.filter(item =>
  (!folderFilter.value || folderFilter.value === item.folder) &&
  [item.label, item.name, item.sender, item.subject].join(' ').toLowerCase().includes((query.value || '').trim().toLowerCase())
));
const active = ref('Offen');
const collapsed = ref(new Set());
function toggle(title) {
  if (collapsed.value.has(title)) collapsed.value.delete(title);
  else collapsed.value.add(title);
}
const doneFilter = ref('');
const showFolder = computed(() => folders.value.length > 2 && !folderFilter.value);
const folderLabel = computed(() => folders.value.find(folder => folder.value === folderFilter.value)?.title || 'Alle Ordner');
// Open attachments per folder, so the menu shows where work is waiting.
const folderCounts = computed(() => {
  const counts = { '': 0 };
  for (const item of items.value) {
    if (!inTab(item, 'Offen')) continue;
    counts[''] += 1;
    counts[item.folder] = (counts[item.folder] || 0) + 1;
  }
  return counts;
});
const totals = computed(() => Object.fromEntries([...mailTabs, ...doneFilters].map(tab =>
  [tab, results.value.filter(item => inTab(item, tab)).length]
)));
// Only the newest mails are shown; more appear on request, ten at a time.
const MAIL_STEP = 10;
const mailLimit = ref(MAIL_STEP);
watch([active, doneFilter, folderFilter, query], () => { mailLimit.value = MAIL_STEP; });
// Rows of the current view, newest mail first (items are kept sorted by date).
const viewRows = computed(() => {
  if (active.value === 'Erledigt') return results.value.filter(item => inTab(item, doneFilter.value || 'Erledigt'));
  // A mail stays visible while one attachment is open; its settled attachments show muted.
  const openMails = new Set(results.value.filter(item => inTab(item, 'Offen')).map(mailKey));
  return results.value.filter(item => openMails.has(mailKey(item)));
});
const viewMailKeys = computed(() => [...new Set(viewRows.value.map(mailKey))]);
const shownMailKeys = computed(() => new Set(viewMailKeys.value.slice(0, mailLimit.value)));
const groups = computed(() => {
  const rows = viewRows.value.filter(item => shownMailKeys.value.has(mailKey(item)));
  return mailGroups(active.value === 'Erledigt' ? rows : groupMails(rows));
});
const hiddenMails = computed(() => viewMailKeys.value.length - shownMailKeys.value.size);
// Attachments in reading order, for keyboard and viewer navigation.
const visibleItems = computed(() => groups.value.flatMap(([, entries]) =>
  entries.flatMap(entry => entry.attachments || [entry])));
const rowKey = item => item.key || [item.folder, item.uid, item.part].join('-');
const isSelected = item => selected.value.includes(item);
function toggleItem(item) {
  if (!matchesTab(item, 'Offen')) return;
  selected.value = isSelected(item) ? selected.value.filter(row => row !== item) : [...selected.value, item];
}
function toggleMail(mail) {
  if (busy.value || !mail.open.length) return;
  const all = mail.open.every(isSelected);
  selected.value = all
    ? selected.value.filter(item => !mail.open.includes(item))
    : [...selected.value, ...mail.open.filter(item => !isSelected(item))];
}
function facts(item) {
  return [item.pages ? item.pages + ' S.' : '', formatMailSize(item)].filter(Boolean).join(' · ');
}
function fullDate(raw) {
  return Number.isFinite(Date.parse(raw))
    ? new Date(raw).toLocaleString('de-DE', { dateStyle: 'full', timeStyle: 'short' }) : '';
}
function deselect(item) {
  selected.value = selected.value.filter(row => row !== item);
}
let archivedHits = 0;
let archivedTimer = 0;
function onArchived(item, fresh) {
  deselect(item);
  if (!fresh) return;
  archivedHits += 1;
  clearTimeout(archivedTimer);
  archivedTimer = setTimeout(() => {
    const n = archivedHits;
    archivedHits = 0;
    notify({ type: 'info', message: n === 1 ? '1 Anhang war bereits archiviert.' : `${n} Anhänge waren bereits archiviert.` });
  }, 700);
}
const { fileFor, vMailPreview, renderPage } = useMailPreviews(controller.signal, onArchived, busy);
function updateState(body) {
  return apiFetch('/api/import/mail/state', {
    method: 'POST', body: JSON.stringify(body), signal: controller.signal, timeoutMs: 12000,
  });
}
const attachments = n => (n === 1 ? '1 Anhang' : `${n} Anhänge`);
function settle(rows, changes) {
  for (const row of rows) {
    Object.assign(row, changes);
    row.bucket = settledBucket(row);
    deselect(row);
  }
}
// Every ignore and restore can be taken back from the notification for a few seconds.
async function setIgnored(targets, ignored, undoable = true) {
  await updateState({ keys: targets.map(row => row.key), ignored });
  settle(targets, { ignored });
  if (!undoable) return;
  notify({
    type: 'info', critical: true, timeoutMs: 8000,
    message: ignored ? `${attachments(targets.length)} ignoriert.` : `${attachments(targets.length)} wiederhergestellt.`,
    action: { label: 'Rückgängig', onClick: () => setIgnored(targets, !ignored, false), errorMessage: 'Rückgängig fehlgeschlagen.' },
  });
}
// Lifting or setting an "always ignore" rule changes every loaded attachment it covers.
function ruleRows(ruleKey) {
  return items.value.filter(row => row.rule_key === ruleKey && !row.document_id && !(row.ignored && !row.by_rule));
}
async function setRule(ruleKey, ignored, { undoable = true, label = '' } = {}) {
  await updateState({ keys: [ruleKey], ignored });
  const rows = ruleRows(ruleKey);
  settle(rows, { ignored, by_rule: ignored, rule: ignored ? 'ignore' : 'declined' });
  if (!undoable) return;
  notify({
    type: 'info', critical: true, timeoutMs: 8000,
    message: ignored ? `${label} wird künftig automatisch ignoriert.` : `${label} wird wieder angezeigt.`,
    action: { label: 'Rückgängig', onClick: () => setRule(ruleKey, !ignored, { undoable: false }), errorMessage: 'Rückgängig fehlgeschlagen.' },
  });
}
function ruleLabel(item) {
  return `„${item.name}“ von ${item.from}`;
}
function ignore(item) {
  if (item.by_rule) return run(() => setRule(item.rule_key, false, { label: ruleLabel(item) }));
  return run(() => setIgnored([item], !item.ignored));
}
function ignoreSelected() {
  const targets = selected.value.filter(item => !item.stateUnavailable && matchesTab(item, 'Offen'));
  if (!targets.length) return;
  return run(() => setIgnored(targets, true));
}
// Recurring ballast: the same file (name and size) from the same sender in three or more mails.
const declinedOffers = ref(new Set());
const ballastOffer = computed(() => {
  const groups = new Map();
  for (const item of items.value) {
    if (!item.rule_key || item.rule || item.stateUnavailable || declinedOffers.value.has(item.rule_key)) continue;
    const id = `${item.rule_key}|${item.encoded_size ?? ''}`;
    const group = groups.get(id) || { item, mails: new Set(), archived: false, open: 0 };
    group.mails.add(mailKey(item));
    group.archived ||= Boolean(item.document_id);
    if (inTab(item, 'Offen') && !item.ignored) group.open += 1;
    groups.set(id, group);
  }
  const best = [...groups.values()].filter(group => group.mails.size >= 3 && !group.archived && group.open)
    .sort((a, b) => b.mails.size - a.mails.size)[0];
  return best ? { item: best.item, mails: best.mails.size, label: ruleLabel(best.item) } : null;
});
function acceptOffer() {
  const offer = ballastOffer.value;
  return offer && run(() => setRule(offer.item.rule_key, true, { label: offer.label }));
}
function declineOffer() {
  const offer = ballastOffer.value;
  if (!offer) return;
  const key = offer.item.rule_key;
  declinedOffers.value = new Set([...declinedOffers.value, key]);
  return run(async () => {
    await updateState({ keys: [key], ignored: false });
    for (const row of items.value) if (row.rule_key === key) row.rule = 'declined';
  });
}
function senderInfo(sender = '') {
  const match = sender.match(/^(.*?)\s*<([^>]+)>$/);
  const from = match?.[1].replace(/^"|"$/g, '').trim() || match?.[2] || sender.trim() || 'Unbekannter Absender';
  const words = from.split('@')[0].split(/[\s._-]+/).filter(Boolean);
  const initials = (words.slice(0, 2).map(word => Array.from(word)[0]).join('') || '?').toUpperCase();
  return { from, initials, tone: from.charCodeAt(0) % 4 };
}
function request(params, pdfBlob = false) {
  const search = new URLSearchParams(params);
  return apiFetch('/api/import/mail?' + search, { pdfBlob, signal: controller.signal, timeoutMs: 45000 });
}
async function run(action) {
  busy.value = true;
  error.value = '';
  try {
    await action();
  } catch (e) {
    missing.value = false;
    error.value = e.message || 'Abruf fehlgeschlagen.';
  } finally {
    busy.value = false;
  }
}
function load() {
  return run(async () => {
    loadErrors.value = [];
    const retry = pending.value.some(source => source.failed);
    const queue = pending.value.filter(source => !retry || source.failed);
    const next = pending.value.filter(source => retry && !source.failed);
    const failed = [];
    // One page per folder per pass. Keep cursors and UIDVALIDITY separate.
    for (const source of queue) {
      if (controller.signal.aborted) return;
      const { folder, label, before = 0, validity = 0 } = source;
      try {
        const page = await request({ folder, before, validity });
        missing.value = page.configured === false;
        if (missing.value) return;
        if (page.state_warning) {
          stateWarning.value = page.state_warning;
          stateIssue.value = page.state_issue || 'temporary';
        }
        if (page.folders) queue.push(...page.folders);
        const groups = new Map();
        for (const item of page.items) {
          if (!groups.has(item.uid)) groups.set(item.uid, []);
          groups.get(item.uid).push(item);
        }
        for (const group of groups.values()) {
          group.forEach((item, index) => {
            const position = group.length > 1 ? `PDF ${index + 1} von ${group.length}` : '';
            items.value.push({ ...item, bucket: settledBucket(item), stateUnavailable: !!page.state_warning, ...senderInfo(item.sender), position, folder, label, validity: page.validity });
          });
        }
        if (!before && page.cursor) {
          try { await updateState({ keys: [page.cursor], last_uid: page.highest_uid }); markMailNewsSeen(); }
          catch { error.value = 'Besuchsstand konnte nicht gespeichert werden.'; }
        }
        if (page.before) next.push({ folder, label, before: page.before, validity: page.validity });
      } catch (e) {
        failed.push({ ...source, failed: true });
        loadErrors.value.push({ label, message: e.message || 'Abruf fehlgeschlagen.' });
      }
    }
    pending.value = [...failed, ...next];
    items.value.sort((a, b) => (Date.parse(b.date) || 0) - (Date.parse(a.date) || 0));
  });
}
// Start over, e.g. after the mail status or the login came back.
function reload() {
  if (busy.value) return;
  items.value = [];
  selected.value = [];
  stateWarning.value = '';
  stateIssue.value = '';
  loadErrors.value = [];
  pending.value = [inbox];
  return load();
}

const notice = computed(() => {
  if (error.value) {
    return { tone: 'error', icon: 'mdi-alert-circle-outline', text: error.value, dismiss: 'error' };
  }
  if (loadErrors.value.length) {
    const login = loadErrors.value.find(entry => /App-Passwort|Anmeldung/.test(entry.message));
    if (login) {
      return { tone: 'error', icon: 'mdi-alert-circle-outline', text: login.message,
        action: 'App-Passwort erneuern', run: () => ui.openSettings('mail_inbox') };
    }
    const names = loadErrors.value.map(entry => entry.label).join(', ');
    return {
      tone: 'error', icon: 'mdi-alert-circle-outline',
      text: items.value.length ? `${names} konnte nicht gelesen werden.` : 'iCloud Mail konnte nicht gelesen werden.',
      detail: loadErrors.value.map(entry => entry.label + ': ' + entry.message).join('\n'),
      action: 'Erneut versuchen', run: load,
    };
  }
  if (stateWarning.value && noticeDismissed.value !== stateIssue.value) {
    // A missing migration does not heal by retrying; say what is needed instead.
    if (stateIssue.value === 'migration') {
      return { tone: 'warning', icon: 'mdi-alert-outline', detail: stateWarning.value, dismiss: 'state',
        text: 'Ignorieren und „Neu“-Markierung brauchen noch ein Datenbank-Update. Importieren funktioniert trotzdem.' };
    }
    return { tone: 'warning', icon: 'mdi-alert-outline', detail: stateWarning.value, dismiss: 'state',
      text: 'Ignorieren und „Neu“-Markierung sind kurz nicht verfügbar. Importieren funktioniert trotzdem.',
      action: 'Erneut versuchen', run: reload };
  }
  return null;
});

const emptyState = computed(() => {
  if (groups.value.length || loadErrors.value.length || (busy.value && !items.value.length)) return null;
  if (query.value?.trim()) {
    return { icon: 'mdi-magnify', title: `Keine Anhänge zu „${query.value.trim()}“`,
      subtitle: 'Gesucht wird in Absender, Betreff und Dateiname der geladenen Mails.',
      action: 'Suche zurücksetzen', run: () => { query.value = ''; } };
  }
  if (active.value === 'Offen') {
    return { icon: 'mdi-check-all', title: 'Alles erledigt',
      subtitle: items.value.length ? 'Alle geladenen PDF-Anhänge sind archiviert oder ignoriert.' : 'In deinen Mails wurden keine PDF-Anhänge gefunden.',
      ...(totals.value.Erledigt ? { action: 'Erledigte ansehen', run: () => { active.value = 'Erledigt'; } } : {}) };
  }
  return { icon: 'mdi-check-circle-outline', title: 'Noch nichts erledigt',
    subtitle: 'Archivierte und ignorierte Anhänge erscheinen hier.' };
});

function dismissNotice(current) {
  if (current.dismiss === 'error') error.value = '';
  else noticeDismissed.value = stateIssue.value;
}

const coverage = computed(() => {
  if (missing.value || !items.value.length) return '';
  if (!pending.value.length) return 'alle Mails geprüft';
  const oldest = items.value.reduce((min, item) => Math.min(min, Date.parse(item.date) || Infinity), Infinity);
  return Number.isFinite(oldest) ? 'geprüft bis ' + new Date(oldest).toLocaleDateString('de-DE') : '';
});

// Show the next ten mails; fetch older server pages only when the loaded ones run out.
// A few passes per click at most, so sparse folders never page through the whole mailbox.
async function showMore() {
  if (busy.value) return;
  const target = mailLimit.value + MAIL_STEP;
  for (let pass = 0; pass < 5 && viewMailKeys.value.length < target; pass++) {
    if (!pending.value.length || loadErrors.value.length || controller.signal.aborted) break;
    await load();
  }
  mailLimit.value = target;
}

// Viewer: larger, paged preview with the same decisions as the list.
const viewer = ref(null);
let viewerTicket = 0;
async function showPage(item, page) {
  const ticket = ++viewerTicket;
  viewer.value = { item, page, url: '', failed: false };
  try {
    const url = await renderPage(item, page);
    if (ticket === viewerTicket && viewer.value) viewer.value = { ...viewer.value, url };
  } catch {
    if (ticket === viewerTicket && viewer.value) viewer.value = { ...viewer.value, failed: true };
  }
}
function openViewer(item) {
  void showPage(item, 0);
}
function closeViewer() {
  viewerTicket++;
  const key = viewer.value && rowKey(viewer.value.item);
  viewer.value = null;
  if (key) nextTick(() => focusRow(key));
}
function flip(step) {
  const current = viewer.value;
  if (!current) return;
  const page = current.page + step;
  if (page < 0 || (current.item.pages && page >= current.item.pages)) return;
  void showPage(current.item, page);
}
function stepViewer(step) {
  const rows = visibleItems.value;
  const index = rows.indexOf(viewer.value?.item);
  const next = rows[index + step];
  if (next) void showPage(next, 0);
}
const viewerPosition = computed(() => {
  const index = visibleItems.value.indexOf(viewer.value?.item);
  return index < 0 ? '' : `Anhang ${index + 1} von ${visibleItems.value.length}`;
});
function onViewerKeydown(event) {
  if (event.target.closest?.('button') && (event.key === ' ' || event.key === 'Enter')) return;
  const item = viewer.value?.item;
  if (!item) return;
  const actions = {
    ArrowLeft: () => flip(-1), ArrowRight: () => flip(1),
    ArrowUp: () => stepViewer(-1), ArrowDown: () => stepViewer(1),
    ' ': () => toggleItem(item),
    i: () => matchesTab(item, 'Offen') && !item.stateUnavailable && ignore(item),
  };
  const action = actions[event.key];
  if (!action || event.metaKey || event.ctrlKey || event.altKey) return;
  event.preventDefault();
  action();
}

// List keyboard: arrows move between attachment rows, Enter previews, I ignores.
const ROW_TARGETS = '.mail-check input, .mail-done-row .mail-link';
function rowTargets() {
  return Array.from(list.value?.querySelectorAll(ROW_TARGETS) || []);
}
function focusRow(key) {
  const row = list.value?.querySelector(`[data-key="${CSS.escape(key)}"]`);
  (row?.querySelector('input, .mail-link, .mail-page'))?.focus();
}
function itemFor(element) {
  const key = element?.closest?.('[data-key]')?.dataset.key;
  return key ? items.value.find(item => rowKey(item) === key) : null;
}
function onKeydown(event) {
  const mod = event.metaKey || event.ctrlKey;
  if (mod && event.key.toLowerCase() === 'f') {
    event.preventDefault();
    search.value?.focus();
    return;
  }
  if (mod && event.key === 'Enter') {
    if (canTake.value) { event.preventDefault(); take(); }
    return;
  }
  const inSearch = !!event.target.closest?.('.mail-tools .v-text-field');
  if (event.key === 'Escape' && inSearch && query.value) {
    event.preventDefault();
    event.stopPropagation();
    query.value = '';
    return;
  }
  if (inSearch && event.key === 'ArrowDown') {
    event.preventDefault();
    rowTargets()[0]?.focus();
    return;
  }
  const targets = rowTargets();
  const index = targets.indexOf(event.target);
  if (index < 0 || mod || event.altKey) return;
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    event.preventDefault();
    const next = targets[index + (event.key === 'ArrowDown' ? 1 : -1)];
    if (next) next.focus();
    else if (event.key === 'ArrowUp') search.value?.focus();
    next?.scrollIntoView({ block: 'nearest' });
    return;
  }
  const item = itemFor(event.target);
  if (!item) return;
  if (event.key === 'Enter' && event.target.matches('input')) {
    event.preventDefault();
    openViewer(item);
  } else if (event.key.toLowerCase() === 'i' && matchesTab(item, 'Offen') && !item.stateUnavailable) {
    event.preventDefault();
    const neighbour = targets[index + 1] || targets[index - 1];
    const neighbourKey = neighbour && itemFor(neighbour) && rowKey(itemFor(neighbour));
    ignore(item).then(() => neighbourKey && nextTick(() => focusRow(neighbourKey)));
  }
}

function take(selection = selected.value) {
  const snapshot = [...selection];
  // Several attachments always become one document, pages in selection order.
  const combine = snapshot.length > 1;
  return run(async () => {
    const files = [];
    let bytes = 0;
    for (const item of snapshot) {
      const file = await fileFor(item);
      if (item.document_id) throw new Error('Ein Anhang ist bereits archiviert. Bitte Auswahl prüfen.');
      bytes += file.size;
      if (bytes > MAX_BYTES) throw new Error('Bitte maximal 75 MB auf einmal übernehmen.');
      files.push(file);
    }
    if (props.disabled || controller.signal.aborted) return;
    viewer.value = null;
    const origins = snapshot.map(item => ({
      sender: item.sender || '', from: item.from, subject: item.subject || '', date: item.date || '', name: item.name,
    }));
    emit('files', files, { merge: combine, origins });
    emit('close');
  });
}
const count = computed(() => selected.value.length);
const canTake = computed(() => !props.disabled && !busy.value && count.value > 0);
const canIgnore = computed(() => !busy.value && selected.value.some(item => !item.stateUnavailable));
const selectionSize = computed(() => formatSelectionSize(selected.value));
const oversize = computed(() => selected.value.reduce((sum, item) => sum + mailBytes(item), 0) > WARN_BYTES);
defineExpose({
  count, canTake, canIgnore, take, ignoreSelected, missing, selectionSize, oversize, coverage,
  focus: () => missing.value ? setup.value?.$el.focus() : search.value?.focus(),
});
onMounted(load);
onBeforeUnmount(() => {
  controller.abort();
  clearTimeout(archivedTimer);
});
</script>

<style scoped>
.mail-inbox {
  --muted: rgba(var(--v-theme-on-surface), .66);
  --line: rgba(var(--v-theme-on-surface), .1);
  --accent: rgb(var(--v-theme-primary));
  margin: 0 auto;
  width: min(100%, 780px);
  min-height: 0;
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 10px;
  container-type: inline-size;
}
.mail-empty { flex: 1; display: grid; place-items: center; overflow: auto; }
.mail-tools { display: flex; gap: 8px; align-items: center; }
.mail-tools > .v-text-field { flex: 1 1 auto; min-width: 0; }
.mail-tools > .v-text-field :deep(.v-field) { --v-input-control-height: 38px; }
.mail-folder-btn {
  flex: 0 1 auto; min-width: 0; max-width: 200px; height: 38px; display: inline-flex; align-items: center; gap: 6px;
  padding: 0 10px 0 11px; border-radius: 10px; font-size: .82rem; font-weight: 550; color: var(--muted);
  background: rgba(var(--v-theme-on-surface), .055);
}
.mail-folder-btn span { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.mail-folder-btn:hover, .mail-folder-btn[aria-expanded=true] { color: rgb(var(--v-theme-on-surface)); background: rgba(var(--v-theme-on-surface), .085); }
.mail-folder-btn:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.mail-folder-btn.is-filtered { color: var(--accent); background: rgba(var(--v-theme-primary), .1); }
.mail-folder-count { font-size: .76rem; color: rgba(var(--v-theme-on-surface), .6); font-variant-numeric: tabular-nums; margin-left: 12px; }
.mail-tabs, .mail-done-filters { display: flex; gap: 2px; flex: none; }
.mail-tabs { height: 38px; padding: 3px; background: rgba(var(--v-theme-on-surface), .055); border-radius: 10px; }
.mail-tabs button { padding: 5px 12px; white-space: nowrap; border-radius: 8px; font-size: .82rem; font-weight: 550; color: var(--muted); }
.mail-tabs button[aria-pressed=true] { background: rgb(var(--v-theme-surface)); color: rgb(var(--v-theme-on-surface)); box-shadow: 0 1px 3px rgba(15,23,42,.12); }
.mail-tabs span, .mail-done-filters span, .mail-group span { margin-left: 5px; font-size: .74rem; font-variant-numeric: tabular-nums; opacity: .75; }
.mail-done-filters { gap: 6px; }
.mail-done-filters button {
  padding: 3px 11px; border-radius: 999px; font-size: .78rem; color: var(--muted);
  border: 1px solid var(--line);
}
.mail-done-filters button[aria-pressed=true] { color: var(--accent); border-color: rgba(var(--v-theme-primary), .5); background: rgba(var(--v-theme-primary), .06); }
.mail-list { min-height: 0; overflow-y: auto; scrollbar-width: thin; text-align: center; padding: 2px; }
.mail-list p { padding: 24px 0; color: var(--muted); }
.mail-group {
  display: flex; align-items: center; gap: 5px; width: 100%; padding: 8px 0 6px;
  font-size: .76rem; font-weight: 600; color: var(--muted);
}
.mail-group::after { content: ''; height: 1px; background: var(--line); flex: 1; margin-left: 8px; }

.mail-row {
  display: flex; text-align: left; padding: 12px 14px 8px; margin-bottom: 8px;
  border: 1px solid var(--line); border-radius: 12px; background: rgb(var(--v-theme-surface));
  transition: border-color var(--pm-motion-fast, .15s) ease;
}
.mail-row:hover { border-color: rgba(var(--v-theme-on-surface), .22); }
.mail-row.is-new { border-color: rgba(var(--v-theme-primary), .35); }
.mail-row.is-selected { border-color: var(--accent); }
.mail-body { flex: 1; min-width: 0; }
.mail-head { cursor: pointer; }
.mail-top { display: flex; align-items: center; gap: 8px; min-width: 0; }
.mail-new { flex: none; width: 7px; height: 7px; border-radius: 50%; background: var(--accent); }
.mail-from { flex: 1; min-width: 0; font-size: .9rem; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.mail-folder {
  flex: none; max-width: 30%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  font-size: .7rem; padding: 1px 7px; border-radius: 999px; color: var(--muted); background: rgba(var(--v-theme-on-surface), .06);
}
.mail-date { flex: none; font-size: .76rem; color: var(--muted); font-variant-numeric: tabular-nums; }
.mail-subject {
  display: block; margin-top: 1px; font-size: .82rem; color: var(--muted);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.mail-attachments { list-style: none; margin: 5px -6px 0; padding: 0; }
.mail-attachments.is-multi { margin-top: 7px; padding-top: 3px; border-top: 1px solid var(--line); }
.mail-attachment { display: flex; align-items: center; gap: 4px; min-height: 44px; padding: 0 6px; border-radius: 8px; }
.mail-attachments.is-multi .mail-attachment + .mail-attachment { margin-top: 2px; }
.mail-check { flex: none; width: 22px; display: grid; place-items: center; }
.mail-check input { width: 16px; height: 16px; margin: 0; accent-color: var(--accent); cursor: pointer; }
.mail-check input:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.mail-state { color: var(--muted); }
.mail-state.is-archived { color: rgb(var(--v-theme-success)); }
.mail-page {
  flex: none; width: 28px; height: 38px; margin: 0 4px 0 6px; display: grid; place-items: center; overflow: hidden;
  border-radius: 3px; background: rgb(var(--v-theme-surface)); box-shadow: 0 0 0 1px var(--line);
  transition: box-shadow var(--pm-motion-fast, .15s) ease, transform var(--pm-motion-fast, .15s) ease;
}
.mail-page img { width: 100%; height: 100%; object-fit: cover; object-position: top; background: white; }
.mail-page:hover { box-shadow: 0 0 0 1px rgba(var(--v-theme-primary), .7), 0 2px 8px rgba(15, 23, 42, .14); transform: scale(1.06); }
.mail-page:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
@media (prefers-reduced-motion: reduce) { .mail-page:hover { transform: none; } }
.mail-attachment:has(:checked) { background: rgba(var(--v-theme-primary), .07); }
.mail-file { flex: 1; min-width: 0; align-self: stretch; display: flex; align-items: center; gap: 7px; padding: 0 4px; cursor: pointer; font-size: .86rem; }
.mail-pdf { flex: none; color: rgb(var(--v-theme-error)); }
.mail-name { min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.mail-unverified { flex: none; color: var(--muted); }
.mail-facts { flex: none; font-size: .72rem; color: var(--muted); font-variant-numeric: tabular-nums; white-space: nowrap; }
.mail-attachment:not([data-status="Offen"]):not([data-status="Neu"]) .mail-file { cursor: default; color: var(--muted); }
.mail-attachment:not([data-status="Offen"]):not([data-status="Neu"]) .mail-page { opacity: .6; }
.mail-link, .mail-note { flex: none; display: inline-flex; align-items: center; gap: 3px; font-size: .76rem; white-space: nowrap; }
.mail-note { color: var(--muted); }
.mail-link { color: rgb(var(--v-theme-success)); font-weight: 600; }
.mail-link:hover:not(:disabled) { text-decoration: underline; }
.mail-link.is-restore { color: var(--accent); }
.mail-link:disabled { opacity: .5; cursor: default; }

.mail-done-list { margin-bottom: 6px; }
.mail-done-row {
  display: flex; align-items: center; gap: 12px; padding: 7px 6px; text-align: left;
  border-bottom: 1px solid var(--line); font-size: .82rem; color: var(--muted);
}
.mail-done-main { flex: 1; min-width: 0; display: flex; gap: 8px; align-items: baseline; }
.mail-done-main .mail-from { flex: 0 1 auto; max-width: 45%; font-size: .82rem; font-weight: 550; color: rgb(var(--v-theme-on-surface)); }
.mail-done-main .mail-name { flex: 1; }

.mail-band {
  display: flex; align-items: center; gap: 8px; padding: 4px 6px 4px 12px; border-radius: 10px;
  font-size: .82rem; text-align: left; flex: none;
}
.mail-band.is-warning { background: rgba(var(--v-theme-warning), .13); color: rgb(var(--v-theme-on-surface)); }
.mail-band.is-warning .v-icon { color: rgb(var(--v-theme-warning)); }
.mail-band.is-error { background: rgba(var(--v-theme-error), .09); color: rgb(var(--v-theme-on-surface)); }
.mail-band.is-error .v-icon { color: rgb(var(--v-theme-error)); }
.mail-band-text { flex: 1; min-width: 0; overflow-wrap: anywhere; padding: 4px 0; }
.mail-band .v-btn { text-transform: none; letter-spacing: 0; flex: none; }
.mail-band.is-offer { background: rgba(var(--v-theme-primary), .07); color: rgb(var(--v-theme-on-surface)); }
.mail-band.is-offer > .v-icon { color: rgb(var(--v-theme-primary)); }

.mail-skeleton-card {
  display: flex; gap: 12px; padding: 14px; margin-bottom: 8px; border: 1px solid var(--line); border-radius: 12px;
}
.mail-skeleton-thumb, .mail-skeleton-lines i {
  display: block; border-radius: 4px; background: rgba(var(--v-theme-on-surface), .07);
  animation: mail-pulse 1.4s ease-in-out infinite;
}
.mail-skeleton-thumb { width: 40px; height: 54px; flex: none; }
.mail-skeleton-lines { flex: 1; display: flex; flex-direction: column; gap: 9px; padding-top: 3px; }
.mail-skeleton-lines i { height: 10px; }
.mail-skeleton-lines i:nth-child(1) { width: 38%; }
.mail-skeleton-lines i:nth-child(2) { width: 72%; }
.mail-skeleton-lines i:nth-child(3) { width: 52%; }
@keyframes mail-pulse { 50% { opacity: .45; } }
@media (prefers-reduced-motion: reduce) { .mail-skeleton-thumb, .mail-skeleton-lines i { animation: none; } }
.mail-empty-state { padding: 28px 0 12px; }
.mail-more-row {
  display: flex; flex-direction: column; align-items: center; gap: 6px; padding: 10px 0 14px;
  font-size: .76rem; color: var(--muted);
}
.mail-more-row .v-btn { text-transform: none; letter-spacing: 0; }

.mail-viewer { display: flex; flex-direction: column; max-height: 92vh; }
.mail-viewer-head { display: flex; align-items: center; gap: 12px; padding: 12px 10px 10px 18px; border-bottom: 1px solid rgba(var(--v-theme-on-surface), .1); }
.mail-viewer-title { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.mail-viewer-title strong { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-size: .95rem; }
.mail-viewer-title small, .mail-viewer-position, .mail-viewer-page, .mail-viewer-keys {
  font-size: .76rem; color: rgba(var(--v-theme-on-surface), .62);
}
.mail-viewer-position { flex: none; font-variant-numeric: tabular-nums; }
.mail-viewer-stage {
  flex: 1; min-height: 320px; display: flex; align-items: center; justify-content: center; gap: 12px;
  padding: 14px; overflow: auto; background: rgba(var(--v-theme-on-surface), .04);
}
.mail-viewer-stage img {
  max-width: calc(100% - 100px); max-height: calc(92vh - 150px); object-fit: contain; background: white;
  border-radius: 3px; box-shadow: 0 1px 6px rgba(15, 23, 42, .18);
}
.mail-viewer-failed { color: rgba(var(--v-theme-on-surface), .62); }
.mail-viewer-flip { flex: none; }
.mail-viewer-foot { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 10px 14px 12px 18px; border-top: 1px solid rgba(var(--v-theme-on-surface), .1); }
.mail-viewer-keys { flex: 1; }
.mail-viewer-foot .v-btn { text-transform: none; letter-spacing: 0; }

@container (max-width: 560px) {
  .mail-tools { flex-wrap: wrap; }
  .mail-tools > .v-text-field { flex-basis: 100%; }
  .mail-tabs { flex: 1 1 auto; }
  .mail-tabs button { flex: 1; }
  .mail-folder-btn { flex: 0 1 auto; }
  .mail-row { padding-inline: 10px; }
  .mail-facts { display: none; }
  .mail-done-row { flex-wrap: wrap; gap: 2px 10px; }
  .mail-done-main { flex-basis: 100%; }
}
</style>
