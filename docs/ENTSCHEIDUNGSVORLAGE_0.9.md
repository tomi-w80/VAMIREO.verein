# Entscheidungsvorlage Phase 0.9 – Testmigration, Parallelbetrieb, Abschluss bis 1.0 (OE-43)

Stand 29.12.2026 (Q-A bis Q-H am 29.12.2026 beantwortet; alle Fragen entschieden). Die Pakete beschreibt
`KONZEPT_PHASE_0.9.md` §2. Detailfragen zu jeder Version folgen, bevor sie gebaut wird.

| Nr. | Frage | Vorschlag | Gebraucht für | Status |
|---|---|---|---|---|
| Q-A | **Echter Bankabruf (V-F-02, AT-05):** FinTS vor 1.0 bauen? | FinTS nach ADR 0001 nur lesend (Saldo, Umsätze), Lastschriften weiter als Datei; der Verein klärt parallel OE-04 und die Produktregistrierung; Echttest erst nach ausdrücklicher Freigabe | 0.9.1 | **entschieden** (29.12.2026, Verein): wie vorgeschlagen |
| Q-B | **Abstimmung bei der Datenübernahme (V-I-06, AT-15)** | Protokoll in der Anwendung: Vergleichswerte aus WISO eintragen, Werte der Anwendung daneben, Abweichungen begründen, zwei Personen bestätigen, PDF | 0.9.0 | **entschieden** (29.12.2026, Verein): wie vorgeschlagen |
| Q-C | **Parallelbetrieb (V-G-05)** | Umstieg zum Stichtag: ab dann rechnet nur VAMIREO.verein ab (B-15), WISO führt nur alte offene Posten zu Ende und bleibt lesbar; drei Monate monatlicher Vergleich, dann Ablösung nach Abnahme | 0.9.0 | **entschieden** (29.12.2026, Verein): wie vorgeschlagen |
| Q-D | **Stichtag des Umstiegs** | nächster Geschäftsjahresbeginn nach bestandener Testmigration und Abnahme; Datum wird nach der Testmigration festgelegt | 0.9.0 | **entschieden** (29.12.2026, Verein): wie vorgeschlagen |
| Q-E | **E-Mail-Benachrichtigungen (TA-M08)** | je Art in den Benutzereinstellungen, Voreinstellung aus; nur Hinweistext und Link | 0.9.2 | **entschieden** (29.12.2026, Verein): wie vorgeschlagen |
| Q-F | **Schulung** | Kurzanleitung je Rolle und ein Skript für eine Übungsinstallation mit erfundenen Daten | 0.9.4 | **entschieden** (29.12.2026, Verein): wie vorgeschlagen |
| Q-G | **Restpunkte vor 1.0** | PDF der Mitgliederliste und Löschliste für Belege; freies Spaltenmapping und Hilfe-Verweise nach 1.0 | 0.9.2, 0.9.3 | **entschieden** (29.12.2026, Verein): PDF der Mitgliederliste, Löschliste für Belege **und Hilfe-Verweise „?“** vor 1.0; freies Spaltenmapping (V-I-03) nicht vor 1.0 (freigegebene Abweichung) |
| Q-H | **Gerätetests (TA-W04) und Wiederherstellung (AT-14)** | Checkliste, der Verein testet auf eigenen Geräten; AT-14 automatisch in der CI | 0.9.0, 0.9.4 | **entschieden** (29.12.2026, Verein): wie vorgeschlagen |
