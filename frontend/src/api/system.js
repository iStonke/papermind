import { apiGet, apiPost } from './client.js';

/** GET /api/system/status – Hardware-/Systemstatus des Hosts (Raspberry Pi) */
export const getSystemStatus = () => apiGet('/api/system/status');

/** GET /api/system/services – Status der PaperMind-Dienste */
export const getServiceStatus = () => apiGet('/api/system/services');

/** POST /api/system/services/{service}/actions/{action} – Dienst testen/steuern */
export const runServiceAction = (serviceKey, action) =>
  apiPost(`/api/system/services/${encodeURIComponent(serviceKey)}/actions/${encodeURIComponent(action)}`, {});

/** POST /api/system/power – Host herunterfahren ("poweroff") oder neu starten ("reboot") */
export const triggerPowerAction = (action) => apiPost('/api/system/power', { action });

/** GET /api/system/background – Hintergrundläufe: Zustand, letzter und nächster Lauf */
export const getBackgroundOverview = () => apiGet('/api/system/background');

/** POST /api/system/background/{key}/run – Hintergrundlauf „Jetzt ausführen“; liefert die Übersicht */
export const runBackgroundLane = (key) => apiPost(`/api/system/background/${encodeURIComponent(key)}/run`, {});

/** POST /api/system/background/night-skip – laufendes bzw. nächstes Nachtfenster aussetzen (oder zurücknehmen); liefert die Übersicht */
export const setNightSkip = (skip) => apiPost('/api/system/background/night-skip', { skip });

/** GET /api/system/background/{key}/runs – die letzten Läufe eines Hintergrundlaufs */
export const getBackgroundHistory = (key) => apiGet(`/api/system/background/${encodeURIComponent(key)}/runs`);

/** GET /api/system/background/warnings – wiederholt fehlgeschlagene Läufe (Hinweis auf der Übersicht) */
export const getBackgroundWarnings = () => apiGet('/api/system/background/warnings');
