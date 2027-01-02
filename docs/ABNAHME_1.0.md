# Abnahme VAMIREO.verein 1.0 (Entscheidung AB-4)

Dieses Protokoll begleitet die Abnahme der Version 1.0 durch den Verein (Pflichtenheft §14, TA-V05). Es führt alle
fachlichen Abnahmetests AT-01 bis AT-15, die Punkte, die vor 1.0 noch offen sind, und die Definition of Done zusammen.
Die Spalte „Nachweis der Entwicklung“ nennt, was automatisch und mit **erfundenen Daten** geprüft ist (Stand 0.9.4,
Einzelheiten in `ANFORDERUNGSMATRIX.md` und `TESTREPORT.md`). Die Spalte „Abnahme beim Verein“ füllt der Verein aus.

VAMIREO.verein ist **nicht produktionsbereit**, bis alle Pflichtzeilen bestanden oder als Abweichung freigegeben sind
und der Verein die Version 1.0 freigegeben hat. Eine produktive Bankverbindung (FinTS) und die Veröffentlichung des
Mitgliederportals brauchen jeweils eine eigene, ausdrückliche Freigabe.

Echte Mitglieder- und Bankdaten werden nur in der Installation des Vereins verwendet. In dieses Protokoll gehören
Ergebnisse, keine Daten: keine Namen, IBAN, PIN oder TAN.

| Angabe | Eintrag |
|---|---|
| Geprüfte Version (Software-Info) | |
| Installation | |
| Zeitraum der Abnahme | |
| Verantwortlich im Verein | |

**Ergebnis:** bestanden / nicht bestanden (Nummer in der Mängelliste, Abschnitt 4) / Abweichung freigegeben
(Entscheidung angeben) / nicht geprüft (Grund).

## 1. Fachliche Abnahmetests

| ID | Test (Pflichtenheft §14) | Nachweis der Entwicklung | Abnahme beim Verein | Ergebnis, Datum, Kürzel |
|---|---|---|---|---|
| AT-01 | WISO-CSV mit allen 55 Feldern, Umlauten, PLZ 01234, leeren Werten, Anführungszeichen; Wiederholimport | bestanden mit zwei künstlichen Dateien (Import, Dubletten, Fehlerbericht, verlustfreier Rückexport) | Testimport des echten WISO-Exports nach `ABNAHME_AT-01.md`, in der Installation des Vereins | |
| AT-02 | Beitrag 30 € bis 31.12., 50 € ab 01.01. | bestanden (Betrag am Rechnungsdatum, festgeschriebene Rechnung unverändert) | Beitragsänderung zum nächsten Jahr an einem Beispielmitglied nachvollziehen | |
| AT-03 | Zwei parallele Abrechnungsläufe, erneuter Worker nach Zeitüberschreitung | bestanden (je Zuordnung und Zeitraum ein Entwurf, lückenlose Nummern auch parallel) | keine eigene Prüfung nötig; Stichprobe der Rechnungsnummern nach dem ersten Lauf | |
| AT-04 | Rechnung über eine unternehmerische Leistung als XRechnung und ZUGFeRD | bestanden (KoSIT-Prüfwerkzeug nimmt beide an, Beträge stimmen) | eine echte Erlösrechnung an einen Empfänger, der E-Rechnungen verlangt; Rückmeldung des Empfängers | |
| AT-05 | Harzer Volksbank und Harzsparkasse: echter Abruf, TAN, Wiederholung, Zeitüberschreitung | nur Simulation und nachgebildete Bank | **Echttest je Bank nur nach ausdrücklicher Freigabe**; Voraussetzung OE-04 und Produkt-ID; Vermerk „Abnahme AT-05 bestanden am“ unter sys → Bankanbindung | |
| AT-06 | Mandat fehlt oder widerrufen; gültiger Lastschriftstapel; Rücklastschrift | bestanden (Sperre, Datei gegen XSD pain.008.001.08, Rücklastschrift öffnet Forderung) | erste echte Datei im Onlinebanking hochladen und Annahme durch die Bank bestätigen | |
| AT-07 | Sammelumsatz 120 € in 50 + 40 + 30 €; fehlerhafte Summe 119,99 € | bestanden | Stichprobe an einer echten Buchung | |
| AT-08 | Rechnung und echter Kontoauszug am Umsatz, weitere Rechnung an einer Teilposition | bestanden mit erfundenen Dateien | mit einem echten Kontoauszug und echtem Beleg | |
| AT-09 | Tages-, Monats- und Zeitraumbericht; fehlender Anfangssaldo | bestanden mit erfundenen Daten | Umsatzübersicht gegen einen echten Kontoauszug der Bank | |
| AT-10 | Förderprojekt mit mehreren Teilbeträgen; ein fehlender Auszug | bestanden mit erfundenen Daten | Nachweispaket eines echten Förderprojekts prüfen | |
| AT-11 | Kombination Kategorie/Kostenart/Verwendung im Bericht | bestanden | Auswertung mit der echten Klassifikation | |
| AT-12 | Portal-Antrag, Änderung in der Zukunft, fremder Zugriff | Testfall bestanden (0.6.3), Sicherheitsprüfung bestanden | Fachabnahme des Portals; **Veröffentlichung nur nach Freigabe** (`ADMINISTRATION.md` §14b) | |
| AT-13 | Kassenprüfung nur lesend, Administration ohne Fachrechte, getrennte Bankfreigabe | bestanden | Rollen des Vereins einrichten und mit je einem Konto prüfen | |
| AT-14 | Wiederherstellung nach Bankimport und Beitragslauf | bestanden in der CI mit erfundenen Daten | eine Wiederherstellung auf einem Testsystem des Vereins (`INSTALLATION.md` §5.2) | |
| AT-15 | Testmigration mit WISO-Stichtag | Werkzeug umgesetzt und getestet (Abstimmungsprotokoll) | Testmigration, Abstimmungsprotokoll mit den WISO-Werten, Bestätigung durch zwei Personen (`MIGRATION.md`) | |

## 2. Technische Prüfungen beim Verein

| Nr. | Prüfung | Grundlage | Ergebnis, Datum, Kürzel |
|---|---|---|---|
| T1 | Gerätetest (Geräte, App-Installation, Druck) | `GERAETETEST.md`, TA-W04 | |
| T2 | Datensicherung läuft regelmäßig, Sicherung liegt außerhalb des Servers | `INSTALLATION.md` §5.1 | |
| T3 | Reverse-Proxy mit TLS, HSTS, Weitergabe der Besucheradresse | `INSTALLATION.md` §3.5, `ADMINISTRATION.md` §14b | |
| T4 | Anmeldung über das Active Directory mit der einen Zugangsgruppe; Windows-Anmeldung, wenn gewünscht | `ADMINISTRATION.md` §4 | |
| T5 | Zweiter Faktor für alle Konten mit Zugriff auf Mitglieder-, Bank- oder Buchhaltungsdaten verlangt | `ADMINISTRATION.md` §2 (OE-34) | |
| T6 | E-Mail-Versand an eine echte Adresse des Vereins | `ADMINISTRATION.md` §7 | |
| T7 | Datenschutzkonzept und Löschkonzept mit dem Datenschutz des Vereins abgestimmt | `DATENSCHUTZ.md`, TA-G07, TA-X06 | |
| T8 | Wortlaut der Zuwendungsbestätigung von der Steuerberatung gegen das aktuelle Muster geprüft | OE-39 | |
| T9 | Schulung der Nutzenden in der Übungsinstallation | `ADMINISTRATION.md` §14c, Benutzerhandbuch §12 | |

## 3. Vor 1.0 offen

### 3.1 Entscheidungen des Vereins

| Nr. | Punkt | Stand |
|---|---|---|
| E1 | OE-04: Angaben beider Banken (BLZ, FinTS-Adresse, TAN-Verfahren) und Produktregistrierung; Voraussetzung für AT-05 | offen beim Verein |
| E2 | OE-14: gemeinsame Anmeldung über den VAMIREO-Anmeldedienst (TA-SSO) – hängt an einem Dienst, den es noch nicht gibt; Vorschlag: nicht vor 1.0 | offen |
| E3 | OE-21: ZUGFeRD ohne PDF/A-3-Bescheinigung (umgesetzt wie vorgeschlagen) | Bestätigung erbeten |
| E4 | OE-01 (Grundausstattung aus VAMIREO.recruiting) und OE-16 (Port 8490) | umgesetzt, Bestätigung erbeten |
| E5 | OE-20: Umsetzungsregeln des CSV-Imports | entschieden; Widerspruch möglich |
| E6 | OE-53: Festlegungen der Version 0.9.4 (Übungsinstallation, Übungsmodus, Abnahmeunterlagen) | offen – bitte bestätigen |

### 3.2 Lücken zu MUSS-Anforderungen

Diese Punkte sind noch nicht vollständig umgesetzt. Für jeden entscheidet der Verein: **vor 1.0 umsetzen** oder **als
Abweichung freigeben** (mit Begründung, in `OFFENE_ENTSCHEIDUNGEN.md`).

| Nr. | Anforderung | Was fehlt | Entscheidung |
|---|---|---|---|
| L1 | TA-X07 Sicherheitsprüfung | aktiver Scan der internen Schnittstelle mit Anmeldung (der öffentliche Teil ist aktiv gescannt, der interne nur passiv) | |
| L2 | V-M-01 Mitgliederliste | Filter nach Beitragsart und Zahlweise | |
| L3 | V-M-02 Mitgliedsmaske | Reiter „Dokumente“ (Antrag, Schriftverkehr, Mandatsscan) und „Finanzen“ (Zahlungen je Mitglied); heute Rechnungen und Zahlstand im Reiter „Beiträge & Spenden“ | |
| L4 | V-B-05 E-Rechnung | eingehende XRechnung nur als Datei, nicht lesbar angezeigt; ZUGFeRD ohne PDF/A-3 (OE-21) | |
| L5 | TA-G08 Barrierefreiheit | automatische Prüfung im dunklen Modus nur auf zwei Seiten; manuelle Prüfung (Tastatur, Fokus, Bildschirmleser) nicht dokumentiert | |
| L6 | TA-X02 Uploads | bei einem Virenfund wird die Datei abgewiesen und nicht gespeichert; eine Quarantäne gibt es nicht | |
| L7 | TA-G11 Lizenzen | Bericht über die Lizenzen der eingesetzten Bausteine und Drittanbieter-Hinweise in der Software-Info | |
| L8 | V-UI-02 Navigation | Gliederung weicht ab: keine eigenen Hauptpunkte „Auswertungen“ und „Stammdaten“ (Auswertungen, Klassifikation, Förderprojekte unter Finanzen) | |
| L9 | TA-O03 Logo | Logo in E-Mails fehlt (E-Mails sind reiner Text) | |

### 3.3 Nach 1.0 vorgemerkt (vom Verein entschieden)

- Freies Spaltenmapping beim Mitgliederimport (Q-G, OE-43); weitere WISO-Formate (Z-3, OE-11).
- Einreichung von Lastschriften über FinTS (Q-A); Lastschriften bleiben Datei zum Hochladen.
- Mitglieder-App und Mitgliederbereich (Konzept 1.1, MB-1 bis MB-8).
- Vorgemerkte Wünsche aus den Phasen 0.7 und 0.9 (`ENTWICKLUNGSPLAN.md`).

## 4. Mängelliste

| Nr. | Fundstelle (AT, T oder Seite) | Beschreibung (ohne echte Daten) | Schwere (blockiert / stört / kosmetisch) | behoben in Version | geprüft |
|---|---|---|---|---|---|
| M1 | | | | | |
| M2 | | | | | |
| M3 | | | | | |

## 5. Definition of Done (Pflichtenheft §14)

| Nr. | Kriterium | Stand 0.9.4 | bestätigt |
|---|---|---|---|
| D1 | MUSS-Anforderungen und verbindliche TA-Anforderungen sind in der Anforderungsmatrix mit Umsetzung und Test belegt | bereinigt mit 0.9.4; offen sind die Lücken L1 bis L9 und die Abnahmen beim Verein | |
| D2 | Tests und Sicherheitsprüfungen laufen grün; nicht ausgeführte Tests sind gekennzeichnet; Banktests und Portalabnahme gesondert dokumentiert | CI grün je Version (`TESTREPORT.md`); AT-05 und Portal-Fachabnahme offen | |
| D3 | Installations-, Konfigurations- und Benutzerhandbuch, Rollenmatrix, Sicherung und Wiederherstellung, Aufbewahrungs- und Löschkonzept, Migrationsanleitung aktuell | vorhanden; Rollenmatrix (`ROLLEN_RECHTE.md`) und `DATENSCHUTZ.md` werden vor 1.0 nachgeführt | |
| D4 | Abweichungen, offene Entscheidungen und SOLL-Restpunkte transparent dokumentiert; keine produktive FinTS- oder Portalfreigabe ohne Entscheidung des Vereins | `OFFENE_ENTSCHEIDUNGEN.md`, dieses Protokoll | |

## 6. Freigabe

Mit der Unterschrift gibt der Verein VAMIREO.verein 1.0 für den Echtbetrieb frei. Die Freigabe der Bankverbindung
(AT-05) und die Veröffentlichung des Portals (AT-12) sind gesondert zu vermerken.

| Freigabe | Name, Funktion | Datum | Unterschrift |
|---|---|---|---|
| Version 1.0 für den Echtbetrieb | | | |
| Bankverbindung per FinTS (je Bank) | | | |
| Veröffentlichung des Mitgliederportals | | | |
