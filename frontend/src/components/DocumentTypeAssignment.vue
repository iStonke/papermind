<template>
  <section class="assign type-assignment" :aria-label="regionLabel" :aria-busy="loading">
    <slot name="back" />
    <header class="assign__head">
      <span
        v-if="completedCount"
        class="assign__progress"
        role="progressbar"
        aria-label="Erledigt in dieser Sitzung"
        :aria-valuenow="progress"
        :aria-valuemin="0"
        :aria-valuemax="100"
      ><span class="assign__progress-fill" :style="{ transform: `scaleX(${progress / 100})` }" /></span>
      <span class="assign__icon" aria-hidden="true"><v-icon size="22">{{ icon }}</v-icon></span>
      <div class="assign__heading">
        <h1 ref="titleRef" class="assign__title" tabindex="-1">{{ label }}</h1>
        <p class="assign__subtitle">{{ subtitle }}</p>
      </div>
      <div class="assign__head-actions">
        <span class="assign__action" title="Mehrere Dokumente zuordnen">
          <v-btn
            class="pm-header-icon-btn assign__head-btn"
            variant="outlined"
            icon="mdi-check-all"
            aria-label="Mehrere Dokumente zuordnen"
            aria-haspopup="dialog"
            :disabled="documents.length < 2 || !targetTypes.length || saving"
            @click="openBulk"
          />
          <span v-if="documents.length > 1 && targetTypes.length" class="assign__badge assign__badge--accent" aria-hidden="true">
            {{ Math.min(documents.length, MAX_SELECTION) }}
          </span>
        </span>
      </div>
    </header>

    <div ref="scrollRef" class="assign__scroll">
      <div v-if="failed" class="assign__state" role="alert">
        Offene Zuordnungen konnten nicht geladen werden.
        <button type="button" class="assign__link" @click="emit('load-more')">Erneut versuchen</button>
      </div>
      <PmInlineEmptyState v-if="!targetTypes.length && documents.length" class="type-assignment__no-targets" icon="mdi-file-document-plus-outline">
        Lege im Verzeichnis zuerst einen aktiven Dokumenttyp an.
      </PmInlineEmptyState>
      <p v-if="error && !bulkOpen" class="assign__state type-assignment__error" role="alert">{{ error }}</p>
      <span v-if="completed" role="status" class="type-assignment__announcement">{{ completed }}</span>

      <ul v-if="documents.length" class="assign__list" aria-label="Offene Dokumente">
        <li v-for="item in items" :key="item.document_id" class="assign-card" :aria-label="item.title" :data-document-id="item.document_id">
          <button
            type="button"
            class="assign-card__thumb"
            :aria-label="`${item.title} groß anzeigen`"
            :title="`${item.title} groß anzeigen`"
            @click="openPreview(item.document_id, $event.currentTarget)"
          >
            <v-icon size="22" aria-hidden="true">mdi-file-document-outline</v-icon>
            <img :src="documentThumbnailUrl(item.document_id)" alt="" loading="lazy" decoding="async" draggable="false" @error="$event.target.hidden = true">
          </button>
          <div class="assign-card__body">
            <div class="assign-card__head">
              <div class="assign-card__heading">
                <h2 class="assign-card__title" :title="item.title">{{ item.title }}</h2>
                <p v-if="item.document_type || item.dateLabel || item.correspondentName" class="assign-card__meta">
                  <span v-if="item.document_type" class="assign-card__meta-part"><v-icon size="13" aria-hidden="true">mdi-file-document-outline</v-icon>{{ item.document_type }}</span>
                  <span v-if="item.dateLabel" class="assign-card__meta-part">{{ item.dateLabel }}</span>
                  <span v-if="item.correspondentName" class="assign-card__meta-part">{{ item.correspondentName }}</span>
                </p>
              </div>
            </div>
            <form class="assign-card__editor" @submit.prevent="assign([item.document_id], drafts[item.document_id])">
              <div class="type-assignment__field">
                <v-autocomplete
                  v-model="drafts[item.document_id]"
                  :items="targetTypes"
                  item-title="name"
                  item-value="id"
                  aria-label="Dokumenttyp"
                  placeholder="Dokumenttyp wählen…"
                  no-data-text="Kein passender aktiver Dokumenttyp"
                  variant="plain"
                  density="compact"
                  hide-details
                  :disabled="saving || !targetTypes.length"
                />
              </div>
              <v-btn
                type="submit"
                class="assign-card__submit"
                color="primary"
                variant="tonal"
                prepend-icon="mdi-check"
                :disabled="saving || !isValidTarget(drafts[item.document_id])"
                :loading="pendingId === item.document_id"
              >Zuordnen</v-btn>
            </form>
          </div>
        </li>
      </ul>
      <div v-else-if="loading" class="assign__state" role="status">
        <v-progress-circular indeterminate size="20" width="2" />
        Offene Zuordnungen werden geladen …
      </div>
      <PmEmptyState
        v-else-if="!failed"
        icon="mdi-check-circle-outline"
        title="Keine offenen Zuordnungen."
        subtitle="Neue Fälle erscheinen hier automatisch."
        role="status"
      />
      <div v-if="loadMoreFailed || documents.length && documents.length < total" class="assign__state">
        <span v-if="loadMoreFailed" role="alert">Weitere Dokumente konnten nicht geladen werden.</span>
        <button type="button" class="assign__link" :disabled="loadingMore || saving" @click="emit('load-more')">
          {{ loadMoreFailed ? 'Erneut versuchen' : loadingMore ? 'Wird geladen …' : 'Weitere Dokumente laden' }}
        </button>
      </div>
    </div>

    <DocumentPreviewOverlay
      v-model="previewId"
      :items="previewItems"
      :thumbnail="previewThumbnail"
      container=".document-types__review-profile"
      @closed="focusThumb"
    />

    <ConfirmDialog
      v-model="bulkOpen"
      title="Mehrere Dokumente zuordnen"
      :description="`Wähle bis zu ${MAX_SELECTION} geladene Dokumente und einen gemeinsamen Dokumenttyp.`"
      :primary-text="bulkIds.size === 1 ? '1 Dokument zuordnen' : `${bulkIds.size} Dokumente zuordnen`"
      :primary-disabled="!bulkIds.size || !isValidTarget(bulkTarget)"
      :loading="saving"
      :persistent="saving"
      icon="mdi-check-all"
      :max-width="520"
      @primary="assign([...bulkIds], bulkTarget)"
    >
      <v-autocomplete
        v-model="bulkTarget"
        :items="targetTypes"
        item-title="name"
        item-value="id"
        label="Gemeinsamer Dokumenttyp"
        variant="outlined"
        density="compact"
        hide-details
        :disabled="saving"
      />
      <button type="button" class="assign__link" :disabled="saving" @click="toggleAll">
        {{ bulkIds.size === Math.min(documents.length, MAX_SELECTION) ? 'Auswahl aufheben' : 'Geladene auswählen' }}
      </button>
      <ul class="assign__bulk-list type-assignment__bulk-list">
        <li v-for="item in items" :key="item.document_id">
          <label class="type-assignment__choice">
            <input
              type="checkbox"
              :checked="bulkIds.has(item.document_id)"
              :disabled="saving || (!bulkIds.has(item.document_id) && bulkIds.size >= MAX_SELECTION)"
              @change="setBulkSelected(item.document_id, $event.target.checked)"
            />
            <span>{{ item.title }}</span>
          </label>
        </li>
      </ul>
      <p v-if="error" class="assign__state type-assignment__error" role="alert">{{ error }}</p>
    </ConfirmDialog>
  </section>
</template>

<script setup>
import { computed, nextTick, reactive, ref, watch } from 'vue';
import { documentThumbnailUrl } from '../api/documents.js';
import { useDocumentTitles } from '../composables/useDocumentTitles.js';
import { mapApiError } from '../stores/notifications.js';
import { formatDocumentDateInputFromIso } from '../utils/dates.js';
import { getDocumentTitle } from '../utils/documentTitles.js';
import ConfirmDialog from './ConfirmDialog.vue';
import DocumentPreviewOverlay from './DocumentPreviewOverlay.vue';
import PmEmptyState from './PmEmptyState.vue';
import PmInlineEmptyState from './PmInlineEmptyState.vue';

const props = defineProps({
  documents: { type: Array, required: true },
  assignDocuments: { type: Function, required: true },
  targetTypes: { type: Array, required: true },
  sourceType: { type: String, default: null },
  label: { type: String, required: true },
  total: { type: Number, default: 0 },
  loading: Boolean,
  loadingMore: Boolean,
  failed: Boolean,
  loadMoreFailed: Boolean,
});
const emit = defineEmits(['load-more']);
const MAX_SELECTION = 100;
const { formatTitle } = useDocumentTitles();
const titleRef = ref(null);
const scrollRef = ref(null);
const previewId = ref(null);
const previewThumbnail = ref(null);
const drafts = reactive({});
const bulkOpen = ref(false);
const bulkTarget = ref(null);
const bulkIds = ref(new Set());
const saving = ref(false);
const pendingId = ref(null);
const error = ref('');
const completed = ref('');
const completedCount = ref(0);

const regionLabel = computed(() => props.sourceType ? `Dokumente mit Typ „${props.label}“` : 'Dokumente ohne Dokumenttyp');
const icon = computed(() => props.sourceType ? 'mdi-alert-circle-outline' : 'mdi-inbox-outline');
const subtitle = computed(() => {
  if (props.loading) return 'Wird geladen …';
  if (props.failed) return 'Zuordnungen konnten nicht geladen werden';
  if (!props.total) return 'Alles erledigt';
  const count = props.total === 1 ? '1 Dokument' : `${props.total} Dokumente`;
  return `${count} · ${props.sourceType ? 'neu zuordnen' : 'zuordnen'}`;
});
const progress = computed(() => Math.round(100 * completedCount.value / (completedCount.value + props.total)));
const items = computed(() => props.documents.map(doc => ({
  document_id: doc.id,
  title: formatTitle(doc, 'Ohne Titel'),
  document_type: doc.document_type?.trim(),
  document_date: doc.document_date,
  dateLabel: formatDocumentDateInputFromIso(doc.document_date),
  correspondentName: doc.correspondent_name,
  originalTitle: getDocumentTitle(doc),
})));
const previewItems = computed(() => items.value.map(item => ({
  ...item,
  title: item.originalTitle,
})));

function isValidTarget(id) {
  return props.targetTypes.some(type => type.id === id);
}

function openPreview(id, thumbnail) {
  previewThumbnail.value = thumbnail;
  previewId.value = id;
}

async function focusThumb(id) {
  previewThumbnail.value = null;
  await nextTick();
  scrollRef.value?.querySelector(`[data-document-id="${CSS.escape(id)}"] .assign-card__thumb`)?.focus({ preventScroll: true });
}

function openBulk() {
  error.value = '';
  bulkTarget.value = null;
  bulkIds.value = new Set(props.documents.slice(0, MAX_SELECTION).map(doc => doc.id));
  bulkOpen.value = true;
}

function setBulkSelected(id, checked) {
  if (checked) bulkIds.value.add(id);
  else bulkIds.value.delete(id);
}

function toggleAll() {
  const ids = props.documents.slice(0, MAX_SELECTION).map(doc => doc.id);
  bulkIds.value = new Set(bulkIds.value.size === ids.length ? [] : ids);
}

watch(() => props.documents, (documents) => {
  if (!bulkOpen.value) return;
  const available = new Set(documents.map(doc => doc.id));
  bulkIds.value = new Set([...bulkIds.value].filter(id => available.has(id)));
});

async function assign(ids, targetId) {
  if (saving.value || !ids.length || !isValidTarget(targetId)) return;
  const isBulk = bulkOpen.value;
  saving.value = true;
  pendingId.value = isBulk ? null : ids[0];
  error.value = '';
  completed.value = '';
  try {
    await props.assignDocuments(ids, props.sourceType, targetId);
    for (const id of ids) delete drafts[id];
    completedCount.value += ids.length;
    completed.value = ids.length === 1 ? '1 Dokument zugeordnet.' : `${ids.length} Dokumente zugeordnet.`;
    if (isBulk) bulkOpen.value = false;
    else titleRef.value?.focus({ preventScroll: true });
  } catch (cause) {
    error.value = mapApiError(cause, 'Dokumente konnten nicht zugeordnet werden.');
  } finally {
    pendingId.value = null;
    saving.value = false;
  }
}

defineExpose({ focusTitle: () => titleRef.value?.focus({ preventScroll: true }) });
</script>

<style scoped src="../theme/documentReviewPanel.css"></style>
<style scoped src="../theme/documentReviewCard.css"></style>
<style scoped>
.type-assignment .assign__title { overflow-wrap: anywhere; }
.type-assignment .type-assignment__no-targets { margin-bottom: 12px; }
.type-assignment__field {
  padding: 0 9px;
  min-width: 0;
  border: 1px solid var(--pm-metadata-field-border);
  border-radius: 10px;
  background: var(--pm-metadata-field-bg);
}
.type-assignment__field:hover { border-color: var(--pm-metadata-field-hover-border); background: var(--pm-metadata-field-hover-bg); }
.type-assignment__field:focus-within { border-color: rgb(var(--v-theme-primary)); box-shadow: 0 0 0 3px var(--pm-metadata-field-focus-ring); }
.type-assignment__field :deep(.v-field--variant-plain) { --v-input-padding-top: 0px; }
.type-assignment__field :deep(.v-field--variant-plain .v-field__append-inner) { align-items: center; }
.type-assignment__bulk-list { max-height: 240px; overflow-y: auto; }
.type-assignment__choice { display: flex; align-items: center; gap: 8px; min-height: 32px; cursor: pointer; }
.type-assignment__choice input { flex: none; accent-color: var(--pm-accent); }
.type-assignment__choice span { min-width: 0; overflow-wrap: anywhere; }
.type-assignment__error { color: rgb(var(--v-theme-error)); }
.type-assignment__announcement { position: absolute; inline-size: 1px; block-size: 1px; overflow: hidden; clip-path: inset(50%); }
:global(.pm-no-animations) .type-assignment .assign__progress-fill { transition: none; }
@media (max-width: 560px) {
  .type-assignment .assign__head { padding-inline: 12px; gap: 10px; }
  .type-assignment .assign__title { font-size: 1.25rem; }
}
@media (pointer: coarse) {
  .type-assignment .assign-card__submit.v-btn, .type-assignment__choice { min-height: 44px; }
}
@media (prefers-reduced-motion: reduce) {
  .type-assignment .assign-card,
  .type-assignment .assign-card__thumb,
  .type-assignment .assign__progress-fill { transition: none; }
}
</style>
