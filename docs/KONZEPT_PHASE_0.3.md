# Feinkonzept Phase 0.3 – Beiträge, Abrechnung und Rechnungen

| Merkmal | Wert |
|---|---|
| Stand | 21.12.2026; §2.1 und §3 in Version 0.3.0 umgesetzt; §2.2 (Rechnungsentwürfe), §3a und §4 nach der Festlegung B-12 in Version 0.3.1 umgesetzt; übrige Abschnitte Entwurf |
| Grundlage | Pflichtenheft §5 (V-B-01 bis V-B-07), §12, §14 (AT-02 bis AT-04); VAMIREO.sys Fassung 1.3 (unverändert, Blob `e81d45b`) |
| Entscheidungen | OE-06 (Beiträge), OE-09 (Steuer und Dokumente), OE-13 (Changelog) – Fragen in `ENTSCHEIDUNGSVORLAGE_0.3.md` |
| Technische Grundsatzentscheidung | ADR 0003 (Rechnungs-PDF und E-Rechnung), Status **angenommen** (C-3, 21.12.2026) |

Dieses Dokument beschreibt, **wie** Phase 0.3 umgesetzt werden soll. Es legt keine fachlichen Regeln fest, die
der Verein entscheiden muss: Wo eine Regel offen ist, steht der Verweis auf die Frage in der
Entscheidungsvorlage (z. B. **B-4**). Umgesetzt sind Version 0.3.0 (§2.1, §3, §5), 0.3.1 (§2.2 Rechnungsentwürfe, §3a, §4), 0.3.2 (§3b Geschäftsjahr) und
0.3.3 (§3c Festschreibung, Storno, Briefpapier und PDF) und 0.3.4 (§3d Versand);
alles Übrige ist Entwurf.

## 1. Zuschnitt in Teilversionen

Phase 0.3 wird in fünf überprüfbare Schritte geteilt. Jeder Schritt endet mit Tests, Handbuch, Matrix und
Testreport. Die Reihenfolge folgt den Abhängigkeiten von den offenen Entscheidungen.

| Version | Inhalt | Anforderungen | Abnahme | Braucht vorher |
|---|---|---|---|---|
| **0.3.0** (umgesetzt) | Pool der Beiträge und Spenden mit Beträgen ab Datum, Zahlungsarten, Textbausteine mit sicheren Platzhaltern und Vorschau, Zuordnung je Mitglied mit zzgl. Betrag, Intervall, nächster Rechnung und Zahler | V-B-01, V-B-02, V-B-03 | AT-02 (Teil: Betrag am Rechnungsdatum) | B-1, B-2 (entschieden 21.12.2026) |
| **0.3.1** (umgesetzt) | Automatische Erzeugung der nächsten Rechnung als **Entwurf mit Freigabe** (B-12), Vorschau der fälligen Rechnungen und Fälle zur Prüfung, Schutz gegen Doppelabrechnung, Freigabe einzeln und gesammelt, Verwerfen mit erneuter Abrechnung | V-B-04 (Teil) | AT-02, AT-03 (Teil: ohne Nummern) | B-12 (entschieden 21.12.2026); B-11 offen |
| **0.3.2** (umgesetzt) | Abrechnung **nach Geschäftsjahr** je Pooleintrag mit wählbarer anteiliger Berechnung bei unterjährigem Eintritt (B-4), Anteil in Vorschau und Entwurf sichtbar | V-B-01, V-B-02, V-B-04 (Teil) | AT-02 (anteilige Beträge) | B-4, B-5 (entschieden 21.12.2026) |
| **0.3.3** (umgesetzt) | **Festschreibung** der Beitragsrechnung mit lückenlosem Nummernkreis je Dokumenttyp, **Storno**, **Briefpapier** als PDF mit freien Bereichen, **PDF** der Beitragsrechnung mit Bankverbindung, Verwendungszweck und **GiroCode**, Bankverbindung in den Vereinsstammdaten | V-B-05 (PDF), V-B-06 | AT-03 (Nummern) | S-1, S-3, S-4, B-14 (entschieden 21.12.2026), ADR 0003 |
| **0.3.4** (umgesetzt) | **Versand**: E-Mail mit PDF über die Sys-Mailwarteschlange (Anhänge), für Empfänger ohne E-Mail-Adresse eine Druckliste mit Sammel-PDF, Versandstatus | V-B-05, V-B-06 | AT-03 | B-13 (entschieden) |
| **0.3.5** | **Erlöse** und **Rechnungen** (Dokumenttyp „Rechnung“): Erlöse mit Betrag und Steuersatz bzw. Befreiungshinweis, Rechnung von Hand an Mitglied oder Kontakt, Festschreibung, PDF und Versand wie oben – **umgesetzt** (§3e) | V-B-05 | – | S-1, S-2 (entschieden) |
| **0.3.8** (umgesetzt) | E-Rechnung: XRechnung (XML) und ZUGFeRD EN 16931 (XML im PDF; PDF/A-3 nicht bescheinigt, OE-21), lokale Validierung mit dem KoSIT-Prüfwerkzeug beim Festschreiben, Archiv von Original und Prüfbericht, Gutschrift zum Storno; Eingang von E-Rechnungen folgt in Phase 0.5 | V-B-05 (E-Rechnung) | AT-04 | ADR 0003 angenommen, S-5 (E-Rechnungs-Fälle) |

Nicht in Phase 0.3: Zahlungseingang und Ausgleich (kommt mit den Bankumsätzen in 0.4), SEPA-Lastschrift (0.4),
Mahnwesen V-B-07 (SOLL, Priorisierung OE-11), Kategorien und Kosten-/Erlösarten (0.5, OE-10). Die Tarife
erhalten dafür vorbereitete, zunächst leere Felder; die Oberfläche zeigt sie erst, wenn sie wirken.

## 2. Datenmodell (Entwurf)

Erweiterung von `DATENMODELL.md` §4. Alle Beträge `numeric(12,2)` (V-K-01), alle Fachdaten als `date` in
Europe/Berlin, Zeitpunkte als UTC. Technische IDs UUIDv7.

### 2.1 Pool, Zahlungsarten, Textbausteine und Zuordnungen (0.3.0, umgesetzt)

Nach der Festlegung des Vereins (Entscheidungsvorlage, Abschnitt „Festlegung des Vereins“) ersetzt ein frei
erweiterbarer **Pool** die ursprünglich geplanten Tarifversionen mit Abrechnungsregeln.

| Tabelle | Wesentliche Spalten | Regeln |
|---|---|---|
| `contribution_types` (Pool) | `name` (eindeutig ohne Groß-/Kleinschreibung), `kind` (`contribution`/`donation`), `description`, `default_interval`, `exclusive_group`, `default_payment_term_id`, `default_text_template_id`, `active` | zugeordnete Einträge nur deaktivierbar, nicht löschbar |
| `contribution_rates` | `contribution_type_id`, `valid_from` (eindeutig je Eintrag), `amount` | neue Beträge frühestens ab heute und nach der letzten Version; nur künftige Versionen löschbar (AT-02); die erste Version darf in der Vergangenheit liegen |
| `payment_terms` | `name`, `method` (`transfer`/`cash`), `due_days`, `is_default` (höchstens einer), `active` | Fälligkeit = Rechnungsdatum + `due_days` |
| `text_templates` | `name`, `title`, `line_label`, `intro`, `closing`, `payment_note`, `is_default`, `active` | nur bekannte Platzhalter (§5); unbekannte verhindern das Speichern |
| `member_contributions` | `contact_id`, `contribution_type_id`, `additional_amount` (zzgl. Betrag), `interval`, `valid_from`, `valid_to`, `next_invoice_date`, `anchor_day`, `payer_contact_id`, `payment_term_id`, `text_template_id`, `note`, `overlap_reason`, `previous_id` | derselbe Pooleintrag überschneidet sich je Kontakt nicht (Exclusion-Constraint auf `daterange`, btree_gist); Einträge derselben `exclusive_group` nur mit `overlap_reason`; Zahler ≠ Kontakt |

Ein Wechsel (z. B. Normaltarif → ermäßigt) ist „Ändern ab“: Die Zuordnung endet am Vortag, die neue verweist
über `previous_id` auf sie. Der Betrag des Pooleintrags wird nicht in der Zuordnung gespeichert, sondern je
Rechnungsdatum **stichtagsgenau** aus `contribution_rates` ermittelt.

### 2.2 Abrechnung und Dokumente (0.3.1 und 0.3.3 umgesetzt, ab 0.3.4 Entwurf)

Nach der Festlegung B-12 gibt es keinen gesonderten Abrechnungslauf mit eigener Tabelle: Jede Zuordnung erzeugt
an ihrem Datum „Nächste Rechnung“ selbst einen Entwurf. Die zunächst geplanten Tabellen `billing_runs` und `claims`
entfallen; die Eindeutigkeit je Zuordnung und Zeitraum sichert `invoices` selbst (DATENMODELL.md §3b).

| Tabelle | Wesentliche Spalten | Regeln |
|---|---|---|
| `invoices` (0.3.1) | Zuordnung, Mitglied, Empfänger, Pooleintrag, Zeitraum, Rechnungsdatum, Fälligkeit, Beträge, Zahlungsart, Textbaustein, `status` (`draft`/`approved`/`discarded`), `origin`, Freigabe und Verwerfen mit Person, Zeit und Grund | **eindeutig je Zuordnung und Zeitraumbeginn, solange nicht verworfen** (partieller Unique-Index) – Schutz gegen Doppelabrechnung auch bei parallelen Läufen und Wiederholung (AT-03) |
| `invoices` (Ergänzung 0.3.3) | `document_type`, `number`, `number_range_id`, `status`, `issue_date`, `service_period`, `due_date`, `payment_method`, `payment_reference`, `recipient_snapshot`, `issuer_snapshot`, `text_snapshot`, `total`, `corrects_invoice_id`, `finalized_at`, `send_status` | nach Festschreibung unveränderlich (Datenbank-Trigger); Korrektur nur über Storno-/Korrekturdokument mit Verweis; Versandstatus getrennt vom Rechnungsstatus |
| `invoice_lines` | `invoice_id`, `claim_id`, `label`, `period`, `quantity`, `unit_amount`, `amount`, `tax_rate`, `tax_category` | Summe der Positionen = `total` (Prüfung vor Festschreibung) |
| `number_ranges` | `document_type`, `prefix`, `year`, `next_value`, `width` | **lückenlose** Vergabe unter Zeilensperre in derselben Transaktion wie die Festschreibung (keine Datenbank-Sequenz, die bei Abbruch Lücken lässt) |
| `einvoice_documents` (umgesetzt 0.3.8 statt `invoice_files`) | `invoice_id`, `kind` (`invoice`/`cancellation`), `format`, `number`, `xml`, `sha256`, `report`, `validator` | je Rechnung und Art eindeutig; unveränderlich (Trigger); die PDFs liegen weiter in `rendered_documents` |

## 3. Perioden und Berechnung (umgesetzt in 0.3.0)

- Der Abrechnungszeitraum beginnt am Datum **„Nächste Rechnung“** der Zuordnung und dauert ein Intervall
  (monatlich, vierteljährlich, halbjährlich, jährlich; einmalig = nur dieser Tag). Das ist die Grundlage
  „individuell“ ohne Kalenderbezug und ohne zeitanteilige Berechnung (B-2); „nach Geschäftsjahr“ siehe §3b.
- Nach jeder Rechnung rückt „Nächste Rechnung“ um ein Intervall weiter (ab 0.3.1). Der Tag im Monat bleibt über
  kurze Monate erhalten (`anchor_day`: 31.01. → 28./29.02. → 31.03.).
- **Betrag** = Betrag des Pooleintrags am Rechnungsdatum + zzgl. Betrag der Person (`Decimal`, zwei Nachkommastellen).
  AT-02: Ein ab 01.01. gültiger neuer Betrag wirkt nur auf Rechnungen mit Datum ab 01.01.
- Ende der Zuordnung (Austritt): Liegt „Nächste Rechnung“ danach, entfällt sie; keine Erstattung (B-5, entschieden).
- Hat der Pooleintrag am Rechnungsdatum noch keinen Betrag, zeigt die Vorschau das an; abgerechnet wird ab 0.3.1
  nur mit Betrag.
- Archivierte Kontakte erhalten keine neuen Zuordnungen. Ob für Kontakte ohne Mitgliedschaft (z. B. Spender)
  Rechnungen entstehen, folgt der Zuordnung.

Die Berechnung ist eine reine Funktion ohne Datenbankzugriff (`app/domain/contributions.py`) mit Tabellentests
(Monatsende, Schaltjahr, einmalig, Betrag am Stichtag).

## 3a. „Die nächste Rechnung erzeugt sich selbst“ (umgesetzt in 0.3.1)

Festlegung des Vereins vom 21.12.2026 (B-12): **Entwurf mit Freigabe.** Ein täglicher Hintergrundlauf (05:23 Uhr
Europe/Berlin) erzeugt für jede Zuordnung mit „Nächste Rechnung“ ≤ heute je fälligem Zeitraum einen Entwurf und setzt
das Datum um ein Intervall weiter (einmalig bzw. nach dem Ende der Zuordnung: kein weiteres Datum).

- Eindeutig je Zuordnung und Zeitraumbeginn: Zeilensperre mit `SKIP LOCKED` je Zuordnung und partieller
  Unique-Index; ein paralleler Lauf überspringt gesperrte Zuordnungen, ein wiederholter Lauf findet nichts mehr.
- Keine Rechnung über 0,00 € (B-10, entschieden 21.12.2026): Beitragsfreie Zeiträume werden ohne Rechnung
  übersprungen; „Nächste Rechnung“ rückt weiter, das Audit-Protokoll zählt sie.
- Nichts wird stillschweigend entschieden. Kein Entwurf, „Nächste Rechnung“ bleibt stehen und der Fall erscheint
  „zur Prüfung“, wenn am Rechnungsdatum kein Betrag besteht, Mitglied oder
  Zahler archiviert sind oder mehr als 12 Zeiträume ab dem Abrechnungsbeginn nachzuholen wären (z. B. nach Import).
- Abrechnungsbeginn (B-15, umgesetzt 0.3.2): Zeiträume, die vor dem Stichtag beginnen, werden nicht abgerechnet
  (Altbestand aus WISO); „Nächste Rechnung“ rückt über sie hinweg, sie zählen nicht zur Grenze von 12 Zeiträumen,
  Vorschau, Ergebnis und Audit-Protokoll nennen ihre Zahl. Ohne Stichtag gilt das nicht.
- Benachrichtigung an alle mit `billing.prepare` oder `billing.approve`, wenn neue Entwürfe entstanden sind.
- Die Erzeugung folgt der Abrechnungsgrundlage des Pooleintrags (B-4, §3b) und B-5 (keine Erstattung,
  abgerechnete Zeiträume bleiben); da jeder Entwurf freigegeben werden muss, lassen sich abweichende Einzelfälle
  vor der Freigabe verwerfen.

## 3b. Abrechnung nach Geschäftsjahr, anteilige Berechnung (umgesetzt in 0.3.2)

Festlegung des Vereins vom 21.12.2026 (B-4, B-5): „Ich brauche die Option Geschäftsjahr. Wenn ein Mitglied unterjährig
eintritt, zahlt es nur einen Anteil vom Jahr. Das kann aber bei jeder Satzung variieren und muss in den Stammdaten
definierbar sein.“ Austritt: keine Erstattung.

- **Wo eingestellt:** je Pooleintrag (verein → Beiträge → Pool), Recht `contributions.write`. Der Beginnmonat des
  Geschäftsjahres kommt aus den Organisationsdaten (sys → Organisation, `fiscal_year_start_month`). So kann ein
  Verein z. B. den Beitrag nach Geschäftsjahr und eine Spende individuell abrechnen.
- **Raster:** Bei „nach Geschäftsjahr“ beginnen die Zeiträume am Geschäftsjahresbeginn und je nach Intervall jedes
  Jahr, Halbjahr, Quartal oder jeden Monat (Beispiel Geschäftsjahr ab 01.07., halbjährlich: 01.07. und 01.01.).
  Der Ankertag gilt dann nicht. Einmalige Beträge werden weder ausgerichtet noch anteilig berechnet.
- **Unterjähriger Beginn** (z. B. Eintritt am 15.08.): Der Zeitraum reicht vom Datum „Nächste Rechnung“ bis zum Ende
  des Rasterzeitraums; danach beginnt jeder Zeitraum am Rasteranfang. Anteil nach Regel des Pooleintrags:

  | Regel | Eintritt 15.08., jährlich, Geschäftsjahr = Kalenderjahr |
  |---|---|
  | keine | voller Betrag |
  | monatsweise, angefangener Monat zählt voll | 5/12 (August–Dezember) |
  | monatsweise ab Folgemonat (Beginn am 1. zählt den Monat) | 4/12 (September–Dezember) |
  | je angefangenes Quartal | 6/12 (3. und 4. Quartal) |
  | je angefangenes Halbjahr | 6/12 |
  | taggenau | 139/365 |

  Zusätzlich wählbar: **beitragsfrei bei Beginn in den letzten N Monaten des Geschäftsjahres** (z. B. N = 3:
  Eintritt ab 01.10. → kein Betrag bis 31.12., B-10: keine Nullrechnung) und ob der **zzgl. Betrag** ebenfalls
  anteilig berechnet wird (Vorgabe ja). Rundung kaufmännisch auf den Cent je Betrag (Pooleintrag, zzgl. Betrag).
- **Nachvollziehbarkeit:** Der Entwurf hält den Anteil fest (`share_numerator`, `share_denominator`, `share_unit`)
  und zeigt ihn an („anteilig 5 von 12 Monaten“); ebenso die Vorschau der nächsten Rechnung in der Mitgliedsmaske.
- **Umstellung eines bestehenden Eintrags** auf „nach Geschäftsjahr“ wirkt ab der nächsten Rechnung: Liegt deren
  Datum nicht am Rasteranfang, wird der Zeitraum bis zum Rasterende anteilig berechnet; danach gilt das Raster.
  Bereits erzeugte Entwürfe bleiben, bis sie neu berechnet werden. Eine Änderung des Geschäftsjahresbeginns wirkt
  ebenso erst ab der nächsten Rechnung.
- **„Ändern ab“ ohne doppelte Zeiträume** (für beide Grundlagen): Die bisherige Zuordnung rechnet einen vor dem
  Datum begonnenen Zeitraum ganz ab (B-5), auch wenn er noch nicht abgerechnet ist. Die neue Zuordnung beginnt
  deshalb mit Rechnungen erst nach dem letzten so abgedeckten Tag (`covered_until`, `dom.last_period_end`); eine
  ausdrücklich frühere „Nächste Rechnung“ und ein Ende vor diesem Tag werden abgewiesen. Dieselbe Prüfung gilt beim
  „Korrigieren“ von Vorgänger und Nachfolger.


## 3c. Festschreibung, Storno, Briefpapier und PDF (umgesetzt in 0.3.3)

Die Umsetzung weicht in den Namen von der Tabelle in §2.2 ab; maßgeblich ist `DATENMODELL.md` §3b.

- **Nummernkreise** (`number_counters`, je Dokumenttyp und Jahr): Vergabe unter Zeilensperre in derselben Transaktion
  wie die Festschreibung; scheitert die Festschreibung, wird die Nummer nicht verbraucht. Präfix, Stellen und
  Überschrift je Dokumenttyp stehen in der Einstellung `document_numbers` (S-3).
- **Momentaufnahme** bei der Festschreibung: Empfänger (`recipient_snapshot`), Verein mit Bankverbindung sowie
  Briefpapier und Ränder (`issuer_snapshot` mit `layout`), Texte mit eingesetzten Platzhaltern (`text_snapshot`).
  Ein Trigger sperrt danach jede Änderung außer dem Übergang zu „storniert“.
- **Storno** (`invoice_cancellations`): eigene Nummer, Betrag, Grund, Absender und Briefpapier zum Zeitpunkt des
  Stornos (`layout_snapshot`); unveränderlich.
- **Briefpapier** (`letterheads`, S-4): PDF mit 1–2 Seiten DIN A4, geprüft auf Format, Verschlüsselung und aktive
  Inhalte (JavaScript, Aktionen, Formulare, eingebettete Dateien) sowie mit ClamAV. Genau eines ist aktiv; ersetzte
  werden nur deaktiviert, weil festgeschriebene Rechnungen darauf verweisen. Ränder in der Einstellung
  `document_layout` (DIN 5008 Form B als Voreinstellung).
- **PDF**: HTML aus der Momentaufnahme, Satz mit WeasyPrint (Abrufer lässt nur `data:`-Adressen zu), danach legt pypdf
  das Briefpapier unter jede Seite (Seite 2 bzw. wahlweise Seite 1 für Folgeseiten). GiroCode nach EPC069-12 mit
  segno: Kontoinhaber, IBAN, BIC, Betrag, Verwendungszweck als unstrukturierter Text. Ohne Briefpapier ein einfacher
  Kopf mit Vereinsname und eine Fußzeile mit Anschrift und Bankverbindung.
- **Archiv** (`rendered_documents`): Das PDF entsteht beim ersten Abruf und wird mit Prüfsumme unveränderlich
  gespeichert (Trigger); gleichzeitige Erstabrufe speichern nur das erste Ergebnis. Die Rechnungs-PDFs sind kein
  PDF/A; PDF/A-3 kommt mit der E-Rechnung (0.3.8, ADR 0003).

## 3d. Versand (umgesetzt in 0.3.4)

Festlegung B-13: E-Mail mit PDF, ohne gültige E-Mail-Adresse Druckliste mit Sammel-PDF. Tabellen in
`DATENMODELL.md` (Versand ab 0.3.4).

- **Anstoßen** (`invoices.send`): einzeln an der Rechnung (sofort vorbereitet) oder gesammelt für alle noch nicht
  versendeten Dokumente mit Vorschau „wie viele per E-Mail, wie viele über die Druckliste“. Kanal und Adresse werden
  beim Anstoßen festgelegt; die Adresse kommt aus den **aktuellen** Kontaktdaten des Empfängers, die Anschrift im
  PDF aus der Momentaufnahme der Festschreibung. Als gültig gilt genau eine Adresse ohne Liste und ohne Anzeigename;
  Importwerte werden nicht stillschweigend bereinigt, sondern führen zur Druckliste mit Grund „E-Mail-Adresse
  ungültig“. Ist SMTP nicht eingerichtet, wird der E-Mail-Weg abgelehnt (der Postweg bleibt).
- **Vorbereiten** im Hintergrund (`verein.invoice_deliveries_process`, sofort angestoßen, minütlich als Rückfall), je
  Versand eine Transaktion mit `FOR UPDATE SKIP LOCKED`: PDF aus dem Archiv, bei E-Mail ein Outbox-Auftrag mit dem PDF
  als Anhang und dem Schlüssel `invoice-delivery:<id>` – ein wiederholter Lauf erzeugt keine zweite E-Mail.
  Zustellung, Wiederholung und Fehlermeldung übernimmt die Outbox der Grundausstattung (TA-M01–M06).
- **Doppelversand:** höchstens ein Erstversand je Dokument (eindeutiger Index); „Erneut versenden“ ist eine bewusste
  Handlung und legt einen weiteren Versand an. Solange ein Versand vorbereitet wird oder auf der Druckliste steht,
  gibt es keinen weiteren.
- **Druckliste:** Sammel-PDF der offenen Einträge (oder der Auswahl, auch als Nachdruck), „als versendet markieren“,
  „Herausnehmen“ (das Dokument gilt dann wieder als noch zu versenden).
- **Storno:** wird nur versendet, wenn die Rechnung hinausging (E-Mail in der Outbox oder als gedruckt markiert). Ein
  Storno nimmt noch nicht hinausgegangene Versände der Rechnung zurück.
- **E-Mail-Vorlagen** `rechnung_versand` und `storno_versand` (sys → E-Mail-Vorlagen) mit den Platzhaltern
  `{{name}}`, `{{dokument}}`, `{{rechnungsnummer}}`, `{{stornonummer}}`, `{{betrag}}`, `{{faelligkeit}}`,
  `{{zahlungshinweis}}`, `{{mitgliedsnummer}}`.

## 3e. Erlöse und Rechnungen über Erlöse (umgesetzt in 0.3.5)

Festlegungen S-1 und S-2; Umsetzungsfestlegungen R-1 bis R-6 in `ENTSCHEIDUNGSVORLAGE_0.3.md`.

- **Erlöse** (`revenue_items`) pflegt der Verein selbst: Bezeichnung, Beschreibung, Einheit, Einzelpreis **netto**,
  steuerliche Behandlung als Kategorie nach EN 16931 (`S` mit Satz, `E` steuerbefreit, `O` nicht steuerbar; bei `E`/`O`
  Pflichthinweis). Keine Umsatzsteuerautomatik; die Anwendung bietet nur an, was hinterlegt ist.
- **Rechnung von Hand** (Dokumenttyp `invoice`, Nummernkreis `RE`) an jeden nicht archivierten Kontakt; ohne
  Beitragszuordnung, Pooleintrag und Intervall. Positionen (`invoice_lines`) kopieren Preis und Steuer aus dem Erlös.
  Zeitraum = Leistungsdatum bzw. -zeitraum. Texte je Entwurf (`draft_texts`) statt Textbaustein, weil die Textbausteine
  auf Beiträge zugeschnitten sind; Platzhalter wie in §5, ohne `{tarif}` und `{mandatsreferenz}`.
- **Berechnung:** Position = round(Menge × Preis); Steuer je Gruppe (Kategorie, Satz, Hinweis) = round(Netto × Satz);
  Gesamt = Netto + Steuer. Die Oberfläche rechnet dieselbe Regel in ganzen Cent als Vorschau.
- **Ablauf** wie bei Beitragsrechnungen (Entwurf, Freigabe mit Vier-Augen-Prinzip, Festschreiben, PDF, Versand,
  Storno). „Neu berechnen“ und „Zeitraum erneut abrechnen“ entfallen; stattdessen „Bearbeiten“ und beim Storno ein
  Korrekturentwurf. Festschreiben zusätzlich nur mit Steuernummer/USt-IdNr. des Vereins und vollständiger Anschrift
  des Empfängers (§ 14 Abs. 4 UStG).
- **Unveränderlichkeit:** Check `document_kind` trennt die beiden Arten in der Datenbank; Trigger sperren nach der
  Festschreibung Steuerangaben, Texte und Positionen.
- **PDF:** Positionstabelle mit Steuersatz, Summe netto, „zzgl. x % USt. auf …“ je Satz, Gesamtbetrag, Hinweise zu
  befreiten Positionen, Leistungsdatum und Steuernummer bzw. USt-IdNr. des Vereins. Storno mit negativen Werten.
- Nicht enthalten: E-Rechnung (0.3.8, S-5), Rabatte und Zu-/Abschläge auf Belegebene, Fremdwährungen, Teilzahlungen.

## 4. Prüfen, Freigeben, Festschreiben, Versenden

1. **Erzeugen** (`billing.prepare`, umgesetzt 0.3.1): täglich automatisch oder „Fällige jetzt erzeugen“. Die Seite
   **Rechnungsentwürfe** zeigt vorher ohne Datenänderung, was fällig ist, und die Fälle zur Prüfung (§3a).
2. **Prüfen** (`billing.prepare`, umgesetzt 0.3.1): **Neu berechnen** übernimmt in einen Entwurf den aktuellen Stand
   von Zuordnung und Pool; **Verwerfen** mit Grund, auf Wunsch mit erneuter Abrechnung des Zeitraums (nur für die
   letzte Rechnung einer Zuordnung). Zuordnungen mit Rechnungen sind gegen Löschen, Wechsel von Pooleintrag oder
   Intervall und ein Ende vor abgerechneten Zeiträumen geschützt.
3. **Freigeben** (`billing.approve`, umgesetzt 0.3.1): einzeln oder gesammelt mit Versionsprüfung; geänderte Entwürfe
   werden übersprungen. Freigaben lassen sich bis zur Festschreibung zurücknehmen. Vier-Augen-Prinzip (B-11, umgesetzt
   0.3.2): einschaltbar, zunächst aus. Eingeschaltet darf nicht freigeben, wer die Erzeugung von Hand gestartet
   (`created_by`), den Entwurf neu berechnet (`recalculated_by`) oder die Zuordnung zuletzt geändert hat
   (`updated_by` der Zuordnung). Die Prüfung erfolgt serverseitig bei Einzel- und Sammelfreigabe (Fehlercode
   `four_eyes`, in der Sammelfreigabe als „gesperrt“ gezählt). Schalten nur mit dem eigenen Recht `billing.settings`.
4. **Festschreiben** (umgesetzt in 0.3.3, §3c): Nummer aus dem Nummernkreis, Snapshot von Empfänger, Verein,
   Texten, Briefpapier und Rändern; PDF beim ersten Abruf.
5. **Versenden** (`invoices.send`, umgesetzt in 0.3.4, §3d): über die Sys-Mailwarteschlange mit `idempotency_key` je
   Versand, damit ein wiederholter Job nichts doppelt sendet. Zustellfehler lassen sich ohne neue Rechnung
   wiederholen. Automatische Freigabe und automatischer Versand gibt es nicht (B-12). Versandweg nach B-13: E-Mail
   mit PDF an Empfänger mit E-Mail-Adresse, für alle übrigen eine Druckliste mit Sammel-PDF für den Postversand.
   Zahlungsweg nach B-14: Überweisung; die Rechnung trägt Bankverbindung, Verwendungszweck „Rechnungsnummer,
   Mitgliedsnummer“ und einen GiroCode (EPC-QR-Code), lokal erzeugt ohne externen Dienst (segno, BSD-Lizenz,
   ADR 0003; umgesetzt in 0.3.3).

Die Bankfreigabe einer Lastschrift ist ein eigener Schritt in 0.4 (V-B-04: „getrennte Freigabe des Bankauftrags“).

## 5. Textbausteine und Platzhalter

- Feste Liste erlaubter Platzhalter: `{mitgliedsnummer}`, `{name}`, `{anrede}`, `{zeitraum_von}`, `{zeitraum_bis}`,
  `{tarif}`, `{betrag}`, `{rechnungsnummer}`, `{faelligkeit}`, `{vereinsname}`, `{vereins_iban}`, `{mandatsreferenz}`.
- Ersetzung durch eigenen, einfachen Ersetzer – **keine Template-Engine**, keine Ausdrücke, kein Code (V-B-03).
  Unbekannte oder fehlerhafte Platzhalter werden beim Speichern gemeldet und blockieren die Freigabe.
- Werte werden für PDF und E-Mail getrennt und passend maskiert eingesetzt.
- Vorschau mit erfundenen Beispieldaten; die festgeschriebene Rechnung speichert den fertigen Text (Snapshot).
- `{vereins_iban}` und `{mandatsreferenz}` liefern erst mit 0.4 Werte; bis dahin meldet die Prüfung sie als
  „noch nicht verfügbar“.

## 6. Dokumenttypen und Steuer

Pflichtenheft §5 trennt **Beitragsanforderung** (nichtunternehmerischer Bereich) und **umsatzsteuerliche Rechnung**.
Festlegung S-1 (21.12.2026): Beiträge und Spenden aus dem Pool werden als **Beitragsrechnung** ohne Umsatzsteuer
und ohne E-Rechnung festgeschrieben; selbst hinterlegte **Erlöse** (S-2, 0.3.5) als **Rechnung** mit dem Steuersatz
bzw. Befreiungshinweis, den der Verein je Erlös hinterlegt. Korrekturen nur über ein **Storno**. Es gibt **keine
Umsatzsteuerautomatik**. Nummernkreise (S-3): je Dokumenttyp mit Jahr, lückenlos, Präfix und Stellen einstellbar.
Briefkopf und Fuß (S-4) kommen aus dem hinterlegten Briefpapier-PDF. Steuernummer und USt-IdNr. kommen ausschließlich aus den Vereinsstammdaten; es
werden keine erfundenen Steuerdaten erzeugt. E-Rechnungen entstehen nur für Dokumenttypen, die der Verein dafür
freigibt (S-5).

## 7. Rechte und Rollen

Die Rechte stehen in `ROLLEN_RECHTE.md`: `contributions.read`, `contributions.write` (0.3.0), `billing.prepare`,
`billing.approve` (0.3.1, Standardrolle „Abrechnung“), `invoices.cancel` (0.3.3), `invoices.send` (0.3.4). `billing.settings` (0.3.2, B-11: Vier-Augen-Prinzip
schalten; in keiner Standardrolle). Die Systemadministration erhält keines dieser Rechte (TA-A04); die Kassenprüfung nur
`contributions.read` und Lesezugriff auf Rechnungen. Jeder neue Endpunkt wird über `app/authz` geprüft
(Rechteabdeckungstest).

## 8. Oberfläche

Bereich **verein → Beiträge** mit den Seiten „Beiträge und Spenden“ (Pool, Zahlungsarten, Textbausteine; 0.3.0) und
„Rechnungsentwürfe“ (0.3.1); Zuordnungen und Rechnungen eines Mitglieds im Reiter „Beiträge & Spenden“ der
Mitgliedsmaske (V-M-02). Jede Seite erscheint erst in der Version, in der sie
funktioniert (V-G-03). Barrierefreiheit wie bisher mit axe in den Browser-Tests.

## 9. Tests

| Bereich | Prüfung |
|---|---|
| Berechnung | Tabellen- und Eigenschaftstests für Perioden, Stichtag, Regeln für Ein-/Austritt und Wechsel, Rundung |
| AT-02 | Tarif 30 EUR bis 31.12., 50 EUR ab 01.01.: stichtagsgenaue Auswahl, alte Forderung und Rechnung unverändert |
| AT-03 | zwei parallele Läufe (Threads gegen echte PostgreSQL) und ein wiederholter Worker nach Zeitüberschreitung: eine Forderung je Zuordnung und Periode, lückenlose eindeutige Nummern |
| Unveränderlichkeit | Änderung festgeschriebener Rechnungen und benutzter Tarifversionen wird von der Datenbank abgewiesen |
| Platzhalter | unbekannte, fehlerhafte und gefährliche Eingaben (Klammern, Formate, HTML) |
| AT-04 | XRechnung und ZUGFeRD einer erfundenen unternehmerischen Leistung: Schema- und Schematron-Prüfung mit dem lokalen Prüfwerkzeug, Betrag in XML und Sichtdokument gleich; Beitragsanforderung erzeugt keine E-Rechnung |
| Versand | wiederholter Job sendet nicht doppelt; Zustellfehler und Wiederholung |
| Rechte | Rechteabdeckung, AT-13-Teil (Kassenprüfung lesend, Sys-Admin ohne Fachrechte) |

Alle Testdaten sind erfunden (V-X-04).

## 10. Risiken

| Risiko | Folge | Gegenmaßnahme |
|---|---|---|
| Regeln für Ein-/Austritt nicht festgelegt | falsche Beträge | Regel „nicht festgelegt“ blockiert die Abrechnung dieser Fälle |
| Steuerliche Einordnung offen | falscher Dokumenttyp | ohne Festlegung keine Festschreibung (S-1, S-2) |
| E-Rechnungs-Werkzeuge (Java-Prüfwerkzeug, PDF/A) vergrößern das Image | Betrieb, Updates | ADR 0003: Prüfwerkzeug als eigener interner Dienst, Versionen fest, Lizenzprüfung |
| Altbestand offener Forderungen aus WISO | doppelte oder fehlende Forderungen | Übernahme erst mit Beispielexport E-05/E-06 (OE-05) und eigenem Abgleich |
