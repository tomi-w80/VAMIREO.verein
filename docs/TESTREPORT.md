# Testreport – VAMIREO.verein

Ergebnisse je Version. Nicht ausgeführte Tests sind als solche aufgeführt; Tests gegen Testsysteme sind als
**Simulation** gekennzeichnet (TA-T03). Testdaten sind ausschließlich fiktiv (V-X-04).

## Version 0.9.4 – 02.01.2027

**Anlass:** Übungsinstallation mit Übungsmodus und erfundenen Übungsdaten, Kurzanleitungen je Rolle mit
Bildschirmfotos, Abnahmeunterlagen für 1.0, Bereinigung der Anforderungsmatrix (AB-1 bis AB-4, OE-52; Festlegungen
ÜB-1 bis ÜB-6, OE-53). Alle Daten sind erfunden („Übungsverein Musterstadt e. V.“).

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 736 bestanden (lokal, volle Suite, 10,5 min) |
| Davon neu (`tests/api/test_training.py` 6, `test_training_data.py` 5) | Kennzeichnung im Branding; jedes PDF trägt „ÜBUNG“ auf jeder Seite, Querformat bleibt; unlesbare Daten unverändert; E-Mails mit „[ÜBUNG]“ bleiben ausstehend, SMTP-Test gesperrt; FinTS im Übungsmodus aus; Übungsdaten nur im Übungsmodus und nur in eine leere Datenbank, zweiter Lauf abgelehnt, Abweisung über die Kommandozeile; vollständiger Lauf mit Anmeldung der Übungskonten; Prüfziffern der erfundenen IBAN |
| Übungsdaten über die Kommandozeile (`verein-cli training-data`, lokale Testdatenbank im Übungsmodus) | 8 Übungskonten, 60 Kontakte, 50 Rechnungen (8 offen), 1 Lastschriftstapel mit Rücklastschrift, 47 Umsätze, 27 festgeschriebene Buchungen, 5 Belege (mit Virenprüfung), 6 Budgets, 5 Mahnvorschläge |
| `scripts/uebung.sh` | Probelauf mit Docker-Attrappe: `.env.uebung` mit eigenem Projekt, Port 8491, eigenen Secrets, Übungsmodus und Simulation; Befehle mit `--env-file .env.uebung`; Passwort über die Standardeingabe; `entfernen` löscht nur Übungs-Secrets und `.env.uebung`; Start verweigert, wenn `.env.uebung` nicht auf das Übungsprojekt zeigt. **Nicht ausgeführt:** Lauf mit echtem Docker-Compose-Stack (nur beim Verein) |
| Bildschirmfotos (`npm run screenshots`, lokale Server im Übungsmodus) | 9 Fotos erzeugt und gesichtet: Übungsband sichtbar, nur erfundene Daten. Datumsfelder erscheinen im Format des kopflosen Browsers (mm/dd/yyyy) |
| ruff, ruff format, mypy (195 Dateien) | ohne Befund |
| Oberfläche: ESLint, TypeScript, Prettier, Vitest, Build | 127 bestanden (3 neu: Übungsband und Titel; jeder Bildverweis im Handbuch zeigt auf eine Datei in `docs/bilder`, fremde Bilder werden nicht geladen), Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx, E-Mail-Simulation Mailpit mit Worker) | 40 bestanden |

**Nicht geprüft:** Übungsinstallation auf einem echten Docker-Host neben einer echten Installation (Speicherbedarf,
gleichzeitiger Betrieb); Übungsmodus im Compose-Stack mit nginx (Kennzeichnung der PDFs ist im Backend getestet);
Gerätetest (`GERAETETEST.md`, beim Verein).

## Version 0.9.3 – 02.01.2027

**Anlass:** Löschliste für Buchhaltungsunterlagen (TA-X06, OE-15); Entscheidungen LB-1 bis LB-4 (OE-50), Festlegungen
RR-1 bis RR-6 (OE-51). Nur fiktive Daten; die Fälligkeiten ab 2035 werden in den Tests mit einer verstellten Uhr
geprüft.

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 725 bestanden (lokal, volle Suite, 12 min) |
| Davon neu (`tests/api/test_records_retention.py` 3, `test_records_retention_letters.py` 1, `test_records_retention_debits.py` 1) | Fälligkeiten 8 und 10 Jahre; vor Ablauf nichts fällig; Sperre bei offenem Betrag und bei nicht festgeschriebenen Buchungen, nach Erledigung frei; Vorschlag, doppelter Vorschlag abgelehnt, eigene Freigabe abgelehnt, Freigabe durch zweite Person; Rechnungen ohne Kontakt, Kopien und PDF gelöscht, danach nicht mehr abrufbar; Zuwendungen und Bestätigungen erst nach 10 Jahren; Belege: Datei gelöscht, Abruf „Datei gelöscht“; Förderprojekt mit „Aufbewahren bis“ ausgenommen und später fällig; Mahnschreiben, Kontoauszug-Import und Lastschriftstapel bereinigt; Schutz-Trigger greifen außerhalb der Freigabe weiter; Audit nur mit Anzahlen |
| Datenbank | Migration 0036 hin, zurück zu 0035 und wieder hin; `alembic check` ohne Abweichung |
| ruff, ruff format, mypy (193 Dateien) | ohne Befund |
| Oberfläche: ESLint, TypeScript, Prettier, Vitest, Build | 124 bestanden (1 neu: Bezeichnung, Anzahlen, Ergebnistext, Warnhinweis und Schlüssel der Jahreseinträge), Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx, E-Mail-Simulation Mailpit mit Worker) | 40 bestanden. Ein erster Lauf scheiterte am ersten Test, weil die Server noch nicht bereit waren (39 nicht ausgeführt); einzeln und im Wiederholungslauf bestanden. Kein Fehler der Anwendung. Ein eigener Browser-Test für Jahreseinträge fehlt, weil diese erst ab 2035 fällig werden |
| CI auf GitHub ([53321138526](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/53321138526)): backend, frontend, e2e (Compose-Stack mit nginx), images | alle vier Jobs bestanden; Backend 725 bestanden, Browser 40 bestanden, Sicherheitsprüfung und ZAP-Basisscan ohne neuen Fehler (4 bekannte Hinweise), Sicherung und Wiederherstellung sowie Restore-Test AT-14 bestanden (Migration 0036 im Compose-Stack angewendet), Schwachstellenprüfung mit den Ausnahmen OE-19 und OE-46 ohne weiteren Befund |

**Nicht geprüft:** Bereinigung mit großen Datenmengen (Hunderte Rechnungen je Jahr); Anzeige der Jahreseinträge im
Browser (nur Vitest); Bereinigung mit echten Vereinsdaten (frühestens 2035).

**Rückmeldung des Vereins zu 0.9.3 (Angabe des Auftraggebers, kein eigener Test):** Tag `v0.9.3` gesetzt, Update
beim Verein am 02.01.2027 durchgelaufen (Migration 0036).

## Version 0.9.2 – 01.01.2027

**Anlass:** Benachrichtigungen per E-Mail je Art (TA-M08, TA-K04), drei neue Hinweise, Mitgliederliste als PDF
(V-M-01), Hilfe-Verweise „?“ (TA-H07); Entscheidungen NB-1 bis NB-4 (OE-49). Nur fiktive Daten; E-Mails nur an die
Simulation Mailpit bzw. die Test-Ausgangswarteschlange.

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 720 bestanden (lokal, volle Suite, 12 min) |
| Davon neu (`tests/api/test_notification_email.py` 5, `tests/api/test_member_lists.py` 2) | Angebotene Arten nach Rechten, Speichern mit Audit nur bei Änderung, unbekannte Art abgelehnt; Mahnvorschläge höchstens einmal täglich, E-Mail nur bei gewählter Art, ohne Namen und Beträge; Hinweis „Entwurf wartet auf Freigabe“ nur mit Vier-Augen-Prinzip und nicht an die anlegende Person; fällige Löschliste höchstens einmal im Monat; fehlgeschlagene Benachrichtigungsmail löst keine weitere E-Mail aus. Mitgliederliste als PDF: Spalten und Reihenfolge, Sortierung, Querformat, Audit; Grenze von 5.000 Einträgen |
| Datenbank | Migration 0035 (Spalte `users.notification_email`); `alembic check` ohne Abweichung |
| ruff, ruff format, mypy (192 Dateien) | ohne Befund |
| Oberfläche: ESLint, TypeScript, Prettier, Vitest, Build | 123 bestanden (3 neu: jeder Hilfe-Verweis zeigt auf einen vorhandenen Handbuchabschnitt, jede Route hat einen Verweis, feste Pfade vor Platzhaltern), Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx, E-Mail-Simulation Mailpit mit Worker) | 40 bestanden, davon neu: E-Mail je Art wählen, speichern und nach Neuladen erhalten (barrierefrei), „?“ öffnet den Handbuchabschnitt im neuen Tab, „Liste als PDF“ liefert ein PDF. Vorläufe: Der neue Test suchte die Sprungmarke zuerst mit einem ungültigen CSS-Selektor (Test korrigiert) und war nicht wiederholbar (stellt jetzt den Ausgangszustand wieder her); ein Lauf ohne frisches Test-Postfach schlug im Portal-Test fehl, weil noch eine Bestätigungsmail des Vorlaufs darin lag; mit frischem Postfach bestanden. Kein Fehler der Anwendung |
| CI auf GitHub ([53198770074](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/53198770074)): backend, frontend, e2e (Compose-Stack mit nginx), images | alle vier Jobs bestanden; Backend 720 bestanden, Browser 40 bestanden, Sicherheitsprüfung und ZAP-Basisscan ohne neuen Fehler (4 bekannte Hinweise), Restore-Test AT-14 bestanden, Schwachstellenprüfung mit den Ausnahmen OE-19 und OE-46 ohne weiteren Befund |

**Nicht geprüft:** Zustellung der Benachrichtigungsmails über den echten Mailserver des Vereins; Druckbild der
Mitgliederliste als PDF mit dem echten Vereinslogo und vielen Spalten; Hilfe-Verweise aller Seiten im Browser (im
Browser nur die Mitgliederliste; alle übrigen Verweise prüft der Vitest-Test gegen die Handbücher).

**Rückmeldung des Vereins zu 0.9.2 (Angabe des Auftraggebers, kein eigener Test):** Tag `v0.9.2` gesetzt, Update
beim Verein am 02.01.2027 durchgelaufen (Migration 0035).

## Version 0.9.1 – 01.01.2027

**Anlass:** FinTS-Abruf nur lesend (V-F-02, ADR 0001), sys → Bankanbindung, Kontostand laut Bank; Entscheidungen FT-1
bis FT-8 (OE-45), Festlegungen LL-1 bis LL-8 (OE-47). **Simulation:** Alle FinTS-Tests laufen gegen eine
nachgebildete Bank (`tests/fints_fake.py`) mit erfundenen Werten (fiktive PIN, TAN, Beispiel-IBANs, erfundene
Umsätze); es gab **keine Verbindung zu einer echten Bank**.

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 712 bestanden, 1 fehlgeschlagen (volle Suite, lokal, 6 min); der fehlgeschlagene Test wurde korrigiert und besteht einzeln (siehe unten) |
| Davon neu (`tests/unit/test_fints_adapter.py` 9, `tests/api/test_banking_fints.py` 3) | Adressprüfung (nur https, keine Zugangsdaten in der Adresse, nur Positivliste), TLS-Sitzung mit Zertifikatsprüfung und ohne Weiterleitungen; Kürzen der Rückmeldungen; Synchronisieren mit TAN über zwei Schritte ohne gespeicherte PIN; CAMT ohne Vormerkposten mit Saldo und ZIP bei mehreren Auszügen; MT940 mit TAN beim Abruf; App-Freigabe (ausstehend, dann bestätigt); Fehlerzuordnung ohne Bibliothekstext; gewähltes TAN-Medium; Dialogstand der echten Bibliothek enthält keine PIN. API: sys-Pflege mit Positivliste und Rechten (Lesen ohne Ändern, fachliche Rollen ohne Zugriff), Synchronisieren und Umsatzabruf bis zum Probelauf mit Kontostand laut Bank und Abweichung, falsche PIN mit Rückmeldung 9931 ohne Ziffernfolge, Auswahl des TAN-Mediums, Deaktivieren der Bank |
| Geändert (`tests/api/test_member_relations.py::test_credited_entry_jubilee_settings_and_lists`) | schlug am 01.01.2027 fehl: Der Test verlieh eine Ehrung am 02.01. des laufenden Jahres, das lag heute noch in der Zukunft und wurde zu Recht abgelehnt. Test auf den 01.01. umgestellt; kein Fehler der Anwendung |
| Geändert (`tests/api/test_banking.py`) | Übersicht enthält zusätzlich die Liste `banks` |
| Datenbank | Migration 0034 (Tabelle `fints_banks`, Spalten an Bankzugängen, Vorgängen und Vereinskonten); `alembic check` ohne Abweichung |
| ruff, ruff format, mypy (192 Dateien) | ohne Befund |
| Schwachstellenprüfung (`pip-audit`) | neue Abhängigkeit bleach 6.4.0 mit GHSA-g75f-g53v-794x (keine behobene Version); Ausnahme wie OE-19, Begründung OE-46 |
| Oberfläche: ESLint, TypeScript, Vitest, Build | 120 bestanden (1 neu), Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx, E-Mail-Simulation Mailpit mit Worker) | 39 bestanden, davon neu: sys → Bankanbindung ohne Schalter („nicht verfügbar“), Produkt-ID nur gekürzt angezeigt, Bank mit Server außerhalb der Positivliste abgelehnt, barrierefrei (axe) |
| CI auf GitHub ([53174290061](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/53174290061)): backend, frontend, e2e (Compose-Stack mit nginx), images | alle vier Jobs bestanden; Backend 713 bestanden (mit korrigiertem Test), Browser 39 bestanden, Sicherheitsprüfung und ZAP-Basisscan ohne neuen Fehler (4 bekannte Hinweise), Restore-Test AT-14 bestanden (22 Tabellen mit gleicher Prüfsumme, keine Dubletten), Schwachstellenprüfung mit Ausnahme OE-46 ohne weiteren Befund, Trivy ohne Befund |

**Nicht geprüft:** Verbindung zu einer echten Bank (AT-05, nur beim Verein nach Freigabe, OE-04 und Produkt-ID
offen); die Bankzugangsseite mit FinTS im Browser (in der Testumgebung ist FinTS ausgeschaltet; geprüft über die API
mit nachgebildeter Bank); photoTAN-Grafik mit einer echten Bank-App; Verhalten der Bankserver bei Zeitüberschreitung
und Teilantworten.

## Version 0.9.0 – 30.12.2026

**Anlass:** Datenübernahme mit Abstimmungsprotokoll (V-I-06, AT-15), Ablauf des Umstiegs (V-G-05), Restore-Test AT-14
(V-X-02); Entscheidungen M-1 bis M-8 (OE-44). Nur fiktive Daten (erfundene Mitglieder, Beiträge, Mandate, Konten und
Vergleichswerte).

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 701 bestanden (lokal, volle Suite, 9 min) |
| Davon neu (`tests/api/test_migration.py` 8) | Rechte (ohne `migration.reconcile` alles verboten, Rolle „Finanzen“ erlaubt); Stichtag nur am Geschäftsjahresbeginn, Hinweise zu fehlendem und abweichendem Abrechnungsbeginn; Protokoll nur mit Stichtag; Werte der Anwendung zum Stichtag (Kontakte, Mitglieder aktiv/ausgetreten, Jahressumme je Beitrag mit zzgl. Betrag und Intervall, Bankverbindungen, gültige Mandate, Bestand je Konto vor dem Stichtag); Eingabeprüfung (Anzahl ganzzahlig, Betrag auf den Cent, unbekannte Zeile); Begründungspflicht beim Vorlegen, zwei verschiedene Personen, PDF erst nach der zweiten Bestätigung; Datenbanksperre für bestätigte Protokolle; Zurückweisen mit Grund und Löschen nur im Entwurf |
| Geändert (`tests/api/test_billing.py::test_amount_follows_rate_at_invoice_date`) | schlug am 30.12. fehl, weil der Test ein Änderungsdatum am Monatsende (31.12.) wählte und der Vormonat auf den 30.11. gekürzt wurde; der Test wählt jetzt am 29. bis 31. den Monatsersten danach. Kein Fehler der Anwendung |
| Datenbank | Migration 0033 (Tabelle `reconciliations` mit Trigger); `alembic check` ohne Abweichung |
| ruff, ruff format, mypy (189 Dateien) | ohne Befund |
| Oberfläche: ESLint, TypeScript, Vitest, Build | 119 bestanden (4 neu), Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx, E-Mail-Simulation Mailpit mit Worker) | 38 bestanden, davon neu: Stichtag mit Prüfung auf Geschäftsjahresbeginn, Hinweis zum Abrechnungsbeginn, Protokoll anlegen, WISO-Wert mit Abweichung, Begründungspflicht beim Vorlegen, Entwurf löschen |
| Restore-Test AT-14 (`scripts/check-restore.sh`) | lokal nicht ausgeführt (braucht den Compose-Stack); läuft in der CI nach den Browser-Tests, Ergebnis siehe CI-Zeile |
| CI auf GitHub ([52797842570](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/52797842570)): backend, frontend, e2e (Compose-Stack mit nginx), images | alle vier Jobs bestanden; Browser 38 bestanden; Prüfskript „alle Prüfungen bestanden“, ZAP-Basisscan ohne neuen Fehler (4 akzeptierte Hinweise wie OE-33); AT-14: Sicherung nach Kontoauszug-Import und Beitragslauf, nachgestellter Datenverlust, Wiederherstellung mit identischen Prüfsummen in 22 Tabellen, vollständigem Audit-Protokoll und identischer Dokumentablage, keine doppelte Rechnung, Lastschrift oder Umsatz. Da die Browser-Tests keinen Lastschriftstapel anlegen, legt die CI vorher einen fiktiven Stapel „Testfall AT-14“ an. Vorläufe: Lauf [52791521799](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/52791521799) zuerst mit Abbruch des ZAP-Scans („Failed to access summary file“, Infrastruktur, bei Wiederholung bestanden), dann mit Abbruch von AT-14 wegen des fehlenden Lastschriftstapels (behoben) |

**Nicht geprüft:** Bestätigung durch zwei Personen und PDF im Browser (nur im Backend); Druckbild des PDF mit dem
echten Vereinslogo; Abgleich mit echten WISO-Werten (AT-15, nur beim Verein); große Datenmengen (nur im Rahmen der
Tests).

**Rückmeldung des Vereins zu 0.9.0 (Angabe des Auftraggebers, kein eigener Test):** Das Update auf `v0.9.0` ist auf
der Installation des Vereins durchgelaufen (Migration 0033). Zur Seite Datenübernahme und zur Testmigration liegt noch
keine Rückmeldung vor.

## Version 0.7.6 – 29.12.2026

**Anlass:** Budgets, Plan-Ist und Export für die Steuerberatung (V-A-03); Entscheidungen BU-1 bis BU-8, Festlegungen
KK-1 bis KK-8 (OE-42). Nur fiktive Daten (erfundene Kassenbuchungen, Projekte, Beträge und Kontonummern).

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 693 bestanden (lokal, volle Suite); `tests/api/test_budgets.py` nach der letzten Änderung (Summe je Kategorie) erneut 11 bestanden |
| Davon neu (`tests/api/test_budgets.py` 11) | Anlegen mit Ziel, Verwendung, Richtung, Geschäftsjahr und Eindeutigkeit; Plan-Ist mit Projektanteil, festgeschriebenem Anteil, Warnschwelle, Überschreitung und Kategoriesumme; Einnahmen ohne Stand; Ändern, Löschen, Vorjahr übernehmen; Förderbudget; Hinweis beim Zuordnen ohne Doppelzählung; Kachel; Export PDF/CSV/Excel; Kontonummern mit Prüfung und Versionskonflikt; Export Steuerberatung mit Geldtransit, „vorläufig“ und fehlenden Kontonummern; Rechte und Audit |
| Datenbank | Migration 0032 (Tabelle `budgets`, Kontonummer an Kosten-/Erlösarten und Vereinskonten mit Prüfregel); `alembic check` ohne Abweichung |
| ruff, ruff format, mypy (186 Dateien) | ohne Befund |
| Oberfläche: ESLint, TypeScript, Vitest, Build | 115 bestanden (3 neu), Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx, E-Mail-Simulation Mailpit mit Worker) | 37 bestanden, davon neu: Budget anlegen, Plan-Ist, Warnschwelle, Kontonummer mit Fehlerhinweis speichern, Exportstand |
| CI auf GitHub ([52574126621](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/52574126621)): backend, frontend, e2e (Compose-Stack mit nginx), images | alle vier Jobs bestanden; Browser 37 bestanden; Prüfskript „alle Prüfungen bestanden“; ZAP-Basisscan ohne Fehler (4 bekannte Hinweise) |

**Nicht geprüft:** Inhalt einer heruntergeladenen Datei im Browser (nur im Backend); Hinweis beim Zuordnen im Browser
(nur im Backend); Einlesen des Exports in die Software einer Steuerberatung; Druckbild des Plan-Ist-PDF mit dem echten
Vereinslogo; große Datenmengen (nur im Rahmen der Tests).

**Rückmeldung des Vereins zu 0.7.6 (Angabe des Auftraggebers, kein eigener Test):** Das Update auf `v0.7.6` ist auf
der Installation des Vereins durchgelaufen (Migration 0032). Zu Budgets und dem Export für die Steuerberatung liegt noch
keine Rückmeldung vor.

## Version 0.7.5 – 29.12.2026

**Anlass:** Gruppen, Haushalte, gesetzliche Vertretung, Ehrungen und Jubiläen (V-M-04); Entscheidungen I-1 bis I-8,
Festlegungen JJ-1 bis JJ-10 (OE-41). Nur fiktive Daten (erfundene Personen, Gruppen und Ehrungen).

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 682 bestanden (lokal, volle Suite) |
| Davon neu (`tests/api/test_member_relations.py` 10, je 1 in `test_applications.py` und `test_privacy.py`) | Gruppen mit Über-Gruppe, Ebenen, Schleifen, Filter mit Untergruppen; Haushalt mit Rollen, ein Haushalt je Kontakt, Auflösen, ein Brief je Haushalt; Vertretung verknüpft oder frei, Grenzen, Zustimmung, Filter; Übernahme aus dem Portal-Antrag; Ehrungen, Jubiläumsjahre, Jubiläums-, Ehrungs- und Haushaltsliste; Anonymisierung; Auskunft; Rechte |
| Datenbank | Migration 0031 (neue Tabellen, zwei Felder am Kontakt, Option am Rundschreiben); `alembic check` ohne Abweichung |
| ruff, ruff format, mypy (183 Dateien) | ohne Befund |
| Oberfläche: ESLint, TypeScript, Vitest, Build | 112 bestanden, Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx, E-Mail-Simulation Mailpit mit Worker) | 36 bestanden, davon neu: Gruppe mit Unter-Gruppe, Ehrungsart und Jubiläumsjahre, Gruppe, Haushalt und Ehrung am Kontakt, Historie, Filter Gruppe und Haushalt in der Mitgliederliste |
| CI auf GitHub ([52555843482](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/52555843482)): backend, frontend, e2e (Compose-Stack mit nginx), images | alle vier Jobs bestanden; Browser 36 bestanden; Prüfskript „alle Prüfungen bestanden“; ZAP-Basisscan ohne Fehler (4 bekannte Hinweise) |

**Nicht geprüft:** Druckbild der neuen Listen mit dem echten Vereinslogo; Rundschreiben „ein Brief je Haushalt“ im
Browser (nur im Backend); Übernahme der Vertretung aus einem echten Portal-Antrag im Browser (nur im Backend);
große Datenmengen (nur im Rahmen der Tests).

**Rückmeldung des Vereins zu 0.7.5 (Angabe des Auftraggebers, kein eigener Test):** Das Update auf `v0.7.5` ist auf
der Installation des Vereins durchgelaufen (Migration 0031). Zu Gruppen, Haushalten, Vertretung und Ehrungen liegt noch
keine Rückmeldung vor.

## Version 0.7.4 – 29.12.2026

**Anlass:** Rundschreiben und Listen (V-M-05); Entscheidungen G-1 bis G-8, Festlegungen HH-1 bis HH-10 (OE-40).
Nur fiktive Daten (erfundene Personen, Adressen und Texte).

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 672 bestanden (lokal, volle Suite); nach der Korrektur „leerer Entwurf“ die betroffene Datei erneut: 8 bestanden |
| Davon neu (`tests/api/test_member_lists.py` 8, `tests/api/test_circulars.py` 8) | Listen mit Filtern, Geburtstagsregeln, Etiketten, Grenzen und Rechten; Platzhalter, Briefanrede, Wegwahl; Kommunikation am Kontakt mit Prüfungen und Historie; Verteiler; Vorschau; Anhänge (PDF, Grenzen, Virus, Scanner aus); Versand mit SMTP-Testserver, gemeinsamem Anhang, Serienbrief und Historie; Löschliste und Anonymisierung |
| Datenbank | Migration 0030 (neue Tabellen, Kommunikationsfelder, gemeinsame Anhänge, Löschliste); `alembic check` ohne Abweichung |
| ruff, ruff format, mypy (177 Dateien) | ohne Befund |
| Oberfläche: ESLint, TypeScript, Vitest, Build | 108 bestanden, Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx, E-Mail-Simulation Mailpit mit Worker) | 35 bestanden, davon neu: Verteiler aus der Mitgliederliste, Platzhalterfehler, Vorschau, Versand mit Bestätigung, Kommunikation am Kontakt. Der neue Test fiel im ersten Lauf auf: Ein neuer Entwurf ohne Betreff wurde abgelehnt; jetzt darf ein Entwurf leer beginnen, der fehlende Betreff verhindert erst Testmail und Versand |
| Druckbild | Serienbrief mit erfundenen Angaben gerendert und angesehen: Brief auf dem Briefpapier ohne Positionen und Zahlungsangaben, Anhang dahinter |
| CI auf GitHub ([52535506754](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/52535506754)): backend, frontend, e2e (Compose-Stack mit nginx), images | alle vier Jobs bestanden; Browser 35 bestanden; Prüfskript „alle Prüfungen bestanden“; ZAP-Basisscan ohne Fehler (4 bekannte Hinweise) |

**Nicht geprüft:** Zustellung an echte Postfächer (nur Mailpit und SMTP-Testserver); Druckbild mit dem echten
Briefpapier des Vereins; Serienbrief und Etiketten auf echtem Drucker; große Empfängerzahlen (nur im Rahmen der Tests).

**Rückmeldung des Vereins zu 0.7.4 (Angabe des Auftraggebers, kein eigener Test):** Das Update auf `v0.7.4` ist auf
der Installation des Vereins durchgelaufen (Migration 0030). Zu Rundschreiben und Listen liegt noch keine Rückmeldung vor.

## Version 0.7.3 – 29.12.2026

**Anlass:** Spenden und Zuwendungsbestätigungen (V-S-01); Entscheidungen E-1 bis E-8, Festlegungen FF-1 bis FF-10 (OE-39).
Nur fiktive Daten (erfundene Personen, Beträge, Finanzamt und Steuernummer).

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 656 bestanden (lokal) |
| Davon neu (`tests/api/test_donations.py` 7) | Betrag in Worten; Prüfung des Bescheids (5 bzw. 3 Jahre, 29.02., Zukunft); Wortlaut je Bescheidart; Rechte (Administration und Abrechnung 403, nur `donations.manage` ohne Freigabe); Einzelbestätigung von der Spende von Hand bis zum Storno mit Nummer ZB, archiviertem PDF, Datenbanksperre, Druckliste und Audit; Sammelbestätigung erst nach Jahresende mit Anlage, Sperre von Zuordnung und Umsatz, Hinweis nach Rücklastschrift; Mitgliedsbeiträge bei E-1 „an“, veralteter Entwurf, maschinell erstellt per E-Mail (lokaler SMTP-Testserver) mit demselben PDF |
| Datenbank | Migration 0029 (neue Tabellen, Schutz-Trigger, Nummernkreis ZB); `alembic check` ohne Abweichung |
| ruff, ruff format, mypy (172 Dateien) | ohne Befund |
| Oberfläche: ESLint, TypeScript, Vitest, Build | 100 bestanden, Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx, E-Mail-Simulation Mailpit mit Worker) | 34 bestanden (vor und nach der Korrektur), davon neu: Zuwendungsbestätigungen mit Sperrhinweis ohne Bescheid, Dialog Spende erfassen, Sammelbestätigungen, Einstellungen mit Fehlermeldung (axe), Felder unter sys → Organisation, Nummernkreis ZB |
| Druckbild | Einzel- und Sammelbestätigung mit erfundenen Angaben gerendert und angesehen: Einzelbestätigung eine Seite, Sammelbestätigung mit Anlage auf Seite 2 |
| CI auf GitHub, erster Lauf ([52518250947](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/52518250947)) | backend, frontend, images bestanden; e2e 1 fehlgeschlagen: Mahnungen → Einstellungen, Meldung „Gespeichert.“ verschwand nach dem Neuaufbau des Formulars (Fehler seit 0.7.1, lokal nicht aufgetreten). Behoben, die Zuwendungsbestätigungen hatten denselben Aufbau |
| CI auf GitHub ([52522003093](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/52522003093)): backend, frontend, e2e (Compose-Stack mit nginx), images | alle vier Jobs bestanden; Browser 34 bestanden; Prüfskript ohne Fehler; ZAP-Basisscan je 64 bestanden, 0 Fehler, nur die akzeptierten Hinweise (X-5) |

**Nicht geprüft:** Wortlaut gegen das aktuelle BMF-Muster durch eine Steuerberatung (OE-39, vor dem Produktivbetrieb);
Druckbild mit dem echten Briefpapier des Vereins; vollständiger Ablauf mit Freigabe und Versand im Browser (im Backend
abgedeckt).

**Rückmeldung des Vereins zu 0.7.3 (Angabe des Auftraggebers, kein eigener Test):** Das Update auf `v0.7.3` ist auf
der Installation des Vereins durchgelaufen (Migration 0029). Zu den Zuwendungsbestätigungen liegt noch keine Rückmeldung vor.

## Version 0.7.2 – 29.12.2026

**Anlass:** Übersicht mit Kennzahlen und Sprung in die gefilterte Liste (V-UI-03); Festlegungen DB-1 bis DB-8 (OE-38).
Nur fiktive Daten.

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 649 bestanden (lokal) |
| Davon neu (`tests/api/test_dashboard.py` 4) | Administration ohne fachliche Rechte 403; Kacheln nur mit dem Recht der Zielliste; aktive Mitglieder, Eintritte und Austritte in 30 Tagen mit Verweisen, die verlinkte Mitgliederliste (neuer Filter Austritt ab/bis) liefert dieselben Personen; offene und überfällige Forderung, Zahlungseingang ohne Rechnung, Kassenstand, Verweis auf die Zuordnung nur mit `receivables.manage`; Ausgaben und Ergebnis im Geschäftsjahr, Umsatz ohne Zuordnung, fehlender Beleg, offene Anträge |
| Datenbank | keine Migration |
| ruff, ruff format, mypy (167 Dateien) | ohne Befund |
| Oberfläche: ESLint, TypeScript, Vitest, Build | 97 bestanden, Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx, E-Mail-Simulation Mailpit mit Worker) | 33 bestanden, davon neu: Übersicht mit Kacheln (axe), Klick auf „aktiv“, „davon überfällig“ und „Austritte“ öffnet die Liste mit dem Filter in Adresse und Feldern |
| CI auf GitHub ([52499887973](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/52499887973)): backend, frontend, e2e (Compose-Stack mit nginx), images | alle vier Jobs bestanden; Browser 33 bestanden; Prüfskript ohne Fehler; ZAP-Basisscan je 64 bestanden, 0 Fehler, nur die akzeptierten Hinweise (X-5) |

**Nicht geprüft:** Ladezeit der Übersicht mit großem Datenbestand (die Zahlen werden bei jedem Aufruf neu berechnet);
Kacheln Lastschriften und Kontostände mit Bankkonto und Kontoauszug im Browser (im Backend abgedeckt).

**Rückmeldung des Vereins zu 0.7.2 (Angabe des Auftraggebers, kein eigener Test):** Das Update auf `v0.7.2` ist auf
der Installation des Vereins durchgelaufen. Zur Übersicht liegt noch keine Rückmeldung vor.

## Version 0.7.1 – 29.12.2026

**Anlass:** Mahnwesen und Stundung (V-B-07, Entscheidungen C-1 bis C-8); Festlegungen DD-1 bis DD-8 (OE-37). Nur
fiktive Daten.

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 645 bestanden (lokal) |
| Davon neu (`tests/api/test_dunning.py` 9) | Regeln der Stufen mit Stundung, Lastschrift, Rückbuchung, Stapel, Zuordnungsvorschlag und Entwurf; Vorschläge je Zahler mit Mindestbetrag; Platzhalter; Ablauf Entwurf → Vorschau → Freigabe mit Nummer MA, Frist und archiviertem PDF; Mahnstufe in den offenen Posten; Unveränderlichkeit per Trigger; Druckliste mit Sammel-PDF; Folgestufe erst nach Fristablauf; Stundung mit Rechten, Ersetzen und Aufheben; erneute Prüfung bei Teilzahlung, Verwerfen, Vier-Augen-Prinzip; Warnung bei fehlendem Kontoauszug mit Bestätigung; Einstellungen mit Rechten, Platzhalter- und Gebührenprüfung, Mahngebühr als Rechnungsentwurf; E-Mail mit byte-gleichem PDF über die lokale SMTP-Simulation |
| Datenbank | Migration 0028 (vier neue Tabellen, Trigger, erweiterter Nummernkreis), `alembic check` ohne Abweichung |
| ruff, ruff format, mypy (165 Dateien) | ohne Befund |
| Oberfläche: ESLint, TypeScript, Vitest, Build | 94 bestanden, Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx, E-Mail-Simulation Mailpit mit Worker) | 32 bestanden, davon neu: Mahnungen mit Vorschlägen, Entwürfen und Einstellungen (Platzhalterhinweis, Ablehnung durch den Server, Vorschau, Speichern), Nummernkreis MA unter sys (axe) |
| CI auf GitHub ([52488774592](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/52488774592)): backend, frontend, e2e (Compose-Stack mit nginx), images | alle vier Jobs bestanden; Browser 32 bestanden; Prüfskript ohne Fehler; ZAP-Basisscan je 64 bestanden, 0 Fehler, nur die akzeptierten Hinweise (X-5) |

**Nicht geprüft:** Freigabe, Versand und Druckliste der Mahnungen sowie die Stundung im Browser (im Backend
abgedeckt; im Browser-Test gibt es keine überfällige Rechnung, weil die Testdaten das heutige Datum verwenden);
Druckbild des Mahnschreibens mit echtem Briefpapier des Vereins.

**Rückmeldung des Vereins zu 0.7.1 (Angabe des Auftraggebers, kein eigener Test):** Das Update auf `v0.7.1` ist auf
der Installation des Vereins durchgelaufen. Zu Mahnungen und Stundung liegt noch keine Rückmeldung vor.

## Version 0.7.0 – 28.12.2026

**Anlass:** Auswertungen (V-A-02): Mitgliederstatistik, Beitrags-Soll/Ist, Vorjahresvergleich, Excel-Export (XLSX),
Vereinslogo im PDF-Kopf; Festlegungen AA-1 bis AA-8 (OE-36). Nur fiktive Daten.

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 636 bestanden (lokal) |
| Davon neu (`tests/api/test_statistics.py` 9, dazu XLSX in `test_funding.py`) | Bestand am Stichtag ohne archivierte Kontakte und Nicht-Mitglieder, Eintritte/Austritte, künftige und ohne Eintrittsdatum getrennt, Aufteilungen mit Mehrfachzählung, Altersgruppen, Verlauf je Monat, Vorjahr; Soll/Ist mit Teilzahlung, Erlass, Storno und Entwurf außerhalb des Solls, Filter auf einen Beitrag; Rechte und Audit; XLSX mit denselben Werten wie CSV, typisierte Zellen, keine Formeln; Vereinslogo im PDF-Kopf |
| Datenbank | keine Migration in dieser Version |
| ruff, ruff format, mypy (161 Dateien) | ohne Befund |
| Oberfläche: ESLint, TypeScript, Vitest, Build | 91 bestanden, Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx, E-Mail-Simulation Mailpit mit Worker) | 31 bestanden, davon neu: Statistik und Beitrags-Soll/Ist mit Vorjahr (axe), Downloads Excel und CSV, Excel in den Auswertungen |
| CI auf GitHub ([52367819572](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/52367819572)): backend, frontend, e2e (Compose-Stack mit nginx), images | alle vier Jobs bestanden; Browser 31 bestanden; Prüfskript ohne Fehler; ZAP-Basisscan je 64 bestanden, 0 Fehler, nur die akzeptierten Hinweise (X-5). Der Job images brach im ersten Lauf an einer DNS-Zeitüberschreitung des GitHub-Runners zu docker.io ab (kein Fehler im Code) und bestand im Wiederholungslauf |

**Nicht geprüft:** Darstellung der Excel-Dateien in Microsoft Excel und LibreOffice (geprüft wurde der Dateiinhalt mit
`openpyxl`); Druckbild der neuen PDF-Auswertungen mit einem echten Vereinslogo.

**Rückmeldung des Vereins zu 0.7.0 (Angabe des Auftraggebers, kein eigener Test):** Das Update auf `v0.7.0` ist auf
der Installation des Vereins durchgelaufen. Zu den neuen Seiten und den Excel-Dateien liegt noch keine Rückmeldung vor.

## Version 0.6.4 – 28.12.2026

**Anlass:** Zweiter Faktor je Konto (Entscheidung OE-34); Festlegungen Y-1 bis Y-7 (OE-35). Nur fiktive Daten.

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 627 bestanden (lokal) |
| Davon neu (`tests/api/test_mfa_enforced.py` 7) | Verlangen beendet Anmeldungen ohne zweiten Faktor, Audit mit neuem Wert, Einrichtung vor jedem Zugriff, Code bei jeder Anmeldung, kein Selbst-Abschalten; bestehender zweiter Faktor behält Sitzungen; Aufheben; Zurücksetzen verlangt Neueinrichtung; Verzeichniskonto; nur mit `system.users.manage`; Administrationskonten immer vorgeschrieben |
| Migration 0027 auf leerer Datenbank, Rückweg und erneut, `alembic check` | ohne Abweichung |
| ruff, ruff format, mypy (159 Dateien) | ohne Befund |
| Oberfläche: ESLint, TypeScript, Vitest, Build | 88 bestanden, Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx, E-Mail-Simulation Mailpit mit Worker) | 30 bestanden, davon neu: Administration verlangt den zweiten Faktor, Spalte in der Benutzerliste, Anmeldung mit Passwortänderung und Einrichtung, Mein Konto ohne Abschalten |
| CI auf GitHub ([52336498156](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/52336498156)): backend, frontend, e2e (Compose-Stack mit nginx), images | alle vier Jobs bestanden; Browser 30 bestanden; Prüfskript ohne Fehler; ZAP-Basisscan je 64 bestanden, 0 Fehler, nur die akzeptierten Hinweise (X-5) |

**Nicht geprüft:** Anmeldung eines Verzeichniskontos und Windows-Anmeldung mit verlangtem zweiten Faktor im Browser (im
Backend derselbe Ablauf wie bei lokalen Konten; das Verzeichniskonto ist im Test nur beim Setzen des Schalters
abgedeckt).

**Rückmeldung des Vereins zu 0.6.4 (Angabe des Auftraggebers, kein eigener Test):** Das Update auf `v0.6.4` ist am
28.12.2026 auf der Installation des Vereins durchgelaufen. Das Portal bleibt dort ausgeschaltet. Zum Schalter „Zwei-Faktor
verlangen“ und zur erkannten Besucheradresse liegt noch keine Rückmeldung vor.

## Version 0.6.3 – 28.12.2026

**Anlass:** Abnahme des Mitgliederportals: Abnahmetest AT-12, Sicherheitsprüfung des öffentlichen Teils und der aus dem
Internet erreichbaren Anwendung (TA-X07), Betriebsanleitung; Festlegungen X-1 bis X-7 (OE-33). Alle Prüfungen nur gegen
die eigene Testumgebung, mit erfundenen Daten. Die Installation des Vereins wurde nicht gescannt.

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 620 bestanden (lokal) |
| Davon neu (`tests/api/test_portal_acceptance.py` 7) | AT-12: Aufnahme erst nach Annahme; historischer Tarif bleibt bei Änderung in der Zukunft (Rechnung des laufenden Jahres unverändert, nächste Rechnung zum neuen Tarif); fremder Zugriff verweigert (fremde Nummer, fremde Kennung, verbrauchte, gefälschte, abgelaufene und zweckfremde Links, interne Schnittstellen ohne Anmeldung). Missbrauch: keine Cookies und kein CORS; Steuerzeichen; zu große, kaputte und unbekannte Eingaben, Nachweis über 10 MB, ausführbare Datei als PDF. Besucheradresse |
| Migrationen bis 0026 auf leerer Datenbank, `alembic check` (keine neue Migration) | ohne Abweichung |
| ruff, ruff format, mypy (159 Dateien) | ohne Befund |
| Oberfläche: ESLint, TypeScript, Vitest, Build | 88 bestanden, Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx, E-Mail-Simulation Mailpit mit Worker) | 29 bestanden |
| Proxy-Grenze: `scripts/check-security.sh` gegen nginx mit der ausgelieferten Konfiguration vor dem Backend (lokal; nginx 1.27 statt 1.30 aus dem Image, weil der Image-Bau hier keinen Zugang zu den Paketquellen hat) | 41 Prüfungen bestanden: Sicherheits-Header auf `/portal/` und `/app/`, keine Serverversion, öffentliche Schnittstelle ohne Cookies und CORS, interne ohne Anmeldung 401, versteckte Pfade 404, 3 MB intern und 13 MB Portal → 413, 40 gleichzeitige Anfragen → 20 × 429 |
| ZAP-Basisscan (passiv) `/portal/` und `/app/` über nginx | je 60 bestanden, 0 Fehler, 2 Hinweise der Stufe „Information“ (verdächtige Kommentare im gebündelten Code: Fehlalarm; moderne Web-Anwendung) |
| ZAP-Scan der öffentlichen Schnittstelle (aktiv, 14 Endpunkte aus der Schnittstellenbeschreibung, direkt am Backend) | 113 bestanden, 0 Fehler, 2 Hinweise der Stufe „Gering“ (Zeitstempel im signierten Formular-Token: gewollt; Logo als WebP: gewollt); kein Serverfehler im Protokoll |
| CI auf GitHub, erster Lauf ([52271874276](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/52271874276)): backend, frontend, e2e (Compose-Stack mit nginx 1.30 aus dem Image), images | alle vier Jobs bestanden; Prüfskript ohne Fehler (19 × 429 bei 40 Anfragen); ZAP-Basisscan 0 Fehler, Hinweise: fehlende Permissions-Policy auf den Programmdateien unter `/app/assets/` (danach behoben), fehlende Cross-Origin-Embedder-Policy und nicht speicherbarer Inhalt (bewusst, X-5), verdächtige Kommentare und moderne Web-Anwendung (Information) |
| CI auf GitHub, Lauf nach der Korrektur ([52274920068](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/52274920068)) | alle vier Jobs bestanden; Browser 29 bestanden; Prüfskript ohne Fehler; ZAP-Basisscan `/portal/` und `/app/` je 64 bestanden, 0 Fehler, nur noch die akzeptierten Hinweise (X-5) |

**Dabei gefunden und behoben:** Eingaben aus dem Portal nahmen Steuerzeichen an (z. B. in Namen); sie wären in
Stammdaten, E-Mails, PDF und SEPA-Dateien gelangt (XML erlaubt sie nicht). Auf `/app/` und `/portal/` fehlten
Permissions-Policy und Cross-Origin-Opener-Policy, weil nginx Header aus der Server-Ebene in Abschnitte mit eigenen
Headern nicht vererbt. Der Einleitungstext der Portal-Seite unter sys war seit 0.6.1 veraltet.

**Hinweis zum Betrieb:** Läuft der Reverse-Proxy auf demselben Server, kommen seine Anfragen bei Docker meist vom
Gateway des Docker-Netzes statt von `127.0.0.1`. Mit der Voreinstellung von `VEREIN_TRUSTED_PROXIES` teilen sich dann
alle Besucher die Grenzwerte (auch die der Anmeldung). Die Portal-Seite unter sys zeigt ab 0.6.3 die erkannte Adresse;
Anleitung in `INSTALLATION.md` §3.5.

**Nicht geprüft:** die Installation und der Reverse-Proxy des Vereins; aktiver Scan der internen Schnittstelle mit
Anmeldung (Rechte je Endpunkt prüft `test_policy_coverage.py`); Lasttests; Fachabnahme AT-12 durch den Verein.

**Rückmeldung des Vereins zu 0.6.3 (Angabe des Auftraggebers, kein eigener Test):** Das Update auf `v0.6.3` ist am
28.12.2026 auf der Installation des Vereins durchgelaufen. Das Portal bleibt dort ausgeschaltet. Zur erkannten
Besucheradresse (`VEREIN_TRUSTED_PROXIES`) und zum Prüfskript auf dem Server liegt noch keine Rückmeldung vor.

## Version 0.6.2 – 28.12.2026

**Anlass:** Beitragsänderung im Mitgliederportal (V-P-03, W-9, W-10) mit Bearbeitung unter Mitglieder →
Beitragsänderungen; abgelehnte und zurückgezogene Anträge in der Löschliste (W-13); Festlegungen V-1 bis V-12 (OE-32).
Alle Testdaten sind erfunden (Max Beispiel, Paula Portalprobe, Adressen `example`).

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 613 bestanden (lokal) |
| Davon neu (`tests/api/test_change_requests.py` 14) | Link nur bei passender Nummer und Adresse, sonst dieselbe Antwort ohne E-Mail; ausgetreten, ohne E-Mail, kein Mitglied; verstecktes Feld, ausgeschaltetes Portal; Formular mit bisherigem Beitrag und frühestem Termin, Ansehen verbraucht den Link nicht; früher Termin monatlich und bei künftiger Rechnung; Antrag mit Benachrichtigung und Sammelpostfach ohne Inhalte, zweiter offener Antrag abgelehnt; Eingabefehler ohne Verbrauch des Links; Genehmigung mit Nachfolger-Zuordnung und E-Mail, zu früher Termin abgelehnt; Rückfrage, Antwort, Zurückziehen; Ablehnung, als zurückgezogen kennzeichnen; Rechte; Löschliste mit Vier-Augen-Freigabe für Beitragsänderung und Aufnahmeantrag; Anonymisierung löscht die Anträge; Auskunft enthält die Anträge |
| Migrationen bis 0026 auf leerer Datenbank, `alembic check` | ohne Abweichung |
| ruff, ruff format, mypy (159 Dateien) | ohne Befund |
| Oberfläche: ESLint, TypeScript, Vitest, Build | 88 bestanden, Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx, E-Mail-Simulation Mailpit mit Worker) | 29 bestanden (neu: Link anfordern mit falscher Adresse ohne E-Mail und mit hinterlegter Adresse; Link aus der E-Mail-Simulation; Antrag in 360 px Breite ohne Cookies; Mitglieder → Beitragsänderungen, Details, Genehmigung, E-Mail mit Betrag; axe auf allen Seiten) |
| CI auf GitHub ([Lauf 52260903520](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/52260903520)): backend, frontend, e2e (Compose-Stack mit nginx, Worker und Mailpit), images (Trivy) | alle vier Jobs bestanden |

**Dabei gefunden und behoben:** Öffnete man einen Link aus einer E-Mail in einem Tab, der das Portal schon zeigte, blieb
die alte Ansicht stehen, weil sich nur das Fragment (`#t=…`) änderte (im Browser-Test aufgefallen; betraf auch
Bestätigung und Rückfrage aus 0.6.1). Zwei Prüfungen im Browser-Test zu 0.6.0 trafen je nach Zeitpunkt zwei Texte und
sind jetzt eindeutig. Eigener Fehler während der Entwicklung: Beim Ausführen eines Löschvorschlags für einen Antrag
hätte die Datenbank den Verweis auf den gelöschten Antrag geleert, bevor der Vorgang als ausgeführt galt (jetzt erst
kennzeichnen, dann löschen).

**Nicht geprüft:** das Portal hinter dem echten Reverse-Proxy des Vereins und aus dem Internet; Zustellung über den
echten Mailserver (nur E-Mail-Simulation); Rückfrage und Ablehnung der Beitragsänderung sowie die Löschliste mit Anträgen
nur im Backend, nicht im Browser. Die Sicherheitsprüfung folgt mit 0.6.3.

**Rückmeldung des Vereins zu 0.6.2 (Angabe des Auftraggebers, kein eigener Test):** Das Update auf `v0.6.2` ist am
28.12.2026 auf der Installation des Vereins durchgelaufen. Das Portal bleibt dort ausgeschaltet. Zur Seite
Beitragsänderungen und zu den neuen E-Mail-Vorlagen liegt noch keine Rückmeldung vor.

## Version 0.6.1 – 27.12.2026

**Anlass:** Aufnahmeantrag im Mitgliederportal (V-P-02, W-2 bis W-16) mit Bestätigung per E-Mail-Link und interner
Bearbeitung unter Mitglieder → Aufnahmeanträge; Festlegungen U-1 bis U-12 (OE-31). Alle Testdaten sind erfunden
(Paula Portalprobe, Testgasse 3, Adressen `example`, Beispiel-IBAN DE89 3704 0044 0532 0130 00 aus Dokumentationen).

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 599 bestanden (lokal) |
| Davon neu (`tests/api/test_applications.py` 10) | Formular und Angebote, ausgeschaltetes Portal 503, Pool-Kennzeichen; Prüfung je Feld, fehlender Virenscanner; verstecktes Feld und Grenzwert Bestätigungsmails still verworfen, Grenzwert je IP 429; Ablauf mit Lastschrift, Rückfrage, Antwort und Annahme (Nummer 10.001, Beitrag, Bankverbindung ohne Mandat, keine IBAN in E-Mails); Nummer von Hand und Konflikt; Minderjährige mit Vertretung und Nachweis; Ablehnung, Zurückziehen und Rechte (Administration, ohne Rolle, Beitragsverwaltung, nur `members.read` 403); Dubletten; Aufräumen nach 7 Tagen |
| Migrationen bis 0025 auf leerer Datenbank, `alembic check` | ohne Abweichung |
| ruff, ruff format, mypy (157 Dateien) | ohne Befund |
| Oberfläche: ESLint, TypeScript, Vitest, Build | 86 bestanden, Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx, E-Mail-Simulation Mailpit mit Worker) | 28 bestanden (neu: Pooleintrag im Portal anbieten; Antrag in 360 px Breite mit Fehlern je Feld, ohne waagerechtes Scrollen; Bestätigungslink aus der E-Mail-Simulation, Bestätigung per Klick, ohne Cookies; Liste und Details mit gekürzter IBAN; Prüfung beginnen; Annahme legt Mitglied an; Willkommens-E-Mail ohne IBAN; axe auf allen Seiten) |
| CI auf GitHub ([Lauf 52140993327](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/52140993327)): backend, frontend, e2e (Compose-Stack mit nginx, Worker und Mailpit), images (Trivy) | alle vier Jobs bestanden |

**Dabei gefunden und behoben:** Die Zeile zur Kenntnisnahme der Rechtstexte machte das Formular auf 360 px Breite
13 px breiter als die Seite (im Browser-Test aufgefallen). Eigene Fehler während der Entwicklung: Ein abgelehnter Versand
wegen des Grenzwerts je Adresse nahm den Zähler je IP mit zurück (jetzt eigener Sicherungspunkt); die Vorschau der
Mitgliedsnummer hat die Nummer zunächst vergeben (jetzt nur Vorschau).

**Nicht geprüft:** das Portal hinter dem echten Reverse-Proxy des Vereins und aus dem Internet; Zustellung der
Bestätigungsmails über den echten Mailserver des Vereins (nur E-Mail-Simulation); Nachweis-Upload, Rückfrage,
Ablehnung und Minderjährige nur im Backend, nicht im Browser; Darstellung mit echten Rechtstexten. Die Sicherheitsprüfung
folgt mit 0.6.3.

**Rückmeldung des Vereins zu 0.6.1 (Angabe des Auftraggebers, kein eigener Test):** Das Update auf `v0.6.1` ist am
28.12.2026 auf der Installation des Vereins durchgelaufen. Das Portal bleibt dort ausgeschaltet. Zur Vergabe von
`portal.applications`, zur Seite Aufnahmeanträge und zu den Pool-Kennzeichen liegt noch keine Rückmeldung vor.

## Version 0.6.0 – 27.12.2026

**Anlass:** Grundgerüst des Mitgliederportals unter `/portal/` (OE-07, W-1) nach Freigabe der Detaildefinition
(V-P-04): Schalter, Rechtstexte in Fassungen, Impressum, Voraussetzungen zum Einschalten, Missbrauchsschutz und
E-Mail-Bestätigung als Bausteine; Festlegungen T-1 bis T-8 (OE-30). Alle Testdaten sind erfunden (Beispielverein,
Musterweg 1, Adressen `example`, Mini-PDFs).

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 588 bestanden (lokal) |
| Davon neu (`tests/api/test_portal.py` 9) | abschließende Liste der öffentlichen Endpunkte; voreingestellt aus; Rechte (fachliche Rolle 403, nur Ansehen ohne Ändern); Einschalten erst nach allen Voraussetzungen, öffentliche Angaben ohne IBAN, Steuernummer und interne Kennungen; Versionskonflikt und Grenzwerte; Fassungen gültig/abgelöst/künftig, Zurückziehen nur künftiger mit Grund; Virenfund und fehlender Scanner abgelehnt; Formular-Token, verstecktes Feld, Anfragebegrenzung je IP; Bestätigungs-Token nur als Hash, einmalig, Ablauf, Begrenzung je Adresse, Aufräumen |
| Migrationen bis 0024 auf leerer Datenbank, `alembic check` | ohne Abweichung |
| ruff, ruff format, mypy (155 Dateien) | ohne Befund |
| Oberfläche: ESLint, TypeScript, Vitest, Build (mit eigener Einstiegsseite `portal.html`) | 81 bestanden, Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx) | 27 bestanden (neu: Portal ausgeschaltet; sys-Seite mit fehlenden Voraussetzungen; drei Rechtstexte hochladen; Organisation, öffentliche Adresse, E-Mail-Versand; einschalten; Startseite und Impressum in 360 px Breite ohne waagerechtes Scrollen und ohne Cookies; PDF abrufbar; ausschalten; axe auf allen Seiten) |
| Proxy-Vorlage (`nginx -t` mit nginx 1.27) | Syntax in Ordnung |
| CI auf GitHub ([Lauf 52108102758](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/52108102758)): backend, frontend, e2e (Compose-Stack mit nginx), images (Trivy) | alle vier Jobs bestanden |

**Dabei gefunden und behoben:** sys → E-Mail-Versand und Windows-Anmeldung zeigten nach dem Speichern keine Bestätigung,
weil das Formular mit der neuen Version neu aufgebaut wurde (bestehender Fehler, im Browser-Test aufgefallen). Eigene
Testfehler: EICAR ist im PDF nicht erkennbar (Virenfund jetzt mit nachgebildetem Scanner geprüft); im Browser-Test fehlte
die Bestätigung des internen Relays.

**Nicht geprüft:** das Portal hinter dem echten Reverse-Proxy des Vereins und aus dem Internet; die engere
Anfragegrenze im Proxy (nur Syntax); das Zusammenspiel mit einem echten Mailserver (Bestätigungsmails werden erst ab
0.6.1 versendet); Darstellung mit echtem Vereinslogo und echten Rechtstexten. Eine Sicherheitsprüfung des Portals und der
internen Anwendung folgt mit 0.6.3.

**Rückmeldung des Vereins zu 0.6.0 (Angabe des Auftraggebers, kein eigener Test):** Das Update auf `v0.6.0` ist am
27.12.2026 auf der Installation des Vereins durchgelaufen. Das Portal bleibt dort ausgeschaltet. Zur sys-Seite
Mitgliederportal, zum Hochladen der Rechtstexte und zur Bestätigung „Gespeichert.“ auf der Seite E-Mail-Versand liegt
noch keine Rückmeldung vor.

## Version 0.5.5 – 26.12.2026

**Anlass:** Löschliste nach dem Löschkonzept (OE-15) für Personen und Bankdaten mit Vier-Augen-Freigabe und
Zurückstellen, Anonymisierung, Auskunft nach Art. 15 DSGVO als PDF; Festlegungen Q-1 bis Q-10 (OE-29). Alle Testdaten
sind erfunden (ehemalige Mitglieder, Spender, IBAN aus dem Beispielbereich, Adressen `example.invalid`).

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 579 bestanden (lokal) |
| Davon neu (`tests/api/test_privacy.py` 5) | Rechte ohne Standardrolle und ohne Administration; Fälligkeit nach Austritt, Anlage und noch nicht fällige Fälle; doppelter Vorschlag und Freigabe des eigenen Vorschlags abgelehnt; Anonymisierung durch die zweite Person mit Prüfung aller Felder, kein Name im Audit-Protokoll, Wiederherstellen abgelehnt; Sperre „zahlt für ein anderes Mitglied“, Zurückstellen mit Prüfung von Grund und Datum; Bankdaten 14 Monate nach Widerruf, gelöschte Verbindung nicht anzeigbar, nicht bearbeitbar, nicht für Mandate wählbar; Auskunfts-PDF ohne vollständige IBAN, mit Audit-Eintrag |
| Migrationen bis 0023 auf leerer Datenbank, `alembic check` | ohne Abweichung |
| ruff, ruff format, mypy (151 Dateien) | ohne Befund |
| Oberfläche: ESLint, TypeScript, Vitest, Build | 79 bestanden, Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx) | 26 bestanden (neu: Rolle mit beiden Datenschutzrechten für zwei Personen, Auskunft als PDF, Vorschlag, eigener Vorschlag nicht freigebbar, Freigabe durch die zweite Person, Verlauf, anonymisierte Mitgliedsmaske ohne Wiederherstellen) |
| CI auf GitHub ([Lauf 51967967000](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/51967967000)): backend, frontend, e2e (Compose-Stack mit nginx), images (Trivy) | alle vier Jobs bestanden |

**Dabei gefunden und behoben:** Die acht Wiederherstellungscodes der Administration reichten im Browser-Test nicht mehr
für alle Anmeldungen; der Test wartet jetzt auf ein noch nicht verwendetes TOTP-Zeitfenster (nur Test, keine Änderung
an der Anwendung). Zwei eigene Testschritte waren falsch (Menügruppe war schon aufgeklappt, Seitenwechsel vor Abschluss
der Passwortänderung).

**Nicht geprüft:** die Löschliste mit dem echten Bestand des Vereins; Sperrgründe „offene Posten“, „Rechnungsentwurf“
und „laufende Lastschrift“ nur im Code, nicht in eigenen Tests; Zurückstellen und gelöschte Bankverbindungen nur im
Backend, nicht im Browser; das Druckbild des Auskunfts-PDF. Belege und Rechnungen nach 8 Jahren sind nicht enthalten
(0.5.6).

**Rückmeldung des Vereins zu 0.5.5 (Angabe des Auftraggebers, kein eigener Test):** Das Update auf `v0.5.5` ist am
27.12.2026 auf der Installation des Vereins durchgelaufen. Zur Löschliste mit dem echten Bestand, zur Freigabe durch zwei
Personen und zum Druckbild des Auskunfts-PDF liegt noch keine Rückmeldung vor.

## Version 0.5.4 – 26.12.2026

**Anlass:** Förderprojekte mit Förderangaben, förderfähigen Kosten als Prüfhilfe, Übersicht mit fehlenden Nachweisen,
Nachweispaket mit Originalen und Manifest, geschwärzte Kopien und Projektunterlagen (V-D-03, V-D-04, AT-10;
Entscheidung P-13; Festlegungen O-1 bis O-10). Alle Testdaten sind erfunden (Stiftung, Kasse, Girokonto, Zuschuss,
Material- und Honorarrechnung, leere PDF-Dateien).

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 574 bestanden (lokal) |
| Davon neu (`tests/api/test_funding.py` 3) | Förderangaben, Pflichtangaben, Versionsprüfung und Rechte; AT-10 mit Teilbeträgen aus Kasse und Bank, Projektanteil ohne Doppelzählung, fehlender Kontoauszug markiert und nach Nachreichen vollständig, Förderfähigkeit; Paket mit Originalen, Kontoauszug, Projektunterlage und Manifest, Prüfsummen jeder Datei, „UNVOLLSTÄNDIG“, Audit; geschwärzte Kopie nicht verknüpfbar, nicht in der Belegliste, Verweis per Trigger geschützt, im Paket gekennzeichnet; Projektunterlage nicht im Belegeingang und nicht verwerfbar |
| Migrationen bis 0022 auf leerer Datenbank, `alembic check` | ohne Abweichung |
| ruff, ruff format, mypy (147 Dateien) | ohne Befund |
| Oberfläche: ESLint, TypeScript, Vitest, Build | 76 bestanden, Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx) | 25 bestanden (neu: Projekt als Förderprojekt kennzeichnen, Pflichtangaben, Förderangaben, Übersicht mit Projektanteil und Kassenbuch, ZIP-Download); gelaufen vor dem Anheben der Versionsnummer, danach keine Änderung an Oberfläche oder Backend |
| CI auf GitHub ([Lauf 51939460301](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/51939460301)): backend, frontend, e2e (Compose-Stack mit nginx), images (Trivy) | alle vier Jobs bestanden |

**Dabei gefunden und behoben:** Ein beim Projekt abgelegter Förderbescheid wäre im Belegeingang geblieben und hätte sich
verwerfen lassen; abgelegte Projektunterlagen gelten jetzt als verwendet. In den Tests waren drei eigene Erwartungen
falsch (Nummerierung der Paketdateien, Minuszeichen in „von −120,00 €“, ein nicht eindeutiger Selektor im Browser-Test);
die Anwendung selbst war dort richtig.

**Nicht geprüft:** Nachweispakete mit echten Belegen und Kontoauszügen und die Annahme durch einen echten Fördergeber;
das Öffnen der ZIP-Datei unter Windows (nur Aufbau und Prüfsummen sind geprüft); das Druckbild der PDF-Übersicht; im
Browser nicht durchgespielt sind Projektunterlagen, geschwärzte Kopien und der Download mit geschwärzten Kopien (im
Backend getestet).

**Rückmeldung des Vereins zu 0.5.4 (Angabe des Auftraggebers, kein eigener Test):** Das Update auf `v0.5.4` ist am
26.12.2026 auf der Installation des Vereins durchgelaufen. Zu Förderprojekten, Nachweispaket, geschwärzten Kopien und
zum Öffnen der ZIP-Datei unter Windows liegt noch keine Rückmeldung vor.

## Version 0.5.3 – 26.12.2026

**Anlass:** Auswertungen bis zur Teilposition, Jahresübersicht, fehlende Belege, interne Umsatzübersicht, Kassenbericht
und Export für die Kassenprüfung als PDF und CSV (V-A-01, V-A-02 teilweise, V-D-02, V-K-05, AT-09, AT-11; Entscheidungen
P-12, P-14; Festlegungen N-1 bis N-8). Alle Testdaten sind erfunden (Kasse, Telefonrechnung, Beiträge, fiktiver
Kontoauszug-Lauf mit Zeitraum und Salden).

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 571 bestanden (lokal) |
| Davon neu (`tests/api/test_reports.py` 8, `tests/unit/test_reports_helpers.py` 3) | Rechte und Rolle „Kassenprüfung“; Summen ohne Doppelzählung (50/40/30, Rest, Storno neutral); Filter; Teilpositionen und Rest einzeln; Jahresübersicht; Umsatzübersicht für Tag und Monat mit Hinweis vor dem Anfangsdatum; Bankkonto mit Auszugslücken, abweichendem und bestätigtem Saldo; Kassenbericht-PDF; Kassenprüfungsexport erst nach Abschluss, auch über zwei Halbjahresabschlüsse; CSV-Format und Formelschutz |
| Migrationen bis 0021 auf leerer Datenbank, `alembic check` | ohne Abweichung (0.5.3 ohne neue Migration) |
| ruff, ruff format, mypy (145 Dateien) | ohne Befund |
| Oberfläche: ESLint, TypeScript, Vitest, Build | 72 bestanden, Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx) | 24 bestanden (neu: Auswertung mit aufgeklappter Kategorie und Teilpositionen, PDF-Download, Umsatzübersicht mit Kennzeichnung, Kassenbericht mit PDF, fehlende Belege, Kassenprüfung) |
| CI auf GitHub ([Lauf 51927036967](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/51927036967)): backend, frontend, e2e (Compose-Stack mit nginx), images (Trivy) | alle vier Jobs bestanden |

**Dabei gefunden und behoben:** Nach Monatsabschlüssen lässt sich wegen des Überschneidungsverbots (0.5.1) kein
zusätzlicher Jahresabschluss anlegen; der Kassenprüfungsexport erkennt das Geschäftsjahr deshalb auch dann als
abgeschlossen, wenn es lückenlos durch abgeschlossene Zeiträume gedeckt ist. Der Formelschutz der CSV-Dateien versah
negative Beträge mit einem Apostroph; reine Beträge bleiben jetzt Zahlen. Im Browser-Test war die Schaltfläche einer
Kategorie wegen des Pfeilzeichens nicht eindeutig benannt; das Zeichen ist jetzt für Bildschirmleser ausgeblendet.

**Nicht geprüft:** Auswertungen mit echten Buchungen und echten Kontoauszügen; die Hinweise zu Auszugslücken und Salden
nur mit einem direkt in der Datenbank angelegten fiktiven Importlauf (die Übernahme selbst ist seit 0.4.1 getestet);
große Datenmengen (Liste der Teilpositionen auf 500 Zeilen begrenzt, kein Lasttest); Öffnen der CSV-Dateien in Excel
und LibreOffice (nur Aufbau geprüft); Druckbild der PDF-Dateien auf Papier.

**Rückmeldung des Vereins zu 0.5.3** (Angabe des Auftraggebers, kein eigener Test): Update auf den Tag `V0.5.3`
(Merge-Commit `8a7974a`) am 26.12.2026 durchgelaufen. Zu den Auswertungen selbst, den CSV-Dateien in Excel/LibreOffice
und den PDF-Dateien liegt keine Rückmeldung vor.

## Version 0.5.2 – 25.12.2026

**Anlass:** Belege mit Virenprüfung, Inhaltsprüfung und verschlüsselter Ablage, Belegeingang, Kontoauszug als PDF,
Belegstatus (V-D-01, V-D-02 teilweise, AT-08 teilweise, Entscheidungen P-9 bis P-11 und P-15; Festlegungen M-1 bis
M-9). Alle Testdateien sind erzeugt und erfunden (leeres PDF, 1×1-PNG, Office-Gerüste, EICAR-Testsignatur, erfundene
E-Rechnungen).

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 560 bestanden (lokal) |
| Davon neu (`tests/unit/test_receipt_files.py` 15, `tests/api/test_receipts.py` 10) | Positivliste und abgelehnte Dateiarten (DOC/XLS, DOCM, Makro, ZIP, DTD, Größe); E-Rechnung aus CII, UBL und ZUGFeRD-PDF; Rechte; verschlüsselte Ablage, Abruf mit Prüfsumme, Vorschau-Header, Dublette, Virus; Belegeingang, Verknüpfen, Belegstatus mit Filter, „nicht nötig“, Storno neutral, Lösen mit Grund; festgeschriebene Buchung; Ändern und Verwerfen; Kontoauszug über den Zeitraum mit nachträglicher Verknüpfung; Sperre im abgeschlossenen Zeitraum; Datenbank-Trigger |
| Migration 0021 auf Datenbank mit Stand 0020, `alembic check` | ohne Abweichung |
| ruff, ruff format, mypy (142 Dateien) | ohne Befund |
| Oberfläche: ESLint, TypeScript, Vitest, Build | 69 bestanden, Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx) | 23 bestanden (neu: Quittung hochladen, Angaben ergänzen, mit Umsatz verknüpfen, Belegstatus und Filter, Beleg im Buchungsdialog) |
| CI auf GitHub ([Lauf 51781058919](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/51781058919)): backend, frontend, e2e (Compose-Stack mit nginx), images (Trivy) | alle vier Jobs bestanden |

**Dabei gefunden und behoben:** Beim Anlegen des Belegdienstes wurde versehentlich die vorhandene Datei
`backend/app/services/documents.py` (Nummernkreise und Formatierung der Rechnungs-PDFs) überschrieben. Die Typprüfung
meldete das sofort; die Datei wurde unverändert aus Git wiederhergestellt (kein Unterschied zum Stand 0.5.1), der
Belegdienst heißt jetzt `receipts.py`. Im Browser-Test war die Beschriftung „Status“ durch den neuen Filter
„Belegstatus“ nicht mehr eindeutig; die Tests wählen das Feld jetzt exakt.

**Nicht geprüft:** echte Belege und echte Kontoauszüge der Banken (nur erzeugte Dateien); E-Rechnungen anderer
Hersteller als der eigenen Erzeugung bzw. eines erfundenen UBL-Beispiels; Upload per Ziehen und Ablegen im Browser (der
Test wählt die Datei über das Dateifeld); große Dateien nahe 20 MB im Browser; das Verknüpfen eines Kontoauszugs mit
Umsätzen aus einem echten Kontoauszug-Import im Browser (im Dienst über dieselbe Funktion getestet).

**Rückmeldung des Vereins zu 0.5.2** (Angabe des Auftraggebers, kein eigener Test): Update auf `v0.5.2` am
26.12.2026 durchgelaufen. Zu Upload, Verknüpfung, Kontoauszug-PDF und Belegstatus liegt keine Rückmeldung vor.

## Version 0.5.1 – 25.12.2026

**Anlass:** Vorbelegung aus Rechnungen, Festschreiben mit Belegnummer, Korrektur und Periodenabschluss (V-K-04, AT-07,
Entscheidungen P-4 bis P-7; Festlegungen L-1 bis L-9). Alle Testdaten sind erfunden.

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 535 bestanden (lokal) |
| Davon neu (`tests/api/test_ledger.py` 9, `tests/api/test_statement_import.py` 1, `tests/unit/test_ledger_distribute.py` 1) | Rechte und Rolle; Belegnummern je Konto und Jahr in Reihenfolge des Buchungstags, Unveränderlichkeit per Trigger, Kürzel; Vier-Augen-Prinzip; Korrektur mit Verlauf und neuer Nummer; Periodenabschluss mit Sperren und Wiederöffnen; Jahresabschluss; Vorbelegung aus einer Beitragsrechnung mit Überzahlung, Lösen, Nachholen; Sperre für Umbuchung und Kontoauszug-Übernahme; centgenaue anteilige Verteilung auch bei negativen Beträgen |
| Migration 0020 auf Datenbank mit Stand 0019, `alembic check` | ohne Abweichung |
| ruff, ruff format, mypy (138 Dateien) | ohne Befund |
| Oberfläche: ESLint, TypeScript, Vitest, Build | 65 bestanden, Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx) | 22 bestanden (neu: Festschreiben per Auswahl, Korrektur mit Verlauf und erneutem Festschreiben, Jahresabschluss eines vergangenen Geschäftsjahres, kein Wiederöffnen ohne Recht) |
| CI auf GitHub ([Lauf 51773403121](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/51773403121)): backend, frontend, e2e (Compose-Stack mit nginx), images (Trivy) | alle vier Jobs bestanden |

**Dabei gefunden und behoben:** Die anteilige Verteilung der Vorbelegung verlor bei negativen Beträgen (z. B.
Gutschrift) bis zu einige Cent, weil beim Abrunden zur Null hin gerundet wurde; sie rechnet jetzt ohne Vorzeichen und
setzt es danach. ESLint meldete in der neuen Vorgaben-Tabelle die Verwendung einer Variablen vor ihrer
Deklaration (`react-hooks/immutability`); die Reihenfolge ist korrigiert.

**Nicht geprüft:** Vorbelegung aus einer Rechnung über Erlöse mit mehreren Positionen im Browser (nur im Dienst, über
dieselbe Aufteilung wie bei Beiträgen; kein eigener API-Test mit mehreren Erlöspositionen); Zuordnung echter Umsätze;
Abschluss eines Zeitraums mit importierten Bankumsätzen im Browser (die Tests verwenden Kassenbuchungen); gleichzeitiges
Festschreiben durch zwei Personen (über Zeilensperren abgesichert, nicht eigens getestet).

**Rückmeldung des Vereins zu 0.5.1** (Angabe des Auftraggebers, kein eigener Test): Update auf `v0.5.1` am
25.12.2026 durchgelaufen. Das fehlende Recht `members.functions` in der seit 0.3.5 bestehenden Rolle
„Mitgliederverwaltung“ wurde von Hand ergänzt; danach ließen sich Funktionen anlegen. Zu Vorbelegung, Festschreiben
und Periodenabschluss liegt keine Rückmeldung vor.

## Version 0.5.0 – 25.12.2026

**Anlass:** Klassifikation (Kategorie → Kosten-/Erlösart → Verwendung, Projekte) und Buchungen mit Teilpositionen
(V-K-01 bis V-K-03, AT-07, AT-11 teilweise, Entscheidungen P-1 bis P-4 und P-8). Alle Testdaten sind erfunden.

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 524 bestanden (lokal) |
| Davon neu (`tests/api/test_accounting.py` 8) | Rechte; Vorschlagsliste nur einmal; Aufteilung 120 € in 50/40/30 und 50/40/29,99 mit 0,01 € Rest, Überschreitung abgelehnt, Versionskonflikt (AT-07); ungültige Kombinationen, Richtung und Vorzeichen (AT-11 teilweise); deaktivierte Werte, Namenshistorie; Stammdatenregeln; stornierte Buchungen und Umbuchungen neutral |
| Migration 0019 auf Datenbank mit Stand 0018, `alembic check` | ohne Abweichung |
| ruff, ruff format, mypy (136 Dateien) | ohne Befund |
| Oberfläche: ESLint, TypeScript, Vitest, Build | 64 bestanden, Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx) | 21 bestanden (neu: Rolle „Buchhaltung“ zuweisen, Vorschlagsliste, Projekt und Verwendung mit Projekt, Kassenbuchung in 50/40/30 aufteilen mit Restanzeige) |
| CI auf GitHub ([Lauf 51759298875](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/51759298875)): backend, frontend, e2e (Compose-Stack mit nginx), images (Trivy) | alle vier Jobs bestanden |

**Dabei gefunden und behoben:** Die Schaltflächen „+ Art“ und „+ Verwendung“ hatten eine Beschriftung für
Bildschirmleser, die nicht mit dem sichtbaren Text beginnt (axe `label-content-name-mismatch`); die Beschriftung
beginnt jetzt mit dem sichtbaren Text.

**Nicht geprüft:** Zuordnung echter Umsätze; Aufteilung importierter Bankumsätze (die Tests verwenden Kassenbuchungen;
der Dienst behandelt Bankumsätze und Kassenbuchungen gleich). Festschreiben und Periodenabschluss sind nicht
enthalten (0.5.1).

**Rückmeldung des Vereins zu 0.5.0** (Angabe des Auftraggebers, kein eigener Test): Update auf `v0.5.0` am
25.12.2026 ohne Fehler durchgelaufen. Zur Klassifikation und zur Aufteilung von Buchungen liegt keine Rückmeldung
vor.

## Version 0.4.4 – 23.12.2026

**Anlass:** Bankabruf als Zustandsmaschine mit Simulationsadapter (V-F-04, V-F-08, AT-05 teilweise, Festlegungen
K-31 bis K-37). **Alle Bankvorgänge sind Simulation**: erfundene Konten mit Beispiel-IBANs aus Bankdokumentationen,
erfundene Umsätze, erfundene Anmeldenamen und PINs; keine Verbindung zu einer Bank.

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 516 bestanden (lokal) |
| Davon neu (`tests/unit/test_banking_simulation.py` 3, `tests/api/test_banking.py` 5) | Simulation: gültiges CAMT.053 mit Salden, PIN-, TAN-, Abbruch- und App-Freigabe-Fälle, TAN nur für ältere Zeiträume; API: ohne Einstellung kein Adapter, Synchronisieren mit TAN und Wiederanlauf, automatische Verknüpfung, Abruf als Kontoauszug im Probelauf mit Herkunft „simulation“, erneuter Abruf nur Dubletten, PIN/TAN/Anmeldename weder im Zwischenstand noch im Audit noch im Klartext gespeichert, Sperre nach 3 falschen PINs, ein offener Vorgang, Ablauf, Abbruch, Verbindungsabbruch, Versionskonflikt, fremde Zugänge 404, Rechte; Rechteabdeckungstest |
| Migration 0018 auf leerer Datenbank, `alembic check` | ohne Abweichung |
| ruff, ruff format, mypy (133 Dateien) | ohne Befund |
| Oberfläche: ESLint, TypeScript, Vitest, Build | 60 bestanden, Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx, Simulation eingeschaltet) | 20 bestanden (neu: Bankzugang einrichten, Synchronisieren mit PIN und TAN, Umsatzabruf führt zum gekennzeichneten Kontoauszug im Probelauf) |
| CI auf GitHub ([Lauf 51440614947](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/51440614947)): backend, frontend, e2e (Compose-Stack mit nginx, Simulation eingeschaltet), images (Trivy) | alle vier Jobs bestanden |

**Nicht geprüft:** jeder echte Bankabruf (FinTS ist nicht enthalten; Echttests nur nach OE-04 und Freigabe). Im
Browser nicht durchgespielt sind Sperre, App-Freigabe, Ablauf und Abbruch; das decken die API-Tests ab. Der Ablauf der
Freigabefrist wird beim nächsten Aufruf festgestellt (nicht durch einen Hintergrundlauf).

**Rückmeldung des Vereins zu 0.4.4** (Angabe des Auftraggebers, kein eigener Test): Update auf `v0.4.4` am
24.12.2026 ohne Fehler durchgelaufen. Zur Seite Bankzugänge und zur Simulation liegt keine Rückmeldung vor; ein
echter Bankabruf ist nicht möglich (FinTS nicht enthalten).

## Version 0.4.3 – 23.12.2026

**Anlass:** Zuordnungsvorschläge und Umbuchungen zwischen Vereinskonten (V-F-07, F-7, Festlegungen K-23 bis K-30).
Testdaten ausschließlich erfunden (Beispiel-IBAN aus Bankdokumentationen, erfundene Umsätze und Rechnungen).
**Keine Verbindung zu einer Bank.**

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 508 bestanden (lokal) |
| Davon neu (`tests/unit/test_payment_matching.py` 8, `tests/api/test_payment_matching.py` 6) | Erkennung von Rechnungs- und Mitgliedsnummer mit Wortgrenzen, Betrag allein ohne Vorschlag, Teil-, Über- und Sammelzahlung, Mehrdeutigkeit; Übernahme genau einmal mit Audit, manipulierter Schlüssel, IBAN aus der Bankverbindung, Rechte; Umbuchung Kasse ↔ Bank und mit IBAN, Ausschluss aus Summen, offenen Eingängen, Zuordnung und Storno, Lösen, Gegenbuchung im Kassenbuch nur mit Kassenrecht, Sperre bei zugeordnetem Umsatz |
| Migration 0017 auf leerer Datenbank, `alembic check` | ohne Abweichung |
| ruff, ruff format, mypy (129 Dateien) | ohne Befund |
| Oberfläche: ESLint, TypeScript, Vitest, Build | 58 bestanden, Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx) | 19 bestanden (neu: Seite Zuordnung, Umbuchung mit Gegenbuchung im Kassenbuch, Lösen); dabei gefunden und behoben: zu geringer Kontrast der Links in hervorgehobenen Tabellenzeilen (4,34:1) |
| CI auf GitHub ([Lauf 51383254826](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/51383254826)): backend, frontend, e2e (Compose-Stack mit nginx), images (Trivy) | alle vier Jobs bestanden |

**Nicht geprüft:** Vorschläge mit echten Kontoauszügen und echten Verwendungszwecken (Schreibweisen einzelner Banken
zeigen sich erst beim Verein). Im Browser nicht durchgespielt ist das Übernehmen eines Vorschlags (im Testablauf gibt
es keine passende festgeschriebene Rechnung); das decken die Backend-Tests ab. Gleichzeitiges Übernehmen ist über
Sperren und die Prüfung des unveränderten Vorschlags abgesichert, aber nicht eigens getestet.

**Rückmeldung des Vereins zu 0.4.3** (Angabe des Auftraggebers, kein eigener Test): Update auf `v0.4.3` am
23.12.2026 ohne Fehler durchgelaufen. Zu Vorschlägen mit echten Kontoauszügen liegt noch keine Rückmeldung vor.

## Version 0.4.2 – 23.12.2026

**Anlass:** SEPA-Mandate und Lastschrift mit Datei pain.008.001.08, Gutschrift und Rücklastschrift (V-F-06, AT-06,
F-1 bis F-6 und F-8, Festlegungen K-15 bis K-22). Testdaten ausschließlich erfunden: Beispiel-IBAN aus
Bankdokumentationen, Gläubiger-ID `DE98ZZZ09999999999` (Testnummer der Bundesbank), erfundene Kontoauszüge.
**Keine Verbindung zu einer Bank; keine Datei bei einer Bank eingereicht.**

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 494 bestanden (lokal) |
| Davon neu (`test_direct_debits.py`, 8) | Mandate (Referenz, Zeichensatz, Widerruf, Löschen, Rechte), Status mit Verfall und Änderungsmeldung, Festschreiben mit Mandat und Vorabinformation im PDF, Fälligkeit nach Frist und Bankarbeitstag (Ostern 2027), Stapel mit Kandidaten, Vier-Augen-Sperre, Export mit XSD-Prüfung, Trigger, Sammelgutschrift, Rücklastschrift mit Verrechnung und erneutem Einzug, Einzelgutschriften, Rechte und Verwerfen, Datei-Baustein (Zeichensatz, Feiertage, OOFF, Änderungsmeldung, Schemafehler) |
| Migration 0016 auf leerer Datenbank, `alembic check` | ohne Abweichung |
| ruff, ruff format, mypy (125 Dateien) | ohne Befund |
| Oberfläche: ESLint, TypeScript, Vitest, Build | 56 bestanden, Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx) | 18 bestanden (neu: Mandat erfassen, Einstellungen, Lastschriften-Seite) |
| CI auf GitHub ([Lauf 51365750610](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/51365750610)): backend, frontend, e2e (Compose-Stack mit nginx), images (Trivy) | alle vier Jobs bestanden; zuvor zwei Läufe mit Fehlern im Job e2e, beide behoben: Barrierefreiheit (scrollbare Tabelle im Dialog nicht per Tastatur erreichbar) und gedrosselte Anmeldung durch nginx (Tests melden sich jetzt nach kurzer Wartezeit erneut an; Wiederholung lokal mit zweimal 429 geprüft) |

**Nicht geprüft:** Annahme einer erzeugten Datei durch eine **echte Bank** bzw. Banksoftware (geprüft ist nur das
offizielle Schema pain.008.001.08; einzelne Banken prüfen zusätzliche Regeln) – das braucht einen Test beim Verein mit
Freigabe. Im Browser nicht durchgespielt sind Freigabe, Export, Gutschrift und Rücklastschrift (im Testablauf gibt es
keine versendete Lastschrift-Rechnung); diese Schritte decken die Backend-Tests ab. Gleichzeitige Bearbeitung eines
Stapels ist über Version und Sperren abgesichert, aber nicht eigens getestet.

**Rückmeldung des Vereins zu 0.4.2** (Angabe des Auftraggebers, kein eigener Test): Update auf `v0.4.2` am
23.12.2026 ohne Fehler durchgelaufen. Eine Lastschriftdatei wurde noch nicht bei einer Bank eingereicht.

## Version 0.4.1 – 23.12.2026

**Anlass:** Import von Kontoauszügen (CAMT, MT940, CSV) mit Probelauf und Dublettenprüfung (V-F-05, K-9 bis K-14).
Testdaten ausschließlich erfunden: drei Auszugsdateien nach den veröffentlichten Formaten (DK-Spezifikation CAMT.053,
SWIFT MT940, CSV im Aufbau gängiger Bankexporte) mit Beispiel-IBAN aus Bankdokumentationen
(`backend/tests/fixtures/bank/`). **Keine Verbindung zu einer Bank, keine echten Bankdateien.**

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 486 bestanden (lokal), danach 1 Testfall ergänzt (verschlüsseltes ZIP, Parsertests 21 bestanden) |
| Davon neu | `test_bank_statements.py` (21: Formate, XXE/Entitäten abgelehnt, ZIP, MT940, CSV), `test_statement_import.py` (6: Probelauf und Übernahme, Dubletten, Kontoprüfung, Virus, CSV-Zuordnung und Profil, veralteter Probelauf, Zuordnung, Storno, Trigger, Rechte) |
| Migration 0015 auf leerer Datenbank, `alembic check` | ohne Abweichung |
| ruff, ruff format, mypy (120 Dateien) | ohne Befund |
| Oberfläche: ESLint, TypeScript, Vitest, Build | 54 bestanden, Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx) | 17 bestanden (neu: Kontoauszug-Import mit CSV) |
| CI auf GitHub ([Lauf 51312966636](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/51312966636)): backend, frontend, e2e (Compose-Stack mit nginx), images (Trivy) | alle vier Jobs bestanden |

**Nicht geprüft:** Dateien **echter Banken** (Harzer Volksbank, Harzsparkasse) – die Testdateien sind nach den
veröffentlichten Formaten erfunden; Abweichungen einzelner Banken (z. B. zusätzliche CSV-Spalten, eigene
MT940-Varianten) zeigen sich erst beim ersten Import beim Verein. Im Browser nur CSV; CAMT und MT940 sind durch die
Backend-Tests abgedeckt. Sehr große Dateien (20.000 Umsätze) nur über die Grenzprüfung, nicht als Lasttest.

**Nachtrag (bei 0.4.2 festgestellt):** Die CI-Läufe nach der Übernahme nach `main` (Merge-Commit `a47fffb`, Lauf
51315616110) und nach dem Nachtrag im Testreport (`f63083a`, Lauf 51350200442) scheiterten im Job e2e an genau einem
Browser-Test (Kontoauszug-Import): Die Anmeldung erhielt von nginx „Zu viele Anfragen“ (Grenze 10 Anmeldungen je
Minute, Spitze 10), weil alle Tests nacheinander von derselben Adresse anmelden. Kein Fehler der Anwendung; die
Tests melden sich ab 0.4.2 nach kurzer Wartezeit erneut an, die Grenze bleibt unverändert.

**Rückmeldung des Vereins zu 0.4.1** (Angabe des Auftraggebers, kein eigener Test): Update auf `v0.4.1` am
23.12.2026 ohne Fehler durchgelaufen. Ein Import echter Kontoauszüge beim Verein ist noch nicht zurückgemeldet.

## Version 0.4.0 – 22.12.2026

**Anlass:** Vereinskonten, Kassenbuch und offene Posten mit Zahlungszuordnung (Phase 0.4.0, Festlegungen K-1 bis K-8).
Testdaten ausschließlich erfunden (Beispiel-IBAN aus Bankdokumentationen). **Keine Verbindung zu einer Bank**,
keine Simulation nötig: In 0.4.0 entstehen Umsätze nur als Kassenbuchungen.

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 459 bestanden (lokal) |
| Davon neu (`test_finance.py`) | Rechte und Rolle, Konten, Kassenbuch mit Storno und Triggern, Zuordnung mit Teil- und Überzahlung und Storno-Sperre, Ausgleich ohne Umsatz mit Filtern und Altersstruktur, Leserolle |
| Migration 0014 auf leerer Datenbank, `alembic check` | ohne Abweichung |
| ruff, ruff format, mypy (117 Dateien) | ohne Befund |
| Oberfläche: ESLint, TypeScript, Vitest, Build | 52 bestanden, Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx) | 16 bestanden (neu: Finanzen) |
| CI auf GitHub ([Lauf 51161097131](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/51161097131)): backend, frontend, e2e (Compose-Stack mit nginx), images (Trivy) | alle vier Jobs bestanden |

**Nicht geprüft:** Zuordnen und Ausgleichen **im Browser** – im Browser-Testablauf gibt es zu diesem Zeitpunkt keine
festgeschriebene, nicht stornierte Rechnung, und das eingeschaltete Vier-Augen-Prinzip verhindert die eigene Freigabe;
abgedeckt durch die Backend-Tests. Gleichzeitige Zuordnungen werden durch Zeilensperren verhindert; einen eigenen
Paralleltest dafür gibt es noch nicht.

**Rückmeldung des Vereins zu 0.4.0** (Angabe des Auftraggebers, kein eigener Test): Update auf `v0.4.0` am
23.12.2026 ohne Fehler durchgelaufen.

**Rückmeldung des Vereins zu 0.3.9** (Angabe des Auftraggebers, kein eigener Test): Update auf `v0.3.9` am
22.12.2026 ohne Fehler durchgelaufen.

## Version 0.3.9 – 22.12.2026

**Anlass:** ZUGFeRD als Voreinstellung für Rechnungen über Erlöse (OE-22). Testdaten ausschließlich erfunden.

| Prüfung | Ergebnis |
|---|---|
| Backend (pytest, mit Test-AD, ClamAV und KoSIT-Prüfwerkzeug als Pflicht) | 453 bestanden (lokal) |
| Davon neu | `test_club_default_format_applies_to_contacts_with_club_default`, `test_club_default_format_setting_via_api` |
| Migration 0013 auf leerer Datenbank, `alembic check` | ohne Abweichung |
| ruff, ruff format, mypy (114 Dateien) | ohne Befund |
| Oberfläche: ESLint, TypeScript, Vitest, Build | 49 bestanden, Build erfolgreich |
| Browser (Playwright mit axe, lokal ohne nginx) | 15 bestanden |
| CI auf GitHub ([Lauf 51115877041](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/51115877041)): backend, frontend, e2e (Compose-Stack mit nginx), images (Trivy) | alle vier Jobs bestanden |

**Nicht geprüft:** Update einer bestehenden Installation mit vorhandenen Kontakten auf dem System des Vereins
(geprüft ist nur, dass die Migration den Kontakt nicht verändert, sondern nur den zusätzlichen Wert zulässt).

## Version 0.3.8 – 22.12.2026

**Anlass:** E-Rechnung (XRechnung, ZUGFeRD) für Rechnungen über Erlöse (S-5, ADR 0003, AT-04). Testdaten ausschließlich
erfunden (Beispielverein, Beispiel GmbH, Steuernummer `000/000/00000`, Leitweg-ID `991-00000-00`, IBAN aus
Bankdokumentationen). Geprüft gegen das **echte** Prüfwerkzeug der KoSIT 1.6.3 mit Konfiguration XRechnung 3.0.2
(Daemon lokal bzw. Container aus `deploy/einvoice-validator`), keine Simulation.

| Prüfung | Befehl | Ergebnis | Hinweis |
|---|---|---|---|
| Backend gesamt | `pytest -q` mit `VEREIN_TEST_REQUIRE_LDAP=1`, `VEREIN_TEST_REQUIRE_CLAMAV=1`, `VEREIN_TEST_REQUIRE_EINVOICE_VALIDATOR=1` | **451 bestanden, 0 übersprungen, 0 fehlgeschlagen** | neu: 4 Unit-Tests Domäne, 8 API-Tests E-Rechnung (`TESTPLAN.md` §4j); AD gegen Samba-Test-AD (**Simulation**) |
| Migration | `alembic upgrade head`, `alembic check` | bestanden | Migration 0012 nur ergänzend |
| Lint / Format / Typen Backend | `ruff check`, `ruff format --check`, `mypy app` | bestanden (114 Dateien) | |
| Frontend | `npm run lint`, `prettier --check`, `tsc -b`, `vitest run`, `vite build` | bestanden; **49 Unit-Tests** | |
| End-to-End mit axe | `playwright test` | **15 bestanden** | gegen uvicorn und `vite preview`, nicht über nginx; neu: E-Rechnung im Rechnungsdialog, Abschnitt E-Rechnung in der Mitgliedsmaske (axe) |
| Image Prüfwerkzeug | `docker build deploy/einvoice-validator`, Start schreibgeschützt ohne Capabilities | gebaut, `healthy`; gültige Datei 200, ungültige 406, Weboberfläche abgeschaltet (405) | lokal mit Basis-Image `mcr.microsoft.com/openjdk/jdk:21-ubuntu` (Docker Hub hier gedrosselt); das Standard-Image `eclipse-temurin:21-jre-noble` baut erst die CI |

CI auf GitHub ([Lauf 51092584700](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/51092584700), Commit `46177f3`):
**alle vier Jobs bestanden** – backend (451 Tests gegen das Prüfwerkzeug-Image aus `deploy/einvoice-validator` auf
Basis `eclipse-temurin:21-jre-noble`), frontend, e2e mit Docker-Compose-Stack über nginx (Prüfwerkzeug im Stack vom
Backend erreichbar, Migration 0012, Sicherung und Wiederherstellung, Parallelbetrieb), images mit Trivy auch für das
Prüfwerkzeug. Der erste Lauf ([51090181821](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/51090181821))
war im Job e2e fehlgeschlagen: Das Backend-Image enthielt `httpx` nicht (nur Testabhängigkeit); behoben durch die
Standardbibliothek.

**Update beim Auftraggeber (22.12.2026, Angabe des Auftraggebers, nicht von der Entwicklung geprüft):** Update auf
`v0.3.8` über den Tag mit `scripts/update.sh` erfolgreich, einschließlich des neuen Containers `einvoice-validator`.

**Nicht geprüft:** PDF/A-3-Konformität des ZUGFeRD-PDF (keine Prüfung mit veraPDF, OE-21); Annahme der E-Rechnungen
durch echte Empfänger oder Behördenportale; Eingang von E-Rechnungen (nicht umgesetzt).

## Version 0.3.7 – 22.12.2026

**Anlass:** Funktionen im Verein, Bankverbindungen mit verschlüsselter IBAN, Ortsteil, Import „Mitgliederliste (CSV)“
(Vorgaben des Vereins vom 22.12.2026, OE-20). Testdaten ausschließlich erfunden: Datei
`backend/tests/fixtures/mitgliederliste/mitgliederliste_fiktiv.csv` (Nummern T100001–T100005, Beispielnamen),
IBAN nur aus Bankdokumentationen (z. B. `DE89 3704 0044 0532 0130 00`). Die vom Verein genannte Beispielzeile wurde
nur für Spaltennamen und Formate verwendet, nicht als Testdatum.

| Prüfung | Befehl | Ergebnis | Hinweis |
|---|---|---|---|
| Backend gesamt | `pytest -q` mit `VEREIN_TEST_REQUIRE_LDAP=1` und `VEREIN_TEST_REQUIRE_CLAMAV=1` | **439 bestanden, 0 übersprungen, 0 fehlgeschlagen** | neu: 4 Unit-Tests (IBAN, Listenformat), 8 API-Tests Funktionen/Bankverbindung/Ortsteil, 6 API-Tests Import Mitgliederliste inkl. Rechteprüfung der Nebenwirkungen (`TESTPLAN.md` §4i); AD gegen Samba-Test-AD (**Simulation**), ClamAV als Container |
| Migration | `alembic upgrade head` auf leerer Datenbank, `alembic check` | bestanden | Migration 0011 nur ergänzend; Modell und Migration stimmen überein |
| Lint / Format / Typen Backend | `ruff check .`, `ruff format --check .`, `mypy app` | bestanden (111 Dateien) | |
| Frontend | `npm run lint`, `prettier --check`, `tsc -b`, `vitest run`, `vite build` | bestanden; **49 Unit-Tests** | |
| End-to-End mit axe | `playwright test` | **15 bestanden** | gegen uvicorn und `vite preview`, nicht über nginx; neu: Import Mitgliederliste mit Kategorie-Zuordnung, Reiter Funktionen und Bankverbindung mit IBAN-Abruf, Seite Funktionen, Filter „Funktion (heute)“ |

CI auf GitHub ([Lauf 51073910864](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/51073910864), Commit `706731b`):
**alle vier Jobs bestanden** (backend, frontend, e2e mit Docker-Compose-Stack über nginx und Migration 0011, images mit Trivy).

**Update und Import beim Auftraggeber (22.12.2026, Angabe des Auftraggebers, nicht von der Entwicklung geprüft):**
Update auf `v0.3.7` über den Tag mit `scripts/update.sh` erfolgreich; der Import „Mitgliederliste (CSV)“ funktioniert
mit der Liste des Vereins auf dessen System. Inhalte der Liste wurden nicht übermittelt (V-X-04).

**Nicht geprüft:** Import einer echten Mitgliederliste des Vereins (nur auf dem System des Vereins zulässig,
V-X-04); Excel-Dateien in Windows-1252 außer über den Unit-Test der Kodierung; große Dateien über 1.000 Zeilen.

## Version 0.3.5 – 22.12.2026

**Anlass:** Erlöse und Rechnungen über Erlöse (Festlegungen S-1, S-2). Testdaten ausschließlich erfunden (Kontakte,
Anschriften, Steuernummer `000/000/00000`, USt-IdNr. `DE000000000`, Beispiel-IBAN aus Bankdokumentationen).

| Prüfung | Befehl | Ergebnis | Hinweis |
|---|---|---|---|
| Backend gesamt | `pytest -q` mit `VEREIN_TEST_REQUIRE_LDAP=1` und `VEREIN_TEST_REQUIRE_CLAMAV=1` | **415 bestanden, 0 übersprungen, 0 fehlgeschlagen** | neu: 11 Unit-Tests der Rechenregel, 10 API-Tests (`TESTPLAN.md` §4h); AD gegen Samba-Test-AD (**Simulation**), ClamAV als Container |
| Migration | `alembic upgrade head` auf leerer Datenbank, `alembic check` | bestanden | Migration 0010 mit Checks `document_kind`, `total_sum`, `tax_total` und Schutz-Trigger für Positionen; Modell und Migration stimmen überein |
| Lint / Format / Typen Backend | `ruff check .`, `ruff format --check .`, `mypy app` | bestanden (105 Dateien) | |
| Frontend | `npm run lint`, `prettier --check`, `tsc -b`, `vitest run`, `vite build` | bestanden; **49 Unit-Tests** | neu: Vorschau der Berechnung in ganzen Cent |
| End-to-End mit axe | `playwright test` | **14 bestanden** | gegen uvicorn und `vite preview`, nicht über nginx; neu: Erlöse anlegen, Rechnung von Hand mit Vorschau, bearbeiten, Vier-Augen-Hinweis, verwerfen |

CI auf GitHub ([Lauf 51009179487](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/51009179487), Commit `4bde156`):
**alle vier Jobs bestanden** (backend, frontend, e2e mit Docker-Compose-Stack über nginx und Migration 0010, images mit Trivy).

**Nachtrag vom 22.12.2026 (Vorgabe des Vereins: 0 % muss möglich sein; Vorbereitung der Erstinstallation):** Wahl der
Umsatzsteuer je Erlös ohne Vorauswahl (steuerpflichtig oder steuerfrei/nicht steuerbar mit 0 %), Images immer mit der
bereitgestellten Version gekennzeichnet, `INSTALLATION.md` korrigiert.

| Prüfung | Befehl | Ergebnis | Hinweis |
|---|---|---|---|
| Backend gesamt | `pytest -q` mit `VEREIN_TEST_REQUIRE_LDAP=1` und `VEREIN_TEST_REQUIRE_CLAMAV=1` | **417 bestanden, 0 übersprungen, 0 fehlgeschlagen** | neu: Rechnung nur mit 0 % (kein Steuerbetrag, Hinweis im PDF), Gleichstand der Versionsangaben |
| Lint / Typen | `ruff check .`, `mypy app`, `npm run lint`, `tsc -b` | bestanden | |
| Frontend | `vitest run`, `vite build` | **49 bestanden** | |
| End-to-End mit axe | `playwright test` | **14 bestanden** | neu: Erlös ohne Vorauswahl abgewiesen, Auswahl „Steuerfrei – 0 %“ |
| Compose-Konfiguration | `docker compose -f compose.yaml config` nach `scripts/lib.sh` | Images `vamireo-verein-backend:0.3.5`, `vamireo-verein-proxy:0.3.5` | |

CI auf GitHub ([Lauf 51013108455](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/51013108455), Commit `f2c14c1`):
**alle vier Jobs bestanden** (backend, frontend, e2e mit Compose-Stack über nginx, Sicherung und Wiederherstellung, images mit Trivy).

**Version 0.3.6 (22.12.2026): Rückexport mit Zeilen- und Dateiende der Quelle, Prüfliste AT-01**

| Prüfung | Befehl | Ergebnis | Hinweis |
|---|---|---|---|
| Backend gesamt | `pytest -q` mit `VEREIN_TEST_REQUIRE_LDAP=1` und `VEREIN_TEST_REQUIRE_CLAMAV=1` | **421 bestanden, 0 übersprungen, 0 fehlgeschlagen** | neu: Rundlauf Byte für Byte mit LF-Zeilenenden, mit und ohne Zeilenende am Dateiende, und für Einträge aus Importen vor 0.3.6 (Rückfall auf den gespeicherten Import); Gegenprobe: ohne Rückfallregel schlägt der Test fehl |
| Lint / Typen | `ruff check .`, `ruff format --check .`, `mypy app`, `npm run lint`, `tsc -b` | bestanden | |
| Frontend | `vitest run`, `vite build` | **49 bestanden** | |
| End-to-End mit axe | `playwright test` | **14 bestanden** | |
| Abnahme AT-01 auf dem System des Vereins | `docs/ABNAHME_AT-01.md` | **nicht ausgeführt** | Durchführung durch den Verein mit dem echten Export |

**Erstinstallation beim Auftraggeber (22.12.2026, Angabe des Auftraggebers, nicht von der Entwicklung geprüft):**
Version 0.3.5 mit `scripts/install.sh` auf dem Server des Vereins installiert; Anmeldung des Administrators,
Anmeldung über das **echte Active Directory** und **Mailversand über den Mailserver des Vereins** funktionieren.
Damit sind AD- und SMTP-Anbindung erstmals außerhalb der Simulation bestätigt. Es handelt sich um eine Test- und
Abnahmeinstallation; die Anwendung ist nicht produktionsbereit.

**Nicht geprüft:** Festschreiben und Versenden einer Rechnung über Erlöse im Browser (im E2E-Stack ist das
Vier-Augen-Prinzip aus einem vorigen Test eingeschaltet; Festschreiben, PDF und Storno prüfen die API-Tests);
steuerliche Richtigkeit der vom Verein hinterlegten Sätze und Hinweise (Verantwortung des Vereins, S-2); Darstellung
sehr vieler Positionen im PDF (geprüft bis drei Positionen).

## Version 0.3.4 – 22.12.2026

**Anlass:** Versand von Rechnungen und Stornos per E-Mail mit PDF, sonst über die Druckliste (Festlegung B-13).
Testdaten ausschließlich erfunden (Personen, Adressen auf `example.invalid`, Beispiel-IBAN aus Bankdokumentationen).
E-Mails gehen nur an den lokalen SMTP-Testserver der Testsuite (**Simulation**).

| Prüfung | Befehl | Ergebnis | Hinweis |
|---|---|---|---|
| Backend gesamt | `pytest -q` mit `VEREIN_TEST_REQUIRE_LDAP=1` und `VEREIN_TEST_REQUIRE_CLAMAV=1` | **350 bestanden, 0 übersprungen, 0 fehlgeschlagen** | neu: 23 Versandtests (`TESTPLAN.md` §4f); AD gegen Samba-Test-AD und SMTP gegen Testserver (**Simulation**), ClamAV als Container |
| Migration | `alembic upgrade head` auf leerer Datenbank, `alembic check` | bestanden | Migration 0009 mit zwei Schutz-Triggern; Modell und Migration stimmen überein |
| Lint / Format / Typen Backend | `ruff check .`, `ruff format --check .`, `mypy app` | bestanden (101 Dateien) | |
| Frontend | `npm run lint`, `prettier --check`, `tsc -b`, `vitest run`, `vite build` | bestanden; **42 Unit-Tests** | |
| End-to-End mit axe | `playwright test` | **13 bestanden** | gegen uvicorn und `vite preview`, nicht über nginx; erweitert: Versand über die Druckliste, Sammel-PDF, als versendet markieren, Storno versenden |

**CI auf GitHub:** Der erste Lauf ([50993379701](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/50993379701),
Commit `447e53d`): frontend **bestanden**; backend mit Lint, Typprüfung und **350 bestandenen Tests**, aber die
Schwachstellenprüfung `pip-audit` schlug an: Pillow 13.0.0 (Abhängigkeit von WeasyPrint) hat die seit 0.3.3 neu
veröffentlichte Lücke GHSA-rr9w-vmjp-9cg9 (`ImageMath`), für die es noch keine behobene Version gibt. e2e und images
liefen deshalb nicht. `ImageMath` wird weder von der Anwendung noch von WeasyPrint aufgerufen, und Bilder werden nur
als PNG, JPEG oder WebP angenommen; daher eine Ausnahme nur für diese Kennung (OE-19, vom Auftraggeber am 22.12.2026 bestätigt). CI danach
([Lauf 50995144171](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/50995144171), Commit `7752a3c`): backend,
frontend, e2e (Docker-Compose-Stack über nginx mit Migration 0009, Versand über die Druckliste) und images (Trivy)
**bestanden**.

**Nachträge vom 22.12.2026 (Entscheidungen OE-12, OE-17, OE-18):** getrennte Rechte zum Ansehen und Ändern der
Sys-Seiten, automatische Löschung der WISO-Originaldateien nach 90 Tagen, Aufbewahrung der Sicherungen 30 Tage.

| Prüfung | Befehl | Ergebnis | Hinweis |
|---|---|---|---|
| Backend gesamt | `pytest -q` mit `VEREIN_TEST_REQUIRE_LDAP=1` und `VEREIN_TEST_REQUIRE_CLAMAV=1` | **394 bestanden, 0 übersprungen, 0 fehlgeschlagen** | neu: 43 Tests für Ansehen/Ändern (`test_sys_view_rights.py`), 1 Test für die Löschfrist |
| Lint / Format / Typen Backend | `ruff check .`, `ruff format --check .`, `mypy app` | bestanden (101 Dateien) | |
| Frontend | `npm run lint`, `prettier --check`, `tsc -b`, `vitest run`, `vite build` | bestanden; **45 Unit-Tests** | neu: Navigation mit Leserechten |
| End-to-End mit axe | `playwright test` | **13 bestanden** | Verwaltungsseiten mit vollen Rechten unverändert bedienbar |
| Aufbewahrung Sicherungen | Auswahlbefehl aus `scripts/backup.sh` mit Testdateien (31 und 29 Tage alt, fremde Datei, neue Sicherung) | nur die 31 Tage alte Sicherung ausgewählt | das ganze Skript lief lokal nicht (kein Compose-Stack); Sicherung und Wiederherstellung prüft der CI-Job e2e |

CI auf GitHub (Lauf 50999471004, Commit `e633cd8`): **alle vier Jobs bestanden** (backend, frontend, e2e mit Compose-Stack,
Sicherung und Wiederherstellung, images mit Trivy).

Nicht im Browser geprüft: die schreibgeschützte Darstellung für Personen nur mit `…read`-Rechten (geprüft sind
Server und Navigation); die nächtliche Löschaufgabe im laufenden Hintergrunddienst (geprüft ist die Aufgabe selbst).

**Nicht geprüft:** Versand über einen echten Mailserver des Vereins (nur SMTP-Testserver); Darstellung der E-Mail in
gängigen Mailprogrammen; Druck des Sammel-PDF auf Papier; Sammelversand über den laufenden Hintergrunddienst (lokal
läuft kein Celery-Worker; geprüft ist die Aufgabe selbst, im E2E-Test der Einzelversand, der sofort vorbereitet wird);
Laufzeit bei großen Sammelversänden (gemessen nur ca. 0,4 s je PDF).

## Version 0.3.3 – 21.12.2026

**Anlass:** Festschreibung mit lückenloser Rechnungsnummer, Storno, Bankverbindung des Vereins, Briefpapier als PDF
und Rechnungs-PDF mit GiroCode (Festlegungen S-1, S-3, S-4, B-14). Testdaten ausschließlich erfunden: Personen,
Beispiel-IBAN `DE89 3704 0044 0532 0130 00` aus Bankdokumentationen, ein mit WeasyPrint erzeugtes Briefpapier
(`backend/tests/fixtures/briefpapier/briefpapier_fiktiv.pdf`). „Heute“ im Test festgesetzt (01.02.2027).

| Prüfung | Befehl | Ergebnis | Hinweis |
|---|---|---|---|
| Backend gesamt | `pytest -q` mit `VEREIN_TEST_REQUIRE_LDAP=1` und `VEREIN_TEST_REQUIRE_CLAMAV=1` | **327 bestanden, 0 übersprungen, 0 fehlgeschlagen** (nach dem ersten Schritt 308) | neu: Festschreibung und Storno (15 Tests), Briefpapier und PDF (19 Tests, `TESTPLAN.md` §4e); ClamAV lokal als Container `clamav/clamav:1.4` wie in der CI; AD-Tests gegen Samba-Test-AD (**Simulation**) |
| Migration | `alembic upgrade head` auf leerer Datenbank, `alembic check` | bestanden | Migrationen 0007 und 0008 mit Triggern; Modell und Migration stimmen überein |
| Lint / Format / Typen Backend | `ruff check .`, `ruff format --check .`, `mypy app` | bestanden (100 Dateien) | |
| Frontend | `npm run lint`, `tsc -b`, `vitest run`, `vite build` | bestanden; **41 Unit-Tests** | Software-Info liest nur nummerierte Versionen aus dem Changelog |
| End-to-End mit axe | `playwright test` | **13 bestanden** | gegen uvicorn und `vite preview`, nicht über nginx; neu: Festschreiben und Stornieren, Briefpapier über die Oberfläche hochladen (echter ClamAV), Ränder, Vorschau, PDF-Download |
| Sichtprüfung PDF | Beispielrechnung ohne und mit erfundenem Briefpapier als Bild | in Ordnung | Anschrift im Fensterbereich nach DIN 5008, Infoblock, Positionen, Überweisungskasten mit GiroCode |

**CI auf GitHub:** Der Lauf zum ersten Schritt ([50884194428](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/50884194428),
Commit `96c0e12`) schlug im Frontend-Test der Software-Info fehl: Der Abschnitt „Unveröffentlicht“ im Changelog
wurde als neueste Version gelesen. Behoben (Commit `ece342e`); CI danach ([50885149424](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/50885149424))
alle vier Jobs **bestanden**. Der Lauf zum Abschluss ([50889097828](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/50889097828),
Commit `ad64431`): backend (mit echtem ClamAV), frontend und images (Trivy, Backend-Image mit den neuen
Systempaketen) **bestanden**; e2e schlug fehl: Nach dem Speichern der Ränder baute das Nachladen das Formular neu
auf, und die Meldung „Gespeichert.“ verschwand (gespeichert war richtig; derselbe Fehlertyp wie bei 0.3.2). Behoben,
der Test prüft zusätzlich den gespeicherten Wert; lokal danach 13 E2E bestanden. Der nächste Lauf
([50890904199](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/50890904199), Commit `fb71001`) scheiterte im
E2E-Test an einem Testfehler: Der Abruf der Vorschau über den separaten Anfragekontext von Playwright schickte das im
Stack als „Secure“ gesetzte Sitzungs-Cookie über `http://127.0.0.1` nicht mit (401). Der Test ruft die Vorschau jetzt
aus der Seite ab; lokal 13 E2E bestanden. CI danach ([Lauf 50892706734](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/50892706734),
Commit `0c05b4f`): backend, frontend, e2e (Docker-Compose-Stack über nginx, mit ClamAV und Migration 0008) und
images (Trivy) **bestanden**.

**Nicht geprüft:** Lesen des GiroCodes mit einer echten Banking-App (geprüft sind die Eingangswerte des
QR-Erzeugers nach EPC069-12); Druck auf Papier; Briefpapier aus gängigen Textprogrammen des Vereins (nur ein
erzeugtes Test-PDF); PDF/A (nicht vorgesehen vor 0.3.6); Versand (0.3.4). Das Backend-Image mit den neuen
Systempaketen wurde lokal nicht gebaut (Debian-Spiegel hier nicht erreichbar); das prüft der CI-Job „images“.

## Version 0.3.2 – 21.12.2026

**Anlass:** Abrechnung nach Geschäftsjahr mit anteiliger Berechnung bei unterjährigem Eintritt (Festlegungen B-4,
B-5); danach einschaltbares Vier-Augen-Prinzip bei der Freigabe (Festlegung B-11) und Abrechnungsbeginn als Stichtag
(Festlegung B-15). Testdaten ausschließlich erfunden; „heute“ im Test festgesetzt (01.02.2027). Umgebung wie 0.2.0.

| Prüfung | Befehl | Ergebnis | Hinweis |
|---|---|---|---|
| Backend gesamt | `pytest -q -rs` mit `VEREIN_TEST_REQUIRE_LDAP=1` | **293 bestanden, 0 übersprungen, 0 fehlgeschlagen** (mit Abrechnungsbeginn; mit Vier-Augen-Prinzip 288; nach der Korrektur „Ändern ab“ 285, zuvor 282) | neu: Abrechnungsbeginn (5 Tests: Domäne, Überspringen ohne Rechnung, Grenze, Geschäftsjahr, Einstellung und Audit); Vier-Augen-Prinzip (3 Tests: eigenes Recht, Sperre bei Einzel- und Sammelfreigabe, automatische Entwürfe und Neu berechnen); „Ändern ab“ ohne doppelt abgerechnete Zeiträume (3 Tests); Tabellentests für Raster, sechs Regeln, „beitragsfrei in den letzten N Monaten“, Rundung; API-Tests Eintritt 15.08. (5/12), Geschäftsjahr ab 01.07., Eingabeprüfung (`TESTPLAN.md` §4d); AD-Tests gegen Samba-Test-AD (**Simulation**) |
| Migration | `alembic upgrade head` auf leerer Datenbank, `alembic check` | bestanden | Migrationen 0005 (Check-Constraints) und 0006 (`invoices.recalculated_by`); Modell und Migration stimmen überein |
| Lint / Format / Typen Backend | `ruff check .`, `ruff format --check .`, `mypy app` | bestanden (96 Dateien) | |
| Frontend | `npm run lint`, `tsc -b`, `vitest run`, `vite build` | bestanden; **41 Unit-Tests** | neu: Menüpunkt „Abrechnungseinstellungen“ nur mit `billing.settings` |
| End-to-End mit axe | `playwright test` | **12 bestanden** | gegen uvicorn und `vite preview`, nicht über nginx; neu: Pooleintrag „nach Geschäftsjahr“, anteilige Vorschau 15,00 € bis 31.12.2026; Vier-Augen-Prinzip (Rolle mit `billing.settings` anlegen und zuweisen, einschalten, eigener Entwurf ohne Freigabe), Feld Abrechnungsbeginn |

**CI auf GitHub** ([Lauf 50838920726](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/50838920726), Commit
`d451b96`): backend, frontend, e2e (Docker-Compose-Stack über nginx, mit Migration 0005) und images (Trivy)
**bestanden**. Nach der Korrektur „Ändern ab“ lokal erneut: 285 Backend-Tests, 40 Vitest, 11 E2E bestanden;
CI ([Lauf 50841868220](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/50841868220), Commit `60bc379`): alle vier
Jobs **bestanden**. Vier-Augen-Prinzip: Der erste CI-Lauf ([50849076334](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/50849076334),
Commit `d00a229`) schlug im neuen E2E-Test fehl: Nach dem Speichern baute das Nachladen der Einstellung das Formular
neu auf und die Meldung „Gespeichert.“ verschwand (gespeichert war richtig). Behoben, der Test prüft zusätzlich den
Stand nach dem Neuladen. Lokal danach 288 Backend-Tests, 41 Vitest, 12 E2E bestanden;
CI ([Lauf 50851186890](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/50851186890), Commit `97ded8a`): alle vier
Jobs **bestanden**. Abrechnungsbeginn (B-15): lokal 293 Backend-Tests, 41 Vitest, 12 E2E bestanden;
CI ([Lauf 50864843843](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/50864843843), Commit `e886f5c`): alle vier
Jobs **bestanden**.

**Nicht geprüft:** Festschreibung, Nummern, PDF und Versand (nicht enthalten).

## Version 0.3.1 – 21.12.2026

**Anlass:** Rechnungsentwürfe nach der Festlegung B-12 („Entwurf mit Freigabe“). Testdaten ausschließlich
erfunden. Für die Erzeugung wird „heute“ im Test festgesetzt (z. B. 01.02.2027), damit die Zeiträume nicht vom
Testtag abhängen. Umgebung wie 0.2.0.

| Prüfung | Befehl | Ergebnis | Hinweis |
|---|---|---|---|
| Backend gesamt | `pytest -q -rs` mit `VEREIN_TEST_REQUIRE_LDAP=1` | **255 bestanden, 0 übersprungen, 0 fehlgeschlagen** | neu: 2 Unit-Tests (fällige Zeiträume, Grenze von 12 nachzuholenden Zeiträumen), 19 API-Tests Rechnungsentwürfe (Rechte und Rollentrennung, Erzeugung mit Weitersetzen, AT-02 an erzeugten Entwürfen, Zahler, einmalig, Ende, beitragsfreie Zeiträume ohne Rechnung (B-10), Fälle zur Prüfung, **zwei parallele Läufe in Threads gegen echte PostgreSQL**, Unique-Index, täglicher Hintergrundlauf mit Benachrichtigung, Freigabe einzeln/gesammelt/zurück, Neu berechnen, Verwerfen mit erneuter Abrechnung, Schutz abgerechneter Zuordnungen, Suche und Seiten); LDAP gegen Samba-Test-AD (**Simulation**) |
| Migration | `alembic upgrade head` auf leerer Datenbank, `alembic check` | bestanden | Tabelle `invoices`, partieller Unique-Index; Modell und Migration stimmen überein |
| Lint / Format / Typen Backend | `ruff check .`, `ruff format --check .`, `mypy app` | bestanden (96 Dateien) | |
| Frontend | `npm run lint`, `tsc -b`, `vitest run`, `vite build` | bestanden; **40 Unit-Tests** | neu: Menüpunkt „Rechnungsentwürfe“ nur mit `billing.prepare` oder `billing.approve` |
| End-to-End mit axe | `playwright test` | **10 bestanden** | gegen uvicorn und `vite preview`, nicht über nginx; neu: „Nächste Rechnung“ auf heute korrigieren, Fällige jetzt erzeugen (50,00 €), Freigabe über Auswahl, Dialog Verwerfen, Rechnungen im Mitgliederreiter; axe auf der neuen Seite und den Dialogen |

**CI auf GitHub** ([Lauf 50827566844](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/50827566844), Commit
`cf9907d`, vor der Festlegung B-10): backend, frontend, e2e (Docker-Compose-Stack über nginx, mit Migration 0004)
und images (Trivy) **bestanden**. Nach B-10 (keine Rechnung über 0,00 €) lokal erneut: 255 Backend-Tests,
40 Vitest, 10 E2E bestanden; CI ([Lauf 50830238966](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/50830238966),
Commit `8fe1ecc`): alle vier Jobs **bestanden**.

**Nicht geprüft:** Der tägliche Zeitplan im laufenden Celery-beat-Dienst (geprüft ist die Aufgabe selbst, direkt
aufgerufen); Festschreibung, Nummern, PDF und Versand (nicht enthalten).

## Version 0.3.0 – 21.12.2026

**Anlass:** Beiträge und Spenden nach der Festlegung des Vereins (Pool, zzgl. Betrag, Intervall, nächste Rechnung).
Testdaten ausschließlich erfunden; die Beispiele bilden die vom Verein genannten Modelle nach (40 €/20 €,
Grundbetrag 18 € plus individueller Betrag). Umgebung wie 0.2.0.

| Prüfung | Befehl | Ergebnis | Hinweis |
|---|---|---|---|
| Backend gesamt | `pytest -q -rs` mit `VEREIN_TEST_REQUIRE_LDAP=1` | **234 bestanden, 0 übersprungen, 0 fehlgeschlagen** | neu: 19 Unit-Tests Berechnung und Platzhalter, 19 API-Tests Beiträge (Rechte, Pool, Beträge ab Datum, Zahlungsarten, Textbausteine, Zuordnungen, Exclusion-Constraint, Audit); Rechteabdeckungstest umfasst die neuen Endpunkte; LDAP gegen Samba-Test-AD (**Simulation**) |
| Migration | `alembic upgrade head` auf leerer Datenbank | bestanden | Erweiterung `btree_gist`, Startdaten, Katalogabgleich mit Rolle „Beitragsverwaltung“ |
| Lint / Format / Typen Backend | `ruff check .`, `ruff format --check .`, `mypy app` | bestanden (93 Dateien) | |
| Frontend | `npm run lint`, `tsc -b`, `vitest run`, `vite build` | bestanden; **39 Unit-Tests** | neu: Betragsanzeige und -eingabe |
| End-to-End mit axe | `playwright test` | **9 bestanden** | gegen uvicorn und `vite preview`, nicht über nginx; neu: Pool, Zahlungsarten, Textbaustein-Vorschau, Zuordnung 40 € + 10 € = 50 €, Ausschlussgruppe; ein erster Lauf fand einen zu kleinen Abstand zwischen Kontrollkästchen und aufklappbarer Platzhalterliste (WCAG 2.2 Zielgröße), behoben |

**CI auf GitHub** ([Lauf 50820467700](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/50820467700), Commit
`1a15739`): backend, frontend, e2e (Docker-Compose-Stack über nginx, mit Migration 0003 und `btree_gist` im
Datenbank-Image) und images (Trivy) **bestanden**.

**Nicht geprüft:** Erzeugung von Rechnungen (nicht enthalten).

## Version 0.2.2 – 21.12.2026

**Anlass:** Festlegungen des Vereins zu ART, FAMILIENSTATUS, AKTIVVON/AKTIVBIS, INDIVIDUELL1–20 (OE-05) und
zum Nummernformat (OE-08). Testdaten ausschließlich künstlich. Umgebung wie 0.2.0.

| Prüfung | Befehl | Ergebnis | Hinweis |
|---|---|---|---|
| Backend gesamt | `pytest -q -rs` mit `VEREIN_TEST_REQUIRE_LDAP=1` | **196 bestanden, 0 übersprungen, 0 fehlgeschlagen** | neu: 3 Unit-Tests Nummernformat, 3 API-Tests Mitglieder (Nummern oberhalb der höchsten, Familienstatus, Aktiv von/bis), 3 API-Tests Import (Warnungen, ART-Vorbelegung, INDIVIDUELL im Rückexport); LDAP gegen Samba-Test-AD (**Simulation**) |
| Lint / Format / Typen Backend | `ruff check .`, `ruff format --check .`, `mypy app` | bestanden (88 Dateien) | |
| Frontend | `npm run lint`, `tsc -b`, `vitest run`, `vite build` | bestanden; **37 Unit-Tests** | |
| End-to-End mit axe | `playwright test` | **8 bestanden** | gegen uvicorn und `vite preview`, nicht über nginx; neu geprüft: Tausenderpunkt voreingestellt, Familienstatus-Auswahl |

**CI auf GitHub:** Der erste Lauf für Commit `42bb2d5`
([50793902342](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/50793902342)) schlug im E2E-Test
„Vereinseinstellungen“ fehl: Die Meldung „Gespeichert.“ ging verloren, wenn die Seite den neuen Stand schneller
nachlud, als der Test prüfte (zeitabhängiger Fehler, bestand schon vorher). Nach der Korrektur in `9de37b1`
([50795661527](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/50795661527)) **bestanden** backend,
frontend, e2e (Docker-Compose-Stack über nginx) und images (Trivy).

## Version 0.2.1 – 21.12.2026

**Anlass:** Abgleich des WISO-Imports mit den Strukturmerkmalen eines Originalexports (`MIGRATION.md` §2.1).
Geprüft wurde ausschließlich mit künstlichen Dateien; die neue Testdatei
`backend/tests/fixtures/wiso/mitglieder_wiso_schreibweise.csv` bildet die beobachtete Struktur mit erfundenen
Werten nach (Windows-1252, CRLF, alle Werte in Anführungszeichen, innere Anführungszeichen nicht verdoppelt,
unsortierte DBINDEX, mehrzeiliger Wert). Umgebung wie 0.2.0.

| Prüfung | Befehl | Ergebnis | Hinweis |
|---|---|---|---|
| Backend gesamt | `pytest -q -rs` mit `VEREIN_TEST_REQUIRE_LDAP=1` | **187 bestanden, 0 übersprungen, 0 fehlgeschlagen** | neu: 3 Unit-Tests WISO-Schreibweise, 1 API-Test Import mit Status und byte-gleichem Rückexport; LDAP gegen Samba-Test-AD (**Simulation**) |
| Lint / Format / Typen Backend | `ruff check .`, `ruff format --check .`, `mypy app` | bestanden (88 Dateien) | |
| Frontend | `npm run lint`, `tsc -b`, `vitest run`, `vite build` | bestanden; **37 Unit-Tests** | |
| End-to-End mit axe | `playwright test` | **8 bestanden** | gegen uvicorn und `vite preview`, nicht über nginx; der WISO-Import im Browser lief mit der neuen Voreinstellung Windows-1252 und einer UTF-8-Datei mit BOM (Kodierung richtig erkannt) |

**CI auf GitHub** ([Lauf 50785752223](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/50785752223), Commit
`82c8776`): backend, frontend, e2e (Docker-Compose-Stack über nginx) und images (Trivy) **bestanden**.

**Nicht ausgeführt:** ein Testimport echter WISO-Daten (bewusst nicht, V-X-04); die Abnahme AT-01 durch den
Auftraggeber auf seinem System steht aus.

## Version 0.2.0 – 21.12.2026

**Umgebung:** wie 0.1.0 (Entwicklungscontainer, Python 3.12, Node 22, PostgreSQL 17 und Redis als Container,
Samba-Test-AD, Playwright mit Chromium). Lauf am 21.12.2026, 10:15–10:35 UTC. Testdaten ausschließlich künstlich
(`backend/tests/fixtures/wiso/mitglieder_fiktiv.csv` und in den Tests erzeugte Werte).

### Ergebnisse

| Prüfung | Befehl | Ergebnis | Hinweis |
|---|---|---|---|
| Backend Unit | `pytest tests/unit` | **59 bestanden** | |
| Backend API | `pytest tests/api` | **91 bestanden** | davon neu: 16 Mitglieder, 13 WISO-Import; echte PostgreSQL 17; E-Mail gegen lokalen SMTP-Testserver (**Simulation**) |
| LDAP und Windows-Anmeldung | `pytest tests/ldap` mit `VEREIN_TEST_REQUIRE_LDAP=1` | **33 bestanden** | gegen Samba-Test-AD (**Simulation**) |
| Backend gesamt | `pytest -q -rs` | **183 bestanden, 0 übersprungen, 0 fehlgeschlagen** | |
| Lint / Format / Typen Backend | `ruff check .`, `ruff format --check .`, `mypy app` | bestanden (88 Dateien) | |
| Frontend | `npm run lint`, `tsc -b --noEmit`, `vitest run`, `vite build` | bestanden; **37 Unit-Tests** | |
| End-to-End mit axe | `playwright test` | **8 bestanden** | gegen uvicorn und `vite preview`, **nicht** über nginx (in der CI über nginx) |
| Shell-Skripte | `shellcheck scripts/*.sh` | neue Skripte ohne Befund | drei ältere Hinweise in `check-parallel.sh` unverändert |
| Sicherung und Wiederherstellung (lokal) | `scripts/backup.sh`, `scripts/restore.sh` | bestanden | siehe unten |

**Sicherung und Wiederherstellung lokal:** Weil die Debian-Paketquellen in dieser Umgebung nicht erreichbar sind,
ließen sich die Anwendungs-Images nicht bauen. Geprüft wurde deshalb gegen einen Ersatz-Stack aus `compose.yaml`
mit echter PostgreSQL 17 und einem einfachen Python-Container an Stelle des Backends (nur für Dateizugriff):

- Sicherung erstellt, Datei verschlüsselt mit Rechten `0600` (24 KB, 1 s).
- Falscher Schlüssel: Abbruch „lässt sich nicht entschlüsseln“, nichts verändert.
- Ohne `--yes` und ohne Terminal: Abbruch vor jeder Änderung.
- Wiederherstellung nach Änderung von Datenbank und Dokumenten: Datenbank und Dokumentablage wieder im
  Sicherungsstand, verschobene und neue Dateien entfernt; Anwendungsrolle hat wieder Zugriff; **Dauer 15 s**.

Der vollständige Test mit den echten Images läuft als CI-Schritt „Sicherung und Wiederherstellung“ im
Compose-Stack nach den Browser-Tests (Ergebnis unten).

### CI auf GitHub

Lauf [50781764824](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/50781764824) zum Commit `41eeff5` am 21.12.2026: **alle vier Jobs erfolgreich.**

| Job | Ergebnis |
|---|---|
| backend | ruff, mypy, pytest mit echter PostgreSQL, ClamAV und Test-AD (**Simulation**), pip-audit – bestanden |
| frontend | Lint, Typen, Vitest, Build, npm audit – bestanden |
| e2e | Compose-Stack mit nginx, Test-AD und Mailpit (**Simulation**): Playwright **8 bestanden** über den Proxy; **Sicherung und Wiederherstellung bestanden** (Sicherung 104 KB in 2 s, Wiederherstellung **44 s** einschließlich Neustart; Kontakte und Dokument danach im Sicherungsstand, Bereitschaftsprüfung ok); Parallelbetrieb bestanden |
| images | Images gebaut, Trivy (kritisch/hoch) ohne Befund |

**Korrekturen während der Tests:** Der Mitglieder-Export im WISO-Format war nur über die Schnittstelle erreichbar;
er hat jetzt einen Dialog in der Mitgliederliste (mit E2E-Test). Der Menüpunkt „Vereinseinstellungen“ stand in der
Gruppe „Organisation“; nach TA §5.1 gehören anwendungseigene Seiten in eine eigene Gruppe zwischen „Anbindungen“
und „System“ – verschoben, Navigationstests angepasst.

### E2E-Tests im Einzelnen (neu in 0.2.0)

| Test | Prüft |
|---|---|
| Vereinseinstellungen und fachliches Konto | Nummernkreis und Zusatzfeld speichern, axe; Admin sieht keine Mitglieder; lokales Konto anlegen, Rolle „Mitgliederverwaltung“ mit Begründung zuweisen |
| WISO-Import | Upload der künstlichen Datei, ART-Zuordnung, Probelauf, Übernahme von 4 Einträgen, Wiederholimport „4 unverändert“, axe |
| Mitgliederliste und -maske | WISO-Export-Dialog mit Download (DBINDEX, Umlaute), Suche, Ort ändern, alle Reiter mit axe, Archivieren mit Begründung, neues Mitglied mit Nummer 100 aus dem Nummernkreis, dunkler Modus |

### Nicht ausgeführt

| Prüfung | Grund | Wann |
|---|---|---|
| Import echter WISO-Exporte | Beispieldateien stehen aus (OE-05); echte Mitgliederdaten werden nicht verwendet | nach OE-05 |
| Installation, Update und Deinstallation per Skript | Images in dieser Umgebung nicht baubar; nur Review und shellcheck | CI bzw. Testsystem des Vereins |
| Restore nach Bankimport und Beitragslauf (AT-14) | Funktionen fehlen noch | 0.9 |
| Eigener Test der Sicherheits-Header | noch kein Test | offen |
| OWASP ZAP, Gerätetests, AD und Mailserver des Vereins | wie 0.1.0 | wie 0.1.0 |

### Bewertung

Mitglieder, WISO-Import und Betriebsskripte sind automatisiert geprüft, der Import jedoch nur mit künstlichen
Daten. Die Anwendung ist **nicht produktionsbereit**.

## Version 0.1.0 – 21.12.2026

**Umgebung:** Entwicklungscontainer (Linux), Python 3.12.3, Node 22, PostgreSQL 17.12 (Container), Redis
(Container), Samba-Test-AD 4.19.5 mit Test-CA und KDC (Container), Playwright 1.63 mit Chromium.
Lauf am 21.12.2026, 09:10–09:13 UTC.

### Ergebnisse

| Prüfung | Befehl | Ergebnis | Hinweis |
|---|---|---|---|
| Backend Unit | `pytest tests/unit` | **59 bestanden** | inkl. 21 Tests WISO-Format, 17 Tests SEPA-Prüfziffern |
| Backend API | `pytest tests/api` | **62 bestanden** | echte PostgreSQL 17, eingeschränkte Anwendungsrolle; E-Mail gegen lokalen SMTP-Testserver (**Simulation**) |
| LDAP und Windows-Anmeldung | `pytest tests/ldap` mit `VEREIN_TEST_REQUIRE_LDAP=1` | **33 bestanden** | gegen Samba-Test-AD und dessen KDC (**Simulation**); nicht gegen das AD des Vereins und nicht mit einem Windows-Browser |
| Backend gesamt | `pytest -q -rs` | **154 bestanden, 0 übersprungen, 0 fehlgeschlagen** | |
| Lint / Format Backend | `ruff check .`, `ruff format --check .` | bestanden | |
| Typprüfung Backend | `mypy app` | bestanden (81 Dateien) | |
| Frontend Lint / Format | `eslint .`, `prettier --check` | bestanden | |
| Frontend Typprüfung | `tsc -b --noEmit` | bestanden | |
| Frontend Unit | `vitest run` | **37 bestanden** (4 Dateien) | Navigation (TA-N03, TA-N06), Info/Handbuch, Kontrast (23 Prüfungen, TA-F02), Formatierung |
| Frontend Build | `vite build` | bestanden | |
| End-to-End mit axe | `playwright test` | **5 bestanden** | siehe Einschränkung unten |

**Einschränkung E2E:** Die Browser-Tests liefen gegen Backend (uvicorn) und Oberfläche (`vite preview`) direkt,
**nicht** gegen den Compose-Stack mit nginx. Sicherheits-Header, CSP und Rate-Limits des Proxys sind damit nicht
geprüft. In der CI ist der vollständige Compose-Lauf vorgesehen.

**Korrektur während des Testlaufs:** Der E2E-Test deckte auf, dass ein reiner Administrator auch beim bewussten
Wechsel auf den Reiter „verein“ sofort nach sys umgeleitet wurde. Behoben (Umleitung nur beim Ankommen nach der
Anmeldung); danach alle Tests erneut ausgeführt.

### E2E-Tests im Einzelnen

| Test | Prüft |
|---|---|
| Anmeldeseite | Original-Logo bytegleich ausgeliefert, axe ohne Befund |
| Administrator | Zwei-Faktor-Pflicht beim ersten Anmelden (TA-P03), Start direkt in sys (TA-N03), Sys-Gruppen in der Reihenfolge der Vorgabe (TA §5.1), ohne fachliche Rechte nur „Übersicht“ im Reiter verein, axe |
| Organisation | ungültige Gläubiger-ID abgewiesen (Prüfziffer), gültige gespeichert, Vereinsname in der Kopfzeile (V-R-01, TA-O01) |
| Einstellungen | VAMIREO-Anwendungen als Liste, `http://` abgewiesen, `https://` gespeichert, Link mit `target="_blank"` und `rel="noopener noreferrer"` (TA-Q01–Q04) |
| Versandprotokoll, Benachrichtigungen, Info | Seiten erreichbar, axe ohne Befund, dunkler Modus |

### CI auf GitHub

Lauf [50767571122](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/50767571122) zum Commit `e2c3a18` am 21.12.2026: **alle vier Jobs erfolgreich.**

| Job | Schritte |
|---|---|
| backend | ruff, mypy, pytest mit echter PostgreSQL und Test-AD (**Simulation**), pip-audit |
| frontend | ESLint/Prettier, tsc, Vitest, Build, npm audit (hoch/kritisch) |
| e2e | Compose-Stack mit nginx, Test-AD und Mailpit (**Simulation**) gebaut und gestartet, Playwright mit axe über den Proxy, Parallelbetrieb `check-parallel.sh` |
| images | Images gebaut, Trivy-Scan beider Images (kritisch/hoch) ohne Befund |

Damit liefen die Browser-Tests in der CI auch über nginx. Die Sicherheits-Header selbst prüft noch kein eigener Test.

### Nicht ausgeführt

| Prüfung | Grund | Wann |
|---|---|---|
| Eigener Test der Sicherheits-Header (CSP, HSTS) | noch kein Test vorhanden | Phase 0.2 |
| ClamAV-Prüfung | in 0.1.0 kein Datei-Upload außer dem Logo (Typ- und Größenprüfung getestet) | Phase 0.5 |
| OWASP ZAP (TA-X07) | vor der Freigabe | 0.9 |
| Gerätetests der App-Installation (TA-W04) | keine Geräte in dieser Umgebung | 0.9 |
| AD des Vereins, Terminalserver mit Windows-Anmeldung | Zugang beim Auftraggeber | Testumgebung des Auftraggebers |
| Mailserver des Vereins | Zugang beim Auftraggeber | Testumgebung des Auftraggebers |
| Backup und Wiederherstellung (TA-B06, AT-14) | Skripte fehlen noch | Phase 0.2 (umgesetzt in 0.2.0) |
| Bankanbindung (AT-05) | noch nicht umgesetzt; keine Verbindung zu Banken | ab 0.4 (Simulation), real nur nach Freigabe |

### Bewertung

Die Grundausstattung und die Vorarbeiten der Phase 0.1 sind automatisiert geprüft. Die Anwendung enthält noch
keine fachlichen Funktionen und ist **nicht produktionsbereit**.
