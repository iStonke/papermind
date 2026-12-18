<template>
  <div class="document-flow" aria-label="Cover-Ansicht">
    <div v-if="focusedDocument" class="document-flow__layout">
      <section class="document-flow__gallery" aria-label="Dokumente durchblättern">
        <div
          class="document-flow__stage"
          @keydown.left.prevent="step(-1)"
          @keydown.right.prevent="step(1)"
          @pointerdown="startSwipe"
          @pointerup="endSwipe"
          @pointercancel="swipeStart = null"
        >
          <div class="document-flow__track">
            <button
              v-for="cover in covers"
              :key="cover.document.id"
              type="button"
              class="document-flow__cover"
              :class="{ 'document-flow__cover--current': cover.offset === 0 }"
              :style="cover.style"
              :aria-current="cover.offset === 0 ? 'true' : undefined"
              :aria-label="cover.offset === 0 ? `PDF öffnen: ${title(cover.document)}` : `Auswählen: ${title(cover.document)}`"
              :title="title(cover.document)"
              @click="activateCover(cover)"
            >
              <span class="document-flow__paper">
                <img
                  v-if="!failedThumbnails.has(cover.url)"
                  :key="cover.url"
                  :src="cover.url"
                  alt=""
                  decoding="async"
                  draggable="false"
                  @error="failedThumbnails.add(cover.url)"
                />
                <span v-else class="document-flow__paper-fallback" aria-hidden="true">
                  <v-icon size="23">mdi-file-document-outline</v-icon>
                  <small v-if="cover.document.document_type">{{ cover.document.document_type }}</small>
                  <span>{{ title(cover.document) }}</span>
                </span>
              </span>
            </button>
          </div>
          <div class="document-flow__navigation">
            <button type="button" title="Vorheriges Dokument" aria-label="Vorheriges Dokument" :disabled="focusedIndex === 0" @click="step(-1)">
              <v-icon size="22">mdi-chevron-left</v-icon>
            </button>
            <span class="document-flow__position" aria-live="polite">
              {{ outsideDocument ? 'Über Verbindung geöffnet' : `${focusedIndex + 1} / ${documentCount}` }}
            </span>
            <button type="button" title="Nächstes Dokument" aria-label="Nächstes Dokument"
              :aria-busy="loadingMore" :disabled="focusedIndex >= galleryDocuments.length - 1 && (!hasMore || loadingMore)" @click="step(1)">
              <v-icon size="22">mdi-chevron-right</v-icon>
            </button>
          </div>
        </div>
        <div class="document-flow__caption">
          <div class="document-flow__caption-text" aria-live="polite">
            <time v-if="focusedDate" :datetime="focusedDocument.document_date">{{ focusedDate }}</time>
            <h2>{{ title(focusedDocument) }}</h2>
          </div>
          <div class="document-flow__actions">
            <button type="button" class="document-flow__icon-button" :aria-pressed="Boolean(focusedDocument.is_favorite)"
              aria-label="Favorit" title="Favorit" @click="emit('toggle-favorite', focusedDocument)">
              <v-icon size="20">{{ focusedDocument.is_favorite ? 'mdi-star' : 'mdi-star-outline' }}</v-icon>
            </button>
            <button type="button" class="document-flow__button" :aria-pressed="previewOpen" @click="togglePreview">
              <v-icon size="17">mdi-dock-right</v-icon>
              {{ previewOpen ? 'Details schließen' : 'Details' }}
            </button>
            <button type="button" class="document-flow__button document-flow__button--primary" @click="emit('read', focusedDocument.id)">
              <v-icon size="17">mdi-arrow-top-right</v-icon>
              PDF öffnen
            </button>
          </div>
        </div>
      </section>

      <section class="document-flow__connections" aria-label="Dokumentverbindungen">
        <div class="document-flow__connections-heading">
          <h2>Verbindungen</h2>
          <button v-if="history.length" type="button" class="document-flow__icon-button" aria-label="Zurück zum vorherigen Bezug"
            title="Zurück zum vorherigen Bezug" @click="returnToSource">
            <v-icon size="20">mdi-undo</v-icon>
          </button>
        </div>
        <div class="document-flow__facets" role="group" aria-label="Beziehungen nach Merkmal">
          <button v-for="facet in facets" :key="facet.mode" type="button" class="document-flow__facet"
            :class="`document-flow__facet--${facet.mode}`" :aria-pressed="effectiveMode === facet.mode"
            :disabled="!facet.value" @click="mode = effectiveMode === facet.mode ? 'recommended' : facet.mode">
            <span class="document-flow__facet-icon"><v-icon size="19">{{ facet.icon }}</v-icon></span>
            <span class="document-flow__facet-text">
              <small>{{ facet.label }}</small>
              <strong>{{ facet.name || 'Nicht zugeordnet' }}</strong>
            </span>
            <v-icon size="16" class="document-flow__facet-arrow">mdi-chevron-right</v-icon>
          </button>
        </div>

        <div class="document-flow__connection-tabs" role="group" aria-label="Art der Verbindung">
          <button type="button" :aria-pressed="effectiveMode === 'recommended'" @click="mode = 'recommended'">Ähnliche Dokumente</button>
          <button type="button" :aria-pressed="effectiveMode === 'links'" @click="mode = 'links'">PDF-Links</button>
        </div>
        <div v-if="isFacetMode" class="document-flow__path" role="status">
          <v-icon size="16">mdi-source-branch</v-icon>
          {{ effectiveMode === 'correspondent' ? 'Gleicher Korrespondent' : 'Gleicher Dokumenttyp' }}
        </div>
        <div class="document-flow__connection-results" :aria-busy="connectionsLoading">
          <ul v-if="visibleConnections.length" class="document-flow__connection-list">
            <li v-for="item in visibleConnections" :key="item.id">
              <button type="button" class="document-flow__connection" @click="followConnection(item)">
                <span class="document-flow__connection-paper" aria-hidden="true">
                  <img v-if="!failedThumbnails.has(documentThumbnailUrl(item.id))" :src="documentThumbnailUrl(item.id)"
                    alt="" decoding="async" loading="lazy" @error="failedThumbnails.add($event.target.getAttribute('src'))" />
                  <v-icon v-else size="16">mdi-file-document-outline</v-icon>
                </span>
                <span class="document-flow__connection-copy">
                  <strong>{{ title(item) }}</strong>
                  <small v-if="connectionReason(item)">{{ connectionReason(item) }}</small>
                </span>
                <v-icon size="17" class="document-flow__connection-arrow">mdi-arrow-top-right</v-icon>
              </button>
            </li>
          </ul>
          <p v-else-if="connectionsLoading" class="document-flow__message" role="status">Verbindungen werden geladen …</p>
          <p v-else-if="!connectionError" class="document-flow__message" role="status">{{ emptyConnectionMessage }}</p>
          <div v-if="connectionError" class="document-flow__message" role="status">
            Verbindungen konnten nicht geladen werden.
            <button type="button" class="document-flow__more" @click="loadConnections(visibleConnections.length > 0)">Erneut versuchen</button>
          </div>
          <button v-else-if="effectiveMode !== 'links' && moreConnections" type="button" class="document-flow__more"
            :disabled="connectionsLoading" @click="loadConnections(true)">Weitere Dokumente</button>
        </div>
      </section>
    </div>

    <div v-else class="document-flow__empty" role="status">
      <v-progress-circular v-if="loading" size="28" width="2" indeterminate color="primary" />
      <template v-else>
        <v-icon size="30">{{ emptyState?.icon || 'mdi-file-document-outline' }}</v-icon>
        <h2>{{ emptyState?.title || 'Keine Dokumente' }}</h2>
        <p v-if="emptyState?.subtitle">{{ emptyState.subtitle }}</p>
      </template>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue';
import { documentThumbnailUrl, getRelatedDocuments, listDocuments } from '../api/documents.js';
import { formatDocumentFilename, getDocumentTitle } from '../utils/documentTitles.js';
import { normalizeRelatedPreferences } from '../utils/relatedPreferences.js';

const props = defineProps({
  documents: { type: Array, required: true },
  selectedId: String,
  selectedDocument: Object,
  correspondentLabel: String,
  annotations: { type: Array, default: () => [] },
  annotationsLoading: Boolean,
  preferences: Object,
  showSuffix: Boolean,
  total: Number,
  loading: Boolean,
  hasMore: Boolean,
  loadingMore: Boolean,
  emptyState: Object,
  previewOpen: Boolean,
  contextKey: String,
});
const emit = defineEmits(['select', 'read', 'toggle-preview', 'toggle-favorite', 'load-more']);

const failedThumbnails = reactive(new Set());
const history = ref([]);
const linkedSelection = ref(null);
const lastLibraryIndex = ref(0);
const libraryIndex = computed(() => props.documents.findIndex(document => document.id === props.selectedId));
const selectedDetail = computed(() => props.selectedDocument?.id === props.selectedId ? props.selectedDocument : null);
const outsideDocument = computed(() => props.selectedId && libraryIndex.value < 0
  ? selectedDetail.value || (linkedSelection.value?.id === props.selectedId ? linkedSelection.value : null)
  : null);
const galleryDocuments = computed(() => {
  if (!outsideDocument.value) return props.documents;
  const index = Math.min(lastLibraryIndex.value, props.documents.length);
  return [...props.documents.slice(0, index), outsideDocument.value, ...props.documents.slice(index)];
});
const focusedIndex = computed(() => Math.max(0, galleryDocuments.value.findIndex(document => document.id === props.selectedId)));
const focusedDocument = computed(() => {
  const document = galleryDocuments.value[focusedIndex.value];
  return selectedDetail.value?.id === document?.id ? selectedDetail.value : document;
});
const focusedId = computed(() => focusedDocument.value?.id);
const documentCount = computed(() => Math.max(props.total || 0, props.documents.length).toLocaleString('de-DE'));
const focusedDate = computed(() => formatDate(focusedDocument.value?.document_date));
const COVER_RADIUS = 3;
const covers = computed(() => {
  const first = Math.max(0, focusedIndex.value - COVER_RADIUS);
  return galleryDocuments.value.slice(first, focusedIndex.value + COVER_RADIUS + 1).map((document, index) => {
    const offset = first + index - focusedIndex.value;
    const depth = Math.abs(offset);
    return {
      document,
      offset,
      url: documentThumbnailUrl(document.id),
      style: {
        '--cover-offset': offset,
        '--cover-angle': `${-Math.sign(offset) * 47}deg`,
        '--cover-scale': 1 - depth * 0.095,
        '--cover-z': COVER_RADIUS + 1 - depth,
        '--cover-opacity': 1 - depth * 0.17,
      },
    };
  });
});

function title(document) {
  return formatDocumentFilename(getDocumentTitle(document, 'Dokument'), props.showSuffix);
}

function formatDate(date) {
  return date ? String(date).slice(0, 10).split('-').reverse().join('.') : '';
}

watch(libraryIndex, index => { if (index >= 0) lastLibraryIndex.value = index; }, { immediate: true });

let pagingFrom = null;
watch(() => props.contextKey, () => {
  history.value = [];
  lastLibraryIndex.value = 0;
  pagingFrom = null;
});
watch([() => props.documents.length, () => props.loadingMore], ([length, loading]) => {
  if (loading || pagingFrom === null) return;
  const start = pagingFrom;
  pagingFrom = null;
  if (length > start) chooseCover(props.documents[start]);
});

function chooseCover(document) {
  history.value = [];
  linkedSelection.value = null;
  emit('select', document.id);
}

function step(direction) {
  const target = galleryDocuments.value[focusedIndex.value + direction];
  if (target) {
    pagingFrom = null;
    chooseCover(target);
  } else if (direction > 0 && props.hasMore && !props.loadingMore) {
    pagingFrom = props.documents.length;
    emit('load-more');
  }
}

let swipeStart = null;
let lastSwipe = -Infinity;
function startSwipe(event) {
  if (!event.isPrimary || event.pointerType === 'mouse') return;
  swipeStart = { x: event.clientX, y: event.clientY, id: event.pointerId };
}

function endSwipe(event) {
  if (swipeStart?.id !== event.pointerId) return;
  const dx = event.clientX - swipeStart.x;
  const dy = event.clientY - swipeStart.y;
  swipeStart = null;
  if (Math.abs(dx) > 40 && Math.abs(dx) > Math.abs(dy) * 1.4) {
    lastSwipe = performance.now();
    step(dx < 0 ? 1 : -1);
  }
}

function activateCover(cover) {
  if (performance.now() - lastSwipe < 350) return;
  if (cover.offset === 0) emit('read', cover.document.id);
  else chooseCover(cover.document);
}

function togglePreview() {
  if (!props.previewOpen && props.selectedId !== focusedId.value) emit('select', focusedId.value);
  emit('toggle-preview');
}

function followConnection(item) {
  history.value = [...history.value.slice(-19), { id: focusedId.value, title: getDocumentTitle(focusedDocument.value) }];
  linkedSelection.value = item;
  emit('select', item.id);
}

function returnToSource() {
  linkedSelection.value = history.value.at(-1);
  history.value = history.value.slice(0, -1);
  emit('select', linkedSelection.value.id);
}

const mode = ref('recommended');
const facets = computed(() => {
  const document = focusedDocument.value;
  const type = document?.document_type || document?.category || '';
  return [
    { mode: 'correspondent', label: 'Korrespondent', icon: 'mdi-account-outline', value: document?.correspondent_id,
      name: selectedDetail.value ? props.correspondentLabel || document?.correspondent_name : document?.correspondent_name },
    { mode: 'type', label: 'Dokumenttyp', icon: 'mdi-file-document-outline', value: type, name: type },
  ];
});
const activeFacet = computed(() => facets.value.find(facet => facet.mode === mode.value && facet.value));
const isFacetMode = computed(() => Boolean(activeFacet.value));
const effectiveMode = computed(() => activeFacet.value?.mode || (mode.value === 'links' ? 'links' : 'recommended'));
const preferences = computed(() => props.preferences ? normalizeRelatedPreferences(props.preferences) : undefined);
const metadataKey = computed(() => JSON.stringify([
  ...facets.value.map(facet => facet.value),
  focusedDocument.value?.display_name,
  (focusedDocument.value?.tags || []).map(tag => tag.id).sort(),
  preferences.value,
]));
const pdfLinks = computed(() => {
  const links = new Map();
  for (const annotation of props.annotations) {
    const id = annotation.target_document_id;
    if (annotation.document_id !== focusedId.value || !id || id === focusedId.value || links.has(id)) continue;
    links.set(id, { id, title: annotation.target_document_title, page: annotation.page });
  }
  return [...links.values()];
});
const connections = ref([]);
const relatedLoading = ref(false);
const connectionError = ref(false);
const moreConnections = ref(false);
const visibleConnections = computed(() => effectiveMode.value === 'links' ? pdfLinks.value : connections.value);
const connectionsLoading = computed(() => effectiveMode.value === 'links' ? props.annotationsLoading : relatedLoading.value);
const emptyConnectionMessage = computed(() => ({
  recommended: 'Keine ähnlichen Dokumente gefunden.',
  correspondent: 'Keine weiteren Dokumente dieses Korrespondenten.',
  type: 'Keine weiteren Dokumente dieses Typs.',
  links: 'In diesem PDF sind keine anderen Dokumente verlinkt.',
}[effectiveMode.value]));

let offset = 0;
let request;
let loadTimer;
function cancelConnectionRequest() {
  clearTimeout(loadTimer);
  request?.abort();
}

async function loadConnections(append = false) {
  const id = focusedId.value;
  if (!id || effectiveMode.value === 'links') return;
  cancelConnectionRequest();
  request = new AbortController();
  const { signal } = request;
  const start = append ? offset : 0;
  const facet = activeFacet.value;
  connectionError.value = false;
  relatedLoading.value = true;
  try {
    const limit = 5;
    const result = facet
      ? await listDocuments(new URLSearchParams({ limit: String(limit), offset: String(start),
        [facet.mode === 'type' ? 'document_type' : 'correspondent_id']: facet.value }), { signal })
      : await getRelatedDocuments(id, { limit, offset: start, preferences: preferences.value, signal });
    if (signal.aborted) return;
    const items = result.items || [];
    offset = start + items.length;
    const merged = [...(append ? connections.value : []), ...items.filter(item => item.id !== id)];
    connections.value = [...new Map(merged.map(item => [item.id, item])).values()];
    moreConnections.value = facet ? items.length > 0 && offset < (result.total ?? offset) : result.has_more === true;
  } catch {
    if (!signal.aborted) connectionError.value = true;
  } finally {
    if (!signal.aborted) relatedLoading.value = false;
  }
}

watch([focusedId, effectiveMode, metadataKey], ([id, currentMode]) => {
  cancelConnectionRequest();
  connections.value = [];
  offset = 0;
  connectionError.value = false;
  moreConnections.value = false;
  relatedLoading.value = Boolean(id && currentMode !== 'links');
  if (relatedLoading.value) loadTimer = setTimeout(loadConnections, 120);
}, { immediate: true });
onBeforeUnmount(cancelConnectionRequest);

function connectionReason(item) {
  if (effectiveMode.value === 'links') return item.page ? `Verlinkt auf Seite ${item.page}` : 'Im PDF verlinkt';
  if (isFacetMode.value) return formatDate(item.document_date);
  return [
    item.same_series ? 'Gleiche Serie' : (item.similar_title ? 'Ähnlicher Titel' : ''),
    item.same_correspondent && 'Gleicher Korrespondent',
    item.same_type && 'Gleicher Dokumenttyp',
    item.shared_tags?.length ? item.shared_tags.join(', ') : '',
  ].filter(Boolean).join(' · ');
}
</script>

<style scoped src="./documentFlowWorkspace.css"></style>
