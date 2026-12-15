# Mail-Import – Konzept: Karten entrümpeln

Stand: 15.12.2026 · Status: **Phase 1 und 2 umgesetzt (15.12.2026, uncommittet)**, Phase 3 offen
Entscheidung: **Bei Karten bleiben und sie entrümpeln.** Kein Master-Detail-Layout, keine
Verbreiterung des Import-Dialogs.
Betrifft: `frontend/src/components/MailInbox.vue`, `utils/mailStatus.js`,
`composables/useMailPreviews.js`, Fußleiste in `ImportStagingDialog.vue`.

## 1. Ausgangslage – was heute hakt

| # | Beobachtung | Folge |
|---|---|---|
| 1 | **Eine Karte je PDF statt je Mail.** Eine Mail mit 2 Anhängen erscheint als zwei fast identische Karten („PDF 1 von 2“). | Die Liste wirkt doppelt so lang, und man muss Unterschiede suchen. |
| 2 | **Der Dateiname steckt hinter einem Aufklapper** („Dateiname“). | Das wichtigste Unterscheidungsmerkmal braucht einen Klick. |
| 3 | **Fünf Tabs, die sich überschneiden.** „Neu“ ⊂ „Offen“, „Alle“ = Offen + Erledigt; drei Tabs zeigen meist 0. | Viel Rauschen, unklare Logik. |
| 4 | **Ordner-Label in jeder Karte** („Online“), auch wenn nur ein Ordner aktiv ist. | Eine Zeile mit wenig Informationsgehalt. |
| 5 | **Vorschau und Ignorieren nur im ⋯-Menü.** | Häufige Aktionen sind schwer zu finden. |
| 6 | **Checkbox rechts weit weg vom Inhalt**, Karte selbst nicht klar als klickbar erkennbar. | Unsicher, was ein Klick auslöst. |
| 7 | **„In die Vorschau“ ist ohne Erklärung deaktiviert.** | Nicht klar, dass man erst etwas auswählen muss. |
| 8 | **Hinweis „Mehrere PDFs werden zu einem Dokument zusammengeführt“** ist falsch: `addPickedFiles` ruft `addFilesToStaging` ohne Optionen auf, jede Datei wird also ein eigenes Dokument (verifiziert 15.12.2026, `ImportStagingDialog.vue`). | Der Text verunsichert ohne Grund. |
| 9 | **„Mailstatus eingeschränkt · Details“** als unscheinbarer Link am Fuß. | Die Folge (Ignorieren und Neu-Markierung gehen nicht) bleibt unklar. |
| 10 | **„Ältere E-Mails prüfen“** als Button, ohne Angabe, wie weit geladen wurde. | Unklar, ob die Liste vollständig ist. |

## 2. Leitidee

> **Eine Mail, eine Karte. Jede Zeile auf der Karte verdient ihren Platz.**

Gleiche Dialogbreite (≈ 780 px Inhalt), gleiche Kartenmetapher, aber mit weniger
Wiederholung, weniger Rahmen, sichtbaren Dateinamen und den häufigen Aktionen direkt
an der Karte.

## 3. Aufbau

```
┌ Kopf: ← Importieren · Mail-Inbox · iCloud      geprüft bis 03.11.  ✕┐
├ 🔍 Absender, Betreff oder Dateiname     [Offen 79 | Erledigt] (Ordner▾)
├ Hinweisband (nur bei Problemen)                                    ┤
│ NEU SEIT DEINEM LETZTEN BESUCH · 1                                 │
│ ┌──────────────────────────────────────────────────────────────┐   │
│ │ ▯  ● Project Camper                              vor 4 Tagen │   │
│ │    Rechnung (Bestellung 000103013) und Versandbestätigung    │   │
│ │    ───────────────────────────────────────────────────────── │   │
│ │    ☑ 📄 Rechnung_103013.pdf            2 S. · 184 KB   👁   │   │
│ │    ☐ 📄 Lieferschein.pdf               1 S. ·  62 KB   👁   │   │
│ └──────────────────────────────────────────────────────────────┘   │
│ NOVEMBER 2026 · 3                                                  │
│ ┌──────────────────────────────────────────────────────────────┐   │
│ │ ▯  NATURSTROM AG                                    26. Nov  │   │
│ │    2432596-1 (Strom): Preisanpassung                         │   │
│ │    ☑ 📄 Preisblatt_2027.pdf            2 S. · 210 KB   👁   │   │
│ └──────────────────────────────────────────────────────────────┘   │
│   Wiker Autoservice · Rechnung 8764   ✓ Archiviert · öffnen 14. Nov│
├ Auswahlleiste ─────────────────────────────────────────────────────┤
│ 2 ausgewählt · 0,4 MB · (Als 2 Dokumente ▾)  [Ignorieren] [Übernehmen →]│
└────────────────────────────────────────────────────────────────────┘
```

### 3.1 Die Karte

**Eine Karte je Mail.** Gruppiert wird nach `folder + uid`; das passiert im Client schon
heute (`position`).

| Bereich | Inhalt | Entfällt gegenüber heute |
|---|---|---|
| Links | **Miniatur der ersten Seite** des ersten Anhangs (≈ 40 × 54 px). Klick öffnet die Vorschau (3.3). Ohne Miniatur zeigt die Karte den Absender-Avatar. | – |
| Kopfzeile | Neu-Punkt (falls neu) · **Absender** · **relatives Datum** („vor 4 Tagen“, „26. Nov“, „14.03.2025“) | Datum im Format `11.12.2026` |
| Betreff | Einzeilig, gedämpft, kleinere Schrift als heute (Absender ist jetzt das fette Element) | Betreff als größte Schrift |
| Anhangzeilen | Je Anhang **eine Zeile**: Checkbox · PDF-Symbol · **Dateiname** · Chip „2 S. · 184 KB“ · Auge (Vorschau) | „Dateiname“-Aufklapper, „PDF 1 von 2“, Ordnerzeile |

**Regeln:**
- **Checkbox immer direkt vor dem Dateinamen**, auch bei Mails mit nur einem Anhang.
  Ein Klick auf die Anhangzeile schaltet die Auswahl um. (Im Mockup sitzt sie bei
  NATURSTROM noch rechts, gemeint ist links.)
- Bei **≥ 2 Anhängen** trennt eine feine Linie Betreff und Anhangliste. Ab 4 Anhängen
  sind 3 sichtbar, dann „+ 2 weitere“. Ein Klick auf den Mail-Kopf wählt alle offenen
  Anhänge dieser Mail aus bzw. ab (dreistufig).
- **Ordner** erscheint nur, wenn mehrere Ordner geladen sind *und* „Alle Ordner“ aktiv
  ist, dann als kleines Chip in der Kopfzeile.
- **Größe** steht sofort als Schätzung aus `encoded_size` (≈ / 1,37) im Chip. Die
  **Seitenzahl** wird ergänzt, sobald die Miniatur gerendert ist (die PDF wird dafür
  ohnehin schon geladen).
- **Hover bzw. Fokus** auf der Karte zeigt rechts oben eine kleine Aktionsgruppe:
  *Ignorieren* (Augen-zu-Symbol) und *⋯*. Das ⋯-Menü bleibt für Seltenes: „Alle Anhänge
  dieser Mail ignorieren“, „Nur diesen übernehmen“.

### 3.2 Zustände

| Zustand | Darstellung |
|---|---|
| **Neu** | Eigene Sektion ganz oben „Neu seit deinem letzten Besuch“, blauer Punkt vor dem Absender, Akzent-Rahmen statt farbigem Hintergrund |
| **Offen** | Standardkarte |
| **Ausgewählt** | Karte mit Akzent-Rahmen; nur die gewählte Anhangzeile mit zarter Tönung |
| **Archiviert** | **Einzeilige Kompaktzeile ohne Rahmen**: „Absender · Betreff“ · ✓ Archiviert · öffnen · Datum. Steht nur unter „Erledigt“ oder, falls erst beim Vorabladen erkannt, bis zum nächsten Laden gedämpft in „Offen“ |
| **Ignoriert** | Nur unter „Erledigt“, Kompaktzeile mit „Wiederherstellen“ |
| **Teilweise erledigt** | Mail mit gemischten Anhängen: erledigte Anhangzeilen gedämpft mit ✓ oder „ignoriert“, ohne Checkbox |
| **Archivstatus ungeprüft** | Kleines graues Fragezeichen-Symbol am Dateinamen mit Tooltip statt einer Textzeile |

### 3.3 Vorschau

Kein Master-Detail-Layout. Ein Klick auf die **Miniatur** oder das **Auge** öffnet die
bestehende Vorschau. Gegenüber heute ändert sich:
- **Größer und blätterbar** (← / →, Seitenzähler), statt nur der ersten Seite.
- Kopf mit Dateiname und Absender. Unten **Auswählen** / **Ignorieren** / **Nur diesen
  übernehmen**, damit man direkt aus der Vorschau heraus entscheiden kann.
- ↑ / ↓ springt in der Vorschau zum vorherigen bzw. nächsten Anhang der Liste.

### 3.4 Status: zwei Reiter statt fünf

| Reiter | Inhalt |
|---|---|
| **Offen** (Standard) | Offen + Neu; Neu als eigene Sektion oben |
| **Erledigt** | Archiviert + Ignoriert, Unterfilter-Chips „Archiviert · Ignoriert“ |

„Alle“ entfällt. Die Reiter wandern als kompaktes Segment **in die Suchzeile**. Dadurch
spart die Ansicht eine ganze Zeile Höhe. Zähler werden nur bei > 0 gezeigt.

### 3.5 Auswahlleiste (ersetzt die heutige Fußleiste)

- **Leer:** Hinweistext „Anhänge auswählen, um sie zu übernehmen“ statt eines
  deaktivierten Buttons. „Zurück“ wandert als Pfeil in den Kopf.
- **Mit Auswahl:** Anzahl · Gesamtgröße (Warnung ab 60 MiB, Limit 75 MiB wie heute) ·
  **Zielwahl** `Als N Dokumente ▾ | Zu einem Dokument zusammenführen` · *Ignorieren* ·
  Primär **Übernehmen →**.
- Die Zielwahl erscheint erst ab 2 ausgewählten Anhängen. Standard ist **einzeln**
  (entspricht dem heutigen Verhalten). Stammen alle aus derselben Mail, steht
  „zusammenführen“ als Vorschlag im Menü. Der falsche Hinweis aus Befund 8 entfällt.
- Umsetzung ohne neue Staging-Logik: „einzeln“ = heutiger Aufruf; „zusammenführen“ =
  `addFilesToStaging(candidates, { createSingleDocument: true })`, das es bereits gibt.
  `MailInbox` gibt die Wahl mit dem `files`-Event an `ImportStagingDialog` weiter.

### 3.6 Hinweisband statt „Details“-Link

Probleme erscheinen als einzeiliges Band unter der Suchzeile. Es sagt, **was nicht
geht**, und bietet eine Aktion an:
- Mailstatus fehlt → „Ignorieren und Neu-Markierung sind gerade nicht verfügbar.“
  [Erneut versuchen]
- Ordner-Abruf fehlgeschlagen → „Ordner *Online* konnte nicht gelesen werden.“
  [Erneut versuchen]
- Anmeldung abgelehnt → „iCloud hat die Anmeldung abgelehnt.“ [App-Passwort erneuern]

### 3.7 Laden, Vollständigkeit, Leerzustand

- Skelett-Karten statt Fortschrittslinie beim ersten Laden.
- **Nachladen beim Scrollen**: Ein Sentinel am Listenende ruft `load()` auf. Der Kopf
  zeigt „geprüft bis 03.11.2026“.
- Wird beim Vorabladen erkannt, dass ein Anhang bereits archiviert ist, meldet ein leiser
  Toast „1 Anhang war bereits archiviert“. Die Zeile wird gedämpft (3.2).
- *Offen* leer → „Alles erledigt“ plus Link „Erledigte ansehen“. Suche ohne Treffer →
  „Keine Anhänge zu ‚…‘“ mit „Suche zurücksetzen“.

### 3.8 Optisch

- Kartenabstand 8 px statt 9 px plus Schatten; **kein Schatten**, nur Haarlinie.
  Hover verstärkt den Rahmen.
- Typohierarchie: Absender 500/0,88 rem · Betreff 400/0,8 rem gedämpft · Dateiname
  400/0,8 rem · Chips 0,72 rem.
- Farbe nur für Zustand (Kontur-Schema): Akzent = neu/ausgewählt, Grün = archiviert,
  Rot nur für das PDF-Symbol.
- Ergebnis: Eine Mail mit 2 Anhängen braucht etwa so viel Höhe wie heute eine einzelne Anhangkarte.

## 4. Kleine Intelligenz (optional, Phase 3)

1. **Korrespondent-Abgleich:** Absendername bzw. -domain gegen vorhandene
   Korrespondenten (Frontend, `legalForms.js`-Normalisierung). Bei Treffer erscheint der
   Korrespondentenname als Absender, die Mailadresse im Tooltip.
2. **Typ-Vermutung** aus Betreff/Dateiname (Rechnung, Preisanpassung, Mahnung …) als
   Schnellfilter-Chips neben der Suche.
3. **Kontext mitnehmen:** Absender, Betreff und Maildatum gehen als Vorbelegung an die
   Importvorschau (Titel, Datum, Korrespondent). Dafür muss `emit('files', …)` um
   Metadaten erweitert werden.

## 5. Tastatur

| Taste | Aktion |
|---|---|
| ↑ / ↓ | Anhangzeile fokussieren |
| Leertaste | Auswahl umschalten |
| ↵ | Vorschau des fokussierten Anhangs |
| ⌘↵ | Auswahl übernehmen |
| I | Ignorieren |
| ⌘F | Suche |
| Esc | Vorschau schließen → Suche leeren → Zurück |

## 6. Technische Randbedingungen

- **Privatsphäre bleibt:** PDF-Bytes nie persistieren. Der Cache in `useMailPreviews`
  (3 Dateien) reicht für die Karten-Variante.
- **Datenmodell im Client:** `mailGroups` liefert künftig Zeitgruppe → Mail → Anhänge.
  Auswahl, Ignorieren und Übernehmen bleiben pro Anhang (`key`).
- **Kein Backend-Umbau** für Phase 1 und 2; `/api/import/mail` und
  `/api/import/mail/state` bleiben unverändert.
- Bestehende Browser- und Unittests zu `mailStatus.js` und `MailInbox` müssen an die
  neue Gruppierung und die zwei Reiter angepasst werden.

## 7. Phasen

| Phase | Inhalt | Aufwand |
|---|---|---|
| **1 – Entrümpeln** ✅ | Eine Karte je Mail, sichtbare Dateinamen, Checkbox vor dem Namen, Ordnerzeile weg, relatives Datum, Offen/Erledigt in der Suchzeile, Kompaktzeilen für Erledigtes | Frontend, klein bis mittel |
| **2 – Führen** ✅ | Auswahlleiste mit Zielwahl, Hinweisband, Hover-Aktionen, Vorschau blätterbar mit Aktionen, Skelett und Nachladen beim Scrollen, Tastatur | Frontend, mittel |
| **3 – Verstehen** | Korrespondent-Abgleich, Typ-Chips, Metadaten-Übergabe an die Importvorschau | Frontend + kleine Staging-Anpassung |

## 8. Entscheidungen

| Datum | Frage | Entscheidung |
|---|---|---|
| 15.12.2026 | Layout | Karten entrümpeln, kein Master-Detail, Dialogbreite bleibt |
| 15.12.2026 | Mehrfachauswahl | Standard **einzelne Dokumente**; „zusammenführen“ als ausdrückliche Wahl in der Auswahlleiste |
| 15.12.2026 | Ignorierte Anhänge | Unter **Erledigt** mit eigenem Unterfilter „Ignoriert“ (neben „Archiviert“), dort „Wiederherstellen“ |

Damit ist das Konzept für Phase 1 und 2 vollständig.

### Abweichungen in der Umsetzung (Phase 2)

- Vorschau-Symbol ist eine Lupe (`mdi-magnify-plus-outline`), „Ignorieren“ beim Überfahren
  das durchgestrichene Auge, damit beide nicht verwechselt werden.
- Automatisches Nachladen pausiert nach drei Durchläufen ohne neue PDF-Anhänge; danach
  erscheint wieder „Ältere E-Mails prüfen“.
- In der Vorschau wechseln ↑/↓ zwischen allen Anhängen der sichtbaren Karten, auch
  bereits erledigten.
- ↵ öffnet die Vorschau, ⌘↵ übernimmt die Auswahl, I ignoriert. Esc leert zuerst die Suche.

### Nachschärfung nach Sichtprüfung (15.12.2026)

- **Ordnerfilter** ist kein volles Auswahlfeld mehr, sondern ein kompakter Menüknopf im
  Stil des Offen/Erledigt-Umschalters (gleiche Höhe 38 px, graue Fläche). Das Menü zeigt
  je Ordner die Zahl offener Anhänge; ein aktiver Filter färbt den Knopf in Akzentfarbe.
- **Miniatur je Anhang statt je Karte:** Die große, nur zum ersten Anhang gehörende
  Kartenminiatur ist entfallen. Jede Anhangzeile hat jetzt Checkbox → Seitenminiatur
  (28 × 38 px, Klick = Vorschau) → Dateiname. Checkbox und Absender stehen bündig an derselben
  Kante; erledigte Anhänge zeigen an der Checkbox-Stelle ✓ bzw. das Ignoriert-Symbol.
  Die separate Lupe pro Zeile entfällt, weil die Miniatur selbst die Vorschau öffnet.
- **Keine Zeilenaktionen mehr** (User-Wunsch): Ignorieren-Knopf und ⋯-Menü in den
  Anhangzeilen entfallen. Entscheidungen laufen über Auswahl + Fußleiste
  (Ignorieren/Übernehmen), die Vorschau (Miniatur-Klick) oder die Taste I.
- **Höchstens 10 Mails auf einmal** (User-Wunsch, ersetzt das automatische Nachladen beim
  Scrollen): Jede Ansicht zeigt die 10 neuesten Mails mit PDF-Anhängen. „Ältere Mails
  anzeigen“ blendet die nächsten 10 ein und holt nur dann ältere Server-Seiten, wenn die
  geladenen nicht reichen (höchstens 5 Seitenabrufe pro Klick). Suche, Reiter- und
  Ordnerwechsel setzen wieder auf 10 zurück. Die Reiterzähler zählen alle geladenen Anhänge.
- **Keine Zielwahl mehr** (User-Wunsch, ersetzt Entscheidung 8.1): Das Menü „Als N Dokumente /
  Zu einem Dokument“ ist entfernt. „Übernehmen“ führt mehrere ausgewählte Anhänge immer zu
  einem Dokument zusammen (Seiten in Auswahlreihenfolge); ein einzelner Anhang bleibt ein Dokument.

## Nachtrag: Abrundung (Dezember 2026)

- **Mail-Herkunft im Import:** Beim Übernehmen gehen Absender, Betreff und Datum als schwache
  Vorgaben (Herkunft „Mail“) in den Import. Die Dokumentanalyse darf sie ersetzen.
  - Datum: Mail-Datum, falls noch keins gesetzt ist.
  - Name: der bereinigte Betreff (ohne Re:/AW:/Fwd:), nur wenn alle Dateinamen nichtssagend sind
    (`scan_0012.pdf`, `Dokument.pdf` …).
  - Korrespondent: Treffer über Absendername oder Domain; sicherer Treffer wird gesetzt,
    sonst als Vorschlag angeboten.
  - Notiz: Beim Speichern wird „Quelle: E-Mail von … vom … · Betreff „…““ angehängt; ein Hinweis
    über den Feldern kündigt das an. (`utils/mailOrigin.js`)
- **Rückgängig:** Ignorieren, Wiederherstellen und Regeln lassen sich über die Einblendung
  zurücknehmen.
- **Wiederkehrender Ballast:** Kommt dieselbe Datei (Name + Größe) vom selben Absender in mindestens
  3 Mails, bietet ein Band „Immer ignorieren“ / „Nicht fragen“ an. Regeln liegen als opaker
  Schlüssel (Konto, Absenderadresse, Dateiname) in `mail_state` – keine neue Migration.
  Regel-ignorierte Anhänge stehen unter Erledigt → Ignoriert mit „Regel aufheben“.
- **Neue Mails außerhalb der Inbox:** `GET /api/import/mail/news` zählt offene PDF-Anhänge in Mails
  nach dem letzten Inbox-Besuch (nur UIDs über dem Besuchsstand). Punkt am „+“-Knopf der Liste,
  „N neu“ am Dashboard-Knopf; Abfrage alle 10 Minuten, beim Inbox-Besuch zurückgesetzt.
