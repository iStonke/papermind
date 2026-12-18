import { apiDelete, apiGet, apiPatch, apiPost, apiPut, authedUrl, getBaseUrl } from './client.js';

/** GET /api/documents?{queryString} */
export const listDocuments = (queryString, options) =>
  apiGet(`/api/documents?${queryString}`, options);

/** GET /api/smart-folders/{folderId}/documents?{queryString} */
export const listSmartFolderDocuments = (folderId, queryString) =>
  apiGet(`/api/smart-folders/${folderId}/documents?${queryString}`);

/** GET /api/documents/{id} */
export const getDocument = (id) =>
  apiGet(`/api/documents/${id}`);

/** GET /api/documents/{id}/retention */
export const getDocumentRetention = (id) =>
  apiGet(`/api/documents/${id}/retention`);

/** PATCH /api/documents/{id} */
export const patchDocument = (id, body) =>
  apiPatch(`/api/documents/${id}`, body);

/** PUT /api/documents/{id}/retention */
export const putDocumentRetention = (id, body) =>
  apiPut(`/api/documents/${id}/retention`, body);

/** POST /api/documents/{id}/retention/suggest */
export const suggestDocumentRetention = (id) =>
  apiPost(`/api/documents/${id}/retention/suggest`);

/** POST /api/documents/{id}/retention/accept */
export const acceptDocumentRetention = (id) =>
  apiPost(`/api/documents/${id}/retention/accept`);

/** POST /api/documents/{id}/retention/discard */
export const discardDocumentRetention = (id) =>
  apiPost(`/api/documents/${id}/retention/discard`);

/** DELETE /api/documents/{id} – endgültig löschen */
export const deleteDocument = (id) =>
  apiDelete(`/api/documents/${id}`);

/** POST /api/documents/{id}/trash – in Papierkorb verschieben */
export const trashDocument = (id) =>
  apiPost(`/api/documents/${id}/trash`, undefined);

/** POST /api/documents/{id}/restore – aus Papierkorb wiederherstellen */
export const restoreDocument = (id) =>
  apiPost(`/api/documents/${id}/restore`, undefined);

/** POST /api/documents/{id}/favorite – Favoriten-Status umschalten */
export const toggleFavoriteApi = (id) =>
  apiPost(`/api/documents/${id}/favorite`, undefined);

/** POST /api/documents/{id}/mark-viewed */
export const markDocumentViewed = (id) =>
  apiPost(`/api/documents/${id}/mark-viewed`, undefined);

/** POST /api/documents/{id}/mark-unread */
export const markDocumentUnread = (id) =>
  apiPost(`/api/documents/${id}/mark-unread`, undefined);

/** POST /api/documents/{id}/tags  – ersetzt alle Tags */
export const setDocumentTags = (id, tagIds) =>
  apiPost(`/api/documents/${id}/tags`, { tag_ids: tagIds });

/** POST /api/documents/{id}/auto-tags */
export const runAutoTags = (id) =>
  apiPost(`/api/documents/${id}/auto-tags`, undefined);

/** POST /api/documents/{id}/ocr */
export const queueOcr = (id) =>
  apiPost(`/api/documents/${id}/ocr`, undefined);

/** Preview or queue OCR jobs for an explicit document selection. */
export const queueOcrBatch = ({ documentIds, rerunCompleted = false, dryRun = false }) =>
  apiPost('/api/documents/ocr-batch', {
    document_ids: documentIds,
    rerun_completed: rerunCompleted,
    dry_run: dryRun,
  });

/**
 * POST /api/documents/{id}/pages/reorder – ordnet die Seiten dauerhaft neu.
 * `order` ist eine 1-basierte Permutation der aktuellen Seitenzahlen in ihrer
 * neuen Reihenfolge (order[i] = alte Seite an neuer Position i+1).
 */
export const reorderDocumentPages = (id, order) =>
  apiPost(`/api/documents/${id}/pages/reorder`, { order });

/**
 * Stößt den OCR-Backfill an: reiht OCR-Jobs für Dokumente ohne OCR ein
 * (schließt Lücken). dryRun=true liefert nur die Vorschau (keine Jobs).
 */
export const backfillOcr = ({ dryRun = false } = {}) =>
  apiPost(`/api/documents/ocr-backfill?dry_run=${dryRun ? 'true' : 'false'}`, {});

/**
 * Gibt die Datei-URL für einen Dokument zurück (kein fetch – nur URL-Builder).
 * Wird im <PdfPreview :src="..."> und für Downloads verwendet.
 */
export const documentFileUrl = (documentId, role = 'original') =>
  authedUrl(`${getBaseUrl()}/api/documents/${documentId}/file?role=${role}`);

/**
 * Download-URL für ein einzelnes Dokument (erzwingt Attachment via download=true).
 * `role` ist 'original' oder 'ocr'. Nur URL-Builder, kein fetch.
 */
export const documentDownloadUrl = (documentId, role = 'searchable') =>
  authedUrl(`${getBaseUrl()}/api/documents/${documentId}/file?role=${role}&download=true`);

/**
 * ZIP-Export-URL für eine Auswahl von Dokumenten. Nur URL-Builder – der
 * eigentliche Download läuft über ein natives <a download> mit File-Token.
 */
export const documentsExportUrl = (documentIds = []) => {
  const query = documentIds.map((id) => `ids=${encodeURIComponent(id)}`).join('&');
  return authedUrl(`${getBaseUrl()}/api/documents/export?${query}`);
};

/** Thumbnail-URL */
export const documentThumbnailUrl = (documentId) =>
  authedUrl(`${getBaseUrl()}/api/documents/${documentId}/thumbnail`);

/** Metadata-based recommendations across the current user's document library. */
export const getRelatedDocuments = (documentId, { mode = 'recommended', limit = 5, offset = 0, preferences, signal } = {}) => {
  const query = new URLSearchParams({ limit: String(limit) });
  if (mode !== 'recommended') query.set('mode', mode);
  if (offset) query.set('offset', String(offset));
  if (preferences) {
    query.set('profile', preferences.profile);
    if (preferences.profile === 'custom') {
      for (const [key, level] of Object.entries(preferences.weights)) query.set(`${key}_weight`, level);
    }
  }
  return apiGet(`/api/documents/${encodeURIComponent(documentId)}/related?${query}`, { signal });
};
