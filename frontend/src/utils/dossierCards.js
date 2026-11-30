export function dossierDocumentPageLabel(document) {
  const pageCount = Number(document?.page_count || 0);
  if (pageCount > 0) return `${pageCount} ${pageCount === 1 ? 'Seite' : 'Seiten'}`;
  return document?.document_date || '';
}
