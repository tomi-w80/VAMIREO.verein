# Konzept Phase 0.9 – Testmigration, Parallelbetrieb, echter Bankabruf, Abschluss bis 1.0

Stand 29.12.2026. Zuschnitt am 29.12.2026 vom Verein entschieden (Q-A bis Q-H, OE-43; `ENTSCHEIDUNGSVORLAGE_0.9.md`).
Grundlage: Pflichtenheft 0.1 §3 (V-I-06), §14 (Zeile 0.9.x, AT-05, AT-14, AT-15, Definition of Done), Entwicklungsplan
§2, VAMIREO-Systemvorgabe 1.3 vom 11.12.2026 (am 29.12.2026 erneut geprüft, keine neuere Fassung, Blob `e81d45b5`).
Detailfragen zu jeder Version folgen, bevor sie gebaut wird.

## 1. Ausgangslage

Die Phasen 0.1 bis 0.7 haben die fachlichen Funktionen umgesetzt. Vor 1.0 fehlen nach der Anforderungsmatrix
(Stand 29.12.2026):

| Anforderung | Stufe | Stand | Paket |
|---|---|---|---|
| V-I-06 Stichtagsmigration und Abstimmung, AT-15 | MUSS | Formelschutz und Rohdatenexport vorhanden; Stichtagsverfahren und Abstimmung fehlen | A |
| V-G-05 Ablösung der Altsoftware erst nach Übernahme, Abstimmung, Testläufen, Bankabnahme | MUSS | offen | A |
| V-X-02 getestete Wiederherstellung, AT-14 (Restore nach Bankimport und Beitragslauf) | MUSS | Backup/Restore im CI-Stack geprüft; AT-14 fehlt | A |
| V-F-02 FinTS für beide Banken, V-F-08 Echttest, AT-05 (real) | MUSS | nur Adapter-Schnittstelle und Simulation; Bankdaten offen (OE-04) | B |
| TA-M08 E-Mail je Benachrichtigungsart abschaltbar, TA-K04 | MUSS | offen | C |
| V-M-01 Mitgliederliste als PDF | MUSS | CSV, WISO und Listen vorhanden, PDF fehlt | C |
| TA-H07 Hilfe-Verweise „?“ | SOLL | offen | C |
| TA-X06 / OE-15 Löschliste für Belege, Rechnungen (8 Jahre) und Jahresabschlüsse (10 Jahre) | MUSS | Personen, Bankdaten, Anträge, Rundschreiben vorhanden; Belege fehlen (frühestens fällig 01.01.2035) | D |
| TA-W04 Gerätetests | MUSS | offen | E |
| Schulung (Pflichtenheft §14, 0.9.x) | – | Benutzerhandbuch vorhanden | E |
| Anforderungsmatrix bereinigen (Stand, veraltete „teilweise“-Einträge) | – | Kopf noch „Version 0.5.4“ | E |

**Nicht vor 1.0 (freigegebene Abweichungen bzw. Abhängigkeiten, Q-G):** freies Spaltenmapping beim Import (V-I-03;
es gibt die festen Profile „WISO – Mitgliederstammdaten“ und „Mitgliederliste (CSV)“), gemeinsame Anmeldung über
OpenID Connect (TA-SSO01–SSO10, wartet auf den VAMIREO-Anmeldedienst, OE-14), KANN-Punkte V-K-06, V-P-05, V-S-03.

## 2. Pakete und Versionen

**0.9.0 – Datenübernahme zum Stichtag (A; Q-B, Q-C, Q-D).**
- Neue Seite „Datenübernahme“ (sys → Vereinseinstellungen, eigenes Recht): Stichtag festlegen (ein
  Geschäftsjahresbeginn, Q-D) und mit dem Abrechnungsbeginn (B-15) abgleichen.
- Abstimmungsprotokoll: Vergleichswerte aus WISO zum Stichtag von Hand eintragen (Mitglieder aktiv/ausgetreten,
  je Beitrag, Bankverbindungen, Mandate, Kontostände); die Anwendung stellt ihre Werte daneben, Abweichungen brauchen
  eine Begründung, zwei Personen bestätigen, Ergebnis als PDF (unveränderlich gespeichert).
- Monatlicher Vergleich während der drei Monate nach dem Umstieg (Q-C) mit demselben Protokoll.
- Restore-Test AT-14 automatisch in der CI: Sicherung nach Kontoauszug-Import und Beitragslauf, Wiederherstellung,
  Prüfung von Summen, Originalen, Verknüpfungen und Status; keine doppelte Rechnung oder Lastschrift.
- `MIGRATION.md`: Ablauf Testmigration → Abnahme → Stichtag → Parallelbetrieb → Ablösung von WISO (V-G-05).
- **Umgesetzt in 0.9.0** nach den Entscheidungen M-1 bis M-8 (§4): Die Seite liegt unter Finanzen → Datenübernahme
  (fachliches Recht `migration.reconcile`, nicht unter sys); der Monatsvergleich läuft außerhalb der Anwendung (M-6).

**0.9.1 – FinTS-Abruf, nur lesend (B; Q-A).**
- Adapter nach ADR 0001 mit python-fints (Version fest), nur Saldo und Umsätze (CAMT bzw. MT940), keine Zahlungen;
  Lastschriften weiter als Datei (V-F-06).
- Bankdaten je Bankzugang (BLZ, FinTS-Adresse) aus der Positivliste; Zertifikatsprüfung nicht abschaltbar; PIN und TAN
  nie gespeichert oder protokolliert (V-F-04).
- Der Adapter ist ausgeschaltet, bis OE-04 beantwortet und die Produktregistrierung erteilt ist; die Oberfläche zeigt
  ihn bis dahin nicht als verfügbar (V-G-03). Tests nur mit erfundenen FinTS-Antworten; **Echttest (AT-05) erst nach
  ausdrücklicher Freigabe**, mit Ihrem Vereinskonto und ohne Zahlungen.
- Voraussetzungen beim Verein: Antworten zu OE-04 (ADR 0001 „Offene Punkte“) und Registrierung bei der Deutschen
  Kreditwirtschaft.

**0.9.2 – Benachrichtigungen, Mitgliederliste als PDF, Hilfe-Verweise (C; Q-E, Q-G).**
- Benutzereinstellungen: je Benachrichtigungsart „auch per E-Mail“, Voreinstellung aus (Q-E); E-Mail nur mit Hinweistext
  und Link, ohne Mitglieds- oder Bankdaten.
- Mitgliederliste mit Filter und gewählten Spalten als PDF (V-M-01).
- „?“-Verweise auf den passenden Abschnitt des Benutzerhandbuchs (TA-H07).

**0.9.3 – Löschliste für Belege und Rechnungen (D; Q-G, OE-15).**
- Belege, Rechnungs-PDFs und E-Rechnungen nach 8 Jahren, Jahresabschlüsse nach 10 Jahren (je ab Ende des
  Kalenderjahres) in der Löschliste mit Vier-Augen-Freigabe; Förderprojekt-Frist „Aufbewahren bis“ geht vor.
  Gelöscht werden Dateien und Personenbezug, Beträge, Daten, Belegnummern und Klassifikation bleiben.

**0.9.4 – Schulung, Gerätetests, Abnahmeunterlagen (E; Q-F, Q-H).**
- Kurzanleitung je Rolle (Mitgliederverwaltung, Beiträge, Finanzen/Buchhaltung, Kassenprüfung, Administration).
- Skript für eine **Übungsinstallation** mit erfundenen Daten, deutlich als „Übung“ gekennzeichnet; es verweigert den
  Lauf in einer Installation mit vorhandenen Daten.
- Checkliste für Gerätetests (PC mit Edge/Firefox/Chrome, Tablet, Smartphone, Drucker für Briefe und Etiketten); der
  Verein testet und meldet das Ergebnis (TA-W04).
- Anforderungsmatrix bereinigt; Vorlage für das Abnahmeprotokoll 1.0.

**Danach (Verein, mit Unterstützung):** Testmigration mit echten Daten **nur in der Installation des Vereins**,
Abstimmung, Abnahme, Echttest FinTS nach Freigabe, Umstieg zum nächsten Geschäftsjahresbeginn, drei Monate
Parallelbetrieb, Ablösung von WISO, Freigabe 1.0. Echte Daten verlassen das Vereinsnetz nicht (V-X-04).

## 3. Vor 1.0 noch zu bestätigen

| Punkt | Inhalt |
|---|---|
| OE-01 | Übernahme der Grundausstattung aus VAMIREO.recruiting (ADR 0002) – umgesetzt, Bestätigung erbeten |
| OE-16 | Standardport 8490 der Testinstallation – umgesetzt, Bestätigung erbeten |
| OE-20 | Umsetzungsregeln des Imports „Mitgliederliste (CSV)“ – bitte bei Bedarf widersprechen |
| OE-21 | Festlegungen zur E-Rechnung (1)–(5) – umgesetzt, Bestätigung erbeten |
| OE-39 | Prüfung des Wortlauts der Zuwendungsbestätigung durch die Steuerberatung |
| OE-04 | Bankdaten und Produktregistrierung (Voraussetzung für 0.9.1 und AT-05) |
| Portal | Freigabe und Einschalten des Mitgliederportals (bleibt aus, bis der Verein entscheidet) |

## 4. Version 0.9.0 – Datenübernahme: Entscheidungen M-1 bis M-8 (entschieden 30.12.2026)

| Nr. | Frage | Entscheidung des Vereins |
|---|---|---|
| M-1 | Stichtag und Abrechnungsbeginn (B-15) | **Eigener Stichtag** auf der Seite Datenübernahme; weicht er vom Abrechnungsbeginn ab, erscheint ein Hinweis |
| M-2 | Zeilen des Abstimmungsprotokolls | **Feste Zeilen plus freie:** Kontakte (ohne archivierte), Mitglieder aktiv am Stichtag, ausgetreten vor dem Stichtag; je Beitrag Anzahl Zuordnungen und Jahressumme am Stichtag; Kontakte mit Bankverbindung; gültige Mandate; je Vereinskonto/Kasse Anfangsbestand am Stichtag (= Stand Ende Vortag). Dazu freie Zeilen mit beiden Werten von Hand |
| M-3 | Abweichungen | **Genau:** Anzahlen genau, Beträge auf den Cent; jede Abweichung und jede Zeile ohne WISO-Wert braucht eine Begründung (mindestens 10 Zeichen), sonst kein Vorlegen |
| M-4 | Bestätigung | **Vorlegen, zwei Bestätigungen:** Beim Vorlegen werden die Werte der Anwendung festgehalten; zwei verschiedene Personen mit dem Recht bestätigen (die vorlegende darf eine sein); mit der zweiten entsteht das PDF und alles ist unveränderlich, auch in der Datenbank; Zurückweisen mit Grund macht wieder einen Entwurf daraus |
| M-5 | Rechte | **Neues Recht `migration.reconcile`**, bei Neuinstallation in der Rolle „Finanzen“; bestehende Rollen erhalten es beim Update nicht |
| M-6 | Monatsvergleich nach dem Umstieg | **Nur Übernahme:** keine eigene Protokollart; der monatliche Vergleich in den drei Monaten nach dem Umstieg (Q-C) läuft außerhalb der Anwendung (Ablauf in `MIGRATION.md`) |
| M-7 | Mehrere Protokolle | **Beliebig viele:** bestätigte bleiben unveränderlich und lassen sich nicht löschen, Entwürfe schon |
| M-8 | Regeln für den Stichtag | **Geschäftsjahresbeginn mit Hinweis:** Einstellung „Stichtag der Übernahme“ muss ein Geschäftsjahresbeginn sein; fehlt der Abrechnungsbeginn oder weicht er ab, gelber Hinweis auf der Seite und im PDF; jedes Protokoll hält seinen Stichtag fest |

## 5. Version 0.9.1 – FinTS-Abruf, nur lesend: Entscheidungen FT-1 bis FT-8 (entschieden 01.01.2027)

Unverändert gelten K-31 bis K-37 (KONZEPT_PHASE_0.4 §8): PIN bei jedem Vorgang, nie gespeichert; Zwischenstand
verschlüsselt ohne PIN und TAN; Bankzugänge je Person; ein offener Vorgang, Freigabe 5 Minuten, App-Freigabe höchstens
60-mal geprüft; Sperre nach 3 falschen PINs; Umsätze enden im Probelauf des Kontoauszug-Imports.

| Nr. | Frage | Entscheidung |
|---|---|---|
| FT-1 | Bankdaten | **sys → Bankanbindung mit Positivliste:** Die Administration pflegt je Bank Name, BLZ und FinTS-Adresse (nur https). Der Server der Adresse muss zusätzlich in `VEREIN_FINTS_ALLOWED_HOSTS` (Installationsdatei `.env`) stehen; über die Oberfläche lässt sich keine andere Adresse eintragen. Nichts vorbelegt (Angaben aus OE-04 noch unbestätigt) |
| FT-2 | Produkt-ID und Einschalten | **Schalter in `.env`, Produkt-ID unter sys:** FinTS ist nur mit `VEREIN_BANKING_FINTS=true` vorhanden; die Produkt-ID der Registrierung pflegt die Administration unter sys → Bankanbindung. Angeboten wird FinTS erst, wenn Schalter, Produkt-ID und mindestens eine aktive Bank vorhanden sind; bis dahin zeigt die Oberfläche es nicht |
| FT-3 | Umsatzformat | **CAMT, sonst MT940:** CAMT.052, wenn die Bank es anbietet, sonst MT940; Vormerkposten werden nicht übernommen (V-F-05); Ende im Probelauf |
| FT-4 | Saldo | **Mit jedem Abruf, Hinweis:** Der Saldo der Bank wird mit jedem Umsatzabruf geholt und am Vereinskonto mit Abrufzeitpunkt gezeigt (auch in der Kachel Kontostände); weicht er vom Stand in VAMIREO.verein ab, erscheint ein Hinweis mit der Differenz |
| FT-5 | TAN-Medien | **Beim Synchronisieren wählen:** Die Medien der Bank werden beim Synchronisieren abgefragt und am Bankzugang zur Auswahl gestellt, bei nur einem automatisch gewählt; änderbar wie das TAN-Verfahren |
| FT-6 | Vor dem Echttest | **Hinweis bis zur Abnahme:** je Bank „Abnahme AT-05 bestanden am“; bis dahin gelber Hinweis am Bankzugang („Mit dieser Bank noch nicht abgenommen – Ergebnis prüfen, im Zweifel Kontoauszug-Datei nutzen“); Abrufe bleiben möglich |
| FT-7 | Fehlerprotokoll | **Nur Rückmeldecodes:** Code und Text der Bankrückmeldungen am Vorgang, nie Nachrichteninhalte, PIN, TAN oder Kontodaten; sichtbar für die Person, der der Bankzugang gehört |
| FT-8 | Rechte | **Bestehendes Sys-Recht:** Pflege mit `system.settings.manage`, Ansehen mit `system.settings.read`; Bankzugänge bleiben beim fachlichen Recht `finance.banking.use`; Administratoren erhalten keinen Zugriff auf Konten oder Umsätze |

### 5.1 Festlegungen bei der Umsetzung von 0.9.1 (LL-1 bis LL-8, vom Verein am 02.01.2027 bestätigt, OE-47)

| Nr. | Festlegung |
|---|---|
| LL-1 | **Angeboten wird FinTS** nur, wenn Schalter, Produkt-ID und mindestens eine aktive Bank mit erlaubtem Server vorliegen. Fällt eine Voraussetzung weg (Bank deaktiviert, Server aus der Positivliste entfernt), zeigt der Bankzugang „nicht mehr verfügbar“ und lässt keinen Vorgang zu; er bleibt aber erhalten. |
| LL-2 | **Banken:** Name eindeutig, Bankleitzahl 8 Ziffern, Adresse nur `https://` ohne Zugangsdaten in der Adresse. Eine genutzte Bank lässt sich nicht löschen und ihre Bankleitzahl nicht ändern, nur deaktivieren. „Abnahme AT-05 bestanden am“ nicht in der Zukunft. Produkt-ID 1 bis 30 Buchstaben und Ziffern, angezeigt nur die ersten drei und letzten zwei Zeichen. |
| LL-3 | **Zeitraum:** Umsätze höchstens 730 Tage zurück (die Banken liefern meist weniger; ältere Umsätze über die Kontoauszug-Datei). Mehrere CAMT-Auszüge einer Antwort werden als ZIP an den Kontoauszug-Import übergeben. |
| LL-4 | **TAN-Verfahren:** Ist noch keines gewählt, nimmt die Anwendung beim Synchronisieren das erste Verfahren der Bank außer dem Einschritt-Verfahren 999. TAN-Medien: bei genau einem automatisch, sonst Auswahl durch die Person; ein gewähltes Medium, das die Bank nicht mehr meldet, wird beim nächsten Synchronisieren geleert. |
| LL-5 | **Dialog mit der Bank:** Zwischen zwei Schritten (PIN, TAN) speichert die Anwendung nur Dialognummer, Nachrichtenzähler und den Freigabestand der Bank, verschlüsselt und ohne PIN; die PIN wird für die Freigabe erneut abgefragt. Der Stand der Bankverbindung (Parameter der Bank, TAN-Verfahren, Konten) liegt verschlüsselt am Bankzugang. |
| LL-6 | **Rückmeldungen:** höchstens 30 je Vorgang, Text auf 200 Zeichen gekürzt, Ziffernfolgen ab fünf Stellen durch „…“ ersetzt (damit keine Kontonummern oder Referenzen gespeichert werden). |
| LL-7 | **photoTAN-Grafik:** nur PNG, JPEG oder GIF bis 512 KB, nur für die Person des Bankzugangs und nur solange der Vorgang offen ist; danach gelöscht. |
| LL-8 | **Kontostand laut Bank:** wird auch gespeichert, wenn der anschließende Import scheitert; die Abweichung wird beim Anzeigen gegen den Stand in VAMIREO.verein am Datum des Banksaldos gerechnet (Probelauf nicht übernommen = Abweichung). Verbindung: HTTPS mit Zertifikatsprüfung, keine Weiterleitungen, Zeitlimit 10 s Aufbau und 60 s Antwort. |

## 6. Version 0.9.2 – Benachrichtigungen per E-Mail, Mitgliederliste als PDF, Hilfe-Verweise: Entscheidungen NB-1 bis NB-4 (entschieden 01.01.2027)

**Stand:** umgesetzt in 0.9.2 (Benutzerhandbuch §1.1, §1.2, §2, §6.4; Administrationshandbuch §8, §13).

| Nr. | Frage | Entscheidung |
|---|---|---|
| NB-1 | Welche Benachrichtigungsarten stehen zur Wahl? | Die vier vorhandenen (Rechnungsentwürfe, Portal-Anträge, Datenübernahme-Protokoll, E-Mail-Versand fehlgeschlagen) und drei neue: Mahnvorschläge liegen vor (höchstens einmal je Tag), Einträge in der Löschliste sind fällig (höchstens einmal je Monat), Rechnungs- oder Mahnentwurf wartet auf Freigabe. Je Art „auch per E-Mail“, Voreinstellung aus. |
| NB-2 | Inhalt und Zeitpunkt der E-Mail | Sofort über die Ausgangswarteschlange, an die E-Mail-Adresse des Benutzerkontos (ohne Adresse nur die Glocke); Betreff „[Verein] Neuer Hinweis: Art“, Text wie in der Glocke und Link zur Seite; keine Namen von Mitgliedern, keine Beträge, keine Bankdaten; Vorlage unter sys → E-Mail-Vorlagen änderbar. |
| NB-3 | Aufbau der Mitgliederliste als PDF | Eingestellte Spalten in derselben Reihenfolge, A4 quer, Filter und Sortierung wie auf dem Bildschirm, Kopf mit Logo, Titel, Filterbeschreibung, Stand und Anzahl, Seitenzahlen; „Auswahl“ oder „gefilterte Liste“ wie beim CSV-Export; bis 5.000 Einträge; Recht `members.export`; jeder Abruf im Audit-Protokoll. |
| NB-4 | Hilfe-Verweise „?“ | „?“ neben dem Titel jeder Hauptseite, öffnet den passenden Abschnitt des Benutzerhandbuchs (sys-Seiten: Administrationshandbuch) in einem neuen Tab; ein Test prüft, dass jeder Verweis auf einen vorhandenen Abschnitt zeigt. |

## 7. Version 0.9.3 – Löschliste für Buchhaltungsunterlagen: Entscheidungen LB-1 bis LB-4 (entschieden 02.01.2027)

| Nr. | Frage | Entscheidung des Vereins |
|---|---|---|
| LB-1 | Einheit in der Löschliste | **Ein Eintrag je Kalenderjahr** („Buchhaltungsunterlagen 2027“) mit Anzahlen je Art; Vorschlag und Freigabe durch zwei Personen, Zurückstellen wie bisher. Unterlagen von Förderprojekten mit späterem „Aufbewahren bis“ werden ausgelassen und später eigens fällig. |
| LB-2 | Verknüpfung zum Kontakt | **Wird entfernt.** Rechnungen, Umsätze und Schreiben stehen danach ohne Kontakt („anonymisiert“); Name, Anschrift, IBAN, Verwendungszweck und Dateien werden gelöscht. Betrag, Datum, Nummer, Beitragsart und Klassifikation bleiben für Auswertungen. |
| LB-3 | Fristen für Mahnschreiben und Zuwendungsbestätigungen | **Mahnschreiben 8 Jahre**, **Doppel der Zuwendungsbestätigungen 10 Jahre**, jeweils ab Ende des Kalenderjahres des Schreibens. Keine Rechtsberatung; der Verein klärt die Fristen bei Bedarf selbst. |
| LB-4 | Jahresabschlüsse nach 10 Jahren | **Nichts löschen:** Abschluss, Sperre und Salden enthalten keine Personendaten und bleiben dauerhaft; im Löschkonzept vermerkt. |

**Umgesetzt in 0.9.3.** Festlegungen bei der Umsetzung (vom Verein bestätigt am 02.01.2027, OE-51):

| Nr. | Festlegung |
|---|---|
| RR-1 | **Zuordnung zum Jahr:** Rechnungen nach Rechnungsdatum, Kontoumsätze nach Buchungstag, Kontoauszug-Importe nach dem Tag des Imports, Belege nach dem Ende ihrer am Beleg angezeigten Aufbewahrungsfrist, Lastschriftstapel nach Einzugstermin, Mahnschreiben nach Briefdatum (Entwürfe nach Anlage), Zuwendungen nach dem Tag der Zuwendung, Bestätigungen nach ihrem Jahr. Erfasst werden nur abgeschlossene Unterlagen: festgeschriebene, stornierte und verworfene Rechnungen; gebuchte und stornierte Lastschriftstapel; freigegebene und verworfene Mahnschreiben; freigegebene, stornierte und verworfene Bestätigungen. |
| RR-2 | **Sperren eines Jahres:** Rechnungsentwürfe des Jahres, festgeschriebene Rechnungen mit offenem Betrag, nicht festgeschriebene Buchungen, nicht abgeschlossene Lastschriftstapel (vorbereitet, freigegeben, an die Bank übergeben), Mahnungsentwürfe und – nur für den 10-Jahres-Teil – Entwürfe von Zuwendungsbestätigungen. Jede Sperre nennt Anzahl und was zu tun ist. |
| RR-3 | **Zwei Fälligkeiten je Jahr:** Der Jahreseintrag erscheint nach 8 Jahren mit allen Unterlagen außer Zuwendungen und Bestätigungen und nach 10 Jahren ein zweites Mal für diese; jedes Mal mit eigener Freigabe. |
| RR-4 | **Förderprojekte:** Umsätze mit einer Teilposition in einem Projekt, dessen „Aufbewahren bis“ noch nicht erreicht ist, ihre verknüpften Belege und Kontoauszug-Importe sowie die Projektunterlagen bleiben; sie erscheinen nach Ablauf im Eintrag ihres ursprünglichen Jahres. |
| RR-5 | **Umfang:** Gelöscht werden Dateien (Rechnungs-PDF, E-Rechnung, Belegdateien, Kontoauszug-Originale, Lastschriftdateien, PDFs von Mahnungen und Bestätigungen), die E-Mails zu Rechnungen, Mahnungen und Bestätigungen, Empfängeradressen im Versandprotokoll, Namen, Anschriften, IBAN (auch maskiert), Verwendungszwecke, Buchungstexte, Bemerkungen und Zwecke; Begründungen (Storno, Ausgleich, Stundung, Korrektur) lauten danach „Bereinigt nach dem Löschkonzept“, Dateinamen „(gelöscht)“. Bereinigte Rechnungen, Mahnschreiben und Bestätigungen lassen sich nicht mehr öffnen, bereinigte Belege zeigen „Datei gelöscht“; alle zählen weiter in den Auswertungen. Das Audit-Protokoll enthält nur die Anzahlen. |
| RR-6 | **Schutz in der Datenbank:** Die Trigger für festgeschriebene Unterlagen bleiben; nur die Freigabe in der Löschliste schaltet sie in ihrer eigenen Transaktion ab. Dateien werden erst nach erfolgreichem Abschluss aus der Ablage entfernt; scheitert die Freigabe, bleibt alles unverändert. |

## 8. Version 0.9.4 – Kurzanleitungen, Übungsinstallation, Abnahmeunterlagen: Entscheidungen AB-1 bis AB-4 (entschieden 02.01.2027)

| Nr. | Frage | Entscheidung des Vereins |
|---|---|---|
| AB-1 | Kurzanleitungen je Rolle | **Im Handbuch, mit Bildschirmfotos:** neues Kapitel „Kurzanleitungen“ im Benutzerhandbuch (Administration im Administrationshandbuch), je Rolle typische Aufgaben Schritt für Schritt mit Verweis auf die ausführlichen Abschnitte; Bildschirmfotos nur mit erfundenen Daten, per Skript (Playwright) erzeugt (TA-H08). |
| AB-2 | Übungsinstallation | **Eigene Installation:** Ein Skript legt eine getrennte Installation an (eigener Name, Port, Datenbank) und füllt sie mit erfundenen Daten. Jede Seite, jedes PDF und jede E-Mail trägt „ÜBUNG – erfundene Daten“; E-Mails gehen nicht hinaus, Bankabruf nur als Simulation. Das Skript verweigert den Lauf, wenn die Datenbank schon Daten enthält. |
| AB-3 | Umfang der Übungsdaten | **Mittel, ein Jahr:** etwa 60 erfundene Mitglieder und Kontakte (Familien, Minderjährige, Ausgetretene), Beiträge mit Lastschrift und Überweisung, ein abgerechnetes Jahr mit Rechnungen, Zahlungen, einer Rücklastschrift und offenen Posten, Kasse und Bankkonto mit Umsätzen, Buchungen, Belegen, einer Spende und einem Förderprojekt. |
| AB-4 | Abnahmeunterlagen | **Druckbare Dokumente:** `docs/ABNAHME_1.0.md` (Abnahmeprotokoll mit AT-01 bis AT-15, offenen Punkten und Definition of Done) und `docs/GERAETETEST.md` (Checkliste je Gerät und Browser, Drucktest für Briefe und Etiketten); Bereinigung der Anforderungsmatrix. |

### 8.1 Festlegungen der Umsetzung ÜB-1 bis ÜB-6 (offen – bitte bestätigen, OE-53)

| Nr. | Festlegung |
|---|---|
| ÜB-1 | **Übungsmodus:** `VEREIN_TRAINING_MODE=true` kennzeichnet jede Seite (rotes Band, „ÜBUNG –“ im Tab) und das Portal. Jedes PDF erhält beim Herunterladen auf jeder Seite das Band „ÜBUNG – erfundene Daten – kein gültiges Dokument“ und ein großes „ÜBUNG“; archivierte Dateien bleiben unverändert. E-Mails entstehen mit „[ÜBUNG]“ im Betreff, werden aber nie an den Mailserver übergeben (Stand „ausstehend“); der Test unter sys → E-Mail-Versand ist gesperrt. FinTS ist aus, Lastschriftdateien heißen `UEBUNG-NICHT-EINREICHEN-…`. |
| ÜB-2 | **Übungsinstallation:** `scripts/uebung.sh` mit eigenem Compose-Projekt `vamireo-verein-uebung`, `.env.uebung`, `secrets-uebung/`, Port 8491; Bankabruf-Simulation an. Das Skript verweigert den Start, wenn die Konfiguration nicht auf das Übungsprojekt, eigene Secrets und den Übungsmodus zeigt. Aktualisieren heißt entfernen und neu anlegen; Übungsdaten werden nicht gesichert. |
| ÜB-3 | **Übungskonten:** je Standardrolle außer der Administration ein Konto `uebung.…`, dazu `uebung.vorstand` und `uebung.vorstand2` (Rolle „Übung Vorstand“: Löschliste, Auskunft, Abrechnungs- und Buchhaltungseinstellungen, Wiederöffnen). Alle mit demselben zufälligen Passwort (`secrets-uebung/uebung_passwort`) und ohne zweiten Faktor; `uebung.admin` richtet den zweiten Faktor wie jede Administration ein. |
| ÜB-4 | **Übungsdaten:** erfundener Verein „Übungsverein Musterstadt e. V.“, Namen aus Baumnamen, Bankleitzahl 37040044 mit prüfziffernrichtigen IBAN, Gläubiger-ID DE98ZZZ09999999999. Das Vorjahr ist abgerechnet und bezahlt bis auf offene Posten und Mahnvorschläge; das laufende Jahr ist noch nicht abgerechnet (zum Üben). Vorgänge des Vorjahres laufen über die fachlichen Dienste mit simuliertem Tag; Zeitstempel wie „angelegt am“ tragen die tatsächliche Zeit. Das Füllen wird verweigert ohne Übungsmodus oder wenn Fachdaten oder Übungskonten schon vorhanden sind. Belege nur, wenn die Virenprüfung bereit ist. |
| ÜB-5 | **Bildschirmfotos:** neun Fotos für die fachlichen Rollen (1280 × 800), erzeugt mit `npm run screenshots` gegen eine Übungsinstallation; das Skript bricht ab, wenn die Seite nicht als „ÜBUNG“ gekennzeichnet ist. Die Kurzanleitung Administration hat kein Foto (Anmeldung mit zweitem Faktor). Das Handbuch zeigt nur Bilder aus `docs/bilder`. |
| ÜB-6 | **Bereinigung der Matrix:** veraltete Stände korrigiert, Abnahmen beim Verein und freigegebene Abweichungen getrennt ausgewiesen. Echte Lücken zu MUSS-Anforderungen (L1 bis L9 in `ABNAHME_1.0.md`) bleiben „teilweise“, bis der Verein je Punkt „vor 1.0 umsetzen“ oder „Abweichung freigeben“ entscheidet. |
