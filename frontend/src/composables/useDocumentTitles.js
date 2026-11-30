import { computed } from 'vue';
import { useSettingsStore } from '../stores/settings.js';
import { formatDocumentFilename, getDocumentTitle } from '../utils/documentTitles.js';

export function useDocumentTitles() {
  const settingsStore = useSettingsStore();
  const showSuffix = computed(() => settingsStore.settingsDraft.ui.showFilenameSuffix);
  const formatFilename = (filename) => formatDocumentFilename(filename, showSuffix.value);
  const formatTitle = (document, fallback) => formatFilename(getDocumentTitle(document, fallback));
  return { formatFilename, formatTitle, showSuffix };
}
