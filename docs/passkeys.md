# Anmeldung mit Passkey (Face ID, Touch ID)

Passkeys ergänzen das Passwort, sie ersetzen es nicht. PaperMind speichert nur den
öffentlichen Schlüssel; der private bleibt auf dem Gerät bzw. im iCloud-Schlüsselbund.

## Eine feste Adresse

Ein Passkey gilt nur für die Adresse, unter der er angelegt wurde. Sie steht in
`PASSKEY_ORIGIN`:

| Umgebung | Standard |
|---|---|
| Produktion (`docker-compose.prod.yml`) | `https://papermind.fritz.box` |
| Entwicklung (`docker-compose.yml`) | `http://localhost:5179` |

- Ein Wechsel macht alle angelegten Passkeys ungültig. Das Passwort funktioniert weiter.
- Leer oder ungültig (IP-Adresse, `http` außer localhost) schaltet Passkeys ab.
- Unter anderen Adressen fehlt der Knopf auf der Anmeldeseite; der Kontobereich nennt
  die richtige Adresse.
- Lokal funktionieren Passkeys nur über `http://localhost:5179`, nicht über
  `127.0.0.1`: Browser lehnen IP-Adressen ab. Für alles andere bleibt `127.0.0.1`.

## Einrichten

1. Ausrollen; Migration `140_user_passkeys` läuft beim Start des Backends.
2. Jedes Gerät muss dem lokalen Caddy-Zertifikat vertrauen. iPhone: Zertifikat
   installieren und unter *Einstellungen → Allgemein → Info →
   Zertifikatsvertrauenseinstellungen* aktivieren
   ([Apple-Anleitung](https://support.apple.com/102390)).
3. `https://papermind.fritz.box` öffnen, **Konto → Anmeldung → Passkey hinzufügen**.
4. Abmelden. Auf der Anmeldeseite erscheint **Mit Passkey anmelden**, sobald es auf dem
   Server mindestens einen Passkey gibt.

## Sicherheit

- Anlegen verlangt das aktuelle Passwort; falsche Versuche sind begrenzt.
- Jede Anfrage gilt einmal und höchstens fünf Minuten.
- Der Server verlangt immer Face ID, Touch ID oder den Gerätecode.
- Eine Passwortänderung beendet alle Sitzungen, lässt Passkeys aber bestehen. Kannte
  jemand anderes das Passwort, auch die Liste der Passkeys prüfen.
- Entfernen in PaperMind sperrt den Passkey sofort. Der Eintrag auf dem Gerät bleibt,
  bis er dort gelöscht wird.

## Tests

`backend/tests/test_passkeys.py` prüft mit echter Kryptografie,
`frontend/tests/browser/passkeys.spec.js` mit simuliertem Touch ID in Chromium.
