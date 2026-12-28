# Hintergrundläufe sichtbar und steuerbar – Plan

Stand: 18.12.2026 · Status: **Etappe 1 umgesetzt (8a605a2), Etappe 2 umgesetzt (03604e1), Etappe 3 umgesetzt (18.12.2026)**
Ziel: Ich sehe als Nutzer jederzeit, **was PaperMind im Hintergrund tut, wann es
zuletzt lief, mit welchem Ergebnis und wann es wieder läuft** – und kann die
schweren Läufe zeitlich steuern, ohne mich durch technische Schalter zu kämpfen.
Ort: neuer Einstellungsreiter **„Hintergrund“** in der Gruppe SYSTEM (neben
Backup, Dienste, System), nur für Administratoren.

Vorarbeit: Nachtfenster für den „Stand der Dinge“ (18.12.2026,
`ollama.case_summary_schedule`, uncommittet). Dieser Plan verallgemeinert es.

## 1. Bestandsaufnahme

Quelle: `backend/app/worker/main.py` (`_main_loop_iteration`, Spuren-Dispatcher),
`ActivityIndicator.vue`, `SettingsDialog.vue`.

### 1.1 Läufe, die Nutzer interessieren

| # | Lauf | Auslöser heute | Last | Sichtbar heute | Einstellbar heute |
|---|---|---|---|---|---|
| 1 | **Dokumentverarbeitung** (OCR, Tags, Suchindex; Tabelle `jobs`) | Import | hoch (OCR) | Aktivität: nur laufend/fehlgeschlagen | Auto-OCR, Auto-Tagging (Import) |
| 2 | **Import-Voranalyse / Scan-Bereinigung** (`background_activity`) | Import, Scan | mittel | Aktivität | teilweise (Import/Texterkennung) |
| 3 | **Datensicherung** (`backup_runs`) | täglich, Standard 03:00 | mittel | Aktivität + Backup-Reiter | Uhrzeit, an/aus (Backup) |
| 4 | **Wissensaufbau** (`wiki_backfill_runs`, LLM) | vom Nutzer angestoßen, läuft „wenn frei“ | hoch (LLM) | Aktivität mit Pause | Wissen: automatisch kompilieren |
| 5 | **Stand der Dinge** (`case_file_summaries`, LLM) | nachts bzw. kurz nach Änderungen | hoch (LLM, 1–5 Min./Dossier auf dem Pi) | **nur Server-Log** | KI → Experte (seit 18.12.) |
| 6 | **OCR nachholen** (`_run_ocr_backfill`) | stündlich | hoch (OCR) | **nein** | an/aus (Texterkennung) |
| 7 | **Wissensprüfung** (`_run_wiki_lint`, `lint(fix=True)`) | täglich | gering (SQL) | **nein** – markiert unbelegte Fakten still als „veraltet“ | **nein** (nur Wiki ganz aus) |
| 8 | **Papierkorb leeren** (`_cleanup_expired_trash`) | stündlich | gering | **nein** | Aufbewahrungstage (Dokumente) |

Nicht im Hintergrund: **Mailabruf** (nur auf Klick), **Audioexport** (auf Anforderung,
bleibt in der Aktivität).

### 1.2 Reine Wartung (nur zusammengefasst zeigen, keine Schalter)

Verwaiste Jobs zurückholen (30 s), Speicher-Aufräumen gelöschter Nutzer (60 s),
alte PDF-Versionen (stündlich), Scan-Aufträge ablaufen lassen (30 s) und
aufräumen (6 h), Speicherprotokoll (15 min), Watchdog, Heartbeat.

### 1.3 Lücken

1. **Nur das Jetzt ist sichtbar.** Letzter Lauf, Ergebnis und nächster Termin
   stehen nirgends. Der Worker kennt die Zeitpunkte nur als `time.monotonic()` im
   Speicher – nach jedem Neustart laufen stündliche Läufe sofort wieder an.
2. **Vier Läufe sind unsichtbar** (5–8), darunter eine stille Datenänderung (7).
3. **Jeder Lauf hat eine eigene Zeitlogik** (stündlich, täglich, „wenn frei“,
   Nachtfenster), über drei Einstellungsreiter verteilt.

## 2. Leitideen

1. **Eine Zeile je Lauf, in Alltagssprache.** Name, ein Satz „was passiert“,
   Zustand, „zuletzt“, „als Nächstes“. Keine Intervalle in Sekunden, keine Spurnamen.
2. **Bedienung nur, wo sie etwas bewirkt.** „Jetzt ausführen“ und ein Zeitplan
   für schwere Läufe; alles andere ist Anzeige.
3. **Nichts doppelt.** Vorhandene Einstellungen (Backup-Uhrzeit, Auto-OCR,
   Papierkorb-Tage, Wiki an/aus) werden **verlinkt** („Einstellen →“ springt in den
   jeweiligen Reiter), nicht kopiert.
4. **Ein Nachtfenster für alle schweren Läufe** statt Einzelzeiten. Kollidiert
   es mit dem Backup, pausieren die Läufe während der Sicherung (geschieht heute
   schon über `controlled_futures`/Schreibsperre).
5. **Die Aktivitätsanzeige bleibt** für „läuft gerade“. Der neue Reiter beantwortet
   „was passierte wann, was kommt als Nächstes“.
6. **Datenschutz zwischen Nutzern:** Der Reiter ist admin-only und zeigt nur
   Zahlen („14 Dossiers aktualisiert“), keine Titel fremder Dokumente/Dossiers.
7. **Der Worker darf nie an der Protokollierung scheitern:** jedes Schreiben in
   `try/except`, Fehler nur ins Log.

## 3. Datenmodell (Migration 129)

```text
background_lanes                       – ein Eintrag je Lauf, vom Worker gepflegt
  key            varchar(40) PK        – case_summary, ocr_backfill, wiki_lint, trash, maintenance …
  state          varchar(16)           – idle | running | waiting | paused | failed
  last_started_at, last_finished_at  timestamptz
  last_status    varchar(16)           – ok | failed | skipped
  last_summary   jsonb                 – {"updated": 14} / {"deleted_documents": 3, …}
  last_error     text (gekürzt, ohne Pfade/Inhalte)
  next_due_at    timestamptz NULL      – vom Worker berechnet
  requested_at   timestamptz NULL      – „Jetzt ausführen“ (API setzt, Worker löscht)
  failures_in_row int

background_runs                        – Verlauf (Etappe 3)
  id uuid PK, lane_key, trigger (schedule|manual|event), started_at, finished_at,
  status, summary jsonb, error text
  – je Lauf max. 50 Einträge / 30 Tage, Aufräumen in der Wartung
```

- Keine RLS-Owner-Spalte: systemweite Daten, Zugriff nur über admin-only Router.
- Wartungs-Unterläufe schreiben **nur in `background_lanes`** (Sammeleintrag
  `maintenance`), Verlaufszeilen nur, wenn sie etwas getan haben (z. B. Jobs
  zurückgeholt) – sonst entstünden alle 30 s Zeilen.
- Ereignisgetriebene Läufe (1, 2, 4) brauchen keine neuen Daten: Der Reiter liest
  `jobs`, `background_activity` und `wiki_backfill_runs` direkt.
- Backup (3) liest `backup_runs` und `next_scheduled_slot()`.

## 4. Zeitplan-Einstellungen (Etappe 2)

Neuer Abschnitt `background` in den globalen Einstellungen:

```text
background.night_start_hour  = 1     (0–23)
background.night_end_hour    = 6     (0–23, Fenster darf über Mitternacht gehen)
background.night_skip_date   = null  (einmalig ausgesetztes Fenster: Tag, an dem es beginnt)
background.case_summary      = "night"     night | immediate | off
background.ocr_backfill      = "hourly"    hourly | night | off
background.wiki_backfill     = "immediate" immediate | night
background.wiki_lint         = "night"     night | off
background.wiki_lint_fix     = true        Fakten ohne Beleg automatisch als „veraltet“ markieren
```

- **Übernahme:** `ollama.case_summary_schedule` (Vorarbeit) wird beim Lesen nach
  `background.case_summary` übernommen; `documents.ocr_backfill_enabled = false`
  entspricht `ocr_backfill = "off"`. Die alten Schalter im KI- bzw.
  Texterkennungs-Reiter werden zu Links auf den neuen Reiter.
- Nachtfenster-Logik aus `case_file_summary.in_night_window` wandert in ein
  gemeinsames `app/services/background_schedule.py` (`in_window`, `next_window_start`,
  `next_due(lane, last_finished, settings, now)`).
- Intervalle zählen künftig ab `last_finished_at` aus der Datenbank, nicht ab
  Prozessstart → kein OCR-Ansturm nach jedem Neustart.

## 5. API

```text
GET   /api/system/background            → Liste aller Läufe (admin-only)
POST  /api/system/background/{key}/run  → „Jetzt ausführen“ (setzt requested_at)
GET   /api/system/background/{key}/runs → Verlauf (Etappe 3)
POST  /api/system/background/night-skip {skip} → laufendes bzw. nächstes Nachtfenster aussetzen/zurücknehmen
PATCH /api/settings  {background: …}    → Zeitpläne (bestehender Weg)
```

Antwort je Lauf (Texte serverseitig erzeugt, damit Worker und Oberfläche gleich reden):

```json
{
  "key": "case_summary", "label": "Stand der Dinge",
  "description": "Fasst Dossiers mit dem lokalen Wissensmodell zusammen.",
  "kind": "scheduled",
  "state": "waiting",
  "last": {"finished_at": "…", "status": "ok", "text": "14 Dossiers aktualisiert"},
  "next": {"at": "2026-12-19T01:00:00+01:00", "text": "heute Nacht ab 01:00"},
  "schedule": {"value": "night", "options": ["night", "immediate", "off"]},
  "settings_link": null,
  "can_run_now": true,
  "failures_in_row": 0
}
```

„Jetzt ausführen“ je Lauf:

| Lauf | Wirkung |
|---|---|
| Stand der Dinge | alle fälligen Dossiers einmal, ohne Nachtfenster |
| OCR nachholen | eine Charge sofort einreihen |
| Wissensprüfung | Prüfung sofort |
| Papierkorb leeren | abgelaufene Einträge sofort entfernen |
| Datensicherung | vorhandenen Weg „Jetzt sichern“ verwenden |
| Dokumentverarbeitung, Voranalyse, Wissensaufbau | kein Knopf (ereignisgetrieben bzw. schon in Aktivität steuerbar) |

Der Worker prüft `requested_at` in jeder Schleife mit einer einzigen kleinen
Abfrage (alle 5 s), sodass ein Klick spätestens nach wenigen Sekunden greift –
aber erst, wenn Dokumentarbeit frei ist (dieselben Regeln wie heute).

## 6. Oberfläche: Reiter „Hintergrund“

`frontend/src/components/BackgroundRunsPanel.vue`, eingebunden wie
`ServiceStatusPanel` (Kategorie `background`, Symbol `mdi-timeline-clock-outline`,
`adminOnly`). Aktualisiert sich alle 10 s, solange der Reiter offen ist.

```text
Hintergrund
Was PaperMind ohne dein Zutun erledigt.

Nachtfenster  [01:00] – [06:00]   Schwere KI- und OCR-Arbeit läuft bevorzugt nachts.

● Stand der Dinge                         [Nachts ▾]  ⋯
  Fasst Dossiers mit dem lokalen Wissensmodell zusammen.
  Zuletzt heute 02:36 · 14 Dossiers aktualisiert · Als Nächstes heute Nacht ab 01:00

● OCR nachholen                           [Stündlich ▾]  ⋯
  Macht Dokumente ohne Texterkennung durchsuchbar.
  Zuletzt vor 12 Min. · nichts zu tun · Als Nächstes in 48 Min.

● Datensicherung                          Einstellen →
  Zuletzt heute 03:00 · erfolgreich · Als Nächstes morgen 03:00

● Wissensprüfung                          [Nachts ▾]  ⋯
  Prüft, ob Fakten der Wissensbasis noch belegt sind.
  Zuletzt heute 01:02 · 2 Fakten als veraltet markiert

…

▸ Automatische Aufräumarbeiten · zuletzt vor 1 Min. · alles in Ordnung
```

- Lampe wie in „Dienste“: grün ok, blau läuft, grau wartet/aus, rot Fehler.
- ⋯-Menü: „Jetzt ausführen“, ab Etappe 3 „Verlauf anzeigen“.
- Fehler: Zeile zeigt den gekürzten Grund und „Erneut versuchen“; bei
  `failures_in_row ≥ 2` zusätzlich ein Hinweis auf der Übersichtsseite (Etappe 3).
- Reihenfolge: zuerst Läufe mit Fehler, dann laufende, dann nach „als Nächstes“.

## 7. Etappen

### Etappe 1 – Sehen (nur Anzeige)
- Migration 129 `background_lanes`.
- `app/services/background_lanes.py`: `started(key)`, `finished(key, status, summary, error, next_due)`,
  robust gegen DB-Fehler.
- Worker: Läufe 5–8 und die Wartung melden Start/Ende/Ergebnis; Intervalle zählen
  ab `last_finished_at` (DB) statt Prozessstart.
- Zusammenfassungen liefern Zahlen: `next_due`-Spur zählt aktualisierte Dossiers je
  Nacht, `_run_ocr_backfill` gibt `queued` zurück, `_cleanup_expired_trash` und
  `_run_wiki_lint` geben ihre Zähler zurück.
- `GET /api/system/background` (liest auch `jobs`, `background_activity`,
  `wiki_backfill_runs`, `backup_runs`).
- `BackgroundRunsPanel.vue` read-only mit Links in bestehende Reiter.
- Tests: Service-Unit-Tests (Fensterberechnung, Texte), Worker-Spurtests
  (Meldung bei Erfolg/Fehler, kein Abbruch bei DB-Fehler), Router admin-only,
  Frontend-Unit für Zeit-/Zustandstexte, Browser-Sichtprüfung.

### Etappe 2 – Steuern
- Einstellungsabschnitt `background` inkl. Übernahme der alten Schalter.
- `background_schedule.py`, alle schweren Läufe nutzen dasselbe Nachtfenster.
- „Jetzt ausführen“ (`requested_at`) für 5–8.
- Zeitplan-Auswahl und Nachtfenster im Reiter; alte Schalter werden Links.
- Schalter „Fakten ohne Beleg automatisch als veraltet markieren“ (`wiki_lint_fix`).

**Umsetzung Etappe 2 – Abweichungen vom Plan:**
- Keine Spalte `requested_at` und keine neue Migration: „Jetzt ausführen“ setzt den
  Zustand der Spur auf `requested` (nie während eines laufenden Laufs). So entsteht keine
  Migration parallel zur Sicherungs-Migration 130.
- Der Worker prüft alle 5 s mit einer Abfrage (`_check_lanes`), welche geplanten Läufe
  (Papierkorb, OCR nachholen, Wissensprüfung) fällig oder angefordert sind. Fälligkeit
  kommt aus `background_schedule.is_due` mit `last_finished_at` aus der Datenbank; die
  Prozess-Uhren und `_restore_lane_clocks` aus Etappe 1 entfallen.
- „Nachts“ heißt bei der Wissensprüfung einmal je Nachtfenster, bei „OCR nachholen“
  stündlich, aber nur im Fenster. Das Fenster darf über Mitternacht gehen.
- „Stand der Dinge“ hat zusätzlich „Nur auf Anforderung“ (`off`); „Jetzt ausführen“
  arbeitet alle geänderten Dossiers einmal ohne Zeitplan ab (`next_due(force=True)`).
- Der nächste Termin im Reiter wird aus den Einstellungen und dem letzten Ende berechnet,
  sodass ein Zeitplanwechsel sofort richtig angezeigt wird.
- Die Datensicherung nutzt für „Jetzt ausführen“ den vorhandenen Weg `/api/backup/run`.

### Etappe 3 – Verlauf und Warnungen
- `background_runs` + Aufräumen.
- „Verlauf anzeigen“ je Lauf (letzte 20).
- Hinweis auf der Übersichtsseite bei wiederholtem Fehlschlag (an `maybe_alert_stale`
  des Backups anlehnen).

**Umgesetzt (18.12.2026) – Abweichungen vom Plan:**
- Migration `131_background_runs` (ohne RLS, Rechte für App und Worker). Je Lauf
  bleiben die letzten 50 Einträge; aufgeräumt wird direkt beim Schreiben, keine
  zeitliche Grenze nötig.
- `background_lanes.finish` schreibt jeden Abschluss in den Verlauf, mit `trigger`
  `schedule` oder `manual` (aus „Jetzt ausführen“). „Stand der Dinge“ (`tally`)
  führt **eine Zeile je Runde** und aktualisiert sie, solange die Runde läuft.
  Die Runde gilt nur als fehlgeschlagen, wenn gar kein Dossier gelang.
- Der Herzschlag der Wartung schreibt keinen Verlauf (`history=False`), sonst entstünde
  jede Minute ein Eintrag.
- Den Wissensaufbau überträgt der Worker beim Abgleich aus `wiki_backfill_runs`.
  Ein bereits eingetragenes Lauf-Ende wird übersprungen.
- Die Datensicherung liest ihren Verlauf direkt aus `backup_runs`, ohne Kopie.
- Endpunkte: `GET /api/system/background/{key}/runs` (letzte 20) und
  `GET /api/system/background/warnings`. Beide sind wie der Reiter admin-only.
- Die Ergebnistexte entstehen in einer gemeinsamen `run_text`-Funktion, damit
  „Zuletzt …“ und der Verlauf gleich lauten.
- Warnschwelle **3 Fehlschläge in Folge** (statt 2). Ein einzelner Ollama-Aussetzer
  soll nicht gleich ein Banner erzeugen. Zusätzlich warnt die Übersicht, wenn die
  Wartung länger als die Stillstandsgrenze schweigt. Das Banner steht über dem Board
  und springt mit „Ansehen“ direkt in den Reiter „Hintergrund“.
- Beim dritten Fehlschlag geht einmalig ein Alarm über den vorhandenen
  Backup-Webhook (`BACKUP_ALERT_WEBHOOK_URL`, falls gesetzt). Der Versand läuft in
  einem Daemon-Thread, damit der Worker nicht wartet.
- Kein ⋯-Menü: Ein Textknopf „Verlauf“ neben „Jetzt ausführen“ klappt die Liste
  unter dem Lauf auf. Es ist immer nur ein Verlauf offen.

## 8. Risiken und Gegenmaßnahmen

| Risiko | Gegenmaßnahme |
|---|---|
| Protokollierung bremst oder stoppt den Worker | ein UPSERT je Lauf-Ende, alles in `try/except`, Wartung nur Sammeleintrag |
| Uhrzeit falsch | Container laufen mit `TZ=Europe/Berlin` (Prod-Compose), Speicherung in UTC |
| Doppelte Einstellungen verwirren | alte Schalter werden Links, eine Quelle der Wahrheit |
| Fremde Daten sichtbar | admin-only, nur Zählwerte |
| PROD-Deploy | Migration läuft beim Backend-Start; Deploy wie gewohnt über `deploy_pi.sh --prod` durch den Nutzer |

## 9. Offene Fragen

1. Soll die Wissensprüfung weiter **automatisch** korrigieren (Standard heute) oder
   nur melden? Vorschlag: weiter korrigieren, aber sichtbar machen und abschaltbar.
2. Nur Administratoren oder auch normale Nutzer? Vorschlag: Reiter admin-only,
   normale Nutzer behalten die Aktivitätsanzeige.
3. Nachtfenster 01–06 Uhr als Standard (Backup 03:00 liegt darin und pausiert die
   Läufe kurz) – passt das?
