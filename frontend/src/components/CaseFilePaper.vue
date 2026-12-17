<template>
  <span class="paper" aria-hidden="true">
    <v-icon size="22">mdi-file-document-outline</v-icon>
    <img :key="id" :src="documentThumbnailUrl(id)" loading="lazy" decoding="async" alt="" @error="$event.target.hidden = true">
  </span>
</template>

<script setup>
import { documentThumbnailUrl } from '../api/documents.js';
defineProps({ id: { type: String, required: true } });
</script>

<style scoped>
.paper {
  position: relative; display: grid; place-items: center; flex: none;
  width: 42px; aspect-ratio: 1 / 1.414; border-radius: 4px; overflow: hidden;
  color: #64748b; background: white; box-shadow: 0 1px 3px #16213724, 0 5px 14px #16213712;
}
img { position: absolute; inset: 0; width: 100%; height: 100%; background: white; object-fit: contain; }
</style>
