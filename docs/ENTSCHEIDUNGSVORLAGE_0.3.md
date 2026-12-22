# Entscheidungsvorlage Phase 0.3 – Beiträge, Abrechnung und Rechnungen

| Merkmal | Wert |
|---|---|
| Stand | 21.12.2026 |
| Betrifft | OE-06 (Beiträge), OE-09 (Steuer, Dokumente, Nummern), OE-13 (Changelog) |
| Zweck | Fragen, die der Verein vor bzw. während Phase 0.3 beantworten muss, jeweils mit Vorschlag |
| Umsetzung | `KONZEPT_PHASE_0.3.md` |

**So antworten:** Es genügt die Nummer und „Vorschlag“ oder Ihre Abweichung, z. B. „B-4: zeitanteilig“. Bitte
**keine echten Mitgliederdaten** senden; Beträge und Bezeichnungen von Tarifen sind keine personenbezogenen Daten.
Die Fragen zu Steuer und Rechnungen (Teil S) bitte mit der Steuerberatung klären – die Anwendung entscheidet
nichts Steuerliches selbst.

Spalte „nötig für“: ab welcher Teilversion die Antwort gebraucht wird (siehe Konzept §1).

## Festlegung des Vereins vom 21.12.2026 (umgesetzt in 0.3.0)

Der Verein hat das Beitragsmodell so festgelegt: **flexibel**, mit einem frei erweiterbaren **Pool** von Beiträgen
und Spenden (z. B. Normaltarif, ermäßigt) mit einem Betrag je Eintrag, dazu je Person ein **„zzgl. Betrag“**; das
**Intervall** ist hinterlegbar, und **die nächste Rechnung soll sich immer selbst erzeugen**. Daraus folgt:

| Nr. | Antwort | Stand |
|---|---|---|
| B-1 | Pool mit frei benannten Einträgen (Beitrag oder Spende) und Betrag ab Datum; je Person ein Eintrag plus zzgl. Betrag. Beispiele: 40 €/20 € ermäßigt; 30 €/15 €; Grundbetrag 18 € plus individueller Betrag | **entschieden**, umgesetzt in 0.3.0 |
| B-2 | Abrechnungszeitraum ab dem Datum „Nächste Rechnung“ der Zuordnung, Dauer ein Intervall; danach rückt das Datum um ein Intervall weiter. Seit B-4 ist das die Grundlage „individuell“; je Pooleintrag ist alternativ „nach Geschäftsjahr“ wählbar | **entschieden** (abgeleitet aus dem WISO-Vorbild „Nächste Rechnung“), umgesetzt in 0.3.0, ergänzt durch B-4 |
| B-3 | Fälligkeit über die Zahlungsart: Rechnungsdatum plus Zahlungsziel in Tagen (z. B. „Überweisung 30 Tage“), je Zuordnung wählbar | **entschieden**, umgesetzt in 0.3.0 |
| B-4 | Eintritt: **je Pooleintrag in den Stammdaten wählbar, weil es je Satzung verschieden ist.** Abrechnung „individuell“ (erste Rechnung am Datum „Nächste Rechnung“ über ein volles Intervall) oder **„nach Geschäftsjahr“**: Die Zeiträume folgen dem Geschäftsjahr (Beginnmonat in sys → Organisation); bei unterjährigem Eintritt zahlt das Mitglied **nur einen Anteil** bis zum Ende des Geschäftsjahres bzw. Rasterzeitraums. Regel wählbar: keine, monatsweise (angefangener Monat zählt voll), monatsweise ab Folgemonat, je angefangenes Quartal, je angefangenes Halbjahr, taggenau; dazu wahlweise „beitragsfrei bei Beginn in den letzten N Monaten des Geschäftsjahres“ und ob der zzgl. Betrag anteilig gilt. Rundung kaufmännisch auf den Cent | **entschieden** (21.12.2026: „Ich brauche die Option Geschäftsjahr … muss in den Stammdaten definierbar sein“), umgesetzt in 0.3.2 |
| B-5 | Austritt: Die Zuordnung wird beendet; liegt „Nächste Rechnung“ danach, entfällt sie. Bereits abgerechnete Zeiträume bleiben unverändert, **keine Erstattung** | **entschieden** (21.12.2026), umgesetzt seit 0.3.0 |
| B-6 | Wechsel (z. B. ermäßigt ab 01.07.): „Ändern ab“ beendet die Zuordnung am Vortag und beginnt eine neue; die nächste Rechnung folgt dem neuen Stand. Ein vor dem Datum begonnener Zeitraum wird von der bisherigen Zuordnung ganz abgerechnet (B-5); die neue rechnet erst danach ab, kein Zeitraum doppelt (ab 0.3.2) | abgeleitet aus B-2, umgesetzt in 0.3.0 |
| B-7 | Zeitanteilige Berechnung: Regel je Pooleintrag wählbar (siehe B-4), Vorgabe für neue Einträge „keine“ | **entschieden** mit B-4, umgesetzt in 0.3.2 |
| B-8 | „Zahlung durch“: abweichender Zahler je Zuordnung (z. B. ein Elternteil) | **entschieden**, umgesetzt in 0.3.0 |
| B-9 | Individueller Betrag als „zzgl. Betrag“ je Person; festlegen darf, wer das Recht `contributions.write` hat. Eine Begründung wird **nicht** verlangt (Abweichung vom Vorschlag; das Audit-Protokoll hält jede Änderung fest) | **entschieden**, umgesetzt in 0.3.0 |
| B-10 | Beitragsfrei (z. B. Ehrenmitglieder): Pooleintrag mit 0,00 €. **Keine Rechnung über 0,00 €**: Der Zeitraum wird ohne Rechnung übersprungen, „Nächste Rechnung“ rückt weiter. Mit einem persönlichen zzgl. Betrag entsteht eine Rechnung über diesen Betrag | **entschieden** (21.12.2026), umgesetzt in 0.3.1 |
| B-11 | **Vier-Augen-Prinzip einschaltbar, zunächst aus.** Gesperrt ist, wer die Erzeugung von Hand gestartet, den Entwurf neu berechnet oder die Zuordnung zuletzt geändert hat; unbearbeitete automatische Entwürfe darf jede Person mit Freigaberecht freigeben. Schalten darf nur, wer das eigene Recht `billing.settings` hat (z. B. Vorstand), nicht die Administration | **entschieden** (21.12.2026), umgesetzt in 0.3.2 |
| B-13 | **Versand per E-Mail mit PDF; für Mitglieder ohne E-Mail-Adresse eine Druckliste mit Sammel-PDF** für den Postversand | **entschieden** (21.12.2026), **umgesetzt in 0.3.4** |
| B-14 | **Überweisung mit GiroCode (EPC-QR-Code)** auf der Rechnung, bis die Lastschrift mit 0.4 kommt. Verwendungszweck „Rechnungsnummer, Mitgliedsnummer“ (Vorschlag, nicht abgewählt). Der QR-Code wird lokal erzeugt, ohne externen Dienst; er setzt die Bankverbindung des Vereins in den Stammdaten voraus | **entschieden** (21.12.2026), **umgesetzt in 0.3.3** (Rechnungs-PDF mit Bankverbindung, Verwendungszweck und GiroCode) |
| B-15 | **Neubeginn ab Stichtag:** einstellbarer Abrechnungsbeginn (verein → Beiträge → Abrechnungseinstellungen, Recht `billing.settings`). Zeiträume, die vor dem Stichtag beginnen, gehören zum Altbestand aus WISO: keine Rechnung, „Nächste Rechnung“ rückt über sie hinweg, der Lauf zählt sie; ein vor dem Stichtag begonnenes Geschäftsjahr gehört ganz zu WISO. Offene Posten bleiben in WISO und werden dort zu Ende geführt; ein Abgleich mit E-05/E-06 bleibt möglich | **entschieden** (21.12.2026), umgesetzt in 0.3.2 |
| B-12 | Die nächste Rechnung soll sich **selbst erzeugen**, und zwar als **Entwurf mit Freigabe**: täglicher Lauf, Entwurf je fälligem Zeitraum, Prüfung und Freigabe von Hand; keine automatische Festschreibung und kein automatischer Versand | **entschieden** (21.12.2026), umgesetzt in 0.3.1 |

Teil B ist damit vollständig beantwortet. Antworten zu Teil C (21.12.2026):

| Nr. | Antwort | Stand |
|---|---|---|
| C-1 | Die Versionshistorie bleibt **auf der Seite Software-Info** (wie in der Vorlage), kein eigener Menüpunkt „Changelog“. Das weicht von TA-C01 (MUSS) der VAMIREO-Systemvorgabe ab; die Abweichung ist vom Auftraggeber freigegeben und bleibt in der Anforderungsmatrix sichtbar | **entschieden**, keine Änderung nötig |
| C-2 | Die Beispielexporte E-04 bis E-07 aus einem **Testverein** mit erfundenen Werten liefert der Verein **später**. E-06 (offene Forderungen) dient nach B-15 nur noch einem optionalen Abgleich; E-04 und E-07 werden spätestens für Phase 0.4 gebraucht | **entschieden**, Lieferung offen |
| C-3 | **ADR 0003 freigegeben** (Rechnungs-PDF mit WeasyPrint, E-Rechnung mit drafthorse und factur-x, Prüfung mit dem KoSIT-Prüfwerkzeug als internem Dienst). Versionen werden vor dem Einbau erneut geprüft | **entschieden** |

Antworten zu Teil S (21.12.2026). Der Verein klärt die Fragen ohne Steuerberatung und trägt die Verantwortung für
die steuerliche Einordnung; die Anwendung bietet nur an, was der Verein hinterlegt hat:

| Nr. | Antwort | Stand |
|---|---|---|
| S-1 | **Zwei Dokumenttypen** plus Storno: **Beitragsrechnung** für Beiträge und Spenden aus dem Pool – ohne Umsatzsteuer, ohne E-Rechnung – und **Rechnung** für selbst hinterlegte Erlöse. Die Überschriften sind umbenennbar. Korrekturen nur über ein **Storno** mit Verweis auf das ursprüngliche Dokument | **entschieden**, Beitragsrechnung und Storno **umgesetzt in 0.3.3**, Rechnung **umgesetzt in 0.3.5** |
| S-2 | **Erlöse hinterlegt der Verein selbst** (Bezeichnung, Betrag, Steuersatz bzw. Befreiungshinweis); keine Umsatzsteuerautomatik | **entschieden**, **umgesetzt in 0.3.5** (verein → Beiträge → Erlöse) |
| S-3 | **Keine Vorgaben** für Nummernkreise. Voreinstellung: ein Kreis je Dokumenttyp mit Jahr, lückenlos (`BR-2027-00001`, `RE-2027-00001`, `ST-2027-00001`); Präfix und Stellen einstellbar | **entschieden**, **umgesetzt in 0.3.3** |
| S-4 | **Briefkopf und Fuß kommen vom Briefpapier**, das der Verein als PDF hinterlegt (Seite 1, optional Folgeseite); die Anwendung druckt in die einstellbaren freien Bereiche | **entschieden**, **umgesetzt in 0.3.3** (sys → Organisation: Briefpapier, Ränder, Vorschau) |

| S-5 | **E-Rechnung nur für Rechnungen über Erlöse an Unternehmen**; Beitragsrechnungen ohne E-Rechnung. Ob ein Empfänger Unternehmen ist, legt der Verein je Rechnung bzw. Kontakt fest; Ausnahmen (Kleinbetragsrechnungen, Kleinunternehmer) beachtet der Verein selbst | **entschieden** (22.12.2026), Umsetzung 0.3.8 |
| S-6 | Aufbewahrung **8 Jahre** für Rechnungen, Stornos, Beitragsrechnungen und E-Rechnungs-Originale (Buchungsbelege), **10 Jahre** für Jahresabschlüsse; Frist ab Ende des Kalenderjahres der Erstellung | **entschieden** (22.12.2026); Löschung nach Fristablauf mit dem Löschkonzept (OE-15) |
| S-7 | **Zuwendungsbestätigungen werden gebraucht**; Form (einzeln oder Sammelbestätigung) und Umsetzung in einer späteren Phase | **entschieden** (22.12.2026), Planung |

**Umsetzungsfestlegungen zu S-2 (0.3.5, bitte bestätigen):** Bei der Umsetzung habe ich folgende Punkte festgelegt.
Sie lassen sich ändern, solange keine Rechnung über Erlöse festgeschrieben ist.

| Nr. | Festlegung | Grund | Stand |
|---|---|---|---|
| R-1 | Preise der Erlöse werden **netto** hinterlegt; die Umsatzsteuer wird je Steuersatz einmal aus der Summe der Positionen berechnet (EN 16931). Der Bruttopreis wird nur angezeigt | Die Rechenregel der E-Rechnung (0.3.8) geht von Nettopreisen aus. Bei Eingabe brutto ließen sich etwa 16 % der Bruttopreise zu 19 % nicht exakt erreichen (Rundung) | umgesetzt, **bestätigt** (22.12.2026) |
| R-0 | **Wahl der Umsatzsteuer je Erlös ohne Vorauswahl:** steuerpflichtig mit Satz oder steuerfrei bzw. nicht steuerbar mit **0 %** und Hinweis auf der Rechnung | Vorgabe des Vereins vom 22.12.2026: Die Vereine sind derzeit nicht umsatzsteuerpflichtig, 0 % muss möglich sein | **entschieden**, umgesetzt |
| R-2 | Die Rechnung übernimmt Preis und steuerliche Behandlung als **Kopie** aus dem Erlös. Im Entwurf lassen sich Bezeichnung, Beschreibung, Menge und Preis je Position ändern, die steuerliche Behandlung nicht | Die Steuer folgt immer der Festlegung des Vereins je Erlös (S-2), nicht einer Eingabe im Einzelfall | umgesetzt, **bestätigt** (22.12.2026) |
| R-3 | Festschreiben verlangt die **Steuernummer oder USt-IdNr.** des Vereins und eine vollständige **Anschrift des Empfängers**. Besondere Erleichterungen für Kleinbetragsrechnungen (bis 250 €) nutzt die Anwendung nicht | Pflichtangaben nach § 14 Abs. 4 UStG; die vollständige Form ist auch für Kleinbeträge zulässig | umgesetzt, **bestätigt** (22.12.2026) |
| R-4 | **Storno mit Korrekturentwurf:** Wahlweise entsteht nach dem Storno eine Kopie der Rechnung als neuer Entwurf | Entspricht „Zeitraum erneut abrechnen“ bei Beitragsrechnungen | umgesetzt, **bestätigt** (22.12.2026) |
| R-5 | Ein Erlös, der in einer Rechnung vorkommt, lässt sich **nicht löschen, nur deaktivieren** | Nachvollziehbarkeit der Rechnungen | umgesetzt, **bestätigt** (22.12.2026) |
| R-6 | Das Recht `revenues.write` (Erlöse pflegen) steckt bei Neuinstallation in der Rolle „Abrechnung“; bei einem Update ergänzt es die Administration | Bestehende Rollen werden bei Updates nie verändert | umgesetzt |

Der Verein hat entschieden, dafür keine Steuerberatung einzubeziehen (Antwort zu Teil S, 21.12.2026); für die steuerliche Richtigkeit bleibt der Verein verantwortlich.
Die ursprünglichen Fragen bleiben zur Nachvollziehbarkeit unverändert stehen.

## Teil B – Beiträge (OE-06)

| Nr. | Frage | Vorschlag | nötig für |
|---|---|---|---|
| B-1 | Welche Beitragsarten gibt es heute? Je Art: Bezeichnung, Betrag, Rhythmus (monatlich, vierteljährlich, halbjährlich, jährlich, einmalig), für wen (z. B. natürliche/juristische Personen), seit wann. | Liste als Text, z. B. „Förderbeitrag 30 EUR jährlich; ermäßigt 15 EUR jährlich; freiwillig höher möglich“ | 0.3.0 |
| B-2 | Abrechnungszeitraum: Kalenderjahr bzw. Kalenderquartal/-monat – oder am Geschäftsjahr ausgerichtet? | Kalenderjahr (01.01.–31.12.) und Kalenderquartale/-monate | 0.3.0 |
| B-3 | Fälligkeit: fester Tag im Zeitraum (z. B. 31.03.) oder eine Frist nach Rechnungsdatum (z. B. 14 Tage)? | 14 Tage nach Rechnungsdatum; je Tarif änderbar | 0.3.0 |
| B-4 | Eintritt im laufenden Zeitraum: voller Beitrag, zeitanteilig nach Monaten, oder erst ab dem nächsten Zeitraum? Gilt das für alle Tarife gleich? | zeitanteilig ab dem Eintrittsmonat (je Tarif änderbar) | 0.3.1 |
| B-5 | Austritt im laufenden Zeitraum: Beitrag für den ganzen Zeitraum, zeitanteilig, Erstattung bereits gezahlter Beiträge? Was sagt die Satzung (z. B. Austritt nur zum Jahresende)? | Beitrag für den laufenden Zeitraum bleibt geschuldet, keine Erstattung; danach keine Forderungen | 0.3.1 |
| B-6 | Tarifwechsel im laufenden Zeitraum (z. B. ermäßigt ab 01.07.): neuer Betrag sofort zeitanteilig oder erst ab dem nächsten Zeitraum? | ab dem nächsten Zeitraum | 0.3.1 |
| B-7 | Bei zeitanteiliger Berechnung: angefangene Monate voll zählen? | ja, angefangener Monat zählt voll; Rundung auf den Cent | 0.3.1 |
| B-8 | Gibt es Familien- oder Mehrfachbeiträge oder zahlt eine Person für andere (Zahler ≠ Mitglied)? | falls ja: Zahler je Zuordnung angebbar, Rechnung an den Zahler | 0.3.0 |
| B-9 | Individuelle Beträge: freiwillig höhere Beiträge, Ermäßigung auf Antrag? Wer darf sie festlegen? | erlaubt mit Begründung und Gültigkeit, Recht „Tarife und Zuordnungen“ (Schatzmeister) | 0.3.0 |
| B-10 | Beitragsfreie Mitglieder (z. B. Ehrenmitglieder): als eigener Tarif „beitragsfrei“? | ja, eigener Tarif mit Betrag 0, erzeugt keine Forderung | 0.3.0 |
| B-11 | Wer gibt einen Abrechnungslauf frei? Vier-Augen-Prinzip (Vorbereiten und Freigeben durch verschiedene Personen)? | Freigabe durch Schatzmeister oder Vorstand; Vier-Augen-Prinzip einschaltbar, zunächst aus | 0.3.1 |
| B-12 | Sollen Läufe zu festen Terminen automatisch vorbereitet werden? Automatische Freigabe und automatischer Versand? | automatische **Vorschau** zum Termin mit Benachrichtigung; Freigabe und Versand von Hand | 0.3.1 |
| B-13 | Versandweg: E-Mail mit PDF; für Mitglieder ohne E-Mail Druck bzw. Post? | E-Mail, sonst Druckliste mit PDF | 0.3.4 |
| B-14 | Zahlungsweg, bis die Lastschrift mit Phase 0.4 kommt: Überweisung mit Verwendungszweck? Format des Verwendungszwecks? | Überweisung, Verwendungszweck „Rechnungsnummer, Mitgliedsnummer“ | 0.3.3 |
| B-15 | Offene Forderungen aus WISO: sollen sie übernommen werden oder beginnt die Abrechnung neu ab einem Stichtag? | Neubeginn ab Stichtag; offene Posten aus WISO mit Beispielexport E-05/E-06 gesondert abgleichen | 0.3.1 |

## Teil S – Steuer, Dokumente, Nummern (OE-09, mit Steuerberatung)

| Nr. | Frage | Vorschlag / Hinweis | nötig für |
|---|---|---|---|
| S-1 | Dokumenttyp für **Mitgliedsbeiträge**: „Beitragsanforderung“ ohne Umsatzsteuer (echter, nicht steuerbarer Mitgliedsbeitrag) – oder liegt bei einzelnen Beiträgen ein Leistungsaustausch vor? | Beitragsanforderung ohne Steuerausweis; Bestätigung durch die Steuerberatung | 0.3.3 |
| S-2 | Gibt es **weitere Erlöse** mit Rechnung (z. B. Vermietung, Kurse, Sponsoring, Verkauf)? Steuersatz bzw. Befreiung je Fall, Kleinunternehmerregelung? | Liste der Fälle mit Steuerbehandlung; die Anwendung bietet nur die freigegebenen Fälle an | 0.3.3 |
| S-3 | **Nummernkreise:** ein gemeinsamer oder getrennte für Beitragsanforderung, Rechnung, Storno? Format und Jahreswechsel (z. B. `BA-2027-00001`, `RE-2027-00001`)? | getrennt je Dokumenttyp, mit Jahr, lückenlos | 0.3.3 |
| S-4 | Angaben im Briefkopf und Fuß: Registergericht und -nummer, Vertretungsberechtigte, Steuernummer bzw. USt-IdNr., Bankverbindung, Hinweis auf Freistellungsbescheid? | aus den Vereinsstammdaten; welche Angaben auf welchem Dokumenttyp, legt der Verein fest | 0.3.3 |
| S-5 | **E-Rechnung:** In welchen Fällen stellt der Verein Rechnungen an Unternehmen aus (z. B. Firmen als Mitglieder mit Leistungsaustausch, Sponsoring)? Ab wann muss er E-Rechnungen ausstellen? | Nach unserem Kenntnisstand gilt die Ausstellungspflicht im Inland zwischen Unternehmen gestaffelt (Übergangsregeln bis Ende 2027, abhängig vom Vorjahresumsatz); Kleinbetragsrechnungen und Kleinunternehmer sind ausgenommen. **Bitte mit der Steuerberatung bestätigen.** Echte Mitgliedsbeiträge sind keine Rechnungen im umsatzsteuerlichen Sinn (Pflichtenheft §5, BMF-FAQ E-Rechnung, Frage 5) | 0.3.4 |
| S-6 | Aufbewahrungsfristen für Rechnungen, Beitragsanforderungen und E-Rechnungs-Originale | nach unserem Kenntnisstand 8 Jahre für Buchungsbelege, 10 Jahre für Abschlüsse; **bitte bestätigen** (betrifft auch das Löschkonzept OE-15) | 0.3.3 |
| S-7 | Zuwendungsbestätigungen für Beiträge und Spenden: werden sie gebraucht, einzeln oder als Sammelbestätigung? | erst mit einer späteren Phase; jetzt nur, ob sie gebraucht werden | Planung |

## Teil C – Sonstiges

| Nr. | Frage | Vorschlag | nötig für |
|---|---|---|---|
| C-1 | OE-13: Versionshistorie als eigener Info-Punkt „Changelog“ oder auf der Seite Software-Info? | eigener Punkt, gleiche Quelle `CHANGELOG.md` | 0.3.0 |
| C-2 | Beispielexporte aus einem **Testverein** mit erfundenen Werten: E-04 Bankverbindungen und SEPA-Mandate, E-05 Beitragssätze und -zuordnungen, E-06 offene Forderungen/Rechnungen, E-07 Konten und Bankumsätze (Liste in `MIGRATION.md` §3) | bitte wie beim Mitgliederexport nur aus einem Testverein | 0.3.1 (E-05, E-06), 0.4 (E-04, E-07) |
| C-3 | Freigabe von ADR 0003 (Rechnungs-PDF und E-Rechnung, lokales Prüfwerkzeug als eigener Dienst) | freigeben | 0.3.4 |

## Was ohne Antwort geschieht

Es wird nichts stillschweigend festgelegt. Bis eine Antwort vorliegt:

- B-4, B-5 und B-7 sind entschieden. Bestehende Pooleinträge bleiben „individuell“ ohne anteilige Berechnung, bis der Verein die Abrechnung des Eintrags auf „nach Geschäftsjahr“ umstellt.
- Ohne eingestellten Abrechnungsbeginn (B-15) gilt kein Stichtag: Liegt „Nächste Rechnung“ mehr als 12 Zeiträume zurück (z. B. nach Import), entsteht nichts; der Fall erscheint zur Prüfung.
- S-1 bis S-3 fehlen → Abrechnungsläufe sind als Vorschau möglich, aber nicht festschreibbar.
- S-5 ist entschieden: E-Rechnungen nur für Erlös-Rechnungen an Unternehmen, ab 0.3.8 (ADR 0003 ist freigegeben, C-3).
