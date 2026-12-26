# PaperMind – Hinweise für alle KI-Agenten

## Produktiv-Pi

Der Zugriff auf den Raspberry Pi läuft über die lokale, allow-gelistete
macOS-Bridge `com.papermind.pi-bridge`. Nie eine direkte Verbindung zu
`jan@papermind` voraussetzen und keine SSH-Befehle selbst zusammensetzen.

- Zulässige Pi-Aktionen über `python3 scripts/pi_bridge.py <aktion>`:
  `status`, `scanner_status`, `scanner_calibration_test`,
  `scanner_calibration_restore`, `scanner_timing_test`, `scanner_timing_restore`,
  `scanner_jpeg_test`, `scanner_jpeg_restore`, `scanner_poller_restart`,
  `restore_drill`, `recovery_check`, `quiet_fan_profile`.
- Zusätzlich ausdrücklich freigegeben: `rollout` und `rollout_status` für den
  fest gepinnten Optimierungs-Release vom 11. Oktober 2026. `rollout` überträgt
  ausschließlich das geprüfte Paket mit fester SHA-256-Prüfsumme, erstellt eine
  Sicherung, baut die Images, migriert und prüft den Wiederanlauf. Kein
  frei wählbarer Befehl, Host oder Pfad und kein Pi-Neustart. `rollout_status`
  liest nur den begrenzten Fortschritt dieses Releases.
- `rollout_verify` führt ausschließlich die feste abschließende Prüfung des
  erfolgreich installierten Releases aus: RLS, anonymen Zugriff, synthetisches
  PDF, lokale Piper-Ausgabe und HTTP-Kompression. Keine Nutzerdatenänderung.
- Zusätzlich ausdrücklich freigegeben: `git_reconcile_status` und
  `git_reconcile` für den Git-Abgleich des geprüften Snapshots auf Commit
  `20e59e1e4c32d8e68117862e520dc1bf4e4da6f3`, einschließlich der bereits aktiven
  Notizkorrektur. Feste Quelle/Branch/Dateihashes, Sicherung vor Änderungen und
  Abbruch bei unbekannten Abweichungen. Keine freien Parameter, Container-
  Neustarts, Migrationen oder Änderungen an Nutzerdaten und echten `.env`-Dateien.
- Zusätzlich ausdrücklich freigegeben: `performance_audit`,
  `performance_audit_status` und `security_inventory` für die Prüfung vom
  12. Oktober 2026 auf dem festen Stand `acc22ca`. Höchstens zwei parallele
  GETs und vier Anfragen pro Sekunde, feste Dauer-/Größen-/Ressourcengrenzen.
  Die Inventur liest ausschließlich öffentliche Paket-/Laufzeitmetadaten;
  der Schwachstellenabgleich erfolgt lokal auf dem Mac. Keine freien Parameter,
  Dokumentänderungen, Updates, Container-Neustarts oder Pi-Neustarts.
- `scanner_status` liest ausschließlich Dienststatus, feste systemd-Definitionen,
  Canon-USB-Energiezustand, SANE-Geräteliste und begrenzte Scanner-Logs aus.
- Der Auftrag zur Umsetzung des Sicherheits-Patch-Releases vom 12. Oktober
  umfasst die feste zusätzliche Aktion `security_patch_inspect`: ausschließlich
  begrenzte lesende SQL-Planmessungen auf Stand `acc22ca` und UID/GID/Modus der
  bestehenden Container-Mounts. Keine Dokumenttexte, IDs oder Geheimnisse im
  Ergebnis; keine freien Parameter und keine Paket-/Dienständerungen.
- `scanner_calibration_test` sichert das Scan-Skript und aktiviert darin
  reversibel `SCAN_CALIBRATE=Never`; ein Dienstneustart ist nicht erforderlich.
- Der ausdrücklich beauftragte Sicherheitsrollout ist an Release `01d1c53`,
  Archiv-SHA `1fd05022e17d55df664de78c80c2e0c9a61aa32f0c2ab7d4751f53450176ec30`,
  Ausgangsstand `acc22ca` und die offline geprüften Paketversionen gebunden.
  Feste zusätzliche Aktionen: `security_patch_prepare`, `security_patch_rollout`,
  `security_patch_status`, `security_patch_inventory`, `security_patch_verify`,
  `security_patch_measure`, `security_patch_measure_status`,
  `security_patch_live_inventory`, `security_patch_host_plan`,
  `security_patch_host_apply`, `security_patch_host_status`.
  Staging ohne Live-Wechsel; Rollout mit frischer verifizierter verschlüsselter
  Sicherung, Schreibsperre, gesichertem UID-Wechsel und Rückfall. Host-Updates
  erfolgen separat, nur für die feste Sicherheitsauswahl mit unverändertem
  simuliertem Versionsplan, ohne Paketentfernung und ohne Kernel-/Docker-/
  systemd-/SSH-Umstellung. Keine freien Parameter, echten `.env`-Änderungen oder
  Pi-Neustarts. Diagnosen behalten die bisherigen GET-/Ressourcengrenzen.
- `scanner_calibration_restore` stellt das Scan-Skript aus dieser Sicherung
  wieder her.
- Separat ausdrücklich freigegeben am 12. Oktober 2026: ein kontrollierter
  Pi-Neustart mit `security_patch_restart`, um die installierten Host-Patches
  in SSH und D-Bus zu aktivieren. Fest an `01d1c53` und die erfolgreiche
  Host-Installation gebunden; verifizierte Sicherung, gesunde Dienste und keine
  aktiven/queued Jobs, Backups, Wartung oder Power-Aktionen. Bestehende feste
  Host-Steuerung, Schreibsperre und einmalige Zulassung; keine freien Parameter.
  `security_patch_host_status` prüft anschließend den Boot-Wechsel und die
  geladenen Bibliotheksmetadaten. Dies erlaubt keinen weiteren Pi-Neustart.
- `scanner_timing_test` sichert das Scan-Skript und überträgt ausschließlich die
  feste lokale Projektversion mit Phasen-Zeitmessung; `scanner_timing_restore`
  stellt die Sicherung wieder her.
- `scanner_jpeg_test` aktiviert nach Sicherung reversibel das direkte JPEG-
  Scanformat; `scanner_jpeg_restore` stellt die Sicherung wieder her.
- `scanner_poller_restart` prüft, dass der installierte Tasten-Poller den
  vierfeldrigen Scanbefehl samt Job-ID unterstützt, und startet ausschließlich
  `papermind-scan-watch.service` neu.
- `quiet_fan_profile` schreibt ausschließlich die fest hinterlegte, reversible
  PaperMind-Lüfterkennlinie in `/boot/firmware/config.txt`, legt zuvor eine
  Sicherung mit Suffix `.papermind-fan.bak` an und startet den Pi nicht neu.
  Ein Neustart ist separat und nur nach ausdrücklicher Freigabe auszuführen.
- Bei fehlender Bridge: `launchctl kickstart -k gui/$(id -u)/com.papermind.pi-bridge`.

Die Bridge ist nur über den lokalen Unix-Socket mit Berechtigung `0600`
erreichbar und verwendet `~/.ssh/id_rsa`. Niemals Schlüsselmaterial,
Passwörter oder frei formulierte Shell-Kommandos in die Bridge aufnehmen.

Weitere projektspezifische Hinweise stehen in `CLAUDE.md`.

Der am 19. Oktober ausdrücklich beauftragte Importrollout verwendet zusätzlich
`import_release_inspect`, `import_release_prepare`, `import_release_apply`,
`import_release_status` und `import_release_verify`. Diese Aktionen sind fest an
Commit `8d87348e079477d304a61523e5a7187155187f2b`, Ausgangsstand
`575d9b375f9ebde219f72df8bb7f5a86df72e529` und Archiv-SHA
`93ae3ca356f66b9c7beb11396160ac511b15a1be37bb0a7ca2bc5c74d9108f7c`
gebunden. Staging und Build laufen vor dem Live-Wechsel. Erst eine frische,
verifizierte verschlüsselte Sicherung erlaubt Schreibsperre, Migration 114 und
den Wechsel von Backend, Worker und Frontend. Rückfall stellt Schema 113,
Quellstand und bisherige Images wieder her. Keine freien Parameter, echten
`.env`-Änderungen, Host-Updates oder Pi-Neustarts. Ablauf und Prüfsummen:
`docs/import-rollout-2026-10-19.md` und `deploy/import-release-2026-10-19.json`.

Der ausdrücklich freigegebene Rollout der Dossier-Vorschläge verwendet die
festen Aktionen `dossier_release_inspect`, `dossier_release_prepare`,
`dossier_release_apply`, `dossier_release_status` und `dossier_release_verify`.
Sie sind an Ausgangsstand `7e04d50e87017f4811d3f512ab710799e0e4bd8d`, Ziel
`b7e503c73fed8db28e91def1bfcadd35c2d8b0ae` und Bundle-SHA-256
`3067513d90ec76ee2b023bca599a13c7eee688f3c80bd63c70b67976ddb2e3db` gebunden.
Staging, frische verifizierte verschlüsselte Sicherung, Schreibsperre und
Rückfall sind auf dieses Paket begrenzt. Die Prüfung verwendet synthetische
Daten in einer zurückgerollten Transaktion. Keine freien Parameter,
Schemaänderungen, Änderungen an echten `.env`-Dateien, Host-Updates oder
Pi-Neustarts.

Die separat freigegebene Aktion `dossier_live_check_bfdeab4` prüft ausschließlich
den bereits laufenden Stand `bfdeab431a639a579857f4e2ba0ef9339a7ce347` mit Schema
`132_case_file_last_view`. Sie prüft die ausgelieferte Dossieroberfläche,
Zugriffsschutz und den Vorschlagsablauf mit synthetischen Konten und Dokumenten
in einer vollständig zurückgerollten Transaktion. Keine freien Parameter,
kein Rollout und kein Dienst- oder Pi-Neustart.

Die separat freigegebenen Aktionen `dossier_backup_check_bfdeab4`,
`dossier_backup_check_45b0d92` und `dossier_backup_check_55ae596` lesen jeweils
auf dem festgelegten Stand `bfdeab431a639a579857f4e2ba0ef9339a7ce347`,
`45b0d92127ffaa3e2028d222873933cdec751ba8` bzw.
`55ae5967cc077c063d16d96e3ab129220ecdea8e` ein vorhandenes signiertes NAS-Backup.
Sie stellen nur dessen Datenbank in einem
temporären PostgreSQL-Container wieder her und prüft dort Dossierregeln,
Verknüpfungen und automatische Zuordnung. Temporäre Ressourcen werden entfernt.
Keine Änderungen an Produktivdaten oder NAS-Archiven, keine freien Parameter,
kein Rollout und kein Dienst- oder Pi-Neustart.

Für die Nachtfenster-Korrektur der Faktenentnahme sind die festen Aktionen
`facts_night_release_inspect`, `facts_night_release_prepare`,
`facts_night_release_apply`, `facts_night_release_status` und
`facts_night_release_verify` ausdrücklich freigegeben. Sie sind an Ausgangsstand
`630e0c19f90139c81a8338e1e573e2a7625f27db`, Ziel
`abbc08d1d88de0cfc0afde7d97c75c966cd4cffc` und Bundle-SHA-256
`97cce777cf2f9a962a7826e9a5c63b83db9679f745e746ebb6726ee51b6d4209` gebunden.
Der Rollout setzt die pausierte Faktenentnahme, gesunde Dienste und eine
frische verifizierte verschlüsselte Sicherung voraus. Er wechselt Backend,
Worker und Frontend mit Rückfall. Die Prüfung simuliert das Nachtfenster ohne
KI-Aufruf. Keine freien Parameter, Schemaänderungen, Änderungen an echten
`.env`-Dateien, Host-Updates oder Pi-Neustarts.

Für die einmalige Nachprüfung am 22. Dezember 2026 ist zusätzlich
`facts_night_check_20261222` freigegeben. Die Aktion liest von 06:00 bis vor
14:00 Uhr (Europe/Berlin) ausschließlich begrenzte Worker-Logs und aggregierte
Zeitpunkte und Zähler der Faktenentnahme. Die Ausgabe enthält keine Dokument-IDs,
Dokumenttexte oder Rohlogs. Keine freien Parameter, Jobstarts oder Änderungen.

Für die Startseitenauswahl sind ausdrücklich die festen Aktionen
`start_view_release_inspect`, `start_view_release_prepare`,
`start_view_release_apply`, `start_view_release_status` und
`start_view_release_verify` freigegeben. Sie sind an Ausgangsstand
`7e04d50e87017f4811d3f512ab710799e0e4bd8d`, Ziel
`0c4b952c1d03b365ec3c83659dcffc3a451d2179` und Bundle-SHA-256
`84c1c76acb4696b984e9352667e888c987fc59116e7dd45730f166be2cd7d1b0` gebunden.
Die Bridge legt die laufende Anwendung erst nach vorbereitetem Build und
frischer verifizierter verschlüsselter Sicherung in eine Schreibsperre. Sie
wechselt Backend und Frontend und stellt bei Fehlern den Ausgangsstand wieder
her. Die technische Login-Prüfung verwendet zurückgerollte Testkonten. Keine
freien Parameter, Schemaänderungen, echten `.env`-Änderungen, Host-Updates oder
Pi-Neustarts.

Für die Backup-Sperre sind die festen Aktionen `backup_admission_release_inspect`,
`backup_admission_release_prepare`, `backup_admission_release_apply`,
`backup_admission_release_status` und `backup_admission_release_verify` freigegeben.
Sie sind auf Ausgangsstand `55ae5967cc077c063d16d96e3ab129220ecdea8e`, Ziel
`c40d0dea7ebb6767b3efb4e881276f06ca24e92e` und Bundle-SHA-256
`637a4b77121671f5da6edd0097821deb32e6d29c705bcea1467675011e88ec93` begrenzt.
Nach einer frischen verifizierten verschlüsselten lokalen Sicherung wechseln
unter Schreib- und Backup-Sperre ausschließlich Backend und Worker. Bei Fehlern
greift der abgesicherte Rückfall. Die Funktionsprüfung nutzt eine separate
temporäre Sperre in beiden Containern und führt keine echten Testsicherungen aus.
Keine freien Parameter, Schemaänderungen, echten `.env`-Änderungen, Host-Updates
oder Pi-Neustarts.

Für den Namensvorschlag im Import sind die festen Aktionen
`archive_title_release_inspect`, `archive_title_release_prepare`,
`archive_title_release_apply`, `archive_title_release_status` und
`archive_title_release_verify` ausdrücklich freigegeben. Sie sind an
Ausgangsstand `abbc08d1d88de0cfc0afde7d97c75c966cd4cffc`, Ziel
`9056ee46b149f99b4896a8c89b3d86b881c293ec` und Bundle-SHA-256
`88534993cf8bd9bd6bbfb2578c32375100f93bcbae0d4747ad87827eb14fb3c2` gebunden.
Nach dem Staging und einer frischen verifizierten verschlüsselten Sicherung
wechseln unter Schreib- und Backup-Sperre Backend und Frontend mit Rückfall.
Die Prüfung verwendet synthetische Archivtreffer in einer zurückgerollten
Transaktion und prüft die ausgelieferte Importoberfläche. Keine freien Parameter,
Schemaänderungen, echten `.env`-Änderungen, Host-Updates oder Pi-Neustarts.

Für die Korrektur der Importsperre sind die festen Aktionen
`import_draft_release_inspect`, `import_draft_release_prepare`,
`import_draft_release_apply`, `import_draft_release_status` und
`import_draft_release_verify` ausdrücklich freigegeben. Sie sind an
Ausgangsstand `9056ee46b149f99b4896a8c89b3d86b881c293ec`, Ziel
`2eaa13a9330ceb1f65b7616d4d3f20fa75458ff9` und Bundle-SHA-256
`940faca191c65be559d531d1a9a890fbd0e7402da9d633dac62d300730548e20` gebunden.
Nach dem Staging und einer frischen verifizierten verschlüsselten Sicherung
wechselt unter Schreib- und Backup-Sperre ausschließlich das Frontend, mit
abgesichertem Rückfall. Die Prüfung kontrolliert die ausgelieferte Importoberfläche.
Der ergänzende Browsertest verwendet einen synthetischen Scan und zwei Fenster.
Keine freien Parameter, Schemaänderungen, echten `.env`-Änderungen, Host-Updates
oder Pi-Neustarts.

Für die animierte Vorschlags-UI im Import sind die festen Aktionen
`archive_title_ui_release_inspect`, `archive_title_ui_release_prepare`,
`archive_title_ui_release_apply`, `archive_title_ui_release_status` und
`archive_title_ui_release_verify` ausdrücklich freigegeben. Sie sind an
Ausgangsstand `c6c499de15d12cc5f16c69c30b19a42c70657ebc`, Ziel
`c28c0d4d1d8206e16fb67b7c4c5aeff9a61da899` und Bundle-SHA-256
`4eded71b00b39ddc81fef51e22340268dd84bbd15d82918520b21e37a85e0f10` gebunden.
Nach dem Staging und einer frischen verifizierten verschlüsselten Sicherung
wechselt unter Schreib- und Backup-Sperre ausschließlich das Frontend, mit
abgesichertem Rückfall. Die Prüfung kontrolliert die ausgelieferte Import-UI
und ihr Stylesheet. Ein synthetischer Browsertest prüft die Scanner-Übergabe,
das animierte Auf- und Zuklappen sowie die Namensübernahme bis zum Import.
Keine freien Parameter, Schemaänderungen, echten `.env`-Änderungen, Host-Updates
oder Pi-Neustarts.

Für die Schnellaktionen in der Seitenleiste sind die festen Aktionen
`quick_actions_release_inspect`, `quick_actions_release_prepare`,
`quick_actions_release_apply`, `quick_actions_release_status` und
`quick_actions_release_verify` am 22. Dezember 2026 ausdrücklich freigegeben.
Sie sind an Ausgangsstand `c28c0d4d1d8206e16fb67b7c4c5aeff9a61da899`, Ziel
`3801dc9bb87e359cf19de782896299c93fd5fa4a` und Bundle-SHA-256
`5da3c8abfe9cd8e3bdcebe240e55bc265e31bcf38d2da3a6534cb76167118de3` gebunden.
Nach dem Staging und einer frischen verifizierten verschlüsselten Sicherung
wechseln unter Schreib- und Backup-Sperre ausschließlich Backend und Frontend,
mit abgesichertem Rückfall. Die Prüfung kontrolliert die ausgelieferte Leiste,
das Einstellungsschema und den Schutz vor anonymem Zugriff. Keine freien
Parameter, Schemaänderungen, echten `.env`-Änderungen, Host-Updates oder
Pi-Neustarts.

Für die feste Übersicht-Schnellaktion mit korrigiertem Hover sind die Aktionen
`overview_quick_action_release_inspect`, `overview_quick_action_release_prepare`,
`overview_quick_action_release_apply`, `overview_quick_action_release_status` und
`overview_quick_action_release_verify` ausdrücklich freigegeben. Sie sind an
Ausgangsstand `c4710f268258de3b9b6deca21629691c86c0c327`, Ziel
`0dc2541c9ea4915f05ef68ae45c96b578b527ee4` und Bundle-SHA-256
`73ff07ea820e05ffae9dc128ced2279a4b2800026ec1d959d93a90b3b80cff7d` gebunden.
Nach dem Staging und einer frischen verifizierten verschlüsselten Sicherung
wechselt unter Schreib- und Backup-Sperre ausschließlich das Frontend, mit
abgesichertem Rückfall. Die Prüfung kontrolliert die ausgelieferte Schnellaktion,
die Hover-Regeln und den Schutz vor anonymem Einstellungszugriff. Keine freien
Parameter, Schemaänderungen, echten `.env`-Änderungen, Host-Updates oder Pi-Neustarts.

Die Host-Sicherheitsupdates vom 12. Oktober verwenden nach manueller Einrichtung
den root-eigenen Helfer `/usr/local/libexec/papermind-security-20261012`.
Sudoers pinnt dessen SHA-256; nur `update`, `plan`, `download`, `verify`,
`install` sind zulässig. Keine Passworteingabe über die Bridge. Anleitung:
`docs/host-security-setup-2026-10-12.md`. Reine APT-Vorbereitung darf während
der Rollout-Sicherung stattfinden; Installation benötigt den gesunden Zielstand.
