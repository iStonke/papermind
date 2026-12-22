<!--
  DocumentPreviewOverlay — große Vorschau eines Dokuments als Overlay nur über
  dem rechten Bereich (nächster `.corr-profile`), weitgehend rahmenlos: eine
  milchige Fläche mit einer scrollbaren PDF-Vorschau.

  Beim Öffnen wächst das Blatt aus dem angeklickten Vorschaubild.
  ←/→ wechseln zwischen den Dokumenten der Liste. In der Lese-Spalte
  kann der Wechsel animiert werden. Esc oder ein Klick daneben schließt.

  Optional: Slots `meta` (weitere Angaben in der Kopfzeile) und `actions`
  (Knöpfe vor dem Blättern), beide mit `{ item }`; `expandable` ergänzt einen
  Vollbild-Knopf (Ereignis `toggle-expand`). Einträge ohne
  `document_id` brauchen einen eigenen `key` und erscheinen mit `text` als
  Textblatt (z. B. Notizen). Der Slot `note` kann das Textblatt ersetzen
  und über `toolbarTarget` Editor-Werkzeuge in die Kopfzeile setzen.

  `target` setzt die Fläche in ein bestimmtes Element (z. B. eine feste
  Lese-Spalte); `vertical-keys` lässt dort auch ↑/↓ blättern.
-->
<template>
  <span ref="anchorEl" class="doc-overlay__anchor" hidden />
  <Teleport :to="containerEl || 'body'" :disabled="!containerEl">
    <Transition name="doc-overlay">
      <div
        v-if="current"
        ref="rootEl"
        class="doc-overlay"
        :class="{ 'doc-overlay--detached': !containerEl, 'doc-overlay--compact': compact, 'doc-overlay--note-editor': editingNote, 'doc-overlay--morph': morphing, 'is-static': staticMotion || closingByTransition }"
        role="region"
        :aria-label="`${editingNote ? 'Notiz bearbeiten' : 'Vorschau'}: ${titleOf(current)}`"
        tabindex="-1"
        @keydown="onKeydown"
        @click.self="close"
      >
        <header class="doc-overlay__bar">
          <!-- Kompakter Kopf mit Umfang und Position, wenn verfügbar. -->
          <div v-if="editingNote" ref="noteToolbarEl" class="doc-overlay__caption" />
          <div v-else-if="compact" class="doc-overlay__caption">
            <span v-if="current.document_id && pageLabel" class="doc-overlay__pages" :title="pageLabel">
              <v-icon size="15" aria-hidden="true">mdi-file-document-outline</v-icon>
              <strong>{{ pageCount }}</strong> {{ pageCount === 1 ? 'Seite' : 'Seiten' }}
            </span>
            <span v-else-if="!current.document_id" class="doc-overlay__pages">
              <v-icon size="15" aria-hidden="true">mdi-note-text-outline</v-icon> Notiz
            </span>
            <div v-if="items.length > 1" class="doc-overlay__steps">
              <button
                type="button"
                class="doc-overlay__btn doc-overlay__btn--quiet"
                :disabled="index <= 0"
                aria-label="Vorheriges Dokument"
                title="Vorheriges Dokument (←)"
                @click="step(-1)"
              ><v-icon size="20" aria-hidden="true">mdi-chevron-left</v-icon></button>
              <span class="doc-overlay__counter" aria-live="polite"
                :aria-label="`Dokument ${index + 1} von ${items.length}`">{{ index + 1 }}<span aria-hidden="true">/</span>{{ items.length }}</span>
              <button
                type="button"
                class="doc-overlay__btn doc-overlay__btn--quiet"
                :disabled="index >= items.length - 1"
                aria-label="Nächstes Dokument"
                title="Nächstes Dokument (→)"
                @click="step(1)"
              ><v-icon size="20" aria-hidden="true">mdi-chevron-right</v-icon></button>
            </div>
          </div>
          <div v-else class="doc-overlay__caption">
            <h2 class="doc-overlay__title" :title="titleOf(current)">{{ titleOf(current) }}</h2>
            <p class="doc-overlay__meta">
              <span v-if="current.document_type">{{ current.document_type }}</span>
              <span v-if="pageLabel">{{ pageLabel }}</span>
              <span v-if="dateLabel">{{ dateLabel }}</span>
              <slot name="meta" :item="current" />
              <span v-if="items.length > 1" class="doc-overlay__position">{{ index + 1 }} / {{ items.length }}</span>
            </p>
          </div>
          <div v-if="$slots.actions || expandable" class="doc-overlay__actions">
            <slot name="actions" :item="current" />
            <button
              v-if="expandable"
              type="button"
              class="doc-overlay__btn doc-overlay__btn--quiet"
              :aria-label="expanded ? 'Vollbild verlassen' : 'Vollbild'"
              :aria-pressed="expanded"
              :title="expanded ? 'Vollbild verlassen' : 'Vollbild'"
              @click="toggleExpand"
            ><v-icon size="18" aria-hidden="true">{{ expanded ? 'mdi-arrow-collapse' : 'mdi-arrow-expand' }}</v-icon></button>
          </div>
          <div class="doc-overlay__nav">
            <button
              v-if="!editingNote && !compact && items.length > 1"
              type="button"
              class="doc-overlay__btn"
              :disabled="index <= 0"
              aria-label="Vorheriges Dokument"
              title="Vorheriges Dokument (←)"
              @click="step(-1)"
            ><v-icon size="20" aria-hidden="true">mdi-chevron-left</v-icon></button>
            <button
              v-if="!editingNote && !compact && items.length > 1"
              type="button"
              class="doc-overlay__btn"
              :disabled="index >= items.length - 1"
              aria-label="Nächstes Dokument"
              title="Nächstes Dokument (→)"
              @click="step(1)"
            ><v-icon size="20" aria-hidden="true">mdi-chevron-right</v-icon></button>
            <button
              ref="closeRef"
              type="button"
              class="doc-overlay__btn"
              aria-label="Vorschau schließen"
              title="Schließen (Esc)"
              @click="close"
            ><v-icon size="20" aria-hidden="true">mdi-close</v-icon></button>
          </div>
        </header>
        <div class="doc-overlay__stages">
          <Transition name="doc-swap" :css="switchMotion" @before-leave="hideLeavingStage">
            <div
              :key="editingNote ? 'note-editor' : keyOf(current)"
              class="doc-overlay__stage"
              :class="{ 'is-opening': opening, 'is-ready': pageReady && !opening }"
              :aria-busy="!pageReady"
              @click.self="close"
            >
              <div class="doc-overlay__placeholder">
                <div class="doc-overlay__placeholder-box">
                  <div
                    ref="sheetEl"
                    class="doc-overlay__sheet"
                    :style="opening?.style"
                    @animationend.self="opening = null"
                  >
                    <img v-if="opening?.image" class="doc-overlay__thumbnail" :src="opening.image" alt="">
                  </div>
                </div>
              </div>
              <article v-if="!current.document_id" class="doc-overlay__text"
                :class="{ 'doc-overlay__text--editor': editingNote }" @click.self="close">
                <slot name="note" :item="current" :toolbar-target="noteToolbarEl">
                  <div class="doc-overlay__paper">
                    <h3>{{ titleOf(current) }}</h3>
                    <p>{{ current.text || 'Diese Notiz ist leer.' }}</p>
                  </div>
                </slot>
              </article>
              <PdfPreview
                v-else
                ref="previewRef"
                class="doc-overlay__pdf"
                :src="documentFileUrl(current.document_id, 'searchable')"
                :target-page="current.page || null"
                fit-page
                @first-page="pageReady = true"
                @failed="pageReady = true"
              />
            </div>
          </Transition>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup>
import { useDocumentTitles } from '../composables/useDocumentTitles.js';
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, provide, ref, useSlots, watch } from 'vue';
import { PREVIEW_STAGE } from '../utils/previewStageMotion.js';
import { documentFileUrl } from '../api/documents.js';
import { formatDocumentDateInputFromIso } from '../utils/dates.js';
import { motionOff } from '../utils/expandPanel.js';

const PdfPreview = defineAsyncComponent(() => import('./PdfPreview.vue'));

const props = defineProps({
  /** Geöffnetes Dokument (null = zu). */
  modelValue: { type: String, default: null },
  /** Dokumente, zwischen denen ←/→ wechseln ({ document_id, title, page?, … }); `page` öffnet auf dieser Seite. */
  items: { type: Array, default: () => [] },
  /** Thumbnail des Auslösers für die Öffnungsanimation. */
  thumbnail: { type: Object, default: null },
  /** Sanfter Übergang beim Wechsel in einer bereits geöffneten Vorschau. */
  animateSwitch: { type: Boolean, default: false },
  /** Bereich, den das Overlay überdeckt (nächster Vorfahr mit diesem Selektor). */
  container: { type: String, default: '.corr-profile' },
  /** Fester Zielbereich; hat Vorrang vor `container`. */
  target: { type: Object, default: null },
  /** Schlichter Kopf ohne Titel, Datum und Metadaten-Slot. */
  compact: { type: Boolean, default: false },
  /** Blendet die Gesamtseitenzahl im Vorschaukopf aus. */
  hidePageCount: { type: Boolean, default: false },
  /** Zeigt einen Vollbild-Knopf (Ereignis `toggle-expand`); `expanded` steuert sein Symbol. */
  expandable: { type: Boolean, default: false },
  expanded: { type: Boolean, default: false },
  /** ↑/↓ blättern zusätzlich (Liste neben der Vorschau). */
  verticalKeys: { type: Boolean, default: false },
});
const emit = defineEmits(['update:modelValue', 'closed', 'toggle-expand']);
const slots = useSlots();

const anchorEl = ref(null);
const closestEl = ref(null);
const containerEl = computed(() => props.target || closestEl.value);
const sheetEl = ref(null);
const previewRef = ref(null);
const closeRef = ref(null);
const noteToolbarEl = ref(null);
const opening = ref(null);
const pageReady = ref(false);
const staticMotion = ref(false);
const switchMotion = ref(false);

function hideLeavingStage(element) {
  element.inert = true;
  element.setAttribute('aria-hidden', 'true');
}

onMounted(() => {
  closestEl.value = anchorEl.value?.closest?.(props.container) || null;
});

/** Dokumente über ihre ID, andere Einträge (z. B. Notizen) über einen eigenen Schlüssel. */
function keyOf(item) {
  return item?.document_id || item?.key || null;
}
const current = computed(() => props.items.find(item => keyOf(item) === props.modelValue) || null);
const editingNote = computed(() => !!current.value && !current.value.document_id && !!slots.note);
const index = computed(() => props.items.findIndex(item => keyOf(item) === props.modelValue));
const pageCount = computed(() => previewRef.value?.pageCount || 0);
const pageLabel = computed(() => {
  if (props.hidePageCount) return '';
  const count = pageCount.value;
  if (!count) return '';
  return count === 1 ? '1 Seite' : `${count} Seiten`;
});

const dateLabel = computed(() => formatDocumentDateInputFromIso(current.value?.document_date));

const { formatTitle } = useDocumentTitles();

function titleOf(item) {
  return formatTitle(item, 'Ohne Titel');
}

// ── Vollbild-Wechsel ────────────────────────────────────────────────────────
// Die Fläche zieht per View Transition auf bzw. zurück. Benannt werden nur
// deckende Teile (Blatt, Kopf-Gruppen): Sie wandern als eigene Bilder, die
// milchige Fläche mit Weichzeichner blendet im Seitenbild mit. Ein benanntes
// Element mit backdrop-filter würde zur Backdrop-Wurzel und die Unschärfe erst
// am Ende sichtbar „einschnappen“.
const EXPAND_MS = 320;
const rootEl = ref(null);
const morphing = ref(false);
// PdfPreview rendert nach einer Größenänderung neu; die angekündigte Bewegung
// schiebt das bis nach der Landung auf (follow: false – das Blatt skaliert
// hier die View Transition, nicht PdfPreview selbst).
const stageMotion = ref(null);
provide(PREVIEW_STAGE, { motion: stageMotion, bottomInset: computed(() => 0) });

async function toggleExpand() {
  const change = async () => {
    // Start erst hier: Der Browser ruft das Umschalten ggf. einige Frames nach dem Klick auf.
    stageMotion.value = { start: performance.now(), duration: EXPAND_MS + 80, easing: 'linear', inset: 0, follow: false };
    emit('toggle-expand');
    await nextTick();
  };
  if (!rootEl.value || !document.startViewTransition || motionOff()) return change();
  morphing.value = true;
  await nextTick();
  try {
    await document.startViewTransition(change).finished;
  } catch {
    // Abgebrochener Übergang: Zustand ist trotzdem umgeschaltet.
  } finally {
    morphing.value = false;
  }
}

// Schließen aus dem Vollbild: Eine Deckkraft-Animation der großen Fläche
// müsste den Weichzeichner in jedem Frame neu berechnen. Stattdessen blendet
// eine View Transition zwei fertige Seitenbilder über; die CSS-Ausblendung
// entfällt dabei (is-static).
const closingByTransition = ref(false);

function close() {
  const id = props.modelValue;
  if (!id) return;
  const finish = () => {
    emit('update:modelValue', null);
    emit('closed', id);
  };
  if (!props.expanded || !rootEl.value || !document.startViewTransition || motionOff()) {
    finish();
    return;
  }
  closingByTransition.value = true;
  document.documentElement.classList.add('pm-preview-closing');
  const transition = document.startViewTransition(async () => { finish(); await nextTick(); });
  transition.finished.catch(() => {}).finally(() => {
    closingByTransition.value = false;
    document.documentElement.classList.remove('pm-preview-closing');
  });
}

function step(delta) {
  const next = props.items[index.value + delta];
  if (!next) return;
  emit('update:modelValue', keyOf(next));
}

function onKeydown(event) {
  if (event.defaultPrevented) return;
  if (event.key === 'Escape') {
    event.preventDefault();
    event.stopPropagation();
    close();
    return;
  }
  // In Eingabefeldern (z. B. PDF-Suche) bleiben die Pfeiltasten beim Feld.
  if (event.target?.closest?.('input, textarea, [contenteditable="true"]')) return;
  const vertical = props.verticalKeys && ['ArrowUp', 'ArrowDown'].includes(event.key);
  if (event.key === 'ArrowLeft' || (vertical && event.key === 'ArrowUp')) { event.preventDefault(); step(-1); }
  else if (event.key === 'ArrowRight' || (vertical && event.key === 'ArrowDown')) { event.preventDefault(); step(1); }
}

// Geht der Fokus verloren (z. B. nach einem Bestätigungsdialog), nimmt die
// offene Vorschau Esc und ←/→ trotzdem an.
function onStrayKeydown(event) {
  const focus = document.activeElement;
  if (props.modelValue && (!focus || focus === document.body)) onKeydown(event);
}
onMounted(() => window.addEventListener('keydown', onStrayKeydown));
onBeforeUnmount(() => window.removeEventListener('keydown', onStrayKeydown));

// Verschwindet das Dokument aus der Liste (z. B. zugeordnet), schließt die Vorschau.
watch(() => props.items, () => {
  if (props.modelValue && !current.value) close();
});
watch(() => props.modelValue, async (id, previous, onCleanup) => {
  opening.value = null;
  // Ein Textblatt ist sofort fertig; nur PDFs melden ihre erste Seite.
  pageReady.value = !!id && !current.value?.document_id;
  staticMotion.value = motionOff();
  switchMotion.value = !!(id && previous && props.animateSwitch && !staticMotion.value);
  if (!id || previous) return;
  const image = props.thumbnail?.querySelector('img');
  const loadedImage = image?.complete && image.naturalWidth && !image.hidden ? image : null;
  const source = staticMotion.value ? null : (loadedImage || props.thumbnail)?.getBoundingClientRect();
  let cancelled = false;
  onCleanup(() => { cancelled = true; });
  await nextTick();
  if (cancelled) return;
  const target = sheetEl.value?.getBoundingClientRect();
  if (source?.width && source.height && target?.width && target.height) {
    opening.value = {
      image: loadedImage?.currentSrc || loadedImage?.src,
      style: {
        '--open-x': `${source.left - target.left}px`,
        '--open-y': `${source.top - target.top}px`,
        '--open-scale-x': source.width / target.width,
        '--open-scale-y': source.height / target.height,
      },
    };
  }
  closeRef.value?.focus?.({ preventScroll: true });
});
</script>

<style scoped>
/* Milchige Fläche nur über dem rechten Bereich; kein Rahmen, keine Karte. */
.doc-overlay {
  position: absolute;
  inset: 0;
  z-index: 30;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  background: color-mix(in srgb, var(--pm-app-surface) 70%, transparent);
  -webkit-backdrop-filter: blur(12px) saturate(120%);
  backdrop-filter: blur(12px) saturate(120%);
  outline: none;
  /* PdfPreview ohne eigene Bühne: das Blatt liegt direkt auf der Fläche. */
  --pm-viewer-surface: transparent;
  --pm-pdf-stage-bg: transparent;
}
.doc-overlay--detached { position: fixed; }

.doc-overlay__bar {
  position: relative;
  z-index: 2;
  flex: none;
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 14px 18px 6px 22px;
}
.doc-overlay__caption { flex: 1; min-width: 0; }
.doc-overlay__title {
  margin: 0;
  overflow: hidden;
  color: var(--pm-text);
  font-size: 0.98rem;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.doc-overlay__meta { display: flex; flex-wrap: wrap; margin: 2px 0 0; color: var(--pm-muted); font-size: 0.78rem; }
.doc-overlay__meta span + span::before { content: '·'; margin: 0 8px; color: color-mix(in srgb, var(--pm-muted) 70%, transparent); }
.doc-overlay__position { font-variant-numeric: tabular-nums; }
.doc-overlay__nav { display: flex; flex: none; gap: 6px; }
.doc-overlay__actions { display: flex; flex: none; flex-wrap: wrap; align-items: center; justify-content: flex-end; gap: 4px; min-width: 0; }
.doc-overlay__btn {
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: color-mix(in srgb, var(--pm-text) 7%, transparent);
  color: var(--pm-text);
  cursor: pointer;
  transition: background-color 140ms ease, opacity 140ms ease;
}
.doc-overlay__btn:hover:not(:disabled) { background: color-mix(in srgb, var(--pm-text) 14%, transparent); }
.doc-overlay__btn:disabled { opacity: 0.35; cursor: default; }
.doc-overlay--compact .doc-overlay__bar { align-items: center; gap: 8px; padding: 10px 12px 4px 18px; }
.doc-overlay--compact .doc-overlay__meta { flex-wrap: nowrap; white-space: nowrap; }
.doc-overlay--compact .doc-overlay__nav { gap: 4px; }
.doc-overlay--compact .doc-overlay__btn { width: 30px; height: 30px; }
.doc-overlay--compact .doc-overlay__caption { display: flex; align-items: center; gap: 10px; min-height: 30px; }
.doc-overlay--note-editor {
  --doc-overlay-note-inset: clamp(8px, 3%, 32px);
  container-type: size;
}
.doc-overlay--note-editor .doc-overlay__bar { gap: 4px; padding-inline: var(--doc-overlay-note-inset); }
.doc-overlay__steps { display: flex; align-items: center; gap: 2px; }
/* Umfang des Dokuments als ruhige Plakette links. */
.doc-overlay__pages {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 26px;
  padding: 0 11px 0 9px;
  border-radius: 999px;
  background: color-mix(in srgb, var(--pm-text) 6%, transparent);
  color: var(--pm-muted);
  font-size: 0.78rem;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}
.doc-overlay__pages strong { margin-right: -2px; color: var(--pm-text); font-weight: 650; }
.doc-overlay__pages .v-icon { opacity: 0.75; }
/* Position zwischen den Pfeilen. */
.doc-overlay__counter {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 38px;
  color: var(--pm-muted);
  font-size: 0.78rem;
  font-variant-numeric: tabular-nums;
}
.doc-overlay__counter > span { margin: 0 3px; opacity: 0.55; }
.doc-overlay__btn--quiet { background: transparent; }
/* Nur während des Vollbild-Wechsels benannt (siehe toggleExpand). */
.doc-overlay--morph .doc-overlay__stages { view-transition-name: pm-preview-sheet; }
.doc-overlay--morph .doc-overlay__caption { view-transition-name: pm-preview-lead; }
.doc-overlay--morph .doc-overlay__actions { view-transition-name: pm-preview-tools; }
.doc-overlay--morph .doc-overlay__nav { view-transition-name: pm-preview-close; }
.doc-overlay__btn:focus-visible { outline: 2px solid var(--pm-accent); outline-offset: 2px; }

.doc-overlay__stages { display: grid; grid-template: minmax(0, 1fr) / minmax(0, 1fr); flex: 1; min-height: 0; overflow: hidden; }
.doc-overlay__stage {
  position: relative;
  grid-area: 1 / 1;
  min-height: 0;
  padding: 4px clamp(24px, 6%, 56px) 12px;
}
.doc-swap-enter-active { transition: opacity 200ms ease-out, transform 220ms ease-out; }
.doc-swap-leave-active { transition: opacity 160ms ease-in, transform 180ms ease-in; pointer-events: none; }
.doc-swap-enter-from { opacity: 0; transform: translateX(12px); }
.doc-swap-leave-to { opacity: 0; transform: translateX(-8px); }
.doc-overlay__stage :deep(.pdf-preview__pages) {
  align-items: safe center;
  overscroll-behavior: contain;
}
.doc-overlay__stage.is-opening .doc-overlay__pdf,
.doc-overlay__stage.is-opening .doc-overlay__text { visibility: hidden; }
.doc-overlay__stage.is-opening .doc-overlay__sheet {
  transform-origin: top left;
  animation: doc-grow 320ms cubic-bezier(0.2, 0.8, 0.2, 1) both;
}
@keyframes doc-grow {
  from {
    transform: translate(var(--open-x), var(--open-y)) scale(var(--open-scale-x), var(--open-scale-y));
  }
  to { transform: none; }
}

.doc-overlay__thumbnail {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  border-radius: inherit;
  animation: doc-thumbnail-fade 320ms ease both;
}
@keyframes doc-thumbnail-fade {
  0%, 40% { opacity: 1; }
  100% { opacity: 0; }
}

.doc-overlay__placeholder {
  position: absolute;
  inset: 4px clamp(24px, 6%, 56px) 12px;
  display: flex;
  justify-content: center;
  padding: 0 20px 16px;
  pointer-events: none;
  transition: opacity 220ms ease;
}
/* Platzhalter so groß wie eine eingepasste A4-Seite (Breite oder Höhe begrenzt). */
.doc-overlay__placeholder-box { flex: 1; display: flex; justify-content: center; min-width: 0; container-type: size; }
.doc-overlay__sheet {
  position: relative;
  width: min(100cqw, calc(100cqh / 1.414));
  height: min(100cqh, calc(100cqw * 1.414));
  border-radius: 3px;
  background: #fff;
  box-shadow: 0 10px 28px rgb(0 0 0 / 0.12), 0 1px 3px rgb(0 0 0 / 0.1);
}
.doc-overlay__stage.is-ready .doc-overlay__placeholder { opacity: 0; }

/* Textblatt: dieselbe Papierfläche wie ein PDF, nur mit Fließtext. */
.doc-overlay__text { position: absolute; inset: 4px clamp(24px, 6%, 56px) 12px; overflow-y: auto; overscroll-behavior: contain; }
.doc-overlay__text--editor { inset-inline: var(--doc-overlay-note-inset); overflow: hidden; border-radius: 8px; }
.doc-overlay__paper {
  max-width: 720px; min-height: 100%; margin: 0 auto; padding: clamp(24px, 5%, 56px);
  border-radius: 3px; background: #fff; color: #1f2933;
  box-shadow: 0 10px 28px rgb(0 0 0 / 0.12), 0 1px 3px rgb(0 0 0 / 0.1);
}
.doc-overlay__paper h3 { margin: 0 0 16px; font-size: 1.3rem; font-weight: 650; letter-spacing: -0.01em; }
.doc-overlay__paper p { margin: 0; font-size: 0.95rem; line-height: 1.65; white-space: pre-wrap; overflow-wrap: anywhere; }

/* Eigene Ladeanzeige der Vorschau ausblenden – der Platzhalter übernimmt. */
.doc-overlay__stage :deep(.pdf-preview__state--loading) { visibility: hidden; }

.doc-overlay-enter-active, .doc-overlay-leave-active { transition: opacity 200ms ease; }
.doc-overlay-enter-from, .doc-overlay-leave-to { opacity: 0; }

@media (prefers-reduced-motion: reduce) {
  .doc-overlay-enter-active, .doc-overlay-leave-active { transition: none; }
}
.doc-overlay.is-static.doc-overlay-enter-active,
.doc-overlay.is-static.doc-overlay-leave-active { transition: none; }
</style>

<style>
/* Vollbild-Wechsel (View Transition): gleiche Kurve für alle wandernden Teile. */
::view-transition-group(pm-preview-sheet),
::view-transition-group(pm-preview-lead),
::view-transition-group(pm-preview-tools),
::view-transition-group(pm-preview-close) {
  animation-duration: 320ms;
  animation-timing-function: cubic-bezier(0.2, 0, 0, 1);
}
/* Blatt unverzerrt und mittig, während die Fläche auf-/zuzieht. */
::view-transition-old(pm-preview-sheet),
::view-transition-new(pm-preview-sheet) {
  height: 100%;
  object-fit: contain;
  object-position: center;
}
/* Seiten-Chip und Pfeile bleiben links und werden nicht gestreckt. */
::view-transition-old(pm-preview-lead),
::view-transition-new(pm-preview-lead) {
  width: auto;
  height: 100%;
  object-fit: none;
  object-position: left center;
}
::view-transition-old(root),
::view-transition-new(root) { animation-duration: 320ms; }
/* Schließen aus dem Vollbild: nur Überblenden, etwas kürzer. */
:root.pm-preview-closing::view-transition-old(root),
:root.pm-preview-closing::view-transition-new(root) { animation-duration: 220ms; }
</style>
