<template>
  <!-- Quellenfluss: Dokumente → Prüfung → Themen; Kurvenstärke = belegte Fakten. -->
  <figure ref="root" class="flow" :hidden="!layout" :class="{ 'has-focus': !!highlight }">
    <svg v-if="layout" :width="layout.width" :height="layout.height" :viewBox="`0 0 ${layout.width} ${layout.height}`" role="img" :aria-label="summary" preserveAspectRatio="xMidYMin meet">
      <text class="flow__caption" x="0" y="12">Dokumente</text>
      <text class="flow__caption" :x="layout.gate" y="12" text-anchor="middle">Prüfung gegen Belege</text>
      <text class="flow__caption" :x="layout.width" y="12" text-anchor="end">Themen</text>
      <line class="flow__gate" :x1="layout.gate" :x2="layout.gate" y1="20" :y2="layout.height - 4" />
      <path v-for="path in layout.paths" :key="path.document_id + path.section" :ref="el => register(path, el)"
        class="flow__link" :d="path.d" :stroke-width="path.width"
        :class="{ 'is-on': linkOn(path), 'is-current': running && path.section === current }">
        <title>{{ linkTitle(path) }}</title>
      </path>
      <!-- Partikel: geprüfte Fakten wandern zum Thema, verworfene bleiben an der Prüflinie hängen. -->
      <g ref="particles" class="flow__particles" aria-hidden="true" />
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
        :class="{ 'is-on': sectionOn(section), 'is-current': running && section.key === current }" :transform="`translate(${section.x} ${section.y})`"
        @mouseenter="emit('focus', { section: section.key })" @mouseleave="emit('focus', null)">
        <rect :width="layout.sectionWidth" :height="FLOW.node" rx="10" />
        <text class="flow__title" x="14" y="17">{{ clipText(section.title, chars(layout.sectionWidth)) }}</text>
        <text class="flow__sub" x="14" y="31">{{ section.facts }} {{ section.facts === 1 ? 'Fakt' : 'Fakten' }}</text>
      </g>
    </svg>
  </figure>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { useDocumentTitles } from '../composables/useDocumentTitles.js';
import { FLOW, MORE_DOCUMENTS, clipText, flowFocus, flowLayout } from '../utils/caseFileBriefing.js';

const props = defineProps({
  /** ``flow`` aus GET /briefing. */
  flow: { type: Object, default: null },
  /** Themen des angezeigten Briefings (Reihenfolge und Titel). */
  sections: { type: Array, default: () => [] },
  /** { doc } oder { section } – gemeinsam mit den Absätzen hervorgehoben. */
  focus: { type: Object, default: null },
  /** Ein Durchgang läuft: Punkte wandern über die Kurven. */
  running: { type: Boolean, default: false },
  /** Thema, das gerade geschrieben wird – die Punkte fließen dorthin. */
  current: { type: String, default: null },
  /** Verworfene Sätze des laufenden Durchgangs; jeder neue erzeugt einen roten Punkt. */
  rejected: { type: Array, default: () => [] },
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
onBeforeUnmount(() => {
  observer?.disconnect();
  cancelAnimationFrame(frame);
});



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
// ── Partikel ── (direkt im DOM: bis zu ~30 Punkte je Bild, ohne Vue-Reaktivität)
const SVG = 'http://www.w3.org/2000/svg';
const SPAWN_MS = 260;
const TRAVEL_MS = 1500;
const STUCK_MS = 1300;
const reduceMotion = typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
const particles = ref(null);
const pathEls = new Map();
const live = [];
let frame = 0;
let lastSpawn = 0;

function register(path, el) {
  const key = `${path.document_id}|${path.section}`;
  if (el) pathEls.set(key, { el, path, gate: null });
  else pathEls.delete(key);
}
/** Länge entlang der Kurve, an der sie die Prüflinie kreuzt (Binärsuche). */
function gateLength(entry) {
  if (entry.gate != null) return entry.gate;
  const total = entry.el.getTotalLength();
  let low = 0;
  let high = total;
  for (let i = 0; i < 18; i += 1) {
    const mid = (low + high) / 2;
    if (entry.el.getPointAtLength(mid).x < layout.value.gate) low = mid; else high = mid;
  }
  entry.gate = low;
  return low;
}
function pick(section) {
  const entries = [...pathEls.values()].filter(entry => !section || entry.path.section === section);
  const pool = entries.length ? entries : [...pathEls.values()];
  const total = pool.reduce((sum, entry) => sum + entry.path.count, 0);
  let roll = Math.random() * total;
  return pool.find(entry => (roll -= entry.path.count) <= 0) || pool[0];
}
function spawn(entry, kind, now) {
  if (!entry || !particles.value) return;
  const dot = document.createElementNS(SVG, 'circle');
  dot.setAttribute('r', kind === 'rejected' ? '3.6' : '3');
  dot.setAttribute('class', `flow__particle is-${kind}`);
  particles.value.appendChild(dot);
  const length = entry.el.getTotalLength();
  live.push({ dot, entry, kind, start: now, end: kind === 'rejected' ? gateLength(entry) : length,
    // Leicht versetzt, damit Punkte auf derselben Kurve nicht übereinander liegen.
    speed: TRAVEL_MS * (0.85 + Math.random() * 0.3) * (kind === 'rejected' ? (gateLength(entry) / length) : 1) });
}
function tick(now) {
  if (props.running && now - lastSpawn > SPAWN_MS && pathEls.size) {
    lastSpawn = now;
    spawn(pick(props.current), 'fact', now);
  }
  for (let i = live.length - 1; i >= 0; i -= 1) {
    const item = live[i];
    const elapsed = now - item.start;
    const t = Math.min(elapsed / item.speed, 1);
    const eased = item.kind === 'rejected' ? 1 - (1 - t) ** 2 : t;
    const point = item.entry.el.isConnected ? item.entry.el.getPointAtLength(item.end * eased) : null;
    let opacity = t < 0.12 ? t / 0.12 : 1;
    if (item.kind === 'fact' && t > 0.85) opacity = (1 - t) / 0.15;
    if (item.kind === 'rejected' && t >= 1) opacity = Math.max(1 - (elapsed - item.speed) / STUCK_MS, 0);
    const done = !point || (item.kind === 'fact' ? t >= 1 : opacity <= 0);
    if (done) {
      item.dot.remove();
      live.splice(i, 1);
      continue;
    }
    // Hängengebliebene zittern kurz an der Prüflinie.
    const shake = item.kind === 'rejected' && t >= 1 ? Math.sin(elapsed / 40) * 1.6 * opacity : 0;
    item.dot.setAttribute('cx', (point.x + shake).toFixed(1));
    item.dot.setAttribute('cy', point.y.toFixed(1));
    item.dot.setAttribute('opacity', opacity.toFixed(2));
  }
  frame = props.running || live.length ? requestAnimationFrame(tick) : 0;
}
function wake() {
  if (!reduceMotion && !frame) frame = requestAnimationFrame(tick);
}
watch(() => props.running, (running) => { if (running) wake(); }, { immediate: true });
watch(() => props.rejected.length, (count, before = 0) => {
  if (reduceMotion || count <= before) return;
  const now = performance.now();
  props.rejected.slice(before).forEach((item, index) => {
    // Gestaffelt, damit mehrere Verworfene einzeln sichtbar werden.
    setTimeout(() => { spawn(pick(item.topic), 'rejected', performance.now()); wake(); }, index * 220);
  });
  lastSpawn = now;
});
// Neue Kurven (Themen kommen dazu): Länge bis zur Prüflinie neu bestimmen.
watch(layout, () => { pathEls.forEach((entry) => { entry.gate = null; }); });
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
.flow__link.is-current { stroke-opacity: .5; }
.flow__node--topic.is-current rect { stroke: rgb(var(--v-theme-primary)); stroke-width: 1.5; }
/* Partikel entstehen per JS ohne Scope-Attribut. */
.flow__particles :deep(.flow__particle.is-fact) { fill: rgb(var(--v-theme-primary)); }
.flow__particles :deep(.flow__particle.is-rejected) { fill: rgb(var(--v-theme-error)); }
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
