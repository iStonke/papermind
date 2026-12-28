<template>
  <v-app class="papermind-app login" :class="{ 'pm-no-animations': still, 'is-register': isRegisterMode, 'is-done': done }" :theme="themeName">
    <main class="login__stage" @pointermove="followPointer">
      <div class="login__content">
        <div ref="figureEl" class="login__figure">
          <LoginFigure :mood="mood" :look-x="look.x" :look-y="look.y" :progress="username.length / 12" />
        </div>
        <h1 class="login__title"><span class="login__name">Paper<span class="login__accent">Mind</span></span></h1>
        <p class="login__greeting" aria-live="polite">
          <Transition name="login-swap" mode="out-in"><span :key="greeting">{{ greeting }}</span></Transition>
        </p>

        <form class="login__form" novalidate :inert="done" @submit.prevent="submit">
          <div class="login__field">
            <label for="login-username">{{ isRegisterMode ? 'Benutzername' : 'Benutzername oder E-Mail' }}</label>
            <input
              id="login-username" ref="usernameField" v-model="username" name="username" type="text"
              autocomplete="username" autocapitalize="none" spellcheck="false" autofocus :readonly="busy"
              @focus="enterField('username', $event)" @blur="leaveField" @input="followCaret" @keyup="followCaret" @click="followCaret"
            >
          </div>

          <v-expand-transition>
            <div v-if="isRegisterMode" class="login__extra">
              <div class="login__field">
                <label for="login-display-name">Anzeigename</label>
                <input
                  id="login-display-name" v-model="displayName" name="name" type="text" autocomplete="name" :readonly="busy"
                  @focus="enterField('displayName', $event)" @blur="leaveField" @input="followCaret" @keyup="followCaret" @click="followCaret"
                >
              </div>
              <div class="login__field">
                <label for="login-email">E-Mail (optional)</label>
                <input
                  id="login-email" v-model="email" name="email" type="email" autocomplete="email" :readonly="busy"
                  @focus="enterField('email', $event)" @blur="leaveField" @input="followCaret"
                >
              </div>
            </div>
          </v-expand-transition>

          <div class="login__field">
            <label for="login-password">Passwort</label>
            <div class="login__secret">
              <input
                id="login-password" ref="passwordField" v-model="password" name="password"
                :type="showPassword ? 'text' : 'password'" autocapitalize="none" spellcheck="false"
                :autocomplete="isRegisterMode ? 'new-password' : 'current-password'" :readonly="busy"
                @focus="enterField('password', $event)" @blur="leaveField" @input="followCaret" @keydown="checkCapsLock" @keyup="checkCapsLock"
              >
              <!-- mousedown.prevent: Der Fokus bleibt im Feld, das Blatt linst weiter. -->
              <button type="button" class="login__reveal" :aria-label="showPassword ? 'Passwort verbergen' : 'Passwort anzeigen'" @mousedown.prevent @click="showPassword = !showPassword">
                {{ showPassword ? 'Verbergen' : 'Anzeigen' }}
              </button>
            </div>
          </div>

          <v-expand-transition>
            <div v-if="isRegisterMode" class="login__extra">
              <div class="login__field">
                <label for="login-password-confirm">Passwort wiederholen</label>
                <input
                  id="login-password-confirm" ref="passwordConfirmField" v-model="passwordConfirm" name="password-confirm"
                  :type="showPassword ? 'text' : 'password'" autocapitalize="none" spellcheck="false" autocomplete="new-password" :readonly="busy"
                  @focus="enterField('passwordConfirm', $event)" @blur="leaveField" @input="followCaret" @keydown="checkCapsLock" @keyup="checkCapsLock"
                >
              </div>
            </div>
          </v-expand-transition>

          <div class="login__message">
            <v-expand-transition>
              <div v-if="error" class="login-alert" role="alert" aria-live="assertive">
                <strong class="login-alert__title">{{ error.title }}</strong>
                <span class="login-alert__text">{{ error.text }}</span>
              </div>
            </v-expand-transition>
            <Transition name="login-swap">
              <div v-if="hint && !error" class="login__hint" role="status">{{ hint }}</div>
            </Transition>
          </div>

          <button type="submit" class="login__submit" :aria-disabled="busy">
            <Transition name="login-swap" mode="out-in"><span :key="submitLabel">{{ submitLabel }}</span></Transition>
          </button>

          <!-- Zwei Spalten: Die Passkey-Spalte gleitet auf und zu, der andere Link rückt mit. -->
          <div class="login__links" :class="{ 'has-passkey': passkeyReady && !isRegisterMode }">
            <div class="login__passkey">
              <Transition name="login-swap">
                <button v-if="passkeyReady && !isRegisterMode" type="button" class="login__link login__link--accent" :disabled="busy" @click="submitPasskey">
                  Mit Passkey anmelden
                </button>
              </Transition>
            </div>
            <button type="button" class="login__link" :disabled="busy" @click="toggleMode">
              <Transition name="login-swap" mode="out-in"><span :key="String(isRegisterMode)">{{ isRegisterMode ? 'Schon ein Konto? Anmelden' : 'Konto erstellen' }}</span></Transition>
            </button>
          </div>
        </form>
      </div>
      <label v-if="isDev && !done" class="login__slow">
        <input type="checkbox" :checked="devPreferences.slowTransitions" @change="setPreference('slowTransitions', $event.target.checked)" />
        Zeitlupe
      </label>
    </main>
  </v-app>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { useTheme } from 'vuetify';

import { getBaseUrl } from '../api/client.js';
import { fetchPasskeyConfig } from '../api/passkeys.js';
import LoginFigure from '../components/LoginFigure.vue';
import { useDevSettings } from '../composables/useDevSettings.js';
import { useAuthStore } from '../stores/auth.js';
import { useSettingsStore } from '../stores/settings.js';
import { enterApp } from '../utils/authTransition.js';
import { readBootTheme, rememberBootTheme } from '../utils/bootTheme.js';
import { motionOff } from '../utils/expandPanel.js';
import { figureMood, lookAtText, lookTowards } from '../utils/loginFigure.js';
import { isPasskeyCancelled, passkeyAvailability } from '../utils/passkeys.js';
import { markSidebarStartAfterLogin } from '../utils/sidebarSelection.js';

const isDev = import.meta.env.DEV;
const { preferences: devPreferences, setPreference } = useDevSettings();
const authStore = useAuthStore();
const settingsStore = useSettingsStore();
const theme = useTheme();
const router = useRouter();
const route = useRoute();

const username = ref('');
const displayName = ref('');
const email = ref('');
const password = ref('');
const passwordConfirm = ref('');
const showPassword = ref(false);
const loading = ref(false);
const isRegisterMode = ref(false);
/** Fehler als { title, text } oder null. */
const error = ref(null);
const usernameField = ref(null);
const passwordField = ref(null);
const passwordConfirmField = ref(null);
const passkeyReady = ref(false);
const passkeyLoading = ref(false);
const busy = computed(() => loading.value || passkeyLoading.value);
/** Angemeldet: Das Blatt freut sich, während die Startseite im Hintergrund lädt. */
const done = ref(false);

// ── Das Blatt ───────────────────────────────────────────────────────────────
const MIN_PASSWORD_LENGTH = 8;
const still = !settingsStore.animationsEnabled || motionOff();
const figureEl = ref(null);
const activeField = ref('');
const capsLock = ref(false);
const look = reactive({ x: 0, y: 0 });
const inSecret = computed(() => ['password', 'passwordConfirm'].includes(activeField.value));
const mood = computed(() => figureMood({
  done: done.value,
  busy: busy.value,
  error: Boolean(error.value),
  matching: isRegisterMode.value && password.value.length >= MIN_PASSWORD_LENGTH && password.value === passwordConfirm.value,
  secret: inSecret.value,
  revealed: showPassword.value,
}));
const greeting = computed(() => {
  if (done.value) return isRegisterMode.value ? 'Schön, dass du da bist.' : 'Schön, dich zu sehen.';
  return isRegisterMode.value ? 'Hallo, wer bist du?' : 'Hallo, wer ist da?';
});
const hint = computed(() => {
  if (!inSecret.value || busy.value) return '';
  if (capsLock.value) return 'Feststelltaste ist aktiv.';
  return isRegisterMode.value && password.value.length < MIN_PASSWORD_LENGTH ? `Mindestens ${MIN_PASSWORD_LENGTH} Zeichen` : '';
});
const submitLabel = computed(() => {
  if (loading.value || done.value) return 'Einen Moment …';
  return isRegisterMode.value ? 'Konto erstellen' : 'Anmelden';
});

let ruler = null;
function followCaret({ target }) {
  ruler ||= document.createElement('canvas').getContext('2d');
  const style = getComputedStyle(target);
  ruler.font = `${style.fontSize} ${style.fontFamily}`;
  // E-Mail-Felder kennen keine Schreibmarke (selectionStart ist dort null).
  const caret = target.selectionStart ?? target.value.length;
  Object.assign(look, lookAtText(ruler.measureText(target.value.slice(0, caret)).width, target.clientWidth - 28));
}

function enterField(name, event) {
  activeField.value = name;
  followCaret(event);
}

function leaveField() {
  activeField.value = '';
  capsLock.value = false;
  Object.assign(look, { x: 0, y: 0 });
}

function checkCapsLock(event) {
  capsLock.value = Boolean(event.getModifierState?.('CapsLock'));
}

/** Solange nichts getippt wird, folgt der Blick ruhig dem Mauszeiger. */
function followPointer(event) {
  if (event.pointerType === 'touch' || still || mood.value !== 'open' || !figureEl.value) return;
  if (activeField.value && document.activeElement?.value) return;
  Object.assign(look, lookTowards(figureEl.value.getBoundingClientRect(), event.clientX, event.clientY));
}

// ── Farbschema ──────────────────────────────────────────────────────────────
// Zuletzt genutztes Schema dieses Geräts, sonst das des Systems.
const themeName = ref(readBootTheme());
const systemTheme = window.matchMedia('(prefers-color-scheme: dark)');
const syncTheme = () => { themeName.value = readBootTheme(); };
watch(themeName, (name) => { document.documentElement.dataset.theme = name; }, { immediate: true });
onMounted(() => {
  document.documentElement.classList.add('pm-login-active');
  systemTheme.addEventListener('change', syncTheme);
});
onBeforeUnmount(() => {
  document.documentElement.classList.remove('pm-login-active');
  systemTheme.removeEventListener('change', syncTheme);
});

// Fehler verschwindet, sobald der Nutzer die Eingabe korrigiert.
watch([username, displayName, email, password, passwordConfirm, isRegisterMode], () => {
  if (error.value) error.value = null;
});

/**
 * Übersetzt einen Login-Fehler in eine freundliche, deutsche, handlungs-
 * leitende Meldung. Der Text wird hier im Frontend bestimmt – die (englischen)
 * Backend-Texte werden bewusst nicht durchgereicht.
 */
function mapLoginError(err) {
  const status = err?.status;
  const code = err?.code;
  const raw = String(err?.message || '').toLowerCase();
  const offline = typeof navigator !== 'undefined' && navigator.onLine === false;

  if (status === 401) {
    return {
      title: 'Anmeldung fehlgeschlagen',
      text: 'Benutzername oder Passwort ist falsch.',
      focusPassword: true,
    };
  }
  if (status === 429) {
    return {
      title: 'Zu viele Versuche',
      text: 'Aus Sicherheitsgründen pausiert. Bitte warte ein paar Minuten und versuche es erneut.',
    };
  }
  if (code === 'REQUEST_TIMEOUT') {
    return {
      title: 'Server antwortet nicht',
      text: 'Die Anmeldung dauert ungewöhnlich lange. Bitte versuche es gleich erneut.',
    };
  }
  if (
    offline ||
    err instanceof TypeError ||
    raw.includes('failed to fetch') ||
    raw.includes('load failed') ||
    raw.includes('networkerror')
  ) {
    return {
      title: 'Keine Verbindung',
      text: 'Prüfe deine Internetverbindung und versuche es erneut.',
    };
  }
  if (typeof status === 'number' && status >= 500) {
    return {
      title: 'Serverfehler',
      text: 'Auf dem Server ist etwas schiefgelaufen. Bitte versuche es später erneut.',
    };
  }
  return {
    title: 'Anmeldung fehlgeschlagen',
    text: 'Es ist ein unerwarteter Fehler aufgetreten. Bitte versuche es erneut.',
  };
}

function mapPasskeyError(err) {
  if (err?.code === 'PASSKEY_UNKNOWN') {
    return {
      title: 'Passkey nicht bekannt',
      text: 'Dieser Passkey wurde in PaperMind entfernt. Melde dich mit deinem Passwort an.',
    };
  }
  if (err?.status === 401 || err?.name === 'SecurityError') {
    return {
      title: 'Passkey nicht akzeptiert',
      text: 'Versuche es erneut oder melde dich mit deinem Passwort an.',
    };
  }
  return mapLoginError(err);
}

function mapRegisterError(err) {
  const status = err?.status;
  const raw = String(err?.message || '').toLowerCase();

  if (status === 409) {
    if (raw.includes('e-mail')) {
      return {
        title: 'E-Mail bereits vergeben',
        text: 'Diese E-Mail-Adresse ist schon registriert.',
      };
    }
    return {
      title: 'Benutzername bereits vergeben',
      text: 'Bitte wähle einen anderen Benutzernamen.',
    };
  }
  if (status === 400 || status === 422) {
    return {
      title: 'Registrierung nicht möglich',
      text: 'Bitte prüfe Benutzername, E-Mail und Passwort.',
    };
  }
  if (status === 429) {
    return {
      title: 'Zu viele Versuche',
      text: 'Aus Sicherheitsgründen pausiert. Bitte warte ein paar Minuten und versuche es erneut.',
    };
  }
  return mapLoginError(err);
}

function toggleMode() {
  isRegisterMode.value = !isRegisterMode.value;
  password.value = '';
  passwordConfirm.value = '';
  showPassword.value = false;
  error.value = null;
}

const pause = (ms) => new Promise((resolve) => { window.setTimeout(resolve, ms); });

/** Startseite und Einstellungen vorab holen, damit kein Ladebildschirm und kein Farbwechsel dazwischenblitzt. */
async function prepareApp() {
  const settings = settingsStore.fetchSettings(getBaseUrl(), { silent: true })
    .then(() => rememberBootTheme(settingsStore.settings.ui.theme_mode));
  // Ohne Arbeitsfläche geht es nicht weiter, daher wartet das Blatt auf sie; die
  // Einstellungen sind verzichtbar. Scheitert oder dauert etwas zu lange, lädt
  // die App es beim Öffnen auf dem üblichen Weg.
  await Promise.allSettled([
    Promise.race([settings, pause(3000)]),
    Promise.race([import('./DocumentsWorkspace.vue'), pause(12_000)]),
  ]);
}

async function openApp() {
  done.value = true;
  await Promise.all([
    pause(still ? 0 : 750),
    prepareApp(),
  ]);
  const name = readBootTheme();
  theme.global.name.value = name;
  document.documentElement.dataset.theme = name;
  markSidebarStartAfterLogin();
  const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : '/';
  await enterApp(() => router.push(redirect));
}

/** Manche Passwortmanager füllen Felder, ohne ein Ereignis auszulösen. */
function adoptAutofill() {
  username.value ||= usernameField.value?.value || '';
  password.value ||= passwordField.value?.value || '';
  if (isRegisterMode.value) passwordConfirm.value ||= passwordConfirmField.value?.value || '';
}

/** Setzt den Cursor ins erste Feld, dem noch etwas fehlt. */
function focusMissingField() {
  let field = null;
  if (!username.value.trim()) field = usernameField;
  else if (!password.value) field = passwordField;
  else if (isRegisterMode.value && password.value.length < MIN_PASSWORD_LENGTH) field = passwordField;
  else if (isRegisterMode.value && !passwordConfirm.value) field = passwordConfirmField;
  field?.value?.focus();
  return Boolean(field);
}

// Der Knopf erscheint nur, wenn er auch zum Ziel führt: richtige Adresse,
// passender Browser und mindestens ein angelegter Passkey.
onMounted(async () => {
  try {
    const config = await fetchPasskeyConfig();
    passkeyReady.value = config.in_use && passkeyAvailability(config) === 'ready';
  } catch {
    /* Das Passwort-Login bleibt unberührt. */
  }
});

async function submitPasskey() {
  if (busy.value || done.value) return;
  passkeyLoading.value = true;
  error.value = null;
  try {
    await authStore.loginWithPasskey();
    void openApp();
  } catch (err) {
    // Abbrechen ist eine Entscheidung, kein Fehler.
    if (!isPasskeyCancelled(err)) error.value = mapPasskeyError(err);
  } finally {
    passkeyLoading.value = false;
  }
}

async function submit() {
  if (busy.value || done.value) return;
  adoptAutofill();
  if (focusMissingField()) return;
  if (isRegisterMode.value && password.value !== passwordConfirm.value) {
    error.value = {
      title: 'Passwörter stimmen nicht überein',
      text: 'Bitte gib zweimal dasselbe Passwort ein.',
    };
    await nextTick();
    passwordConfirmField.value?.focus();
    return;
  }
  loading.value = true;
  showPassword.value = false;
  error.value = null;
  try {
    if (isRegisterMode.value) {
      const registeredUser = await authStore.register({
        username: username.value.trim(),
        password: password.value,
        display_name: displayName.value.trim() || null,
        email: email.value.trim() || null,
      });
      // Die App-Shell konsumiert dieses einmalige Signal und öffnet das
      // Onboarding erst über der vollständig aufgebauten Arbeitsfläche.
      window.sessionStorage.setItem(
        'pm.onboarding.after-register',
        String(registeredUser?.id || 'new-user'),
      );
    } else {
      await authStore.login(username.value.trim(), password.value);
    }
    void openApp();
  } catch (err) {
    const mapped = isRegisterMode.value ? mapRegisterError(err) : mapLoginError(err);
    error.value = { title: mapped.title, text: mapped.text };
    loading.value = false;
    if (mapped.focusPassword) {
      await nextTick();
      passwordField.value?.focus?.();
    }
  } finally {
    loading.value = false;
  }
}
</script>

<style scoped>
.login {
  --login-bg: var(--pm-app-surface);
  --glide: cubic-bezier(.22, 1, .36, 1);
  background: var(--login-bg);
  color: var(--pm-text);
}
.login__stage {
  min-height: 100dvh;
  box-sizing: border-box;
  display: flex;
  padding: 24px;
}
/* margin auto statt align-items: Auf niedrigen Bildschirmen bleibt der Anfang erreichbar. */
.login__content { width: 100%; max-width: 340px; margin: auto; }

/* ── Marke ── */
.login__figure {
  width: 120px;
  height: 150px;
  margin: 0 auto 14px;
  transition: width .5s var(--glide), height .5s var(--glide);
}
.is-register .login__figure { width: 80px; height: 100px; }
.login__title {
  margin: 0;
  text-align: center;
  font-size: 30px;
  line-height: 36px;
  font-weight: 660;
  letter-spacing: -.025em;
}
/* Box so knapp wie in der Seitenleiste, damit sich beide beim Übergang decken. */
.login__name { display: inline-block; line-height: 1; }
.login__accent { color: var(--pm-accent); }
.login__greeting {
  margin: 4px 0 10px;
  text-align: center;
  font-size: 16px;
  line-height: 24px;
  color: var(--pm-muted);
}
.login__greeting span { display: inline-block; }

/* ── Felder ── */
.login__form { transition: opacity .35s ease; }
.is-done .login__form { opacity: 0; }
.login__field { padding-top: 14px; }
.login__field label {
  display: block;
  margin-bottom: 4px;
  font-size: 14px;
  line-height: 20px;
  color: var(--pm-muted);
}
.login__field input {
  width: 100%;
  height: 46px;
  box-sizing: border-box;
  padding: 0 14px;
  border: 0;
  border-radius: 7px;
  outline: none;
  background: var(--pm-login-field);
  color: var(--pm-text);
  caret-color: var(--pm-accent);
  font: inherit;
  font-size: 16px; /* darunter zoomt iOS beim Antippen */
  transition: box-shadow .2s ease;
}
.login__field input:focus { box-shadow: 0 0 0 2px var(--pm-accent); }
/* Ruhiges Autofill statt der gelben Browser-Flächen. */
.login__field input:-webkit-autofill {
  -webkit-text-fill-color: var(--pm-text);
  box-shadow: inset 0 0 0 100px var(--pm-login-field);
}
.login__field input:-webkit-autofill:focus {
  box-shadow: 0 0 0 2px var(--pm-accent), inset 0 0 0 100px var(--pm-login-field);
}
.login__secret { position: relative; }
.login__secret input { padding-right: 92px; }
.login__reveal {
  position: absolute;
  top: 1px;
  right: 0;
  height: 44px;
  padding: 0 12px;
  font-size: 14px;
  color: var(--pm-muted);
}

/* Zusatzfelder: Die Höhe gleitet, der Inhalt blendet mit. */
.login__extra.expand-transition-enter-active,
.login__extra.expand-transition-leave-active {
  transition: height .5s var(--glide), opacity .3s ease !important;
}
.login__extra.expand-transition-enter-from,
.login__extra.expand-transition-leave-to { opacity: 0; }

/* ── Meldungen ── */
.login__message { position: relative; min-height: 26px; padding-top: 4px; font-size: 14px; line-height: 20px; }
.login__hint { position: absolute; top: 4px; left: 0; color: var(--pm-muted); }
.login-alert__title { display: block; font-weight: 620; color: var(--pm-login-error); }
.login-alert__text { display: block; padding-bottom: 10px; color: var(--pm-muted); }

/* ── Aktionen ── */
.login button { border: 0; background: none; font-family: inherit; cursor: pointer; }
.login button:focus-visible { outline: 2px solid var(--pm-accent); outline-offset: 2px; border-radius: 5px; }
.login button:disabled { cursor: default; }
.login .login__submit {
  width: 100%;
  height: 48px;
  border-radius: 7px;
  background: var(--pm-accent);
  color: var(--pm-accent-contrast);
  font-size: 16px;
  font-weight: 620;
  transition: background-color .2s ease;
}
.login .login__submit:hover { background: var(--pm-accent-strong); }
.login .login__submit:focus-visible { border-radius: 7px; }
.login__submit span, .login__link span { display: inline-block; }
.login__links {
  display: grid;
  grid-template-columns: 0fr 1fr;
  margin-top: 6px;
  transition: grid-template-columns .5s var(--glide);
}
.login__links.has-passkey { grid-template-columns: 1fr 1fr; }
.login__passkey { min-width: 0; overflow: hidden; text-align: center; }
.login__link { min-height: 44px; padding: 0 4px; font-size: 14px; white-space: nowrap; color: var(--pm-muted); }
.login .login__link:focus-visible { outline-offset: -2px; }
.login__link--accent { color: var(--pm-accent-text); }
.login__link:hover:not(:disabled) { text-decoration: underline; text-underline-offset: 3px; }

/* Nur im DEV: Flug zwischen Anmeldung und App langsam ansehen. */
.login__slow {
  position: fixed;
  right: 24px;
  bottom: 12px;
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 44px;
  font-size: 14px;
  color: var(--pm-muted);
  cursor: pointer;
}
.login__slow input { width: 18px; height: 18px; accent-color: var(--pm-accent); cursor: pointer; }

/* Textwechsel: kurz aus-, weich wieder einblenden. */
.login-swap-enter-active { transition: opacity .26s ease, transform .36s var(--glide); }
.login-swap-leave-active { transition: opacity .12s ease; }
.login-swap-enter-from { opacity: 0; transform: translateY(4px); }
.login-swap-leave-to { opacity: 0; }

.login.pm-no-animations :deep(*) { transition: none !important; animation: none !important; }
@media (prefers-reduced-motion: reduce) {
  .login :deep(*) { transition: none !important; animation: none !important; }
}
</style>

<style>
/* Safari färbt den Bereich oberhalb der Seite nach der Wurzelfläche. */
:root.pm-login-active[data-theme] { --pm-browser-chrome-bg: #ffffff; }
:root.pm-login-active[data-theme="dark"] { --pm-browser-chrome-bg: #20292d; }
</style>
