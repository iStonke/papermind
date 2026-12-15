import { onBeforeUnmount, onMounted, readonly, ref } from 'vue';
import { apiFetch } from '../api/client.js';

// Open PDF attachments in mails that arrived after the last Mail-Inbox visit.
// One shared poll for every consumer: the import buttons only show a marker.
const news = ref({ attachments: 0, mails: 0 });
const INTERVAL = 10 * 60 * 1000;
let consumers = 0;
let timer = 0;
let controller = null;
let checkedAt = 0;

async function refresh() {
  clearTimeout(timer);
  if (!consumers) return;
  if (!document.hidden) {
    checkedAt = Date.now();
    controller?.abort();
    controller = new AbortController();
    try {
      const result = await apiFetch('/api/import/mail/news', { signal: controller.signal, timeoutMs: 60000 });
      news.value = { attachments: Number(result?.attachments) || 0, mails: Number(result?.mails) || 0 };
    } catch {
      // Keep the last known value: a failed check must not flicker the marker.
    }
  }
  if (consumers) timer = setTimeout(refresh, INTERVAL);
}

// Coming back to the tab checks again, but at most every two minutes.
function onVisible() {
  if (!document.hidden && Date.now() - checkedAt > 2 * 60 * 1000) refresh();
}

// Opening the Mail-Inbox advances the visit cursor: everything shown there counts as seen.
export function markMailNewsSeen() {
  news.value = { attachments: 0, mails: 0 };
}

export function useMailNews() {
  onMounted(() => {
    consumers += 1;
    if (consumers === 1) {
      document.addEventListener('visibilitychange', onVisible);
      timer = setTimeout(refresh, 2500);
    }
  });
  onBeforeUnmount(() => {
    consumers -= 1;
    if (consumers) return;
    clearTimeout(timer);
    controller?.abort();
    document.removeEventListener('visibilitychange', onVisible);
  });
  return readonly(news);
}

export function mailNewsLabel({ attachments, mails }) {
  if (!attachments) return '';
  const files = attachments === 1 ? '1 neuer PDF-Anhang' : `${attachments} neue PDF-Anhänge`;
  return mails > 1 ? `${files} in ${mails} Mails` : files;
}
