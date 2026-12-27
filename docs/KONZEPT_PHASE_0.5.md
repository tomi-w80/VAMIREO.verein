# Feinkonzept Phase 0.5 – Buchungen, Belege, Förderprojekte und Auswertungen

| Merkmal | Wert |
|---|---|
| Stand | 25.12.2026; §1 bis §3 für Version 0.5.0 (Klassifikation, Teilpositionen) 0.5.1 (Vorbelegung, Festschreiben, Korrektur, Periodenabschluss), 0.5.2 (Belege), 0.5.3 (Auswertungen) und 0.5.4 (Förderprojekte) umgesetzt; alle Fragen P-1 bis P-15 entschieden; Festlegungen L-1 bis L-9 am 25.12.2026 vom Verein bestätigt (§3.1); Festlegungen M-1 bis M-9 am 26.12.2026 vom Verein bestätigt (§3.2, OE-26); N-1 bis N-8 bestätigt (§3.3, OE-27); Festlegungen O-1 bis O-10 am 26.12.2026 vom Verein bestätigt (§3.4, OE-28) |
| Grundlage | Pflichtenheft §7 (V-K-01 bis V-K-06), §8 (V-D-01 bis V-D-04), §9 (V-A-01 bis V-A-03), §12, §14 (AT-07 bis AT-11); VAMIREO.sys Fassung 1.3 (unverändert, Blob `e81d45b`) |
| Entscheidungen | OE-10 (Klassifikation, Projekte, Sphären), OE-15 (Aufbewahrung und Löschung); Fragen in `ENTSCHEIDUNGSVORLAGE_0.5.md` (P-1 bis P-15) |
| Baut auf | Phase 0.4: Vereinskonten, Umsätze und Kassenbuchungen (`account_transactions`, unveränderlich), Kontoauszug-Import mit Original, Zahlungszuordnung zu Rechnungen, Umbuchungen |

Dieses Dokument beschreibt, **wie** Phase 0.5 umgesetzt werden soll. Wo eine fachliche Regel offen ist, steht der
Verweis auf die Frage in der Entscheidungsvorlage (z. B. **P-5**). Die Anwendung bleibt eine
**Einnahmen-/Ausgabenrechnung** (V-K-04); sie behauptet weder eine doppelte Buchführung noch steuerliche Konformität.

## 1. Zuschnitt in Teilversionen

| Version | Inhalt | Anforderungen | Abnahme | Braucht vorher |
|---|---|---|---|---|
| **0.5.0** | **Klassifikation** als Stammdaten (Kategorie → Kosten-/Erlösart → Verwendung, Projekte als Liste), sortier-, deaktivier- und historisierbar, kaskadierende Auswahl mit Serverprüfung; optional Startbestand aus der Vorschlagsliste. **Buchung je Umsatz** mit beliebig vielen **Teilpositionen**, centgenaue Summenkontrolle, Status offen → teilweise → vollständig zugeordnet | V-K-01, V-K-02, V-K-03 | AT-07, AT-11 (Teil) | P-1 bis P-4 |
| **0.5.1** | **Vorbelegung** aus Zahlungszuordnungen (Beitrag bzw. Erlös der Rechnung → Klassifikation), **Festschreiben** mit Belegnummer, Korrektur nur als nachvollziehbare Neuzuordnung, **Periodenabschluss** mit Sperre und begründeter Wiederöffnung; Vereinssphären (falls gewünscht) | V-K-04, V-K-05 | – | P-4 bis P-8 |
| **0.5.2** | **Belege**: Upload (mehrfach, Drag & Drop) mit Virenprüfung und Positivliste, Typ, Nummer, Datum, Aussteller, an Buchung oder Teilposition, ein Beleg an mehreren Buchungen; **Kontoauszug-PDF** als Belegtyp mit Konto und Zeitraum; Belegstatus („Beleg fehlt“) | V-D-01, V-D-02 (Teil) | AT-08 | P-9 bis P-11 |
| **0.5.3** | **Auswertungen**: interne Umsatzübersicht (Tag, Monat, Zeitraum; PDF und CSV, gekennzeichnet „kein Bank-Original“), frei filterbare Auswertung mit Aufklappen bis zur Teilposition, Jahresübersicht nach Monat und Kategorie, fehlende Belege, Kassenbericht, Export für Kassenprüfung (CSV und PDF) | V-D-02, V-A-01, V-A-02, V-K-05 (Kassenbericht) | AT-09, AT-11 | P-12, P-14 |
| **0.5.4** | **Förderprojekte**: Fördergeber, Bescheid, Laufzeit, Budget, Eigenanteil, förderfähige Kostenarten bzw. Verwendungen, Stichtag; zweckgebundene Einnahmen, Ausgaben, Restmittel, fehlende Nachweise; **Nachweispaket** (PDF-Übersicht und ZIP mit Originalen und Manifest) | V-D-03, V-D-04 | AT-10 | P-13 |

**Nicht in Phase 0.5:** Mitgliederstatistik und Beitragsabrechnung Soll/Ist als eigener Bericht (V-A-02; Teile gibt es
schon in den offenen Posten) folgen mit 0.7, ebenso XLSX, Vorjahresvergleich, Budgets/Plan-Ist (V-A-03, SOLL) und
wiederverwendbare Aufteilungsregeln (V-K-06, KANN). DATEV nur nach bestätigter Spezifikation (V-A-03).

## 2. Datenmodell (Entwurf)

Grundsatz aus Phase 0.4: Der Umsatz bzw. die Kassenbuchung (`account_transactions`) bleibt **unverändert**. Die
fachliche Zuordnung liegt getrennt daneben (V-K-01). Umbuchungen zwischen Vereinskonten (0.4.3) werden nicht
klassifiziert und zählen in keiner Auswertung als Einnahme oder Ausgabe (V-A-01 „Transfers neutral“).

| Tabelle | Inhalt | Regeln |
|---|---|---|
| `class_categories` | Code, Name, Richtung (Einnahme, Ausgabe, beides), Sortierung, aktiv, gültig von/bis | Code eindeutig; verwendete Werte nur deaktivieren, nie löschen |
| `class_types` | Kosten-/Erlösart: Kategorie, Code, Name, Richtung, Vorgabe-Sphäre (P-8), Sortierung, aktiv, gültig von/bis | gehört genau einer Kategorie; Richtung passt zur Kategorie |
| `class_purposes` | Verwendung: Kosten-/Erlösart, Code, Name, optional Projekt, Sortierung, aktiv, gültig von/bis | gehört genau einer Kosten-/Erlösart; „Allgemein“ je Art möglich (P-2) |
| `class_name_history` | frühere Namen und Codes mit Zeitraum | Umbenennungen bleiben nachvollziehbar (V-K-02) |
| `projects` | Code, Name, Art (Projekt oder Förderprojekt), Laufzeit, aktiv; bei Förderprojekten Fördergeber, Aktenzeichen, Budget, Eigenanteil, förderfähige Arten/Verwendungen, Berichtsstichtag (0.5.4) | gemeinsame Projekt-ID über mehrere Verwendungen (V-K-02) |
| `bookings` | je Umsatz höchstens eine aktive Buchung: Status (offen, teilweise, vollständig, festgeschrieben), Belegnummer (P-5), eigener Buchungstext, festgeschrieben am/von, Version | Umbuchungen erhalten keine Buchung; festgeschriebene Buchungen unveränderlich (Datenbank-Trigger wie bei Umsätzen) |
| `booking_splits` | Teilposition: Betrag, Kategorie, Kosten-/Erlösart, Verwendung, Projekt, Sphäre, Kommentar, Herkunft (von Hand, Vorbelegung aus Rechnung) | Summe der Teilbeträge = Umsatzbetrag, centgenau, Vorzeichen wie der Umsatz; Kombination serverseitig geprüft |
| `booking_corrections` | Korrektur einer festgeschriebenen Buchung: alte und neue Buchung, Grund, am/von | alte Buchung bleibt lesbar, Auswertungen nutzen nur die aktive (V-K-04). **Umgesetzt in 0.5.1 ohne eigene Tabelle:** die neue Buchung verweist mit `replaces_id` auf die alte, die alte trägt ersetzt am/von und Grund (`DATENMODELL.md` §3k) |
| `period_locks` | Abschluss je Zeitraum (P-7): von, bis, abgeschlossen am/von, Abstimmung (Salden je Konto), wiedergeöffnet am/von mit Grund | in einem abgeschlossenen Zeitraum keine neuen Umsätze, Kassenbuchungen, Zuordnungen oder Korrekturen |
| `documents` | Beleg: Typ, Nummer, Datum, Aussteller, Beschreibung, Dateiname, MIME-Typ, Größe, SHA-256, Original (verschlüsselt im Dokumentenverzeichnis), Virenprüfung, hochgeladen am/von | Original nie verändert; gebundene Belege nicht löschbar (V-D-01, OE-15) |
| `document_links` | Beleg ↔ Buchung oder Teilposition, ↔ Projekt, ↔ Rechnung | ein Beleg an mehreren Buchungen ohne Kopie |
| `bank_statements` | Kontoauszug-PDF: Konto, Auszugsnummer, Zeitraum, Salden laut Auszug, Beleg | verknüpft mit den Umsätzen des Zeitraums (V-D-02) |

## 3. Abläufe

**Zuordnen (0.5.0):** Finanzen → **Buchungen** zeigt alle Umsätze und Kassenbuchungen eines Zeitraums mit Status.
Eine Buchung öffnet die Detailansicht: oben der Umsatz im Original (Banktext, Gegenpartei, IBAN, Referenz), darunter
die Teilpositionen. Jede Teilposition wählt kaskadierend Kategorie → Kosten-/Erlösart → Verwendung; die Auswahl zeigt
nur gültige und aktive Werte passender Richtung. Die Restdifferenz steht sichtbar unter den Teilpositionen; „vollständig
zugeordnet“ erst bei Differenz 0,00 €. Beispiel aus dem Pflichtenheft: 120 € Telekom → 50 € Verwaltung, 40 € Projekt A,
30 € Projekt B, jeweils Betriebskosten / Telefon-Internet.

**Vorbelegung (0.5.1, P-4):** Ist ein Zahlungseingang einer Rechnung zugeordnet (0.4.0), kennt die Anwendung die
Rechnungspositionen: Beitrag aus dem Pool bzw. Erlös. Jeder Pooleintrag und jeder Erlös erhält eine Vorgabe-Klassifikation;
daraus entstehen die Teilpositionen automatisch (Herkunft „aus Rechnung“). Ein Rest (z. B. Überzahlung, K-6) bleibt
unzugeordnet.

**Festschreiben (0.5.1, P-6):** Vollständig zugeordnete Buchungen werden einzeln oder gesammelt festgeschrieben; dabei
entsteht die Belegnummer (P-5). Danach sind Buchung und Teilpositionen unveränderlich; eine Korrektur legt eine neue
Buchung mit Grund an, die alte bleibt in der Historie (V-K-04).

**Periodenabschluss (0.5.1, P-7):** Abschluss eines Zeitraums nach Abstimmung: alle Buchungen festgeschrieben, Salden je
Konto bestätigt. Danach gesperrt; Wiederöffnen nur mit eigenem Recht und Begründung, mit Audit-Eintrag.

**Belege (0.5.2):** Upload an der Buchung, an einer Teilposition oder zunächst ohne Zuordnung (Belegeingang). Prüfung
wie beim Kontoauszug-Import: Virenscanner, MIME-Typ nach Inhalt, Positivliste, Größenlimit (P-9: PDF, XML, JPEG,
PNG, WebP, DOCX, XLSX bis 20 MB). Office-Dateien nur ohne Makros: DOCM, XLSM und die alten Formate DOC/XLS werden
abgelehnt, ebenso DOCX/XLSX mit eingebettetem Makroprojekt (`vbaProject.bin`); die Vorschau zeigt Office-Dateien nicht
an, sie werden nur heruntergeladen. Vorschau getrennt vom
Original. Belegstatus je Buchung: vorhanden, fehlt, nicht nötig (z. B. Bankgebühren laut Kontoauszug).

**Auswertungen (0.5.3):** Grundlage sind ausschließlich die **Teilpositionen** aktiver Buchungen (kein Doppelzählen,
V-K-03); unzugeordnete Beträge erscheinen getrennt; Umbuchungen neutral. Datumsfeld ist das Buchungsdatum des Umsatzes
(Zuflussprinzip der Einnahmen-/Ausgabenrechnung). Jede Auswertung zeigt Filter, Datumsfeld und Erstellungszeitpunkt.

**Förderprojekte (0.5.4):** Teilpositionen einem Projekt zuordnen; mehrere Finanzierungsquellen durch Aufteilung.
Projektseite mit Budget, zweckgebundenen Einnahmen, Ausgaben, Restmitteln und fehlenden Nachweisen. Nachweispaket je
Projekt und Zeitraum mit Manifest (Dateinamen, IDs, Prüfsummen), wiederholbar zum Stichtag; als „unvollständig“
gekennzeichnet, wenn zu einer Position Rechnung oder Zahlungsnachweis fehlt.

### 3.1 Festlegungen der Entwicklung zu 0.5.1 (L-1 bis L-9, am 25.12.2026 vom Verein wie umgesetzt bestätigt)

| Nr. | Festlegung |
|---|---|
| L-1 | Vorbelegung einer Beitragsrechnung anteilig nach Grundbetrag und zzgl. Betrag; ohne eigene Vorgabe für den zzgl. Betrag gilt die des Beitrags. Rechnungen über Erlöse anteilig nach den Bruttobeträgen ihrer Positionen; Rundung centgenau nach dem größten Rest. Ohne Vorgabe bleibt der Anteil offen. |
| L-2 | Vorbelegung nur, solange keine Person die Buchung gespeichert hat; danach bleibt die Zuordnung von Hand unverändert. Lösen der Zahlungszuordnung entfernt die vorbelegten Teilpositionen. „Vorbelegung nachholen“ wirkt auf alle noch nicht von Hand bearbeiteten Buchungen. |
| L-3 | Das Jahr der Belegnummer ist das Geschäftsjahr, benannt nach dem Jahr seines Beginns (z. B. Geschäftsjahr 01.07.2026–30.06.2027 → `2026-…`). Beim gemeinsamen Festschreiben werden die Nummern in der Reihenfolge des Buchungstags vergeben, ohne Lücken. |
| L-4 | Das Kürzel des Kontos wird aus der Kontoart vorbelegt (KASSE, BANK, ab dem zweiten Konto mit Ziffer), ist frei änderbar (A–Z, 0–9, bis 12 Zeichen, eindeutig) und nach dem ersten Beleg unveränderlich. |
| L-5 | Festgeschrieben werden nur vollständig zugeordnete Buchungen; neutrale Umsätze nie. Ein festgeschriebener Umsatz lässt sich nicht mehr stornieren. Vier-Augen-Prinzip: Wer die Teilpositionen zuletzt gespeichert hat, schreibt nicht fest; reine Vorbelegungen zählen nicht als gespeichert. |
| L-6 | Korrektur nur festgeschriebener Buchungen, mit Grund. Es entsteht eine neue Buchung mit kopierten Teilpositionen; sie erhält beim erneuten Festschreiben eine neue Belegnummer. Die bisherige bleibt im Verlauf. Im abgeschlossenen Zeitraum ist keine Korrektur möglich. |
| L-7 | Abschluss nur vergangener Zeiträume (Ende vor heute), ohne Überschneidung mit anderen aktiven Abschlüssen, wenn alle Umsätze festgeschrieben oder neutral sind und die Salden bestätigt wurden. Die Salden werden gespeichert. „Jahresabschluss“ ist ein Abschluss, der genau ein Geschäftsjahr umfasst. |
| L-8 | Die Sperre richtet sich nach dem Buchungstag und gilt für Kassenbuchungen, Stornos (Datum des Stornos), Übernahme von Kontoauszügen, Zuordnen, Festschreiben, Korrigieren, Vorbelegen sowie Verknüpfen und Lösen von Umbuchungen. Die Zuordnung von Zahlungen zu Rechnungen (offene Posten) bleibt möglich; sie ändert eine festgeschriebene Buchung nicht. |
| L-9 | `accounting.finalize` und `accounting.close` gehören zur Rolle „Buchhaltung“. `accounting.reopen` und das neue Recht `accounting.settings` (Vier-Augen-Schalter) sind bewusst nicht in der Rolle (abweichend von §4: dort war nur `accounting.reopen` ausgenommen). |

### 3.2 Festlegungen der Entwicklung zu 0.5.2 (M-1 bis M-9, am 26.12.2026 vom Verein wie umgesetzt bestätigt, OE-26)

| Nr. | Festlegung |
|---|---|
| M-1 | Belegdateien liegen verschlüsselt (AES-256-GCM, Schlüssel aus dem Master-Key) in der Dokumentablage (Volume `documents`, Teil der Datensicherung). Die Prüfsumme wird bei jedem Abruf geprüft. Dieselbe Datei (gleiche Prüfsumme) gibt es nur einmal; ein zweiter Upload nennt den vorhandenen Beleg. |
| M-2 | Die Dateiart wird am Inhalt erkannt, nicht an der Endung. Abgelehnt werden alte Office-Formate (DOC, XLS), makrofähige Formate (DOCM, XLSM), Office-Dateien mit Makros, ZIP-Archive und XML mit DTD. Eine Vorschau im Browser gibt es nur für PDF und Bilder (abgeschottet), Word und Excel nur zum Herunterladen. |
| M-3 | Verknüpft wird mit dem Umsatz bzw. der Kassenbuchung, optional mit einer Teilposition (Nummer), nicht mit der Buchung; die Verknüpfung überdauert eine Korrektur. Hinzufügen geht immer, auch an festgeschriebene Buchungen und im abgeschlossenen Zeitraum. Lösen nur mit Grund und nur, solange die Buchung nicht festgeschrieben und der Zeitraum offen ist. |
| M-4 | Die Angaben eines Belegs (Art, Nummer, Datum, Aussteller, Betrag, Beschreibung) lassen sich ändern, bis er an einer festgeschriebenen Buchung oder in einem abgeschlossenen Zeitraum hängt. Jede Änderung steht mit altem und neuem Wert im Audit-Protokoll. |
| M-5 | Ein Kontoauszug (PDF) wird mit allen Umsätzen seines Bankkontos im angegebenen Zeitraum verknüpft, auch mit später importierten. Wird der Zeitraum geändert, entstehen die automatischen Verknüpfungen neu. Als Beleg einer Buchung zählt er nur, wenn er zusätzlich von Hand angehängt wird. |
| M-6 | Belegstatus je Umsatz: „vorhanden“, „fehlt“ oder „nicht nötig“ (neutraler Umsatz oder „Beleg nicht nötig“ mit Grund; setzen und zurücknehmen nur bei offenem Zeitraum). Das Festschreiben setzt keinen Beleg voraus; fehlende Belege zeigt die Liste mit Filter. |
| M-7 | Verwerfen nur für Belege, die nie verknüpft waren (Fehlupload), mit Grund: Die Datei wird entfernt, der Eintrag bleibt mit Grund sichtbar. Sonst lassen sich Belege nicht löschen; ein Datenbank-Trigger schützt Datei-Angaben und verhindert das Löschen. |
| M-8 | E-Rechnungen (XRechnung bzw. ZUGFeRD, UBL und CII, auch im PDF eingebettet) werden gelesen; sie füllen nur leere Angaben (Nummer, Aussteller, Datum, Betrag) und setzen die Art „Rechnung“. Keine Prüfung mit dem KoSIT-Werkzeug (P-11). |
| M-9 | Aufbewahrungsende: 31.12. des achten Jahres nach dem Belegdatum (beim Kontoauszug nach dem Zeitraumende, ohne Datum nach dem Tag der Ablage), gespeichert am Beleg (OE-15). Recht `documents.write` gehört zur Rolle „Buchhaltung“; Lesen mit den Rechten der Buchhaltung. |

**Abweichung vom Entwurf (§2):** Belege hängen am Umsatz (optional mit Teilposition), nicht an der Buchung, damit sie eine Korrektur der Buchung überdauern. Kontoauszüge sind ein Belegtyp mit Konto und Zeitraum statt einer eigenen Tabelle.

### 3.3 Festlegungen der Entwicklung zu 0.5.3 (N-1 bis N-8, am 26.12.2026 vom Verein wie umgesetzt bestätigt, OE-27)

| Nr. | Festlegung |
|---|---|
| N-1 | Grundlage aller Summen sind die Teilpositionen aktiver Buchungen nicht neutraler Umsätze. Der nicht zugeordnete Rest (Umsatzbetrag minus Teilpositionen) steht getrennt; Umbuchungen, Stornos und stornierte Umsätze sind neutral, werden nur gezählt und gehen in keine Summe ein. Datumsfeld ist der Buchungstag. Damit ist jeder Betrag genau einmal enthalten (AT-11). |
| N-2 | Offene Forderungen stehen getrennt nach heutigem Stand und gehen nicht in die Summen ein (Einnahmen-/Ausgabenrechnung, P-15). |
| N-3 | Ansehen darf, wer ein Recht der Buchhaltung hat; Herunterladen (PDF, CSV) braucht das neue Recht `accounting.export`. Die Rolle „Buchhaltung“ erhält es bei Neuinstallation, die neue Standardrolle „Kassenprüfung“ hat `accounting.read` und `accounting.export` (nur lesend); „Finanzen“ erhält es nicht. Jeder Download wird protokolliert (`reports.exported`). |
| N-4 | Die interne Umsatzübersicht enthält alle Umsätze des Kontos einschließlich neutraler, mit Anfangs-, laufendem und Endsaldo, Von und Bis jeweils einschließlich, und ist auf jeder Seite als „Interne Umsatzübersicht – kein Bank-Original“ gekennzeichnet. Hinweise: Zeitraum vor dem Anfangsdatum des Kontos (Anfangssaldo unbekannt), Zeitraum über heute hinaus, Bankkonto ohne importierte Kontoauszüge, Lücken zwischen den Zeiträumen importierter Auszüge, Endsaldo laut Auszug weicht vom berechneten ab. Übereinstimmende Salden werden als bestätigt genannt. |
| N-5 | Der Kassenbericht gilt nur für Kassen: Anfangs- und Endbestand, alle Kassenbuchungen mit Belegnummer, eine Zeile für den gezählten Bestand und Unterschriftszeilen für Kassenwart/in und Kassenprüfer/in (P-14). |
| N-6 | Der Export für die Kassenprüfung setzt ein abgeschlossenes Geschäftsjahr voraus: als Jahresabschluss oder lückenlos durch nicht wieder geöffnete Zeiträume. Er enthält je Teilposition eine Zeile (neutrale Umsätze eine Zeile mit Grund), Bestände je Konto und Summen je Kategorie (P-12). |
| N-7 | CSV: UTF-8 mit BOM, Semikolon, alle Felder in Anführungszeichen, Dezimalkomma ohne Tausenderpunkt, Datum TT.MM.JJJJ; vor der Kopfzeile Titel, Verein, Zeitraum, Filter und Erstellungszeitpunkt. Texte, die mit `=`, `+`, `-` oder `@` beginnen, werden gegen Formeln geschützt; reine Beträge bleiben Zahlen. Die Liste der Teilpositionen zeigt höchstens 500 Zeilen (Hinweis), Zeiträume höchstens 10 Jahre. |
| N-8 | Nicht in 0.5.3: XLSX, Mitgliederstatistik, Beitrags-Soll/Ist, Vorjahresvergleich, Fördermittelübersicht (0.5.4). |

### 3.4 Festlegungen der Entwicklung zu 0.5.4 (O-1 bis O-10, am 26.12.2026 vom Verein wie umgesetzt bestätigt, OE-28)

| Nr. | Festlegung |
|---|---|
| O-1 | Projekte werden weiter unter Klassifikation angelegt und als Förderprojekt gekennzeichnet (P-3). Die Förderangaben stehen auf der eigenen Seite Finanzen → Förderprojekte; Fördergeber und Budget sind Pflicht, Budget und Eigenanteil nicht negativ. Ein Projekt hat genau einen Fördergeber. |
| O-2 | Förderfähige Kosten sind eine Prüfhilfe: ganze Kosten-/Erlösarten (alle Verwendungen) oder einzelne Verwendungen. Geprüft werden nur Ausgaben; andere erscheinen als „nicht förderfähig?“. Ohne Auswahl keine Markierung. Maßgeblich bleibt der Förderbescheid. |
| O-3 | Grundlage sind die Teilpositionen aktiver Buchungen nicht neutraler Umsätze, die dem Projekt zugeordnet sind, nach Buchungstag; gezählt wird nur der Projektanteil (kein Doppelzählen, wie N-1). Restmittel = Einnahmen − Ausgaben; Restbudget = Budget − Ausgaben; der Eigenanteil wird nur angezeigt. |
| O-4 | Nachweise je Position: Beleg ist jedes mit dem Umsatz verknüpfte Dokument außer Kontoauszügen oder „Beleg nicht nötig“ (M-6). Zahlungsnachweis ist bei Bankkonten ein Kontoauszug-PDF am Umsatz (auch über den Zeitraum verknüpft, M-5), bei Kassen das Kassenbuch. Vollständig ist das Paket nur ohne fehlende Nachweise. |
| O-5 | Zeitraum vorbelegt: Beginn = Laufzeitbeginn, sonst 1. Januar des Endjahres; Ende = Stichtag des Verwendungsnachweises, sonst Laufzeitende, sonst heute. Übersicht und Paket werden bei jedem Abruf neu berechnet und nicht gespeichert; gleich bleiben sie nur bei abgeschlossenem Zeitraum und festgeschriebenen Positionen (sonst Hinweis in Oberfläche und PDF). |
| O-6 | Das Paket (ZIP) enthält `00_Uebersicht.pdf`, `01_Belegliste.csv`, die Originale der Belege (`Belege/`) und Kontoauszüge (`Kontoauszuege/`), nummeriert nach der ersten Position, jede Datei nur einmal, die Projektunterlagen und `MANIFEST.csv` mit Art, Beleg-ID, Positionen, Umsatz-IDs, SHA-256 und Größe. Fehlende Nachweise: „UNVOLLSTÄNDIG“ in Manifest und Übersicht. |
| O-7 | Kein neues Recht: Ansehen mit einem Recht der Buchhaltung, Förderangaben mit `accounting.master_data`, Projektunterlagen und geschwärzte Kopien mit `documents.write`, Downloads mit `accounting.export` (auch Rolle „Kassenprüfung“). Jeder Download steht im Audit-Protokoll (`reports.exported`, `report: funding`). Das geplante Recht `funding.manage` entfällt. |
| O-8 | Geschwärzte Kopien (P-13) sind eigene Belege mit unveränderlichem Verweis auf das Original; sie übernehmen dessen Angaben und Aufbewahrungsende, werden nie mit Umsätzen verknüpft, stehen nicht in Belegliste und Belegeingang, und von einer Kopie gibt es keine weitere Kopie. Im Paket ersetzen sie das Original nur auf Wunsch und sind als `GESCHWAERZT_` und im Manifest gekennzeichnet. Geschwärzt wird außerhalb der Anwendung. |
| O-9 | Projektunterlagen sind Belege beliebiger Art außer geschwärzten Kopien. Abgelegt gelten sie als verwendet: nicht mehr im Belegeingang, nicht verwerfbar (M-7). Entfernen vom Projekt nur mit Grund. |
| O-10 | Nicht in 0.5.4: Vorlagen und Formulare einzelner Fördergeber, mehrere Fördergeber je Projekt, automatische Schwärzung, Auswertung von „Aufbewahren bis“ (mit der Löschung der Belege, 0.5.6, Q-1). |

### 3.5 Festlegungen der Entwicklung zu 0.5.5 (Q-1 bis Q-10, am 27.12.2026 vom Verein wie umgesetzt bestätigt, OE-29)

Grundlage ist das Löschkonzept vom 25.12.2026 (OE-15, `DATENSCHUTZ.md` §4). Diese Punkte hat die Entwicklung bei der
Umsetzung selbst festgelegt; der Verein hat sie am 27.12.2026 wie umgesetzt bestätigt.

| Nr. | Festlegung |
|---|---|
| Q-1 | Umfang 0.5.5: Personen (Mitglieder und Kontakte ohne Mitgliedschaft) sowie Bankverbindungen und SEPA-Mandate. Belege, Rechnungen, Kontoauszüge, Lastschriftdateien und E-Mails (8 Jahre) und Jahresabschlüsse (10 Jahre) folgen mit 0.5.6; fällig wird davon frühestens am 01.01.2035, weil die Daten erst 2026 beginnen. |
| Q-2 | Fälligkeit einer Person: 1. Januar des vierten Jahres nach dem Bezugsjahr (3 Jahre nach Ende des Jahres). Bezugsjahr ist das **späteste** von Austrittsjahr, Jahr der letzten Rechnung oder zugeordneten Zahlung und – nur bei Kontakten ohne Mitgliedschaft – Jahr der Anlage. Ein ehemaliges Mitglied, das nach dem Austritt noch eine Rechnung erhielt, wird also später fällig (vorsichtiger als der Wortlaut von OE-15). Mitglieder ohne Austrittsdatum oder mit Austritt in der Zukunft werden nie fällig. |
| Q-3 | Fälligkeit einer Bankverbindung: Ende der Nutzung ist das früheste von „Gültig bis“, Austritt und Ende aller Mandate (widerrufen, einmaliges Mandat genutzt, verfallen); liegen letzter Einzug oder Widerruf später, zählt dieser Tag. Fällig 14 Monate danach. Bankdaten können so vor der Person gelöscht werden. |
| Q-4 | Sperrgründe: Bei Personen offene Posten (Forderung oder Guthaben), Rechnungsentwurf oder freigegebene, noch nicht festgeschriebene Rechnung, laufende Lastschrift, Beitragszahlung für ein anderes Mitglied; bei Bankverbindungen eine Position in einem noch nicht abgeschlossenen Lastschriftstapel. Gesperrte Fälle erscheinen in der Liste, lassen sich aber weder vorschlagen noch freigeben. Bei der Freigabe wird erneut geprüft. |
| Q-5 | Anonymisierung entfernt Anrede, Titel, Vorname, Namenszusatz, Anschrift mit Ortsteil, Geburtsdatum, Telefon, E-Mail, E-Rechnungsangaben, Notizen, Zusatzfelder, Ansprechpartner und alle Bankdaten; der Nachname wird „Anonymisiert“, der Eintrag archiviert und ist **nicht wiederherstellbar**. Gelöscht werden auch die Rohwerte aus Importen (Herkunft, Importzeilen) und Notizen an Beitragszuordnungen. Es bleiben Nummer (nie wiederverwendet), Personenart, Mitglied ja/nein, Eintritt, Austritt, Aktiv von/bis, Statusverlauf, Funktionen und Beitragszuordnungen ohne Notiz. Festgeschriebene Rechnungen, Lastschriftpositionen, Umsätze und versandte E-Mails behalten ihre eigene Kopie bis zur 8-Jahres-Regel (0.5.6). Ein erneuter Import ändert archivierte Kontakte nicht. |
| Q-6 | Löschen einer Bankverbindung entfernt IBAN, BIC, Kontoinhaber und Bank. Noch nicht widerrufene Mandate werden mit dem Grund „Bankdaten nach dem Löschkonzept gelöscht“ widerrufen; Nachweis, Notiz, frühere IBAN und frühere Gläubiger-ID werden geleert. Mandatsreferenz, Unterschriftsdatum, Gläubiger-ID, letzte Nutzung und Anzahl der Einzüge bleiben (Lastschriftdateien und Umsätze verweisen darauf). Gelöschte Verbindungen lassen sich nicht bearbeiten und nicht für neue Mandate wählen. |
| Q-7 | Ablauf: Vorschlagen (mit optionalem Hinweis), Freigabe nur durch eine **zweite** Person (immer, nicht abschaltbar; auch in der Datenbank geprüft). Zurückstellen eines Falls oder eines Vorschlags nur mit Grund, höchstens 5 Jahre; danach erscheint der Fall wieder. Der Verlauf zeigt die letzten 50 Ausführungen und Zurückstellungen. Das Audit-Protokoll enthält nur Kennungen, Art und Umfang, keine Namen. |
| Q-8 | Rechte: `privacy.deletions` (Löschliste ansehen, vorschlagen, freigeben, zurückstellen) und `privacy.disclosure` (Auskunft als PDF). Beide gehören zu keiner Standardrolle; die Administration erhält sie nie. Menüpunkt Mitglieder → Löschliste. |
| Q-9 | Auskunft (Art. 15 DSGVO) enthält Stammdaten, Ansprechpartner, Zusatzfelder, Funktionen, Beiträge und Spenden, Bankverbindungen (IBAN nur gekürzt), SEPA-Mandate, Rechnungen mit offenem Betrag, Zahlungen, Versand, Lastschriften, Statusverlauf, Herkunft der Daten sowie allgemeine Angaben zu Zwecken, Empfängern, Speicherdauer und Rechten. Das Audit-Protokoll (technisch, 24 Monate) ist nicht enthalten. Das PDF wird nicht gespeichert; jeder Abruf steht im Audit-Protokoll. |
| Q-10 | Keine automatische Löschung und keine Benachrichtigung: Die Liste wird bei jedem Aufruf neu berechnet. Gelöschte Daten verschwinden aus den Datensicherungen spätestens nach 30 Tagen (OE-18). |

## 4. Rechte (Entwurf)

| Recht | Zweck |
|---|---|
| `accounting.read` | Buchungen, Teilpositionen, Belege und Auswertungen ansehen (Kassenprüfung lesend, V-R-02) |
| `accounting.write` | Teilpositionen erfassen und ändern, solange nicht festgeschrieben |
| `accounting.finalize` | Buchungen festschreiben und korrigieren (Neuzuordnung mit Grund) |
| `accounting.close` | Zeitraum abschließen |
| `accounting.reopen` | abgeschlossenen Zeitraum mit Begründung wieder öffnen |
| `accounting.master_data` | Klassifikation und Projekte pflegen |
| `documents.write` | Belege hochladen und verknüpfen |
| `accounting.export` | Exporte für Kassenprüfung und Steuerberatung (V-R-02: Export ist eigenes Recht) |

Neue Standardrollen „Buchhaltung“ (alles außer `accounting.reopen`) und „Kassenprüfung“ (nur lesen und exportieren),
niemandem zugewiesen; bestehende Rollen bleiben beim Update unverändert. Die Administration erhält keines dieser Rechte.

## 5. Risiken und Grenzen

- **Steuerliche Einordnung** (Sphären, Zweckbindung, Spenden vs. Beiträge) bleibt Sache des Vereins; die Anwendung
  speichert sie nur. Keine Zuwendungsbestätigungen in Phase 0.5 (S-7).
- **Kontoauszug-PDFs** der Banken werden nicht ausgelesen (keine Texterkennung); Konto und Zeitraum gibt die Person an
  (P-10). Die maschinenlesbaren Umsätze kommen weiter aus CAMT, MT940, CSV oder dem Bankabruf.
- **Altbestand aus WISO** (Buchungen, Belege) ist nicht Teil von Phase 0.5; die Anwendung beginnt mit den Umsätzen ab
  dem Anfangsdatum der Vereinskonten (B-15 „Neubeginn ab Stichtag“).
- **Aufbewahrung und Löschung** (OE-15, entschieden 25.12.2026, `DATENSCHUTZ.md` §4): Belege tragen ab 0.5.2 ihr
  Aufbewahrungsende (8 Jahre ab Ende des Erstellungsjahres, bei Förderprojekten frühestens „Aufbewahren bis“). Gelöscht
  wird nur über die Liste „Zur Löschung fällig“ mit Freigabe im Vier-Augen-Prinzip; diese Liste und das Auskunfts-PDF
  sind eine eigene Version (Vorschlag: 0.5.5, nach den Förderprojekten). Bis dahin werden Belege nie gelöscht.
