# Entscheidungsvorlage Phase 0.5 – Buchungen, Belege, Förderprojekte, Auswertungen

Stand 24.12.2026 (P-1 bis P-4 am 24.12., P-5 bis P-15 am 25.12.2026 beantwortet; alle Fragen entschieden). Zu jeder Frage steht ein Vorschlag. Es genügt, die Nummer und „Vorschlag“ oder Ihre Abweichung zu
nennen. Wie die Antworten umgesetzt werden, beschreibt `KONZEPT_PHASE_0.5.md`. Die Fragen ersetzen OE-10
(Klassifikation) und betreffen OE-15 (Aufbewahrung) teilweise.

| Nr. | Frage | Vorschlag | Gebraucht für | Status |
|---|---|---|---|---|
| P-1 | **Startbestand der Klassifikation:** Mit welchen Kategorien, Kosten-/Erlösarten und Verwendungen beginnt eine Installation? | Die Vorschlagsliste im Anhang wird bei der Einrichtung auf Wunsch eingespielt und ist danach frei änderbar; ohne Einspielen beginnt die Liste leer | 0.5.0 | **entschieden** (24.12.2026, Verein): wie vorgeschlagen, Vorschlagsliste bei der Einrichtung einspielbar, danach frei änderbar |
| P-2 | **Verwendung Pflicht?** Muss jede Teilposition eine Verwendung haben? | Ja; je Kosten-/Erlösart gibt es die bewusst wählbare Verwendung „Allgemein“. „Noch nicht zugeordnet“ ist kein Wert, sondern der offene Rest der Buchung | 0.5.0 | **entschieden** (24.12.2026, Verein): wie vorgeschlagen, Verwendung Pflicht mit „Allgemein“ je Kosten-/Erlösart |
| P-3 | **Projekte:** Nur Förderprojekte oder auch allgemeine Projekte (z. B. Sommerfest, Jugendfreizeit)? | Eine gemeinsame Projektliste; ein Projekt kann zusätzlich als Förderprojekt mit Fördergeber, Bescheid und Budget gekennzeichnet werden | 0.5.0 / 0.5.4 | **entschieden** (24.12.2026, Verein): wie vorgeschlagen, eine Projektliste, Förderung optional |
| P-4 | **Vorbelegung aus Rechnungen:** Sollen Zahlungen, die einer Beitrags- oder Erlösrechnung zugeordnet sind, automatisch klassifiziert werden? | Ja: Jeder Pooleintrag und jeder Erlös erhält eine Vorgabe (Kategorie, Art, Verwendung); die Teilpositionen entstehen daraus automatisch, festgeschrieben wird erst durch eine Person | 0.5.1 | **entschieden** (24.12.2026, Verein): wie vorgeschlagen, Vorgabe-Klassifikation je Pooleintrag und Erlös, Festschreiben durch eine Person |
| P-5 | **Belegnummern:** Wie werden Buchungen nummeriert? | Fortlaufend je Vereinskonto und Geschäftsjahr, vergeben beim Festschreiben, z. B. `2027-GIRO-0001`, `2027-KASSE-0001` (Kürzel je Konto einstellbar); keine Lücken durch Entwürfe | 0.5.1 | **entschieden** (25.12.2026, Verein): wie vorgeschlagen, fortlaufend je Vereinskonto und Geschäftsjahr beim Festschreiben (z. B. `2027-GIRO-0001`), Kürzel je Konto einstellbar |
| P-6 | **Festschreiben:** Wer schreibt fest, mit Vier-Augen-Prinzip? | Eigenes Recht „Buchungen festschreiben“; Vier-Augen-Prinzip einschaltbar, zunächst aus (wie bei Rechnungen und Lastschriften) | 0.5.1 | **entschieden** (25.12.2026, Verein): wie vorgeschlagen, eigenes Recht „Buchungen festschreiben“, Vier-Augen-Prinzip einschaltbar, zunächst aus |
| P-7 | **Periodenabschluss:** Monatlich oder jährlich? | Abschluss für frei wählbare Zeiträume (typisch Monat), Jahresabschluss Pflicht vor dem Export für die Kassenprüfung; Wiederöffnen nur mit eigenem Recht und Begründung | 0.5.1 | **entschieden** (25.12.2026, Verein): wie vorgeschlagen, Abschluss frei wählbarer Zeiträume, Jahresabschluss Pflicht vor dem Export für die Kassenprüfung, Wiederöffnen mit eigenem Recht und Begründung |
| P-8 | **Steuerliche Sphären** (ideeller Bereich, Vermögensverwaltung, Zweckbetrieb, wirtschaftlicher Geschäftsbetrieb) pflegen? | Ja, optional: Vorgabe je Kosten-/Erlösart, an der Teilposition änderbar; Auswertung nach Sphäre. Ohne Pflege bleibt das Feld leer | 0.5.1 | **entschieden** (25.12.2026, Verein): wie vorgeschlagen, steuerliche Bereiche optional: Vorgabe je Kosten-/Erlösart, an der Teilposition änderbar |
| P-9 | **Zulässige Belegdateien und Größe** | PDF, XML (E-Rechnung), JPEG, PNG, WebP; keine Office-Dateien; höchstens 20 MB je Datei | 0.5.2 | **entschieden** (25.12.2026, Verein): abweichend vom Vorschlag zusätzlich Office-Dateien: PDF, XML, JPEG, PNG, WebP, Word (DOCX) und Excel (XLSX), höchstens 20 MB je Datei. Umsetzung: nur diese Formate ohne Makros (keine DOCM/XLSM, keine alten DOC/XLS), Prüfung des Inhalts statt der Dateiendung und Virenscanner |
| P-10 | **Bank-PDF-Kontoauszüge:** Wie werden sie mit den Umsätzen verbunden? | Upload mit Angabe von Konto, Auszugsnummer und Zeitraum (keine Texterkennung); die Anwendung verknüpft alle Umsätze des Zeitraums und zeigt den Auszug an jeder Buchung als Beleg „Kontoauszug“ | 0.5.2 | **entschieden** (25.12.2026, Verein): wie vorgeschlagen, Upload mit Konto, Auszugsnummer und Zeitraum, Verknüpfung mit allen Umsätzen des Zeitraums |
| P-11 | **Eingangsrechnungen als E-Rechnung** (XRechnung/ZUGFeRD von Lieferanten) lesen? | Ja: Beim Upload werden Aussteller, Rechnungsnummer, Datum und Betrag aus der XML-Datei gelesen und vorbelegt; das Original bleibt unverändert, keine Prüfung mit dem KoSIT-Werkzeug | 0.5.2 | **entschieden** (25.12.2026, Verein): wie vorgeschlagen, XML lesen und vorbelegen, keine Prüfung mit dem KoSIT-Werkzeug |
| P-12 | **Export für Kassenprüfung und Steuerberatung** | CSV (Semikolon, UTF-8) und PDF mit unveränderlichen Buchungsreferenzen, Teilpositionen, Klassifikation und Belegnummern; kein DATEV, kein Kontenmapping in 0.5 | 0.5.3 | **entschieden** (25.12.2026, Verein): wie vorgeschlagen, CSV und PDF, kein DATEV und kein Kontenmapping in 0.5 |
| P-13 | **Förderprojekte:** Gibt es aktuell Förderprojekte, und haben Fördergeber feste Vorgaben (Formular, Belegliste, Schwärzung)? | Allgemeines Nachweispaket nach Pflichtenheft V-D-04; Schwärzung personenbezogener Fremdbuchungen von Hand an gekennzeichneten Kopien; Vorlagen einzelner Fördergeber erst bei Bedarf | 0.5.4 | **entschieden** (25.12.2026, Verein): wie vorgeschlagen, allgemeines Nachweispaket, Schwärzung von Hand an gekennzeichneten Kopien |
| P-14 | **Kassenbericht** der Barkasse | PDF für frei wählbaren Zeitraum mit Anfangs- und Endsaldo, allen Kassenbuchungen mit Belegnummer und Unterschriftszeilen (Kassenwart, Prüfer) | 0.5.3 | **entschieden** (25.12.2026, Verein): wie vorgeschlagen, PDF für frei wählbaren Zeitraum mit Unterschriftszeilen |
| P-15 | **Unbezahlte Eingangsrechnungen:** Werden Ausgaben schon bei Rechnungseingang gebucht? | Nein, Einnahmen-/Ausgabenrechnung nach Zahlung: Die Rechnung liegt als Beleg im Belegeingang und wird mit der Zahlung (Umsatz) verbunden | 0.5.2 | **entschieden** (25.12.2026, Verein): wie vorgeschlagen, Buchung erst bei Zahlung; Eingangsrechnungen liegen bis dahin im Belegeingang |

## Anhang: Vorschlagsliste Klassifikation (P-1)

Allgemeine Liste für gemeinnützige Vereine als Ausgangspunkt, **keine steuerliche Beratung**. Codes sind Vorschläge.
Die Sphäre steht nur als Vorgabe dabei (P-8) und ist vom Verein zu prüfen. Jede Kosten-/Erlösart erhält die
Verwendung „Allgemein“; weitere Verwendungen (z. B. „Jugendarbeit“, „Sommerfest 2027“) legt der Verein selbst an.

**Einnahmen**

| Kategorie | Kosten-/Erlösarten | Vorgabe-Sphäre |
|---|---|---|
| E10 Mitgliedsbeiträge | Beitrag regulär; Beitrag ermäßigt; zzgl. Beitrag (freiwillig) – ob Beitrag oder Spende, entscheidet der Verein; Aufnahmegebühr | ideeller Bereich |
| E20 Spenden | Geldspende; zweckgebundene Spende; Sachspende (nur Wert, falls erfasst) | ideeller Bereich |
| E30 Zuschüsse und Fördermittel | öffentliche Förderung; Stiftungsmittel; Verbandszuschuss | ideeller Bereich |
| E40 Veranstaltungen | Eintritt; Teilnahmegebühr; Verkauf Speisen und Getränke | Zweckbetrieb bzw. wirtschaftlicher Geschäftsbetrieb |
| E50 Vermögensverwaltung | Zinsen; Vermietung und Verpachtung | Vermögensverwaltung |
| E90 Sonstige Einnahmen | Erstattungen; sonstige | – |

**Ausgaben**

| Kategorie | Kosten-/Erlösarten | Vorgabe-Sphäre |
|---|---|---|
| A10 Verwaltung | Bürobedarf; Porto; Telefon/Internet; Software und Lizenzen; Druck und Kopien | ideeller Bereich |
| A20 Bankgebühren | Kontoführung; Buchungsentgelte; Rücklastschriftgebühren | ideeller Bereich |
| A30 Versicherungen und Beiträge | Versicherungen; Verbandsbeiträge; Gebühren (Vereinsregister, Notar) | ideeller Bereich |
| A40 Raumkosten | Miete; Nebenkosten; Reinigung | ideeller Bereich |
| A50 Veranstaltungen | Material; Honorare; Verpflegung; GEMA und Genehmigungen | wie Einnahme der Veranstaltung |
| A60 Projektkosten | Sachkosten; Honorare; Reisekosten | nach Projekt |
| A70 Aufwandsentschädigungen | Ehrenamtspauschale; Übungsleiterpauschale; Fahrtkosten | ideeller Bereich |
| A90 Sonstige Ausgaben | Erstattungen; sonstige | – |

Umbuchungen zwischen Vereinskonten (0.4.3) erhalten keine Klassifikation und zählen nie als Einnahme oder Ausgabe.
