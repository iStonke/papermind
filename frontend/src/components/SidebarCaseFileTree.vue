<template>
  <div ref="listRef" class="cf-tree" role="group" :aria-label="label || undefined">
    <div v-for="node in nodes" :key="node.item.id" class="cf-node" :data-id="node.item.id">
      <div class="cf-row" :class="{ 'cf-row--active': node.item.id === activeId, 'cf-row--closed': node.item.closed }"
        :style="{ '--depth': depth, '--accent': node.item.color }">
        <button v-if="node.children.length" type="button" class="cf-twisty"
          :aria-expanded="expanded.has(node.item.id)"
          :aria-label="(expanded.has(node.item.id) ? 'Unterdossiers ausblenden: ' : 'Unterdossiers einblenden: ') + node.item.title"
          @click="emit('toggle', node.item.id)">
          <v-icon size="14">{{ expanded.has(node.item.id) ? 'mdi-chevron-down' : 'mdi-chevron-right' }}</v-icon>
        </button>
        <span v-else class="cf-twisty" aria-hidden="true" />
        <button type="button" class="cf-main" :aria-current="node.item.id === activeId ? 'page' : undefined"
          :title="node.item.title" @click="emit('open', node.item.id)">
          <v-icon class="cf-icon" size="17" :icon="node.item.icon" />
          <span class="cf-label">{{ node.item.title }}</span>
          <v-icon v-if="node.item.rules_enabled" class="cf-auto" size="12" aria-label="automatisch"
            title="Automatische Zuordnung aktiv">mdi-auto-fix</v-icon>
          <span class="cf-count">{{ node.item.document_count }}</span>
        </button>
      </div>
      <SidebarCaseFileTree v-if="node.children.length && expanded.has(node.item.id)" :nodes="node.children"
        :depth="depth + 1" :active-id="activeId" :expanded="expanded"
        @open="emit('open', $event)" @toggle="emit('toggle', $event)" @reorder="emit('reorder', $event)" />
    </div>
  </div>
</template>

<script setup>
// Dossierbaum der Seitenleiste. Jede Geschwisterliste ist für sich per Ziehen
// sortierbar; Dossiers wechseln dabei nicht die Ebene.
import { onBeforeUnmount, onMounted, ref } from 'vue';
import Sortable from 'sortablejs';
import { moveId } from '../utils/caseFiles.js';

const props = defineProps({
  nodes: { type: Array, required: true },
  depth: { type: Number, default: 0 },
  activeId: { type: String, default: null },
  expanded: { type: Set, required: true },
  label: { type: String, default: '' },
});
const emit = defineEmits(['open', 'toggle', 'reorder']);
const listRef = ref(null);
let sortable = null;

onMounted(() => {
  const list = listRef.value;
  sortable = Sortable.create(list, {
    draggable: '>.cf-node',
    // Verschachtelte Listen haben eigene Instanzen: nur Zeilen dieser Ebene ziehen.
    filter: (event) => event.target.closest('.cf-tree') !== list,
    preventOnFilter: false,
    ghostClass: 'cf-node--ghost',
    animation: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 150,
    forceFallback: true,
    fallbackTolerance: 4,
    onEnd({ from, item, oldIndex, newIndex, oldDraggableIndex, newDraggableIndex }) {
      if (oldIndex === newIndex) return;
      // Vue-Reihenfolge im DOM wiederherstellen, dann das Modell ändern.
      const siblings = [...from.children].filter((child) => child !== item);
      from.insertBefore(item, siblings[oldIndex] ?? null);
      emit('reorder', moveId(props.nodes.map((node) => node.item.id), oldDraggableIndex, newDraggableIndex));
    },
  });
});
onBeforeUnmount(() => sortable?.destroy());
</script>

<style scoped>
.cf-tree { display: flex; flex-direction: column; }
.cf-row {
  display: flex; align-items: center; min-height: 30px; border-radius: 8px;
  padding-left: calc(6px + var(--depth) * 14px); color: var(--pm-sidebar-text);
}
.cf-row:hover { background: var(--pm-sidebar-hover); }
.cf-row--active { background: var(--pm-sidebar-active); }
.cf-twisty {
  display: grid; place-items: center; flex: none; width: 18px; height: 22px; border-radius: 5px;
  color: var(--pm-sidebar-muted);
}
button.cf-twisty:hover { color: var(--pm-sidebar-text); }
.cf-main {
  display: flex; align-items: center; gap: 8px; flex: 1; min-width: 0; height: 30px; padding: 0 10px 0 2px;
  text-align: left; font-size: .84rem; color: inherit;
}
.cf-icon { flex: none; color: color-mix(in srgb, var(--accent) 80%, var(--pm-sidebar-text)); }
.cf-label { flex: 1; min-width: 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; opacity: .82; }
.cf-row--active .cf-label { opacity: 1; font-weight: 550; }
.cf-row--closed .cf-label { opacity: .55; }
.cf-auto { flex: none; color: var(--pm-sidebar-muted); opacity: .75; }
.cf-count {
  flex: none; min-width: 2ch; text-align: right; font-size: .78rem; font-weight: 600;
  opacity: var(--pm-sidebar-count-opacity, .68); font-variant-numeric: tabular-nums;
}
.cf-main:focus-visible, .cf-twisty:focus-visible { outline: 2px solid var(--pm-sidebar-accent); outline-offset: -2px; border-radius: 7px; }
.cf-node--ghost > .cf-row { opacity: .4; }
:global(.sortable-fallback) .cf-row { background: var(--pm-sidebar-surface, var(--pm-sidebar-bg)); box-shadow: 0 6px 18px #0b14232e; }
</style>
