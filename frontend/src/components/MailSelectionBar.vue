<template>
  <div class="mail-bar" role="region" aria-label="Auswahl">
    <template v-if="inbox && !inbox.missing">
      <p v-if="!inbox.count" class="mail-bar-hint">
        Anhänge auswählen, um sie zu übernehmen
      </p>
      <template v-else>
        <span class="mail-bar-count" role="status" aria-live="polite">
          <strong>{{ inbox.count }} ausgewählt</strong>
          <span v-if="inbox.selectionSize" :class="{ 'is-large': inbox.oversize }"
            :title="inbox.oversize ? 'Höchstens 75 MB auf einmal' : undefined">· {{ inbox.selectionSize }}</span>
        </span>
      </template>
      <span class="mail-bar-spacer" />
      <v-btn v-if="inbox.count" variant="text" :disabled="!inbox.canIgnore" @click="inbox.ignoreSelected()">
        Ignorieren
      </v-btn>
      <v-btn v-if="inbox.count" color="primary" variant="flat" append-icon="mdi-arrow-right"
        :disabled="!inbox.canTake" :title="inbox.count > 1 ? 'Alle ausgewählten Anhänge werden zu einem Dokument zusammengeführt' : undefined"
        @click="inbox.take()">
        Übernehmen
      </v-btn>
    </template>
  </div>
</template>

<script setup>
defineProps({ inbox: { type: Object, default: null } });
</script>

<style scoped>
.mail-bar { display: flex; align-items: center; gap: 10px; width: 100%; min-height: 40px; }
.mail-bar-hint { margin: 0; font-size: .84rem; color: rgba(var(--v-theme-on-surface), .62); }
.mail-bar-count { font-size: .86rem; white-space: nowrap; font-variant-numeric: tabular-nums; }
.mail-bar-count span { margin-left: 4px; color: rgba(var(--v-theme-on-surface), .62); }
.mail-bar-count .is-large { color: rgb(var(--v-theme-warning)); font-weight: 600; }
.mail-bar-spacer { flex: 1; }
@media (max-width: 600px) {
  .mail-bar { flex-wrap: wrap; }
  .mail-bar-spacer { flex-basis: 100%; height: 0; }
}
</style>
