# Bereich „Fakten“ im Dossier – Plan

Stand: 21.12.2026 · Status: **Etappe 1 umgesetzt (d7e7f64), Etappe 2 umgesetzt (37848fc), Nachtrag „Fakten entnehmen“ (1cbcff0, Abschnitt 9), Etappe 3 umgesetzt (4bb2306, Abschnitt 10)**

Ziel: Im Dossier sehe ich die **wichtigsten Fakten aller seiner Dokumente auf
einen Blick**: Beträge, Termine, Nummern, Vertragsinhalte. Jeder Fakt trägt
seinen Beleg mit, und ein Klick öffnet das Dokument an der richtigen Stelle.
Ausgewählte Fakten kann ich in eine eigene Notiz übernehmen.

Leitentscheidung: **Keine neue KI-Erzeugung.** Die Fakten kommen aus der
Wissensbasis (`wiki_claims`), die sie heute schon je Dokument entnimmt und
streng prüft. Hintergrund: Offene Punkte und Fristen aus „Stand der Dinge“
wurden am 19.12.2026 gestrichen, weil das 7B-Modell dort unzuverlässig war (55ae596).
Ebenfalls verworfen: KI-Notizen im Notizen-Tab. Sie würden ihn fluten, wären
bei Dokumentänderungen nicht eindeutig zuständig und kosteten einen zweiten Lauf je Dokument.

## 1. Bestandsaufnahme

### 1.1 Woher die Fakten kommen

- `WikiClaimExtractionService` (`wiki_extraction.py`) entnimmt beim Wissensaufbau
  (Hintergrundlauf „Wissensaufbau“) **bis zu 12 Aussagen je Dokument**. Bevorzugt
  werden Fristen, Vertragsdaten, Beträge, Referenznummern und Leistungsinhalte.
- Harte Regel: Jede Aussage ist ein **wörtliches Zitat** aus einem Text-Chunk.
  Der Code verwirft alles, was nicht exakt im Chunk steht, und
  `WikiTrustValidator` prüft das erneut. Gespeichert wird **das Zitat selbst** als
  `text`, nie eine Umformulierung der KI.
- Tabellen:
  - `wiki_claims`: `owner_id` (RLS), `text`, `subject` (KI-Stichwort,
    z. B. „Rechnungsnummer“, „Diagnose“), `predicate`, `confidence`,
    `valid_from`/`valid_to`, `status` (`active` | `stale` | `superseded` |
    `retracted` …) und `source_document_id`.
  - `wiki_claim_evidence`: `document_id`, `chunk_id`, `page_from`/`page_to`,
    `quote`, `quote_hash`, Offsets.
- Zwei Arten in derselben Tabelle:
  - `predicate = 'source_quote'`: von der KI entnommene Zitate. **Das sind die Fakten.**
  - `sender`, `recipient`, `document_date`, `document_type`, `amount`: aus den
    Metadaten erzeugt. Diese stehen ohnehin an jedem Dokument und werden **nicht** gezeigt.
- Veraltete Fakten pflegt die Wissensbasis selbst: Ändert sich ein Dokument,
  werden alte Aussagen `stale` oder `superseded`. Die tägliche Wissensprüfung
  markiert unbelegte Aussagen.
- Bestehende Aktion: `POST /api/wiki/claims/{id}/retract` zieht eine Aussage
  zurück und entfernt sie damit auch aus der Wissensbasis.

### 1.2 Lokale Stichprobe (19.12.2026)

- **Abdeckung:** 9 von 22 Dokumenten haben entnommene Fakten. Die übrigen hat der
  Wissensaufbau noch nicht ausgewertet. Auf PROD ist die Abdeckung unbekannt:
  Die Bridge erlaubt keine solche Abfrage. Der Nutzer sieht den Stand im Reiter
  „Hintergrund“ → „Wissensaufbau“.
- **Gute Treffer:**
  - „Bitte überweisen Sie den fälligen Betrag bis zum 14.05.2026 …“
  - „Diagnose: HWS-BWS-Syndrom“
  - „… ab dem 01.09.2026 auf unbestimmte Zeit die Aufgabe als Softwaretester …“
  - „… in die Entgeltgruppe E 12 / A 12 TV Dataport … eingruppiert“
- **Rauschen:**
  - „möglich“
  - „SEITE DREI (C)“ (confidence 0,5)
  - Floskeln wie „Alle übrigen Vereinbarungen … bleiben unverändert.“
- **OCR-Spuren:** „Angabeder“, „diesenPlätzen“. Weil es Zitate sind, bleiben sie
  unverändert, sind aber über den Beleg nachprüfbar.

Folgerung: Die Fakten sind **verlässlich belegt, aber nicht alle wichtig**. Der
Bereich braucht einen einfachen Filter gegen Rauschen und die Möglichkeit, Fakten auszublenden.

### 1.3 Dossier heute

- Reiter in `CaseFileDetail.vue`: Überblick · Chronologie · Dokumente ·
  Beteiligte · Notizen.
- Die Mitglieder eines Dossiers (Verknüpfungen und Regeln, ohne Ausschlüsse)
  liefert `case_file_rules.member_documents`.
- Notiz-Editor: Der Block `ocrQuote` hat schon `text`, `docId`, `docTitle` und `page`
  und passt damit genau für „In Notiz übernehmen“.

## 2. Leitideen

1. **Nur belegte Zitate.** Gezeigt werden nur `claim_type = 'fact'`,
   `predicate = 'source_quote'` und `status = 'active'`. Keine KI-Umformulierung,
   kein neuer Modelllauf.
2. **Wenig, aber wichtig.** Ein Rauschfilter läuft vor der Anzeige:
   - Mindestlänge (≥ 3 Wörter, ≥ 15 Zeichen).
   - `confidence ≥ 0,7` (fehlend zählt als bestanden).
   - Doppelte Zitate (normalisiert) erscheinen einmal, mit allen Belegen.
3. **Gruppiert ohne KI.** Die Art eines Fakts bestimmt der Code per Muster, nicht das Modell:
   - **Beträge:** `€`, `EUR`, `\d+,\d{2}`, „Betrag“.
   - **Termine & Fristen:** Datumsmuster TT.MM.JJJJ, Monatsnamen, `valid_from`/`valid_to`.
   - **Nummern & Kennungen:** Rechnungs-, Kunden-, Vertrags-, Aktenzeichen,
     IBAN, „Nr.“, längere Ziffernfolgen.
   - **Weitere Fakten:** alles andere, mit dem KI-Stichwort `subject` als kleine Überschrift.
4. **Immer aktuell ohne Speicher.** Die Fakten werden beim Lesen aus der
   Wissensbasis zusammengestellt. Es gibt keine Kopie und keinen Abgleich.
   Ausgeblendetes merkt sich das Dossier über einen stabilen Schlüssel.
5. **Ehrlich über Lücken.** Der Bereich zeigt, wie viele Dokumente des Dossiers
   schon ausgewertet sind („Aus 9 von 22 Dokumenten“), und bietet an, die
   übrigen auswerten zu lassen.

## 3. API

`GET /api/case-files/{id}/facts`: owner-scoped, nur Mitglieder des Dossiers.

```json
{
  "facts": [
    {
      "key": "<document_id>:<quote_hash>",
      "text": "Bitte überweisen Sie den fälligen Betrag bis zum 14.05.2026 …",
      "kind": "amount | date | reference | other",
      "subject": "Rechnungsnummer",
      "claim_id": "…",
      "document": {"id": "…", "title": "Rechnung 2026-04", "date": "2026-04-30"},
      "page": 1,
      "hidden": false
    }
  ],
  "coverage": {"documents": 22, "evaluated": 9, "pending": 13},
  "wiki_enabled": true
}
```

Reihenfolge innerhalb jeder Gruppe: zuerst die neueren Dokumente, im Dokument
nach Seite und Offset. Ein Fakt mit mehreren Arten (Betrag **und** Datum) landet
nach der Rangfolge Betrag → Termin → Nummer in genau einer Gruppe.

Etappe 2:
- `POST /api/case-files/{id}/facts/hidden` mit `{key}`.
- `DELETE /api/case-files/{id}/facts/hidden/{key}`.

Der Schlüssel `document_id:quote_hash` bleibt stabil, auch wenn die Wissensbasis
ein Dokument neu kompiliert und dabei neue Claim-IDs vergibt.

## 4. Oberfläche

### 4.1 Reiter „Fakten“ (zwischen Dokumente und Beteiligte)

- **Kopf:**
  - Umschalter **Nach Art | Nach Dokument** und ein Suchfeld.
  - Rechts die Abdeckung: „Aus 9 von 22 Dokumenten“, mit Info-Tooltip.
- **Gruppen** (Nach Art): Beträge · Termine & Fristen · Nummern & Kennungen ·
  Weitere Fakten. Jede Gruppe ist einklappbar und zeigt die Anzahl.
- **Faktzeile:**
  - Das Zitat in normaler Schrift, ohne Anführungszeichen-Deko.
  - Darunter ein Chip mit dem Dokumenttitel und gegebenenfalls „S. 2“.
    Der Chip öffnet die Vorschau, wie die anderen Dokumentklicks im Dossier.
    Wenn der Vorschaupfad es hergibt, springt sie dabei auf die Seite.
  - Beim Überfahren erscheinen rechts ein Auswahlkästchen und ein ⋯-Menü mit
    **Ausblenden** und **Als falsch melden**.
- **Nach Dokument:** eine Gruppe je Dokument (neueste zuerst), darin die Fakten
  in Textreihenfolge.
- **Leerzustände:**
  - Wissensbasis aus: „Fakten stammen aus der Wissensbasis. Sie ist
    ausgeschaltet“, mit Link zu den Einstellungen.
  - Nichts ausgewertet: „Die Dokumente dieses Dossiers wurden noch nicht
    ausgewertet“, mit dem Knopf „Jetzt auswerten“ (Etappe 3).
  - Alles gefiltert: „Keine wichtigen Fakten gefunden.“

### 4.2 Übernehmen in eine Notiz (Etappe 2)

- Wer Fakten ankreuzt, bekommt unten eine Leiste „3 Fakten ausgewählt –
  **In Notiz übernehmen**“.
- Das legt eine neue Notiz an, die mit dem Dossier verknüpft ist. Titel:
  „Fakten · <Dossier>“.
- Je Fakt entsteht ein `ocrQuote`-Block (`text`, `docId`, `docTitle`, `page`).
  Danach öffnet sich die Notiz.
- Damit liegt im Notizen-Tab genau das, was der Nutzer bewusst ausgewählt hat.

### 4.3 Überblick (Etappe 3)

- Unter „Stand der Dinge“ steht ein schmaler Block **„Wichtige Fakten“**.
  Er zeigt höchstens fünf Fakten: Beträge und Termine aus den neuesten Dokumenten.
- Darunter der Link „Alle Fakten“, der zum Reiter führt.
- Ohne Fakten fehlt der Block ganz, es gibt keinen Leerzustand.

## 5. Ausblenden und Melden

| Aktion | Wirkung | Speicher |
|---|---|---|
| **Ausblenden** (unwichtig) | Nur in diesem Dossier weg. Rückgängig über „Ausgeblendete anzeigen“ am Listenende. | Neue Tabelle `case_file_hidden_facts` (Migration 134) |
| **Als falsch melden** | Fakt wird in der Wissensbasis zurückgezogen und verschwindet überall. Vorher kommt eine Rückfrage. | bestehendes `POST /api/wiki/claims/{id}/retract` |

Migration 134 `case_file_hidden_facts`:
- Spalten: `owner_id`, `file_id` (FK, cascade), `fact_key` varchar(120), `created_at`.
- Primärschlüssel (`file_id`, `fact_key`).
- RLS über `app.owner_id`, GRANT an `papermind_app` und `papermind_worker`.

## 6. Etappen

### Etappe 1 – Sehen (ohne Migration)
- Backend:
  - `services/case_file_facts.py`: Abfrage über die Mitglieder des Dossiers,
    Rauschfilter, Einordnung nach Art, Abdeckung.
  - `GET …/facts`.
- Frontend:
  - Reiter „Fakten“ in `CaseFileDetail.vue`, Komponente `CaseFileFacts.vue`.
  - Umschalter Art/Dokument, Suche, Vorschau per Chip, Leerzustände.
- Tests:
  - Einordnung nach Art (Tabellentest mit den Stichproben aus 1.2).
  - Rauschfilter.
  - Nur Mitglieder des Dossiers, keine Metadaten-Claims, keine fremden Besitzer.
  - Status `stale` und `retracted` bleiben draußen.

### Etappe 2 – Kuratieren
- Migration 134, Ausblenden und Wiederherstellen, „Als falsch melden“.
- Auswahl und „In Notiz übernehmen“ (ocrQuote-Blöcke, Notiz mit dem Dossier verknüpft).

### Etappe 3 – Überblick und Lücken schließen
- Block „Wichtige Fakten“ im Überblick.
- „Jetzt auswerten“: stellt die noch nicht ausgewerteten Dokumente des Dossiers
  vorn in den Lauf „Fakten entnehmen“ (seit Abschnitt 9 nicht mehr der
  Wissensaufbau). Umsetzung siehe Abschnitt 10.

## 7. Risiken und Gegenmaßnahmen

| Risiko | Gegenmaßnahme |
|---|---|
| Floskeln und Rauschen | Mindestlänge, `confidence`-Schwelle, Ausblenden. Schwellen nach PROD-Sichtung nachjustieren. |
| Geringe Abdeckung auf PROD | Abdeckung sichtbar machen, „Jetzt auswerten“ (Etappe 3). Vor Etappe 1 den Stand im Reiter „Hintergrund“ ansehen. |
| OCR-Fehler im Zitat | Bleibt ein Zitat; der Beleg-Chip führt zur Originalseite. |
| Falsche Einordnung nach Art | Nur Gruppierung, kein Informationsverlust; Umschalter „Nach Dokument“ als Ausweg. |
| Wissensbasis ausgeschaltet | Eigener Leerzustand mit Link zur Einstellung. |
| Viele Dokumente (200+) | Eine SQL-Abfrage über `ix_wiki_claims_source_document`; Gruppen einklappbar. |

## 8. Offene Fragen

1. Schwelle für `confidence`: 0,7, oder erst einmal gar keine, damit wir
   auf PROD sehen, was herausfällt?
2. Soll „Stand der Dinge“ später die gefilterten Fakten als zusätzliche Quelle
   bekommen? Das würde ihm mehr belegte Daten liefern. Vorerst nicht: erst prüfen,
   ob der Bereich selbst trägt.

## 9. Nachtrag: leere Fakten auf PROD und der Lauf „Fakten entnehmen“

Befund (19.12.2026): Auf PROD zeigten alle Dossiers „Keine wichtigen Fakten
gefunden. Aus allen 19 Dokumenten wurden ausgewertet.“ Die Zitate entstehen nur
durch den KI-Schritt der Wissensbasis (`wiki_extraction.py`). Er lief mitten im
Wissensaufbau mit 90 s Zeitgrenze und bis zu 14.000 Zeichen in einem Aufruf –
auf dem Pi (nur CPU) zu langsam. Der Fehler wurde nur geloggt, die Quellseite
entstand ohne Zitate, und dank Idempotenz kam nie ein zweiter Versuch. Die
Abdeckung zählte Quellseiten und meldete deshalb „alle ausgewertet“.

Umsetzung:

- **Wissensaufbau ohne KI:** `WikiService.refresh_document` kompiliert nur noch
  die festen Angaben. Ein Neuaufbau ohne Zitate vergisst den Entnahme-Status,
  damit das Dokument wieder an die Reihe kommt.
- **Lauf „Fakten entnehmen“ (`wiki_quotes`):** eigene Worker-Spur, ein Dokument
  zur Zeit, nur wenn Dokumentarbeit, Wissensaufbau und „Stand der Dinge“ ruhen.
  Dossier-Dokumente zuerst. Zeitplan im Reiter „Hintergrund“: nachts (Standard),
  sobald frei oder nur auf Anforderung; „Jetzt ausführen“ übergeht Plan und
  Wartezeit.
- **Statusbuch** `wiki_quote_extractions` (Migration 135): ok / gescheitert mit
  Grund, Versuche, Modell, Texthash. Gescheiterte frühestens nach 6 Std. erneut,
  höchstens 3 Versuche je Text und Modell; ein Modellwechsel zählt neu.
  Vorhandene Zitate gelten bei der Migration als erledigt.
- **Kleinere Aufrufe:** Teile bis 4.000 Zeichen, kurze Chunk-IDs (C1 …), schlanke
  Antwort (nur Zitat, Gegenstand, Sicherheit), `num_ctx` 4096, mindestens 300 s
  je Teil. Das Modell soll die Bezeichnung mitzitieren („IBAN: …“ statt nur der
  Nummer), sonst fällt das Zitat durch den Rauschfilter.
- **Ehrlicher Reiter:** Abdeckung zählt nur Dokumente, die das Modell wirklich
  durchgesehen hat; Leertexte unterscheiden „KI aus“, „noch nicht ausgewertet
  (nachts 01:00–06:00 Uhr)“, „gescheitert (Grund)“ und „nichts gefunden“.

## 10. Etappe 3: Überblick und „Jetzt auswerten“ (21.12.2026)

- **Block „Wichtige Fakten“** im Überblick unter „Stand der Dinge“: höchstens fünf
  Fakten in Backend-Reihenfolge (neueste Dokumente zuerst). Beträge und Termine
  zuerst, Nummern füllen auf; „Weitere Fakten“ (oft Floskeln) bleiben dem Reiter
  vorbehalten. Ohne passende Fakten fehlt der Block. Klick öffnet die Vorschau auf
  der Belegseite, ←/→ blättern durch die Fakten des Blocks; „Alle Fakten“ wechselt
  zum Reiter.
- **„Jetzt auswerten“** (`POST /api/case-files/{id}/facts/evaluate`): legt für die
  offenen Dokumente des Dossiers Anforderungen in `wiki_quote_requests`
  (Migration 136, RLS) an. Ausgenommen sind Dokumente ohne Text und solche, deren
  aktueller Text schon ausgewertet ist; nach ausgeschöpften Versuchen kommen sie
  erneut dran. Ist die lokale KI aus, antwortet der Endpunkt mit 400 und dem Grund.
- **Worker – sofortiger Start:** Die Lane-Prüfung (alle 5 s) meldet, ob
  Anforderungen warten; „Fakten entnehmen“ startet dann innerhalb weniger
  Sekunden. Angeforderte Dokumente laufen außerhalb des Zeitplans und **neben**
  Dokumentarbeit und Wissensaufbau (der kein Sprachmodell mehr nutzt); dabei nimmt
  der Lauf nur angeforderte Dokumente. Vorrang behalten nur Sicherung/Wartung,
  „Stand der Dinge“ (dasselbe Modell) und ein schon laufendes Dokument. Weiterhin
  ein Dokument zur Zeit. Der Versuch löscht die Anforderung, auch wenn er scheitert.
- **Leerzustand wie die anderen Reiter:** Startseite mit Frage und Karten
  (`factsStart`): leeres Dossier → „Dokument zuordnen“ / „Automatisch füllen“;
  KI aus → „Lokale KI einrichten“ bzw. „Wissen einschalten“; noch nicht
  ausgewertet oder nichts gefunden → „Jetzt auswerten“ / „Zeitplan ansehen“.
- **Fortschritt:** Solange Dokumente angefordert sind, liefert `GET …/facts` ein
  Feld `progress`: erledigt/gesamt, Stand je Dokument (läuft seit … / wartet /
  n Fakten / gescheitert), Restzeit aus dem Mittel der letzten zehn Entnahmen
  (`wiki_quote_extractions.duration_seconds`, das laufende Dokument anteilig) und,
  wenn gerade nichts aus dem Dossier läuft, woran der Lauf wartet: startet gleich,
  Datensicherung, „Stand der Dinge“, anderes Dokument – oder `stalled`, wenn der
  Worker die Anforderung nach 90 s noch nicht übernommen hat (Warnhinweis).
  `wiki_quote_requests.started_at` markiert das laufende Dokument (älter als
  2 Std. gilt als abgebrochen). Angezeigt im Leerzustand und als Karte über den Fakten.
- **Reiter vereinfacht:** Umschalter „Nach Art | Nach Dokument“ entfernt (nur noch
  nach Art); während der Auswertung entfällt die Abdeckung rechts, die
  Fortschrittskarte zeigt den Stand. Größere Abstände zwischen den Faktkarten.
- **Reiter:** Knopf „Jetzt auswerten“ auch neben der Abdeckung,
  solange offene, nicht angeforderte Dokumente da sind. Während Anforderungen
  warten, zeigt die Abdeckung einen kleinen Spinner, und der Reiter lädt alle 20 s
  still nach (nicht bei verborgenem Tab).

## 11. Steckbrief und „Das Wichtigste“ (21.12.2026)

Rückmeldung: Die Fakten waren eine Textwand aus OCR-Zitaten (Lesefehler, Doppelungen,
Wert doppelt als Pille und im Zitat), schlecht fokussiert. Kartenwand und Tabelle wurden
verworfen; umgesetzt sind zwei Schritte.

**Bezeichnungen aus der KI (Anweisung `source-claims-v4`, Migration 137).** Die Entnahme
liefert je Fakt zusätzlich `label` (höchstens vier Wörter, ohne Ziffern; neue Spalte
`wiki_claims.label`) und `value` (in `object_text`, nur wenn er ohne Leerzeichen verglichen
wörtlich im Zitat steht). Das Zitat bleibt unverändert der Beleg. Gleiche Bezeichnung mit
gleichem Wert wird zu einem Fakt mit mehreren Belegen, Nullbeträge fallen weg.
`wiki_quote_extractions.prompt_version` macht Dokumente mit älterer Anweisung wieder offen
(Hintergrund und „Jetzt auswerten“); bis dahin leitet die Ansicht Bezeichnung und Wert
aus dem Zitat ab (`factDisplay`). Die Ansicht ist eine Wertliste: Bezeichnung klein, Wert
fett, Zitat und Quelle auf Klick. Die Auswahl mehrerer Fakten entfällt; „In Notiz
übernehmen“ gibt es je Fakt im ⋯-Menü.

**„Das Wichtigste“ (Migration 138 `case_file_digests`).** Die lokale KI liest die
sichtbaren Fakten (Kürzel F1 …, Beträge/Termine/Kennungen zuerst, höchstens ~12 000 Zeichen)
und liefert einen Kernsatz, höchstens vier Kennzahlen (Bezeichnung, Wert, kurze Einordnung)
und höchstens drei Hinweise. Geprüft wird hart (`case_file_digest.resolve`): Jede Kennzahl
verweist auf einen Fakt und ihr Wert steht dort; jede Zahl in Kernsatz, Einordnung oder
Hinweis steht in einem Fakt; sonst fällt das Element weg. Gespeichert wird der
Fakt-Schlüssel, so verschwinden Kennzahlen ausgeblendeter Fakten sofort. Erstellt wird im
Lauf „Stand der Dinge“ (gleicher Zeitplan, gleiches Wissensmodell, nach den
Zusammenfassungen) bei geänderten Fakten oder Modellwechsel, sofort über „Jetzt auswerten“.
Das Band steht oben im Fakten-Reiter und ersetzt im Überblick den Block „Wichtige Fakten“.
