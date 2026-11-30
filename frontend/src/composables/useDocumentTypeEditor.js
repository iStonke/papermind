import { useCategoryStore } from '../stores/categories.js';
import { useRecordAutosave } from './useRecordAutosave.js';
import { duplicateFilenameFields } from '../utils/filenameTemplate.js';
import { computed } from 'vue';

export function useDocumentTypeEditor(onRenamed) {
  const store = useCategoryStore();
  const draftArea = draft => store.areas.some(area => area.key === draft.area) ? draft.area
    : store.findById(draft.id)?.area || store.defaultAreaKey;

  const updates = new Map();
  async function update(id, payload) {
    const previous = updates.get(id);
    const job = Promise.resolve(previous).catch(() => {}).then(async () => {
      const previousName = store.findById(id)?.name;
      const { category } = await store.updateCategory(id, payload, { silent: true });
      if (payload.name && previousName && category.name !== previousName) onRenamed(previousName, category.name);
      return category;
    });
    updates.set(id, job);
    try {
      return await job;
    } finally {
      if (updates.get(id) === job) updates.delete(id);
    }
  }

  const editor = useRecordAutosave({
    items: () => store.categories,
    readDraft: item => ({
      id: item.id,
      template: item.naming_template ?? '',
      area: item.area || store.defaultAreaKey,
    }),
    toPayload: draft => ({
      naming_template: normalizeText(draft.template) || null,
      area: draftArea(draft),
    }),
    validate: draft => normalizeText(draft.template) === normalizeText(store.findById(draft.id)?.naming_template)
      || duplicateFilenameFields(draft.template).length === 0,
    persist: update,
  });

  return {
    ...editor,
    field: (key, fallback) => {
      const field = editor.field(key, fallback);
      return key === 'area' ? computed({
        get: () => draftArea({ id: editor.selectedId.value, area: field.value }),
        set: value => { field.value = value; },
      }) : field;
    },
    rename: (id, name) => update(id, { name }),
    updateRecognitionHint: (id, hint) => update(id, { prompt_hint: normalizeText(hint) || null }),
  };
}

function normalizeText(value) {
  return String(value ?? '').replace(/\s+/g, ' ').trim();
}
