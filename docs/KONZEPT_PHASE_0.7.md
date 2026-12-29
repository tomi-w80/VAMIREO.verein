# Konzept Phase 0.7 – SOLL-Funktionen, Auswertungen, weitere Datenübernahme

Stand 28.12.2026; Prioritäten am 28.12.2026 vom Verein entschieden (Z-1 bis Z-4, OE-11). Grundlage: Pflichtenheft 0.1 §5 und §11 (Zeile 0.7.x), Entwicklungsplan
§2, VAMIREO-Systemvorgabe 1.3 vom 11.12.2026 (am 28.12.2026 erneut geprüft, keine neuere Fassung). Die Fragen zur
Reihenfolge und zum Umfang stehen in `ENTSCHEIDUNGSVORLAGE_0.7.md` (Z-1 bis Z-4); Detailfragen zu jedem Paket folgen,
bevor es gebaut wird.

## 1. Ausgangslage

Phasen 0.1 bis 0.6 haben die MUSS-Funktionen für Mitglieder, Beiträge, Rechnungen, Bank (ohne echten Abruf), Buchhaltung,
Belege, Löschkonzept und Mitgliederportal umgesetzt. Offen sind nach der Anforderungsmatrix:

| Anforderung | Stufe | Stand | Paket |
|---|---|---|---|
| V-A-02 Auswertungen | MUSS | Jahresübersicht, fehlende Belege, Kassenprüfung, Fördermittelübersicht vorhanden; **Mitgliederstatistik und Beitrags-Soll/Ist/offen fehlen**; XLSX und Vorjahresvergleich (SOLL) fehlen | A |
| V-UI-03 Übersicht (Dashboard) | SOLL | Übersicht zeigt nur Rollen und Verwaltungslinks | B |
| V-B-07 Zahlungserinnerung und Mahnung | SOLL | offen; Stundung, Erlass und Ausbuchung gibt es (0.4.0) | C |
| V-S-01 Spenden und Zuwendungsbestätigungen | SOLL | offen; Spenden lassen sich nur als Pooleintrag bzw. Erlös buchen; S-7: Zuwendungsbestätigungen werden gebraucht | D |
| V-M-05 Serienbriefe, Rundmails, Listen | SOLL | offen; Liste mit Filtern und CSV-Export vorhanden | E |
| V-M-04 Gruppen, Familien, Ehrungen, Jubiläen | SOLL | Funktionen vorhanden (0.3.7); Rest offen | F |
| V-A-03 Budgets, Plan-Ist, Export für die Steuerberatung | SOLL | offen | G |
| V-I-05 weitere WISO-Formate | MUSS | Mitgliederstamm und Mitgliederliste (CSV) vorhanden; Beitragssätze, Konten/Umsätze (E-05, E-07) fehlen, weil keine Beispieldateien vorliegen; Mandate von Hand (F-2), offene Posten bleiben in WISO (B-15) | H |
| V-S-02 Allgemeine Ausgangsrechnungen | SOLL | **weitgehend umgesetzt mit 0.3.5** (Rechnungen über Erlöse an Kontakte ohne Mitgliedschaft, eigener Nummernkreis, E-Rechnung, offene Posten); Matrix wird angepasst | – |
| V-P-05 Self-Service im Portal, V-K-06 Aufteilungsregeln, V-S-03 | KANN | nicht für 1.0 | später |

Außerhalb von 0.7 bleiben der echte Bankabruf (FinTS, OE-04), die gemeinsame Anmeldung (OE-14) und die Stichtagsmigration
mit Parallelbetrieb (0.9).

## 2. Pakete (Vorschlag)

**A – Auswertungen vervollständigen (V-A-02, MUSS).**
- Mitgliederstatistik zum Stichtag: aktive Mitglieder, Eintritte und Austritte im Zeitraum, je Personenart, Beitrag,
  Funktion und Altersgruppe; Verlauf je Monat.
- Beitragsabrechnung Soll/Ist/offen je Zeitraum und Beitrag: berechnet (festgeschrieben), bezahlt, offen, erlassen.
- XLSX zusätzlich zu CSV und PDF mit identischen Summen und Filtern (Bibliothek `openpyxl`, MIT-Lizenz, lokal); optional
  Vorjahresvergleich.
- Vorschlag: zuerst, weil MUSS für 1.0 und ohne neue Fachentscheidungen umsetzbar.

**B – Übersicht (V-UI-03).** Kacheln je nach Rechten: aktive Mitglieder, anstehende Ein- und Austritte, offene
Forderungen, geplante Lastschriften, Kontostände mit Datum, Einnahmen/Ausgaben im Jahr, nicht zugeordnete Umsätze,
fehlende Belege, offene Anträge. Jede Kachel führt zur gefilterten Liste.

**C – Zahlungserinnerung und Mahnung (V-B-07).** Stufen (Erinnerung, 1. und 2. Mahnung) mit Fristen und Vorlagen;
Vorschlagsliste aus überfälligen Rechnungen, Vorschau und Freigabe; nie bei ungeklärtem Zahlungseingang, Stundung oder
offener Lastschrift; Versand wie Rechnungen (E-Mail, sonst Druckliste); optional Mahngebühr als Erlös.

**D – Spenden und Zuwendungsbestätigungen (V-S-01).** Spenden getrennt von Beiträgen: Spender, Geldspende aus einem
Umsatz, Zweckbindung; Zuwendungsbestätigung nach amtlichem Muster (Einzel- und Sammelbestätigung) mit Angaben aus dem
Freistellungsbescheid, eigener Nummernkreis, Korrektur nur durch Storno; keine Bestätigung für Mitgliedsbeiträge, wo das
nicht zulässig ist. Braucht vor dem Bau Angaben des Vereins (Finanzamt, Bescheid, steuerbegünstigte Zwecke).

**E – Serienbriefe, Rundmails, Listen (V-M-05).** Empfänger aus Filtern der Mitgliederliste, Vorschau der Empfänger,
Vorlage mit Platzhaltern; Rundmail einzeln je Empfänger (keine sichtbaren Adressen) über den Maildienst; Serienbrief als
PDF auf dem Briefpapier; Adress- und Geburtstagslisten als PDF/CSV. Werbliche Rundmails nur mit Einwilligung.

**F – Gruppen, Familien, Ehrungen (V-M-04).** Gruppen bzw. Abteilungen mit Mitgliedschaft von/bis; Haushalte und
Familienbeziehungen ausdrücklich verknüpft (nie aus Nachnamen erraten); gesetzliche Vertretung bei Minderjährigen;
Ehrungen und Jubiläen (z. B. 25 Jahre Mitgliedschaft) als Liste.

**G – Budgets und Steuerberatung (V-A-03).** Budget je Projekt, Kosten-/Erlösart oder Verwendung und Jahr; Plan-Ist mit
Warnung bei Überschreitung; Export für die Steuerberatung als CSV mit Kontenmapping (Kontonummer je Kosten-/Erlösart);
kein DATEV-Format ohne abgestimmte Spezifikation.

**H – Weitere WISO-Formate (V-I-05, MUSS).** Nur mit Beispielexporten aus einem Testverein mit erfundenen Werten
(E-05 Beitragssätze und -zuordnungen, E-07 Konten und Umsätze). Ohne Beispieldateien keine Annahmen über das Format
(V-I-05); Kontostartbestände lassen sich schon heute von Hand erfassen, Umsätze per Kontoauszug-Import (CAMT/MT940/CSV).

## 3. Reihenfolge (entschieden 28.12.2026, Z-1 bis Z-3)

| Teilversion | Inhalt |
|---|---|
| 0.7.0 | A Auswertungen (MUSS): Mitgliederstatistik, Beitrags-Soll/Ist/offen, XLSX, Vorjahresvergleich |
| 0.7.1 | C Zahlungserinnerung und Mahnung (Z-1) |
| 0.7.2 | B Übersicht (Dashboard) |
| 0.7.3 | D Spenden und Zuwendungsbestätigungen |
| 0.7.4 | E Serienbriefe, Rundmails, Adress- und Geburtstagslisten |
| 0.7.5 | F Gruppen, Familien, gesetzliche Vertretung, Ehrungen und Jubiläen |
| 0.7.6 | G Budgets, Plan-Ist, Export für die Steuerberatung |

Die Reihenfolge ab 0.7.2 ist ein Vorschlag und kann vor jeder Teilversion geändert werden. Paket H (weitere
WISO-Formate) entfällt nach Z-3: Beiträge kommen über die Mitgliederliste (CSV) oder von Hand, Kontostartbestände
werden von Hand erfasst, Umsätze per Kontoauszug-Import. Das ist eine vom Verein freigegebene Abweichung von V-I-05.
PDF-Auswertungen sind schlicht mit Vereinsname, Logo und Erstellungszeitpunkt (Z-4).

Jede Teilversion folgt dem bisherigen Ablauf: Detailfragen, Umsetzung mit Tests, Handbücher, Version mit Merge und Tag,
Festlegungen zur Bestätigung.

## 4. Grenzen

- Keine externen Dienste (V-G-04): Serienbriefe und XLSX lokal, Rundmails nur über den eigenen Maildienst.
- Zuwendungsbestätigungen nur mit den amtlichen Mustern in der jeweils gültigen Fassung; die Verantwortung für den
  Inhalt bleibt beim Verein (keine Steuerberatung durch die Anwendung).
- Rundmails: Empfänger sehen einander nie; Abmeldung und Kommunikationspräferenzen werden beachtet (V-M-05).
- Mahnungen: kein automatischer Versand ohne Freigabe (V-B-07).

## 5. Version 0.7.0 – Auswertungen: Festlegungen der Entwicklung (OE-36, bestätigt 29.12.2026)

Umgesetzt: Mitgliederstatistik (Mitglieder → Statistik), Beitrags-Soll/Ist (Finanzen → Beitrags-Soll/Ist), Excel-Export
(XLSX) für diese und alle Auswertungen der Buchhaltung, optionaler Vorjahresvergleich, Vereinslogo im Kopf der
PDF-Auswertungen. Grundlage V-A-02 und Z-4. Ohne neue Rechte, ohne Datenbankänderung.

| Nr. | Festlegung |
|---|---|
| AA-1 | **Bestand:** Stichtag ist das Ende des gewählten Zeitraums. Aktiv ist ein Mitglied, dessen Eintrittsdatum am Stichtag erreicht und dessen Austrittsdatum nicht überschritten ist (dieselbe Regel wie der Status der Mitgliederliste). Archivierte Kontakte zählen nicht mit, anonymisierte schon (Eintritt, Austritt und Personenart bleiben, Q-5). Mitglieder ohne Eintrittsdatum und mit Eintritt nach dem Stichtag werden getrennt gezählt. Zeitraum höchstens zehn Jahre. |
| AA-2 | **Eintritte und Austritte:** Datum im Zeitraum, Grenzen einschließlich. Das Austrittsdatum ist der letzte Tag der Mitgliedschaft: Wer am 30.06. austritt, steht am Monatsende Juni noch im Bestand. Der Verlauf zeigt je Kalendermonat den Bestand am Monatsende, Eintritte und Austritte. |
| AA-3 | **Aufteilungen am Stichtag:** Personenart (natürliche/juristische Person); Beitrag nach den am Stichtag gültigen Zuordnungen, nur Beiträge, keine Spenden, sonst „ohne Beitrag“; Funktion nach den am Stichtag gültigen Funktionen, sonst „ohne Funktion“; Altersgruppen nach dem Alter am Stichtag: unter 18, 18–29, 30–49, 50–64, 65–79, 80 und älter, „ohne Geburtsdatum“, juristische Personen getrennt. Mehrere Beiträge oder Funktionen zählen je einmal mit; die Summe kann daher über dem Bestand liegen (Hinweis in jeder Datei). |
| AA-4 | **Beitrags-Soll/Ist:** festgeschriebene Beitragsrechnungen, deren Abrechnungszeitraum im gewählten Zeitraum beginnt. Soll = Rechnungsbetrag (getrennt Grundbetrag und zusätzlicher Betrag); bezahlt = zugeordnete Zahlungen und „Zahlung ohne erfassten Umsatz“; erlassen und ausgebucht getrennt; offen = Soll − bezahlt − erlassen − ausgebucht, jeweils nach heutigem Stand der offenen Posten. Stornierte Rechnungen sowie Entwürfe und freigegebene, noch nicht festgeschriebene Rechnungen zählen nicht zum Soll und werden mit Anzahl und Summe genannt. Rechnungen über Erlöse sind nicht enthalten. Aufteilung je Beitrag (Filter auf einen Beitrag möglich) und je Monat des Abrechnungsbeginns. |
| AA-5 | **Vorjahresvergleich (auf Wunsch):** derselbe Zeitraum ein Jahr früher (29.02. wird zum 28.02.). Mitgliederstatistik: Vorjahreswert je Zeile und Veränderung in der Oberfläche. Beitrags-Soll/Ist: Soll, bezahlt und offen des Vorjahres je Beitrag und in der Summe; der Monatsverlauf ohne Vorjahr. |
| AA-6 | **Rechte (keine neuen):** Mitgliederstatistik ansehen mit `members.read`, herunterladen mit `members.export`. Beitrags-Soll/Ist ansehen mit `receivables.read`, `receivables.manage`, `accounting.read` oder `accounting.export`, herunterladen nur mit `accounting.export` (Rollen „Buchhaltung“ und „Kassenprüfung“; die Rolle „Finanzen“ sieht die Auswertung, lädt sie aber nicht herunter). Jeder Download steht im Audit-Protokoll. |
| AA-7 | **Excel (XLSX):** dieselben Zeilen, Summen und Filterangaben wie die CSV-Datei; Beträge als exakte Dezimalzahlen mit Zahlenformat, Datumsangaben als Datum, Nummern mit führender Null (z. B. Postleitzahlen) als Text; Texte werden nie als Formel gespeichert und tragen das Textpräfix. Für Mitgliederstatistik, Beitrags-Soll/Ist, alle Auswertungen der Buchhaltung (außer dem Kassenbericht, der nur als PDF unterschrieben wird) und die Belegliste der Förderprojekte. Erzeugt lokal mit `openpyxl` (MIT-Lizenz). |
| AA-8 | **PDF-Kopf (Z-4):** Vereinsname und Erstellungszeitpunkt wie bisher; das Vereinslogo erscheint oben rechts auf der ersten Seite, wenn unter sys → Organisation ein eigenes Logo hochgeladen ist, sonst nur der Name (das Produktlogo erscheint nicht). Gilt für alle PDF-Auswertungen einschließlich 0.5.3 und 0.5.4; Rechnungen bleiben beim Briefpapier (S-4). |


## 6. Version 0.7.1 – Mahnwesen (V-B-07): Entscheidungen C-1 bis C-8 (entschieden 29.12.2026)

| Nr. | Frage | Entscheidung des Vereins |
|---|---|---|
| C-1 | Stufen und Fristen | Zahlungserinnerung frühestens 14 Tage nach Fälligkeit, 1. Mahnung 14 Tage nach der Erinnerung, 2. Mahnung 14 Tage nach der 1. Mahnung; jedes Schreiben setzt eine neue Zahlungsfrist von 14 Tagen. Alle Werte in den Mahneinstellungen änderbar. |
| C-2 | Mahngebühr | Voreinstellung ohne Gebühr; je Stufe ein Betrag einstellbar. Ist ein Betrag hinterlegt, entsteht bei der Freigabe ein Rechnungsentwurf über den Erlös „Mahngebühr“ (Steuersatz des Erlöses, z. B. 0 %), der wie jede Rechnung festgeschrieben und gebucht wird. |
| C-3 | Mehrere Rechnungen | Ein Schreiben je Zahler mit allen mahnfähigen Rechnungen; die Stufe des Schreibens richtet sich nach der am weitesten fortgeschrittenen Rechnung; ein GiroCode über die Gesamtsumme. |
| C-4 | Ungeklärte Zahlungen | Gesperrt, solange für die Rechnung ein Zuordnungsvorschlag besteht. Ist der letzte Kontoauszug-Import oder Bankabruf älter als 7 Tage, erscheint eine Warnung und Entwürfe entstehen erst nach ausdrücklicher Bestätigung. |
| C-5 | Stundung | Je Rechnung „gestundet bis“ mit Datum und Grund; bis dahin keine Mahnung, danach gilt das Stundungsende als neue Fälligkeit. Vorzeitig aufheben mit Grund. Audit-Protokoll. |
| C-6 | Lastschrift | Rechnungen mit Zahlungsart Lastschrift werden nicht gemahnt, solange sie eingezogen werden können oder in einem Stapel liegen. Nach einer Rücklastschrift sind sie mahnfähig; die Frist läuft ab dem Tag der Rückbuchung. |
| C-7 | Rechte | Rechte der Rechnungen: Vorschläge und Entwürfe `billing.prepare`, Freigabe `billing.approve` (Vier-Augen-Schalter wie B-11), Versand `invoices.send`, Stundung `receivables.manage`, Mahneinstellungen `billing.settings`. Keine neuen Rechte. |
| C-8 | Mindestbetrag und Texte | Unter 1 € offen je Zahler wird nicht gemahnt (einstellbar). Je Stufe Betreff und Text mit Platzhaltern, vorbelegt und änderbar; PDF auf dem Briefpapier mit GiroCode; Versand per E-Mail, sonst Druckliste. |

### 6.1 Festlegungen der Entwicklung zu 0.7.1 (OE-37, vom Verein am 29.12.2026 wie umgesetzt bestätigt)

| Nr. | Festlegung |
|---|---|
| DD-1 | **Stundung:** nur für festgeschriebene Rechnungen mit offenem Betrag, „gestundet bis“ frühestens heute und höchstens 3 Jahre im Voraus, Grund Pflicht. Je Rechnung gilt höchstens eine Stundung; eine neue ersetzt die bisherige (diese erhält den Vermerk „ersetzt durch Stundung bis …“). Aufheben mit Grund. Alles bleibt im Verlauf der Rechnung sichtbar. |
| DD-2 | **Wann eine Stufe fällig ist:** Zahlungserinnerung frühestens Wartezeit (C-1) nach dem spätesten von Fälligkeit, Tag nach dem Stundungsende und Tag der Rückbuchung. Jede weitere Stufe frühestens Wartezeit nach dem letzten Schreiben **und** erst nach Ablauf von dessen Zahlungsfrist. Nach der 2. Mahnung schlägt die Anwendung nichts mehr vor („alle Stufen ausgeschöpft“); das Weitere entscheidet der Verein. |
| DD-3 | **Nicht vorgeschlagen werden** (Grund in der Liste „Überfällig, aber nicht vorgeschlagen“): bezahlte Rechnungen; Zahler archiviert oder anonymisiert; alle Stufen ausgeschöpft; Rechnung steht bereits in einem Entwurf; gestundet; in einem offenen Lastschriftstapel; Lastschrift ohne Rückbuchung; möglicher Zahlungseingang (Zuordnungsvorschlag); noch nicht fällig. Liegt der offene Betrag eines Zahlers unter dem Mindestbetrag, steht er unter „Unter dem Mindestbetrag“. |
| DD-4 | **Freigabe prüft erneut:** Hat sich seit dem Entwurf etwas geändert (Zahlung, Stundung, Storno, Zuordnungsvorschlag), wird die Freigabe abgelehnt; der Entwurf wird mit Grund verworfen und neu erstellt. Die Warnung zu veralteten Kontoumsätzen (C-4) erscheint nur, wenn mindestens ein aktives Bankkonto besteht; die Bestätigung wird am Schreiben gespeichert. |
| DD-5 | **Schreiben:** Nummer `MA-Jahr-laufende Nummer` (eigener Nummernkreis unter sys → Vereinseinstellungen) erst bei der Freigabe; Briefdatum = Freigabetag, Zahlungsfrist = Briefdatum + Frist. Anschrift und Absender werden bei der Freigabe aus den aktuellen Stammdaten übernommen und mit dem PDF archiviert; danach ist das Schreiben unveränderlich (auch in der Datenbank gesperrt). Der Entwurf zeigt eine Vorschau ohne Nummer. |
| DD-6 | **Versand:** wie bei Rechnungen per E-Mail mit dem archivierten PDF (Vorlage „Zahlungserinnerung und Mahnung per E-Mail“), ohne gültige Adresse oder auf Wunsch auf die eigene Druckliste der Mahnungen. Nur auf Anstoß, jedes Schreiben einmal; erneut versenden ist eine bewusste Handlung. Die E-Mail enthält keine Bankdaten des Mitglieds. |
| DD-7 | **Mahngebühr:** Der Rechnungsentwurf über die Gebühr entsteht bei der Freigabe und muss unter Beiträge → Rechnungen freigegeben und festgeschrieben werden; erst dann ist er eine offene Forderung (und kann selbst gemahnt werden, wenn er überfällig wird). Ohne aktiven Erlös lässt sich keine Gebühr speichern. |
| DD-8 | **Sichtbarkeit:** Die Seite Mahnungen sehen Personen mit `billing.prepare`, `billing.approve`, `invoices.send` oder `billing.settings`; die Einstellungen ändert nur `billing.settings`. Unter Finanzen → Offene Posten sieht die Rolle „Finanzen“ Mahnstufe und Stundung und kann stunden, aber keine Mahnungen erstellen. |

## 7. Version 0.7.2 – Übersicht (V-UI-03): Festlegungen der Entwicklung (OE-38, vom Verein am 29.12.2026 wie umgesetzt bestätigt)

Die Startseite (verein → Übersicht) zeigt oberhalb von „Ihre Rollen“ Kacheln mit Kennzahlen. Jede Kennzahl führt zur
gefilterten Liste. Keine neuen Rechte.

| Nr. | Festlegung |
|---|---|
| DB-1 | **Aktive Mitglieder und anstehende Ein- und Austritte:** aktiv wie in der Mitgliederliste (Status „aktiv“ heute, ohne archivierte und Kontakte ohne Mitgliedschaft). Anstehend sind Eintritte ab morgen und Austritte ab heute (das Austrittsdatum ist der letzte Tag) bis einschließlich heute + 30 Tage. Die Mitgliederliste erhält dafür den Filter **Austritt ab/bis**. |
| DB-2 | **Offene Forderungen:** festgeschriebene Rechnungen mit offenem Betrag nach heutigem Stand (wie Finanzen → Offene Posten), davon überfällig (Fälligkeit vor heute). Dazu **Zahlungseingänge ohne Rechnung**: nicht zugeordneter Rest von Zahlungseingängen ohne Umbuchungen und Stornos (wie Finanzen → Zuordnung), gezählt bis 1.000 Umsätze. |
| DB-3 | **Geplante Lastschriften:** Stapel mit noch offenen Einzügen, getrennt nach „vorbereitet“, „freigegeben, Datei noch nicht erzeugt“ und „an die Bank übergeben, Einzug offen“, jeweils mit Summe der offenen Einzüge; dazu der nächste Einzugstermin. |
| DB-4 | **Kontostände:** alle aktiven Vereinskonten und Kassen mit Stand nach den erfassten Buchungen und Tag der letzten Buchung, bei Bankkonten zusätzlich der Zeitpunkt der letzten Übernahme (Kontoauszug-Import oder Bankabruf). Sind die Bankumsätze älter als 7 Tage, erscheint derselbe Hinweis wie im Mahnwesen (C-4). |
| DB-5 | **Einnahmen und Ausgaben:** laufendes Geschäftsjahr, Summen wie in der Jahresübersicht (Teilpositionen und nicht zugeordneter Rest, ohne Umbuchungen und Stornos, N-1). |
| DB-6 | **Buchhaltung:** Umsätze ohne Zuordnung, teilweise zugeordnete Umsätze und fehlende Belege über alle Zeiträume (wie Finanzen → Buchungen). **Offene Anträge:** Aufnahmeanträge und Beitragsänderungen, die eingegangen, in Prüfung oder mit Rückfrage sind. |
| DB-7 | **Rechte:** Jede Kachel erscheint nur mit dem Recht, das auch die Zielliste verlangt; ein Verweis entsteht nur, wenn die Person die Zielseite öffnen darf (z. B. „Zahlungseingänge ohne Rechnung“ ohne `receivables.manage` ohne Verweis). Konten ohne fachliche Rechte, also die Administration, sehen keine Kennzahlen. |
| DB-8 | **Aktualität und Umfang:** Die Zahlen werden bei jedem Aufruf neu berechnet; die Übersicht speichert nichts. Hervorgehoben werden Kennzahlen mit Handlungsbedarf (überfällig, ohne Zuordnung, fehlende Belege, offene Anträge). Nicht enthalten: frei zusammenstellbare Kacheln, Diagramme, Aufgabenliste je Person (z. B. Entwürfe zur Freigabe). |


## 8. Version 0.7.3 – Spenden und Zuwendungsbestätigungen (V-S-01): Entscheidungen E-1 bis E-8 (entschieden 29.12.2026)

| Nr. | Entscheidung des Vereins |
|---|---|
| E-1 | **Umfang je Verein einstellbar:** Einstellung „Mitgliedsbeiträge sind abziehbar“, Voreinstellung aus. Aus: bestätigt werden nur Spenden; an: Spenden und Mitgliedsbeiträge in einer Bestätigung. |
| E-2 | **zzgl. Betrag als Teil des Beitrags:** Der freiwillige zusätzliche Betrag zum Beitrag gehört zum Mitgliedsbeitrag und wird nur bestätigt, wenn Mitgliedsbeiträge abziehbar sind (E-1). |
| E-3 | **Aus Zahlungen und von Hand:** automatisch aus bezahlten Rechnungen über Spenden aus dem Beitrags-Pool (bei E-1 „an“ auch über Beiträge); dazu von Hand eine Spende aus einem Zahlungseingang oder einer Kasseneinnahme mit Zuwendendem und Zweck. Ohne erfassten Umsatz keine Spende. |
| E-4 | **Einzel- und Sammelbestätigung:** Sammelbestätigung je Zuwendendem und Kalenderjahr mit Anlage der Einzelzuwendungen; Einzelbestätigung auf Wunsch. Jede Zuwendung wird nur einmal bestätigt. |
| E-5 | **Unterschrift einstellbar, Voreinstellung mit Unterschrift:** ausdrucken, unterschreiben, per Post (Druckliste). Alternativ „maschinell erstellt, ohne Unterschrift“, nur wenn das Verfahren dem Finanzamt angezeigt ist; dann Versand per E-Mail, sonst Druckliste. |
| E-6 | **Freigabe gesperrt ohne gültigen Bescheid:** Pflege unter sys → Organisation (Art des Bescheids, Finanzamt, Steuernummer, Datum, Veranlagungszeitraum, begünstigte Zwecke). Fehlt eine Angabe oder ist der Bescheid zu alt (Freistellungsbescheid über 5 Jahre, Feststellung nach § 60a AO über 3 Jahre), lässt sich keine Bestätigung freigeben. |
| E-7 | **Nur Geldzuwendungen:** im Muster „Verzicht auf Erstattung von Aufwendungen: Nein“. Sach- und Aufwandsspenden später bei Bedarf. |
| E-8 | **Zwei neue Rechte:** `donations.manage` (Zuwendungen ansehen, Spenden erfassen und stornieren, Entwürfe erstellen und verwerfen) und `donations.confirm` (freigeben, versenden, stornieren, Einstellungen). Bei Neuinstallation in der Rolle „Finanzen“; bestehende Rollen erhalten sie beim Update nicht. |

### 8.1 Festlegungen der Entwicklung zu 0.7.3 (OE-39, vom Verein am 29.12.2026 wie umgesetzt bestätigt)

Offen bleibt allein die Prüfung des Wortlauts durch die Steuerberatung vor dem Produktivbetrieb (FF-3).

| Nr. | Festlegung |
|---|---|
| FF-1 | **Zuwendender und Tag:** Zuwendender einer Rechnungszahlung ist der Rechnungsempfänger (Zahler); Tag der Zuwendung ist der Buchungstag des Zahlungseingangs, nicht das Rechnungsdatum. Eine „Zahlung ohne erfassten Umsatz“ zählt nicht. Bei Teilzahlungen zählt jede Zahlung für sich. |
| FF-2 | **Sammelbestätigung nur für abgeschlossene Kalenderjahre** (Zeitraum 01.01. bis 31.12.), unabhängig vom Geschäftsjahr. Für das laufende Jahr nur Einzelbestätigungen. |
| FF-3 | **Muster:** Ausgestellt wird immer das amtliche Muster „Bestätigung über Geldzuwendungen/Mitgliedsbeitrag“ bzw. „Sammelbestätigung über Geldzuwendungen/Mitgliedsbeiträge“. Sind Mitgliedsbeiträge nicht abziehbar, enthält es den Satz, dass es sich nicht um einen Mitgliedsbeitrag handelt, dessen Abzug nach § 10b Abs. 1 EStG ausgeschlossen ist. Der Wortlaut ist vor dem Produktivbetrieb gegen das aktuelle BMF-Muster und mit der Steuerberatung zu prüfen. |
| FF-4 | **Pflichtangaben:** Ohne vollständige Anschrift oder bei anonymisiertem Kontakt kein Entwurf. Der Zweck einer Spende von Hand ist nur intern und erscheint nicht in der Bestätigung. |
| FF-5 | **Unveränderlich:** Mit der Freigabe erhält die Bestätigung eine Nummer (Nummernkreis ZB, unter Verein einstellbar), Datum, Anschrift, Ausstellerangaben und das PDF werden archiviert; auch die Datenbank verhindert Änderungen. Korrektur nur durch Storno mit Grund; die Zuwendungen sind danach wieder offen. |
| FF-6 | **Gesperrte Vorgänge:** Eine bestätigte Zahlungszuordnung lässt sich nicht lösen, eine bestätigte Spende nicht stornieren und der Umsatz nicht stornieren, solange die Bestätigung gilt. Ausnahme Rücklastschrift: Die Zuordnung wird gelöst, die Bestätigung zeigt einen Hinweis und ist zu stornieren. |
| FF-7 | **Veraltete Entwürfe:** Ändert sich nach dem Entwurf eine Zuordnung, eine Spende, ein Umsatz oder die Einstellung zu Mitgliedsbeiträgen bzw. zur Unterschrift, wird die Freigabe abgelehnt; der Entwurf ist mit Grund zu verwerfen und neu zu erstellen. |
| FF-8 | **Versand:** Mit Unterschrift immer über die Druckliste, auch bei hinterlegter E-Mail-Adresse; maschinell per E-Mail mit dem archivierten PDF, ohne gültige Adresse über die Druckliste. Keine Bankdaten in der E-Mail. |
| FF-9 | **Kein Vier-Augen-Prinzip** für Bestätigungen (wer `donations.confirm` hat, gibt allein frei). |
| FF-10 | **Nicht enthalten:** Vorbelegung der Buchhaltung aus Spenden von Hand, Sach- und Aufwandsspenden, Spenden im Auskunfts-PDF nach Art. 15 DSGVO, Zuwendungsempfängerregister, elektronische Übermittlung an das Finanzamt. |

## 9. Version 0.7.4 – Rundschreiben und Listen (V-M-05): Entscheidungen G-1 bis G-8 (entschieden 29.12.2026)

| Nr. | Entscheidung des Vereins |
|---|---|
| G-1 | **Vereinsmitteilung oder Newsletter:** Bei jedem Rundschreiben wird die Art gewählt. Vereinsmitteilungen (Angelegenheiten der Mitgliedschaft, z. B. Einladung zur Mitgliederversammlung) gehen an Mitglieder ohne Einwilligung. Ein **Newsletter/Werbung** geht nur an Kontakte mit eingetragener Einwilligung (Datum, Herkunft, Widerruf); dafür erhält der Kontakt ein neues Feld. |
| G-2 | **E-Mail, sonst Brief:** Ein Rundschreiben geht per E-Mail an alle mit Adresse und als Serienbrief-PDF auf dem Briefpapier an alle anderen. Je Kontakt einstellbar: „Rundschreiben per Post“ oder „keine Rundschreiben“ (Widerspruch). |
| G-3 | **Anhänge:** bis zu 5 PDF-Dateien, zusammen höchstens 10 MB, mit Virenprüfung; beim Serienbrief hinter jeden Brief gedruckt. |
| G-4 | **Ein neues Recht, eine Person:** `members.communicate`, bei Neuinstallation in der Rolle „Mitgliederverwaltung“; bestehende Rollen erhalten es beim Update nicht. Vor dem Versand Empfängerliste und Vorschau, Testmail an sich selbst, Bestätigung der Empfängerzahl. |
| G-5 | **Filter und gespeicherte Verteiler:** Empfänger aus den Filtern der Mitgliederliste mit Ab- und Zuwahl Einzelner; dazu benannte Verteiler, die ihren Filter speichern und bei jedem Versand neu auswerten. Die Empfängerliste wird beim Versand festgehalten. Gruppen folgen als Filter mit dem Paket F. |
| G-6 | **Platzhalter mit Beitragsdaten:** `{briefanrede}`, `{vorname}`, `{nachname}`, `{mitgliedsnummer}`, `{eintritt}`, `{vereinsname}`, dazu `{beitrag}` und `{beitragsbetrag}` aus der aktuellen Beitragszuordnung. Keine Bankdaten. |
| G-7 | **Listen als PDF und CSV:** Adressliste, Geburtstagsliste, Adressetiketten (DIN A4) und Unterschriftenliste für die Mitgliederversammlung, jeweils aus dem aktuellen Filter. |
| G-8 | **Aufbewahrung:** Betreff, Text, Anhänge, Empfängerliste und Zustellstand je Empfänger; Eintrag in der Historie des Kontakts. Empfängerangaben werden mit dem Kontakt nach dem Löschkonzept gelöscht, das Rundschreiben selbst nach 3 Jahren über die Löschliste. |

Umsetzung in Teilschritten: Listen (G-7); Kommunikationseinstellungen am Kontakt und Verteiler (G-1, G-2, G-5);
Rundschreiben mit Versand, Serienbrief und Archiv (G-2 bis G-4, G-6, G-8); Oberfläche und Abschluss.

### 9.1 Festlegungen der Entwicklung zu 0.7.4 (OE-40, vom Verein am 29.12.2026 wie umgesetzt bestätigt)

**Vorgemerkt** (Wunsch des Vereins zu HH-10, für eine spätere Version): Newsletter erhalten einen **Abmeldelink**, über
den der Empfänger seine Einwilligung selbst widerruft, ohne dem Verein zu antworten. Der Link führt ins
Mitgliederportal und setzt damit dessen Freigabe und Einschalten voraus; bis dahin gilt der Widerruf per Antwort.

| Nr. | Festlegung |
|---|---|
| HH-1 | **Listen:** höchstens 5.000 Einträge je Liste, anonymisierte Kontakte nie. Geburtstagsliste für höchstens 366 Tage, vorbelegt mit dem nächsten Monat; wer am 29.02. geboren ist, erscheint in Nicht-Schaltjahren am 28.02.; runde Geburtstage sind alle 10 Jahre, ab 75 alle 5 Jahre. Etiketten 3 × 8 auf DIN A4 (70 × 37 oder 70 × 36 mm), angebrochene Bögen durch Überspringen. Recht `members.export`. |
| HH-2 | **Wer erreicht wird:** Eine Vereinsmitteilung geht nur an Mitglieder, die nicht ausgetreten sind; ein Newsletter nur an Kontakte mit gültiger, nicht widerrufener Einwilligung, auch an Kontakte ohne Mitgliedschaft. Archivierte Kontakte nie. Der Widerspruch „keine Rundschreiben“ gilt für beide Arten. Weg: „immer per Brief“ → Brief, sonst E-Mail an eine gültige Adresse, sonst Brief an die vollständige Anschrift, sonst übersprungen (mit Grund in der Vorschau). |
| HH-3 | **Einwilligung:** Datum und Herkunft gehören zusammen, kein Datum in der Zukunft, Widerruf nicht vor der Einwilligung. Jede Änderung steht in der Historie. Unter jeder Newsletter-E-Mail steht ein Hinweis auf den Widerruf per Antwort an den Verein. Ändern mit `members.write`. |
| HH-4 | **Versand:** Die Testmail ist freiwillig (ohne sie erscheint ein Hinweis) und geht an die Adresse des eigenen Benutzerkontos. Versandt wird nur nach Bestätigung der Empfängerzahl; hat sich die Auswahl geändert, wird abgelehnt. Nummer `RS-Jahr-0001`, vergeben beim Versand. Höchstens 5.000 Empfänger je Rundschreiben. Ohne eingerichteten E-Mail-Versand nur, wenn alle per Brief erreicht werden. Ein versendetes Rundschreiben ist unveränderlich. |
| HH-5 | **Text:** Unbekannte Platzhalter und einzelne geschweifte Klammern verhindern den Versand. `{briefanrede}`: förmlich „Sehr geehrte Frau …“/„Sehr geehrter Herr …“ (mit Titel), persönlich „Liebe Frau …“/„Lieber Herr …“; ohne Anrede „Guten Tag Vorname Nachname“, bei Organisationen „Sehr geehrte Damen und Herren“. `{beitrag}` und `{beitragsbetrag}` aus den heute gültigen Beiträgen ohne Spenden, mehrere mit Komma; der Betrag mit Intervall. |
| HH-6 | **Anhänge und Serienbrief:** nur PDF (erkannt am Inhalt), bis zu 5 Dateien, zusammen 10 MB; eine Datei, die die Virenprüfung nicht besteht oder bei ausgeschaltetem Scanner, wird abgelehnt. Die E-Mails teilen sich die gespeicherten Anhänge. Im Serienbrief beginnt jeder Brief auf einem neuen Blatt (Leerseite für Duplexdruck), die Anhänge folgen jedem Brief. |
| HH-7 | **Verteiler:** Name eindeutig ohne Rücksicht auf Groß-/Kleinschreibung; ein gelöschter Verteiler gibt seinen Filter an offene Entwürfe weiter, versendete Rundschreiben behalten den Namen. |
| HH-8 | **Aufbewahrung:** Ein Rundschreiben wird am 1. Januar des vierten Jahres nach dem Versandjahr in der Löschliste fällig (Freigabe durch eine zweite Person). Gelöscht werden Text, Anhänge, Empfängerliste, E-Mails und Historieneinträge; Nummer, Betreff, Versanddatum und Anzahlen bleiben. Beim Anonymisieren eines Kontakts werden seine Empfängerzeilen (Name, Adresse) und seine Einwilligung geleert. Die Auskunft nennt Weg, Einwilligung und erhaltene Rundschreiben. |
| HH-9 | **Sichtbarkeit:** Die Liste der erhaltenen Rundschreiben am Kontakt sieht nur, wer `members.communicate` hat; den Weg und die Einwilligung sieht, wer `members.read` hat. |
| HH-10 | **Nicht enthalten:** Abmeldelink und Newsletter-Anmeldung im Portal, Öffnungs- und Klickverfolgung, HTML-Gestaltung der E-Mails, Zeitplanung des Versands, Gruppen als Filter (mit 0.7.5). |

## 10. Version 0.7.5 – Gruppen, Haushalte, gesetzliche Vertretung, Ehrungen und Jubiläen (V-M-04): Entscheidungen I-1 bis I-8 (entschieden 29.12.2026)

| Nr. | Entscheidung des Vereins |
|---|---|
| I-1 | **Gruppen und Abteilungen in einer Liste:** Stammdaten wie die Funktionen mit Name, Art (freie Liste, z. B. Abteilung, Gruppe, Mannschaft, Kurs), optional einer übergeordneten Gruppe (z. B. Abteilung Sport → Gruppe Schwimmen) und der Leitung als Hinweis. Mitglieder mit Zeitraum von/bis, mehrere je Person, mit Verlauf. Filter „Gruppe (heute)“ in Mitgliederliste, Verteilern und Rundschreiben. |
| I-2 | **Haushalt mit Rollen:** Ein Haushalt fasst Kontakte ausdrücklich zusammen (Name, z. B. „Familie Beispiel“; Rolle je Person: Elternteil, Kind, Partner/in, sonstige). Nie aus Nachnamen oder Anschrift erraten. Anzeige am Kontakt, Filter, Liste der Haushalte; optional bei Rundschreiben ein Brief je Haushalt. |
| I-3 | **Keine Familienbeiträge:** Beiträge bleiben je Person (Familien-Pooleintrag für eine Person, abweichende Zahler wie bisher); der Haushalt zeigt das nur an. |
| I-4 | **Gesetzliche Vertretung:** Am minderjährigen Mitglied eine oder zwei Vertretungen – ein bestehender Kontakt oder Name, Anschrift und E-Mail frei –, dazu „Zustimmung zur Mitgliedschaft erteilt am“. Hinweis in der Mitgliedsmaske bei unter 18 ohne Vertretung, Filter „Minderjährig ohne Vertretung“; aus Portal-Anträgen vorbelegt. |
| I-5 | **Ehrungen:** Ehrungsarten als Stammdaten (Name, optional „ab X Jahren Mitgliedschaft“); je Person Art, Datum der Verleihung und Bemerkung, mehrere möglich, mit Verlauf. Filter und Liste „Ehrungen“ als PDF, CSV und Excel. |
| I-6 | **Jubiläen 10, 25, 40, 50 und 60 Jahre** (unter Einstellungen änderbar): Liste für einen Zeitraum (vorbelegt: dieses Jahr) mit Datum, Jahren, Name und bereits verliehenen Ehrungen; Grundlage ist das Eintrittsdatum. |
| I-7 | **Anrechenbares Eintrittsdatum:** Gerechnet wird ab dem Eintrittsdatum; bei Wiedereintritt lässt sich ein abweichendes „anrechenbares Eintrittsdatum“ setzen (neues optionales Feld). |
| I-8 | **Rechte wie bei Funktionen:** Stammdaten (Gruppen, Ehrungsarten, Jubiläumsjahre) mit `members.functions`, Zuordnung an der Person mit `members.write`, Ansehen mit `members.read`, Listen mit `members.export`. Keine neuen Rechte. |

Umsetzung in Teilschritten: Gruppen (I-1); Haushalte (I-2, I-3); gesetzliche Vertretung (I-4); Ehrungen und Jubiläen
(I-5 bis I-7); Oberfläche und Abschluss. Umgesetzt mit 0.7.5; die Festlegungen der Entwicklung stehen in §10.1.

### 10.1 Festlegungen der Entwicklung (vom Verein am 29.12.2026 wie umgesetzt bestätigt, OE-41)

| Nr. | Festlegung |
|---|---|
| JJ-1 | **Gruppen:** Bezeichnung eindeutig (ohne Unterschied der Groß- und Kleinschreibung), höchstens 5 Ebenen, keine Schleife. Löschen nur ohne Zuordnungen und ohne Untergruppen, sonst deaktivieren. Der Filter „Gruppe (heute)“ schließt Untergruppen ein und zählt nur heute gültige Zugehörigkeiten. Die Leitung ist ein freier Text, keine Verknüpfung mit einem Kontakt. |
| JJ-2 | **Haushalt:** Ein Kontakt gehört höchstens einem Haushalt an; ein Haushalt umfasst höchstens 30 Personen. Verlässt die letzte Person den Haushalt, wird er aufgelöst. Anonymisierte Kontakte lassen sich nicht aufnehmen. Die Bezeichnung muss nicht eindeutig sein. |
| JJ-3 | **Ein Brief je Haushalt:** Kästchen je Rundschreiben, Voreinstellung aus. Es betrifft nur Briefe: In jedem Haushalt erhält zuerst ein Elternteil, dann Partner/in, sonstige, zuletzt ein Kind den Brief, bei gleicher Rolle die Person, die in der Empfängerliste zuerst steht. Die übrigen werden mit Grund („Brief geht an …“) übersprungen. E-Mails gehen weiter an jede Person. |
| JJ-4 | **Gesetzliche Vertretung:** höchstens zwei je Kontakt; verknüpft (Angaben des Kontakts gelten, keine Kopie) oder frei erfasst (Name Pflicht). Nicht sich selbst, kein anonymisierter Kontakt, derselbe Kontakt nicht doppelt. Eine Vertretung bleibt nach dem 18. Geburtstag eingetragen, bis sie jemand entfernt. |
| JJ-5 | **Minderjährig** heißt: Person mit Geburtsdatum, am heutigen Tag (Berliner Datum) unter 18 Jahren; wer am 29.02. geboren ist, wird in Gemeinjahren am 28.02. volljährig. Organisationen und Personen ohne Geburtsdatum erhalten keinen Hinweis. |
| JJ-6 | **Zustimmung und Portal:** Das Zustimmungsdatum darf nicht in der Zukunft liegen. Bei Annahme eines Aufnahmeantrags mit Vertretung entsteht eine frei erfasste Vertretung mit Name und E-Mail aus dem Antrag; Zustimmungsdatum ist der Tag, an dem die Vertretung den Antrag bestätigt hat. Der Hinweis in der Notiz bleibt zusätzlich bestehen. |
| JJ-7 | **Ehrungen:** Ehrungsart eindeutig, „ab Jahren“ optional von 1 bis 100. Deaktivierte Arten lassen sich nicht neu verleihen; bestehende Ehrungen bleiben änderbar. Kein Verleihungsdatum in der Zukunft. Löschen einer Art nur, solange sie nie verliehen wurde. |
| JJ-8 | **Jubiläen:** 1 bis 20 Jubiläumsjahre zwischen 1 und 100. Jubiläumstag ist der Jahrestag des anrechenbaren Eintrittsdatums, sonst des Eintrittsdatums (29.02. → 28.02.). Es zählen nur Mitglieder, die am Jubiläumstag nicht ausgetreten sind, aus dem aktuellen Filter der Mitgliederliste. Zeitraum höchstens 366 Tage, vorbelegt mit dem Kalenderjahr. „Mögliche Ehrung“: aktive Arten, deren „ab Jahren“ erreicht ist und die die Person noch nicht hat. |
| JJ-9 | **Anonymisierung:** Es entfallen die eigenen Vertretungen, das Zustimmungsdatum und die Haushaltszugehörigkeit. Gruppen, Ehrungen und das anrechenbare Eintrittsdatum bleiben wie Funktionen und Mitgliedszeitraum. Ist der anonymisierte Kontakt selbst als Vertretung eines anderen eingetragen, bleibt die Verknüpfung bestehen und zeigt „Anonymisiert“; die Vertretung ist dann neu einzutragen. |
| JJ-10 | **Listen und Umfang:** Die Haushaltsliste nennt alle Haushalte, denen mindestens ein Kontakt aus der Auswahl angehört, mit allen ihren Personen. Höchstens 5.000 Einträge je Liste, jeder Abruf im Audit-Protokoll. Nicht enthalten: Familienbeiträge je Haushalt (I-3), Post an Minderjährige „zu Händen“ der Vertretung, Benachrichtigung über anstehende Jubiläen, Jubiläen in der Übersicht. |

## 11. Version 0.7.6 – Budgets, Plan-Ist und Export für die Steuerberatung (V-A-03): Entscheidungen BU-1 bis BU-8 (entschieden 29.12.2026)

| Nr. | Entscheidung des Vereins |
|---|---|
| BU-1 | **Ebene:** Je Geschäftsjahr ein Planbetrag für eine Kosten-/Erlösart, eine Verwendung oder ein Projekt, auch kombiniert (z. B. Projekt „Sommerfest“ × Art „Verpflegung“). Die Kategorie zeigt die Summe ihrer Arten. |
| BU-2 | **Richtung:** Einnahmen und Ausgaben werden geplant; Plan-Ist zeigt Einnahmen, Ausgaben und Ergebnis. Gewarnt wird nur bei Ausgaben über Plan. |
| BU-3 | **Warnung:** gelb ab 90 % (einstellbar), rot über 100 %; auf der Budgetseite, als Kachel in der Übersicht und als Hinweis beim Zuordnen einer Buchung. Nie eine Sperre. |
| BU-4 | **Ist:** Summe der zugeordneten Teilpositionen nach Buchungstag wie in den Auswertungen; der festgeschriebene Anteil wird getrennt gezeigt. |
| BU-5 | **Förderprojekte:** Das Förderbudget bleibt das Gesamtbudget über die Laufzeit; Jahresbudgets sind eigene Planwerte, die Budgetseite zeigt beim Projekt beides. |
| BU-6 | **Kontenzuordnung:** Kontonummer (Ziffern, 1–8 Stellen) je Kosten-/Erlösart und je Vereinskonto bzw. Kasse (Gegenkonto); keine Vorbelegung mit einem Kontenrahmen. Fehlende Nummern meldet der Export als Hinweis. |
| BU-7 | **Export:** nur festgeschriebene Teilpositionen im frei gewählten Zeitraum (Buchungstag); ist der Zeitraum nicht abgeschlossen oder fehlt etwas, steht „vorläufig“ im Kopf mit der Anzahl offener Buchungen. Umbuchungen erscheinen als Geldtransit zwischen den Vereinskonten. Kein DATEV-Format. |
| BU-8 | **Rechte:** Budgets und Kontonummern pflegen mit `accounting.master_data`, ansehen mit `accounting.read`, Export mit `accounting.export`. Keine neuen Rechte. |

Umsetzung in Teilschritten: Budgets mit Plan-Ist und Warnungen (BU-1 bis BU-5); Kontenzuordnung und Export (BU-6,
BU-7); Oberfläche und Abschluss.

### 11.1 Festlegungen der Entwicklung (vom Verein am 29.12.2026 wie umgesetzt bestätigt, OE-42)

| Nr. | Festlegung |
|---|---|
| KK-1 | **Geschäftsjahre und Umfang:** Budgets für die letzten 10 bis zu den nächsten 5 Geschäftsjahren, höchstens 1.000 je Jahr. Je Geschäftsjahr, Richtung und Kombination aus Art, Verwendung und Projekt gibt es ein Budget. Eine Verwendung setzt ihre Art; die Richtung muss zur Art passen (Art „beides“ passt zu beiden). Ein Budget nur für ein Projekt gibt es je Richtung einmal. Löschen ist jederzeit möglich, auch im abgeschlossenen Geschäftsjahr; Buchungen ändert das nicht. |
| KK-2 | **Ist und Überschneidung:** Ist = zugeordnete Teilpositionen nach Buchungstag im Geschäftsjahr, ohne Umbuchungen und Stornos. Budgets können sich überschneiden (Art allein und dieselbe Art im Projekt); dann zählt dieselbe Teilposition in beiden, mit Hinweis. Die Summen über alle Budgets zählen sie mehrfach; daneben steht das Ist des Geschäftsjahres insgesamt. Die Kategorie zeigt die Summe ihrer Budgets. |
| KK-3 | **Stand:** nur bei Ausgaben. „Warnschwelle erreicht“ ab der Schwelle (50 bis 100 %, Voreinstellung 90 %, gilt für alle Jahre), „überschritten“ über 100 %. Ein Plan von 0 € mit Ausgaben gilt als überschritten. Einnahmen haben keinen Stand. Prozent ganzzahlig gerundet. |
| KK-4 | **Förderbudget:** Beim Förderprojekt stehen das bewilligte Förderbudget und die Ausgaben des Projekts über alle Zeiträume, unabhängig vom Geschäftsjahr. |
| KK-5 | **Vorjahr übernehmen:** kopiert Plan und Notiz aller Budgets des Vorjahres; schon vorhandene Kombinationen bleiben unverändert. |
| KK-6 | **Hinweis beim Zuordnen:** nur bei Ausgaben und mit `accounting.write`; er zeigt Ausgabenbudgets, die mit der Eingabe die Warnschwelle erreichen oder überschreiten. Die bisherige Zuordnung desselben Umsatzes zählt nicht doppelt. Speichern bleibt möglich. Die Kachel „Budgets“ in der Übersicht erscheint nur, wenn für das laufende Geschäftsjahr Budgets geplant sind. |
| KK-7 | **Kontonummern:** Ein leeres Feld entfernt die Nummer. Dieselbe Nummer darf mehrfach vorkommen (z. B. mehrere Arten auf ein Konto). Das Speichern einer Kosten-/Erlösart unter Klassifikation lässt die Nummer unberührt. Pflege auf der Seite Finanzen → Steuerberatung. |
| KK-8 | **Export für die Steuerberatung:** Zeitraum höchstens 10 Jahre, höchstens 50.000 Teilpositionen. Umbuchungen zählen nach dem Buchungstag des Ausgangs, mit beiden Gegenkonten (Spalte Gegenkonto = abgebendes, Spalte Konto = empfangendes Vereinskonto). „Vorläufig“, wenn der Zeitraum nicht lückenlos abgeschlossen ist oder Umsätze darin nicht festgeschrieben sind; die Anzahl dieser Umsätze steht im Kopf. Fehlende Kontonummern werden genannt, die Zeilen trotzdem exportiert. Kein PDF, kein DATEV. |
