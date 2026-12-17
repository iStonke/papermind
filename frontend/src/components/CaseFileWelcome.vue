<template>
  <section class="welcome" aria-labelledby="welcome-title">
    <header>
      <div class="intro">
        <h1 id="welcome-title">Dein erstes Dossier</h1>
        <p>Bring Dokumente, Notizen und Beteiligte zu einem Thema zusammen. In der Chronologie siehst du, was wann passiert ist.</p>
        <v-btn color="primary" variant="flat" rounded="lg" prepend-icon="mdi-plus" aria-haspopup="dialog" @click="emit('create', $event.currentTarget)">
          Dossier anlegen
        </v-btn>
      </div>
      <v-icon class="watermark" aria-hidden="true">mdi-folder-clock-outline</v-icon>
    </header>
    <template v-if="topics.length">
      <h2>Mit einem Thema starten</h2>
      <div class="topics">
        <button v-for="{ category, examples } in topics" :key="category.value" type="button"
          :style="{ '--accent': category.color }" aria-haspopup="dialog" @click="emit('create', $event.currentTarget, category)">
          <span class="symbol"><v-icon :icon="category.icon" size="31" /></span>
          <strong>{{ category.title }}</strong>
          <small>{{ examples }}</small>
          <v-icon class="arrow" size="18">mdi-arrow-top-right</v-icon>
        </button>
      </div>
    </template>
  </section>
</template>

<script setup>
import { computed } from 'vue';

const props = defineProps({ categories: { type: Array, required: true } });
const emit = defineEmits(['create']);
const examples = {
  home: 'Mietvertrag, Übergabe und Nebenkosten',
  vehicle: 'Kauf, Inspektionen und Reparaturen',
  health: 'Arztbesuche, Befunde und Rechnungen',
  travel: 'Buchungen, Tickets und Reisepläne',
};
const topics = computed(() => Object.entries(examples).map(([key, text]) => ({
  category: props.categories.find(item => item.value === key),
  examples: text,
})).filter(item => item.category));
</script>

<style scoped>
.welcome {
  --primary: rgb(var(--v-theme-primary));
  max-width: 1120px;
  margin: clamp(4px, 4cqw, 56px) auto;
}
header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 36px;
  padding: clamp(24px, 5cqw, 62px);
  border-radius: 24px;
  background: radial-gradient(ellipse at 86% 100%, rgba(var(--v-theme-primary), .17), transparent 55%),
    linear-gradient(115deg, rgba(var(--v-theme-primary), .09), rgba(var(--v-theme-primary), .025));
}
.intro { max-width: 470px; }
h1 { font-size: clamp(1.6rem, 3.4cqw, 2.45rem); line-height: 1.15; letter-spacing: -.04em; }
p { color: var(--muted); line-height: 1.6; margin: 14px 0 24px; }
.v-btn { text-transform: none; letter-spacing: normal; font-weight: 600; }
.watermark {
  flex: none;
  margin-right: 5%;
  color: var(--primary);
  font-size: clamp(140px, 20cqw, 212px);
  opacity: .13;
  pointer-events: none;
}
h2 { margin: clamp(26px,4cqw,46px) 0 16px; font-size: 1.15rem; letter-spacing: -.02em; }
.topics { display: grid; grid-template-columns: repeat(4,minmax(0,1fr)); gap: clamp(10px,1.5cqw,20px); }
button:not(.v-btn) {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  text-align: left;
  padding: clamp(16px,2cqw,26px);
  border: 1px solid var(--line);
  border-radius: 18px;
  background: linear-gradient(145deg,color-mix(in srgb,var(--accent) 10%,transparent),transparent);
}
.symbol {
  display: grid;
  place-items: center;
  width: 54px;
  height: 54px;
  border-radius: 16px;
  background: rgb(var(--v-theme-surface));
  color: color-mix(in srgb,var(--accent) 80%,rgb(var(--v-theme-on-surface)));
  box-shadow: 0 4px 14px #16213710;
  margin-bottom: 20px;
}
.arrow { position: absolute; top: 20px; right: 18px; color: var(--muted); }
small { color: var(--muted); margin-top: 5px; line-height: 1.5; }
.topics button:is(:hover,:focus-visible) { border-color: var(--accent); }
@media (prefers-reduced-motion: no-preference) {
  .symbol { transition: transform 180ms ease; }
  .topics button:is(:hover,:focus-visible) .symbol { transform: translateY(-3px) rotate(-5deg); }
}
@container (max-width: 850px) {
  .topics { grid-template-columns: repeat(2,minmax(0,1fr)); }
}
@container (max-width: 650px) {
  .watermark { display: none; }
  header { border-radius: 18px; }
}
@container (max-width: 420px) {
  .topics { grid-template-columns: 1fr; }
  .topics button:not(.v-btn) { display: grid; grid-template-columns: auto 1fr; column-gap: 14px; }
  .symbol { grid-row: span 2; margin: 0; align-self: center; }
  .arrow { display: none; }
}
</style>
