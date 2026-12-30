# Migration von WISO MeinVerein Desktop

| Merkmal | Wert |
|---|---|
| Stand | 21.12.2026, Version 0.2.2 |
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
| Hochladen | Datei bis 20 MB; SHA-256, Größe, Kodierung, BOM, Zeilenenden und Datumsformat werden am Importlauf gespeichert; Originaldatei geschützt in der Datenbank bis zur Löschung von Hand, spätestens 90 Tage nach dem Hochladen automatisch (OE-17) |
| Probelauf | rein lesend; je Zeile Aktion (neu, aktualisieren, unverändert, übersprungen, zu prüfen, fehlerhaft), Meldungen mit Spalte und geplante Änderungen vorher/nachher |
| ART | jeder vorkommende Wert wird je Import einer Bedeutung zugeordnet (Mitglied/Kontakt, Person/Organisation); der Originalwert bleibt am Kontakt (`art_raw`) |
| Zuordnung vorhandener Einträge | 1. Quelle `wiso` + DBINDEX; 2. gleiche Nummer nur nach ausdrücklicher Bestätigung; E-Mail und Name + Geburtsdatum nur als Hinweis, nie automatisch |
| Fehler je Zeile | doppelter DBINDEX oder doppelte Nummer in der Datei, Nummer eines anderen WISO-Kontakts, zwei Zeilen mit demselben Ziel, Austritt vor Eintritt, Wert länger als das Feld, nicht lesbare Zeichen |
| Übernahme | in einer Transaktion unter Sperre; abgelehnt, wenn sich der Datenbestand seit dem Probelauf geändert hat (Prüfsumme des Probelaufs) |
| Bericht | CSV mit allen bzw. nur den problematischen Zeilen; Audit-Eintrag mit Zählung, ohne Inhalte |
| Rückexport | aus der Datenbank; unveränderte Felder werden mit ihrem Originaltext ausgegeben (`external_identities.source_values`), geänderte im gewählten Datumsformat; Reihenfolge und Schreibweise der Anführungszeichen wie in der Quelldatei (ab 0.2.1). Beide künstlichen Testdateien kommen nach Import und Export byte-gleich zurück (AT-01) |

Ein freies Spaltenmapping gibt es nicht: Das Profil „WISO – Mitgliederstammdaten“ erwartet die feste Spaltenliste.
Weitere Profile (andere WISO-Exporte) folgen mit Phase 0.7 bzw. nach Eingang der Beispieldateien (OE-05).
### 2.1 Strukturmerkmale des Originalexports (21.12.2026)

Am 21.12.2026 lag ein Mitgliederexport aus WISO MeinVerein vor. Er enthielt echte Daten und wurde deshalb weder
gespeichert noch als Test verwendet (V-X-04). Übernommen wurden nur die folgenden Strukturmerkmale. Die Testdatei
`backend/tests/fixtures/wiso/mitglieder_wiso_schreibweise.csv` bildet sie mit erfundenen Werten nach.

| Merkmal | Beobachtung | Folge (ab 0.2.1, Bedeutungen ab 0.2.2) |
|---|---|---|
| Kopfzeile | genau die 55 Spalten des Pflichtenhefts in derselben Reihenfolge | unverändert |
| Kodierung | Windows-1252 (Umlaute und „ß“ als Einzelbyte), keine BOM | Voreinstellung beim Import und beim Rohdatenexport: Windows-1252 |
| Anführungszeichen | jeder Wert in Anführungszeichen, auch leere; **Anführungszeichen im Wert werden nicht verdoppelt** (z. B. Vereinsname mit Zusatz in Anführungszeichen) | Der Import liest diese Schreibweise; vorher wurde die ganze Datei abgelehnt. Der Rohdatenexport schreibt wieder so |
| Datumsformat | TT.MM.JJJJ | unverändert |
| Zeilenenden | nicht geprüft | CRLF und LF werden gelesen; der Rohdatenexport übernimmt Zeilenende und Dateiende (mit oder ohne Zeilenende nach der letzten Zeile) der Quelldatei (0.3.6) |
| NUMMER | fünfstellige Nummern mit Tausenderpunkt (Muster `10.000`) | bleibt Text; die automatische Vergabe erzeugt dieselbe Schreibweise und setzt oberhalb der höchsten Nummer fort (OE-08, 0.2.2) |
| ART | nur die Werte `0` und `1`; bei `1` Anrede und Vorname, bei `0` Firmen und Einrichtungen | bestätigt: 1 = natürliche Person, 0 = juristische Person; im Import vorbelegt und änderbar (0.2.2) |
| Mitgliedschaft | auch Organisationen haben Mitgliedsnummer und Eintrittsdatum | bestätigt: alle Einträge sind Mitglieder (0.2.2) |
| FAMILIENSTATUS | Zahlencodes `0`, `1`, `2` | Schlüssel 0 = keine Angabe, 1 = ledig, 2 = verheiratet, 3 = geschieden, 4 = verwitwet; in der Maske als Auswahl, unbekannte Werte bleiben erhalten und werden gemeldet (0.2.2) |
| AKTIVVON/AKTIVBIS | fast immer leer; AKTIVBIS vereinzelt gleich dem Austrittsdatum | als Datum mit Historie geführt, in der Liste filterbar (Stichtag, angegeben/nicht angegeben) und exportierbar; ohne Wirkung auf den Status (0.2.2) |
| Reihenfolge | Datensätze nicht nach DBINDEX sortiert, DBINDEX mit Lücken | Rückexport in der Reihenfolge der Quelldatei |
| Sonstiges | Mitglieder ohne Eintrittsdatum, Eintritt/Austritt in der Zukunft (Saison), Leerzeichen am Wertende, dieselbe Organisation mehrfach mit unterschiedlichem Zusatz und gleicher E-Mail-Adresse, Ansprechpartner bei Organisationen, Sonderzeichen wie Halbgeviertstrich | Status „ohne Eintrittsdatum“ bzw. abgeleitet; Leerzeichen bleiben erhalten (Hinweis); gleiche E-Mail innerhalb einer Datei ist kein Dublettenhinweis |

| INDIVIDUELL1–20 | alle leer | werden nicht übernommen (Vorgabe des Vereins); vorhandene Werte meldet der Probelauf als Hinweis, sie bleiben in der Importquelle und gehen in den Rückexport ein, solange in der Anwendung kein eigener Wert gepflegt ist (0.2.2) |

**Noch offen:** Abnahme auf dem System des Vereins nach `ABNAHME_AT-01.md`; eine Regel, wie AKTIVVON/AKTIVBIS
ausgewertet werden sollen, sobald der Verein sie braucht.

### 2.2 Mitgliederliste (CSV, ab 0.3.7)

Zusätzlich zum WISO-Export liest der Import eine einfache Mitgliederliste mit 16 Spalten (Vorgabe des Vereins vom
22.12.2026; Spaltenaufbau und Regeln im Benutzerhandbuch §7.1). Festlegungen des Vereins: **Kategorie** ist die
**Funktion** im Verein (Stammdaten, mehrere je Mitglied mit Zeitraum), **Spende** ist der **zzgl. Beitrag**, der
**Tarif** wird im Probelauf gewählt, die **IBAN** wird schon jetzt verschlüsselt übernommen, **Ortsteil** ist ein
eigenes Feld. Getestet nur mit der erfundenen Datei
`backend/tests/fixtures/mitgliederliste/mitgliederliste_fiktiv.csv`.

## 3. Vom Auftraggeber benötigte Exporte (OE-05)

Bitte je Format eine **kleine Beispieldatei mit erfundenen Werten in der Originalstruktur** (gleiche Spalten,
gleiche Kodierung, gleiche Zeilenenden, gleiches Datums- und Zahlenformat wie der echte Export). Echte Namen,
Anschriften, IBAN oder Beträge bitte nicht senden.

| Nr. | Export | Fragen dazu |
|---|---|---|
| E-01 | Mitgliederstammdaten (vorhanden laut Pflichtenheft) | Welche Kodierung erzeugt WISO (UTF-8 mit BOM oder Windows-1252)? Zeilenenden? Datumsformat? Werden alle Felder in Anführungszeichen gesetzt? |
| E-02 | Werteliste **ART** | Welche Werte kommen vor und was bedeuten sie (Mitglied, Interessent, Spender …)? |
| E-03 | **AKTIVVON / AKTIVBIS** gegenüber EINTRITTSDATUM / AUSTRITTSDATUM | Bedeutung, Zusammenhang, Verhalten bei ruhender Mitgliedschaft |
| E-04 | Bankverbindungen und SEPA-Mandate (**entfällt für Mandate:** nach F-2 vom 23.12.2026 werden Mandate von Hand erfasst; IBAN kommen aus der Mitgliederliste, 0.3.7) | Mandatsreferenz, Datum der Unterschrift, Mandatstyp, letzte Nutzung, Zuordnung zum Mitglied (DBINDEX?) |
| E-05 | **entfällt** nach Z-3 vom 28.12.2026: Beiträge über die Mitgliederliste (CSV) oder von Hand; Beitragssätze und Beitragszuordnungen | Tarife, Intervalle, Fälligkeiten, individuelle Beträge, Gültigkeiten |
| E-06 | Offene Forderungen / Rechnungen (nach B-15 nur optionaler Abgleich; offene Posten bleiben in WISO) | Nummern, Zeiträume, Beträge, Status, Zahlungen |
| E-07 | **entfällt** nach Z-3 vom 28.12.2026: Kontostartbestände von Hand, Umsätze per Kontoauszug-Import; Konten und Bankumsätze/Buchungen (Lieferung später, C-2; spätestens für 0.4) | Kontostartbestände, Kategorien, Splitbuchungen |
| E-08 | Dokumente/Belege | Ist ein Export möglich? Sonst schreibgeschütztes Altarchiv |
| E-09 | INDIVIDUELL1–20 | Beschriftung und Bedeutung jedes genutzten Zusatzfeldes |
| E-10 | Historische Reichweite | Ab welchem Jahr sollen Daten übernommen werden? |

## 4. Ablauf des Umstiegs (ab 0.9.0, Entscheidungen Q-B bis Q-D und M-1 bis M-8)

Echte Vereinsdaten werden ausschließlich in der Installation des Vereins verarbeitet (V-X-04): Exporte aus WISO,
Testmigration und Abgleich laufen dort, nie in der Entwicklungsumgebung, in Tickets oder in der CI.

### 4.1 Testmigration (beliebig oft)

1. Sicherung der Installation (`scripts/backup.sh`, Betriebshandbuch).
2. Exporte aus WISO zum gewünschten Stichtag ziehen (Mitgliederstammdaten, ggf. Mitgliederliste CSV, §2).
3. Unter Mitglieder → Import je Datei einen **Probelauf**; Fehlerbericht klären, erst dann übernehmen.
   Reihenfolge: Kontakte/Mitglieder → Bankverbindungen und Beiträge (Mitgliederliste) → Mandate von Hand →
   Konten und Kassen mit Anfangsbestand (Finanzen → Konten).
4. Unter Finanzen → **Datenübernahme** den Stichtag festlegen (erster Tag eines Geschäftsjahres, M-8) und ein
   Abstimmungsprotokoll anlegen (z. B. „Testmigration 1“).
5. Die Werte aus WISO zum Stichtag eintragen. Die Anwendung stellt ihre Werte daneben:
   - Kontakte und Mitglieder: Kontakte insgesamt, Mitglieder insgesamt, aktiv am Stichtag, ausgetreten vor dem
     Stichtag (jeweils ohne archivierte);
   - je Beitrag (ohne Spenden aus dem Pool): Anzahl der am Stichtag gültigen Zuordnungen und Jahressumme
     (Betrag am Stichtag zuzüglich zzgl. Betrag, auf zwölf Monate gerechnet; einmalige Beiträge mit ihrem Betrag);
   - Kontakte mit gültiger Bankverbindung, gültige SEPA-Mandate am Stichtag;
   - je Vereinskonto und Kasse der Bestand zu Beginn des Stichtags (Anfangsbestand plus Umsätze vor dem Stichtag);
   - beliebige **freie Zeilen** für Werte, die die Anwendung nicht kennt (beide Werte von Hand).
6. Jede Abweichung und jede Zeile ohne WISO-Wert braucht eine Begründung (mindestens 10 Zeichen, M-3).
   Anzahlen müssen genau, Beträge auf den Cent übereinstimmen.
7. Ergebnis klären, ggf. Daten korrigieren und erneut importieren; das Protokoll bleibt Entwurf, bis es stimmt.
   Entwürfe lassen sich löschen.

### 4.2 Abnahme der Übernahme (AT-15)

1. Protokoll **vorlegen**: Die Werte der Anwendung werden dabei festgehalten.
2. Zwei verschiedene Personen mit dem Recht `migration.reconcile` **bestätigen** (die vorlegende Person darf eine
   davon sein, M-4). Mit der zweiten Bestätigung entsteht das PDF; das Protokoll ist danach unveränderlich, auch in
   der Datenbank, und lässt sich nicht löschen (M-7).
3. Wer einen Fehler findet, **weist zurück** (Grund Pflicht); das Protokoll wird wieder ein Entwurf, vorhandene
   Bestätigungen entfallen.
4. Das PDF zu den Vereinsunterlagen nehmen.

### 4.3 Stichtag und Parallelbetrieb (Q-C, Q-D, B-15)

1. Stichtag ist der **nächste Geschäftsjahresbeginn** nach bestandener Testmigration und Abnahme.
2. Unter Beiträge → Abrechnungseinstellungen den **Abrechnungsbeginn** auf denselben Tag setzen. Zeiträume, die davor
   beginnen, rechnet VAMIREO.verein nicht ab; die Seite Datenübernahme und das PDF weisen auf einen fehlenden oder
   abweichenden Abrechnungsbeginn hin (M-8).
3. Ab dem Stichtag rechnet nur VAMIREO.verein ab. WISO führt nur die alten offenen Posten zu Ende und bleibt lesbar;
   in WISO keine Beitragsläufe für Zeiträume ab dem Stichtag.
4. Drei Monate lang an jedem Monatsende Mitgliederzahlen und Kontostände beider Programme vergleichen. Dieser
   Monatsvergleich läuft **außerhalb der Anwendung** (M-6), z. B. mit der Mitgliederstatistik (Mitglieder →
   Statistik) und den Kontoständen (Finanzen → Konten) gegenüber den Auswertungen in WISO; Ergebnis mit Datum und
   Namen zu den Vereinsunterlagen.

### 4.4 Ablösung von WISO

Nach drei Monaten ohne ungeklärte Abweichung und nach Abnahme durch den Verein wird WISO abgelöst. Eine letzte
Datensicherung aus WISO verbleibt nach den Aufbewahrungsfristen beim Verein; eine Löschung von Altbeständen erfolgt
nur mit Freigabe des Vereins.
