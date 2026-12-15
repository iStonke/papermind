import { onBeforeUnmount, watch } from 'vue';
import { useImportPdfRenderer } from './useImportPdfRenderer.js';
import { apiFetch } from '../api/client.js';

// A single automatic fetch at a time. Never persist private PDF bytes in browser storage.
export function useMailPreviews(signal, onArchived, busy) {
  const files = new Map();
  const inflight = new Map();
  const renderer = useImportPdfRenderer(files);
  const visible = new Map();
  const queue = new Set();
  let running = false;

  async function fileFor(item) {
    const { folder, validity, uid, part, key } = item;
    if (files.has(key)) return files.get(key);
    if (!inflight.has(key)) {
      const query = new URLSearchParams({ folder, validity, uid, part, key });
      const task = apiFetch('/api/import/mail?' + query, {
        pdfBlob: true, signal, timeoutMs: 45000,
        onPdfHeaders(headers) {
          const id = headers.get('X-Archive-Document');
          item.unverified = id === null;
          if (id) {
            const known = String(item.document_id || '') === id;
            item.document_id = id;
            onArchived(item, !known);
          }
        },
      }).then(blob => {
        if (!(blob instanceof Blob)) throw new Error('PDF nicht verfügbar.');
        item.checked = !item.unverified;
        item.size = blob.size;
        const file = new File([blob], item.name, { type: 'application/pdf' });
        files.set(key, file);
        while (files.size > 3) files.delete(files.keys().next().value);
        return file;
      }).finally(() => inflight.delete(key));
      inflight.set(key, task);
    }
    return inflight.get(key);
  }

  async function image(item, size, pageIndex = 0) {
    await fileFor(item);
    const url = await renderer.renderLargePreview({
      sourceFileId: item.key, pageIndex, onPageCount: count => { item.pages = count; },
    }, size, 0, signal);
    if (!url) throw new Error('Vorschau nicht verfügbar.');
    return url;
  }

  async function drain() {
    if (running) return;
    running = true;
    while (queue.size && !signal.aborted && !busy.value) {
      const item = queue.values().next().value;
      queue.delete(item);
      if (item.thumb || item.loading) continue;
      item.loading = true;
      try { item.thumb = await image(item, 180); }
      catch { item.previewFailed = true; }
      finally { item.loading = false; }
    }
    running = false;
  }

  watch(busy, paused => { if (!paused) void drain(); });
  const observer = new IntersectionObserver(entries => {
    for (const entry of entries) {
      const item = visible.get(entry.target);
      if (!item) continue;
      if (entry.isIntersecting) queue.add(item);
      else queue.delete(item);
    }
    void drain();
  });
  const vMailPreview = {
    mounted(el, { value }) {
      if (!value.key) return;
      visible.set(el, value);
      observer.observe(el);
    },
    unmounted(el) {
      queue.delete(visible.get(el));
      visible.delete(el);
      observer.unobserve(el);
    },
  };
  onBeforeUnmount(() => { observer.disconnect(); queue.clear(); files.clear(); });
  return { fileFor, vMailPreview, renderPage: (item, pageIndex) => image(item, 1320, pageIndex) };
}
