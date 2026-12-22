# Fakten-Reiter als KI-Briefing mit Quellenfluss – Plan

Stand: 21.12.2026 · Vorgänger: `dossier-fakten-plan.md` (Etappen 1–3, Steckbrief, „Das Wichtigste“)

> **Geändert am 22.12.2026 – Oberfläche ist jetzt ein Steckbrief.** Quellenfluss, Stufenleiste,
> Themenabsätze und die Seitenleiste „Alle Einzelbelege“ sind entfallen; sie waren zu
> unübersichtlich. Der Reiter zeigt Überschrift (`headline`) und alle Fakten als Bezeichnung und
> Wert, gruppiert nach den Themen der Auswertung (`sections[].fact_keys`); der Beleg klappt unter
> dem Wert auf, ein laufender Durchgang erscheint als eine Zeile. Backend und Kernwerte im
> Überblick sind unverändert. Die Abschnitte zur Oberfläche unten beschreiben den alten Stand.

## 1. Ziel

Der Reiter „Fakten“ wird zu einem **Briefing**: sauber formulierte KI-Texte stehen im
Mittelpunkt, die einzelnen Fakten treten als Belege in den Hintergrund. Der Weg dorthin ist
sichtbar und animiert, das Ergebnis zeigt grafisch, woher jedes Thema stammt.

Leitsätze:

1. **Text vor Liste.** Kernsatz und drei bis fünf Themenabsätze tragen den Reiter. Die
   Einzelfakten sind nur noch Belege hinter Werten im Text und in einer Seitenleiste.
2. **Nur Geprüftes erscheint.** Jeder Satz verweist auf seine Fakten und wird vor der Anzeige
   geprüft. Was durchfällt, erscheint nicht als Text, sondern sichtbar als „verworfen“ mit Grund.
3. **Animation zeigt echten Zustand.** Stufen, Zähler, wandernde Punkte und entstehender Text
   folgen dem Stand auf dem Server, nichts ist Theater. Der Stand überlebt Neuladen und
   Wegnavigieren.
4. **Ruhe nach der Arbeit.** Läuft nichts, steht die Grafik still; Bewegung nur beim Überfahren.
   `prefers-reduced-motion` schaltet alle Animationen ab.
5. **Nur lokales Modell**, wie beim „Stand der Dinge“.

## 2. Aufbau des Reiters

```
┌ Auswertung ─────────────────────────────── aus 19 Belegen · 21.12. · Neu auswerten ┐
│  Quellenfluss:  Dokumente ──▶ ┆ Prüfung ┆ ──▶ Themen                                  │
│  (Linienstärke = belegte Aussagen; rote Punkte = verworfen)                          │
├──────────────────────────────────────────────────────────────────────────────────────┤
│  Kernsatz (Serifenschrift, 1–2 Sätze)                                                │
│  ── Kosten ──   Absatz mit ⋯419,10 €⋯ (Klick → Zitat, Dokument, Seite)               │
│  ── Fristen ──  Absatz …                                                             │
│  ── Fahrzeug ── Absatz …                                                             │
│  3 Dokumente · 19 belegt · 2 verworfen · qwen2.5:7b          Alle Einzelbelege ▸    │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

- **Quellenfluss** (SVG): links Dokumente (Titel, Datum, Anzahl Aussagen), Mitte die
  gestrichelte Prüflinie, rechts die Themen. Kurven je Dokument→Thema, Stärke nach Anzahl
  belegter Fakten. Überfahren eines Themas (in Grafik oder Text) hebt Kurven und Absatz
  hervor, ebenso umgekehrt ein Dokument. Mehr als sechs Dokumente: die sechs stärksten
  einzeln, der Rest als „weitere n Dokumente“.
- **Kernsatz** in `--pm`-Serifenstil, darunter die **Themenabsätze** mit Symbol und Titel.
- **Werte im Text** sind gepunktet unterstrichen; Klick öffnet ein kleines Belegfeld (Zitat,
  Dokument, Seite, „Im Dokument öffnen“ → bestehende Vorschau auf der Zitatseite).
- **„Alle Einzelbelege“** öffnet eine Seitenleiste mit der heutigen Wertliste
  (`CaseFileFacts.vue`), einschließlich Ausblenden, Melden, In Notiz übernehmen, Suche.
- **Leerzustand** wie die anderen Reiter: kurze Einladung + „Jetzt auswerten“.
- **Überblick:** statt des Bands „Das Wichtigste“ nur der Kernsatz mit Link „Zum Briefing“.

### Während der Auswertung

- Vier Stufen mit echten Zahlen: **Lesen** (Dokumente ausgewertet / gesamt), **Entnehmen**
  (Aussagen), **Prüfen** (belegt / verworfen), **Schreiben** (Thema k von n).
- Im Quellenfluss wandern Punkte von Dokumenten zu Themen; verworfene bleiben rot an der
  Prüflinie hängen und verblassen. Klick auf den Zähler „verworfen“ listet Satz/Aussage + Grund
  („Zahl 838,20 € steht in keinem Beleg“, „Nullbetrag“, „doppelt“).
- Fertig geprüfte Sätze erscheinen im jeweiligen Absatz und „schreiben sich“ clientseitig
  Zeichen für Zeichen hinein. Ungeprüfter Rohtext des Modells wird nie angezeigt.
- Ein vorhandenes älteres Briefing bleibt bis zum Abschluss lesbar (gedimmt mit Hinweis
  „wird neu ausgewertet“); bei Fehlern bleibt es stehen, der Fehler erscheint als Zeile.

## 3. Erzeugung (Backend)

Neuer Dienst `case_file_briefing.py`, ersetzt `case_file_digest.py`. Mehrere kleine Aufrufe
statt eines großen: bessere Texte mit kleinen Modellen und natürliche Fortschrittsschritte.

**Themen-Kategorien (fest, KI wählt passende):**

| Schlüssel  | Standardtitel           | typischer Inhalt                       |
|------------|-------------------------|----------------------------------------|
| `subject`  | Worum es geht           | Gegenstand (Fahrzeug, Wohnung, Vertrag)|
| `costs`    | Kosten und Zahlungen    | Beträge, Beiträge, Zahlungsweise       |
| `deadlines`| Fristen und Termine     | Kündigungsfristen, Fälligkeiten, Daten |
| `terms`    | Leistungen und Bedingungen | Umfang, Deckung, Selbstbeteiligung  |
| `parties`  | Beteiligte und Kontakt  | Anbieter, Ansprechpartner, Kontakt     |
| `ids`      | Nummern und Kennungen   | Kunden-, Vertrags-, Kennzeichen, IBAN  |

Die KI darf je Kategorie einen eigenen kurzen Titel vorschlagen (≤ 3 Wörter, ohne Ziffern,
z. B. „Fahrzeug“ für `subject`); sonst gilt der Standardtitel. Kategorien mit weniger als
zwei Fakten entfallen, höchstens fünf Themen.

**Schritte:**

1. **Zuordnen** – ein Aufruf: Faktenliste `F1…Fn` (Bezeichnung, Wert, gekürztes Zitat) →
   `{"F1": "costs", …}` + Titelvorschläge. Rückfall ohne KI je Fakt über `kind`
   (amount→costs, date→deadlines, reference→ids, sonst subject). Unbekannte Codes/Kategorien
   werden ignoriert.
2. **Schreiben je Thema** – ein Aufruf pro Thema, nur mit dessen Fakten im Prompt (kleiner
   Kontext, schneller auf dem Pi). Antwort: `{"sentences": [{"text": "…", "facts": ["F3"]}]}`,
   2–4 Sätze. Prüfung **je Satz**:
   - mindestens ein zitierter Code gehört zum Thema (sonst „verweist auf keinen Beleg“);
   - jede Ziffer und ausgeschriebene Zahl steht in einem Fakt des Themas (kleine Modelle
     zitieren oft den Nachbarfakt; erfundene Zahlen fallen trotzdem heraus);
   - Codes werden aus dem Text entfernt, Länge begrenzt.
   Durchgefallene Sätze landen mit Grund in `rejected`.
3. **Werte markieren** – deterministisch, ohne KI: Wo ein Satz den Wert (`value`) oder den
   erkannten Kernwert eines zitierten Fakts wörtlich enthält, entsteht ein Beleg-Anker
   `{start, end, fact_key}`.
4. **Kernsatz** – ein Aufruf aus den geprüften Themensätzen (nicht aus den Rohfakten);
   jede Zahl muss in diesen Sätzen stehen, sonst entfällt der Kernsatz.

Höchstens 2 + 5 Aufrufe. Ergebnis ohne einen einzigen geprüften Satz gilt als Fehlschlag
(älteres Briefing bleibt).

**Prüfen-Zähler** stammen aus echten Quellen: Filter in `case_file_facts.collect`
(Nullbetrag, Mindestvertrauen, zusammengeführte Doppelte – dort künftig mitgezählt je
Dokument) und verworfene Sätze aus Schritt 2. Ob sich auch Ablehnungen des
Wissensbasis-Validators (Zitat nicht wörtlich gefunden) je Dokument zählen lassen, wird in
Etappe 1 geprüft; sonst erscheinen sie nicht.

## 4. Speicherung und Ablauf

Migration **139** `case_file_briefings` (ersetzt `case_file_digests`, das in derselben
Migration entfernt wird – 138 ist auf PROD noch nicht ausgerollt, die Tabelle hat dort also
keine Daten):

| Spalte              | Inhalt                                                        |
|---------------------|---------------------------------------------------------------|
| `file_id` PK, `owner_id` | FK `(owner_id, file_id)` → case_files, CASCADE, RLS, GRANT |
| `content` jsonb     | fertiges Briefing: `headline`, `sections[{key,title,sentences[{text,fact_keys,anchors}]}]`, `rejected[]`, `flow` |
| `draft` jsonb       | Zwischenstand des laufenden Durchgangs (gleiche Form)        |
| `status`            | `idle` · `requested` · `running` · `failed`                  |
| `stage`             | `assign` · `write` · `headline`                              |
| `progress` jsonb    | `{section: k, sections: n}`                                   |
| `error` text        | letzte Fehlermeldung (kurz, ohne Interna)                    |
| `source_fingerprint`, `fact_count`, `model`, `created_at`, `requested_at`, `heartbeat_at` | wie bisher + Lauf-Zeitstempel |

- Erzeugt **immer im Worker** (Lauf „Stand der Dinge“, `kind="briefing"`), auch bei
  „Jetzt auswerten“: der Knopf setzt `status='requested'`, der Worker zieht angeforderte
  Dossiers vor (wie `state requested` bei den Hintergrundläufen). Kein langer HTTP-Aufruf,
  Wegnavigieren bricht nichts ab.
- Nach jedem Schritt/Satz schreibt der Worker `draft`/`progress`/`heartbeat_at` und committet.
  Hängt ein Lauf (Heartbeat älter als Frist), gilt er als fehlgeschlagen und wird neu angefordert
  (bestehende Job-Fristen-Logik als Vorbild).
- Neu ausgewertet wird bei geänderten Fakten (Fingerprint), Modellwechsel oder nach einer
  Woche – wie bisher beim Digest.

## 5. API

- `GET /case-files/{id}/briefing` →
  `{briefing, status, stage, progress, draft, error, stale, can_generate, pipeline, flow}`
  - `pipeline`: `{documents: {done, total}, statements, verified, rejected}` (Lesen/Entnehmen
    aus dem bestehenden Fakten-Fortschritt, Prüfen aus Briefing + Filtern).
  - `flow`: `{documents: [{id, title, date, statements, rejected}], links: [{document_id,
    section, count}]}` – aus Fakt-Quellen × Themenzuordnung berechnet.
  - Belege werden wie heute aufgelöst; ausgeblendete Fakten verlieren ihre Anker und Sätze,
    die nur auf ausgeblendeten Fakten beruhen, verschwinden sofort; das Briefing gilt dann als
    veraltet.
- `POST /case-files/{id}/briefing` → fordert an, antwortet sofort mit dem Zustand.
- Während `requested/running` fragt die Oberfläche alle 1,5 s ab (sichtbare Seite), sonst
  nicht. Kein SSE (bekannter Hänger von `uvicorn --reload` bei offenen Streams).

Entfallen: `GET/POST /digest`, `case_file_digest.py`, `CaseFileDigest.vue`.

## 6. Oberfläche (Frontend)

| Datei                        | Aufgabe                                                     |
|------------------------------|-------------------------------------------------------------|
| `CaseFileBriefing.vue`       | Reiterinhalt, Laden/Abfragen, Zustände                      |
| `BriefingFlow.vue`           | Quellenfluss-SVG, Hover-Kopplung, Partikel                  |
| `BriefingStages.vue`         | vier Stufen mit Zählern                                     |
| `BriefingSection.vue`        | Absatz mit Ankern, Belegfeld, Schreib-Animation neuer Sätze |
| `utils/caseFileBriefing.js`  | reine Funktionen: Anker → Textteile, Flow-Layout (Kurven, Stärken, Bündelung „weitere“), Diff alter/neuer Sätze für die Animation |

- Kurven als Bézier-Pfade aus einer reinen Layoutfunktion (testbar mit `node --test`).
  Partikel über `requestAnimationFrame` + `getPointAtLength`, Anzahl an `draft`-Fortschritt
  gekoppelt, pausiert bei verborgenem Tab; keine CSS-Mehrspalten, keine Transforms in
  Mehrspalten (Chromium-Verschwinden).
- Farben nur aus `--pm-*`/`--v-theme-*`; Türkis bleibt Zustandsfarbe (Kontur-Schema), rot nur
  für Verworfenes. Neue mdi-Symbole in `plugins/mdiIcons.js` registrieren.
- Seitenleiste „Alle Einzelbelege“ nutzt `CaseFileFacts.vue` unverändert weiter.

## 7. Etappen

**Etappe 1 – Briefing ohne Animation (nutzbar).**
Migration 139, `case_file_briefing.py` (Zuordnen, Schreiben je Thema, Satzprüfung, Anker,
Kernsatz), Worker-Lauf mit `requested`, API, Rückbau Digest. Frontend: Kernsatz +
Themenabsätze mit Belegfeld, Leerzustand, „Neu auswerten“ mit einfacher Statuszeile,
Seitenleiste „Alle Einzelbelege“, Überblick nur Kernsatz. Tests: Satzprüfung, Zuordnung mit
Rückfall, Anker, Integration Lauf→Lesen, Ausblenden, Besitzertrennung, Worker-Vorrang
angeforderter Dossiers. Live-Prüfung mit lokalem Modell; Laufzeit je Thema messen.

**Etappe 2 – Quellenfluss.**
`flow` in der API, `BriefingFlow.vue` statisch mit Linienstärken, Bündelung, Hover-Kopplung
Grafik ↔ Text, Dokumentklick öffnet Vorschau. Layout-Tests.

**Etappe 3 – Transparenter Ablauf.**
`pipeline`/`draft`/`rejected` in der Oberfläche: vier Stufen, Partikel inkl. verworfener,
Satz-für-Satz-Erscheinen mit Schreibanimation, Liste „verworfen“ mit Gründen, altes Briefing
gedimmt während des Laufs, reduzierte Bewegung. Zählung der Filter je Dokument in
`case_file_facts.collect`.

Nach jeder Etappe: Unit-Tests, Build, volle Backend-Suite, Live-Sichtprüfung auf 5179 mit
temporärem Test-Admin, Commit nach Freigabe.

## 8. Risiken

| Risiko | Gegenmaßnahme |
|--------|---------------|
| Laufzeit auf dem Pi (7B, bis 7 Aufrufe → grob 5–15 min) | kleine Prompts je Thema, `num_ctx` knapp, Fortschritt sichtbar, Lauf im Worker unabhängig von der Seite; in Etappe 1 messen |
| Kleines Modell schreibt hölzern oder verweist falsch | Thema einzeln, Beispiele im Prompt, Satzprüfung; schlechte Sätze fallen weg statt zu stören |
| Zu wenig übrig nach Prüfung (leere Themen) | Themen ohne geprüften Satz entfallen; ganz leer → älteres Briefing bleibt, Hinweis |
| Grafik bei vielen Dokumenten unruhig | Bündelung ab sechs Dokumenten, Kurven halbtransparent |
| Animation als Selbstzweck | nur während eines Laufs, an echte Zähler gebunden, reduzierte Bewegung respektiert |
| Lane-Stau mit „Stand der Dinge“ | angeforderte Briefings vor geplanten Zusammenfassungen; ein Lauf zur Zeit wie bisher |

## 9. Offene Fragen

1. Passt die Kategorienliste (Abschnitt 3), oder fehlen typische Themen (z. B. „Gesundheit“,
   „Steuern“)?
2. Überblick: nur Kernsatz mit Link – oder zusätzlich ein Mini-Quellenfluss?
3. Darf „Neu auswerten“ einen laufenden Durchgang abbrechen und neu starten, oder wird die
   Anforderung nur vorgemerkt?

## 10. Umsetzung Etappe 1 (21.12.2026)

Umgesetzt wie geplant: `case_file_briefing.py`, Migration 139, Worker-Spur mit Anforderungen
(Abfrage alle 5 s, verwaiste Läufe → `failed`), `GET/POST /case-files/{id}/briefing`,
`CaseFileBriefing.vue` mit Belegfeld je Anker, Seitenleiste „Alle Einzelbelege“ (sticky neben
dem Briefing, unter 1100 px darunter), Kernsatz-Karte im Überblick. Während eines Durchgangs
ohne älteres Briefing erscheinen die geprüften Sätze bereits Thema für Thema.
Hinweis: Manuelle Anforderungen für „Fakten entnehmen“ laufen inzwischen nur im Nachtfenster;
ein Briefing mit noch offenen Dokumenten wartet entsprechend und zeigt das an.


### Umsetzung Etappe 2

- `flow` in GET /briefing (`flow_of`): Dokumente nach Datum mit Anzahl beitragender Fakten,
  Verbindungen Dokument→Thema mit Anzahl verschiedener Fakten. Themen speichern dafür ihre
  zugeordneten `fact_keys`; ältere Briefings fallen auf die zitierten Fakten zurück.
- `BriefingFlow.vue` über dem Kernsatz: wird an der echten Spaltenbreite (460–900 px) neu
  gelegt statt skaliert, damit die Schrift gleich groß bleibt. Ab sieben Dokumenten die fünf
  stärksten einzeln, der Rest als „weitere n Dokumente“ (gestrichelt, nicht klickbar).
- Hover-Kopplung in beide Richtungen; Dokumentklick (auch Tastatur) öffnet die Vorschau.
- Überblick bleibt beim Kernsatz (kein Mini-Quellenfluss).

### Umsetzung Etappe 3

- Zählung der Vorprüfung (`screen`: Aussagen, unbrauchbar, doppelt, ausgeblendet, Fakten)
  im Briefing-Dienst statt in `case_file_facts.collect` – einmal je Durchgang, steht schon
  während des Zuordnens im Zwischenstand. Während eines Laufs zeigt `flow` die neuen Themen.
- `BriefingStages.vue`: Lesen → Entnehmen → Prüfen → Schreiben mit echten Zahlen; laufende
  Stufe pulsiert, darunter die Beschreibung des Schritts. Nach dem Lauf ruhige Kette als
  Zusammenfassung; „n verworfen“ klappt die Liste mit Satz und Grund auf.
- Partikel im Quellenfluss (`requestAnimationFrame` + `getPointAtLength`, direkt im DOM):
  Punkte fließen zum Thema, das gerade geschrieben wird; jeder neu verworfene Satz schickt
  einen roten Punkt, der an der Prüflinie hängen bleibt und verblasst. Ruht ohne Lauf.
- Neue geprüfte Sätze tippen sich nacheinander hinein (nur, was während des Besuchs dazukommt);
  ein fertiges Thema ohne bestandenen Satz sagt das, statt weiter zu schimmern.
- `prefers-reduced-motion`: keine Partikel, kein Tippen, kein Pulsieren.
