<!--
  TopCorrespondentsWidget — Rangliste der häufigsten Korrespondenten. Passt die
  Zahl sichtbarer Zeilen per ResizeObserver an die verfügbare Kartenhöhe an, um
  nicht über den Rand zu laufen.
-->
<template>
  <article class="dash-card dash-rank">
    <h2 class="dash-card__title">Top-Korrespondenten</h2>
    <div v-if="topCorrespondents.length" ref="rankListEl" v-list-reveal="{ selector: '.dash-rank__row' }" class="dash-rank__list">
      <button v-for="(c, i) in visibleTopCorrespondents" :key="c.name" type="button" class="dash-rank__row dash-rank__link" :aria-label="`Korrespondent ${correspondentDisplayName(c)} öffnen`" @click="actions.openCorrespondent(c)">
        <div class="dash-rank__meta">
          <span class="dash-rank__name" :title="c.name">{{ correspondentDisplayName(c) }}</span>
          <span class="dash-rank__count">{{ formatInt(c.count) }}</span>
        </div>
        <div class="dash-rank__track">
          <span
            class="dash-rank__fill"
            :style="{ width: `${rankPct(c.count)}%`, background: rampColor(i, topCorrespondents.length) }"
          />
        </div>
      </button>
    </div>
    <PmInlineEmptyState v-else class="dash-card__empty" icon="mdi-account-group-outline">Noch keine Korrespondenten zugeordnet.</PmInlineEmptyState>
  </article>
</template>

<script setup>
import PmInlineEmptyState from '../PmInlineEmptyState.vue';
import { vListReveal } from '../../directives/listReveal.js';
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue';
import { storeToRefs } from 'pinia';
import { useDashboardStore } from '../../stores/dashboard.js';
import { correspondentDisplayName } from '../../utils/correspondentHierarchy.js';
import { formatInt, rampColor, useDashboardActions } from './dashboardShared.js';
import './dashboard.css';

const actions = useDashboardActions();
const dashboardStore = useDashboardStore();
const { overview } = storeToRefs(dashboardStore);

const rankListEl = ref(null);
const visibleRankCount = ref(6);
let rankResizeObserver = null;

const topCorrespondents = computed(() => overview.value.top_correspondents || []);
const maxRankCount = computed(() =>
  Math.max(1, ...topCorrespondents.value.map((c) => Number(c.count || 0)))
);
const rankPct = (count) => Math.max(4, Math.round((Number(count || 0) / maxRankCount.value) * 100));
const visibleTopCorrespondents = computed(() =>
  topCorrespondents.value.slice(0, Math.max(1, visibleRankCount.value))
);

function updateVisibleRankCount() {
  const el = rankListEl.value;
  const total = topCorrespondents.value.length;
  if (!el || !total) {
    visibleRankCount.value = 6;
    return;
  }

  const styles = window.getComputedStyle(el);
  const gap = Number.parseFloat(styles.rowGap || styles.gap || '0') || 0;
  const row = el.querySelector('.dash-rank__row');
  const rowHeight = row?.getBoundingClientRect().height || 34;
  const capacity = Math.floor((el.clientHeight + gap) / (rowHeight + gap));
  visibleRankCount.value = Math.max(1, Math.min(total, capacity || 1));
}

function observeRankList(el, oldEl) {
  if (oldEl && rankResizeObserver) rankResizeObserver.unobserve(oldEl);
  if (!el || typeof ResizeObserver === 'undefined') return;
  rankResizeObserver ??= new ResizeObserver(() => updateVisibleRankCount());
  rankResizeObserver.observe(el);
  nextTick(updateVisibleRankCount);
}

watch(rankListEl, observeRankList, { flush: 'post' });
watch(() => topCorrespondents.value.length, () => nextTick(updateVisibleRankCount), { flush: 'post' });

onBeforeUnmount(() => {
  rankResizeObserver?.disconnect();
});
</script>

<style scoped>
.dash-rank__link { width: 100%; padding: 4px; border: 0; border-radius: 6px; background: transparent; color: inherit; font: inherit; text-align: start; cursor: pointer; }
.dash-rank__link:hover { background: rgba(var(--v-theme-primary), .06); }
.dash-rank__link:focus-visible { outline: 2px solid rgb(var(--v-theme-primary)); outline-offset: 2px; }
</style>
