<template>
  <!-- Quellenfluss: Dokumente → Prüfung → Themen; Kurvenstärke = belegte Fakten. -->
  <figure ref="root" class="flow" :hidden="!layout" :class="{ 'has-focus': !!highlight }">
    <svg v-if="layout" :width="layout.width" :height="layout.height" :viewBox="`0 0 ${layout.width} ${layout.height}`" role="img" :aria-label="summary" preserveAspectRatio="xMidYMin meet">
      <text class="flow__caption" x="0" y="12">Dokumente</text>
      <text class="flow__caption" :x="layout.gate" y="12" text-anchor="middle">Prüfung gegen Belege</text>
      <text class="flow__caption" :x="layout.width" y="12" text-anchor="end">Themen</text>
      <line class="flow__gate" :x1="layout.gate" :x2="layout.gate" y1="20" :y2="layout.height - 4" />
      <path v-for="path in layout.paths" :key="path.document_id + path.section" class="flow__link" :d="path.d"
        :stroke-width="path.width" :class="{ 'is-on': linkOn(path) }">
        <title>{{ linkTitle(path) }}</title>
      </path>
      <g v-for="doc in layout.docs" :key="doc.id" class="flow__node flow__node--doc"
        :class="{ 'is-on': docOn(doc), 'is-bundle': doc.id === MORE_DOCUMENTS }"
        :transform="`translate(${doc.x} ${doc.y})`" :role="doc.id === MORE_DOCUMENTS ? null : 'button'"
        :tabindex="doc.id === MORE_DOCUMENTS ? null : 0" :aria-label="docLabel(doc)"
        @mouseenter="emit('focus', { doc: doc.id })" @mouseleave="emit('focus', null)"
        @focus="emit('focus', { doc: doc.id })" @blur="emit('focus', null)"
        @click="openDoc(doc)" @keydown.enter.prevent="openDoc(doc)" @keydown.space.prevent="openDoc(doc)">
        <title>{{ docLabel(doc) }}</title>
        <rect :width="layout.docWidth" :height="FLOW.node" rx="10" />
        <text class="flow__title" x="12" y="17">{{ clipText(docTitle(doc), chars(layout.docWidth)) }}</text>
        <text class="flow__sub" x="12" y="31">{{ docSub(doc) }}</text>
      </g>
      <g v-for="section in layout.sections" :key="section.key" class="flow__node flow__node--topic"
        :class="{ 'is-on': sectionOn(section) }" :transform="`translate(${section.x} ${section.y})`"
        @mouseenter="emit('focus', { section: section.key })" @mouseleave="emit('focus', null)">
        <rect :width="layout.sectionWidth" :height="FLOW.node" rx="10" />
        <text class="flow__title" x="14" y="17">{{ clipText(section.title, chars(layout.sectionWidth)) }}</text>
        <text class="flow__sub" x="14" y="31">{{ section.facts }} {{ section.facts === 1 ? 'Fakt' : 'Fakten' }}</text>
      </g>
    </svg>
  </figure>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue';
import { useDocumentTitles } from '../composables/useDocumentTitles.js';
import { FLOW, MORE_DOCUMENTS, clipText, flowFocus, flowLayout } from '../utils/caseFileBriefing.js';

const props = defineProps({
  /** ``flow`` aus GET /briefing. */
  flow: { type: Object, default: null },
  /** Themen des angezeigten Briefings (Reihenfolge und Titel). */
  sections: { type: Array, default: () => [] },
  /** { doc } oder { section } – gemeinsam mit den Absätzen hervorgehoben. */
  focus: { type: Object, default: null },
});
const emit = defineEmits(['focus', 'open']);
const { formatFilename } = useDocumentTitles();

// Echte Breite messen: die Grafik wird neu gelegt statt skaliert, die Schrift bleibt gleich groß.
const root = ref(null);
const width = ref(FLOW.width);
let observer = null;
onMounted(() => {
  if (!root.value || typeof ResizeObserver === 'undefined') return;
  observer = new ResizeObserver(([entry]) => { width.value = Math.round(entry.contentRect.width) || FLOW.width; });
  observer.observe(root.value);
});
onBeforeUnmount(() => observer?.disconnect());

const layout = computed(() => flowLayout(props.flow, props.sections, { width: width.value }));
const highlight = computed(() => flowFocus(layout.value, props.focus));
const summary = computed(() => {
  if (!layout.value) return '';
  return `${layout.value.docs.length} Dokumente tragen zu ${layout.value.sections.length} Themen bei.`;
});

/** Zeichen, die in einen Knoten passen (Titelschrift ≈ 7 px je Zeichen). */
function chars(nodeWidth) {
  return Math.max(10, Math.floor((nodeWidth - 24) / 7));
}
function docTitle(doc) {
  return doc.id === MORE_DOCUMENTS ? doc.title : formatFilename(doc.title);
}
function docSub(doc) {
  const date = doc.date ? new Date(doc.date).toLocaleDateString('de-DE') : '';
  return [date, `${doc.facts} ${doc.facts === 1 ? 'Fakt' : 'Fakten'}`].filter(Boolean).join(' · ');
}
function docLabel(doc) {
  return doc.id === MORE_DOCUMENTS ? `${doc.title}, ${doc.facts} Fakten` : `${docTitle(doc)} öffnen, ${docSub(doc)}`;
}
function linkTitle(path) {
  const doc = layout.value.docs.find(item => item.id === path.document_id);
  const section = layout.value.sections.find(item => item.key === path.section);
  return `${doc ? docTitle(doc) : ''} → ${section?.title || ''}: ${path.count} ${path.count === 1 ? 'Fakt' : 'Fakten'}`;
}
function docOn(doc) {
  return !highlight.value || highlight.value.docs.has(doc.id);
}
function sectionOn(section) {
  return !highlight.value || highlight.value.sections.has(section.key);
}
function linkOn(path) {
  if (!highlight.value) return false;
  return props.focus.doc ? path.document_id === props.focus.doc : path.section === props.focus.section;
}
function openDoc(doc) {
  if (doc.id === MORE_DOCUMENTS) return;
  emit('open', { document_id: doc.id, title: doc.title, document_date: doc.date, page: null });
}
</script>

<style scoped>
.flow { margin: 0; min-width: 0; overflow-x: auto; }
.flow svg { display: block; overflow: visible; }
.flow__caption { font-size: 10.5px; font-weight: 600; letter-spacing: .04em; fill: var(--muted, rgba(var(--v-theme-on-surface), .55)); }
.flow__gate { stroke: rgba(var(--v-theme-on-surface), .22); stroke-width: 1; stroke-dasharray: 3 5; }
.flow__link {
  fill: none; stroke: rgb(var(--v-theme-primary)); stroke-opacity: .28; stroke-linecap: round;
  transition: stroke-opacity var(--pm-motion-fast, .15s) ease;
}
.flow.has-focus .flow__link { stroke-opacity: .08; }
.flow.has-focus .flow__link.is-on { stroke-opacity: .6; }
.flow__node rect {
  fill: rgb(var(--v-theme-surface)); stroke: rgba(var(--v-theme-on-surface), .12); stroke-width: 1;
  transition: stroke var(--pm-motion-fast, .15s) ease;
}
.flow__node--topic rect { fill: rgba(var(--v-theme-primary), .08); stroke: rgba(var(--v-theme-primary), .25); }
.flow__node { transition: opacity var(--pm-motion-fast, .15s) ease; }
.flow.has-focus .flow__node:not(.is-on) { opacity: .35; }
.flow__node--doc:not(.is-bundle) { cursor: pointer; }
.flow__node--doc:not(.is-bundle):is(:hover, :focus-visible) rect { stroke: rgba(var(--v-theme-primary), .7); }
.flow__node:focus { outline: none; }
.flow__node--doc.is-bundle rect { stroke-dasharray: 4 4; }
.flow__title { font-size: 12.5px; font-weight: 600; fill: rgb(var(--v-theme-on-surface)); }
.flow__sub { font-size: 10.5px; fill: var(--muted, rgba(var(--v-theme-on-surface), .55)); }
@media (prefers-reduced-motion: reduce) {
  .flow__link, .flow__node, .flow__node rect { transition: none; }
}
</style>
