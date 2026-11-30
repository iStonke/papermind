import { apiDelete, apiGet, apiPatch, apiPost } from './client.js';

/** GET /api/document-types?include_count=true */
export const listDocumentTypes = (includeCount = true) =>
  apiGet(`/api/document-types${includeCount ? '?include_count=true' : ''}`);

export const listDocumentTypeAreas = () => apiGet('/api/document-types/areas');
export const createDocumentTypeArea = name => apiPost('/api/document-types/areas', { name });
export const renameDocumentTypeArea = (key, name) => apiPatch(`/api/document-types/areas/${encodeURIComponent(key)}`, { name });
export const removeDocumentTypeArea = (key, replacementKey) => apiPost(`/api/document-types/areas/${encodeURIComponent(key)}/delete`, { replacement_key: replacementKey || null });

/** POST /api/document-types */
export const createDocumentType = (name) =>
  apiPost('/api/document-types', { name });

/** PATCH /api/document-types/{id} */
export const renameDocumentType = (id, name) =>
  apiPatch(`/api/document-types/${id}`, { name });

/** PATCH /api/document-types/{id} */
export const updateDocumentType = (id, payload) =>
  apiPatch(`/api/document-types/${id}`, payload);

/** DELETE /api/document-types/{id} */
export const deleteDocumentType = (id) =>
  apiDelete(`/api/document-types/${id}`);

export const unlinkDocumentTypeDocuments = (id) =>
  apiPost(`/api/document-types/${id}/unlink-documents`, {});

export const assignDocumentType = (documentIds, sourceDocumentType, targetId) =>
  apiPost('/api/document-types/assign', {
    document_ids: documentIds,
    source_document_type: sourceDocumentType,
    target_id: targetId,
  });
