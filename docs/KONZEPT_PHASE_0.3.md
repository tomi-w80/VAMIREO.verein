# Feinkonzept Phase 0.3 – Beiträge, Abrechnung und Rechnungen

| Merkmal | Wert |
|---|---|
| Stand | 21.12.2026; §2.1 und §3 nach der Festlegung des Vereins angepasst und in Version 0.3.0 umgesetzt, übrige Abschnitte Entwurf |
| Grundlage | Pflichtenheft §5 (V-B-01 bis V-B-07), §12, §14 (AT-02 bis AT-04); VAMIREO.sys Fassung 1.3 (unverändert, Blob `e81d45b`) |
| Entscheidungen | OE-06 (Beiträge), OE-09 (Steuer und Dokumente), OE-13 (Changelog) – Fragen in `ENTSCHEIDUNGSVORLAGE_0.3.md` |
| Technische Grundsatzentscheidung | ADR 0003 (Rechnungs-PDF und E-Rechnung), Status **vorgeschlagen** |

Dieses Dokument beschreibt, **wie** Phase 0.3 umgesetzt werden soll. Es legt keine fachlichen Regeln fest, die
der Verein entscheiden muss: Wo eine Regel offen ist, steht der Verweis auf die Frage in der
Entscheidungsvorlage (z. B. **B-4**). Umgesetzt ist Version 0.3.0 (§2.1, §3, §5); alles Übrige ist Entwurf.

## 1. Zuschnitt in Teilversionen

Phase 0.3 wird in vier überprüfbare Schritte geteilt. Jeder Schritt endet mit Tests, Handbuch, Matrix und
Testreport. Die Reihenfolge folgt den Abhängigkeiten von den offenen Entscheidungen.

| Version | Inhalt | Anforderungen | Abnahme | Braucht vorher |
|---|---|---|---|---|
| **0.3.0** (umgesetzt) | Pool der Beiträge und Spenden mit Beträgen ab Datum, Zahlungsarten, Textbausteine mit sicheren Platzhaltern und Vorschau, Zuordnung je Mitglied mit zzgl. Betrag, Intervall, nächster Rechnung und Zahler | V-B-01, V-B-02, V-B-03 | AT-02 (Teil: Betrag am Rechnungsdatum) | B-1, B-2 (entschieden 21.12.2026) |
| **0.3.1** | Automatische Erzeugung der nächsten Rechnung (B-12), Abrechnungslauf mit Vorschau und Freigabe, Forderungen je Zuordnung und Periode, Schutz gegen Doppelabrechnung, Beitragsanforderungen als Entwurf | V-B-04 | AT-02, AT-03 | unterjährige Regeln (B-4 bis B-6), Freigabe (B-11) |
| **0.3.2** | Festschreibung mit Nummernkreisen, PDF im Vereinsdesign, Storno- und Korrekturdokument, Versand über die Sys-Mailwarteschlange, Statusmodell | V-B-05 (PDF), V-B-06 | AT-03 (Nummern) | Dokumenttypen und Nummernkreise (S-1 bis S-4) |
| **0.3.3** | E-Rechnung: XRechnung (XML) und ZUGFeRD EN 16931 (PDF/A-3 mit XML), lokale Validierung, Archiv von Original und Prüfbericht, Eingang von E-Rechnungen als Beleg | V-B-05 (E-Rechnung) | AT-04 | ADR 0003 angenommen, S-5 (E-Rechnungs-Fälle) |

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

### 2.2 Abrechnung und Dokumente (0.3.1 bis 0.3.3)

| Tabelle | Wesentliche Spalten | Regeln |
|---|---|---|
| `billing_runs` | `period_start`, `period_end`, `as_of`, `filters` (JSON), `invoice_date`, `due_date`, `status` (`preview`/`approved`/`finalized`/`discarded`), `prepared_by`, `approved_by`, `preview_hash` | Freigabe nur auf die geprüfte Vorschau (Hash wie beim WISO-Import); `approved_by` ≠ `prepared_by`, falls Vier-Augen gewählt (B-11) |
| `claims` (Forderungen) | `member_contribution_id`, `period_start`, `period_end`, `tariff_version_id`, `amount`, `billing_run_id`, `reversed_by_id` | **eindeutig je Zuordnung und Periodenbeginn, solange nicht storniert** (partieller Unique-Index) – Schutz gegen Doppelabrechnung auch bei parallelen Läufen und Wiederholung (AT-03) |
| `invoices` | `document_type`, `number`, `number_range_id`, `status`, `issue_date`, `service_period`, `due_date`, `payment_method`, `payment_reference`, `recipient_snapshot`, `issuer_snapshot`, `text_snapshot`, `total`, `corrects_invoice_id`, `finalized_at`, `send_status` | nach Festschreibung unveränderlich (Datenbank-Trigger); Korrektur nur über Storno-/Korrekturdokument mit Verweis; Versandstatus getrennt vom Rechnungsstatus |
| `invoice_lines` | `invoice_id`, `claim_id`, `label`, `period`, `quantity`, `unit_amount`, `amount`, `tax_rate`, `tax_category` | Summe der Positionen = `total` (Prüfung vor Festschreibung) |
| `number_ranges` | `document_type`, `prefix`, `year`, `next_value`, `width` | **lückenlose** Vergabe unter Zeilensperre in derselben Transaktion wie die Festschreibung (keine Datenbank-Sequenz, die bei Abbruch Lücken lässt) |
| `invoice_files` | `invoice_id`, `kind` (`pdf`/`xrechnung`/`zugferd`/`validation_report`), `sha256`, `content`, `created_at` | Originaldateien unveränderlich archiviert; Prüfbericht zur E-Rechnung gehört dazu |

## 3. Perioden und Berechnung (umgesetzt in 0.3.0)

- Der Abrechnungszeitraum beginnt am Datum **„Nächste Rechnung“** der Zuordnung und dauert ein Intervall
  (monatlich, vierteljährlich, halbjährlich, jährlich; einmalig = nur dieser Tag). Es gibt keinen Kalenderbezug und
  deshalb keine zeitanteilige Berechnung (B-2, B-7 entfällt).
- Nach jeder Rechnung rückt „Nächste Rechnung“ um ein Intervall weiter (ab 0.3.1). Der Tag im Monat bleibt über
  kurze Monate erhalten (`anchor_day`: 31.01. → 28./29.02. → 31.03.).
- **Betrag** = Betrag des Pooleintrags am Rechnungsdatum + zzgl. Betrag der Person (`Decimal`, zwei Nachkommastellen).
  AT-02: Ein ab 01.01. gültiger neuer Betrag wirkt nur auf Rechnungen mit Datum ab 01.01.
- Ende der Zuordnung (Austritt): Liegt „Nächste Rechnung“ danach, entfällt sie (B-5, bitte bestätigen).
- Hat der Pooleintrag am Rechnungsdatum noch keinen Betrag, zeigt die Vorschau das an; abgerechnet wird ab 0.3.1
  nur mit Betrag.
- Archivierte Kontakte erhalten keine neuen Zuordnungen. Ob für Kontakte ohne Mitgliedschaft (z. B. Spender)
  Rechnungen entstehen, folgt der Zuordnung.

Die Berechnung ist eine reine Funktion ohne Datenbankzugriff (`app/domain/contributions.py`) mit Tabellentests
(Monatsende, Schaltjahr, einmalig, Betrag am Stichtag).

**Ab 0.3.1 – „Die nächste Rechnung erzeugt sich selbst“:** Ein täglicher Hintergrundlauf erzeugt für jede
Zuordnung mit „Nächste Rechnung“ ≤ heute die Rechnung (eindeutig je Zuordnung und Zeitraumbeginn, Schutz gegen
Doppelabrechnung) und setzt das Datum weiter. Ob die Rechnung dabei als **Entwurf** zur Freigabe entsteht oder sofort
festgeschrieben und versendet wird, ist Rückfrage B-12. §4 beschreibt den manuellen Lauf mit Vorschau, der in
beiden Fällen bleibt.

## 4. Abrechnungslauf

1. **Vorbereiten** (`billing.prepare`): Zeitraum, Stichtag, Filter (Tarif, Zahlart, Status), Rechnungs- und
   Fälligkeitsdatum. Ergebnis ist eine **Vorschau** ohne Datenänderung: je Mitglied Positionen, Summe, fehlende
   Pflichtangaben (z. B. Anschrift, E-Mail bei E-Mail-Versand), Ausnahmen, bereits abgerechnete Perioden.
2. **Freigeben** (`billing.approve`): nur, wenn die Vorschau noch dem Datenstand entspricht (Hash); sonst wird
   sie neu berechnet und die Freigabe abgelehnt. Die Forderungen entstehen in einer Transaktion; der
   Unique-Index verhindert Doppelungen auch bei parallelen Läufen (AT-03).
3. **Festschreiben** (0.3.2): Nummer aus dem Nummernkreis, Snapshot von Empfänger, Verein und Texten, PDF.
4. **Versenden** (`invoices.send`): über die Sys-Mailwarteschlange mit `idempotency_key` je Dokument und Empfänger,
   damit ein wiederholter Job nichts doppelt sendet. Zustellfehler lassen sich ohne neue Rechnung wiederholen.
5. **Geplante Läufe** (Celery beat) erzeugen standardmäßig nur die Vorschau und eine Benachrichtigung. Automatische
   Freigabe und automatischer Versand sind abschaltbar und voreingestellt aus (B-12).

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
Die Anwendung erhält deshalb je Pooleintrag einen Dokumenttyp und eine Steuerbehandlung, die der Verein mit
der Steuerberatung festlegt (S-1, S-2). Es gibt **keine Umsatzsteuerautomatik**: Ohne Festlegung ist der
Pooleintrag nicht abrechenbar. Steuernummer und USt-IdNr. kommen ausschließlich aus den Vereinsstammdaten; es
werden keine erfundenen Steuerdaten erzeugt. E-Rechnungen entstehen nur für Dokumenttypen, die der Verein dafür
freigibt (S-5).

## 7. Rechte und Rollen

Die Rechte stehen vorläufig in `ROLLEN_RECHTE.md`: `contributions.read`, `contributions.write`, `billing.prepare`,
`billing.approve`, `invoices.send`, `invoices.cancel`. Neu vorgeschlagen: Vier-Augen-Prinzip für die Freigabe als
Einstellung (B-11). Die Systemadministration erhält keines dieser Rechte (TA-A04); die Kassenprüfung nur
`contributions.read` und Lesezugriff auf Rechnungen. Jeder neue Endpunkt wird über `app/authz` geprüft
(Rechteabdeckungstest).

## 8. Oberfläche

Neuer Bereich **verein → Beiträge** mit den Seiten Tarife, Zuordnungen (auch als Reiter „Beiträge“ in der
Mitgliedsmaske, V-M-02), Abrechnungsläufe und Rechnungen. Jede Seite erscheint erst in der Version, in der sie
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
