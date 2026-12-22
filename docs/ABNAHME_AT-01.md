# Abnahme AT-01 – WISO-Import auf dem System des Vereins

| Feld | Inhalt |
|---|---|
| Anforderungen | AT-01 (Pflichtenheft §14), V-I-01 bis V-I-06 |
| Version | ab 0.3.6 |
| Stand | 22.12.2026 |
| Durchführung | Verein, auf dem eigenen Server mit dem echten WISO-Export |
| Status | offen |

## 1. Grundsätze

- Der Import läuft **nur auf dem Server des Vereins**. Die Exportdatei und die Mitgliederdaten verlassen diesen
  Server nicht und gehen weder an die Entwicklung noch an KI-Dienste (V-X-04).
- Zurückgemeldet werden **nur Ergebnisse**: Ja/Nein, Anzahlen, Zeilennummern, Spaltennamen und Meldungstexte der
  Anwendung. **Keine Namen, Anschriften, Geburtsdaten, E-Mail-Adressen, IBAN oder sonstigen Werte.** Wer eine
  Abweichung beschreiben will, nimmt ein erfundenes Beispiel („Datum wie 1.1.2020 statt 01.01.2020“).
- Mit dem Import liegen echte personenbezogene Daten auf dem Server. Ab dann gelten für diese Installation die
  Pflichten des Vereins wie für den späteren Betrieb: Zugang nur über HTTPS und nur für berechtigte Personen,
  tägliche verschlüsselte Sicherung (`docs/INSTALLATION.md` §5.1), Schlüssel getrennt aufbewahren. Die Anwendung
  ist trotzdem **nicht produktionsbereit**; WISO bleibt bis zur Stichtagsmigration (Phase 0.9) das führende System.
- Der Rückexport aus Schritt 9 wird **nicht** in den echten WISO-Bestand eingelesen.

## 2. Vorbereitung

1. Update auf mindestens Version 0.3.6 (`git fetch --tags origin`, `git checkout v0.3.6`, dann `scripts/update.sh`; `docs/INSTALLATION.md` §5.3). Erst ab 0.3.6 übernimmt der
   Rückexport auch Zeilenende und Dateiende der Quelldatei; mit 0.3.5 kann der Byte-Vergleich in Schritt 9
   allein deshalb scheitern.
2. Konto mit der Rolle **Mitgliederverwaltung** (enthält `members.import`). Der Administrator hat dieses Recht
   nicht und kann es sich nicht geben; ein zweites, fachliches Konto ist nötig.
3. Mitgliederexport in WISO MeinVerein erstellen wie bisher. Die Datei **nicht** in Excel öffnen und speichern.
4. In WISO notieren: **Anzahl der Datensätze** im Export (Mitglieder einschließlich ausgetretener und Organisationen).
5. Sicherung vor dem Import:

   ```bash
   scripts/backup.sh
   ```

## 3. Prüfschritte

| Nr. | Schritt | Erwartetes Ergebnis | Ergebnis (Ja/Nein, Anzahl) | Bemerkung (ohne Personendaten) |
|---|---|---|---|---|
| 1 | verein → Mitglieder → WISO-Import: Datei hochladen, Zeichenkodierung **Windows-1252**, Datumsformat **TT.MM.JJJJ** | Probelauf erscheint; Zeilenzahl = Anzahl aus WISO (Vorbereitung 4) | | |
| 2 | Hinweise zur Datei lesen | höchstens Hinweise wie „WISO-Schreibweise“ oder „Leerzeichen am Wertende“, kein Fehler zur Datei | | |
| 3 | ART-Zuordnung | nur die Werte 0 und 1; vorbelegt: 1 = natürliche Person, 0 = juristische Person, beide Mitglied; nichts „zu prüfen“ wegen ART | | |
| 4 | Zählung des Probelaufs | **neu** = Zeilenzahl, **fehlerhaft** = 0, **zu prüfen** = 0 (bei leerem Bestand). Andernfalls: Zeilennummer und Meldung notieren | | |
| 5 | „… Einträge übernehmen“ | Übernahme erfolgreich; Ergebnisbericht (CSV) lässt sich herunterladen | | |
| 6 | verein → Mitglieder, Filter **Alle** | Anzahl = Zeilenzahl aus Schritt 1 | | |
| 7 | Stichprobe von 5 bis 10 Einträgen, Vergleich mit WISO | gleiche Werte bei: Umlaute und „ß“; PLZ mit führender Null (falls vorhanden); Organisation als Organisation mit Ansprechpartner; ausgetretenes Mitglied mit Status „ausgetreten“; Mitgliedsnummer im Format `10.081`; Eintritt, Austritt, Geburtsdatum; Familienstatus; Aktiv von/bis; Telefon, E-Mail, Zusatz | | |
| 8 | Wiederholimport: dieselbe Datei erneut hochladen | Probelauf: alle Einträge **unverändert**, neu = 0; danach **Verwerfen** | | |
| 9 | Rückexport: Liste „Alle“, **WISO-Export**, Umfang „Gefilterte Liste“, Format **Rohdaten, verlustfrei**, Windows-1252, TT.MM.JJJJ; Prüfsumme beider Dateien vergleichen (Befehle unten) | **gleiche Prüfsumme** (Datei Byte für Byte identisch). Voraussetzung: seit dem Import nichts in der Anwendung geändert | | |
| 10 | Sortierung der Liste nach Nummer | `9.950` steht vor `10.081` (numerische Reihenfolge) | | |
| 11 | Filter „Aktiv von/bis (WISO)“ = angegeben und „Aktiv laut „Aktiv von/bis“ am“ mit einem Stichtag | Filter liefern plausible Anzahlen | | |
| 12 | Importseite | Datum der automatischen Löschung der Originaldatei (90 Tage nach dem Hochladen) wird angezeigt | | |
| 13 | sys → Audit-Protokoll | Einträge `members.import.uploaded` und `members.import.applied` vorhanden | | |

**Prüfsumme vergleichen** (Schritt 9). Unter Windows in PowerShell:

```powershell
Get-FileHash .\Export.csv, .\Rueckexport.csv -Algorithm SHA256
```

Unter Linux oder macOS:

```bash
sha256sum Export.csv Rueckexport.csv
```

Weichen die Prüfsummen ab, mit einem Vergleichsprogramm (z. B. WinMerge) die erste abweichende Zeile suchen und nur
**Zeilennummer, Spaltenname und Art der Abweichung** melden, z. B. „Zeile 12, Spalte ZUSATZ: Leerzeichen am Ende fehlt“.

## 4. Abnahmekriterium

AT-01 gilt als bestanden, wenn die Schritte 1 bis 9 das erwartete Ergebnis zeigen. Schritte 10 bis 13 sind
ergänzende Prüfungen; Abweichungen dort werden als Fehler erfasst, verhindern die Abnahme aber nicht.

## 5. Nach der Abnahme

- Ergebnis an die Entwicklung (nur die Tabelle, ohne Personendaten); Eintrag im `TESTREPORT.md` und in der
  `ANFORDERUNGSMATRIX.md` als „Abnahme durch den Auftraggeber“.
- Die Originaldatei kann auf der Importseite mit **Originaldatei löschen** sofort entfernt werden; sonst geschieht
  das automatisch nach 90 Tagen (OE-17).
- Rückexporte und Kopien der WISO-Datei auf Arbeitsplatzrechnern löschen.
