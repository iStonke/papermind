<template>
  <svg class="figure" :class="[`is-${mood}`, { 'figure--still': small || shape }]" :viewBox="viewBox" aria-hidden="true">
    <defs>
      <linearGradient :id="`${id}-paper`" x1="0" y1="0" x2=".55" y2="1">
        <stop class="figure__paper-top" offset="0" /><stop class="figure__paper" offset=".52" /><stop class="figure__paper-low" offset="1" />
      </linearGradient>
      <linearGradient :id="`${id}-fold`" x1="0" y1="1" x2=".8" y2=".1">
        <stop class="figure__paper-top" offset="0" /><stop class="figure__fold-mid" offset=".45" /><stop class="figure__fold-edge" offset="1" />
      </linearGradient>
      <clipPath :id="`${id}-sheet`"><path :d="path.sheet" /></clipPath>
      <template v-if="s.detail > 0">
        <radialGradient :id="`${id}-ground`">
          <stop class="figure__ground" offset="0" /><stop class="figure__ground" offset="1" stop-opacity="0" />
        </radialGradient>
        <filter :id="`${id}-soft`" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="6" /></filter>
      </template>
    </defs>
    <g :transform="`translate(${s.x} ${s.y})`">
      <ellipse
        v-if="s.detail > 0" :cx="path.middle" :cy="s.h + s.w * .075" :rx="s.w * .46" :ry="s.w * .065"
        :fill="`url(#${id}-ground)`" :opacity="s.detail"
      />
      <path :d="path.sheet" :fill="`url(#${id}-paper)`" />
      <g :clip-path="`url(#${id}-sheet)`">
        <!-- Zeichnung in den Maßen des Entwurfs, auf das Blatt gestreckt. -->
        <g v-if="s.detail > 0" class="figure__detail" :opacity="s.detail" :transform="`scale(${s.w / 198.5} ${s.h / 266.5}) translate(-20.75 -16.75)`">
          <path class="figure__glow" d="M206 60V244q0 26 -28 26H40" stroke-width="22" :filter="`url(#${id}-soft)`" />
          <path class="figure__shade" d="M150 26l8 62q2 8 10 9l58 6z" :filter="`url(#${id}-soft)`" />
          <path class="figure__shine" d="M35 252V50q0 -19 19 -19H148" stroke-width="7" />
          <path class="figure__rows" d="M62 62h58M62 84h34" stroke-width="7" />
        </g>
        <path :d="`${path.fold}z`" :fill="`url(#${id}-fold)`" />
        <path class="figure__edge" :d="path.fold" :stroke-width="s.foldLine" />
        <!-- Doppelt breit und am Blatt beschnitten: Die Kontur liegt ganz innen. -->
        <path class="figure__edge figure__edge--sheet" :d="path.sheet" :stroke-width="s.edge * 2" :style="shape ? { strokeOpacity: s.outline } : null" />
      </g>
      <template v-for="eye in eyes" :key="eye.name">
        <g class="figure__look" :class="`figure__look--${eye.name}`" :style="{ transform: `translate(${lookX * s.unit}px, ${lookY * s.unit}px)` }">
          <g class="figure__read">
            <g class="figure__lid">
              <g class="figure__blink">
                <ellipse class="figure__pupil" :cx="eye.x" :cy="s.ey" :rx="s.rx" :ry="s.ry" />
                <circle class="figure__light" :cx="eye.x + s.hx" :cy="s.ey + s.hy" :r="s.hr" />
                <circle v-if="s.detail > 0" class="figure__glint" :cx="eye.x + s.gx" :cy="s.ey + s.gy" :r="s.gr" :opacity="s.detail" />
              </g>
            </g>
          </g>
        </g>
        <path class="figure__line figure__shut" :class="`figure__shut--${eye.name}`" :d="arc(eye.x, s.ey, 7.8)" :stroke-width="s.line" />
        <path class="figure__line figure__glad" :d="arc(eye.x, s.ey + 3.6 * s.unit, -10.9)" :stroke-width="s.line" />
        <path class="figure__line figure__brow" :d="brow(eye)" :stroke-width="s.line * .75" />
      </template>
      <path class="figure__mouth figure__mouth--track" :d="path.mouth" :stroke-width="s.mw" />
      <path
        class="figure__mouth figure__mouth--text" :d="path.mouth" :stroke-width="s.mw" pathLength="100"
        :style="{ strokeDashoffset: progress > 0 ? 100 - 100 * Math.min(progress, 1) : 0 }"
      />
      <path class="figure__mouth figure__mouth--smile" :d="smile" :stroke-width="s.mw" />
      <g class="figure__laugh" :transform="`translate(${path.middle} ${s.my}) scale(${s.unit * .52})`">
        <path class="figure__laugh-mouth" d="M-28 -4H28C26 28 -26 28 -28 -4z" />
        <path class="figure__laugh-tongue" d="M-14 16C-8 7 8 7 14 16C8 22 -8 22 -14 16z" />
      </g>
      <path class="figure__mouth figure__mouth--puzzled" :d="`M${path.middle - 10.4 * s.unit} ${s.my + 4 * s.unit}q${10.4 * s.unit} ${-6.2 * s.unit} ${21.8 * s.unit} ${-2 * s.unit}`" :stroke-width="s.mw" />
    </g>
  </svg>
</template>

<script>
let count = 0;
</script>

<script setup>
import { computed } from 'vue';

import { drawShape, FIGURE_LARGE, FIGURE_SMALL } from '../utils/figureShape.js';

const props = defineProps({
  /** open · closed · peeking · reading · puzzled · pleased · happy */
  mood: { type: String, default: 'open' },
  lookX: { type: Number, default: 0 },
  lookY: { type: Number, default: 0 },
  /** 0–1: wie weit der Mund beim Tippen geschrieben ist; ohne Eingabe lächelt er ganz. */
  progress: { type: Number, default: 0 },
  /** Als Logo in der Seitenleiste: kürzeres Blatt, ohne Bewegung. */
  small: { type: Boolean, default: false },
  /** Zwischenstand während des Übergangs, in Bildschirmpunkten. */
  shape: { type: Object, default: null },
});

count += 1;
const id = `figure-${count}`;
const s = computed(() => props.shape || (props.small ? FIGURE_SMALL : FIGURE_LARGE));
const path = computed(() => drawShape(s.value));
const viewBox = computed(() => (props.shape ? null : props.small ? '0 0 28 28' : '0 0 120 150'));
const eyes = computed(() => [
  { name: 'left', x: path.value.middle - s.value.ex },
  { name: 'right', x: path.value.middle + s.value.ex },
]);
const smile = computed(() => {
  const { my, mh, mc } = s.value;
  return `M${path.value.middle - mh * 0.75} ${my - mc * 0.2}q${mh * 0.75} ${mc * 1.6} ${mh * 1.5} 0`;
});

function arc(x, y, depth) {
  const u = s.value.unit;
  return `M${x - 8.8 * u} ${y}q${8.8 * u} ${depth * u} ${17.6 * u} 0`;
}
function brow({ name, x }) {
  const { unit: u, ey } = s.value;
  const [lift, bend, end] = name === 'left' ? [14.6, -1.6, 0.5] : [19.2, -4.2, -0.5];
  return `M${x - 7.3 * u} ${ey - lift * u}q${7.3 * u} ${bend * u} ${14 * u} ${end * u}`;
}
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
.figure__paper-top { stop-color: var(--pm-figure-paper-top); }
.figure__paper { stop-color: var(--pm-figure-paper); }
.figure__paper-low { stop-color: var(--pm-figure-paper-low); }
.figure__fold-mid { stop-color: var(--pm-figure-fold); }
.figure__fold-edge { stop-color: var(--pm-figure-fold-edge); }
.figure__ground { stop-color: var(--pm-figure-shadow); }

.figure__detail path { fill: none; stroke-linecap: round; }
.figure__glow { stroke: var(--pm-figure-glow); stroke-opacity: .55; }
.figure__detail .figure__shade { fill: var(--pm-figure-ink); opacity: .24; }
.figure__shine { stroke: var(--pm-figure-paper-top); }
.figure__rows { stroke: var(--pm-figure-rule); }

.figure__edge { fill: none; stroke: var(--pm-figure-ink); stroke-linejoin: round; }
/* Auf der dunklen Seitenleiste kommt das Blatt ohne Kontur aus. */
.figure__edge--sheet { stroke-opacity: var(--pm-figure-outline, 1); }
.figure__pupil { fill: var(--pm-figure-ink); }
.figure__light { fill: #fff; }
.figure__glint, .figure__laugh-tongue { fill: #7fd3d8; }
.figure__blink {
  transform-box: fill-box;
  transform-origin: center;
  animation: figure-blink 6.5s ease-in-out infinite;
}
.figure__line, .figure__mouth { fill: none; stroke-linecap: round; }
.figure__line { stroke: var(--pm-figure-ink); }
.figure__mouth { stroke: var(--pm-figure-text); }
.figure__mouth--track { stroke: var(--pm-figure-rule); }
.figure__mouth--text { stroke-dasharray: 100 300; }
.figure__laugh-mouth { fill: var(--pm-figure-text); stroke: var(--pm-figure-text); stroke-width: 7; stroke-linejoin: round; }

.figure__look, .figure__lid, .figure__line, .figure__mouth, .figure__laugh {
  transition: transform .5s var(--glide), opacity .22s ease, stroke-dashoffset .5s var(--glide);
}
.figure__lid { transform-box: fill-box; transform-origin: center; }

/* Ruhezustand: offene Augen, geschwungene Zeile. */
.figure__shut, .figure__glad, .figure__brow, .figure__laugh, .figure__mouth--smile, .figure__mouth--puzzled { opacity: 0; }

/* Augen zu – beim Linsen nur das linke. */
.is-closed .figure__look, .is-happy .figure__look, .is-peeking .figure__look--left { opacity: 0; }
.is-closed .figure__lid, .is-happy .figure__lid, .is-peeking .figure__look--left .figure__lid { transform: scaleY(.12); }
.is-closed .figure__shut, .is-peeking .figure__shut--left, .is-happy .figure__glad, .is-puzzled .figure__brow { opacity: 1; }

.is-reading .figure__read { animation: figure-read 1.5s ease-in-out infinite; }

.is-happy .figure__laugh, .is-pleased .figure__mouth--smile, .is-puzzled .figure__mouth--puzzled { opacity: 1; }
.is-happy .figure__mouth--track, .is-pleased .figure__mouth--track, .is-puzzled .figure__mouth--track,
.is-happy .figure__mouth--text, .is-pleased .figure__mouth--text, .is-puzzled .figure__mouth--text { opacity: 0; }

/* Als Logo ruhig; unterwegs führt der Übergang selbst die Bewegung. */
.figure--still, .figure--still * { animation: none; }
.figure--still .figure__look { transition: opacity .22s ease; }

@keyframes figure-breathe { 50% { transform: translateY(-4px); } }
@keyframes figure-blink { 0%, 95%, 100% { transform: scaleY(1); } 97.5% { transform: scaleY(.1); } }
@keyframes figure-read { 0%, 100% { transform: translateX(-6px); } 45%, 55% { transform: translateX(6px); } }

.pm-no-animations .figure, .pm-no-animations .figure * { animation: none; transition: none; }
@media (prefers-reduced-motion: reduce) {
  .figure, .figure * { animation: none !important; transition: none !important; }
}
</style>
