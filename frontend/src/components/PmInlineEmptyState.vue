<template>
  <p class="pm-inline-empty-state">
    <span class="pm-inline-empty-state__badge" aria-hidden="true">
      <v-icon :icon="icon" size="16" />
    </span>
    <span><slot /></span>
  </p>
</template>

<script setup>
defineProps({
  icon: { type: String, required: true },
});
</script>

<style scoped>
.pm-inline-empty-state {
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 0;
  color: var(--pm-muted);
  font-size: 0.84rem;
  line-height: 1.45;
}
.pm-inline-empty-state__badge {
  display: grid;
  place-items: center;
  flex: 0 0 30px;
  height: 30px;
  border-radius: 9px;
  background: color-mix(in srgb, var(--pm-accent, rgb(var(--v-theme-primary))) 12%, transparent);
  color: var(--pm-accent, rgb(var(--v-theme-primary)));
}
</style>
