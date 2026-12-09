<template>
  <v-menu ref="popover" v-model="open" :disabled="disabled" :close-on-content-click="false"
    :open-on-hover="false" :open-on-focus="false" location="top end" :offset="8"
    :max-width="380" :viewport-margin="12" transition="fade-transition"
    @after-enter="focusMenu">
    <template #activator="{ props: activator }">
      <v-btn v-bind="activator" class="isd-preparation-trigger" size="small" variant="text"
        :disabled="disabled" :aria-busy="analysisBusy" :aria-description="analysisBusy ? analysisDescription : analysisStatus"
        aria-haspopup="dialog">
        <span>Vorbereiten</span>
        <v-icon size="16" aria-hidden="true">{{ open ? 'mdi-chevron-up' : 'mdi-chevron-down' }}</v-icon>
      </v-btn>
    </template>
    <section ref="menu" class="isd-preparation-card pm-drawer-popover" role="dialog" :aria-labelledby="titleId"
      @keydown.enter.stop @keydown.esc.stop.prevent="close">
      <header class="isd-preparation-header pm-drawer-popover__header">
        <h3 :id="titleId" class="pm-drawer-popover__title">Vorbereiten</h3>
        <button ref="closeButton" type="button" class="pm-drawer-popover__close" aria-label="Vorbereiten schließen" @click="close">
          <v-icon size="19" aria-hidden="true">mdi-close</v-icon>
        </button>
      </header>
      <div class="isd-preparation-body pm-drawer-popover__body">
        <button type="button" class="isd-preparation-analysis" :disabled="analysisBusy || disabled"
          :aria-busy="Boolean(analysisProgressLabel)" :aria-description="analysisDescription" @click="runAnalysis">
          <v-progress-circular v-if="analysisProgressLabel" indeterminate size="18" width="2" aria-hidden="true" />
          <v-icon v-else size="18" aria-hidden="true">mdi-creation</v-icon>
          <span>{{ analysisProgressLabel || analysisLabel }}</span>
        </button>
        <p class="isd-preparation-analysis-status" role="status">{{ analysisStatus }}</p>
        <section class="isd-preparation-fields">
          <div class="isd-preparation-fields-heading">
            <h4>Pflichtangaben</h4>
            <span v-if="openFieldCount">{{ openFieldCount }} offen</span>
          </div>
          <p v-if="!openFieldCount" class="isd-preparation-complete">
            <v-icon size="16" aria-hidden="true">mdi-check-circle-outline</v-icon>
            Alle Pflichtangaben sind vorhanden.
          </p>
          <div v-for="item in blockers" :key="item.id" class="isd-preparation-document">
            <p v-if="blockers.length > 1">{{ item.title || 'Dokument ohne Namen' }}</p>
            <button v-for="field in item.fields" :key="field.key" type="button" @click="goToField(item.id, field.key)">
              <span>{{ field.label }}{{ field.invalid ? ' korrigieren' : ' ergänzen' }}</span>
              <v-icon size="16" aria-hidden="true">mdi-arrow-right</v-icon>
            </button>
          </div>
        </section>
      </div>
    </section>
  </v-menu>
</template>
<script setup>
import { computed, nextTick, ref, useId } from 'vue';
const props = defineProps({
  blockers: { type: Array, required: true },
  analysisLabel: { type: String, required: true },
  analysisDescription: String,
  analysisProgressLabel: String,
  analysisStatus: String,
  analysisBusy: Boolean,
  disabled: Boolean,
});
const emit = defineEmits(['navigate', 'analyze']);
const open = ref(false);
const popover = ref(null);
const menu = ref(null);
const closeButton = ref(null);
const titleId = `import-preparation-${useId()}`;
const openFieldCount = computed(() => props.blockers.reduce((count, item) => count + item.fields.length, 0));

function focusMenu() {
  if (!open.value || !menu.value || menu.value.contains(document.activeElement)) return;
  const firstAction = menu.value.querySelector('.isd-preparation-body button:not(:disabled)');
  (firstAction || closeButton.value)?.focus({ preventScroll: true });
}

function close() {
  open.value = false;
  void nextTick(() => popover.value?.activatorEl?.focus({ preventScroll: true }));
}

function goToField(id, field) {
  open.value = false;
  emit('navigate', { id, field });
}

function runAnalysis() {
  if (props.analysisBusy || props.disabled) return;
  close();
  emit('analyze');
}
</script>
<style scoped>
.isd-preparation-trigger.v-btn { flex: 0 1 auto; min-width: 0; min-height: 36px; height: auto; padding: 6px 8px; text-transform: none; letter-spacing: normal; }
.isd-preparation-trigger :deep(.v-btn__content) { min-width: 0; gap: 4px; white-space: normal; text-align: left; }
.isd-preparation-trigger .v-icon { flex-shrink: 0; }
.isd-preparation-trigger[aria-expanded="true"] { color: var(--pm-accent); }
.isd-preparation-card {
  --pm-drawer-popover-opacity: 96%;
  max-height: min(460px, calc(100dvh - 32px));
  font-size: 13px;
}
.isd-preparation-header { align-items: center; }
.isd-preparation-body { overscroll-behavior: contain; }
.isd-preparation-analysis {
  display: flex;
  align-items: center;
  width: 100%;
  min-height: 44px;
  gap: 10px;
  padding: 10px 12px;
  border-inline-start: 3px solid var(--pm-accent);
  border-start-end-radius: 12px;
  border-end-end-radius: 12px;
  background: color-mix(in srgb, var(--pm-accent) 7%, transparent);
  color: var(--pm-accent);
  font-weight: 650;
  text-align: start;
}
.isd-preparation-analysis:hover:not(:disabled) { background: color-mix(in srgb, var(--pm-accent) 13%, transparent); }
.isd-preparation-analysis:disabled { cursor: default; }
.isd-preparation-analysis:disabled:not([aria-busy="true"]) { opacity: .65; }
.isd-preparation-analysis .v-progress-circular { flex-shrink: 0; }
.isd-preparation-analysis-status { margin: 0; padding-inline: 13px; color: var(--pm-muted); }
.isd-preparation-analysis-status:not(:empty) { margin-top: 8px; }
.isd-preparation-fields {
  margin-top: 16px;
  padding: 12px 14px;
  border: 1px solid var(--pm-divider);
  border-radius: 12px;
}
.isd-preparation-fields-heading {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}
.isd-preparation-fields-heading h4 { margin: 0; font-size: inherit; font-weight: 650; }
.isd-preparation-fields-heading span { color: var(--pm-muted); font-size: 12px; font-variant-numeric: tabular-nums; white-space: nowrap; }
.isd-preparation-complete { display: flex; align-items: center; gap: 8px; margin: 8px 0 0; color: var(--pm-muted); }
.isd-preparation-complete .v-icon { color: var(--pm-success); }
.isd-preparation-document { margin-top: 6px; }
.isd-preparation-document + .isd-preparation-document { border-top: 1px solid var(--pm-divider); padding-top: 8px; }
.isd-preparation-document p { margin: 2px 0 4px; font-size: 12px; font-weight: 600; color: var(--pm-muted); overflow-wrap: anywhere; }
.isd-preparation-document button {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  min-height: 36px;
  gap: 8px;
  padding: 6px 8px;
  border-radius: 8px;
  text-align: start;
}
.isd-preparation-document button .v-icon { color: var(--pm-muted); }
.isd-preparation-document button:hover { background: color-mix(in srgb, var(--pm-accent) 7%, transparent); }
.isd-preparation-document button:hover .v-icon { color: var(--pm-accent); }
.isd-preparation-body .v-icon { flex-shrink: 0; }
.isd-preparation-body button:focus-visible { outline: 2px solid var(--pm-accent); outline-offset: -2px; }
@media (any-pointer: coarse) {
  .isd-preparation-trigger.v-btn, .isd-preparation-document button { min-height: 44px; min-width: 44px; }
  .isd-preparation-header .pm-drawer-popover__close { flex-basis: 44px; width: 44px; height: 44px; }
}
</style>
