# iCloud Mail im Import

Unter **Einstellungen → Import → Mail-Inbox** kann jedes PaperMind-Konto
einen eigenen iCloud-Posteingang verbinden. Benutzername und app-spezifisches
Passwort eintragen und **Prüfen und speichern** wählen. Erst nach erfolgreichem
Öffnen des Posteingangs werden die bisherigen Zugangsdaten ersetzt.
**Verbindung trennen** löscht die gespeicherten Zugangsdaten in PaperMind.
Bereits importierte Dokumente und Nachrichten bleiben erhalten.

[Apple-Anleitung zur Anmeldung](https://support.apple.com/de-de/102525).
Für den Login zuerst den Teil vor dem @ der primären iCloud-Adresse verwenden,
bei Bedarf die vollständige Adresse. Das Passwort unter [Apple Account](https://account.apple.com/)
im Bereich Anmeldung und Sicherheit erzeugen. Das Passwort ermöglicht Zugriff auf
das Postfach und muss wie ein Geheimnis behandelt werden. Bei Stilllegung widerrufen.

## Betrieb

Frontend und Backend gemeinsam mit Migrationen 121 und 122 bereitstellen. Das Backend
benötigt ausgehendes TLS zu imap.mail.me.com auf Port 993 und einen festen
`AUTH_SECRET_KEY`. Die Verbindung zum PaperMind-Frontend über HTTPS betreiben.
Die Tabelle `mail_accounts` enthält pro Benutzer einen verschlüsselten Eintrag.
Der Schlüssel wird benutzerspezifisch aus dem Servergeheimnis abgeleitet.
Nach einem Wechsel des Geheimnisses die Zugangsdaten erneut eingeben.

Eine vorhandene Serverkonfiguration über `ICLOUD_OWNER_ID`, `ICLOUD_LOGIN`
und `ICLOUD_APP_PASSWORD` hat für diesen Benutzer Vorrang und ist in der
Oberfläche schreibgeschützt. Beim Entfernen der Serverkonfiguration wird ein
eventuell zuvor gespeichertes persönliches Konto wieder aktiv.

## Import

Im leeren Importdialog **Mail-Inbox** öffnen. PaperMind prüft den Posteingang
und eigene Ordner auf allen Ebenen einschließlich „Online“. Pro Abruf werden
je Ordner bis zu 100 nicht gelöschte Mails geprüft. Als Spam, Papierkorb,
Entwürfe, Gesendet oder virtuelle Sammlung gekennzeichnete Ordner werden übersprungen.
Der iCloud-Ordner „Notes“ auf oberster Ebene wird ebenfalls übersprungen.
Der Ordnerpfad wird beim Treffer angezeigt und ist durchsuchbar. Die Suche filtert die geladenen
Ergebnisse. Ältere Mails auch bei einer leeren Seite weiter abrufen.
Ausgewählte Anhänge (maximal 25 MiB pro PDF, 75 MiB zusammen) gelangen in
Auswahlreihenfolge in die gemeinsame Vorschau. Für separate Dokumente den Import
einzeln durchführen. Es gibt keinen automatischen Import.
Die Mail bleibt unverändert.

## Status und Archivabgleich

Die Importkachel prüft bei geöffnetem, leerem Dialog die erste Seite je Ordner
und aktualisiert sie alle fünf Minuten. Die Zähler beziehen sich auf die
abgerufenen Seiten. Nur das Öffnen der Mail-Inbox setzt den Besuchsstand.
Der erste Besuch bildet die Ausgangsbasis. „Neu“ erfasst danach höhere IMAP-UIDs
je Konto, Ordner und UIDVALIDITY. „Offen“ umfasst auch neue Anhänge.
Ignorieren und Aufheben wirken nur in PaperMind.

Beim Scrollen lädt PaperMind sichtbare PDFs einzeln und erstellt im Browser
Miniaturen. Die Kachel lädt keine PDFs. Ungeprüfte Anhänge zählen vorläufig als
offen. Der Server vergleicht SHA-256 mit aktiven Dokumenten desselben Benutzers.
Seit Migration 122 werden bei der Archivierung zusätzlich die Prüfsummen vollständig
übernommener Quelldateien am Dokument gespeichert. Damit bleiben auch kombinierte
Dokumente zuordenbar. Teilimporte, anders gescannte oder früher umgeschriebene PDFs
ohne identische Prüfsumme werden nicht automatisch als archiviert eingestuft.

Die Tabelle mail_state speichert pro Benutzer gehashte Kennungen, Besuchsstände,
Ignorierungen und Prüfsummen. Eine Kontotrennung entfernt die Zugangsdaten,
der Status bleibt für eine erneute Verbindung erhalten.
