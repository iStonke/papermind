<template>
  <div class="showcase" :class="{ 'showcase--compact': compact }">
    <button class="feature" @click="$emit('open', first)">
      <span class="desk"><CaseFilePaper :id="first.document_id" /></span>
      <span class="copy">
        <span class="type"><v-icon size="16">mdi-file-document-outline</v-icon>{{ first.document_type || 'PDF' }}</span>
        <strong>{{ formatFilename(first.title) }}</strong>
        <span v-if="showSender && first.sender" class="sender">{{ first.sender }}</span>
        <time>{{ dateLabel(first.document_date) }}</time>
        <span class="open">PDF öffnen <v-icon size="16">mdi-arrow-top-right</v-icon></span>
      </span>
    </button>
    <div v-if="documents.length > 1" class="more">
      <button v-for="doc in documents.slice(1)" :key="doc.id" @click="$emit('open', doc)">
        <CaseFilePaper :id="doc.document_id" />
        <span>{{ formatFilename(doc.title) }}<time>{{ dateLabel(doc.document_date) }}</time></span>
      </button>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue';
import { dateLabel } from '../utils/caseFiles.js';
import CaseFilePaper from './CaseFilePaper.vue';
import { useDocumentTitles } from '../composables/useDocumentTitles.js';
const { formatFilename } = useDocumentTitles();
const props = defineProps({
  documents: { type: Array, required: true },
  showSender: Boolean,
  compact: Boolean,
});
defineEmits(['open']);
const first = computed(() => props.documents[0]);
</script>

<style scoped>
.showcase { container-type: inline-size; min-width: 0; }
button { text-align: left; overflow-wrap: anywhere; border-radius: 16px; }
.feature {
  display: grid; width: 100%; grid-template-columns: 39% minmax(0,1fr);
  border: 1px solid var(--line); overflow: hidden; background: rgb(var(--v-theme-surface));
  box-shadow: 0 5px 18px #172a3707;
}
.desk {
  display: grid; place-items: center; padding: 26px 0;
  background: radial-gradient(circle, color-mix(in srgb,var(--accent) 15%,transparent) .8px, transparent 1px) 0 0/12px 12px,
    linear-gradient(145deg,var(--wash),transparent), var(--wash);
}
.desk .paper {
  width: clamp(100px,23cqw,172px); transform: rotate(-3deg);
  box-shadow: 0 1px 3px #16213724, 0 12px 22px -6px #16213738;
}
.copy { display: flex; flex-direction: column; align-items: flex-start; justify-content: center; padding: clamp(18px,4cqw,36px); }
.type, .open { display: inline-flex; gap: 7px; align-items: center; color: var(--ink); font-weight: 650; font-size: .82rem; }
strong { font-size: clamp(1.05rem,3.2cqw,1.42rem); letter-spacing: -.025em; line-height: 1.28; margin: 12px 0; }
.sender { font-size: .91rem; }
time { display: block; color: var(--muted); font-size: .81rem; font-weight: 400; margin-top: 4px; }
.open { margin-top: 24px; }
.more { display: grid; grid-template-columns: repeat(auto-fit,minmax(min(240px,100%),1fr)); gap: 8px; margin-top: 12px; }
.more button { display: flex; align-items: center; gap: 16px; padding: 12px; font-size: .88rem; font-weight: 550; }
.more button:hover { background: var(--wash); }
.feature:is(:hover,:focus-visible) { border-color: var(--accent); }
@media (prefers-reduced-motion: no-preference) {
  .desk .paper { transition: transform 210ms ease; }
  .feature:is(:hover,:focus-visible) .paper { transform: translateY(-4px); }
}
@container (max-width: 420px) {
  .feature { grid-template-columns: minmax(0,1fr); }
  .desk { padding: 16px; }
  .open { margin-top: 12px; }
}
.showcase--compact { max-width: 560px; }
.showcase--compact button { border-radius: 12px; }
.showcase--compact .feature { grid-template-columns: clamp(68px, 23cqw, 108px) minmax(0, 1fr); }
.showcase--compact .desk { padding: 12px 0; }
.showcase--compact .desk .paper { width: clamp(44px, 13cqw, 62px); }
.showcase--compact .copy { padding: 10px clamp(10px, 3cqw, 16px); }
.showcase--compact strong { font-size: .95rem; margin: 4px 0 0; }
.showcase--compact .open { margin-top: 6px; }
.showcase--compact .more { margin-top: 8px; }
.showcase--compact .more button { gap: 10px; padding: 8px; }
.showcase--compact .more .paper { width: 32px; }
</style>
