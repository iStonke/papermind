<template>
  <svg class="figure" :class="[`is-${mood}`, { 'figure--small': small }]" viewBox="-4 0 120 150" aria-hidden="true">
    <path class="figure__sheet" d="M18 6h58l28 28v98a10 10 0 0 1-10 10H18a10 10 0 0 1-10-10V16A10 10 0 0 1 18 6z" />
    <path class="figure__fold" d="M76 6v20a8 8 0 0 0 8 8h20z" />
    <template v-for="eye in EYES" :key="eye.name">
      <g class="figure__look" :class="`figure__look--${eye.name}`" :style="{ transform: `translate(${lookX}px, ${lookY}px)` }">
        <g class="figure__read">
          <g class="figure__lid">
            <ellipse class="figure__pupil" :cx="eye.x" cy="74" :rx="small ? 7.5 : 5" :ry="small ? 10 : 7" />
          </g>
        </g>
      </g>
      <path class="figure__line figure__shut" :class="`figure__shut--${eye.name}`" :d="`M${eye.x - 8} 75q8 7 16 0`" />
      <path class="figure__line figure__glad" :d="`M${eye.x - 8} 78q8 -9 16 0`" />
    </template>
    <path class="figure__mouth figure__mouth--track" d="M28 107h56" />
    <path
      class="figure__mouth figure__mouth--text"
      d="M28 107h56"
      :style="{ strokeDashoffset: 57 - 57 * Math.min(progress, 1), opacity: progress ? null : 0 }"
    />
    <path class="figure__mouth figure__mouth--smile" d="M36 102q20 17 40 0" />
    <path class="figure__line figure__mouth--puzzled" d="M45 110q10 -5 22 -3" />
  </svg>
</template>

<script setup>
const EYES = [{ name: 'left', x: 39 }, { name: 'right', x: 73 }];

defineProps({
  /** open · closed · peeking · reading · puzzled · pleased · happy */
  mood: { type: String, default: 'open' },
  lookX: { type: Number, default: 0 },
  lookY: { type: Number, default: 0 },
  /** 0–1: wie weit die Zeile auf dem Blatt geschrieben ist. */
  progress: { type: Number, default: 0 },
  /** Als Logo (~30 px): kräftigere Züge und ohne Bewegung. */
  small: { type: Boolean, default: false },
});
</script>

<style scoped>
.figure {
  --glide: cubic-bezier(.22, 1, .36, 1);
  display: block;
  width: 100%;
  height: 100%;
  overflow: visible;
  animation: figure-breathe 5.5s ease-in-out infinite;
}
.figure__sheet, .figure__fold {
  stroke: var(--pm-figure-ink);
  stroke-width: 3.5;
  stroke-linejoin: round;
}
.figure__sheet { fill: var(--pm-figure-paper); }
.figure__fold { fill: var(--pm-figure-fold); }
.figure__pupil {
  fill: var(--pm-figure-ink);
  transform-box: fill-box;
  transform-origin: center;
  animation: figure-blink 6.5s ease-in-out infinite;
}
.figure__line, .figure__mouth { fill: none; stroke-linecap: round; }
.figure__line { stroke: var(--pm-figure-ink); stroke-width: 3.5; }
.figure__mouth { stroke: var(--pm-figure-text); stroke-width: 5; }
.figure__mouth--track { stroke: var(--pm-figure-rule); }
.figure__mouth--text { stroke-dasharray: 57 80; }

.figure__look, .figure__lid, .figure__line, .figure__mouth {
  transition: transform .5s var(--glide), opacity .22s ease, stroke-dashoffset .5s var(--glide);
}
.figure__lid { transform-box: fill-box; transform-origin: center; }

/* Ruhezustand: offene Augen, gerade Zeile. */
.figure__shut, .figure__glad, .figure__mouth--smile, .figure__mouth--puzzled { opacity: 0; }

/* Augen zu – beim Linsen nur das linke. */
.is-closed .figure__look, .is-happy .figure__look, .is-peeking .figure__look--left { opacity: 0; }
.is-closed .figure__lid, .is-happy .figure__lid, .is-peeking .figure__look--left .figure__lid { transform: scaleY(.12); }
.is-closed .figure__shut, .is-peeking .figure__shut--left, .is-happy .figure__glad { opacity: 1; }

.is-reading .figure__read { animation: figure-read 1.5s ease-in-out infinite; }

/* Mund. !important: Die Zeile blendet sich über einen Inline-Stil aus. */
.is-happy .figure__mouth--smile, .is-pleased .figure__mouth--smile, .is-puzzled .figure__mouth--puzzled { opacity: 1; }
.is-happy .figure__mouth--track, .is-pleased .figure__mouth--track, .is-puzzled .figure__mouth--track,
.is-happy .figure__mouth--text, .is-pleased .figure__mouth--text, .is-puzzled .figure__mouth--text { opacity: 0 !important; }

/* Als Logo klein: feine Linien wären dort unter einem Pixel breit. */
.figure--small, .figure--small * { animation: none; }
.figure--small .figure__sheet, .figure--small .figure__fold { stroke-width: 5; }
.figure--small .figure__mouth { stroke-width: 8; }

@keyframes figure-breathe { 50% { transform: translateY(-4px); } }
@keyframes figure-blink { 0%, 95%, 100% { transform: scaleY(1); } 97.5% { transform: scaleY(.1); } }
@keyframes figure-read { 0%, 100% { transform: translateX(-6px); } 45%, 55% { transform: translateX(6px); } }

.pm-no-animations .figure, .pm-no-animations .figure * { animation: none; transition: none; }
@media (prefers-reduced-motion: reduce) {
  .figure, .figure * { animation: none !important; transition: none !important; }
}
</style>
