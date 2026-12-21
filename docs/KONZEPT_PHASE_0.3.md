# Feinkonzept Phase 0.3 – Beiträge, Abrechnung und Rechnungen

| Merkmal | Wert |
|---|---|
| Stand | 21.12.2026, Entwurf zur Vorbereitung (vor Version 0.3.0) |
| Grundlage | Pflichtenheft §5 (V-B-01 bis V-B-07), §12, §14 (AT-02 bis AT-04); VAMIREO.sys Fassung 1.3 (unverändert, Blob `e81d45b`) |
| Entscheidungen | OE-06 (Beiträge), OE-09 (Steuer und Dokumente), OE-13 (Changelog) – Fragen in `ENTSCHEIDUNGSVORLAGE_0.3.md` |
| Technische Grundsatzentscheidung | ADR 0003 (Rechnungs-PDF und E-Rechnung), Status **vorgeschlagen** |

Dieses Dokument beschreibt, **wie** Phase 0.3 umgesetzt werden soll. Es legt keine fachlichen Regeln fest, die
der Verein entscheiden muss: Wo eine Regel offen ist, steht der Verweis auf die Frage in der
Entscheidungsvorlage (z. B. **B-4**). Nichts davon ist umgesetzt.

## 1. Zuschnitt in Teilversionen

Phase 0.3 wird in vier überprüfbare Schritte geteilt. Jeder Schritt endet mit Tests, Handbuch, Matrix und
Testreport. Die Reihenfolge folgt den Abhängigkeiten von den offenen Entscheidungen.

| Version | Inhalt | Anforderungen | Abnahme | Braucht vorher |
|---|---|---|---|---|
| **0.3.0** | Tarife mit Versionen, Tarifzuordnung je Mitglied, Textbausteine mit sicheren Platzhaltern und Vorschau, Stichtagsansicht | V-B-01, V-B-02, V-B-03 | AT-02 (Teil: Stichtagsauswahl) | Tarifliste (B-1), Perioden (B-2); Dokumenttyp je Tarif darf noch „nicht festgelegt“ sein |
| **0.3.1** | Abrechnungslauf mit Vorschau und Freigabe, Forderungen je Zuordnung und Periode, Schutz gegen Doppelabrechnung, Beitragsanforderungen als Entwurf | V-B-04 | AT-02, AT-03 | unterjährige Regeln (B-4 bis B-6), Freigabe (B-11) |
| **0.3.2** | Festschreibung mit Nummernkreisen, PDF im Vereinsdesign, Storno- und Korrekturdokument, Versand über die Sys-Mailwarteschlange, Statusmodell | V-B-05 (PDF), V-B-06 | AT-03 (Nummern) | Dokumenttypen und Nummernkreise (S-1 bis S-4) |
| **0.3.3** | E-Rechnung: XRechnung (XML) und ZUGFeRD EN 16931 (PDF/A-3 mit XML), lokale Validierung, Archiv von Original und Prüfbericht, Eingang von E-Rechnungen als Beleg | V-B-05 (E-Rechnung) | AT-04 | ADR 0003 angenommen, S-5 (E-Rechnungs-Fälle) |

Nicht in Phase 0.3: Zahlungseingang und Ausgleich (kommt mit den Bankumsätzen in 0.4), SEPA-Lastschrift (0.4),
Mahnwesen V-B-07 (SOLL, Priorisierung OE-11), Kategorien und Kosten-/Erlösarten (0.5, OE-10). Die Tarife
erhalten dafür vorbereitete, zunächst leere Felder; die Oberfläche zeigt sie erst, wenn sie wirken.

## 2. Datenmodell (Entwurf)

Erweiterung von `DATENMODELL.md` §4. Alle Beträge `numeric(12,2)` (V-K-01), alle Fachdaten als `date` in
Europe/Berlin, Zeitpunkte als UTC. Technische IDs UUIDv7.

### 2.1 Tarife und Zuordnungen (0.3.0)

| Tabelle | Wesentliche Spalten | Regeln |
|---|---|---|
| `tariffs` | `code` (eindeutig), `name`, `description`, `purpose_key` (Beitragszweck, z. B. `grundbeitrag`, `zusatzbeitrag`), `archived_at` | Zweck steuert die Überlappungsprüfung der Zuordnungen |
| `tariff_versions` | `tariff_id`, `valid_from`, `valid_to`, `amount_type` (`fixed`/`individual`/`free`), `amount`, `interval` (`monthly`/`quarterly`/`half_yearly`/`yearly`/`once`), `period_anchor` (B-2), `due_rule` (B-3), `payment_method`, `proration_rule` (`full`/`pro_rata_month`/`next_period`/`undecided`, B-4), `document_type` (`undecided`/…, S-1), `tax_treatment` (S-2), `used_at` | keine überlappenden Versionen je Tarif (Exclusion-Constraint auf `daterange`); eine Version mit `used_at` ist unveränderlich – Änderungen nur als neue Version ab einem Datum (keine rückwirkende Änderung abgerechneter Zeiträume) |
| `text_template_versions` | `tariff_version_id`, `title`, `line_label`, `intro`, `closing`, `payment_note`, `checked_at` | nur bekannte Platzhalter (§5); unbekannte blockieren die Freigabe |
| `member_contributions` | `contact_id`, `tariff_id`, `valid_from`, `valid_to`, `individual_amount`, `individual_reason`, `overlap_exception_reason`, `payer_contact_id` (B-8) | keine Überlappung je Mitglied und Beitragszweck, außer mit begründeter Ausnahme (partielle Exclusion-Constraint); individueller Betrag nur mit Begründung; die Tarifversion wird je Periode **stichtagsgenau** ermittelt, nicht fest gespeichert |

Ein Tarifwechsel ist das Ende der einen und der Beginn der nächsten Zuordnung (Beispiel V-B-02: Tarif A bis
31.12.2026, Tarif B ab 01.01.2027). Künftige Wechsel werden so vorgemerkt.

### 2.2 Abrechnung und Dokumente (0.3.1 bis 0.3.3)

| Tabelle | Wesentliche Spalten | Regeln |
|---|---|---|
| `billing_runs` | `period_start`, `period_end`, `as_of`, `filters` (JSON), `invoice_date`, `due_date`, `status` (`preview`/`approved`/`finalized`/`discarded`), `prepared_by`, `approved_by`, `preview_hash` | Freigabe nur auf die geprüfte Vorschau (Hash wie beim WISO-Import); `approved_by` ≠ `prepared_by`, falls Vier-Augen gewählt (B-11) |
| `claims` (Forderungen) | `member_contribution_id`, `period_start`, `period_end`, `tariff_version_id`, `amount`, `billing_run_id`, `reversed_by_id` | **eindeutig je Zuordnung und Periodenbeginn, solange nicht storniert** (partieller Unique-Index) – Schutz gegen Doppelabrechnung auch bei parallelen Läufen und Wiederholung (AT-03) |
| `invoices` | `document_type`, `number`, `number_range_id`, `status`, `issue_date`, `service_period`, `due_date`, `payment_method`, `payment_reference`, `recipient_snapshot`, `issuer_snapshot`, `text_snapshot`, `total`, `corrects_invoice_id`, `finalized_at`, `send_status` | nach Festschreibung unveränderlich (Datenbank-Trigger); Korrektur nur über Storno-/Korrekturdokument mit Verweis; Versandstatus getrennt vom Rechnungsstatus |
| `invoice_lines` | `invoice_id`, `claim_id`, `label`, `period`, `quantity`, `unit_amount`, `amount`, `tax_rate`, `tax_category` | Summe der Positionen = `total` (Prüfung vor Festschreibung) |
| `number_ranges` | `document_type`, `prefix`, `year`, `next_value`, `width` | **lückenlose** Vergabe unter Zeilensperre in derselben Transaktion wie die Festschreibung (keine Datenbank-Sequenz, die bei Abbruch Lücken lässt) |
| `invoice_files` | `invoice_id`, `kind` (`pdf`/`xrechnung`/`zugferd`/`validation_report`), `sha256`, `content`, `created_at` | Originaldateien unveränderlich archiviert; Prüfbericht zur E-Rechnung gehört dazu |

## 3. Perioden und Berechnung

- Perioden werden aus `interval` und `period_anchor` berechnet (B-2). Vorschlag: kalenderbezogen (Jahr = 01.01.–31.12.,
  Quartal = Kalenderquartal); alternativ am Geschäftsjahr ausgerichtet (Monat aus den Vereinsstammdaten).
- Für jede Periode gilt die Tarifversion, die am **Periodenbeginn** gültig ist (AT-02: 30 EUR bis 31.12., 50 EUR ab
  01.01. – die Rechnung für 2026 bleibt bei 30 EUR, auch nach Anlage der neuen Version).
- Unterjähriger Eintritt, Austritt und Tarifwechsel folgen der Regel der Tarifversion (`proration_rule`, B-4 bis B-6).
  Steht sie auf „nicht festgelegt“, nennt die Vorschau die betroffenen Mitglieder und rechnet sie **nicht** ab.
- Zeitanteilig wird monatsgenau gerechnet (B-7); gerundet wird kaufmännisch auf den Cent, nur einmal am Ende
  (`Decimal`, `ROUND_HALF_UP`).
- Nach dem Austritt entstehen keine Forderungen für Perioden, die nach dem Austrittsdatum beginnen.
- Archivierte Kontakte und Kontakte ohne Mitgliedschaft werden nicht abgerechnet; die Vorschau nennt sie, wenn
  eine Zuordnung besteht.

Die Berechnung ist eine reine Funktion ohne Datenbankzugriff (`app/domain/contributions.py`) und wird mit
Tabellen- und Eigenschaftstests geprüft (Grenzfälle: Schaltjahr, Eintritt am 31., Austritt am Periodenende,
Wechsel am 01.01., Periode ohne gültige Version).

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
Die Anwendung erhält deshalb je Tarifversion einen Dokumenttyp und eine Steuerbehandlung, die der Verein mit
der Steuerberatung festlegt (S-1, S-2). Es gibt **keine Umsatzsteuerautomatik**: Ohne Festlegung ist die
Tarifversion nicht abrechenbar. Steuernummer und USt-IdNr. kommen ausschließlich aus den Vereinsstammdaten; es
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
