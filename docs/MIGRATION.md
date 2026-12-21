# Migration von WISO MeinVerein Desktop

| Merkmal | Wert |
|---|---|
| Stand | 21.12.2026, Version 0.2.0 |
| Anforderungen | V-I-01 bis V-I-06, V-G-05, AT-01, AT-15 |

## 1. Grundsätze

- Keine Datenverluste und keine stillen Konvertierungen: Jeder Originalwert bleibt als Text erhalten (V-I-03).
- WISO-`DBINDEX` ist die externe Kennung für die Dublettenprüfung, nicht der Primärschlüssel (V-I-02, V-I-04).
- Jeder Import beginnt mit einem rein lesenden Probelauf; vor einem produktiven Import wird gesichert.
- Für Entwicklung und Tests werden **nur künstliche Dateien** verwendet. Echte Exporte verlassen das Vereinsnetz
  nicht und werden weder ins Repository noch an KI-Dienste gegeben (V-X-04).
- Die alte Software wird erst nach erfolgreicher Testmigration, Saldenabstimmung und Abnahme abgelöst (V-G-05).

## 2. Stand: Mitgliederstammdaten (55 Spalten)

Das Modul `backend/app/domain/wiso_csv.py` liest und schreibt das im Pflichtenheft genannte Format:

| Merkmal | Umsetzung |
|---|---|
| Kopfzeile | exakt die 55 Spalten, Reihenfolge geprüft; fehlende, unbekannte und doppelte Spalten werden gemeldet |
| Trennzeichen / Quoting | Semikolon, doppelte Anführungszeichen, verdoppelte Anführungszeichen im Feld |
| Kodierung | UTF-8 (mit oder ohne BOM), Windows-1252, ISO-8859-1 wählbar; falsche Kodierung wird mit Zeile gemeldet, nicht geraten |
| Zeilenenden | CRLF und LF; gemischte Zeilenenden werden erkannt |
| Mehrzeilige Felder | unterstützt (z. B. Bemerkungen in INDIVIDUELL-Feldern) |
| Leere Werte | bleiben leer, kein Ersatzwert |
| PLZ, Nummern | als Text, führende Nullen bleiben (`01234`) |
| Datumswerte | Profil DD.MM.YYYY oder ISO; ungültige Datumswerte sind Fehler mit Zeile und Spalte; der Originaltext bleibt erhalten |
| Prüfungen | NACHNAMEFIRMA Pflicht (Fehler); fehlender DBINDEX, auffällige E-Mail-Adresse, Leerzeichen am Rand (Hinweis) |
| Export „verlustfrei“ | byte-gleicher Rundlauf der Testdatei; für den Rückweg nach WISO |
| Export „Tabellenkalkulation“ | Werte, die mit `=`, `+`, `-`, `@`, Tab oder Wagenrücklauf beginnen, erhalten ein vorangestelltes `'` (Schutz vor Formel-Einschleusung, V-I-06); Anzahl geschützter Zellen wird gemeldet |
| Grenzen | höchstens 200 000 Zeilen, 20 000 Zeichen je Feld |

**Umgesetzt in 0.2.0 – Importassistent** (Bedienung: `BENUTZERHANDBUCH.md` §7):

| Schritt | Umsetzung |
|---|---|
| Hochladen | Datei bis 20 MB; SHA-256, Größe, Kodierung, BOM, Zeilenenden und Datumsformat werden am Importlauf gespeichert; Originaldatei geschützt in der Datenbank bis zur Löschung (OE-17) |
| Probelauf | rein lesend; je Zeile Aktion (neu, aktualisieren, unverändert, übersprungen, zu prüfen, fehlerhaft), Meldungen mit Spalte und geplante Änderungen vorher/nachher |
| ART | jeder vorkommende Wert wird je Import einer Bedeutung zugeordnet (Mitglied/Kontakt, Person/Organisation); der Originalwert bleibt am Kontakt (`art_raw`) |
| Zuordnung vorhandener Einträge | 1. Quelle `wiso` + DBINDEX; 2. gleiche Nummer nur nach ausdrücklicher Bestätigung; E-Mail und Name + Geburtsdatum nur als Hinweis, nie automatisch |
| Fehler je Zeile | doppelter DBINDEX oder doppelte Nummer in der Datei, Nummer eines anderen WISO-Kontakts, zwei Zeilen mit demselben Ziel, Austritt vor Eintritt, Wert länger als das Feld, nicht lesbare Zeichen |
| Übernahme | in einer Transaktion unter Sperre; abgelehnt, wenn sich der Datenbestand seit dem Probelauf geändert hat (Prüfsumme des Probelaufs) |
| Bericht | CSV mit allen bzw. nur den problematischen Zeilen; Audit-Eintrag mit Zählung, ohne Inhalte |
| Rückexport | aus der Datenbank; unveränderte Felder werden mit ihrem Originaltext ausgegeben (`external_identities.source_values`), geänderte im gewählten Datumsformat; Reihenfolge nach DBINDEX. Die künstliche Testdatei kommt nach Import und Export byte-gleich zurück (AT-01) |

Ein freies Spaltenmapping gibt es nicht: Das Profil „WISO – Mitgliederstammdaten“ erwartet die feste Spaltenliste.
Weitere Profile (andere WISO-Exporte) folgen mit Phase 0.7 bzw. nach Eingang der Beispieldateien (OE-05).
**Noch offen:** Abgleich mit echten Exporten (Kodierung, Datumsformat, Zeilenenden, Bedeutung von ART, AKTIVVON,
AKTIVBIS).

## 3. Vom Auftraggeber benötigte Exporte (OE-05)

Bitte je Format eine **kleine Beispieldatei mit erfundenen Werten in der Originalstruktur** (gleiche Spalten,
gleiche Kodierung, gleiche Zeilenenden, gleiches Datums- und Zahlenformat wie der echte Export). Echte Namen,
Anschriften, IBAN oder Beträge bitte nicht senden.

| Nr. | Export | Fragen dazu |
|---|---|---|
| E-01 | Mitgliederstammdaten (vorhanden laut Pflichtenheft) | Welche Kodierung erzeugt WISO (UTF-8 mit BOM oder Windows-1252)? Zeilenenden? Datumsformat? Werden alle Felder in Anführungszeichen gesetzt? |
| E-02 | Werteliste **ART** | Welche Werte kommen vor und was bedeuten sie (Mitglied, Interessent, Spender …)? |
| E-03 | **AKTIVVON / AKTIVBIS** gegenüber EINTRITTSDATUM / AUSTRITTSDATUM | Bedeutung, Zusammenhang, Verhalten bei ruhender Mitgliedschaft |
| E-04 | Bankverbindungen und SEPA-Mandate | Mandatsreferenz, Datum der Unterschrift, Mandatstyp, letzte Nutzung, Zuordnung zum Mitglied (DBINDEX?) |
| E-05 | Beitragssätze und Beitragszuordnungen | Tarife, Intervalle, Fälligkeiten, individuelle Beträge, Gültigkeiten |
| E-06 | Offene Forderungen / Rechnungen | Nummern, Zeiträume, Beträge, Status, Zahlungen |
| E-07 | Konten und Bankumsätze/Buchungen | Kontostartbestände, Kategorien, Splitbuchungen |
| E-08 | Dokumente/Belege | Ist ein Export möglich? Sonst schreibgeschütztes Altarchiv |
| E-09 | INDIVIDUELL1–20 | Beschriftung und Bedeutung jedes genutzten Zusatzfeldes |
| E-10 | Historische Reichweite | Ab welchem Jahr sollen Daten übernommen werden? |

## 4. Ablauf der Stichtagsmigration (Phase 0.9, Entwurf)

1. Sicherung der neuen Installation.
2. Exporte aus WISO zum Stichtag ziehen (beim Auftraggeber, im Vereinsnetz).
3. Probelauf je Format; Fehlerbericht klären.
4. Import in Reihenfolge: Kontakte/Mitglieder → Bankverbindungen/Mandate → Tarife/Zuordnungen → offene Posten → Konten/Startsalden.
5. Abstimmung: Anzahl aktiver/inaktiver Mitglieder, Stichprobe aller Felder, gültige Mandate, offene Beiträge, Salden gegen WISO und Kontoauszug.
6. Protokoll der Übernahmelücken; Bestätigung durch den Auftraggeber (AT-15).
7. Parallelbetrieb; Sperre gegen Doppelabrechnung (keine Abrechnung in beiden Systemen für dieselbe Periode).
