# Pflichtenheft – VAMIREO.verein

**Fassung:** 0.1 · 21.12.2026  
**Adressat:** Claude Code  
**Projektziel:** Eigenständige, selbst gehostete Vereinsverwaltung als Nachfolger von WISO MeinVerein Desktop  
**Status:** Fachlicher Entwurf zur Umsetzung und Abstimmung; keine Produktivfreigabe

## 1. Auftrag und Vorgehensweise

Entwickle VAMIREO.verein als eigenständige Anwendung der VAMIREO-Familie für eingetragene Vereine, insbesondere für die Mitgliederverwaltung, Beitragsabrechnung, Vereinsfinanzen und nachvollziehbare Mittelverwendung bei Förderprojekten. Die Software soll den täglichen Betrieb ohne WISO MeinVerein Desktop ermöglichen. Orientiere dich am funktionalen Umfang üblicher Vereinsverwaltungen, aber entwickle eine eigene Oberfläche im VAMIREO-Design.

Die Kennungen V-[Bereich]-[Nummer] sind dauerhaft beizubehalten. **MUSS** = Voraussetzung für die Abnahme von Version 1.0; **SOLL** = bevorzugte Umsetzung, Abweichung dokumentieren; **KANN** = spätere Ausbaustufe, keine Blockade von 1.0. Vorschläge in diesem Entwurf, die über die expliziten Anforderungen des Auftraggebers hinausgehen, sind im Entscheidungsprotokoll zu bestätigen.

- V-G-01 (MUSS): Vor Entwicklungsbeginn die aktuelle technische Systemvorgabe lesen: https://github.com/tomi-w80/VAMIREO.sys/blob/main/TECHNISCHE_ANFORDERUNGEN_VAMIREO.md (beim Entwurf eingesehen: Fassung 1.3 vom 11.12.2026, Blob e81d45b5ffa3be7b1eac20013cd24661c251bf10). Sie ist verbindlich und darf nicht kopiert oder durch dieses Pflichtenheft ersetzt werden.
- V-G-02 (MUSS): Eigenes Repository, vorgeschlagener Name `tomi-w80/VAMIREO.verein`. Vor Anlage bzw. Änderungen vorhandenes Repository und Stand prüfen. In `CLAUDE.md` und Anforderungsmatrix auf VAMIREO.sys verweisen. Die jeweils aktuelle Vorlage nach Maßgabe der Systemvorgabe übernehmen; keine zweite Implementierung der Grundausstattung ohne begründete ADR.
- V-G-03 (MUSS): Arbeitsphasen mit funktionsfähigen, getesteten Zwischenständen; keine unimplementierten Menüpunkte, kein fingiertes Onlinebanking, keine Datenverlustmigrationen. Fachliche und technische Anforderungsmatrix, Testreport, Handbücher und Changelog fortführen. Keine Änderungen anderer VAMIREO-Repositories ohne Freigabe.
- V-G-04 (MUSS): Selbst gehostet und eigenständig lauffähig. Technische Abweichungen für Banking (z. B. zusätzlicher Java-Dienst und gezielte Kommunikation mit Banken) vor Umsetzung dokumentieren und freigeben lassen. Die Bankanbindung ist eine ausdrücklich gewollte externe Fachschnittstelle, kein Cloud-Zwang für die übrige Anwendung.
- V-G-05 (MUSS): Bestehende Software erst nach erfolgreicher Datenübernahme, Abstimmung der Salden, Beitragsläufen im Test und Abnahme der produktiven Bankzugänge ablösen.

## 2. Oberfläche, Organisation und Rollen

V-UI-01 (MUSS): VAMIREO-Schale mit Anwendungsreiter **verein** und **sys**, austauschbarem Vereinslogo, Organisationsname, Benachrichtigungen, Profil und Benutzereinstellungen. Responsive Web/PWA, Hell-/Dunkelmodus gemäß VAMIREO.sys. Eigene Navigationsfarbe (Vorschlag: dunkles Violett, Kontrastprüfung und Freigabe erforderlich).

V-UI-02 (MUSS): Navigation (fachliche Rechte steuern Sichtbarkeit):
- Übersicht: Dashboard, Aufgaben, anstehende Beiträge.
- Mitglieder: Mitgliederliste, Kontakte, Anträge, Gruppen, Mitgliederstatistik.
- Beiträge: Beitragssätze und Textbausteine, Zuordnungen, Abrechnungsläufe, Rechnungen, offene Posten, SEPA-Mandate und Einzüge.
- Finanzen: Konten, Bankabruf, Umsätze/Buchungen, Belege, Kontoauszüge, Kasse, Spenden.
- Auswertungen: Einnahmen/Ausgaben, Kategorien, Kosten-/Erlösarten, Verwendung, Fördermittelnachweise, Jahresübersicht.
- Stammdaten: Kategorien, Kosten-/Erlösarten, Verwendungen, Förderprojekte (je nach Berechtigung).
- Sys: vollständige Pflichtgliederung aus VAMIREO.sys; zusätzliche Gruppe „Vereinseinstellungen“ mit Rechnungsparametern, Banking-Konfiguration, Importprofilen, Portal-Konfiguration; ausschließlich administrative Einstellungen in Sys, operative Finanzen im Fachbereich.

V-UI-03 (SOLL): Dashboard zeigt aktive Mitglieder zum Stichtag, anstehende Ein-/Austritte, offene Beitragsforderungen, geplante Lastschriften, Kontosalden mit Aktualisierungsdatum, Einnahmen/Ausgaben, nicht zugeordnete Umsätze, fehlende Belege und offene Anträge. Kennzahlen sind anklickbar und führen zur gefilterten Liste.

V-R-01 (MUSS): Organisationsstammdaten gemäß Sys erweitern um Vereinsregisternummer, Registergericht, vertretungsberechtigte Personen, Steuer-/USt-Daten soweit vorhanden, Freistellungsdaten, SEPA-Gläubiger-ID, Brief-/Rechnungskopf, bevorzugtes Vereinskonto, Geschäftsjahr und Rechnungsnummernkreis. Vertrauliche Einstellungen nur mit entsprechendem Recht. Ein Verein pro Installation als Ausgangspunkt; mehrere Konten je Verein.

V-R-02 (MUSS): Rollen mit granularen, serverseitig geprüften Rechten für Mitgliederverwaltung, Vorstand (Genehmigungen und Auswertungen), Schatzmeister (Finanzen, Abrechnung), Buchungsbearbeitung, Bankzugang/Abruf, Zahlungsfreigabe, Kassenprüfung (lesend, einschließlich Nachweisen), Portal-Antragsbearbeitung und lokale Systemadministration. Sys-Admin hat nicht automatisch fachliche Rechte und darf sich diese nicht selbst geben. Keine Rechtevergabe aus AD-Gruppen. Fachliche Benutzer müssen auch ohne vorhandenes AD betreibbar sein (lokale Konten gemäß Systemvorgabe). Export, Bankzugriff, Storno, Abschluss und Freigaben sind eigene Rechte.

V-R-03 (MUSS): Externe Portalidentitäten strikt von internen Benutzerkonten, Sys und AD trennen. Keine Mitgliederdaten durch Erraten von IDs abrufbar. Zugriff auf Dokumente und Finanzdaten objektbezogen und serverseitig prüfen.

## 3. Migration von WISO MeinVerein Desktop

V-I-01 (MUSS): Eigener Importassistent mit Profil „WISO MeinVerein Desktop – Mitgliederstammdaten“. Das folgende vollständige Kopfzeilenformat ist exakt zu unterstützen; getrennt durch Semikolon, doppelte Anführungszeichen. Die gleiche Datei muss wieder exportierbar sein (WISO-kompatibles Profil).

```csv
"DBINDEX";"ART";"NUMMER";"ANREDE";"TITEL";"NACHNAMEFIRMA";"VORNAME";"ZUSATZ";"STRASSE";"LAND";"PLZ";"ORT";"TELEFON1";"TELEFON2";"FAX";"MOBILTELEFON";"EMAIL";"WEBSEITE";"DEBITORENNUMMER";"INDIVIDUELL1";"INDIVIDUELL2";"INDIVIDUELL3";"INDIVIDUELL4";"INDIVIDUELL5";"INDIVIDUELL6";"INDIVIDUELL7";"INDIVIDUELL8";"INDIVIDUELL9";"INDIVIDUELL10";"INDIVIDUELL11";"INDIVIDUELL12";"INDIVIDUELL13";"INDIVIDUELL14";"INDIVIDUELL15";"INDIVIDUELL16";"INDIVIDUELL17";"INDIVIDUELL18";"INDIVIDUELL19";"INDIVIDUELL20";"GEBURTSTAG";"FAMILIENSTATUS";"EINTRITTSDATUM";"AUSTRITTSDATUM";"AKTIVVON";"AKTIVBIS";"ANSPRECHPARTNER ANREDE";"ANSPRECHPARTNER TITEL";"ANSPRECHPARTNER NACHNAME";"ANSPRECHPARTNER VORNAME";"ANSPRECHPARTNER POSITION";"ANSPRECHPARTNER TELEFON1";"ANSPRECHPARTNER TELEFON2";"ANSPRECHPARTNER FAX";"ANSPRECHPARTNER MOBILTELEFON";"ANSPRECHPARTNER EMAIL"
```

V-I-02 (MUSS): Feldzuordnung und Validierung:

| Quellspalten | Zielfelder / Verarbeitung |
|---|---|
| DBINDEX | Unveränderliche externe WISO-ID im Importprofil; nicht Primärschlüssel der neuen Anwendung |
| ART | Originalwert erhalten, Zuordnung zur Personen-/Kontaktart über konfigurierbares Mapping |
| NUMMER, DEBITORENNUMMER | Mitglieds-/Kontaktnummer, Debitorennummer; getrennt, als Zeichenketten |
| ANREDE, TITEL, NACHNAMEFIRMA, VORNAME, ZUSATZ | Alle Namensfelder, Nachname bzw. Firmen-/Organisationsname |
| STRASSE, LAND, PLZ, ORT | Anschrift; PLZ als Zeichenkette, keine führenden Nullen verlieren |
| TELEFON1, TELEFON2, FAX, MOBILTELEFON, EMAIL, WEBSEITE | Kontaktfelder einzeln erhalten |
| INDIVIDUELL1 bis INDIVIDUELL20 | 20 einzeln konfigurierbare Zusatzfelder; zunächst verlustfrei als Text übernehmen |
| GEBURTSTAG, FAMILIENSTATUS | Geburtsdatum, Familienstatus |
| EINTRITTSDATUM, AUSTRITTSDATUM, AKTIVVON, AKTIVBIS | Vier getrennte Datumsfelder; Statusberechnung erst nach bestätigter WISO-Semantik |
| ANSPRECHPARTNER ANREDE, TITEL, NACHNAME, VORNAME, POSITION, TELEFON1, TELEFON2, FAX, MOBILTELEFON, EMAIL (jeweils Präfix ANSPRECHPARTNER) | Verknüpfte Ansprechpartnerdaten, auch bei Firmen/Familien |

V-I-03 (MUSS): UTF-8 inkl. BOM, Windows-1252/ISO-8859-1 als wählbare Alternativen; CRLF/LF, leere Werte, Anführungszeichen in Feldern, Umlaute und mehrzeilige Inhalte sicher behandeln. Datumsprofile DD.MM.YYYY und ISO, Dezimalkomma bei Finanzimporten. Vorschau, Spaltenmapping, Warnung über unbekannte/fehlende Felder, zeilenbezogene Fehler. Keine stillen Konvertierungen oder Verluste. Rein lesender Probelauf vor Schreibvorgang.

V-I-04 (MUSS): Deduplizierung primär anhand Quelle + DBINDEX, falls vorhanden; Nummer sekundär nach Bestätigung. E-Mail/Name sind nur Hinweise, keine automatische Zusammenführung. Bei bestehendem Ziel Datensatzvergleich und expliziter Modus (überspringen/aktualisieren/überprüfen). Import atomar bzw. nachvollziehbar in freigegebenen Teilmengen, Import-ID, Zeit, Ergebnisbericht, Anzahl erstellt/aktualisiert/übersprungen/fehlerhaft. Wiederholter identischer Import erzeugt keine Dubletten. Fehlerbericht exportierbar; Quelldateien geschützt und nach Löschkonzept aufgehoben. Sicherung vor produktivem Import.

V-I-05 (MUSS): Erweiterbarer CSV-Assistent für Bankverbindungen/Mandate, Beitragssätze, Beitragszuordnungen, Konten, historische Bankumsätze/Buchungen, Zuordnungen, offene Forderungen und Kontakte. Die oben genannte Stammdatendatei enthält keine IBAN und keine Beitragssätze: diese Daten können nicht daraus rekonstruiert werden. Für jedes weitere WISO-Format anonymisierten Originalexport beim Auftraggeber anfordern, Mapping und Abnahmedatensatz erstellen. Keine Annahmen über nicht vorliegende Spalten. Historische Rechnungen/Belege via Dateiimport und Zuordnung übernehmen, wo exportierbar; sonst schreibgeschütztes Altarchiv im Migrationsplan.

V-I-06 (MUSS): Stichtagsmigration: aktiver/inaktiver Bestand, Anzahl und Stichprobe aller Felder, gültige Mandate, fällige/offene Beiträge, historische Belege soweit verfügbar, Kontostartbestände und Salden gegen WISO und Bankauszüge abstimmen. Doppelabrechnung und Doppelimport nach Umstieg verhindern. CSV-Export mit dokumentiertem Schutz vor Tabellenkalkulations-Formel-Injektion; separater zugriffsgeschützter Rohdatenaustausch, falls für verlustfreien WISO-Rundlauf nötig.

## 4. Mitgliederverwaltung

V-M-01 (MUSS): Mitgliederliste mit Suche, Sortierung, konfigurierbaren Spalten, Filtern für Status (aktiv, zukünftig, ausgetreten, archiviert), Gruppen, Beitragsart, Zahlweise, fehlende Daten, Geburtstage und Eintrittsdatum. Massenauswahl und berechtigungsgesteuerter CSV-/PDF-Export, keine unbeabsichtigte Änderung.

V-M-02 (MUSS): Mitgliedsmaske mit allen unter 3 genannten Feldern. Reiter:
1. Stammdaten (Person/Firma, Nummer, Anschrift, Kommunikation, Zusatz, Debitor).
2. Mitgliedschaft (Eintritt, Austritt, aktiv von/bis, Status, Gruppen/Funktionen, Notizen).
3. Ansprechpartner (alle zehn Felder; optional mehrere Kontakte und primärer Ansprechpartner).
4. Zusatzfelder (INDIVIDUELL1–20; Beschriftung, Typ Text/Datum/Zahl/Auswahl/Ja-Nein, Pflichtstatus; original importierter Wert erhalten und Typwechsel validieren).
5. Beiträge (gültige, vergangene, zukünftige Tarifzuordnungen, Zahlweise und Fälligkeiten).
6. Bankverbindungen und SEPA-Mandate (IBAN, BIC, Kontoinhaber, Bankname, Lastschrift ja/nein, Gültigkeit; mehrere Verbindungen historisierbar).
7. Finanzen (Rechnungen, offene Beträge, Zahlungen, Gutschriften).
8. Dokumente (Antrag, Schriftverkehr, Mandate, weitere Anlagen) und Änderungshistorie.

V-M-03 (MUSS): Mitgliedsnummer eindeutig, automatisch nach konfigurierbarem Nummernkreis vergebbar oder kontrolliert übernommen. Historisch verwendete Nummern nicht wiederverwenden. Mitglieder und Nichtmitglied-Kontakte unterscheiden (Spender, Lieferanten, Sponsoren etc.). Archivierung statt Löschung verbuchter Mitglieder; Lösch-/Anonymisierungsregeln beachten.

V-M-04 (SOLL): Gruppen, Abteilungen, Familien-/Haushaltsbeziehungen, Funktionen im Verein, Ehrungen und Mitgliedsjubiläen. Bei Minderjährigen Vertretung/Ansprechpartner und erforderliche Zustimmung abbilden. Beziehungen nicht aus Nachnamen erraten.
V-M-05 (SOLL): Serienbriefe/PDF, Rundmails über zentralen VAMIREO-Maildienst, Verteiler aus Filtern/Gruppen, postalische Adresslisten und Geburtstagslisten. Empfänger vor Versand prüfen und E-Mail-Adressen nicht gegenseitig offenlegen; Kommunikationspräferenzen sowie Rechtsgrundlage beachten.

## 5. Beiträge, Abrechnung und Rechnungen

V-B-01 (MUSS): Beitragstarife zentral getrennt von Mitgliedern pflegen: Tarifcode, Bezeichnung, Beschreibung, Betragsart (fest/individuell vereinbart/beitragsfrei), Betrag in EUR, Zahlungsrhythmus (monatlich, quartalsweise, halbjährlich, jährlich, einmalig), Abrechnungsstichtag/Fälligkeit, Zahlungsart, gültig von/bis, Steuer-/Dokumenttyp, Kategorie, Kosten-/Erlösart und Verwendung, zugeordnete Textbausteine. Keine rückwirkende Änderung bereits abgerechneter Zeiträume; Tarifversionen historisieren. Beispiel: Förderbeitrag 30 EUR jährlich, ermäßigter Beitrag 15 EUR jährlich, freiwillig höherer individueller Beitrag.

V-B-02 (MUSS): Tarifzuordnung mit Gültigkeitsbeginn/-ende pro Mitglied. Mehrere verschiedene Zusatzbeiträge möglich; keine zeitlich überlappenden Zuordnungen desselben Beitragszwecks ohne explizite Ausnahme. Individueller Betrag mit Begründung und Gültigkeit; Standardtarif nicht überschreiben. Änderungen in der Zukunft vormerken (z. B. Tarif A bis 31.12.2026, Tarif B ab 01.01.2027). Stichtagsansicht und historische Abrechnung reproduzierbar.

V-B-03 (MUSS): Textbausteine je Tarif und Tarifversion, z. B. Rechnungstitel, Positionsbezeichnung, Einleitung, Schlusssatz, Zahlungs-/Lastschrifthinweis. Sichere Platzhalter (Mitgliedsnummer, Name, Zeitraum von/bis, Tarif, Betrag, Rechnungsnummer, Fälligkeit, Vereinsname, IBAN des Vereins, Mandatsreferenz). Vorschau mit fiktiven Daten; fehlerhafte/unbekannte Platzhalter blockieren Freigabe; keine Ausführung von Template-Code. Erstellte Rechnung speichert Text und Stammdaten als Snapshot.

V-B-04 (MUSS): Abrechnungslauf manuell sowie planbar (Celery beat/worker). Zeitraum, Stichtag, Mitgliederfilter, Tarif, Zahlart, geplantes Rechnungsdatum und Fälligkeit auswählbar. Vorschau zeigt je Mitglied Positionen, Summe, fehlende Pflichtdaten, Ausnahmen und bereits abgerechnete Perioden. Automatische Erstellung nach eingerichteter Regel; initial Freigabe vor endgültiger Festschreibung/Versand als sicherer Standard, Automatik konfigurierbar. Getrennte Freigabe des Bankauftrags. Jede Forderung höchstens einmal je Mitglied/Tarifzuordnung/Abrechnungsperiode; Datenbankschutz auch bei Parallelität/Wiederholung. Nach Austritt keine unberechtigten Folgeforderungen. Regel für unterjährigen Ein-/Austritt und Tarifwechsel (voller Zeitraum, zeitanteilig, nächste Periode) vor Produktivbetrieb je Tarif bestätigen. Bei teilweiser Abrechnung keine Periodenüberlappung.

V-B-05 (MUSS): Rechnungswesen mit eindeutigen fortlaufenden Nummern, Empfänger-/Vereinsdaten, Ausstellungsdatum, Leistungs-/Beitragszeitraum, Positionen, Betrag, Steuerstatus, Zahlungsziel, Zahlweg und Zahlungsreferenz. PDF-Ansicht im Vereinsdesign; strukturierte E-Rechnungen in XRechnung (XML) und ZUGFeRD EN-16931-Profil (PDF/A-3 mit XML) für passende Rechnungsvorgänge erzeugen. Aktuelle Standardversionen, validierendes Schema/Schematron und gepflegte lokale Bibliotheken mit GPL-Kompatibilität verwenden. Pflichtfelder inkl. ggf. elektronischer Adressen und Steuerdaten prüfen, keine künstlichen Steuernummern erzeugen. PDF allein ist keine strukturierte E-Rechnung. XML und Sichtdokument müssen inhaltlich übereinstimmen, Originaldateien und Validierungsreport archivieren. Eingangs-E-Rechnungen als Original aufnehmen, sicher visualisieren und als Beleg zuordnen.

**Fachliche Abgrenzung:** Beitragsanforderungen im nichtunternehmerischen Bereich eines Vereins und umsatzsteuerliche Rechnungen sind unterschiedliche Sachverhalte. E-Rechnungsfähigkeit ist eine Produktanforderung, keine Behauptung, dass jeder Mitgliedsbeitrag der gesetzlichen E-Rechnungspflicht unterliegt. Je Tarif zulässigen Dokumenttyp und Steuerbehandlung mit Auftraggeber/Steuerberatung definieren. Keine pauschale Umsatzsteuerautomatik. Quelle: BMF, FAQ E-Rechnung, Frage 5 (https://www.bundesfinanzministerium.de/Content/DE/FAQ/e-rechnung.html).

V-B-06 (MUSS): Status Entwurf, freigegeben/gestellt, teilweise bezahlt, bezahlt, überfällig, storniert; Versandstatus separat. Offene-Posten-Liste mit Aging, Teilzahlung, Überzahlung, Rücklastschrift, manuellem Ausgleich mit Begründung und Verrechnung. Festgeschriebene Rechnungen nicht überschreiben; Korrektur mittels Storno-/Korrekturdokument mit Verweis. E-Mail einzeln/als Lauf via Sys-Mailwarteschlange, Download/Druck, Zustellfehler und Wiederholung ohne neue Rechnung. Keine Mehrfachsendung durch Job-Retry.

V-B-07 (SOLL): Zahlungserinnerungen und Mahnungen mit konfigurierbaren Fristen/Vorlagen; Vorschau und Freigabe; keine automatische Mahnung bei ungeklärtem Zahlungseingang oder genehmigter Stundung. Individuelle Stundung, Erlass und Ausbuchung erlauben, protokolliert und berechtigt.

## 6. Bankkonten, FinTS, TAN und SEPA-Lastschriften

V-F-01 (MUSS): Mehrere Vereinskonten (Bank, IBAN, BIC, Kontoname, Währung, Anfangssaldo, Anfangsdatum, aktiv/inaktiv). Getrennte Konto- und Bankzugangsdaten; mehrere berechtigte Personen können eigene Zugänge verwenden. Bankkonten nur für Berechtigte; Kontostände mit Abrufzeitpunkt; manuelle Kasse als gesonderter Kontotyp, nicht als fiktiver Bankumsatz.

V-F-02 (MUSS): FinTS/HBCI-PIN/TAN-Anbindung für **Harzer Volksbank eG** und **Harzsparkasse**. Umsätze, Salden, verfügbare Konten, bankseitige TAN-Verfahren und Medien ermitteln. Kein Screen-Scraping, kein automatisches Umgehen von TAN oder Nachahmen bankseitiger Freigabe. Bankdaten und FinTS-Endpunkte aus vertrauenswürdigen aktuellen Quellen, bankseitige Unterstützung und Freischaltung verifizieren. Bankabfragen unabhängig je Zugang; Benutzereingriffe bei erforderlicher Freigabe.

V-F-03 (MUSS): Architektur-Spike vor Umsetzung. Prüfe [HBCI4Java](https://github.com/hbci4j/hbci4java) (FinTS-Bibliothek, Basis von Hibiscus) als bevorzugten Kandidaten, alternativ geeignete selbst gehostete Bibliothek bzw. [Hibiscus Server](https://github.com/willuhn/hibiscus.server). Prüfe Pflegezustand, Lizenz im konkreten Release und transitive Abhängigkeiten, FinTS-Produktregistrierung/Produkt-ID, unterstützte Bankdialoge, CAMT, TAN und Lastschriften. GPL-v3-Kompatibilität nach TA-G11 muss ausdrücklich nachgewiesen sein; bei Unklarheit keine Übernahme von Quellcode. Erwäge internen Java-Adapter als Compose-Dienst, Zugriff ausschließlich vom Backend; weder API noch Datenbank des Banking-Dienstes öffentlich. Backend bleibt Python/FastAPI. Entscheidung in ADR begründen; nur notwendiger TLS-Egress zu verifizierten Bankzielen.

V-F-04 (MUSS): Bankabruf als Zustandsmaschine: Verbindung einrichten → initial synchronisieren → Konto wählen → Abrufdatum/Zeitraum → ggf. TAN-Challenge → autorisierte Freigabe → Abschluss/Fehler. Bei bankseitiger Unterstützung Entkopplung (Freigabe per SecureGo plus bzw. pushTAN-App mit begrenztem Polling), alternativ Sm@rt-TAN photo/chipTAN mit bankseitig bereitgestellter Challenge und manueller TAN-Eingabe. Welche Varianten tatsächlich auf dem konkreten Vereinskonto funktionieren, prüfen; keine Garantie aufgrund allgemeiner Bankproduktbeschreibung. Keine TAN speichern, loggen oder per E-Mail übermitteln. PIN bevorzugt nur für aktive Sitzung; etwaige persistente Speicherung nur nach expliziter Freigabe, verschlüsselt, getrennte Schlüsselverwaltung. Abbruch, Timeout, Wiederanlauf, Sperre und Rate-Limits berücksichtigen. Keine unkontrollierten automatischen Wiederholungen mit PIN/TAN. Geplante lesende Abrufe dürfen nur ohne Umgehung bankseitiger Freigabepflichten laufen, ansonsten Benachrichtigung.

V-F-05 (MUSS): Manuelle Dateieinfuhr als unabhängig nutzbare Alternative: CAMT.053, optional CAMT.052/.054 und MT940, bankabhängige CSV-Profile (Spaltenvorschau, Buchungstag, Wertstellung, Betrag, Verwendungszweck, Name/IBAN Gegenpartei, Referenzen). XML ohne externe Entitäten/DTD, Ressourcenlimits. Original sichern, Importzeitpunkt und Dateihash, Konto und Quellen-ID dokumentieren. Dubletten anhand starker Bankreferenz im Konto; falls fehlend, normalisierte Fingerprints mit Kollisionsprüfung; legitime gleichlautende Buchungen nicht automatisch löschen. Vormerkung nicht als gebuchte Zahlung behandeln; bei finalem Umsatz kontrolliert ersetzen/verknüpfen.

V-F-06 (MUSS): SEPA-Basislastschrift: Mandatsreferenz eindeutig, Gläubiger-ID, Schuldner/Kontoinhaber, IBAN/BIC, Erteilung, Nachweis, Status und Gültigkeit, Mandatstyp, Änderungen, Widerruf, letzte Nutzung. Vor Einzug Mandatsgültigkeit, Vorabinformation und vertragliche Fristen prüfen. Lastschriftstapel aus offenen, geeigneten Forderungen mit Fälligkeitsdatum, Gesamtbetrag, Anzahl und Einzelpositionen. Vorschau/Freigabe; gültiger pain.008-Dateiexport für Banksoftware; FinTS-Einreichung als SOLL nach erfolgreichem Banktest ausdrücklich freigegeben. Keine automatische Bankautorisierung durch Beitragserstellung. Status vorbereitet, freigegeben, exportiert/eingereicht, bestätigt, ausgeführt/abgerechnet, abgelehnt/retourniert. Datei bzw. Auftrags-ID, Freigabe und Hash speichern. Vor erneutem Versand unklaren Bankstatus prüfen; niemals blind wiederholen. Zahlung gilt erst aufgrund bestätigtem Umsatz als ausgeglichen. Sammelumsätze mit Stapel und Einzelbeträgen verknüpfen, Rücklastschriften öffnen Forderung wieder. Bankgebühr separat kategorisieren.

V-F-07 (SOLL): Zahlungsausgleichsvorschläge mittels Rechnungsnummer, Mitglieds-/Debitorennummer, Mandatsreferenz, Ende-zu-Ende-ID, Betrag und IBAN. Eindeutigkeit und Teil-/Sammelzahlung behandeln, manuell überprüfbar. Automatische Zuordnung nur nach konfigurierbaren, geprüften Regeln; nie automatisch bei Mehrdeutigkeit. Viele-zu-viele Beziehung Forderungen ↔ Bankumsätze; Zuordnungssummen kontrollieren. Interne Umbuchungen zwischen Vereinskonten verknüpfen, nicht als zusätzlichen Ertrag/Aufwand zählen.

V-F-08 (MUSS): Bankabnahme: Testadapter für CI (explizit „Simulation“), danach jeweils echter autorisierter Umsatzabruf bei Harzer Volksbank und Harzsparkasse inkl. TAN/Freigabe, Dublettenprüfung, Saldenvergleich, Verbindungsabbruch und Wiederanlauf. Kein Test mit echten Kontodaten ohne Freigabe und keine echten Zahlungen im automatisierten Test. Produktregistrierung und Berechtigungen prüfen.

## 7. Buchungen, Kostenstruktur und Aufsplittung

V-K-01 (MUSS): Einnahmen und Ausgaben mit Belegnummer, Konto, Buchungs-/Wertstellungsdatum, Betrag, Gegenpartei, Banktext im Original, eigener Buchungstext, Status, Quellenreferenz, Bearbeiter und Historie. EUR-Beträge als Decimal/feste Nachkommastellen, nie binärer Float. Bankumsatz unverändert erhalten; fachliche Zuordnung separat.

V-K-02 (MUSS): Dreistufige zentrale Klassifikation:
- **Kategorie:** übergeordnete Gruppierung, z. B. Bankgebühren, Betriebskosten, Mitgliedsbeiträge, Spenden, Fördermittel, Projektkosten, Vereinsveranstaltungen. Code, Name, Einnahme/Ausgabe/beides, Gültigkeit.
- **Kosten-/Erlösart:** eindeutig einer Kategorie zugeordnet, z. B. Telefon/Internet, Kontoführung, Mitgliedsbeitrag regulär, zweckgebundene Förderung. Code, Name, Richtung, Gültigkeit.
- **Verwendung:** unterhalb der Kosten-/Erlösart; z. B. Verwaltung, Schulkonzert, Jugendprojekt, Förderung X. Ein gemeinsames Projekt kann für mehrere Kosten-/Erlösarten über getrennte zulässige Verwendungen verknüpft werden; in Auswertungen zusätzlich gemeinsame Projekt-ID nutzbar.
Alle Stammdaten zentral pflegbar, sortierbar, deaktivierbar und historisierbar. Einmal verwendete Werte nicht löschen. Auswahl kaskadierend: Kategorie → Kosten-/Erlösart → zulässige Verwendung. Serverseitig ungültige Kombinationen ablehnen. Vorschlag: „Allgemein“ als bewusst wählbare Verwendung; „noch nicht zugeordnet“ separat kennzeichnen. Historische Umbenennungen nachvollziehbar.

V-K-03 (MUSS): Buchung in beliebig viele fachliche Teilpositionen aufteilen, jede mit Betrag, Kategorie, Kosten-/Erlösart, Verwendung, optionalem Projekt und Kommentar. Centgenaue Summenkontrolle: Summe der vorzeichenkonformen Teilbeträge = Originalbetrag; keine Festschreibung bei Restdifferenz. Ursprünglicher Bankumsatz bleibt einmalig. Report nur auf Teilpositionen aggregieren; Hauptumsatz nicht zusätzlich zählen. Ursprungsbuchung und Teilzeilen in Detailansicht anzeigen. Beispiel: 120 EUR Telekom-Abbuchung → 50 EUR Verwaltung, 40 EUR Projekt A, 30 EUR Projekt B (jeweils Betriebskosten / Telefon-Internet / zugehörige Verwendung). Beträge können einem Beleg bzw. Belegpositionen zugeordnet werden.

V-K-04 (MUSS): Status importiert/offen → teilweise zugeordnet → vollständig zugeordnet → festgeschrieben. Belegstatus separat. Korrekturen an festgeschriebenen Zuordnungen nur nachvollziehbar als Gegenbuchung/Neuzuordnung, keine stille Manipulation. Jahres-/Periodenabschluss mit Abstimmung, Sperre und speziell berechtigter, begründeter Wiederöffnung. Export für Kassenprüfung/Steuerberatung. Fachlicher Buchhaltungsumfang initial Einnahmen-/Ausgabenrechnung; keine Behauptung einer vollständigen doppelten Buchführung oder steuerlichen Konformität ohne gesonderte Abnahme.

V-K-05 (SOLL): Steuerliche Vereinssphären optional pflegbar (ideeller Bereich, Vermögensverwaltung, Zweckbetrieb, wirtschaftlicher Geschäftsbetrieb), getrennt von der dreistufigen Klassifikation. Steuerschlüssel/Umsatzsteuer nur mit abgestimmter Konfiguration. Barkasse mit fortlaufenden Belegen, Anfangs-/Endsaldo und Kassenbericht.

V-K-06 (KANN – spätere Version): Wiederverwendbare Aufteilungsregeln für regelmäßig gleichartige Sammelrechnungen, z. B. Telekom. Kriterien: Gläubiger-ID/IBAN, Gegenpartei, Vertrags-/Kundennummer, Zwecktext, optional Konto. Versionen mit Gültigkeit und Priorität, feste Beträge oder Prozentanteile, nachvollziehbare Cent-Rundung, Restregel. Beispiel: 50/30/20 Prozent auf drei Verwendungen. Bei Betrag außerhalb Toleranz, mehreren passenden Regeln oder geänderten Positionen manuell prüfen. Vorschlag mit Vorschau, keine automatische Festschreibung als Standard; Regel erst nach expliziter Freigabe. Keine rückwirkende Veränderung früherer Zuordnungen.

## 8. Dokumente, Kontoauszüge und Fördermittelnachweis

V-D-01 (MUSS): Beliebig mehrere Dokumente an einer Buchung, optional einzelnen Teilpositionen zuordnen. Mehrfachupload und Drag & Drop, Typ (Rechnung, Lieferschein, Kontoauszug, Zahlungsnachweis, Förderbescheid, Sonstiges), Nummer, Datum, Aussteller, Beschreibung, Originaldatei, Prüfsumme, Größe, MIME-Typ, Uploadzeitpunkt. PDF, XML, übliche Bildformate, optional Office-Dateien gemäß Positivliste. Viren-/MIME-Prüfung, Größenlimits, Downloads nur über autorisierte API, Quarantäne. Originaldatei unverändert, Anzeige ggf. als separate Vorschau. Ein Dokument mehreren Buchungen zuordnen, ohne unnötige physische Kopie. Kein Löschen oder Ersetzen gebundener Originale ohne dokumentierte Korrektur/Retention-Prozess.

V-D-02 (MUSS): Kontoauszüge:
- Import echter Bank-PDF-Kontoauszüge und, soweit vom Bankzugang angeboten, Abruf über vorhandene Bankgeschäftsvorfälle. Dateinummer, Konto, Zeitraum, Salden, Original und Herkunft speichern; maschinell lesbare Bankdaten zusätzlich verknüpfen.
- Eigene druckbare **Umsatzübersicht** für Tag, Kalendermonat und frei definierbaren Zeitraum (Datum von/bis inkl.), je Konto mit IBAN, Anfangs- und Endsaldo, Datum, Wertstellung, Text, Referenz, Betrag, Summen, Seitenzahlen und Erstellungsdatum. Nur gesicherte Salden aus abgestimmten Buchungen verwenden; bei Datenlücken/unbekanntem Anfangssaldo deutlicher Hinweis. PDF-Download und Druck, optional CSV. Eigenes Dokument stets als „interne Umsatzübersicht – kein Bank-Original“ kennzeichnen.
- Originale Bankauszüge nicht manipulieren. Automatisches Match Konto + Zeitraum + Umsatzreferenz/Betrag; wenn nicht eindeutig, Auswahl und Bestätigung manuell. Möglichkeit, Auszug direkt am Buchungssatz anzuheften oder einen neuen Zeitraumbericht zu erzeugen. Eine markierte Kopie/Seitenreferenz kann die passende Buchung hervorheben; unverändertes Bank-Original bleibt erhalten. Der passende Kontoauszug ist als eigener Belegtyp in der Dokumentenliste sichtbar.

V-D-03 (MUSS): Förderprojekt mit Bezeichnung, Fördergeber, Aktenzeichen/Bescheid, Laufzeit, bewilligtem Budget, ggf. Eigenanteil, förderfähigen Verwendungen/Kostenarten, Dokumenten und Berichtsstichtag. Teilbuchungen einem Projekt zuordnen; mehrere Finanzierungsquellen durch Aufteilung, keine Doppelzählung desselben Betrags. Zweckgebundene Einnahmen, Ausgaben, Restmittel und fehlende Nachweise anzeigen. Regeln je Förderbescheid konfigurierbar bzw. manuell prüfbar, keine automatische Garantie der Förderfähigkeit.

V-D-04 (MUSS): Nachweispaket pro Projekt und Zeitraum (PDF-Übersicht plus ZIP mit Originalbelegen), fortlaufende Belegliste mit Buchungs-/Zahlungsdatum, Belegnummer, Empfänger, Zweck, Gesamtbetrag, projektbezogenem Teilbetrag, Kategorie, Kosten-/Erlösart, Verwendung; pro Position Rechnung und korrespondierender Bankauszug mit eindeutiger Umsatz-ID/Seitenhinweis. Optional markierte Auszugskopie. Unvollständige Nachweise klar ausweisen; Paket nicht als vollständig kennzeichnen, wenn Rechnung oder tatsächlicher Zahlungsnachweis fehlt. Manifest mit Dateinamen, IDs und Prüfsummen; wiederholbar aus dokumentiertem Stichtag. Originale unverändert; für nicht benötigte personenbezogene Fremdbuchungen bei externer Vorlage nur autorisierte, gekennzeichnete Kopien schwärzen, Original intern behalten und Vorgaben des Fördergebers beachten.

## 9. Auswertungen

V-A-01 (MUSS): Frei filterbare Auswertung nach Zeitraum, Konto, Ein-/Ausgabe, Kategorie, Kosten-/Erlösart, Verwendung, Projekt, Buchungsstatus und Belegstatus, kombinierbar. Hierarchische Summen mit Aufklappen bis Teilbuchung, von dort Originalbeleg und Kontoauszug. Spalten: Einnahmen, Ausgaben, Saldo; Summe kategorisierter und unzugeordneter Beträge separat. Zahlungsbuchungen und offene Forderungen getrennt; Berichtsgrundlage und Datumsfeld sichtbar. Kontoübergreifend Transfers neutral behandeln.

V-A-02 (MUSS): Jahresübersicht nach Monat und Kategorie; Mitgliederstatistik (Stichtag, Eintritte, Austritte, Beitragsarten), Beitragsabrechnung Soll/Ist/offen, Kontoabstimmung, fehlende Belege, Fördermittelübersicht inkl. Restbetrag. Optional Vorjahresvergleich (SOLL). PDF im Vereinsdesign, CSV und XLSX (SOLL) mit identischen Summen/Filtern und Erstellungszeitpunkt. Kassenprüfungsexport mit unveränderlichen Buchungsreferenzen.

V-A-03 (SOLL): Budgets pro Projekt/Kostenart/Verwendung und Plan-Ist-Vergleich; Warnungen bei Überschreitung. Exportprofil für Steuerberatung (z. B. CSV mit vereinbartem Kontenmapping); DATEV erst nach bestätigter Spezifikation und Abnahme.

## 10. Externes Mitgliederportal

V-P-01 (MUSS): Eigenständiger öffentlich erreichbarer Portalbereich mit separater Rechte- und Routengrenze (eigene Subdomain empfohlen); nur notwendige öffentliche API-Endpunkte erreichbar, interne Administration nicht öffentlich freischalten. Vereinsbranding, Impressum und Datenschutzhinweise, mobil/barrierearm, kein externer CAPTCHA-Dienst. Ein-/Ausschalter. Sichere Formulare für neuen Mitgliedsantrag und Antrag auf Beitragssatzänderung.

V-P-02 (MUSS): Neuer Mitgliedsantrag mit den erforderlichen Stammdaten (nicht pauschal alle 55 CSV-Spalten), gewünschtem Beitrag aus zulässigen Tarifen, Zahlweise, optional Mandatsdaten, gewünschtem Eintritt, ggf. Vertretung/Minderjährige und dokumentierter Kenntnisnahme der Satzung/Beitragsordnung/Datenschutzhinweise in jeweils gültiger Fassung. Rechtlich notwendige Einwilligungen und Rechtsgrundlagen getrennt behandeln. E-Mail-Verifizierung, rate limiting, sichere Uploads und Missbrauchsschutz, keine automatische Aufnahme. Antragseingang mit Referenz, interner Benachrichtigung, Prüfansicht, Dublettenvorschlägen, Rückfrage, Annahme/Ablehnung und Begründung. Nach Annahme Mitglied automatisch aus dem Antrag anlegen bzw. bestehendes Mitglied kontrolliert verknüpfen, wirksames Datum festlegen und Tarifzuordnung erstellen. Bestätigung über zentralen Maildienst; kein sensibles Bankdatum in Bestätigungsmail.

V-P-03 (MUSS): Bestehende Mitglieder stellen authentifizierten Antrag auf Tarif-/Betragsänderung mit gewünschtem Wirksamkeitsdatum. Sicheres Portal-Konto oder einmalig befristeter, unvermutbarer, an das Mitglied gebundener Bestätigungslink nach verifizierter Identität. Keine Authentifizierung allein über Mitgliedsnummer/Geburtsdatum; keine Auskunft über Vorhandensein fremder Mitglieder. Bearbeiter prüft, genehmigt ggf. abweichenden Termin und erzeugt neue zeitliche Beitragszuordnung; niemals historische Rechnungen ändern. Workflow eingereicht → in Prüfung → Rückfrage → genehmigt/abgelehnt/zurückgezogen, Status und Zeitstempel nachvollziehbar.

V-P-04 (MUSS): Portal-Detaildefinition im Entwicklungsverlauf gemeinsam mit Auftraggeber: Pflichtfelder, erlaubte Tarife, Aufnahmebedingungen, nötige Zustimmung, Authentifizierung, Mandatsverfahren, Antragsfristen und Freigaberollen. Freigabemeilenstein vor Implementierung der produktiven Formulare. Bis dahin nur interne Entwicklung/Testumgebung, keine Veröffentlichung unvollständiger Prozesse.

V-P-05 (KANN): Self-Service für Adress-/Bankänderung, Austrittsantrag, eigene Rechnungen und Mitgliedsbescheinigung, sichere Dokumentenbereitstellung. Änderungen bleiben genehmigungspflichtig nach Satzung/Regeln.

## 11. Weitere sinnvolle Vereinsfunktionen

V-S-01 (SOLL): Spendenverwaltung gesondert vom Beitrag und sonstigem Erlös. Spenderkontakte, Geldspenden, Zuordnung zur Zahlung und Zweckbindung; Zuwendungsbestätigungen mit aktuell zulässigen amtlichen Mustern, Freistellungs-/Berechtigungsdaten, Nummerierung, Dokumentation und Korrekturprozess. Keine pauschale Bescheinigung für alle Mitgliedsbeiträge; Beitragsspende und steuerliche Abzugsfähigkeit gesondert klären. Steuerberatung/Freigabe vor Produktivbetrieb.
V-S-02 (SOLL): Allgemeine Ausgangsrechnungen (z. B. Sponsoring, Veranstaltungen), Kontakte, Artikel/Leistungstexte, Belege und offene Posten ohne Mitgliedsbindung; gleiche Rechnungs-/E-Rechnungslogik, keine duplizierten Nummernkreise ohne Konfiguration.
V-S-03 (KANN): Vereinskalender, Aufgaben, Protokolle von Mitgliederversammlungen und Vorstandssitzungen, Inventar, Veranstaltungsanmeldungen, Beitragsstaffel nach Alter/Familie/Mitgliedsdauer, weitere Mandanten, automatisierte Belegerfassung/OCR (lokal), Banküberweisungen mit Freigabe. Nicht für 1.0 voraussetzen.

## 12. Datenmodell und Integritätsregeln (fachlicher Mindestentwurf)

| Entität | Wesentliche Beziehung |
|---|---|
| Member / Contact / MemberStatusHistory / ContactPerson | Person/Organisation, Stammdaten, Statusgeschichte, Ansprechpartner |
| ImportBatch / ImportRow / ExternalIdentity | Importprotokoll und eindeutige Quellidentität |
| ContributionTariff / TariffVersion / TextTemplateVersion | Beitrag, zeitliche Version, Textbausteine |
| MemberContribution | Mitglied + Tarif, Betrag/Intervall, Zeitraum, Gültigkeit |
| MemberBankAccount / SepaMandate | Mitglied/Zahler, historische Verbindung, Mandat und Nachweis |
| BillingRun / Invoice / InvoiceLine | Lauf und Rechnungspositionen aus konkreten Zuordnungen, periodischer Eindeutigkeitsschlüssel |
| PaymentAllocation / DirectDebitBatch / DirectDebitItem | Verknüpfung Forderung–Umsatz, Lastschriftstapel und Einzelaufträge |
| BankAccount / BankingConnection / BankSyncRun / BankTransaction | Konto, personenbezogener Bankzugang, Abrufprotokoll, unveränderlicher Originalumsatz |
| Booking / BookingSplit | fachliche Zuordnung zum Umsatz, beliebig viele Teilbeträge |
| Category / CostRevenueType / Purpose / FundingProject | Klassifikation und Projektbezug |
| Document / DocumentLink / BankStatement / StatementTransaction | Original, Verknüpfungen, Bankauszug, konkrete Umsatzreferenz |
| PortalIdentity / MembershipApplication / ContributionChangeRequest | externe Identität und genehmigter Antrag |
| AuditEvent / PeriodLock / Notification | Änderungsnachweis, Abschluss und Aufgaben |

Technische IDs unabhängig von Mitglieds-/Rechnungsnummern. Datenbank-Constraints, Fremdschlüssel ohne unkontrollierte Kaskadenlöschung, Sperren/Transaktionen für Nummern, Abrechnung und Aufsplittung. Zeitpunkte in UTC, Fachdatum/Abrechnungszeitraum in Europe/Berlin gemäß Sys. Geldbeträge präzise; abgeschlossene Buchung muss vollständig verteilt sein. Aktive Zuordnung und historische Versionen niemals durch nur einen überschreibbaren Beitragssatz oder frei eingegebenen Verwendungs-Text ersetzen. Kein zweiter Saldo aus parallel gespeicherten, nicht abgeglichenen Summen.

## 13. Datenschutz, Sicherheit und Betrieb

V-X-01 (MUSS): Sämtliche Vorgaben aus VAMIREO.sys übernehmen, insbesondere eigene Compose-Installation, Python/FastAPI, PostgreSQL, React/TypeScript, Redis/Celery, ClamAV, interne Netze, TLS, Rollen-/Rechteprüfung, lokale Admin-2FA, AD/LDAP, PWA und Tests. Mitglieder-/Bank-/Förderdaten strikt rollenbezogen. Vertrauliche Protokolle nur berechtigten Personen zugänglich, keine PIN/TAN, Geheimnisse oder unnötige personenbezogene Daten in technischen Logs.
V-X-02 (MUSS): Verschlüsselte Backups mit Mitglieder-/Finanzdaten, Dokumenten, Mandatsnachweisen, Vorlagen und notwendigen Konfigurationen; Wiederherstellung einschließlich Dokumentverknüpfungen, Salden und Jobzuständen testen. Schlüssel getrennt sichern. Wiederanlauf darf keine Doppelabrechnung, Dubletten oder erneute Bankeinreichung verursachen.
V-X-03 (MUSS): Nachvollziehbare, append-only fachliche Historie für Stammdatenänderungen, Tarif-/Mandatswechsel, Rechnungsfreigabe/Storno, Belegzuordnung, Bankabruf/Freigaben, Buchungssplits, Jahresabschluss, Portalentscheidungen und Exporte. Originalbelege und E-Rechnungs-XML verlustfrei erhalten. Berechtigung, Löschfristen, Aufbewahrung und Sperrung nach bestätigtem Löschkonzept; keine pauschale Zertifizierung als „GoBD-konform“ oder „revisionssicher“ ohne Verfahrensdokumentation, Prüfung und organisatorische Maßnahmen.
V-X-04 (MUSS): Testdaten ausschließlich fiktiv/anonymisiert. Keine echten Mitgliederdaten, Zugangsdaten oder BANK-TANs in Repo, CI, Screenshots oder an KI-Dienste übertragen. Testimporte lokal mit künstlichen CSV-Dateien. Bankadapter nur im isolierten, explizit freigegebenen Echtbanktest.

## 14. Entwicklungsphasen und Abnahme

| Version (Vorschlag) | Umsetzung / Gate |
|---|---|
| 0.1.x | Repo-/Sys-Grundausstattung, ADR Banking, Datenmodell, Rollen, Import-Muster anfordern |
| 0.2.x | Mitglieder/Kontakte, Zusatzfelder, WISO-Stammdatenimport/-export, Dublettenprüfung |
| 0.3.x | Beitragsversionen, Terminierung, Textbausteine, Abrechnung, Rechnungen, E-Rechnung |
| 0.4.x | Bankkonten, Dateiimporte, FinTS-Adapter, TAN-Workflow, SEPA-Mandate/SEPA-Dateiexport, offene Posten |
| 0.5.x | Klassifikation, Buchungssplits, Belege, Kontoauszüge, Auswertungen und Förderpakete |
| 0.6.x | Portal nach Fachfreigabe, Antragsworkflow und Sicherheitsabnahme |
| 0.7.x | Datenmigration weiterer WISO-Formate, SOLL-Funktionen gemäß Priorisierung, Kassenprüfung, Handbuch |
| 0.9.x | Testmigration, Parallelbetrieb, echte Banktests, Restore, Fehlerkorrektur, Schulung |
| 1.0.0 | Freigabe erst nach vollständiger MUSS-Matrix und Abnahme |

Die Phasen dürfen technisch anders geschnitten werden, wenn Abhängigkeiten und Entscheidungspunkte erhalten bleiben. Bank-Spike frühzeitig, nicht erst nach Fertigstellung des übrigen Systems.

### Fachliche Abnahmetests (zusätzlich zu allen TA-Tests)

| ID | Test | Erwartetes Ergebnis |
|---|---|---|
| AT-01 | WISO-CSV mit allen 55 Feldern, Umlauten, PLZ 01234, leeren Werten, Anführungszeichen; Wiederholimport | Alle Daten korrekt, keine Dubletten, verständlicher Fehlerreport; Rundlauf verlustfrei |
| AT-02 | Beitrag 30 EUR bis 31.12., 50 EUR ab 01.01. | Stichtagskorrekte Auswahl, alte Rechnung unverändert |
| AT-03 | Zwei parallele Abrechnungsläufe, erneuter Worker nach Timeout | Eine Forderung je Zuordnung/Periode; eindeutige Rechnungsnummer |
| AT-04 | Rechnung einer passenden unternehmerischen Leistung als XRechnung/ZUGFeRD | Beide Formate validiert, XML und sichtbarer Betrag konsistent; nichtunternehmerische Beitragsanforderung passend klassifiziert |
| AT-05 | Harzer Volksbank und Harzsparkasse: echte freigegebene Abrufe, TAN/Bestätigung, Wiederholung, Timeout | Korrekte Salden/Umsätze, keine Dubletten; Nachweis pro Bank, Simulation ausdrücklich getrennt |
| AT-06 | Mandat fehlt/widerrufen; gültiger Lastschriftstapel; Rücklastschrift | Unzulässiger Auftrag blockiert; pain.008 valide; Rücklastschrift öffnet Forderung |
| AT-07 | Sammelumsatz 120 EUR in 50+40+30 EUR aufteilen; fehlerhafte Summe 119,99 EUR | Korrekte Summen; Fehler blockiert; Original unverändert |
| AT-08 | Rechnung und echter Bankauszug am Umsatz, zusätzliche Rechnung an Teilposition | Mehrere Dokumente und korrespondierende Buchung abrufbar; Original erhalten |
| AT-09 | Tages-, Monats- und freier Zeitraumbericht; fehlender Startsaldo | Korrekte Zeitgrenzen/Summen; klarer Hinweis bei Datenlücke, interne Übersicht unterscheidbar |
| AT-10 | Förderprojekt mit mehreren Teilbeträgen; ein fehlender Auszug | Projektbetrag korrekt; Paket mit Originalen/Manifest; fehlender Nachweis klar markiert |
| AT-11 | Kombination Kategorie/Kostenart/Verwendung in Bericht | Keine unzulässigen Kombinationen, Summe entspricht Buchungen, kein Doppelzählen |
| AT-12 | Portal-Antrag neu, Änderung in Zukunft, unberechtigter Zugriff auf fremdes Mitglied | Aufnahme erst nach Freigabe, historischer Tarif bleibt; fremder Zugriff verweigert |
| AT-13 | Kassenprüfer lesend, Sys-Admin ohne Fachrechte, getrennte Bankfreigabe | Jede unzulässige Änderung/Freigabe serverseitig blockiert |
| AT-14 | Restore nach Bankimport und Beitragslauf | Summen, Originale, Links, Status korrekt; keine doppelte Rechnung/Lastschrift |
| AT-15 | Testmigration mit WISO-Stichtag | Mitgliederzahlen, offene Forderungen, Salden und Übernahmelücken dokumentiert und bestätigt |

### Definition of Done

- MUSS-Anforderungen dieses Dokuments und verbindliche TA-Anforderungen aus VAMIREO.sys sind in der Anforderungsmatrix mit Implementierungs- und Testverweis belegt.
- Tests und Sicherheitsprüfungen laufen grün; nicht ausgeführte Tests sind als solche gekennzeichnet. Banktests mit realem Zugang und Portal-Fachabnahme sind gesondert dokumentiert.
- Konfigurations-/Installationsanleitung, Nutzerhandbuch, Rollenmatrix, Backup-/Restore-Verfahren, Dokumentenaufbewahrungs-/Löschkonzept und Migrationsanleitung sind aktuell.
- Abweichungen, offene Entscheidungen und SOLL-Restpunkte sind transparent dokumentiert. Keine produktive FinTS- oder Portal-Freigabe ohne Auftraggeberentscheidung.

## 15. Offene fachliche Entscheidungen (vor der jeweiligen Phase klären)

1. Anonymisierte WISO-Exports für Bankdaten, SEPA-Mandate, Beiträge, Buchungen, offene Rechnungen und Dokumente; Quellwertbedeutung ART/AKTIVVON/AKTIVBIS, historische Datenreichweite.
2. Beiträge: Tarife, Fristen, Zahlungsintervalle, unterjährige Berechnung, Stichtage, individuelle Beträge, Mehrfach-/Familienbeiträge, automatische Freigabe und Versand.
3. Steuerliche Einordnung der Beiträge und sonstigen Erlöse, Dokumenttypen, Rechnungsnummern, E-Rechnungs-/Spendenbestätigungsanforderungen, Aufbewahrung und Abschlussverfahren mit Steuerberatung.
4. Je Bank: tatsächlicher FinTS-Endpunkt, Registrierungsanforderung, zugelassene TAN-Verfahren, Kontoberechtigungen, Kontoauszugsabruf, gewünschte direkte Einreichung von Lastschriften vs. Dateiübergabe. Bank-PIN/TAN nicht in Tickets dokumentieren.
5. Klassifikation: tatsächlicher Kategorienbaum, Kosten-/Erlösarten, Verwendungen, Förderprojekte und Vereinssphären; Soll-Kontenmapping.
6. Mitgliederportal: Felder, Satzungsgrundlage, Online-Mandat, Identifizierung, Freigabe, Änderungsfristen, Portal-Domain, Datenschutzhinweise.
7. Navigationsfarbe/Branding, Mitgliedsnummernkreis, Berichtslayout, gewünschte SOLL-Prioritäten und rechtssicherer Datenaufbewahrungsprozess.

## 16. Referenzen und Arbeitsauftrag an Claude Code

- Verbindliche Technik: https://github.com/tomi-w80/VAMIREO.sys/blob/main/TECHNISCHE_ANFORDERUNGEN_VAMIREO.md
- Fachliche Orientierung: https://www.meinverein.de/wechsel/ und https://www.meinverein.de/funktionen/beitragswesen/ (Funktionen als Orientierung, keine UI-/Code-Kopie).
- Banking: https://github.com/hbci4j/hbci4java ; https://github.com/willuhn/hibiscus ; https://github.com/willuhn/hibiscus.server
- Harzer Volksbank (FinTS-Verfahren in Produktbeschreibung): https://www.harzer-volksbank.de/banking-und-vertraege/banking-software/proficash.html
- Harzsparkasse (FinTS/chipTAN-Information): https://www.harzsparkasse.de/content/dam/myif/harzsparkasse/work/dokumente/pdf/allgemein/faq-und-details-chiptan-usb.pdf
- BMF FAQ E-Rechnung: https://www.bundesfinanzministerium.de/Content/DE/FAQ/e-rechnung.html

**Erster Arbeitsauftrag:** Lies die verbindliche Sys-Vorgabe und den aktuellen Stand des Zielprojekts. Erstelle/aktualisiere `docs/PFLICHTENHEFT_VAMIREO.verein.md`, `CLAUDE.md`, alle nach Sys nötigen Dokumente, eine Anforderungsmatrix (V- und TA-Kennungen), Datenmodell, Rollenmatrix, die offene Entscheidungsliste und den phasenweisen Entwicklungsplan. Kläre zuerst die relevanten Blocker und lege automatisierte Tests mit fiktiven Daten an. Entwickle danach in kleinen überprüfbaren Phasen auf Arbeitszweigen gemäß Sys. Stelle dem Auftraggeber nach jeder Phase eine Zusammenfassung, geänderte Dateien, Testergebnisse, offene Entscheidungen und nächste Schritte bereit. Führe keine produktiven Bankaktionen, Portal-Veröffentlichung oder Altbestandslöschung ohne Freigabe durch.
