# Changelog

Alle nennenswerten Änderungen an VAMIREO.verein werden hier dokumentiert.
Format angelehnt an [Keep a Changelog](https://keepachangelog.com/de/1.1.0/), Versionierung nach [Semantic Versioning](https://semver.org/lang/de/). Vor 1.0.0 entspricht die Minor-Version der abgeschlossenen Entwicklungsphase (`0.<Phase>.<Korrektur>`).

## [0.9.4] – 2027-01-02

### Neu
- **Übungsinstallation** (AB-2, AB-3): `scripts/uebung.sh anlegen` legt neben der echten Installation eine getrennte Installation mit erfundenen Daten an (eigenes Compose-Projekt, Port 8491, eigene Datenbank und Secrets): „Übungsverein Musterstadt e. V.“ mit etwa 60 Mitgliedern und Kontakten, einem abgerechneten Jahr, Zahlungen, einer Rücklastschrift, offenen Posten, Buchungen, Belegen, einer Spende, einem Förderprojekt und einem Budget, dazu ein Übungskonto je Standardrolle. Das Füllen wird verweigert, wenn die Datenbank schon Fachdaten enthält.
- **Übungsmodus** (`VEREIN_TRAINING_MODE`, nur für die Übungsinstallation): rotes Band „ÜBUNG – erfundene Daten“ auf jeder Seite und im Portal, „ÜBUNG“ auf jeder Seite jedes PDF, „[ÜBUNG]“ im Betreff; E-Mails werden nicht versendet, FinTS bleibt aus, Lastschriftdateien heißen `UEBUNG-NICHT-EINREICHEN-…`.
- **Kurzanleitungen je Rolle** mit Bildschirmfotos aus der Übungsinstallation (AB-1, TA-H08): Benutzerhandbuch Abschnitt 12 für Mitgliederverwaltung, Beiträge und Abrechnung, Finanzen, Buchhaltung und Kassenprüfung, Administrationshandbuch §14d für die Systemadministration. Das Handbuch in der Anwendung zeigt jetzt Bilder aus `docs/bilder`. Die Bildschirmfotos erzeugt `npm run screenshots` (Verzeichnis `e2e`) aus einer Übungsinstallation.
- **Abnahmeunterlagen für 1.0** (AB-4): `docs/ABNAHME_1.0.md` mit allen Abnahmetests AT-01 bis AT-15, Nachweisen, offenen Punkten und Definition of Done zum Ausfüllen; `docs/GERAETETEST.md` mit der Checkliste für Geräte, App-Installation und Druck (TA-W04).

### Hinweise zum Update
- **Kein neues Recht**, bestehende Rollen bleiben unverändert. Keine Migration.
- Die echte Installation ändert sich nur, wenn `VEREIN_TRAINING_MODE=true` gesetzt wird – das bitte nie in der `.env` der echten Installation tun.
- Die Übungsinstallation braucht etwa so viel Arbeitsspeicher wie die echte (rund 4 GB).

### Geändert
- Festlegungen RR-1 bis RR-6 zur Löschung der Buchhaltungsunterlagen vom Verein bestätigt (OE-51).
- Festlegungen ÜB-1 bis ÜB-6 der Version 0.9.4 zur Bestätigung (OE-53). `ABNAHME_1.0.md` nennt die Lücken L1 bis L9 zu MUSS-Anforderungen, über die der Verein vor 1.0 entscheidet.
- Anforderungsmatrix bereinigt; veraltete Hinweise in Administrations- und Installationsanleitung zu Benachrichtigungen per E-Mail, Löschung der Buchhaltungsunterlagen und Bankabruf korrigiert.

## [0.9.3] – 2027-01-02

### Neu
- **Löschliste für Buchhaltungsunterlagen** (TA-X06, OE-15, LB-1 bis LB-4): Unter Mitglieder → Löschliste erscheint je Kalenderjahr ein Eintrag „Buchhaltungsunterlagen ‹Jahr›“ mit der Anzahl je Art. Rechnungen, Kontoumsätze, Kontoauszug-Importe, Belege, Lastschriftstapel und Mahnschreiben werden 8 Jahre nach Ende des Jahres fällig, Zuwendungen und Zuwendungsbestätigungen nach 10 Jahren. Vorschlag und Freigabe durch zwei verschiedene Personen, Zurückstellen wie bisher. Frühestens fällig ist der Eintrag am 01.01.2035.
- Bei der Freigabe werden Dateien und Personenbezug gelöscht (Namen, Anschriften, IBAN, Verwendungszwecke, Bemerkungen, zugehörige E-Mails) und die Verknüpfung zum Kontakt entfernt; Beträge, Daten, Nummern, Beitragsarten und Klassifikation bleiben für Auswertungen.
- Unterlagen von Förderprojekten, deren „Aufbewahren bis“ noch nicht erreicht ist, bleiben außen vor. Jahresabschlüsse werden nie gelöscht.
- Sperren je Jahr mit Hinweis, was zu tun ist: Rechnungsentwürfe, Rechnungen mit offenem Betrag, nicht festgeschriebene Buchungen, nicht abgeschlossene Lastschriftstapel, Mahnungsentwürfe, Entwürfe von Zuwendungsbestätigungen.

### Hinweise zum Update
- **Kein neues Recht**, bestehende Rollen bleiben unverändert: Vorschlagen und Freigeben mit `privacy.deletions`.
- Die Migration 0036 ergänzt leere Spalten und Prüfbedingungen für bereinigte Unterlagen und erweitert die Schutz-Trigger um eine Ausnahme, die nur die Freigabe in der Löschliste nutzt. Bestehende Daten bleiben unverändert; vor 2035 wird nichts fällig.

### Geändert
- Ausnahme in der Schwachstellenprüfung für bleach (OE-46) und Festlegungen LL-1 bis LL-8 zum FinTS-Abruf (OE-47) vom Verein bestätigt.
- Festlegungen RR-1 bis RR-6 zur Löschung der Buchhaltungsunterlagen zur Bestätigung (OE-51).

## [0.9.2] – 2027-01-01

### Neu
- **Benachrichtigungen per E-Mail** (TA-M08, TA-K04, NB-1, NB-2): In den Benutzereinstellungen wählt jede Person je Benachrichtigungsart „auch per E-Mail“; zu Beginn ist keine Art gewählt. Angeboten werden die Arten, die sie mit ihren Rechten erhält. Die E-Mail enthält nur den Hinweistext und einen Link, keine Namen von Mitgliedern, keine Beträge und keine Bankdaten.
- **Drei neue Hinweise in der Glocke:** „Mahnvorschläge liegen vor“ (höchstens einmal täglich), „Löschliste: fällige Einträge“ (höchstens einmal im Monat) und „Entwurf wartet auf Ihre Freigabe“ (bei eingeschaltetem Vier-Augen-Prinzip für Rechnungs- und Mahnungsentwürfe, nicht an die Person, die den Entwurf angelegt hat).
- **Mitgliederliste als PDF** (V-M-01, NB-3): „Liste als PDF“ und „Auswahl als PDF“ mit den eingestellten Spalten, Filter und Sortierung, A4 quer, mit Logo, Filterbeschreibung, Stand und Seitenzahlen; höchstens 5.000 Einträge.
- **Hilfe zur Seite** (TA-H07, NB-4): Das „?“ neben dem Seitentitel öffnet den passenden Abschnitt des Benutzer- bzw. Administrationshandbuchs in einem neuen Tab.

### Hinweise zum Update
- **Kein neues Recht**, bestehende Rollen bleiben unverändert. Die Benachrichtigungen per E-Mail sind für alle Konten ausgeschaltet; jede Person schaltet sie selbst ein.
- Die Migration 0035 ergänzt eine leere Spalte an den Benutzerkonten; bestehende Daten bleiben unverändert.
- Der Link in den E-Mails braucht die Adresse der Anwendung unter sys → Einstellungen; fehlt sie, steht ein Hinweis auf die Seite „Benachrichtigungen“ in der E-Mail.

### Geändert
- Mitgliederbereich im Portal (Self-Service V-P-05) als Konzept für Version 1.1 vorgemerkt: PWA statt Store-App, ohne Chat und Push-Nachrichten; Entscheidungsfragen MB-1 bis MB-8 offen (OE-48, `KONZEPT_VERSION_1.1.md`).

## [0.9.1] – 2027-01-01

### Neu
- **Kontoabruf über FinTS, nur lesend** (V-F-02, ADR 0001, FT-1 bis FT-8) unter Finanzen → Bankzugänge: Bankzugang der Art „Onlinebanking (FinTS)“ mit Bank aus sys → Bankanbindung; Synchronisieren holt Konten, TAN-Verfahren und **TAN-Medien** (bei nur einem automatisch gewählt); **Umsätze abrufen** im Format CAMT, sonst MT940, **ohne Vormerkposten**, immer als Kontoauszug im Probelauf. Freigabe per TAN, **photoTAN-Grafik** oder Bestätigung in der App. Keine Zahlungen, keine Überweisungen, keine Lastschriften.
- **Kontostand laut Bank** (FT-4): mit jedem Umsatzabruf am Vereinskonto gespeichert und unter Konten und Kassen sowie in der Kachel „Kontostände“ angezeigt, mit Hinweis „Abweichung“, wenn der Stand in VAMIREO.verein an diesem Tag anders ist.
- **sys → Bankanbindung** (FT-1, FT-2, FT-6): Produkt-ID (nur gekürzt angezeigt) und Banken mit Bankleitzahl und FinTS-Adresse; Adressen nur von Servern der **Positivliste** `VEREIN_FINTS_ALLOWED_HOSTS`. Feld „Abnahme AT-05 bestanden am“; bis dahin zeigen die Bankzugänge den Hinweis „Mit dieser Bank noch nicht abgenommen“.
- **Rückmeldungen der Bank** (FT-7) mit Code und gekürztem Text am Vorgang, nie Nachrichteninhalte, PIN, TAN oder Kontodaten.

### Hinweise zum Update
- **Kein neues Recht.** sys → Bankanbindung mit `system.settings.manage` (ansehen mit `system.settings.read`); Bankzugänge wie bisher mit `finance.banking.use`, Umsatzabruf zusätzlich mit `finance.statements.import`. Bestehende Rollen bleiben unverändert.
- **FinTS bleibt ausgeschaltet**, bis in `.env` `VEREIN_BANKING_FINTS=true` und die Positivliste `VEREIN_FINTS_ALLOWED_HOSTS` gesetzt sind und unter sys → Bankanbindung Produkt-ID und eine Bank eingetragen sind (ADMINISTRATION.md 9). Die Bankdaten (OE-04) und die Produkt-ID liegen noch nicht vor.
- **Mit keiner echten Bank getestet:** Getestet wurde nur gegen eine nachgebildete Bank. Den ersten Abruf mit einem echten Vereinskonto (Abnahme AT-05) nur nach ausdrücklicher Freigabe durchführen.
- Datenbank: Migration 0034 (Tabelle `fints_banks`, leere Spalten an Bankzugängen, Vorgängen und Vereinskonten). Keine Änderung bestehender Daten.

### Geändert
- Neue Bibliothek **python-fints** 5.0.1 (LGPL-3.0-or-later) mit ihren Abhängigkeiten (ARCHITEKTUR.md). Ausnahme in der Schwachstellenprüfung für bleach (GHSA-g75f-g53v-794x), weil die betroffene Funktion nicht genutzt wird (OE-46).
- Festlegungen LL-1 bis LL-8 zum FinTS-Abruf zur Bestätigung vorgelegt (OE-47); Entscheidungen FT-1 bis FT-8 (OE-45).

## [0.9.0] – 2026-12-30

### Neu
- **Datenübernahme** (V-I-06, AT-15, M-1 bis M-8) unter Finanzen → Datenübernahme: eigener **Stichtag der Übernahme** (erster Tag eines Geschäftsjahres) mit Hinweis, wenn der Abrechnungsbeginn fehlt oder abweicht; **Abstimmungsprotokolle** mit den Werten der Anwendung zum Stichtag (Kontakte, Mitglieder aktiv und ausgetreten, je Beitrag Anzahl und Jahressumme, Bankverbindungen, gültige Mandate, Bestand je Vereinskonto und Kasse) neben den eingetragenen **Werten aus WISO**, dazu freie Zeilen. Anzahlen müssen genau, Beträge auf den Cent stimmen; jede Abweichung und jeder fehlende Wert braucht eine Begründung.
- **Vorlegen, zwei Bestätigungen, PDF:** Beim Vorlegen werden die Werte festgehalten; zwei verschiedene Personen bestätigen (die vorlegende darf eine davon sein), danach ist das Protokoll unveränderlich, auch in der Datenbank, und als PDF abrufbar. Zurückweisen mit Grund macht es wieder zum Entwurf; Entwürfe lassen sich löschen, bestätigte nicht. Hinweise in der Glocke, jeder Schritt im Audit-Protokoll.
- **Ablauf des Umstiegs** in `MIGRATION.md` §4: Testmigration, Abnahme, Stichtag am nächsten Geschäftsjahresbeginn, drei Monate Monatsvergleich außerhalb der Anwendung, Ablösung von WISO.
- **Restore-Test AT-14** (`scripts/check-restore.sh`) in der CI: Sicherung nach Kontoauszug-Import und Beitragslauf, nachgestellter Datenverlust, Wiederherstellung, Prüfsummen und Dublettenprüfung. Nur für Test- und Übungsinstallationen.

### Hinweise zum Update
- Neues Recht **`migration.reconcile`** (Datenübernahme). Bei Neuinstallation in der Rolle „Finanzen“; **bestehende Rollen erhalten es beim Update nicht** – bitte unter sys → Rollen ergänzen oder eine eigene Rolle für mindestens zwei Personen anlegen.

### Geändert
- Festlegungen KK-1 bis KK-8 zu Budgets, Plan-Ist und Export für die Steuerberatung vom Verein wie umgesetzt bestätigt (OE-42).
- Phase 0.9 vorbereitet: Konzept und Entscheidungen Q-A bis Q-H zu Testmigration, Parallelbetrieb, FinTS-Abruf, Benachrichtigungen, Schulung und Restpunkten bis 1.0 (OE-43); Entscheidungen M-1 bis M-8 zur Datenübernahme (OE-44).

## [0.7.6] – 2026-12-29

### Neu
- **Budgets** (V-A-03, BU-1 bis BU-5) unter Finanzen → Budgets: Planbetrag je Geschäftsjahr für Einnahmen oder Ausgaben, für eine Kosten-/Erlösart, eine Verwendung oder ein Projekt, auch kombiniert. **Plan-Ist** mit Ist aus den zugeordneten Teilpositionen, festgeschriebenem Anteil, Rest, Prozent und Summe je Kategorie; beim Förderprojekt zusätzlich das Förderbudget über die Laufzeit. **Warnung** bei Ausgaben ab der Warnschwelle (Voreinstellung 90 %, einstellbar) und über Plan – nie eine Sperre. **Vorjahr übernehmen**. Download als PDF, CSV und Excel.
- **Hinweis beim Zuordnen** unter Finanzen → Buchungen, wenn eine Ausgabe ein Budget an die Warnschwelle bringt oder überschreitet; Kachel **„Budgets“** in der Übersicht.
- **Export für die Steuerberatung** (BU-6, BU-7) unter Finanzen → Steuerberatung: **Kontonummern** je Kosten-/Erlösart und je Vereinskonto bzw. Kasse (Gegenkonto), ohne vorgegebenen Kontenrahmen. Export der festgeschriebenen Teilpositionen eines frei wählbaren Zeitraums als CSV oder Excel, Umbuchungen als Geldtransit, Kennzeichen „vorläufig“ mit Anzahl nicht festgeschriebener Umsätze, Hinweis auf fehlende Kontonummern. Kein DATEV-Format.

### Geändert
- Rechte: **keine neuen Rechte** (BU-8). Budgets, Warnschwelle und Kontonummern pflegt, wer `accounting.master_data` hat; Downloads brauchen `accounting.export` (auch die Rolle „Kassenprüfung“). Bestehende Rollen bleiben beim Update unverändert.
- Datenbank: Migration 0032 (Tabelle `budgets`, leere Kontonummern an Kosten-/Erlösarten und Vereinskonten). Keine Änderung bestehender Daten.
- Festlegungen KK-1 bis KK-8 zur Bestätigung vorgelegt (OE-42).
- Festlegungen JJ-1 bis JJ-10 zu Gruppen, Haushalten, gesetzlicher Vertretung, Ehrungen und Jubiläen vom Verein wie umgesetzt bestätigt (OE-41).

## [0.7.5] – 2026-12-29

### Neu
- **Gruppen und Abteilungen** (V-M-04, I-1) unter Mitglieder → Gruppen: Bezeichnung, Art, übergeordnete Gruppe (z. B. Abteilung Sport › Schwimmen), Leitung als Hinweis. Reiter **Gruppen** in der Mitgliedsmaske mit Zeitraum und Verlauf; Filter **„Gruppe (heute, mit Untergruppen)“** in Mitgliederliste, Verteilern, Rundschreiben und Listen.
- Reiter **Familie & Vertretung**: **Haushalt** mit Rollen (Elternteil, Partner/in, Kind, sonstige), ausdrücklich angelegt, nie aus Namen oder Anschrift erraten (I-2); Beiträge bleiben je Person (I-3). **Gesetzliche Vertretung** (I-4): bis zu zwei, als vorhandener Kontakt oder frei erfasst, mit „Zustimmung zur Mitgliedschaft erteilt am“; Hinweis in der Mitgliedsmaske und Filter **„Minderjährig ohne gesetzliche Vertretung“**. Angenommene Aufnahmeanträge aus dem Portal übernehmen die Vertretung aus dem Antrag.
- Rundschreiben: **ein Brief je Haushalt** auf Wunsch; E-Mails gehen weiter an jede Person.
- **Ehrungen** (I-5) unter Mitglieder → Ehrungen: Ehrungsarten mit „ab Jahren Mitgliedschaft“; Reiter **Ehrungen** in der Mitgliedsmaske mit Datum, Bemerkung und Verlauf; **anrechenbares Eintrittsdatum** (I-7). **Jubiläumsjahre** einstellbar, Voreinstellung 10, 25, 40, 50, 60 (I-6). Filter **„Ehrung erhalten“**.
- Listen: **Haushalte**, **Ehrungen** und **Jubiläumsliste** mit verliehenen und möglichen Ehrungen (je PDF, CSV, Excel).

### Geändert
- Anonymisierung: Es entfallen auch Haushaltszugehörigkeit, eigene gesetzliche Vertretungen und Zustimmungsdatum; Gruppen und Ehrungen bleiben wie die Funktionen. Die Auskunft nach Art. 15 DSGVO nennt Gruppen, Haushalt, Vertretungen und Ehrungen.
- Rechte: **keine neuen Rechte** (I-8). Stammdaten mit `members.functions`, Zuordnung mit `members.write`, Listen mit `members.export`. Bestehende Rollen bleiben beim Update unverändert.
- Datenbank: Migration 0031 (Gruppen, Zugehörigkeiten, Haushalte, gesetzliche Vertretungen, Ehrungsarten, Ehrungen; anrechenbares Eintrittsdatum und Zustimmungsdatum am Kontakt; Option „ein Brief je Haushalt“ am Rundschreiben). Keine Änderung bestehender Daten.
- Festlegungen JJ-1 bis JJ-10 zur Bestätigung vorgelegt (OE-41).
- Festlegungen HH-1 bis HH-10 zu Rundschreiben und Listen vom Verein wie umgesetzt bestätigt (OE-40). Vorgemerkt für eine spätere Version: Abmeldelink für Newsletter über das Mitgliederportal.

### Behoben
- Historie am Kontakt: Änderungen an Weg für Rundschreiben, Einwilligung und erhaltene Rundschreiben (0.7.4) zeigten statt einer Bezeichnung den internen Feldnamen.

## [0.7.4] – 2026-12-29

### Neu
- **Listen** in der Mitgliederliste (V-M-05, G-7): Adressliste, Geburtstagsliste mit runden Geburtstagen, Unterschriftenliste für die Mitgliederversammlung (je PDF, CSV und Excel) und Adressetiketten auf DIN-A4-Bögen (PDF), jeweils aus dem aktuellen Filter. Recht `members.export`.
- **Rundschreiben** unter Mitglieder → Rundschreiben (G-1 bis G-6, G-8): Vereinsmitteilung an Mitglieder oder Newsletter an Kontakte mit Einwilligung; Platzhalter mit Briefanrede und Beitragsdaten, bis zu 5 PDF-Anhänge mit Virenprüfung, Vorschau mit Anzahl je Weg und Gründen für nicht Erreichte, Testmail an sich selbst, Versand nach Bestätigung der Empfängerzahl mit Nummer `RS-Jahr-0001`. Per E-Mail an alle mit Adresse, sonst als **Serienbrief** (PDF auf dem Briefpapier, Anhänge hinter jedem Brief); Zustellstand je Empfänger.
- **Verteiler:** Filter der Mitgliederliste unter einem Namen speichern, bei jedem Rundschreiben neu ausgewertet.
- Reiter **Kommunikation** am Kontakt: Weg für Rundschreiben („E-Mail, sonst Brief“, „immer per Brief“, „keine Rundschreiben“), Einwilligung in Newsletter mit Datum, Herkunft und Widerruf, erhaltene Rundschreiben. Jedes Rundschreiben erscheint in der Historie des Kontakts.

### Geändert
- Löschliste: Rundschreiben werden drei Jahre nach Ende des Versandjahres fällig; die Anonymisierung eines Kontakts leert seine Empfängerangaben und seine Einwilligung. Die Auskunft nach Art. 15 DSGVO nennt Weg, Einwilligung und erhaltene Rundschreiben.
- Rechte: neu `members.communicate`, bei Neuinstallation in der Rolle „Mitgliederverwaltung“. **Bestehende Rollen erhalten beim Update keine neuen Rechte**; die Administration ergänzt es bei Bedarf.
- Datenbank: Migration 0030 (Rundschreiben, Anhänge, Empfänger, Verteiler; Kommunikationsfelder am Kontakt mit Voreinstellung „E-Mail, sonst Brief“; gemeinsame Anhänge im E-Mail-Versand). Keine Änderung bestehender Daten.
- Festlegungen HH-1 bis HH-10 zur Bestätigung vorgelegt (OE-40).
- Festlegungen FF-1 bis FF-10 zu den Zuwendungsbestätigungen vom Verein wie umgesetzt bestätigt (OE-39). Offen bleibt die Prüfung des Wortlauts durch die Steuerberatung vor dem Produktivbetrieb.

## [0.7.3] – 2026-12-29

### Neu
- **Zuwendungsbestätigungen** (V-S-01, Entscheidungen E-1 bis E-8) unter Beiträge → Zuwendungsbestätigungen: Zuwendungen aus bezahlten Rechnungen über Spenden aus dem Beitrags-Pool, auf Wunsch auch Mitgliedsbeiträge (Einstellung, Voreinstellung aus); **Spende von Hand** aus einem Zahlungseingang oder einer Kasseneinnahme. Tag der Zuwendung ist der Buchungstag.
- **Einzel- und Sammelbestätigung** nach amtlichem Muster über Geldzuwendungen, Betrag in Ziffern und Worten, Sammelbestätigung je Zuwendendem und abgeschlossenem Kalenderjahr mit Anlage. Entwurf mit Vorschau, Freigabe mit Nummer (neuer Nummernkreis **ZB**) und archiviertem PDF, Storno mit Grund. Jede Zuwendung wird nur einmal bestätigt.
- Versand: mit Unterschrift (Voreinstellung) über die eigene Druckliste; maschinell erstellt (nur nach Anzeige beim Finanzamt) per E-Mail mit der neuen Vorlage `zuwendungsbestaetigung_versand`.
- sys → Organisation: **Art des Bescheids**, Veranlagungszeitraum und steuerbegünstigte Zwecke. Ohne vollständige Angaben oder bei zu altem Bescheid (5 bzw. 3 Jahre) lässt sich keine Bestätigung freigeben.

### Geändert
- Bestätigte Zahlungszuordnungen lassen sich nicht mehr lösen, bestätigte Spenden und ihre Umsätze nicht stornieren; eine Rücklastschrift löst die Zuordnung weiterhin und erzeugt einen Hinweis an der Bestätigung.
- Erfasste Spenden verbrauchen den Zahlungseingang wie eine Zuordnung (Zuordnung, Übersicht).
- Rechte: neu `donations.manage` und `donations.confirm`, bei Neuinstallation in der Rolle „Finanzen“. **Bestehende Rollen erhalten beim Update keine neuen Rechte**; die Administration vergibt sie bei Bedarf.
- Datenbank: Migration 0029 (Spenden, Zuwendungsbestätigungen mit Einträgen und Versand; Schutz freigegebener Bestätigungen; Nummernkreis ZB). Keine Änderung bestehender Daten.
- Festlegungen FF-1 bis FF-10 zur Bestätigung vorgelegt (OE-39); der Wortlaut ist vor dem Produktivbetrieb mit der Steuerberatung zu prüfen.
- Festlegungen DB-1 bis DB-8 zur Übersicht vom Verein wie umgesetzt bestätigt (OE-38).

### Behoben
- Mahnungen → Einstellungen: Die Meldung „Gespeichert.“ verschwand gleich wieder, weil das Formular nach dem Speichern neu geladen wurde (fiel im Browsertest der CI auf).

## [0.7.2] – 2026-12-29

### Neu
- **Übersicht** auf der Startseite (V-UI-03): Kacheln mit aktiven Mitgliedern, anstehenden Ein- und Austritten (30 Tage), offenen und überfälligen Forderungen, Zahlungseingängen ohne Rechnung, geplanten Lastschriften, Kontoständen mit Aktualisierungsdatum, Einnahmen und Ausgaben im Geschäftsjahr, Umsätzen ohne Zuordnung, fehlenden Belegen und offenen Anträgen. Jede Kennzahl führt zur gefilterten Liste; Kennzahlen mit Handlungsbedarf sind hervorgehoben.
- Mitgliederliste: Filter **Austritt ab/bis**.

### Geändert
- Offene Posten und Buchungen übernehmen den Filter aus der Adresse (Sprung aus der Übersicht).
- Rechte: keine neuen Rechte. Jede Kachel erscheint nur mit dem Recht der Zielliste; die Administration ohne fachliche Rechte sieht keine Kennzahlen. **Bestehende Rollen erhalten beim Update keine neuen Rechte.**
- Keine Datenbankänderung.
- Festlegungen DB-1 bis DB-8 zur Bestätigung vorgelegt (OE-38).
- Festlegungen DD-1 bis DD-8 zum Mahnwesen vom Verein wie umgesetzt bestätigt (OE-37).

## [0.7.1] – 2026-12-29

### Neu
- **Mahnwesen** unter Beiträge → Mahnungen (V-B-07, Entscheidungen C-1 bis C-8): Zahlungserinnerung, 1. und 2. Mahnung für überfällige Rechnungen – ein Schreiben je Zahler mit allen mahnfähigen Rechnungen. Vorschlagsliste mit Gründen, warum eine Rechnung (noch) nicht gemahnt wird; Entwurf mit Vorschau, Freigabe (Vier-Augen-Schalter wie bei Rechnungen), eigener Nummernkreis `MA`, PDF auf dem Briefpapier mit GiroCode; Versand per E-Mail mit PDF, sonst eigene Druckliste. Nie gemahnt werden gestundete Rechnungen, Lastschriften ohne Rückbuchung, Rechnungen in einem offenen Lastschriftstapel und Rechnungen mit möglichem Zahlungseingang; bei veralteten Kontoumsätzen nur nach Bestätigung.
- **Einstellungen des Mahnwesens:** Wartezeit je Stufe, Zahlungsfrist, Mindestbetrag, Mahngebühr je Stufe (Voreinstellung keine; mit Gebühr entsteht ein Rechnungsentwurf über einen Erlös), Betreff und Text je Stufe mit Platzhaltern und Vorschau. Ändern mit `billing.settings`.
- **Stundung** unter Finanzen → Offene Posten: Rechnung bis zu einem Datum mit Grund stunden, Stundung ändern oder aufheben; die offenen Posten zeigen Mahnstufe und Stundung.
- Neue E-Mail-Vorlage „Zahlungserinnerung und Mahnung per E-Mail“ (`mahnung_versand`).

### Geändert
- Rechte: keine neuen Rechte. Das Mahnwesen nutzt `billing.prepare`, `billing.approve`, `invoices.send` und `billing.settings`, die Stundung `receivables.manage`. **Bestehende Rollen erhalten beim Update keine neuen Rechte.**
- Datenbank: Migration 0028 (Mahnschreiben, Stundungen, Nummernkreis `dunning`), nur Ergänzungen.
- Festlegungen DD-1 bis DD-8 zur Bestätigung vorgelegt (OE-37).
- Festlegungen AA-1 bis AA-8 zu den Auswertungen vom Verein wie umgesetzt bestätigt (OE-36).

## [0.7.0] – 2026-12-28

### Neu
- **Mitgliederstatistik** unter Mitglieder → Statistik: aktive Mitglieder am Stichtag, Eintritte und Austritte, Aufteilung nach Personenart, Beitrag, Funktion und Altersgruppe, Verlauf je Monat; auf Wunsch mit Vorjahresvergleich. Download als PDF, CSV und Excel mit dem Recht `members.export`.
- **Beitrags-Soll/Ist** unter Finanzen: Soll, bezahlt, erlassen, ausgebucht und offen der festgeschriebenen Beitragsrechnungen je Beitrag und Monat, auf Wunsch mit Vorjahr. Download mit `accounting.export`.
- **Excel-Export (XLSX)** für alle Auswertungen der Buchhaltung (außer Kassenbericht) und die Belegliste der Förderprojekte – mit denselben Zeilen und Summen wie die CSV-Datei.

### Geändert
- PDF-Auswertungen zeigen das Vereinslogo, wenn eines hochgeladen ist (Z-4).
- Festlegungen AA-1 bis AA-8 zur Bestätigung vorgelegt (OE-36).
- Phase 0.7 vorbereitet: Konzept und Entscheidungsvorlage; Prioritäten vom Verein entschieden (OE-11, Z-1 bis Z-4). Weitere WISO-Formate entfallen (freigegebene Abweichung von V-I-05).
- Festlegungen Y-1 bis Y-7 zum zweiten Faktor je Konto vom Verein wie umgesetzt bestätigt (OE-35).

## [0.6.4] – 2026-12-28

### Neu
- **Zwei-Faktor-Anmeldung je Konto verlangen (OE-34):** sys → Benutzer → „Zwei-Faktor verlangen“. Das Konto muss den zweiten Faktor bei der nächsten Anmeldung einrichten (auch bei Windows-Anmeldung) und kann ihn nicht selbst abschalten. Laufende Anmeldungen ohne zweiten Faktor enden sofort. Die Benutzerliste zeigt den Stand in der neuen Spalte Zwei-Faktor.

### Geändert
- Festlegungen X-1 bis X-7 zur Abnahme des Mitgliederportals vom Verein wie umgesetzt bestätigt (OE-33).
- Entscheidung OE-34: Der zweite Faktor bei der Anmeldung ist je Konto einstellbar.
- Mein Konto: Ist der zweite Faktor vorgeschrieben, erscheint statt „Deaktivieren“ ein Hinweis.
- Festlegungen Y-1 bis Y-7 zum zweiten Faktor je Konto zur Bestätigung (OE-35).

### Hinweise zum Update
- Migration 0027 ergänzt eine Spalte; bestehende Konten bleiben unverändert (zweiter Faktor wie bisher nur für Konten mit Administrationsrechten Pflicht). Keine neuen Rechte.
- Empfehlung vor dem Einschalten des Portals: für alle Konten mit Zugriff auf Mitglieder-, Bank- oder Buchhaltungsdaten „Zwei-Faktor verlangen“.

## [0.6.3] – 2026-12-28

### Neu
- **Abnahme des Mitgliederportals (AT-12):** automatischer Abnahmetest – ein Antrag wird erst durch die Annahme zum Mitglied, eine Beitragsänderung für die Zukunft lässt Rechnungen und Tarif der Vergangenheit unverändert, der Zugriff auf fremde Mitglieder wird verweigert.
- **Sicherheitsprüfung:** `scripts/check-security.sh` prüft Sicherheits-Header, Schnittstellen ohne Anmeldung, versteckte Pfade, Größen- und Anfragegrenzen; die CI führt es bei jeder Version zusammen mit einem automatischen Schwachstellenscan (OWASP ZAP) von Portal und Anwendung aus.
- **sys → Mitgliederportal:** zeigt, welche Besucheradresse die Anwendung erkennt, mit Hinweis, wenn hinter dem Reverse-Proxy alle Besucher dieselbe interne Adresse hätten (`VEREIN_TRUSTED_PROXIES`).
- **Betriebsanleitung:** Portal hinter dem Reverse-Proxy mit TLS und Checkliste vor dem Einschalten (Administrationshandbuch §14b, Installation §3.5).

### Geändert
- Festlegungen V-1 bis V-12 zur Beitragsänderung und Löschliste für Anträge vom Verein wie umgesetzt bestätigt, einschließlich Beitragsänderung ohne Nachweis-Upload (OE-32).
- Portal: Eingaben mit Steuerzeichen (z. B. unsichtbare Zeichen in Namen oder Anschrift) werden mit Hinweis am Feld abgelehnt; sie hätten sonst E-Mails, PDF und SEPA-Dateien stören können.
- Sicherheits-Header für alle Seiten aus einer gemeinsamen Datei; auf `/app/` und `/portal/` fehlten bisher Permissions-Policy und Cross-Origin-Opener-Policy. Neu: Cross-Origin-Resource-Policy.
- sys → Mitgliederportal: veralteten Einleitungstext ersetzt (Anträge sind seit 0.6.1 enthalten).
- Festlegungen X-1 bis X-7 zur Abnahme zur Bestätigung (OE-33); Entscheidung zum zweiten Faktor für fachliche Konten offen (OE-34).

### Hinweise zum Update
- Keine neuen Rechte. Das Portal bleibt ausgeschaltet.
- Bitte nach dem Update sys → Vereinseinstellungen → Mitgliederportal aus dem Internet öffnen: Zeigt die Seite eine interne Adresse, `VEREIN_TRUSTED_PROXIES` nach `INSTALLATION.md` §3.5 anpassen.

## [0.6.2] – 2026-12-28

### Neu
- **Beitragsänderung im Mitgliederportal (V-P-03):** Mitglieder fordern mit Mitgliedsnummer und hinterlegter E-Mail-Adresse einen Link an (30 Minuten gültig, nur an die hinterlegte Adresse; das Portal antwortet immer gleich) und beantragen darüber einen anderen Beitrag oder zusätzlichen Betrag, frühestens zum Beginn des nächsten Abrechnungszeitraums.
- **Mitglieder → Beitragsänderungen:** Prüfen, Rückfrage, Genehmigen als „Ändern ab“ (bisherige Beitragszuordnung endet am Vortag, Termin anpassbar), Ablehnen; E-Mails an das Mitglied und Hinweis an das Sammelpostfach. Recht wie für Aufnahmeanträge (`portal.applications`).
- **Löschliste:** abgelehnte und zurückgezogene Aufnahmeanträge und Anträge auf Beitragsänderung 6 Monate nach der Entscheidung, mit Vier-Augen-Freigabe (W-13). Bei der Anonymisierung einer Person werden ihre Anträge aus dem Portal mit gelöscht.
- **Auskunft (PDF):** enthält die Anträge der Person aus dem Mitgliederportal.

### Geändert
- Festlegungen U-1 bis U-12 zum Aufnahmeantrag vom Verein wie umgesetzt bestätigt, einschließlich Annahme als neuer Kontakt und Benachrichtigung ohne persönliche E-Mail-Einstellung (OE-31).
- Festlegungen V-1 bis V-12 zur Beitragsänderung und Löschliste für Anträge zur Bestätigung (OE-32).

### Behoben
- Portal: Wird ein Link aus einer E-Mail (Bestätigung, Rückfrage, Beitragsänderung) in einem Tab geöffnet, der das Portal schon zeigt, übernimmt die Seite jetzt den neuen Link (bisher blieb die alte Ansicht stehen).

### Hinweise zum Update
- Kein neues Recht: Wer `portal.applications` hat, sieht den neuen Menüpunkt Mitglieder → Beitragsänderungen. Das Portal bleibt ausgeschaltet; es wird erst nach Abnahme (0.6.3) und Freigabe eingeschaltet.

## [0.6.1] – 2026-12-27

### Neu
- **Aufnahmeantrag im Mitgliederportal (V-P-02):** Formular unter `/portal/` mit Person oder Organisation, Anschrift, Beitrag aus dem Pool mit freiwilligem zusätzlichem Betrag, Zahlung per Überweisung oder Lastschrift (nur IBAN, Mandat auf Papier), gewünschtem Eintritt, gesetzlicher Vertretung bei Minderjährigen, Nachweis für ermäßigte Beiträge (PDF/JPEG/PNG bis 10 MB, Virenprüfung) und Kenntnisnahme der gültigen Rechtstexte. Der Antrag geht erst nach Klick auf den Bestätigungslink in der E-Mail ein (24 Stunden gültig); unbestätigte Anträge werden nach 7 Tagen gelöscht.
- Mitglieder → **Aufnahmeanträge**: Liste der offenen Anträge, Details mit gekürzter IBAN, Nachweis, bestätigten Fassungen, Verlauf und Dublettenhinweisen; Prüfung beginnen, Rückfrage per E-Mail mit Antwortlink, Annahme (legt Mitglied mit Nummer, Beitrag ab Eintritt und Bankverbindung an, kein Mandat), Ablehnung mit Mitteilung, als zurückgezogen kennzeichnen. Benachrichtigung bei neuen Anträgen und E-Mail an das Sammelpostfach nur mit Referenz und Link.
- Beiträge und Spenden: Kennzeichen „Im Portal anbieten“ und „Nachweis im Portal“ je Beitrag.
- Neues fachliches Recht `portal.applications`, bei Neuinstallation in der Rolle „Mitgliederverwaltung“. Sieben neue E-Mail-Vorlagen (`portal_antrag_*`).

### Behoben
- Portal: Die Zeile zur Kenntnisnahme der Rechtstexte war auf schmalen Bildschirmen breiter als die Seite.

### Geändert
- Festlegungen T-1 bis T-8 zum Grundgerüst des Mitgliederportals vom Verein wie umgesetzt bestätigt (OE-30).

### Hinweise
- **Bestehende Rollen erhalten `portal.applications` beim Update nicht**; bei Bedarf unter sys → Rollen ergänzen. Das Portal bleibt ausgeschaltet und wird erst nach Abnahme (0.6.3) und Freigabe des Vereins veröffentlicht.
- Noch nicht enthalten: Löschliste für abgelehnte und zurückgezogene Anträge (W-13, vorgesehen 0.6.2), Verknüpfung eines Antrags mit einem bestehenden Kontakt, Benachrichtigung per E-Mail als Benutzereinstellung. Festlegungen U-1 bis U-12 zur Bestätigung (OE-31).
- Migration 0025: zwei neue Tabellen und zwei Spalten im Pool; bestehende Daten bleiben unverändert, kein Pooleintrag ist im Portal angeboten.

## [0.6.0] – 2026-12-27

### Neu
- **Mitgliederportal, Grundgerüst (0.6.0, OE-07):** öffentliche Seite unter `/portal/` auf der Adresse der Anwendung (W-1) mit Begrüßung, Satzung, Beitragsordnung und Datenschutzhinweisen als PDF und Impressum aus sys → Organisation. Das Portal ist nach Installation und Update **ausgeschaltet** und noch nicht veröffentlicht; Anträge folgen mit 0.6.1 und 0.6.2.
- sys → Vereinseinstellungen → **Mitgliederportal**: Schalter mit Liste der fehlenden Voraussetzungen, Begrüßung, Ergänzung zum Impressum, Sammelpostfach, Grenzwerte gegen Missbrauch, Rechtstexte in Fassungen (hochladen mit Virenprüfung, gültig ab, zurückziehen nur vor Gültigkeit).
- Neue Sys-Rechte `system.portal.read` und `system.portal.manage`; die bestehende Rolle „Systemadministration“ erhält beide.
- Bausteine für die Anträge, getestet, im Portal noch nicht sichtbar: Formular-Token mit Mindestausfüllzeit, verstecktes Feld, Anfragebegrenzung je IP und E-Mail-Adresse, E-Mail-Bestätigung mit Einmal-Token; gespeichert werden nur HMAC- bzw. Hash-Werte, nächtlich aufgeräumt. Kein CAPTCHA oder anderer externer Dienst.
- Eigene Abschnitte und eine engere Anfragegrenze für das Portal im mitgelieferten Proxy.

### Behoben
- sys → E-Mail-Versand und Windows-Anmeldung zeigten nach dem Speichern keine Bestätigung „Gespeichert.“ an, weil das Formular mit der neuen Version neu aufgebaut wurde.

### Geändert
- Festlegungen Q-1 bis Q-10 zur Löschliste und Auskunft vom Verein wie umgesetzt bestätigt (OE-29).

### Hinweise
- Phase 0.6 (Mitgliederportal): Konzept und Entscheidungsvorlage, Fragen W-1 bis W-16 entschieden (OE-07), Detaildefinition am 27.12.2026 vom Verein freigegeben (V-P-04). Das Portal ist nach dem Update **ausgeschaltet** und wird erst nach Abnahme (0.6.3) und Freigabe des Vereins eingeschaltet.
- Abweichung vom Pflichtenheft mit Freigabe des Vereins (W-1): Portal auf derselben Adresse, interne Anwendung einschließlich sys weiter aus dem Internet erreichbar (V-P-01).
- Fachliche Rechte kommen mit 0.6.0 nicht hinzu. Festlegungen T-1 bis T-8 zur Bestätigung (OE-30).
- Migration 0024: drei neue Tabellen, bestehende Daten bleiben unverändert.

## [0.5.5] – 2026-12-26

### Hinzugefügt
- **Löschliste** unter Mitglieder → Löschliste nach dem Löschkonzept des Vereins (OE-15): ausgetretene Mitglieder und Kontakte ohne Mitgliedschaft 3 Jahre nach Ende des Jahres von Austritt bzw. letztem Vorgang, Bankverbindungen und SEPA-Mandate 14 Monate nach dem letzten Einzug bzw. dem Ende der Nutzung. Sperrgründe wie offene Posten, Rechnungsentwurf oder laufende Lastschrift werden angezeigt.
- **Vier-Augen-Freigabe:** Eine Person schlägt vor, eine zweite gibt frei; erst dann wird anonymisiert bzw. werden die Bankdaten gelöscht. Fälle und Vorschläge lassen sich mit Grund bis zu 5 Jahre zurückstellen. Verlauf mit vorschlagender und freigebender Person.
- **Anonymisierung:** Name, Anschrift, Geburtsdatum, Kontaktdaten, Notizen, Zusatzfelder, Ansprechpartner, Bankdaten und Importrohwerte werden entfernt; Nummer, Mitgliedszeitraum und Funktionen bleiben. Anonymisierte Einträge sind nicht wiederherstellbar; die Mitgliedsmaske zeigt einen Hinweis.
- **Auskunft nach Art. 15 DSGVO als PDF** in der Mitgliedsmaske („Auskunft (PDF)“), Bankverbindungen nur gekürzt; jeder Abruf steht im Audit-Protokoll.
- Neue Rechte `privacy.deletions` und `privacy.disclosure` in **keiner** Standardrolle; die Administration erhält sie nie.
- Migration 0023: Tabelle `deletion_requests` (Vier-Augen-Prinzip auch in der Datenbank), Kennzeichen für anonymisierte Kontakte, gelöschte Bankverbindungen und geleerte Mandate.

### Geändert
- Gelöschte Bankverbindungen erscheinen als „Bankdaten gelöscht“, lassen sich nicht bearbeiten und nicht mehr für Mandate wählen.
- Festlegungen O-1 bis O-10 zu den Förderprojekten vom Verein wie umgesetzt bestätigt (OE-28).

### Hinweise
- Festlegungen Q-1 bis Q-10 der Umsetzung zur Bestätigung (OE-29, `docs/KONZEPT_PHASE_0.5.md` §3.5).
- Belege, Rechnungen, Kontoauszüge und Lastschriftdateien (8 Jahre) und Jahresabschlüsse (10 Jahre) werden erst mit 0.5.6 gelöscht; fällig wird davon frühestens am 01.01.2035.
- Beim Update erhält keine Rolle die neuen Rechte; die Administration legt dafür eine Rolle an und weist sie zwei Personen zu.

## [0.5.4] – 2026-12-26

### Neu
- **Finanzen → Förderprojekte** (V-D-03): Förderangaben je Förderprojekt (Fördergeber, Aktenzeichen, Budget, Eigenanteil, Stichtag des Verwendungsnachweises, „Aufbewahren bis“) und förderfähige Kosten-/Erlösarten oder Verwendungen als Prüfhilfe. Die Übersicht zeigt alle dem Projekt zugeordneten Teilpositionen mit Projektanteil, Einnahmen, Ausgaben, Restmitteln, Restbudget und fehlenden Nachweisen (Beleg, Kontoauszug); bei der Barkasse gilt das Kassenbuch als Zahlungsnachweis (AT-10).
- **Nachweispaket** (V-D-04): ZIP mit PDF-Übersicht, Belegliste (CSV), den Originalen der Belege und Kontoauszüge, den Projektunterlagen und einem Manifest mit SHA-256-Prüfsumme je Datei; unvollständige Pakete sind als „UNVOLLSTÄNDIG“ gekennzeichnet. PDF-Übersicht und Belegliste auch einzeln.
- **Geschwärzte Kopien** (P-13): zu jedem Beleg ablegbar; das Original bleibt unverändert. Kopien werden nie mit Umsätzen verknüpft und ersetzen das Original im Nachweispaket nur auf Wunsch, gekennzeichnet in Dateiname und Manifest.
- **Projektunterlagen** wie der Förderbescheid lassen sich beim Förderprojekt hochladen oder aus den Belegen ablegen; sie stehen dann nicht mehr im Belegeingang.

### Geändert
- Kein neues Recht: Förderangaben mit „Klassifikation pflegen“ (`accounting.master_data`), Unterlagen und geschwärzte Kopien mit `documents.write`, Downloads mit `accounting.export`. Jeder Download steht im Audit-Protokoll.
- Festlegungen N-1 bis N-8 zu den Auswertungen vom Verein wie umgesetzt bestätigt (OE-27).

### Technik
- Migration 0022: Förderangaben an `projects`, Tabellen `project_eligibilities` und `project_documents`, Verweis geschwärzter Kopien `documents.redacted_of_id` (per Trigger unveränderlich). Bestehende Daten bleiben unverändert.

## [0.5.3] – 2026-12-26

### Neu
- **Finanzen → Auswertungen** (V-A-01): Summen nach Kategorie, Kosten-/Erlösart und Verwendung mit Filtern nach Zeitraum, Konto, Einnahmen/Ausgaben, Klassifikation, Projekt, steuerlichem Bereich, Buchungs- und Belegstatus; aufklappbar bis zur einzelnen Teilposition mit Belegen. Grundlage sind die Teilpositionen: Jeder Betrag zählt genau einmal, nicht zugeordnete Beträge stehen getrennt, Umbuchungen und Stornos zählen nicht mit (AT-11).
- **Jahresübersicht** nach Monat und Kategorie sowie Liste **fehlender Belege** (V-A-02 teilweise).
- **Interne Umsatzübersicht** je Konto für einen Tag, einen Monat oder einen Zeitraum mit Anfangs- und Endsaldo, gekennzeichnet als „kein Bank-Original“; Hinweise bei unbekanntem Anfangssaldo, fehlenden oder lückenhaften Kontoauszügen und abweichenden Salden (V-D-02, AT-09).
- **Kassenbericht** der Barkasse als PDF mit Belegnummern, Bestand und Unterschriftszeilen (V-K-05, P-14).
- **Export für die Kassenprüfung** als CSV und PDF nach Abschluss des Geschäftsjahres (P-12).
- Alle Auswertungen als PDF und CSV (UTF-8, Semikolon, Dezimalkomma); neues Recht `accounting.export` und Standardrolle **„Kassenprüfung“** (nur lesend). Jeder Download steht im Audit-Protokoll.

### Geändert
- Festlegungen M-1 bis M-9 zu den Belegen vom Verein wie umgesetzt bestätigt (OE-26).

### Hinweise zum Update
- Die bestehende Rolle „Buchhaltung“ erhält das neue Recht `accounting.export` nicht automatisch: unter sys → Rollen ergänzen. Die Rolle „Kassenprüfung“ wird angelegt, aber niemandem zugewiesen.
- Keine Datenbankmigration.

## [0.5.2] – 2026-12-25

**Belege** (Phase 0.5.2, V-D-01, V-D-02 teilweise, P-9 bis P-11, P-15). Rechnungen, Quittungen und Kontoauszüge
werden als Datei geprüft, verschlüsselt abgelegt und mit den Umsätzen verknüpft; der Belegstatus zeigt, wo ein Beleg
fehlt. **Nicht produktionsbereit.**

### Neu
- **Finanzen → Belege:** Upload mehrerer Dateien, auch per Ziehen und Ablegen. Erlaubt sind PDF, XML, JPEG, PNG, WebP,
  DOCX und XLSX ohne Makros bis 20 MB; die Dateiart wird am Inhalt erkannt. Jede Datei läuft durch die Virenprüfung
  und wird verschlüsselt in der Dokumentablage gespeichert; sie ist danach unveränderlich.
- **Belegeingang:** nicht verknüpfte Belege, z. B. Eingangsrechnungen bis zur Zahlung (P-15).
- **E-Rechnung lesen (P-11):** XRechnung und ZUGFeRD (UBL, CII, auch im PDF) belegen Nummer, Aussteller, Datum und
  Betrag vor.
- **Verknüpfen:** ein Beleg an einem oder mehreren Umsätzen, optional mit Teilposition; im Buchungsdialog neuen
  Beleg anhängen oder aus dem Belegeingang wählen.
- **Kontoauszug als PDF (P-10):** mit Konto, Auszugsnummer und Zeitraum; verknüpft alle Umsätze des Zeitraums, auch
  später importierte.
- **Belegstatus** in den Buchungen („vorhanden“, „fehlt“, „nicht nötig“) mit Filter; „Beleg nicht nötig“ mit Grund.
- Nie verknüpfte Belege lassen sich mit Grund verwerfen; sonst sind Belege nicht löschbar.
- Neues Recht `documents.write` (in der Rolle „Buchhaltung“), Migration 0021.

### Geändert
- Bestehende Rollen erhalten das neue Recht beim Update nicht automatisch (`ADMINISTRATION.md`).
- Festlegungen M-1 bis M-9 zur Bestätigung (OE-26).
- Löschkonzept entschieden (OE-15, `docs/DATENSCHUTZ.md` §4): Liste „Zur Löschung fällig“ mit Freigabe im
  Vier-Augen-Prinzip statt automatischer Löschung; Fristen für ausgetretene Mitglieder, Kontakte, Rechnungen, Belege,
  Jahresabschlüsse, Mandate und Förderprojekte; Auskunfts-PDF nach Art. 15 DSGVO. Noch nicht umgesetzt.
- Administrationshandbuch: Recht `members.functions` genauer beschrieben (Zuordnen braucht `members.write`).

## [0.5.1] – 2026-12-25

**Vorbelegung, Festschreiben und Periodenabschluss** (Phase 0.5.1, V-K-04, P-4 bis P-7). Zahlungen auf Rechnungen
werden automatisch klassifiziert, vollständig zugeordnete Buchungen erhalten beim Festschreiben eine Belegnummer und
sind danach unveränderlich, Zeiträume lassen sich abschließen. **Nicht produktionsbereit.**

### Neu
- **Vorbelegung aus Rechnungen (P-4):** Finanzen → Klassifikation, Abschnitt „Vorgaben für Rechnungen“, je
  Pooleintrag, zzgl. Betrag und Erlös. Wird ein Zahlungseingang einer Rechnung zugeordnet, entstehen die
  Teilpositionen automatisch (Hinweis „Vorbelegt aus Rechnung“); eine Überzahlung bleibt offen. „Vorbelegung aus
  Rechnungen nachholen“ für nachträglich hinterlegte Vorgaben.
- **Festschreiben (P-5, P-6):** einzeln oder gesammelt; Belegnummer je Konto und Geschäftsjahr, z. B.
  `2027-KASSE-0001`; Status „festgeschrieben“ mit Filter und Belegnummer in der Liste. Buchung und Teilpositionen sind
  danach per Datenbank-Trigger unveränderlich. Vier-Augen-Prinzip einschaltbar, zunächst aus.
- **Korrigieren:** festgeschriebene Buchung mit Grund ersetzen; neue Buchung mit neuer Belegnummer, die bisherige
  bleibt im Verlauf sichtbar.
- **Finanzen → Periodenabschluss (P-7):** Zeitraum prüfen (offene Umsätze, Salden je Konto), Salden bestätigen,
  abschließen; Geschäftsjahr übernehmen für den Jahresabschluss; Wiederöffnen mit Begründung. Im abgeschlossenen
  Zeitraum sind Kassenbuchungen, Stornos, Kontoauszug-Übernahmen, Zuordnungen, Korrekturen und Umbuchungen gesperrt.
- **Kürzel je Konto** für die Belegnummer (Finanzen → Konten und Kassen), aus der Kontoart vorbelegt.
- Neue Rechte `accounting.finalize`, `accounting.close` (in der Rolle „Buchhaltung“), `accounting.reopen` und
  `accounting.settings` (nicht in der Rolle).

### Geändert
- Ein festgeschriebener Umsatz lässt sich nicht mehr stornieren.
- Bestehende Rollen erhalten die neuen Rechte beim Update nicht automatisch (`ADMINISTRATION.md`).
- Festlegungen L-1 bis L-9 vom Verein wie umgesetzt bestätigt (OE-25).

## [0.5.0] – 2026-12-25

**Klassifikation und Buchungen mit Teilpositionen** (Phase 0.5.0, V-K-01 bis V-K-03, `docs/KONZEPT_PHASE_0.5.md`).
Umsätze und Kassenbuchungen lassen sich in beliebig viele Teilpositionen aufteilen und nach Kategorie, Kosten- bzw.
Erlösart und Verwendung zuordnen. Festschreiben mit Belegnummer und Periodenabschluss folgen mit 0.5.1.
**Nicht produktionsbereit.**

### Neu
- **Finanzen → Klassifikation:** Kategorien, Kosten-/Erlösarten und Verwendungen mit Richtung (Einnahme, Ausgabe,
  beides), Sortierung, Gültigkeit und optionalem steuerlichem Bereich als Vorgabe; Projekte, optional als
  Förderprojekt gekennzeichnet. Verwendete Werte nur deaktivierbar; Umbenennungen werden mit dem bisherigen Stand
  protokolliert. Vorschlagsliste für gemeinnützige Vereine einmalig einspielbar (P-1), danach frei änderbar.
- **Finanzen → Buchungen:** Umsätze und Kassenbuchungen mit Status offen, teilweise zugeordnet, vollständig zugeordnet
  oder neutral; Filter nach Zeitraum, Konto, Richtung, Status und Text. Zuordnen in Teilpositionen mit Betrag,
  kaskadierender Auswahl Kategorie → Art → Verwendung, Projekt, steuerlichem Bereich und Kommentar; der offene Rest
  wird angezeigt, die Teilbeträge dürfen den Umsatz nicht übersteigen (AT-07). Ungültige Kombinationen lehnt der
  Server ab (AT-11).
- Umbuchungen zwischen Vereinskonten, stornierte Buchungen und Storno-Buchungen sind neutral und werden nicht
  zugeordnet.
- Neue Rechte `accounting.read`, `accounting.write`, `accounting.master_data` und Standardrolle „Buchhaltung“.

### Geändert
- Ein in Teilpositionen zugeordneter Umsatz lässt sich erst nach Entfernen der Teilpositionen als Umbuchung
  verknüpfen oder stornieren.
- Festlegungen K-31 bis K-37 zum Bankabruf vom Verein bestätigt (OE-24); Fragen P-1 bis P-15 zu Phase 0.5
  entschieden (OE-10).

### Hinweise zum Update
- Die Rolle „Buchhaltung“ wird automatisch angelegt, aber **niemandem zugewiesen**. Die Administration weist sie unter
  sys → Benutzer zu (Begründung erforderlich).
- Die Klassifikation ist zunächst leer. Unter Finanzen → Klassifikation lässt sich die Vorschlagsliste einspielen.
- Datenbankänderung (Migration 0019): nur neue Tabellen; bestehende Daten bleiben unverändert.

## [0.4.4] – 2026-12-23

**Bankabruf als Simulation** (Phase 0.4.4, V-F-04, V-F-08, `docs/KONZEPT_PHASE_0.4.md` §8, ADR 0001). Bankzugänge
je Person, Synchronisieren und Umsatzabruf mit PIN und TAN-Freigabe; das Ergebnis ist ein Kontoauszug im Probelauf.
**Enthalten ist nur ein Simulationsadapter**, der sich mit keiner Bank verbindet und überall als „Simulation“
gekennzeichnet ist; er erscheint nur, wenn die Administration ihn einschaltet. Ein echter Bankabruf (FinTS) folgt nach
OE-04 und Ihrer Freigabe. **Nicht produktionsbereit.**

### Neu
- **Finanzen → Bankzugänge:** eigene Bankzugänge einrichten (Anmeldename verschlüsselt, nur gekürzt angezeigt),
  synchronisieren (Konten und TAN-Verfahren), Konten mit Vereinskonten gleicher IBAN automatisch verknüpfen,
  TAN-Verfahren wählen, Umsätze für einen Zeitraum abrufen. Jeder Abruf erzeugt einen Kontoauszug im Probelauf mit
  Dublettenprüfung und Saldenvergleich; übernommen wird erst nach Ihrer Prüfung.
- **Freigabe:** TAN-Eingabe oder Freigabe in der App, höchstens 5 Minuten; je Zugang ein offener Vorgang; Abbrechen;
  nach Fehler oder Ablauf neu starten, nie automatisch wiederholt. Nach 3 falschen PINs gesperrt, Zurücksetzen mit
  Begründung.
- **PIN und TAN** werden nie gespeichert oder protokolliert; die PIN wird deshalb für die Freigabe erneut abgefragt.
- **Simulationsadapter** (`VEREIN_BANKING_SIMULATION=true`, Vorgabe aus): zwei erfundene Konten mit Beispiel-IBANs,
  reproduzierbar erfundene Umsätze, TAN `123456`, Testfälle für falsche PIN und Verbindungsabbruch. In der CI
  eingeschaltet.
- Kontoauszüge zeigen ihre Herkunft (Datei, Bankabruf, Simulation); simulierte Auszüge tragen einen Warnhinweis.
- Neues Recht `finance.banking.use` (Standardrolle „Finanzen“ bei Neuinstallation); der Abruf braucht zusätzlich
  `finance.statements.import`.
- Festlegungen K-31 bis K-37 zur Bestätigung (OE-24).

### Geändert
- Festlegungen K-1 bis K-30 der Phase 0.4 vom Verein bestätigt (OE-23); Überzahlungen bleiben als nicht
  zugeordneter Rest am Umsatz (K-6).

### Hinweise zum Update
- Die bestehende Rolle „Finanzen“ erhält `finance.banking.use` nicht automatisch; unter sys → Rollen ergänzen.
- Die Simulation bleibt ausgeschaltet. Nur auf einer Test- oder Schulungsinstallation `VEREIN_BANKING_SIMULATION=true`
  in `.env` setzen, nie im Echtbetrieb.
- Migration 0018 legt die Tabellen `bank_connections`, `bank_connection_accounts` und `bank_sync_runs` an; bestehende
  Daten werden nicht verändert.

## [0.4.3] – 2026-12-23

**Zuordnungsvorschläge und Umbuchungen** (Phase 0.4.3, V-F-07, `docs/KONZEPT_PHASE_0.4.md` §7, Entscheidung F-7).
Die Anwendung schlägt vor, welche offene Rechnung zu einem Zahlungseingang gehört; übernommen wird nur, was Sie
bestätigen. Es besteht weiterhin **keine Verbindung zu einer Bank**. **Nicht produktionsbereit.**

### Neu
- **Finanzen → Zuordnung:** Zahlungseingänge mit Vorschlag, Sicherheit (sicher, wahrscheinlich, möglich,
  mehrdeutig) und Gründen. Erkannt werden Rechnungsnummer im Verwendungszweck (auch mit Leerzeichen oder
  Zeilenumbruch), Mitglieds- oder Debitorennummer (`10.081` auch als `10081`), IBAN des Zahlers aus den
  Bankverbindungen und Mandatsreferenz, jeweils mit dem Betrag; Teil-, Über- und Sammelzahlungen. Der Betrag allein
  ergibt nie einen Vorschlag. Übernehmen einzeln oder mehrere nach Bestätigung, nie automatisch (F-7).
- Im Dialog „Zahlung zuordnen“ der offenen Posten stehen vorgeschlagene Umsätze oben und sind gekennzeichnet.
- **Umbuchungen zwischen Vereinskonten:** Vorschläge (gleicher Betrag, höchstens 5 Tage auseinander), Verknüpfen in
  der Zuordnung oder mit „Als Umbuchung“ in der Umsatzliste, auf Wunsch mit Gegenbuchung im Kassenbuch. Umbuchungen
  zählen nicht in den Summen der Einnahmen und Ausgaben, lassen sich keiner Rechnung zuordnen und werden mit Grund
  gelöst statt gelöscht.
- Neues Recht `finance.transfers.manage` (Standardrolle „Finanzen“ bei Neuinstallation).
- Festlegungen K-23 bis K-30 zur Bestätigung (OE-23).

### Geändert
- Linkfarbe im hellen Farbschema leicht abgedunkelt (`#1b66c9`), damit Links auch in hervorgehobenen Tabellenzeilen
  den Mindestkontrast 4,5:1 erreichen (vorher 4,34:1, beim Browser-Test mit axe gefunden).
- Umsatzliste eines Kontos: Tabelle per Tastatur erreichbar; Umbuchungen in eigener Summenzeile.

### Hinweise zum Update
- Die bestehende Rolle „Finanzen“ erhält `finance.transfers.manage` nicht automatisch; unter sys → Rollen ergänzen.
- Migration 0017 legt die Tabelle `account_transfers` an; bestehende Daten werden nicht verändert.

## [0.4.2] – 2026-12-23

**SEPA-Mandate und Lastschrift** (Phase 0.4.2, V-F-06, `docs/KONZEPT_PHASE_0.4.md` §6, Entscheidungen F-1 bis F-6
und F-8). Die Anwendung erzeugt eine Lastschriftdatei, die der Verein selbst im Onlinebanking hochlädt; es besteht
weiterhin **keine Verbindung zu einer Bank**. **Nicht produktionsbereit.**

### Neu
- **SEPA-Lastschriftmandate** im Reiter Bankverbindung der Mitgliedsmaske: von Hand erfassen (F-2), Referenz
  automatisch aus der Mitgliedsnummer, z. B. `10.081-01` (F-1), oder von Hand; wiederkehrend oder einmalig, Datum der
  Unterschrift, Nachweis, Status (gültig, widerrufen, verfallen nach 36 Monaten ohne Einzug, verbraucht), letzte
  Nutzung, Widerruf mit Grund. Nach dem ersten Einzug sind Referenz, Art und Datum fest; ein Kontowechsel wird beim
  nächsten Einzug an die Bank gemeldet.
- **Zahlungsart „SEPA-Lastschrift“**: Festschreiben nur mit gültigem Mandat und Gläubiger-ID; Fälligkeit = Einzugstag,
  mindestens Frist der Vorabinformation (Voreinstellung 5 Tage, F-3), auf Bankarbeitstag verschoben. Das PDF zeigt
  „Zahlung per SEPA-Lastschrift“ mit Einzugstag, Mandatsreferenz und Gläubiger-ID und ist damit die Vorabinformation.
  Neue Platzhalter `{glaeubiger_id}` und `{einzugsdatum}`; `{mandatsreferenz}` ist jetzt belegt.
- **Finanzen → Lastschriften**: Stapel je Einzugstag (F-4) aus versendeten, fälligen Rechnungen mit Prüfung von
  Mandat, Vorabinformation und Bankarbeitstag; Positionen entfernen, Stapel verwerfen, freigeben, **Datei
  pain.008.001.08** (F-6) erzeugen – geprüft gegen das ISO-20022-Schema, mit Prüfsumme unveränderlich und verschlüsselt
  gespeichert – und herunterladen. Kein Verwerfen und kein erneuter Export nach dem Export.
- **Gutschrift zuordnen**: Sammelgutschrift aus dem Kontoauszug oder Einzelgutschriften über die
  Ende-zu-Ende-Referenz (nur eindeutige Treffer, auf Klick, F-7).
- **Rücklastschrift** je Position mit Rückgabegrund: Rechnung wieder offen, keine Gebühr (F-8); die Rückbuchung aus
  dem Kontoauszug wird mit der Gutschrift verrechnet. Erneuter Einzug in einem neuen Stapel möglich.
- **Abrechnungseinstellungen**: Frist der Vorabinformation und Vier-Augen-Prinzip für Lastschriftstapel (zunächst
  aus, F-5).
- Neue Rechte **`finance.debits.prepare`** und **`finance.debits.approve`** (in der Standardrolle „Finanzen“ bei
  Neuinstallation). Festlegungen **K-15 bis K-22** zur Bestätigung (OE-23).

### Geändert
- Eine Bankverbindung mit Mandat lässt sich nicht mehr löschen, nur beenden.
- Eine Rechnung in einem offenen Lastschriftstapel lässt sich nicht stornieren.
- Neue Abhängigkeit `lxml` 6.2.1 (BSD-3) für die Schemaprüfung; Schema pain.008.001.08 aus `sepaxml` 2.7.0 (MIT).
- Migration 0016: Tabellen `sepa_mandates`, `direct_debit_batches`, `direct_debit_items`, `transaction_offsets`;
  Zahlungsweise `direct_debit`; Trigger gegen Ändern exportierter Lastschriftdateien.

### Hinweise zum Update
- Die bestehende Rolle „Finanzen“ erhält die neuen Rechte nicht automatisch: unter sys → Rollen ergänzen.
- Für Mandate und Lastschriften die Gläubiger-ID unter sys → Organisation eintragen.
- Die verkürzte Frist von 5 Tagen gilt nur, wenn sie im Mandatstext oder in der Satzung vereinbart ist.

## [0.4.1] – 2026-12-23

**Kontoauszug-Import** (Phase 0.4.1, V-F-05, `docs/KONZEPT_PHASE_0.4.md` §5). Es besteht weiterhin **keine
Verbindung zu einer Bank**: Die Anwendung liest nur Dateien aus dem Onlinebanking. **Nicht produktionsbereit.**

### Neu
- **Kontoauszug importieren** auf jedem Bankkonto (Finanzen → Konten und Kassen → Buchungen): CAMT.053 (auch
  CAMT.052/054 und ZIP mit mehreren CAMT-Dateien), MT940 und CSV aus dem Onlinebanking. Jede Datei wird auf Viren
  geprüft; höchstens 20 MB und 20.000 Umsätze.
- **Probelauf** vor jeder Buchung: Prüfung je Umsatz (neu, Dublette, vermutliche Dublette, Vormerkung, außerhalb des
  Kontozeitraums, fehlerhaft), Kontostand jetzt und nach der Übernahme, Salden laut Datei mit Prüfung, Fehler bei
  fremder IBAN bzw. Bankleitzahl/Konto, Hinweis bei bereits übernommener Datei. Übernehmen oder Verwerfen.
- **Dublettenprüfung**: gleiche Bankreferenz wird nie doppelt übernommen; Umsätze ohne Bankreferenz mit gleichem Tag
  und Betrag gelten als vermutliche Dublette und lassen sich einzeln „trotzdem übernehmen“.
- **CSV-Spaltenzuordnung** mit Vorschlag aus den Spaltennamen (u. a. Sparkasse „CSV-CAMT“, Volksbanken), Datumsformat,
  Dezimalzeichen, Soll/Haben und Kennzeichen für Vormerkungen; wird je Konto gemerkt.
- Importierte Umsätze zeigen Buchungstext, Gegen-IBAN und die Herkunft „aus Kontoauszug“; die **Originaldatei** bleibt
  gespeichert und herunterladbar. Importierte Zahlungseingänge lassen sich wie bisher Rechnungen zuordnen.
- Neues Recht **`finance.statements.import`** (in der Standardrolle „Finanzen“ bei Neuinstallation).
- Festlegungen **K-9 bis K-14** zur Bestätigung (OE-23).

### Geändert
- Importierte Umsätze lassen sich mit Grund **stornieren** (nur mit `finance.statements.import`, nicht bei
  zugeordneter Zahlung, K-10); Kassenbuchungen weiterhin mit `finance.cash.write`.
- Migration 0015: Tabellen `statement_imports` und `statement_import_rows`, neue Spalten an `account_transactions`
  und `finance_accounts.csv_profile`; keine vorhandenen Daten geändert.
- Neue Abhängigkeit `defusedxml` 0.7.1 (PSF-Lizenz) für das sichere Lesen von XML.

### Hinweis zum Update
- Die bestehende Rolle „Finanzen“ erhält `finance.statements.import` **nicht automatisch**; bitte unter sys → Rollen
  ergänzen (Begründung erforderlich).

## [0.4.0] – 2026-12-22

**Finanzen: Konten, Kassenbuch und offene Posten** (Phase 0.4.0, `docs/KONZEPT_PHASE_0.4.md`). Es besteht **keine
Verbindung zu einer Bank**; Kontoauszug-Import, SEPA-Lastschrift und Bankabruf folgen mit 0.4.1 bis 0.4.4.
**Nicht produktionsbereit.**

### Neu

- **Konten und Kassen** (verein → Finanzen): Bankkonten mit geprüfter IBAN und Kassen, jeweils mit Anfangssaldo und
  Kontostand.
- **Kassenbuch:** Einnahmen und Ausgaben erfassen; Buchungen sind unveränderlich, Korrektur per Storno mit Grund
  (Gegenbuchung). Buchungen von Hand gibt es nur bei Kassen.
- **Offene Posten:** alle festgeschriebenen Rechnungen mit Zahlungsstand (offen, teilweise bezahlt, ausgeglichen,
  überfällig), Altersstruktur, Filtern und Suche.
- **Zahlungen zuordnen** (auch Teilzahlungen; Überzahlungen bleiben am Umsatz) und **ohne Umsatz ausgleichen**
  (Zahlung ohne erfassten Umsatz, Erlass, Ausbuchung), jeweils mit Begründung und rücknehmbar.
- **Zahlungsstand** auch in der Rechnungsliste und im Reiter „Beiträge & Spenden“ der Mitgliedsmaske.
- Neue Rechte `finance.read`, `finance.accounts.manage`, `finance.cash.write`, `receivables.read`,
  `receivables.manage` und neue Standardrolle **„Finanzen“**.

### Geändert

- Eine Rechnung mit zugeordneten Zahlungen oder einem Ausgleich lässt sich erst stornieren, wenn diese gelöst bzw.
  zurückgenommen sind.

### Beim Update

- Die Rolle „Finanzen“ wird automatisch angelegt, aber **niemandem zugewiesen**: unter sys → Benutzer der
  Kassenführung zuweisen (Begründung erforderlich). Die Administration selbst erhält keine Finanzrechte.
- Datenbankänderung (Migration 0014): vier neue Tabellen mit Schutz gegen Ändern und Löschen; bestehende Daten
  bleiben unverändert.
- Festlegungen K-1 bis K-8 und Fragen F-1 bis F-8 zur Bestätigung: `OFFENE_ENTSCHEIDUNGEN.md` (OE-23).

## [0.3.9] – 2026-12-22

**ZUGFeRD als Voreinstellung** für Rechnungen über Erlöse (Entscheidung OE-22). **Nicht produktionsbereit.**

### Neu

- **Standardformat E-Rechnung** in den Abrechnungseinstellungen (verein → Beiträge): ZUGFeRD (Voreinstellung),
  XRechnung oder keine E-Rechnung. Ändern darf es nur, wer „Abrechnungseinstellungen ändern“ hat; jede Änderung
  steht im Audit-Protokoll. Sie wirkt auf neue Rechnungsentwürfe.
- **„Vorgabe des Vereins“** als Auswahl im Feld „Format“ der Mitgliedsmaske (Abschnitt „E-Rechnung“). Neue Kontakte
  haben sie vorausgewählt und erhalten damit das Standardformat; für Privatpersonen „Keine E-Rechnung“ wählen.

### Beim Update

- Bestehende und importierte Kontakte werden **nicht** umgestellt; ohne eigene Angabe bleiben sie ohne E-Rechnung.
- Datenbankänderung (Migration 0013): Der Kontakt lässt zusätzlich den Wert „Vorgabe des Vereins“ zu.
- Beitragsrechnungen erhalten weiterhin nie eine E-Rechnung.

## [0.3.8] – 2026-12-22

**E-Rechnung** für Rechnungen über Erlöse an Unternehmen und Behörden (Festlegung S-5, ADR 0003).
**Nicht produktionsbereit.**

### Neu

- **XRechnung** (CII-Syntax, XRechnung 3.0) und **ZUGFeRD** (Profil EN 16931, XML im PDF) für Rechnungen über
  Erlöse. Beitragsrechnungen erhalten nie eine E-Rechnung; das sichert eine Datenbankregel.
- **Vorgabe je Kontakt** in der Mitgliedsmaske (Abschnitt „E-Rechnung“): Format, Käuferreferenz bzw. Leitweg-ID,
  eigene E-Mail-Adresse für E-Rechnungen. Neue Rechnungen übernehmen sie; im Rechnungsdialog je Rechnung änderbar.
- **Prüfung beim Festschreiben** mit dem Prüfwerkzeug der KoSIT (Version 1.6.3, Prüfkonfiguration XRechnung 3.0.2
  vom 31.08.2026) als eigener Container `einvoice-validator` im internen Netz. Nur eine gültige E-Rechnung wird
  festgeschrieben; fehlende Angaben werden vorher alle auf einmal genannt, Befunde des Prüfwerkzeugs mit Regelnummer.
  In keinem dieser Fälle wird eine Rechnungsnummer verbraucht.
- **Archiv:** E-Rechnung und Prüfbericht unveränderlich mit Prüfsumme; Download „XRechnung“/„ZUGFeRD“ und
  „Prüfbericht“ in der Rechnungsliste.
- **Versand:** an die E-Mail-Adresse für E-Rechnungen; XRechnung als XML-Anhang neben dem PDF, ZUGFeRD im PDF.
- **Storno:** Gutschrift (Art 381) als E-Rechnung mit Bezug auf die ursprüngliche Nummer, ebenfalls geprüft.

### Geändert

- Die Vereinsstammdaten liefern für die E-Rechnung zusätzlich Registergericht/-nummer und die erste
  vertretungsberechtigte Person als Ansprechpartner.

### Grenzen

- Das ZUGFeRD-PDF wird **nicht als PDF/A-3 bescheinigt** (Briefpapier des Vereins); geprüft ist die eingebettete
  XML-Datei (OE-21).
- Eingehende E-Rechnungen folgen mit den Belegen (Phase 0.5).

### Hinweise zum Update

- Datenbankmigration 0012, nur ergänzend (neue Tabelle `einvoice_documents`, neue Spalten).
- **Neuer Container** `einvoice-validator` (Java, bis 768 MB RAM). Beim Bauen lädt er Prüfwerkzeug und
  Prüfkonfiguration von `github.com` und prüft deren Prüfsummen; das erste Bauen dauert dadurch etwas länger.
- Für XRechnung unter sys → Organisation **Telefon und E-Mail** des Vereins eintragen.
- Update über den Tag: `git fetch --tags origin`, `git checkout v0.3.8`, `scripts/update.sh`.

## [0.3.7] – 2026-12-22

Funktionen im Verein, Bankverbindungen und ein zweites Importformat „Mitgliederliste (CSV)“ nach den Vorgaben des
Vereins vom 22.12.2026. **Nicht produktionsbereit.**

### Neu

- **Ortsteil** als eigenes Feld der Anschrift (z. B. „OT Probedorf“): in Maske, Suche, CSV-Export und hinter dem
  Ort in Rechnungsanschrift und PDF.
- **Funktionen im Verein** (Vorstand, Ehrenmitglied, Mitglied …): Liste unter verein → Mitglieder → Funktionen, vom
  Verein frei anlegbar; je Mitglied mehrere Funktionen mit von/bis, Verlauf, Filter „Funktion (heute)“ in der
  Mitgliederliste. Neues Recht `members.functions`.
- **Bankverbindungen der Mitglieder:** Reiter „Bankverbindung“ mit IBAN, BIC, Kontoinhaber, Bank und Gültigkeit. Die
  IBAN wird geprüft (Länge je Land, Prüfziffer) und **nur verschlüsselt** gespeichert; angezeigt wird sie gekürzt,
  vollständig nur auf ausdrücklichen Abruf mit Eintrag im Audit-Protokoll. Neue Rechte `members.bank.read` und
  `members.bank.write`. SEPA-Mandate folgen mit Phase 0.4.
- **Import „Mitgliederliste (CSV)“** mit den 16 Spalten Mitgliedsnummer, Anrede, Name, Vorname, Straße, PLZ, Ort,
  Ortsteil, Telefon, E-Mail, Geb.Datum, Kategorie, Beginn/Ende der Mitgliedschaft, IBAN und Spende – mit Probelauf
  wie beim WISO-Import: **Kategorie → Funktion** (vorhandene Funktion, neu anlegen oder ignorieren), **Tarif aus dem
  Pool** und Datum der ersten Rechnung im Probelauf wählbar, **Spende → zzgl. Betrag** der neuen
  Beitragszuordnung, IBAN verschlüsselt, Wiederholimport ohne Dubletten, Zuordnung zu vorhandenen Einträgen über die
  Mitgliedsnummer nur nach Bestätigung. Die hochgeladene Liste wird verschlüsselt gespeichert; Probelauf, Bericht und
  Audit-Protokoll zeigen die IBAN nur gekürzt.

### Geändert

- Menüpunkt und Seite „WISO-Import“ heißen jetzt **„Import“**; das Format wählen Sie beim Hochladen.
- Die Übernahme einer Mitgliederliste verlangt zusätzlich die Rechte für das, was sie anlegt (`members.functions`,
  `members.bank.write`, `contributions.write`); fehlt eines, nennt die Seite es.
- Die E-Rechnung kommt jetzt mit 0.3.8.

### Hinweise zum Update

- Datenbankmigration 0011, nur ergänzend (neue Tabellen und Spalten, keine Datenänderung).
- Bestehende Rollen bekommen die neuen Rechte nicht automatisch: Die Administration ergänzt `members.functions`,
  `members.bank.read` und `members.bank.write` bei Bedarf in der Rolle „Mitgliederverwaltung“ (Administrationshandbuch §3).
- Update über den Tag: `git fetch --tags origin`, `git checkout v0.3.7`, `scripts/update.sh`.

## [0.3.6] – 2026-12-22

Vorbereitung der Abnahme des WISO-Imports (AT-01) auf dem System des Vereins.

### Geändert

- Der WISO-Export „Rohdaten, verlustfrei“ übernimmt jetzt auch **Zeilenende** (CRLF oder LF) und **Dateiende** (mit oder
  ohne Zeilenende nach der letzten Zeile) der importierten Datei. Bisher schrieb er immer CRLF mit abschließendem
  Zeilenende; wich der WISO-Export davon ab, war der Rückexport nicht Byte für Byte gleich, obwohl kein Wert fehlte.
  Der Export für Tabellenprogramme bleibt unverändert.
- Die Umsetzungsfestlegungen R-1 bis R-6 zu den Erlösen sind vom Verein bestätigt.
- Die E-Rechnung kommt jetzt mit 0.3.7.

### Neu

- **Versionen über Tags:** Jede Version steht ab jetzt auf `main` und trägt einen Tag `vX.Y.Z`. Installation und
  Update erfolgen über die Versionsnummer (`git fetch --tags origin`, `git checkout v0.3.6`, `scripts/update.sh`),
  nicht mehr über den Entwicklungszweig.
- Prüfliste `docs/ABNAHME_AT-01.md` für den Testimport auf dem System des Vereins: Schritte, erwartete Ergebnisse,
  Prüfsummenvergleich des Rückexports; zurückgemeldet werden nur Ergebnisse, keine Personendaten.

### Hinweise zum Update

- Keine Datenbankmigration. Für Einträge, die schon mit 0.3.5 importiert wurden, nimmt der Rohdatenexport Zeilenende
  und Dateiende aus dem gespeicherten Import; das Dateiende nur, solange dessen Originaldatei noch vorliegt
  (90 Tage, OE-17).

## [0.3.5] – 2026-12-22

Sechster Schritt der Phase 0.3 nach den Festlegungen S-1 und S-2: **Erlöse, die der Verein selbst hinterlegt, und Rechnungen über Erlöse** (z. B. Vermietung, Kurse, Sponsoring) mit Steuerausweis, auf demselben Weg wie die Beitragsrechnungen: Entwurf, Freigabe, Festschreibung, PDF, Versand, Storno. **Nicht produktionsbereit.**

### Neu

- **Erlöse** (verein → Beiträge → Erlöse; neues Recht `revenues.write`): Bezeichnung, Beschreibung, Mengeneinheit, Einzelpreis **netto** und die Wahl der Umsatzsteuer ohne Vorauswahl – **steuerpflichtig** mit Satz oder **steuerfrei bzw. nicht steuerbar mit 0 %** und Pflichthinweis für die Rechnung (für Vereine, die nicht umsatzsteuerpflichtig sind). Die Liste zeigt zusätzlich den Bruttopreis. Keine Umsatzsteuerautomatik: Die Anwendung bietet nur an, was der Verein hinterlegt. Verwendete Erlöse lassen sich nur deaktivieren, nicht löschen.
- **Neue Rechnung** (verein → Beiträge → Rechnungen; Recht `billing.prepare`): an Mitglieder und Kontakte, auch Firmen ohne Mitgliedschaft, mit Leistungsdatum bzw. -zeitraum, Zahlungsart, Positionen aus den Erlösen (Menge, Bezeichnung und Preis je Rechnung änderbar), Betreff, Einleitung, Zahlungshinweis und Schluss mit Platzhaltern. Vorschau von Summe netto, Umsatzsteuer je Satz und Gesamtbetrag.
- **Rechenregel** nach EN 16931: Position = Menge × Preis auf Cent gerundet; Umsatzsteuer je Steuersatz einmal aus der Summe gerundet.
- **Entwürfe bearbeiten** statt neu berechnen; das Vier-Augen-Prinzip gilt auch hier.
- **Festschreiben** mit Nummer aus dem Kreis „Rechnung“ (`RE-2027-00001`); zusätzlich Pflicht: Steuernummer oder USt-IdNr. des Vereins und vollständige Anschrift des Empfängers.
- **PDF** mit Leistungsdatum, Steuernummer bzw. USt-IdNr., Positionstabelle mit Steuersatz, „Summe netto“, „zzgl. 19 % USt. auf …“ je Satz, Gesamtbetrag und Befreiungshinweisen. **Storno** mit negativen Positionen und wahlweise einem **Korrekturentwurf** (Kopie der Rechnung als neuer Entwurf).
- Liste der Rechnungen mit Filter **Dokumenttyp**, Positionen und „netto … + USt. …“; die Mitgliedsmaske zeigt auch Rechnungen über Erlöse.

### Geändert

- Positionen, Steuerbetrag, Steuerausweis und Texte festgeschriebener Rechnungen sind in der Datenbank gegen Änderungen geschützt (Trigger); ein Check trennt Beitragsrechnungen und Rechnungen über Erlöse.
- Die Vereinsangaben, die bei der Festschreibung festgehalten werden, enthalten jetzt Steuernummer und USt-IdNr.; auf Beitragsrechnungen erscheinen sie weiterhin nicht.

### Hinweise zum Update

- Migration 0010 legt `revenue_items` und `invoice_lines` an und ergänzt `invoices` um Steuerbetrag (bestehende Rechnungen: 0), Steuerausweis und Texte. Bestehende Beitragsrechnungen bleiben unverändert.
- Das neue Recht `revenues.write` steckt bei Neuinstallationen in der Rolle „Abrechnung“. **Bestehende Rollen werden beim Update nicht verändert:** Die Administration ergänzt es in der Rolle „Abrechnung“ oder einer eigenen Rolle. Rechnungen über Erlöse anlegen darf bereits, wer `billing.prepare` hat.
- Für Rechnungen über Erlöse vor dem ersten Festschreiben die Steuernummer oder USt-IdNr. unter sys → Organisation eintragen.
- Die Umsetzungsfestlegungen R-1 bis R-6 (u. a. Nettopreise) stehen in `docs/ENTSCHEIDUNGSVORLAGE_0.3.md` zur Bestätigung.
- Die Images werden jetzt immer mit der bereitgestellten Version gekennzeichnet (`scripts/*.sh` setzen `VEREIN_VERSION` aus der Datei `VERSION`); `.env.example` und `compose.yaml` nannten noch 0.3.2. `docs/INSTALLATION.md` nennt die Einstellungen jetzt mit ihren richtigen Namen (`VEREIN_…`) und erklärt die Anmeldung über HTTPS bzw. SSH-Tunnel.

## [0.3.4] – 2026-12-22

Fünfter Schritt der Phase 0.3 nach der Festlegung B-13: **Versand von Rechnungen und Stornos per E-Mail mit PDF, ohne gültige E-Mail-Adresse über eine Druckliste** mit Sammel-PDF für den Postversand. Versendet wird nur auf Anstoß; automatisch verschickt die Anwendung nichts. **Nicht produktionsbereit.**

### Neu

- **Versenden** festgeschriebener Rechnungen (verein → Beiträge → Rechnungen und Reiter „Beiträge & Spenden“ der Mitgliedsmaske; neues Recht `invoices.send`): einzeln mit Wahl „E-Mail, sonst Druckliste“ oder „per Post“, oder gesammelt mit **„Alle noch nicht versendeten versenden“** nach einer Vorschau (wie viele per E-Mail, wie viele über die Druckliste). Die E-Mail hat das Rechnungs-PDF als Anhang und geht über die Warteschlange der Grundausstattung mit automatischen Wiederholungen.
- **Versandstand** an jeder Rechnung: noch nicht versendet, wird vorbereitet, E-Mail in Warteschlange, per E-Mail versendet, E-Mail fehlgeschlagen, auf der Druckliste (mit Grund), per Post versendet. Neuer Filter **„Zu versenden“**.
- **Kein doppelter Versand:** höchstens ein Erstversand je Dokument (auch in der Datenbank abgesichert); ein weiterer Versand nur bewusst mit **„Erneut versenden“**. Ein wiederholter Hintergrundlauf erzeugt keine zweite E-Mail.
- **Druckliste** (verein → Beiträge → Druckliste): offene Einträge mit Anschrift und Grund, **Sammel-PDF** aller Einträge oder der Auswahl, „als versendet markieren“ und „Herausnehmen“.
- **Storno-Versand:** Ging die Rechnung hinaus, lässt sich das Storno auf demselben Weg versenden. Wird eine noch nicht hinausgegangene Rechnung storniert, nimmt die Anwendung den offenen Versand zurück.
- Neue E-Mail-Vorlagen **„Rechnung per E-Mail“** und **„Storno per E-Mail“** (sys → E-Mail-Vorlagen) mit den Platzhaltern `{{name}}`, `{{dokument}}`, `{{rechnungsnummer}}`, `{{stornonummer}}`, `{{betrag}}`, `{{faelligkeit}}`, `{{zahlungshinweis}}` und `{{mitgliedsnummer}}`.
- Die E-Mail-Warteschlange kann Anhänge versenden; Anhänge sind unveränderlich gespeichert.
- **Ansehen und Ändern getrennt** auf allen Verwaltungsseiten unter sys (Entscheidung OE-12, TA-S02): neue Rechte `system.users.read`, `system.roles.read`, `system.org.read`, `system.ldap.read`, `system.smtp.read`, `system.settings.read`, `system.association.read` und `config.templates.read`. Wer nur ansehen darf, sieht die Seite mit dem Hinweis „Nur Ansicht“; Eingaben und Schaltflächen sind gesperrt, der Server lehnt Änderungen ab. „Ändern“ schließt das Ansehen ein.
- **WISO-Originaldateien werden 90 Tage nach dem Hochladen automatisch gelöscht** (Entscheidung OE-17); die Importseite nennt das Datum. Nie übernommene Importe werden dabei verworfen. Bericht und übernommene Daten bleiben; jede Löschung steht im Audit-Protokoll.
- **Aufbewahrung der Datensicherungen** (Entscheidung OE-18): `scripts/backup.sh` löscht nach einer erfolgreichen Sicherung Sicherungen dieses Verzeichnisses, die älter als 30 Tage sind (`VEREIN_BACKUP_KEEP_DAYS`, 0 = nie). Zeitplan und Kopie auf ein getrenntes System beschreibt `INSTALLATION.md` §5.1.

### Geändert

- Ist der E-Mail-Versand in sys nicht eingerichtet, lehnt die Anwendung den Versand per E-Mail ab (statt ihn unbemerkt liegen zu lassen); der Postweg bleibt möglich.
- Ungültige E-Mail-Adressen (z. B. mehrere Adressen in einem Feld) werden nicht stillschweigend bereinigt; das Dokument kommt mit Grund auf die Druckliste.

### Hinweise zum Update

- Migration 0009 legt `invoice_deliveries` (Versandhistorie, nie löschbar) und `email_attachments` (unveränderlich) an, jeweils mit Schutz-Trigger. Bestehende Rechnungen gelten danach als **noch nicht versendet**; bitte vor dem ersten Sammelversand mit dem Filter „Zu versenden“ prüfen, ob darunter Rechnungen sind, die bereits auf anderem Weg hinausgingen.
- Das neue Recht `invoices.send` steckt bei Neuinstallationen in der Rolle „Abrechnung“. **Bestehende Rollen werden beim Update nicht verändert:** Die Administration ergänzt das Recht in der Rolle „Abrechnung“ oder in einer eigenen Rolle.
- Die automatische Schwachstellenprüfung der Abhängigkeiten nimmt genau eine Lücke in Pillow aus (GHSA-rr9w-vmjp-9cg9, `ImageMath`), für die es noch keine behobene Version gibt; die Funktion wird nicht genutzt. Vom Auftraggeber bestätigt (OE-19); die Ausnahme entfällt, sobald eine behobene Version erscheint.
- Die neuen Rechte zum Ansehen ergänzt das Update im Rechtekatalog; bestehende Rollen bleiben unverändert und funktionieren weiter, weil „Ändern“ das Ansehen einschließt. Für eine reine Prüferrolle eine eigene Rolle mit den `…read`-Rechten anlegen.
- Nach dem Update löscht der Hintergrunddienst in der ersten Nacht alle WISO-Originaldateien, die älter als 90 Tage sind. Die Anwendung bietet die Originaldatei nicht zum Herunterladen an; wer sie noch braucht, bewahrt den WISO-Export außerhalb der Anwendung auf.
- Ab dem Update löscht jede Sicherung Sicherungen älter als 30 Tage im Sicherungsverzeichnis. Wer ältere behalten will, verschiebt sie vorher oder setzt `VEREIN_BACKUP_KEEP_DAYS` in `.env`.
- Für den Versand per E-Mail muss sys → E-Mail-Versand eingerichtet sein; der Hintergrunddienst bereitet Sammelversände vor (neue Aufgabe, minütlich). Die neuen E-Mail-Vorlagen werden beim Update angelegt und lassen sich vor dem ersten Versand anpassen.

## [0.3.3] – 2026-12-21

Vierter Schritt der Phase 0.3 nach den Festlegungen S-1, S-3, S-4 und B-14: **Festschreibung mit lückenloser Rechnungsnummer, Storno, Briefpapier und Rechnungs-PDF mit GiroCode.** Der Versand an die Mitglieder folgt mit 0.3.4; **es wird nichts verschickt.** **Nicht produktionsbereit.**

### Neu

- **Festschreiben** freigegebener Rechnungen (verein → Beiträge → Rechnungen, einzeln oder gesammelt, mit Bestätigung; Recht `billing.approve`): Rechnungsnummer aus dem Nummernkreis des Dokumenttyps, z. B. `BR-2027-00001`, je Jahr fortlaufend und lückenlos – auch bei gleichzeitiger Festschreibung und wenn eine Festschreibung scheitert. Rechnungsdatum ist der Tag der Festschreibung; die Fälligkeit wird frühestens Rechnungsdatum plus Zahlungsziel. Empfänger, Vereinsangaben mit Bankverbindung und die Texte mit eingesetzten Platzhaltern werden festgehalten; Verwendungszweck „Rechnungsnummer, Mitgliedsnummer“ (B-14). Danach ist die Rechnung unveränderlich, auch gegen direkte Änderungen in der Datenbank (Trigger).
- **Stornieren** festgeschriebener Rechnungen mit Grund (neues Recht `invoices.cancel`): Das Storno erhält eine eigene Nummer (`ST-2027-00001`) und verweist auf die Rechnung, die unverändert als „storniert“ erhalten bleibt. Wahlweise wird der Zeitraum erneut abgerechnet.
- **Dokumenttypen und Rechnungsnummern** (sys → Vereinseinstellungen, Festlegungen S-1 und S-3): Beitragsrechnung (`BR`), Rechnung für Erlöse (`RE`, ab 0.3.5) und Storno (`ST`) mit einstellbarer Überschrift, Präfix und Stellenzahl.
- **Bankverbindung für Rechnungen** (sys → Organisation): Kontoinhaber, IBAN (mit Prüfziffer), BIC, Kreditinstitut. Der Platzhalter `{vereins_iban}` hat jetzt einen Wert.
- **Briefpapier** (sys → Organisation, Festlegung S-4): PDF im Format DIN A4 mit Seite 1 und optional einer Folgeseite, geprüft auf Format, Verschlüsselung und aktive Inhalte sowie mit Virenprüfung. Einstellbare Ränder (Voreinstellung DIN 5008 Form B), optionale Absenderzeile und **Vorschau mit erfundenen Angaben**. Ersetztes Briefpapier wird nur deaktiviert, nie gelöscht.
- **Rechnungs-PDF** mit **GiroCode** (B-14): Link „PDF“ neben jeder festgeschriebenen und stornierten Rechnung, auch in der Mitgliedsmaske. Bei Überweisung mit Bankverbindung, Verwendungszweck und GiroCode zum Scannen mit der Banking-App. Das PDF entsteht lokal (WeasyPrint, pypdf, segno; ADR 0003) aus der Momentaufnahme der Festschreibung mit dem damals gültigen Briefpapier und wird beim ersten Abruf unveränderlich archiviert. **Storno-PDF** mit Bezug auf die Rechnung und Grund.
- Die Liste zeigt Rechnungsnummer, Dokumenttyp und Storno; neue Filter „Festgeschrieben“ und „Storniert“; Suche auch nach Rechnungsnummer. Der Menüpunkt heißt jetzt **„Rechnungen“**.

### Geändert

- Festgeschriebene Rechnungen lassen sich nicht mehr verwerfen, neu berechnen oder zurücknehmen – nur stornieren.
- Stornierte Rechnungen zählen wie verworfene nicht mehr als abgerechneter Zeitraum (z. B. bei „Ändern ab …“ und beim Beenden einer Zuordnung).
- Software-Info zeigt nur nummerierte Versionen aus dem Changelog (ein Abschnitt „Unveröffentlicht“ erschien als Version).

### Hinweise zum Update

- Migration 0007 ergänzt die Rechnungen und legt `number_counters` und `invoice_cancellations` mit Schutz-Triggern an. Migration 0008 legt `letterheads` (Briefpapier) und `rendered_documents` (archivierte PDFs) an, beide gegen Änderung und Löschung geschützt. Bestehende Entwürfe und Freigaben bleiben unverändert.
- Das Backend-Image enthält zusätzlich die Satzbibliotheken Pango und HarfBuzz sowie die Schrift DejaVu für das PDF (Systempakete aus Debian). Es werden keine externen Dienste oder Webschriften verwendet.
- Das neue Recht `invoices.cancel` steckt bei Neuinstallationen in der Rolle „Abrechnung“. **Bestehende Rollen werden beim Update nicht verändert:** Die Administration ergänzt das Recht in der Rolle „Abrechnung“ oder in einer eigenen Rolle.
- Vor dem ersten Festschreiben in sys → Organisation die **Anschrift** und die **IBAN** des Vereins eintragen, das **Briefpapier** hochladen und mit der Vorschau die Ränder prüfen sowie in sys → Vereinseinstellungen die **Nummernkreise** prüfen. Briefpapier und Ränder gelten jeweils für die ab dann festgeschriebenen Rechnungen.

## [0.3.2] – 2026-12-21

Dritter Schritt der Phase 0.3 nach den Festlegungen des Vereins B-4 und B-5: **Abrechnung nach Geschäftsjahr mit anteiligem Beitrag bei unterjährigem Eintritt**, je Pooleintrag einstellbar, weil jede Satzung es anders regelt. Dazu nach B-11 ein einschaltbares **Vier-Augen-Prinzip** bei der Freigabe und nach B-15 ein **Abrechnungsbeginn** (Stichtag) für den Übergang aus WISO. Rechnungsnummer, PDF und Versand folgen mit 0.3.3 (bisher als 0.3.2 geplant); **es wird nichts verschickt.** **Nicht produktionsbereit.**

### Neu

- **Abrechnung je Pooleintrag** (verein → Beiträge → Beiträge und Spenden, Reiter Pool, Dialog des Eintrags: „Abrechnungszeitraum (laut Satzung)“): **individuell ab „Nächste Rechnung“** wie bisher oder **nach Geschäftsjahr**. Nach Geschäftsjahr folgen die Zeiträume dem Geschäftsjahr aus sys → Organisation (je nach Intervall Jahr, Halbjahr, Quartal oder Monat).
- **Unterjähriger Beginn**, z. B. Eintritt am 15.08.: Die erste Rechnung reicht bis zum Ende des Geschäftsjahres bzw. Rasterzeitraums und wird anteilig berechnet. Regeln: keine, monatsweise (angefangener Monat zählt voll), monatsweise ab Folgemonat, je angefangenes Quartal, je angefangenes Halbjahr, taggenau. Dazu wahlweise **beitragsfrei bei Beginn in den letzten N Monaten** des Geschäftsjahres und ob der **zzgl. Betrag** anteilig gilt. Rundung kaufmännisch auf den Cent.
- Der Anteil steht in der Vorschau der nächsten Rechnung, in den Rechnungsentwürfen und in der Mitgliedsmaske („anteilig 5 von 12 Monaten“); der Entwurf hält ihn fest.
- Die Pool-Tabelle zeigt die Abrechnungsgrundlage jedes Eintrags.
- **Vier-Augen-Prinzip bei der Freigabe** (Festlegung B-11; verein → Beiträge → Abrechnungseinstellungen): Eingeschaltet kann niemand einen Entwurf freigeben, den er selbst vorbereitet hat – also die Erzeugung von Hand gestartet, den Entwurf neu berechnet oder die zugrunde liegende Zuordnung zuletzt geändert. Unbearbeitete Entwürfe aus dem täglichen Lauf darf jede Person mit Freigaberecht freigeben. Gesperrte Entwürfe zeigen „Freigabe durch andere Person“; die Sammelfreigabe nennt ihre Zahl. Die Einstellung ist zunächst **aus**.
- **Abrechnungsbeginn (Stichtag)** (Festlegung B-15, ebenfalls unter Abrechnungseinstellungen): Zeiträume, die vor dem Stichtag beginnen, gehören zum Altbestand aus WISO. Für sie entsteht keine Rechnung, „Nächste Rechnung“ rückt über sie hinweg; Übersicht und Ergebnis des Laufs nennen ihre Zahl. Sie zählen nicht zur Grenze von 12 nachzuholenden Zeiträumen. Leer = kein Stichtag (wie bisher).
- Neues Recht **„Abrechnungseinstellungen ändern“** (`billing.settings`) zum Ein- und Ausschalten; die Administration erhält es nicht, jede Umstellung steht im Audit-Protokoll.

### Geändert

- **Beim Austritt keine Erstattung** (Festlegung B-5): unverändertes Verhalten, jetzt bestätigt.
- **„Ändern ab …“ rechnet keinen Zeitraum mehr doppelt ab.** Bisher konnten bei einem Wechsel innerhalb eines noch nicht abgerechneten Zeitraums beide Zuordnungen dieselben Monate abrechnen (z. B. jährlich ab 01.01., Wechsel ab 01.07.: Juli bis Dezember doppelt). Jetzt beginnt die neue Zuordnung erst nach dem letzten Tag, den die bisherige abrechnet; ein früheres Datum für „Nächste Rechnung“ wird abgewiesen, ebenso beim Korrigieren von Vorgänger oder Nachfolger.
- Zuschnitt der Phase 0.3: Festschreibung mit Nummer, PDF, Storno und Versand ist jetzt **0.3.3**, die E-Rechnung **0.3.4**.

### Hinweise zum Update

- Die Migration ergänzt die Pooleinträge um die Abrechnungsgrundlage und die Rechnungen um den angewandten Anteil. **Bestehende Pooleinträge bleiben „individuell“** ohne anteilige Berechnung; es ändert sich nichts, bis Sie einen Eintrag umstellen.
- **Vor dem ersten echten Abrechnungslauf den Abrechnungsbeginn setzen.** Einmal übersprungene Zeiträume werden nach einer späteren Änderung des Stichtags nicht nachgeholt.
- Das neue Recht `billing.settings` ist **keiner Rolle zugeordnet**, auch nicht „Abrechnung“. Wer das Vier-Augen-Prinzip schalten soll (z. B. der Vorstand), erhält eine eigene Rolle mit diesem Recht (Administrationshandbuch). Eine weitere Migration ergänzt die Rechnungen um die Person, die zuletzt neu berechnet hat.
- Nach einer Umstellung auf „nach Geschäftsjahr“ wird die nächste Rechnung jeder Zuordnung, die nicht am Beginn eines Geschäftsjahres bzw. Rasterzeitraums liegt, bis zu dessen Ende anteilig berechnet. Vorher bitte den Beginn des Geschäftsjahres in sys → Organisation prüfen.

### Dokumentation

- Festlegungen B-4, B-5, B-7, B-11 und B-15 sowie B-13/B-14 (Versand per E-Mail oder Druckliste, Überweisung mit GiroCode – Umsetzung 0.3.3) in Entscheidungsvorlage 0.3 und OE-06; Migrationsplan; Teil C: Versionshistorie bleibt auf der Seite Software-Info (C-1), Beispielexporte folgen später (C-2), ADR 0003 zu Rechnungs-PDF und E-Rechnung angenommen (C-3); Rollen und Rechte; Feinkonzept §1 und §3b; Benutzerhandbuch §8.1, §8.4, §8.5; Administrationshandbuch (Beginn des Geschäftsjahres); Datenmodell.

## [0.3.1] – 2026-12-21

Zweiter Schritt der Phase 0.3 nach der Festlegung des Vereins B-12: **Die nächste Rechnung erzeugt sich selbst – als Entwurf mit Freigabe.** Rechnungsnummer, PDF und Versand folgen mit 0.3.3; **es wird nichts verschickt.** **Nicht produktionsbereit.**

### Neu

- **Rechnungsentwürfe** (verein → Beiträge → Rechnungsentwürfe): Jeden Morgen entsteht für jede Zuordnung, deren Datum „Nächste Rechnung“ erreicht ist, ein Entwurf je fälligem Zeitraum: Betrag des Pooleintrags am Rechnungsdatum zuzüglich des persönlichen Betrags, an den Zahler bzw. das Mitglied, mit Fälligkeit nach der Zahlungsart. Danach rückt „Nächste Rechnung“ um ein Intervall weiter. **Fällige jetzt erzeugen** startet denselben Lauf sofort.
- Jeder Zeitraum wird je Zuordnung **nur einmal** abgerechnet, auch wenn zwei Läufe gleichzeitig arbeiten oder ein Lauf wiederholt wird.
- **Keine Rechnung über 0,00 €** (Festlegung B-10): Beitragsfreie Zeiträume, z. B. bei Ehrenmitgliedern, werden ohne Rechnung übersprungen; „Nächste Rechnung“ rückt weiter.
- **Fälle zur Prüfung** statt stiller Annahmen: Ohne Betrag am Rechnungsdatum, bei archiviertem Mitglied oder Zahler und bei mehr als 12 nachzuholenden Zeiträumen entsteht kein Entwurf; der Fall wird angezeigt und „Nächste Rechnung“ bleibt stehen.
- **Freigeben** einzeln oder gesammelt, **Freigabe zurücknehmen**, **Neu berechnen** (übernimmt Korrekturen an Zuordnung und Pool in einen Entwurf) und **Verwerfen** mit Grund, auf Wunsch mit erneuter Abrechnung des Zeitraums.
- Im Reiter „Beiträge & Spenden“ der Mitgliedsmaske stehen die **Rechnungen** des Mitglieds, auch solche, die es als Zahler für andere erhält.
- Benachrichtigung (Glocke), wenn neue Entwürfe entstanden sind.
- Rechte `billing.prepare` (vorbereiten) und `billing.approve` (freigeben) und die Standardrolle **„Abrechnung“**. Für ein Vier-Augen-Prinzip lassen sich beide Rechte auf getrennte Rollen verteilen. Die Vergabe verlangt eine Begründung.

### Geändert

- Zuordnungen mit Rechnungen sind geschützt: Sie lassen sich nicht löschen; Pooleintrag und Intervall ändern sich nur über „Ändern ab …“; ein Ende vor einem bereits abgerechneten Zeitraum ist nicht möglich.

### Hinweise zum Update

- Die Migration legt die Tabelle `invoices` an. Der Hintergrunddienst erzeugt täglich um 05:23 Uhr Entwürfe; ein Neustart des Dienstes `worker` übernimmt den Zeitplan (das Update-Skript startet alle Dienste neu).
- **Vor dem ersten Lauf** bitte „Nächste Rechnung“ der Zuordnungen prüfen: Liegt das Datum in der Vergangenheit, entstehen Entwürfe für alle fälligen Zeiträume bis heute (höchstens 12 je Zuordnung). Entwürfe werden erst nach Freigabe weiterverarbeitet.

### Dokumentation

- Festlegungen B-12 und B-10 in Entscheidungsvorlage 0.3, OE-06 und Feinkonzept (§2.2, §3a, §4); Benutzerhandbuch §8.5, Administrationshandbuch (Rechte, Rolle, täglicher Lauf), Datenmodell §3b, Rollen und Rechte.

## [0.3.0] – 2026-12-21

Erster Schritt der Phase 0.3 nach der Festlegung des Vereins zum Beitragsmodell: flexibler Pool, zuzüglicher Betrag je Person, Intervall und „Nächste Rechnung“. **Rechnungen werden noch nicht erzeugt** (ab 0.3.1). **Nicht produktionsbereit.**

### Neu

- **Beiträge und Spenden** (verein → Beiträge): frei erweiterbarer Pool, z. B. „Normaltarif“ 40 € und „Ermäßigt“ 20 €. Jeder Eintrag hat einen Betrag ab einem Datum; Beträge ändern sich nur für die Zukunft, bereits gültige bleiben erhalten. Einträge derselben Ausschlussgruppe (z. B. „Grundbeitrag“) überschneiden sich bei einer Person nur mit Begründung.
- **Zahlungsarten** mit Zahlungsziel in Tagen (vorbelegt „Überweisung 30 Tage“) und **Textbausteine** für Beitragsrechnungen mit festen Platzhaltern wie `{name}` oder `{betrag}` und einer Vorschau mit erfundenen Werten (vorbelegt „Standard“).
- Neuer Reiter **„Beiträge & Spenden“** in der Mitgliedsmaske: Eintrag aus dem Pool zuordnen, mit **zzgl. Betrag**, Intervall, Beginn und Ende, **Nächste Rechnung**, abweichendem Zahler („Zahlung durch“), Zahlungsart und Textbaustein. Angezeigt werden Datum, Betrag, Zeitraum und Fälligkeit der nächsten Rechnung. „Ändern ab …“ hält den früheren Stand fest; „Beenden“ verhindert weitere Rechnungen.
- Rechte `contributions.read` und `contributions.write` und die Standardrolle **„Beitragsverwaltung“**. Die Vergabe verlangt eine Begründung; bestehende Rollen erhalten die Rechte nicht automatisch.

### Hinweise zum Update

- Die Migration legt die PostgreSQL-Erweiterung `btree_gist` an (im mitgelieferten Datenbank-Image enthalten) und ergänzt die Startdaten „Überweisung 30 Tage“ und „Standard“.

### Dokumentation

- Festlegung des Vereins zu B-1 bis B-9 in der Entscheidungsvorlage 0.3; Rückfrage B-12: Soll die automatisch erzeugte nächste Rechnung als Entwurf zur Freigabe entstehen oder sofort festgeschrieben und versendet werden?
- Benutzerhandbuch §8 (Beiträge und Spenden), Administrationshandbuch (Rechte und Rolle), Datenmodell §3a, Feinkonzept §2.1 und §3.

- Vorbereitung Phase 0.3: Feinkonzept (`docs/KONZEPT_PHASE_0.3.md`) mit Zuschnitt in vier Teilversionen, Datenmodell, Berechnungsregeln, Abrechnungslauf und Tests; Entscheidungsvorlage mit Fragen und Vorschlägen zu Beiträgen, Steuer und Nummernkreisen (`docs/ENTSCHEIDUNGSVORLAGE_0.3.md`); ADR 0003 zu Rechnungs-PDF und E-Rechnung (vorgeschlagen).

## [0.2.2] – 2026-12-21

Festlegungen des Vereins zum WISO-Mitgliederbestand umgesetzt (offene Entscheidungen OE-05 und OE-08). **Nicht produktionsbereit.**

### Neu

- **Mitgliedsnummern mit Tausenderpunkt** wie in WISO (`10.081`). Die automatische Vergabe erzeugt diese Schreibweise und setzt oberhalb der höchsten vergebenen Nummer fort, auch der importierten. sys → Vereinseinstellungen zeigt die höchste vergebene und die nächste Nummer.
- **Familienstatus** als Auswahl mit den WISO-Schlüsseln: 0 keine Angabe, 1 ledig, 2 verheiratet, 3 geschieden, 4 verwitwet. Unbekannte importierte Werte bleiben erhalten.
- **Aktiv von/bis (AKTIVVON/AKTIVBIS) auswertbar:** Filter „angegeben/nicht angegeben“ und Stichtagsfilter in der Mitgliederliste, Spalten im CSV-Export, Prüfung „Aktiv bis“ nicht vor „Aktiv von“. Auf den Status wirken die Felder weiterhin nicht.

### Geändert

- **WISO-Import:** ART ist vorbelegt mit 1 = natürliche Person und 0 = juristische Person, beide als Mitglied. Eine eigene Zuordnung bleibt möglich.
- **WISO-Import:** Die Zusatzfelder INDIVIDUELL1–20 werden nicht mehr übernommen. Vorhandene Werte nennt der Probelauf als Hinweis; sie bleiben für den verlustfreien Rückexport erhalten. Die Zusatzfelder der Anwendung stehen für eigene Angaben des Vereins zur Verfügung.
- Sortierung nach Nummer: `9.950` vor `10.081`, Nummern in anderer Schreibweise danach.

### Behoben

- sys → Vereinseinstellungen: Die Meldung „Gespeichert.“ beim Nummernkreis verschwand, sobald die Seite den neuen Stand nachgeladen hatte.

## [0.2.1] – 2026-12-21

Korrektur des WISO-Imports nach dem Abgleich mit den Strukturmerkmalen eines Originalexports. **Nicht produktionsbereit.**

### Behoben

- **WISO-Import:** Exporte aus WISO MeinVerein wurden vollständig abgelehnt, sobald ein Wert Anführungszeichen enthielt (zum Beispiel ein Vereinsname mit Zusatz in Anführungszeichen). WISO verdoppelt diese Zeichen nicht. Der Import liest diese Schreibweise jetzt und weist im Probelauf darauf hin.
- **Rückexport:** Der verlustfreie WISO-Export schreibt wieder in der Schreibweise und Reihenfolge der importierten Datei. Ein Export ohne Änderungen entspricht der Originaldatei Byte für Byte.

### Geändert

- Import und Rohdatenexport sind auf **Windows-1252** voreingestellt, die Kodierung von WISO MeinVerein. Beginnt eine Datei mit einer UTF-8-Kennung (BOM), wird sie unabhängig von der Auswahl als UTF-8 gelesen.

### Dokumentation

- Beobachtete Strukturmerkmale des WISO-Exports und offene Fragen dazu (Bedeutung von ART, FAMILIENSTATUS, AKTIVVON/AKTIVBIS, Format neuer Mitgliedsnummern) im Migrationsplan.

## [0.2.0] – 2026-12-21

Phase 0.2: Mitglieder und Kontakte, WISO-Import und Betriebsskripte. **Nicht produktionsbereit.** Der WISO-Import ist nur mit einer künstlichen Datei geprüft; der Abgleich mit echten WISO-Exporten steht aus (offene Entscheidung OE-05).

### Hinzugefügt

- **Mitglieder und Kontakte** (verein → Mitglieder): Mitglieder und Kontakte ohne Mitgliedschaft (z. B. Spender, Lieferanten), jeweils als Person oder Organisation. Liste mit Suche, Sortierung, wählbaren Spalten und Filtern für Status, fehlende Angaben, Geburtstagsmonat und Eintrittsdatum; Auswahl mehrerer Einträge.
- **Mitgliedsmaske** mit den Reitern Stammdaten, Mitgliedschaft, Ansprechpartner (mehrere, einer primär), Zusatzfelder und Historie. Der Status (aktiv, zukünftig, ausgetreten, ohne Eintrittsdatum, archiviert) ergibt sich aus Eintritt, Austritt und Archivierung.
- **Mitgliedsnummern** sind eindeutig und werden nie wiederverwendet. Optional automatische Vergabe aus einem Nummernkreis.
- **Archivieren statt Löschen** mit Begründung und Wiederherstellen.
- **Export:** Liste oder Auswahl als CSV (mit Schutz vor Formeln in Tabellenprogrammen) und WISO-Export. Als verlustfreie Rohdaten nur mit dem Importrecht.
- **WISO-Import** (verein → Mitglieder → WISO-Import):
  - Hochladen, rein lesender Probelauf mit Vorschau vorher/nachher und Zuordnung der ART-Werte.
  - Wahl, wie mit vorhandenen Einträgen verfahren wird.
  - Übernahme ganz oder gar nicht, Ergebnis- und Fehlerbericht als CSV.
  - Ein erneuter Import erzeugt keine Dubletten. Unveränderte Werte gehen beim WISO-Export genau so hinaus, wie sie kamen.
- **sys → Vereinseinstellungen → Nummern und Zusatzfelder:** Mitgliedsnummernkreis sowie Beschriftung, Typ und Pflichtstatus der Zusatzfelder INDIVIDUELL1–20.
- **Rolle „Mitgliederverwaltung“** und einzelne Rechte zum Ansehen, Ändern, Archivieren, Exportieren und Importieren. Die Vergabe verlangt eine Begründung. Die Administration hat weiterhin keinen Zugriff auf Mitgliederdaten.
- **Betriebsskripte:**
  - `scripts/install.sh`, `scripts/update.sh` (mit Sicherung vorab) und `scripts/uninstall.sh` (Daten bleiben ohne ausdrückliche Bestätigung erhalten).
  - `scripts/backup.sh`: verschlüsselte Sicherung von Datenbank und Dokumenten.
  - `scripts/restore.sh`: Wiederherstellung mit Prüfung der Prüfsummen.

### Geändert

- `scripts/generate-secrets.sh` erzeugt zusätzlich den Sicherungsschlüssel `secrets/backup_key`.
- Die Sys-Navigation hat die neue Gruppe „Vereinseinstellungen“ zwischen „Anbindungen“ und „System“.

### Technik

- Datenbankmigration `20261221_0002`: Kontakte, Ansprechpartner, Nummernhistorie, Statusgeschichte, Zusatzfelddefinitionen, externe Kennungen (Quelle + DBINDEX), Importläufe und Importzeilen. Die bestehende Rolle „Systemadministration“ erhält das neue Recht für die Vereinseinstellungen; andere Rollen bleiben unverändert.
- Die CI prüft Sicherung und Wiederherstellung im vollständigen Compose-Stack.

### Hinweise zum Update

- Update mit `scripts/update.sh`. Das Skript legt den neuen Sicherungsschlüssel `secrets/backup_key` an, falls er fehlt, und sichert vor dem Update. **Den Schlüssel getrennt aufbewahren**; ohne ihn lassen sich Sicherungen nicht wiederherstellen.
- Die Migration ergänzt nur Tabellen; vorhandene Daten bleiben unverändert.

## [0.1.0] – 2026-12-21

Erste Fassung von VAMIREO.verein: Grundausstattung nach der VAMIREO-Systemvorgabe (Fassung 1.3), Planungsunterlagen und Vorarbeiten für die Mitgliederübernahme. **Nicht produktionsbereit.** Mitglieder, Beiträge und Finanzen sind noch nicht enthalten. Active Directory und E-Mail-Versand sind nur gegen Testsysteme geprüft (Simulation).

### Hinzugefügt

- **Anmeldung und Benutzer:** Lokale Konten mit Zwei-Faktor-Anmeldung (für Administratoren immer aktiv), Anmeldung mit dem AD-Konto (genau eine Zugangsgruppe) und Windows-Anmeldung auf Domänen-PCs. Neue Benutzer haben keine Rechte; Rollen werden nur in der Anwendung vergeben. Administratoren erhalten keine fachlichen Rechte.
- **Rollen und Rechte:** Rollen frei aus dem Rechtekatalog zusammenstellen; Geltungsbereich ist der gesamte Verein.
- **sys → Organisation:** Vereinsname, Anschrift, Kontaktdaten, Vereinsregister, vertretungsberechtigte Personen, Steuernummer, Gläubiger-Identifikationsnummer (mit Prüfung der Prüfziffer) und Beginn des Geschäftsjahres. Eigenes Vereinslogo mit Vorschau vor dem Speichern; das VAMIREO-Logo lässt sich wiederherstellen.
- **E-Mail:** Versand über eine Warteschlange mit Wiederholungen, E-Mail-Vorlagen und neues **Versandprotokoll** (sys → Versandprotokoll) mit Filter und „Erneut senden“ für fehlgeschlagene Nachrichten.
- **Benachrichtigungen:** Glocke in der Kopfzeile und Seite „Benachrichtigungen“; Aufbewahrungsdauer in den Einstellungen.
- **Links zu anderen VAMIREO-Anwendungen:** Frei pflegbare Liste in sys → Einstellungen (bis zu 20 Einträge, nur HTTPS); die Links stehen unten in der Navigation und öffnen sich in einem neuen Tab.
- **Navigation nach VAMIREO-Vorgabe:** Gruppen Benutzer und Rechte, Organisation, Anbindungen, System und Info; Benutzer mit ausschließlich Administrationsrechten landen direkt in der Systemverwaltung.
- **Farbgebung:** Eigene Navigationsfarbe (dunkles Violett) mit geprüften Kontrasten in hellem und dunklem Modus. Die Farbe ist freigegeben (21.12.2026).
- **Software-Info und Handbuch** in der Anwendung, Installation als App, Audit-Protokoll, Einstellungen zu Sitzungen und Anmeldeschutz.

### Technik

- Grundausstattung aus VAMIREO.recruiting 0.5.6 übernommen und auf eine Installation je Verein vereinfacht (ADR 0002). Fachcode des Bewerbermanagements, Karriereportal und Organisationseinheiten entfernt.
- **WISO-Mitgliederformat:** Lese- und Schreibmodul für den WISO-Mitgliederexport (55 Spalten, Semikolon, UTF-8/Windows-1252/ISO-8859-1, BOM, CRLF/LF, mehrzeilige Felder). Alle Werte bleiben unverändert als Text erhalten; Fehler werden mit Zeile und Spalte gemeldet. Zwei Exportarten: verlustfrei (Rückweg nach WISO) und gegen Formel-Einschleusung geschützt (Tabellenkalkulation). Noch ohne Oberfläche.
- Prüfung von Gläubiger-ID und IBAN nach ISO 7064 (MOD 97-10).
- Architekturentscheidung zur Bankanbindung, freigegeben am 21.12.2026 (ADR 0001: FinTS über python-fints hinter einer Adapter-Schnittstelle, Simulation für Tests; Umsetzung ab Phase 0.4). Es gibt noch keine Bankverbindung.
- Planungsunterlagen: Anforderungsmatrix mit allen `V-` und `TA-` Kennungen, Datenmodell, Rollenmatrix, Entwicklungsplan, offene Entscheidungen, Migrationsplan.
- Standardport 8490.

### Hinweise zum Update

- Erstinstallation; es gibt keine Vorgängerversion von VAMIREO.verein. Datenbankschema: Migration `20261221_0001`.
