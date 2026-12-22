<!--
  PmEmptyState — Platzhalter für leere Bereiche im ganzen System.

  Statt eines Symbols im Kreis deutet er an, was hier stehen würde: eine
  ausblendende Geisterliste, deren mittlere Zeile das Symbol trägt, oder – wo
  erst nach einer Auswahl etwas erscheint – ein Geisterblatt, eine Geisternotiz
  oder ein Geisterprofil. Gleiche Formensprache wie die Geisterkarten
  bei leeren Notizen. Für kurze Hinweise in Karten: PmInlineEmptyState.
-->
<template>
  <div class="pm-empty-state"
    :class="[`pm-empty-state--${size}`, `pm-empty-state--${tone}`, { 'pm-empty-state--static': !animated }]">
    <div class="pm-empty-state__illustration" :class="`pm-empty-state__illustration--${shape}`" aria-hidden="true">
      <div v-if="shape === 'page'" class="pm-empty-state__page">
        <b /><b />
        <span class="pm-empty-state__tile"><v-icon class="pm-empty-state__icon" :icon="icon" size="20" /></span>
        <b /><b />
      </div>
      <div v-else-if="shape === 'note'" class="pm-empty-state__page pm-empty-state__page--note">
        <span class="pm-empty-state__tile"><v-icon class="pm-empty-state__icon" :icon="icon" size="20" /></span>
        <b /><b /><b /><b /><b />
      </div>
      <div v-else-if="shape === 'profile'" class="pm-empty-state__profile">
        <div class="pm-empty-state__profile-head">
          <span class="pm-empty-state__tile"><v-icon class="pm-empty-state__icon" :icon="icon" size="22" /></span>
          <span class="pm-empty-state__lines"><b /><b /></span>
        </div>
        <div v-for="row in 3" :key="row" class="pm-empty-state__profile-row">
          <span class="pm-empty-state__tile" />
          <b />
        </div>
      </div>
      <template v-else>
        <div v-for="row in 3" :key="row" class="pm-empty-state__row">
          <span class="pm-empty-state__tile">
            <v-icon v-if="row === 2" class="pm-empty-state__icon" :icon="icon" size="18" />
          </span>
          <span class="pm-empty-state__lines"><b /><b /></span>
        </div>
      </template>
    </div>
    <div class="pm-empty-state__body">
      <p class="pm-empty-state__title">{{ title }}</p>
      <p v-if="subtitle" class="pm-empty-state__subtitle">{{ subtitle }}</p>
      <div v-if="$slots.default" class="pm-empty-state__action">
        <slot />
      </div>
    </div>
  </div>
</template>

<script setup>
defineProps({
  icon:     { type: String, required: true },
  title:    { type: String, required: true },
  subtitle: { type: String, default: '' },
  /** 'sm' für schmale Spalten und Panels, 'md' für ganze Bereiche,
   *  'lg' für das große Blatt in weiten Arbeitsflächen. */
  size:     { type: String, default: 'md' },
  /** 'list' = Geisterzeilen, 'page' = Geisterblatt (Dokumentvorschau),
   *  'note' = Geisternotiz, 'profile' = Kopf mit Dokumentzeilen. */
  shape:    { type: String, default: 'list' },
  /** 'neutral' oder 'error' (Laden fehlgeschlagen). */
  tone:     { type: String, default: 'neutral' },
  /** Einblenden und ruhiges Atmen der Geisterzeilen. Ausschalten, wenn der
   *  Platzhalter nur den Text wechselt oder ein Fehler gemeldet wird. */
  animated: { type: Boolean, default: true },
});
</script>

<style scoped>
.pm-empty-state {
  --ink: var(--pm-text, rgb(var(--v-theme-on-surface)));
  --tone: var(--pm-accent, rgb(var(--v-theme-primary)));
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 14px;
  box-sizing: border-box;
  width: 100%;
  height: 100%;
  padding: 24px;
  text-align: center;
  animation: pm-empty-state-in 260ms var(--pm-easing-decel, ease-out) backwards;
}
.pm-empty-state--error { --tone: var(--pm-danger, rgb(var(--v-theme-error))); }

/* ── Geisterliste ── */
.pm-empty-state__illustration--list {
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 7px;
  width: min(100%, 220px);
  height: 112px;
  overflow: hidden;
  mask-image: linear-gradient(transparent, #000 34%, #000 66%, transparent);
}
.pm-empty-state--sm .pm-empty-state__illustration--list { width: min(100%, 176px); height: 88px; }
.pm-empty-state__row {
  display: flex;
  flex: none;
  align-items: center;
  gap: 10px;
  box-sizing: border-box;
  height: 48px;
  padding: 0 9px;
  border: 1px solid color-mix(in srgb, var(--ink) 13%, transparent);
  border-radius: 12px;
}
.pm-empty-state__row:not(:nth-child(2)) { margin-inline: 10px; opacity: .75; }
.pm-empty-state__tile {
  position: relative;
  display: grid;
  flex: none;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: 9px;
  background: color-mix(in srgb, var(--ink) 7%, transparent);
}
.pm-empty-state__tile:has(.pm-empty-state__icon) {
  background: color-mix(in srgb, var(--tone) 12%, transparent);
  color: var(--tone);
}
.pm-empty-state__lines { display: grid; flex: 1; gap: 7px; }
.pm-empty-state b { display: block; height: 6px; border-radius: 3px; background: color-mix(in srgb, var(--ink) 12%, transparent); }
.pm-empty-state__lines b:first-child { width: 78%; }
.pm-empty-state__lines b:last-child { width: 48%; opacity: .65; }
.pm-empty-state__row:first-child .pm-empty-state__lines b:first-child { width: 60%; }
.pm-empty-state__row:last-child .pm-empty-state__lines b:first-child { width: 88%; }

/* ── Geisterblatt ── */
.pm-empty-state__page {
  display: flex;
  flex-direction: column;
  gap: 8px;
  box-sizing: border-box;
  width: 96px;
  height: 124px;
  padding: 14px 13px;
  border: 1px solid color-mix(in srgb, var(--ink) 15%, transparent);
  border-radius: 9px;
}
.pm-empty-state__page .pm-empty-state__tile { width: 34px; height: 34px; margin: auto; }
.pm-empty-state__page b { height: 5px; }
.pm-empty-state__page b:first-child { width: 62%; }
.pm-empty-state__page b:last-child { width: 74%; }
.pm-empty-state--lg { gap: 20px; }
.pm-empty-state--lg .pm-empty-state__page { gap: 11px; width: 156px; height: 204px; padding: 22px 20px; border-radius: 12px; }
.pm-empty-state--lg .pm-empty-state__page b { height: 6px; }
.pm-empty-state--lg .pm-empty-state__page .pm-empty-state__tile { width: 44px; height: 44px; border-radius: 12px; }

/* ── Geisternotiz: Symbol, Titelzeile, Fließtext ── */
.pm-empty-state .pm-empty-state__page--note .pm-empty-state__tile { margin: 0 0 auto; }
.pm-empty-state .pm-empty-state__page--note b:nth-of-type(1) { width: 70%; height: 9px; margin-bottom: 3px; border-radius: 5px; background: color-mix(in srgb, var(--ink) 18%, transparent); }
.pm-empty-state__page--note b:nth-of-type(3) { width: 88%; }

/* ── Geisterprofil: Kopf mit Namen, darunter ausblendende Dokumentzeilen ── */
.pm-empty-state__illustration--profile { width: min(100%, 280px); }
.pm-empty-state__profile {
  box-sizing: border-box;
  padding: 16px 16px 0;
  border: 1px solid color-mix(in srgb, var(--ink) 15%, transparent);
  border-bottom: 0;
  border-radius: 14px 14px 0 0;
  mask-image: linear-gradient(#000 48%, transparent);
}
.pm-empty-state__profile-head { display: flex; align-items: center; gap: 13px; padding-bottom: 15px; }
.pm-empty-state__profile-head .pm-empty-state__tile { width: 44px; height: 44px; border-radius: 12px; }
.pm-empty-state__profile-head b:first-child { width: 64%; height: 8px; border-radius: 4px; background: color-mix(in srgb, var(--ink) 18%, transparent); }
.pm-empty-state__profile-head b:last-child { width: 38%; }
.pm-empty-state__profile-row {
  display: flex;
  align-items: center;
  gap: 11px;
  height: 40px;
  border-top: 1px solid color-mix(in srgb, var(--ink) 9%, transparent);
}
.pm-empty-state__profile-row .pm-empty-state__tile { width: 20px; height: 24px; border-radius: 5px; }
.pm-empty-state__profile-row b { width: 62%; }
.pm-empty-state__profile-row:nth-child(3) b { width: 74%; }
.pm-empty-state__profile-row:last-child b { width: 50%; }

/* ── Text ── */
.pm-empty-state__body {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  max-width: 340px;
}
.pm-empty-state__title {
  margin: 0;
  color: var(--ink);
  font-size: 0.92rem;
  font-weight: 600;
  line-height: 1.35;
  text-wrap: balance;
}
.pm-empty-state__subtitle {
  margin: 0;
  color: var(--pm-muted, rgba(var(--v-theme-on-surface), .66));
  font-size: 0.82rem;
  line-height: 1.5;
  text-wrap: balance;
}
.pm-empty-state--sm .pm-empty-state__body { max-width: 260px; }
.pm-empty-state--sm .pm-empty-state__title { font-size: 0.86rem; }
.pm-empty-state--sm .pm-empty-state__subtitle { font-size: 0.78rem; }
.pm-empty-state__action { margin-top: 8px; }

/* ── Bewegung ──
   Die Nachbarzeilen lösen sich beim Erscheinen von der mittleren und atmen
   danach kaum merklich weiter; die Zeile mit dem Symbol bleibt ruhig stehen. */
.pm-empty-state__row:first-child { --drift: -4px; --fold: 16px; }
.pm-empty-state__row:last-child { --drift: 4px; --fold: -16px; }
.pm-empty-state__row:not(:nth-child(2)) {
  animation:
    pm-empty-state-unfold 520ms cubic-bezier(.22, 1, .36, 1) 80ms backwards,
    pm-empty-state-breathe 3.6s ease-in-out 600ms infinite alternate;
}
.pm-empty-state__page,
.pm-empty-state__profile {
  --drift: -3px;
  animation: pm-empty-state-breathe 3.6s ease-in-out 260ms infinite alternate;
}
@keyframes pm-empty-state-unfold {
  from { opacity: 0; transform: translateY(var(--fold)); }
}
@keyframes pm-empty-state-breathe {
  to { transform: translateY(var(--drift)); }
}
@keyframes pm-empty-state-in {
  from { opacity: 0; transform: translateY(4px); }
  to { opacity: 1; transform: none; }
}
.pm-empty-state--static,
.pm-empty-state--static :is(.pm-empty-state__row, .pm-empty-state__page, .pm-empty-state__profile) { animation: none !important; }
:global(.pm-no-animations .pm-empty-state),
:global(.pm-no-animations .pm-empty-state__row),
:global(.pm-no-animations .pm-empty-state__page),
:global(.pm-no-animations .pm-empty-state__profile) { animation: none !important; }
@media (prefers-reduced-motion: reduce) {
  .pm-empty-state, .pm-empty-state__row, .pm-empty-state__page, .pm-empty-state__profile { animation: none !important; }
}
</style>
