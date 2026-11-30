export const documentTypeAreas = [
  { value: 'finance', label: 'Finanzen' },
  { value: 'contracts_law', label: 'Verträge & Recht' },
  { value: 'insurance', label: 'Versicherungen' },
  { value: 'government_tax', label: 'Behörden & Steuern' },
  { value: 'employment', label: 'Personal' },
  { value: 'health', label: 'Gesundheit' },
  { value: 'access_it', label: 'Zugang & IT' },
  { value: 'other', label: 'Sonstiges' },
];

export const documentTypeAreaLabel = (area) => documentTypeAreas.find(item => item.value === area)?.label;
