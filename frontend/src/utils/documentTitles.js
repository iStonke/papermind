export function getDocumentTitle(document, fallback = '') {
  return String(document?.display_name || '').trim()
    || String(document?.title || '').trim()
    || String(document?.original_filename || '').trim()
    || fallback;
}

export function formatDocumentFilename(filename, showSuffix) {
  const title = String(filename || '').trim();
  if (showSuffix) return title;
  return title.replace(/\.[A-Za-z][A-Za-z0-9]{0,7}$/, '').trimEnd() || title;
}
