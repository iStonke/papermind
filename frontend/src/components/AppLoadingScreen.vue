<template>
  <main class="app-loading papermind-app" :class="[`v-theme--${mode}`, { 'pm-no-animations': !animate }]" :aria-busy="!timedOut">
    <div class="app-loading__content" :style="{ animationDelay: `${APPEAR_DELAY - shownFor}ms` }">
      <div class="app-loading__figure"><LoginFigure :mood="timedOut ? 'puzzled' : 'reading'" :progress=".6" /></div>
      <h1><span class="app-loading__name">Paper<span class="app-loading__accent">Mind</span></span></h1>
      <div role="status" aria-live="polite">
        <p v-if="!timedOut">Dein Arbeitsbereich wird vorbereitet …</p>
        <p v-else>Das Laden dauert länger als erwartet.</p>
      </div>
      <button v-if="timedOut" type="button" @click="reload">Erneut laden</button>
    </div>
  </main>
</template>

<script setup>
import { onBeforeUnmount } from 'vue';

import LoginFigure from './LoginFigure.vue';
import { readBootTheme } from '../utils/bootTheme.js';
import { APPEAR_DELAY, loadingScreenHidden, loadingScreenShown } from '../utils/loadingScreen.js';

defineProps({ timedOut: { type: Boolean, default: false } });
const mode = readBootTheme();
let animate = true;
try { animate = localStorage.getItem('pm.animationsEnabled') !== '0'; } catch { /* Storage optional. */ }
// Beim Start lösen sich zwei Instanzen ab (AppRoot, dann DocumentsView). Die
// zweite setzt die Einblendung fort, statt sie zu wiederholen.
const shownFor = loadingScreenShown();
onBeforeUnmount(loadingScreenHidden);
function reload() { window.location.reload(); }
</script>

<style scoped>
/* Gleiche Maße wie in der Anmeldung (LoginView.vue): dieselbe Figur, derselbe Name. */
.app-loading {
  min-height: 100dvh;
  box-sizing: border-box;
  display: flex;
  padding: 24px;
  background: var(--pm-app-surface);
  color: var(--pm-text);
}
.app-loading__content {
  width: 100%;
  max-width: 340px;
  margin: auto;
  text-align: center;
  animation: app-loading-appear .3s ease backwards;
}
.app-loading__figure { width: 120px; height: 150px; margin: 0 auto 14px; }
.app-loading h1 { margin: 0; font-size: 30px; line-height: 36px; font-weight: 660; letter-spacing: -.025em; }
.app-loading__name { display: inline-block; line-height: 1; }
.app-loading__accent { color: var(--pm-accent); }
.app-loading p { margin: 4px 0 0; font-size: 16px; line-height: 24px; color: var(--pm-muted); }
.app-loading button {
  min-height: 44px;
  margin-top: 20px;
  padding: 0 20px;
  border: 0;
  border-radius: 8px;
  background: var(--pm-accent);
  color: var(--pm-accent-contrast);
  font: inherit;
  font-weight: 600;
  cursor: pointer;
}
.app-loading button:focus-visible { outline: 2px solid var(--pm-accent); outline-offset: 3px; }
@keyframes app-loading-appear { from { opacity: 0; } }
.pm-no-animations .app-loading__content { animation: none; }
@media (prefers-reduced-motion: reduce) { .app-loading__content { animation: none; } }
</style>
