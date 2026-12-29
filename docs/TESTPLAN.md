# Testplan – VAMIREO.verein

| Merkmal | Wert |
|---|---|
| Stand | 21.12.2026, Version 0.3.0 |
| Grundlagen | VAMIREO.sys Abschnitt 13 (TA-T01–T03), Pflichtenheft §14 (AT-01 bis AT-15, Definition of Done) |
| Ergebnisse | `TESTREPORT.md` |

## 1. Grundsätze

- Ausschließlich **fiktive Daten** (V-X-04): Namen wie „Erika Mustermann“, Adressen unter `example.invalid`, Beispiel-IBAN und -Gläubiger-ID aus öffentlichen Dokumentationen, künstliche CSV-Dateien.
- Tests gegen Test-AD (Samba), lokalen SMTP-Testserver, Mailpit und künftig den Bank-Simulationsadapter heißen **Simulation** und werden im Testreport so gekennzeichnet (TA-T03, V-F-08).
- Nicht ausgeführte Tests gelten nie als bestanden; übersprungene Tests werden mit Grund aufgeführt.
- Echte Banktests (AT-05) nur nach ausdrücklicher Freigabe, nur lesend, isoliert und ohne Protokollierung von PIN/TAN; keine echten Zahlungen in automatisierten Tests.

## 2. Testebenen und Werkzeuge

| Ebene | Werkzeug | Ort | Umgebung |
|---|---|---|---|
| Unit | pytest | `backend/tests/unit` | ohne Dienste bzw. mit Test-DB |
| API | pytest + FastAPI-TestClient | `backend/tests/api` | PostgreSQL 17, eigene Datenbank je Lauf, eingeschränkte Anwendungsrolle |
| Integration LDAP/Kerberos | pytest + ldap3 / gssapi | `backend/tests/ldap` | Samba-AD-Testcontainer mit Test-CA und KDC (**Simulation**) |
| E-Mail | pytest | `backend/tests/api/test_mail.py`, `test_release_notes.py` | lokaler SMTP-Testserver (aiosmtpd) mit Test-CA (**Simulation**) |
| Frontend-Unit | Vitest | `frontend/src/**/*.test.ts` | jsdom |
| Kontrast | Vitest | `frontend/src/styles/contrast.test.ts` | liest `tokens.css` |
| End-to-End und Barrierefreiheit | Playwright (Chromium) mit axe (WCAG 2.2 A/AA) | `e2e/tests` | vollständiger Stack (CI: Compose mit Test-AD und Mailpit) |
| Parallelbetrieb | `scripts/check-parallel.sh` | CI-Job `e2e` | Compose-Stack plus Fremdprojekt |
| Statische Prüfung | ruff, mypy, ESLint, tsc | – | – |
| Abhängigkeiten / Images | pip-audit, npm audit, Trivy | CI | – |
| Schwachstellenscan | OWASP ZAP | vor Freigabe (TA-X07) | laufender Stack |

**Rechteabdeckungstest** (`tests/api/test_policy_coverage.py`): Jeder interne Endpunkt muss eine Prüfung aus
`app/authz` tragen; Verwaltungsendpunkte verlangen Systemrechte. Ein neuer Endpunkt ohne Prüfung lässt den Test
fehlschlagen. **Navigationstest** (`nav.test.ts`): jede Route der Navigation existiert mit demselben Recht (TA-N06).

## 3. Testumgebung

### 3.1 Backend

```bash
docker compose -f compose.dev.yaml up -d db test-ad
```

```bash
cd backend && pip install -e ".[dev]" && pytest -q -rs
```

- `VEREIN_TEST_DB_ADMIN_URL` zeigt auf einen PostgreSQL-Superuser (Standard `postgresql+psycopg://postgres:postgres@127.0.0.1:15432/postgres`).
- `VEREIN_TEST_REQUIRE_LDAP=1` lässt LDAP-Tests fehlschlagen statt sie zu überspringen (CI).
- Für die Kerberos-Tests muss die Keytab des Test-AD unter `deploy/test-ad/certs/http.keytab` liegen (wird vom Testcontainer erzeugt; nicht versioniert).
- Fiktive AD-Konten: `erika.musterfrau`, `lena.beispiel`, `ohne.gruppe`, `gesperrt.konto`, `verschachtelt.konto`.

### 3.2 End-to-End

```bash
docker compose -f compose.yaml -f compose.test.yaml up -d --wait
```

```bash
docker compose -f compose.yaml -f compose.test.yaml exec -T backend verein-cli create-admin --username admin --first-name Test --last-name Administrator --password-stdin
```

```bash
cd e2e && npm ci && E2E_ADMIN_PASSWORD='<Passwort>' npx playwright test --trace off
```

- Die Suite braucht einen **leeren** Stack und einen Administrator ohne eingerichtete Zwei-Faktor-Anmeldung; sie richtet diese selbst ein.
- `E2E_BASE_URL` (Standard `http://127.0.0.1:8490`).

### 3.3 Parallelbetrieb

```bash
scripts/check-parallel.sh -f compose.yaml -f compose.test.yaml
```

## 4. Tests der Phase 0.1

| Bereich | Tests | Anforderungen |
|---|---|---|
| Rechte und Administration | `test_authorization.py`, `test_admin.py`, `test_policy_coverage.py` | TA-A03, TA-A04, TA-P01, TA-R03, V-R-02 |
| Lokale Anmeldung und 2FA | `test_auth_local.py`, `test_smoke.py` | TA-P02, TA-P03, TA-P06, TA-R01, TA-R02 |
| LDAP und Windows-Anmeldung | `tests/ldap/*` (Simulation) | TA-L01–L09, TA-SSO19–26 |
| E-Mail, Versandprotokoll, Update-Mitteilung | `test_mail.py`, `test_release_notes.py` (Simulation) | TA-M01–M07 |
| Organisation und Logo | `test_organization_master_data`, `test_custom_logo`, E2E | V-R-01, TA-O01–O05 |
| Einstellungen und App-Links | `test_settings_partial_update_and_app_links`, E2E | TA-Q01–Q04 |
| Audit | `test_audit_chain_and_immutability`, `test_audit_tampering_detected` | TA-X04, TA-S03 |
| SEPA-Prüfziffern | `tests/unit/test_sepa.py` | V-R-01, Vorbereitung V-F-06 |
| WISO-Format | `tests/unit/test_wiso_csv.py` mit `tests/fixtures/wiso/mitglieder_fiktiv.csv` | V-I-01, V-I-03, V-I-06, Teil von AT-01 |
| Navigation, Info, Kontrast | `nav.test.ts`, `info.test.ts`, `contrast.test.ts`, `format.test.ts` | TA-N03, TA-N06, TA-S01, TA-SI01, TA-H04, TA-F02 |
| Oberfläche Ende-zu-Ende | `e2e/tests/grundausstattung.spec.ts` (5 Tests mit axe) | TA-G08, TA-K01, TA-P03, TA-O02, TA-Q01–Q04, TA-M06, TA-BN01, TA-D01 |

## 4a. Tests der Phase 0.2

| Bereich | Tests | Anforderungen |
|---|---|---|
| Mitgliederrechte | `test_members.py`: ohne Recht alles 403, Leserolle, Begründungspflicht, Rohdatenexport nur mit Importrecht, Vereinseinstellungen nur mit Systemrecht | V-R-02, TA-A04, AT-13 (Teil) |
| Mitglieder | `test_members.py`: Anlegen/Ändern mit Ansprechpartnern und Zusatzfeldern, Feldfehler, Nummern eindeutig und nie wiederverwendet, Nummernkreis mit Tausenderpunkt oberhalb der höchsten Nummer und Sortierung, Familienstatus-Schlüssel, Aktiv von/bis mit Prüfung, Stichtagsfilter und Export, Status, Archiv/Wiederherstellen mit Historie, Audit ohne Personendaten, Zusatzfeldtypen, Liste, CSV-Formelschutz | V-M-01–V-M-03, V-X-03, TA-G07 |
| WISO-Import | `test_member_import.py` (21 Tests; ab 0.3.6 Rundlauf auch mit LF, ohne Zeilenende am Dateiende und für Einträge aus Importen vor 0.3.6): AT-01 mit beiden künstlichen Dateien (RFC- und WISO-Schreibweise) byte-gleich, ART-Vorbelegung, INDIVIDUELL nicht übernommen und im Rückexport erhalten, Familienstatus und Aktiv von/bis als Warnung, Kodierung, Zeilenfehler, Spaltenfehler, Modi, Nummernabgleich nur mit Bestätigung, Hinweise ohne Zusammenführung, Übernahme nach Datenänderung abgelehnt, Auto-Nummer, archivierte Ziele, Verwerfen und Löschen der Quelle, Rundlauf mit Änderungen | V-I-01–V-I-04, V-I-06, AT-01 |
| Oberfläche | E2E: Vereinseinstellungen (Tausenderpunkt voreingestellt), Familienstatus-Auswahl, Rollenvergabe mit Begründung, WISO-Import mit ART-Zuordnung und Wiederholimport, WISO-Export, Mitgliederliste und -maske mit axe auf allen Reitern, dunkler Modus | V-M-01, V-M-02, TA-F01 |
| Sicherung und Wiederherstellung | CI-Schritt im Compose-Stack: Sicherung, Daten und Dokumente ändern, Wiederherstellung, Prüfsumme der Kontakte und Dokumente vergleichen, Bereitschaft prüfen; lokal zusätzlich falscher Schlüssel und Abbruch ohne Terminal | TA-B05, TA-B06, V-X-02 (Teil) |

## 4b. Tests der Phase 0.3.0

| Bereich | Tests | Anforderungen |
|---|---|---|
| Berechnung | `tests/unit/test_contributions_domain.py`: nächstes Rechnungsdatum je Intervall mit Monatsende und Schaltjahr, Zeitraumende, einmalig, Betrag am Stichtag, Summe mit zzgl. Betrag ohne Gleitkomma, Betragsgrenzen, Platzhalterprüfung und -ersetzung ohne Auswertung | V-B-01, V-B-03, V-K-01, AT-02 (Teil) |
| Rechte | `test_contributions.py`: ohne Recht (auch Administration und reine Mitgliederverwaltung) alles 403, Leserolle ohne Ändern, Begründungspflicht bei Vergabe, unbekannter Kontakt 404, Rechteabdeckungstest | V-R-02, TA-A04, AT-13 (Teil) |
| Pool und Beträge | Namen eindeutig, Betrag geprüft, neue Beträge nicht rückwirkend, nur künftige löschbar, zugeordnete Einträge nur deaktivierbar | V-B-01, AT-02 (Teil) |
| Zahlungsarten, Textbausteine | genau ein Standard, Verwendung verhindert Löschen, unbekannte Platzhalter verhindern Speichern, Vorschau mit Beispielwerten | V-B-03 |
| Zuordnungen | Grundbetrag + zzgl. Betrag mit Zeitraum und Fälligkeit, Betrag am Rechnungsdatum, keine Überschneidung (Dienst und Exclusion-Constraint), Ausschlussgruppe nur mit Begründung, „Ändern ab“ mit Vorgänger, Beenden, Zahler, Korrektur mit Versionsprüfung, Datumsprüfung, archivierter Kontakt, Audit | V-B-02 |
| Oberfläche | Vitest `contributions.test.ts` (Betragsanzeige und -eingabe); E2E: Pool anlegen, Zahlungsarten, Textbaustein-Vorschau, Zuordnung 40 € + 10 € = 50 €, Ausschlussgruppe verlangt Begründung, axe auf allen neuen Seiten und Dialogen | V-B-01–V-B-03, TA-F01 |

## 4c. Tests der Phase 0.3.1

| Bereich | Tests | Anforderungen |
|---|---|---|
| Fällige Zeiträume | `tests/unit/test_contributions_domain.py`: Zeiträume bis heute und bis zum Ende der Zuordnung, Monatsende, einmalig, Grenze von 12 nachzuholenden Zeiträumen | V-B-04 |
| Erzeugung | `tests/api/test_billing.py`: Entwurf je Zeitraum mit Betrag, Fälligkeit, Empfänger (Zahler), Weitersetzen von „Nächste Rechnung“, Wiederholung ohne Doppelung, Betrag am Rechnungsdatum (AT-02), keine Rechnung über 0,00 € mit Weitersetzen des Datums (B-10), Fälle zur Prüfung ohne stille Annahme (kein Betrag, Rückstand, archiviert) | V-B-04, AT-02 |
| Eindeutigkeit | zwei gleichzeitige Läufe in Threads gegen echte PostgreSQL; Unique-Index weist einen zweiten Entwurf für denselben Zeitraum ab; täglicher Hintergrundlauf wiederholbar | AT-03 (Teil) |
| Bearbeitung | Freigabe einzeln und gesammelt mit Versionsprüfung, Freigabe zurücknehmen, Neu berechnen nur für Entwürfe, Verwerfen nur mit Grund, erneute Abrechnung nur für die letzte Rechnung; abgerechnete Zuordnungen nicht löschbar, Pooleintrag nicht korrigierbar, Ende nicht vor abgerechnetem Zeitraum | V-B-04 |
| Rechte | ohne `billing.*` (auch Administration und Beitragsverwaltung) 403; Vorbereiten und Freigeben auf getrennte Rollen verteilbar; Vergabe der Rolle „Abrechnung“ nur mit Begründung; Rechteabdeckungstest | V-R-02, TA-A04 |
| Oberfläche | Vitest: Menüpunkt nur mit einem der Rechte; E2E mit axe: Fällige jetzt erzeugen, Freigabe, Verwerfen-Dialog, Rechnungen im Mitgliederreiter | V-B-04, TA-F01 |

## 4d. Tests der Phase 0.3.2 (Geschäftsjahr, B-4/B-5)

| Bereich | Tests | Anforderungen |
|---|---|---|
| Raster und Anteil | `tests/unit/test_contributions_domain.py`: Rasterbeginn bei Geschäftsjahr ab Januar, Juli, Oktober und Quartalen ab Februar; Zeiträume bis Rasterende, danach Rasteranfang; alle sechs Regeln (auch Schaltjahr taggenau), voll am Rasteranfang, individuell und einmalig ohne Anteil; „beitragsfrei in den letzten N Monaten“; kaufmännische Rundung; zzgl. Betrag anteilig oder voll | V-B-01, V-B-02, AT-02 |
| Erzeugung | `tests/api/test_billing.py`: Eintritt 15.08. → 5/12 mit zzgl. Betrag, danach volles Geschäftsjahr; Anteil im Entwurf und in der Vorschau; Regeländerung wirkt nach „Neu berechnen“; Geschäftsjahr ab 01.07. mit beitragsfreiem Beginn im Mai (keine Nullrechnung) | V-B-04, B-10 |
| „Ändern ab“ ohne Doppelung | `test_last_period_end_bills_started_period_fully`; `test_change_from_date_does_not_bill_period_twice` (Wechsel ab 01.07. bei offenem Jahr: neue Zuordnung ab 01.01. des Folgejahres, zu frühe Daten abgewiesen, Lauf erzeugt je Zeitraum genau eine Rechnung); `test_correcting_predecessor_must_not_reach_into_successor` | V-B-02, V-B-04 |
| Prüfung der Eingaben | anteilige Regel und „beitragsfrei“ nur bei „nach Geschäftsjahr“ (Dienst und Check-Constraint), unbekannte Werte abgewiesen | V-B-01 |
| Oberfläche | E2E mit axe: Pooleintrag „nach Geschäftsjahr“ anlegen, Zuordnung mit Beginn 15.08.2026 zeigt 15,00 € bis 31.12.2026 „anteilig 5 von 12 Monaten“ | V-B-01, TA-F01 |
| Vier-Augen-Prinzip (B-11) | `test_four_eyes_settings_need_own_right` (Schalten nur mit `billing.settings`; Administration und Rolle „Abrechnung“ erhalten 403; Versionskonflikt 409; Audit-Eintrag); `test_four_eyes_blocks_whoever_prepared` (von Hand erzeugt: Einzelfreigabe 400 `four_eyes`, Sammelfreigabe zählt „gesperrt“, zweite Person darf); `test_four_eyes_automatic_drafts_and_recalculation` (automatischer Entwurf frei, nach Änderung der Zuordnung oder Neu berechnen gesperrt); Vitest Menüpunkt nur mit eigenem Recht; E2E mit axe: Rolle mit `billing.settings` anlegen, Schalter einschalten, eigener Entwurf ohne „Freigeben“ und ohne Auswahl | V-B-04, TA-A04, TA-F01 |
| Abrechnungsbeginn (B-15) | `test_due_periods_before_billing_start` (Altbestand getrennt, nicht zur Grenze gezählt, Geschäftsjahr, Ende vor Stichtag); `test_billing_start_skips_old_periods_without_invoice` (jährlich, monatlich, einmalig; Datum rückt weiter; Audit); `test_billing_start_does_not_count_towards_backlog`; `test_billing_start_with_fiscal_year_skips_whole_started_year`; `test_billing_start_settings_validated_and_audited` (Format, Recht, Audit); E2E: Feld leer voreingestellt, axe | V-B-04, V-I-03 |
## 4e. Tests der Phase 0.3.3 (Festschreibung, Storno, Briefpapier, PDF; S-1, S-3, S-4, B-14)

| Bereich | Tests | Anforderungen |
|---|---|---|
| Festschreibung | `tests/api/test_invoice_finalize.py`: Nummer, Rechnungsdatum, Fälligkeit, Momentaufnahme, Verwendungszweck mit Mitgliedsnummer und abweichendem Zahler; Platzhalter im Snapshot; Voraussetzungen (Anschrift, IBAN, Zahlungsart, Textbaustein) ohne Verbrauch einer Nummer; Sammelfestschreibung mit Meldungen | V-B-03, V-B-06 |
| Lückenlose Nummern | `test_numbers_are_gapless_per_type_and_year`; `test_parallel_finalize_gets_distinct_gapless_numbers` (Threads gegen echte PostgreSQL) | V-B-06, AT-03 |
| Unveränderlichkeit | `test_finalized_invoice_is_immutable_in_database`, `test_archived_pdf_is_immutable`, `test_letterhead_remove_keeps_row` (Trigger lehnen UPDATE und DELETE ab) | V-B-06 |
| Storno | `test_cancel_creates_own_document_and_keeps_original`, `test_cancel_with_rebill_creates_new_draft`, `test_cancel_only_finalized_and_needs_own_right`, `test_cancellation_pdf` | V-B-06, S-1 |
| Rechnungs-PDF | `tests/api/test_invoice_pdf.py`: Text des PDF (Nummer, Empfänger, Positionen, Betrag, IBAN, Verwendungszweck, Fälligkeit) aus der Momentaufnahme, nicht aus geänderten Stammdaten; zweiter Abruf byte-gleich; Barzahlung ohne Überweisungsblock; nur festgeschriebene Rechnungen; Administration ohne Zugriff | V-B-05, B-14 |
| GiroCode | `test_girocode_contents`: Kontoinhaber, IBAN ohne Leerzeichen, Betrag, Verwendungszweck; ohne IBAN kein Code | B-14 |
| Briefpapier | `test_letterhead_used_for_pdf_and_kept_per_invoice` (Briefpapier der Festschreibung bleibt nach Austausch maßgeblich); Ablehnung von Nicht-PDF, beschädigt, drei Seiten, A5, quer, JavaScript-Aktion, verschlüsselt – jeweils vor der Virenprüfung; Virenprüfung nicht erreichbar bzw. Fund mit Audit; mit echtem ClamAV in der CI (`test_letterhead_with_real_scanner`, EICAR) | S-4, TA-O03 |
| Ränder und Vorschau | `test_layout_and_preview` (Plausibilitätsprüfung, Feldfehler, Versionskonflikt, Vorschau mit erfundenen Angaben); `test_letterhead_requires_org_right` | S-4, TA-S02 |
| Oberfläche | E2E mit axe: Briefpapier über die Oberfläche hochladen (erfundenes PDF), Ränder mit Fehlermeldung und Speichern, Vorschau abrufen, PDF der festgeschriebenen Rechnung herunterladen (Dateiname mit Nummer), Storno-PDF-Link | V-B-05, TA-F01 |

### 4.1 Prüffälle WISO-Format (Auszug)

| Fall | Erwartung |
|---|---|
| Kopfzeile exakt 55 Spalten | erkannt, keine Meldung |
| Fehlende / unbekannte / vertauschte Spalten | Hinweis mit Spaltenname; doppelte Spalten: Fehler |
| UTF-8 mit BOM, Windows-1252, ISO-8859-1 | Umlaute (ä, ö, ü, ß) korrekt; falsche Kodierung: Fehler mit Zeile |
| CRLF, LF, gemischt | erkannt und gemeldet |
| Feld mit Semikolon, Anführungszeichen, Zeilenumbruch | unverändert gelesen und geschrieben |
| PLZ `01234` | bleibt `01234` |
| Leere Werte | bleiben leer |
| Ungültiges Datum | Fehler mit Zeile und Spalte, Originaltext bleibt |
| Falsche Feldanzahl, offenes Anführungszeichen | Fehler mit Zeile |
| Wert `=SUMME(1;2)` | verlustfreier Export unverändert; Export „Tabellenkalkulation“ mit `'` |
| Zufällige Werte (Seed 4711), alle Kodierungen und Zeilenenden | Rundlauf verlustfrei |

## 4f. Tests der Phase 0.3.4 (Versand, Druckliste; B-13)

| Bereich | Tests | Anforderungen |
|---|---|---|
| E-Mail mit PDF | `tests/api/test_invoice_delivery.py::test_email_with_pdf_attachment` (Zustellung an den SMTP-Testserver – **Simulation**, Anhang ist das archivierte PDF, Vorlage mit eingesetzten Platzhaltern, Versandstand) | V-B-05, V-B-06, TA-M04 |
| Kein Doppelversand | `test_send_twice_needs_resend`, `test_processing_is_idempotent` (wiederholte Verarbeitung erzeugt keine zweite E-Mail) | V-B-06, AT-03 |
| Wegwahl | `test_without_valid_email_goes_to_print_list` (fehlend, ungültig, Post gewählt), `test_smtp_not_configured_blocks_email_but_not_post`, `test_valid_email` | V-B-06, V-I-03 |
| Druckliste | `test_print_list_pdf_mark_printed_and_withdraw` (Sammel-PDF, Auswahl, als versendet markieren, Herausnehmen) | V-B-06 |
| Storno | `test_cancellation_withdraws_open_print_entry`, `test_pending_invoice_delivery_is_withdrawn_when_cancelled`, `test_cancellation_of_sent_invoice_is_sent` | V-B-06 |
| Schutz und Rechte | `test_only_finalized_documents_are_sent`, `test_send_requires_right`, `test_delivery_history_is_protected`, `test_email_attachments_are_immutable`, Rechteabdeckungstest | V-B-06, V-X-01 |
| Fehler | `test_failed_preparation_is_reported_and_retryable` | V-B-06 |
| Oberfläche | `nav.test.ts` (Druckliste nur mit `invoices.send`); E2E „Festschreiben, Versand und Storno“: Versenden über die Druckliste, Sammel-PDF, als versendet markieren, Storno versenden, axe für Versanddialog und Druckliste | V-B-06, TA-W03 |

## 4g. Nachträge 0.3.4 (OE-12, OE-17, OE-18)

| Bereich | Tests | Anforderungen |
|---|---|---|
| Ansehen und Ändern | `tests/api/test_sys_view_rights.py`: mit `…read` sind alle Sys-Seiten lesbar (13 Abrufe), alle 27 ändernden Endpunkte antworten 403; Vorlagenvorschau mit Leserecht; `…manage` schließt Ansehen ein; Leserechte in der Systemadministration; `nav.test.ts` | TA-S02, OE-12 |
| WISO-Dateien | `test_sources_expire_after_90_days` (Frist, übernommene behalten Bericht und Zeilen, nie übernommene werden verworfen, Audit ohne Person, wiederholbar) | OE-17, V-I-06 |
| Sicherung | Auswahl der zu löschenden Sicherungen (Muster, Alter, neue Sicherung ausgenommen) mit Testdateien geprüft; Sicherung und Wiederherstellung im CI-Job e2e | OE-18, V-X-02, TA-B05 |

## 4h. Tests der Phase 0.3.5 (Erlöse und Rechnungen über Erlöse; S-1, S-2)

| Bereich | Tests | Anforderungen |
|---|---|---|
| Rechenregel | `tests/unit/test_revenue_domain.py` (Position gerundet, Steuer je Satz einmal gerundet, Mengen mit Nachkommastellen, Gruppen nach Hinweis, Prüfung der Steuerangaben, Bezeichnungen); `frontend/src/api/revenues.test.ts` (Vorschau rechnet in ganzen Cent wie der Server) | V-B-05, V-K-01 |
| Erlöse | `tests/api/test_revenue_invoices.py::test_revenue_items_crud_and_validation` (Hinweis bei Befreiung Pflicht, eindeutige Bezeichnung, zwei Nachkommastellen, Versionskonflikt, Löschen unbenutzter), `test_used_item_can_only_be_deactivated` | V-B-05, S-2 |
| Rechte | `test_revenue_rights` (ohne Abrechnungsrecht 403; Vorbereiten darf Erlöse ansehen, nicht ändern), Rechteabdeckungstest | V-X-01 |
| Entwurf | `test_draft_totals_lines_and_edit` (Summen, Steuergruppen, eigene Bezeichnung und Preis, Leistungszeitraum, Filter nach Dokumenttyp, kein „Neu berechnen“ und kein „erneut abrechnen“), `test_draft_validation` (Platzhalter ohne Wert, leere Positionen, Zeitraum, Menge 0), `test_four_eyes_applies_to_revenue_drafts` | V-B-04, V-B-05, B-11 |
| Festschreiben und PDF | `test_finalize_requires_tax_number_and_recipient_address`, `test_finalize_number_snapshot_pdf_and_immutability` (Nummer `RE-…`, Steuernummer im Snapshot, PDF mit Leistungsdatum, Steuerausweis und Befreiungshinweis; Positionen und Steuer per SQL unveränderlich) | V-B-05, V-B-06 |
| Storno | `test_cancel_with_correction_draft` (Storno `ST-…`, Korrekturentwurf als Kopie, Storno-PDF negativ, Audit) | V-B-06 |
| Mitgliedsmaske | `test_member_tab_lists_revenue_invoices` | V-M-02 |
| Oberfläche | E2E „Erlöse und Rechnung von Hand“: Erlös anlegen (mit Fehlermeldung bei fehlendem Hinweis), Rechnung mit Empfängersuche, Vorschau, Bearbeiten, Vier-Augen-Hinweis, Verwerfen ohne „erneut abrechnen“, axe für alle Dialoge | V-B-05, TA-W03 |

## 4i. Tests der Version 0.3.7 (Funktionen, Bankverbindungen, Import Mitgliederliste)

| Bereich | Testfälle | Datei |
|---|---|---|
| IBAN und Listenformat | Länge je Land, Prüfziffer, BIC, Kürzung, Gruppierung; Datum `TT.MM.JJJJ`, Beträge mit Komma, Kategorien mit Komma, Kopfzeile in beliebiger Reihenfolge, unbekannte und fehlende Spalten, Pflichtfeld Name, falsche Feldanzahl, IBAN nie im Klartext in Zeilenwerten | `tests/unit/test_member_list_csv.py` |
| Ortsteil, Funktionen, Bankverbindungen | Ortsteil speichern und suchen; Funktionen anlegen, zuordnen mit Zeitraum, Filter, Löschschutz; IBAN-Prüfung, Verschlüsselung, Kürzung, Abruf mit Audit-Eintrag; Rechte `members.functions`, `members.bank.read`, `members.bank.write`; Administration ohne Zugriff | `tests/api/test_member_details.py` |
| Import Mitgliederliste | Probelauf mit Zählung und Einstellungen, Übernahme mit Funktionen, IBAN und Beitragszuordnung mit Spende, Wiederholimport ohne Dubletten, Zuordnung über bestätigte Nummer, Ablehnung ohne Spalte „Name“, Rechte für Nebenwirkungen (403 ohne `members.bank.write`/`members.functions`) | `tests/api/test_member_list_import.py` |
| Oberfläche | Import mit Importformat „Mitgliederliste“, Kategorie-Zuordnung, Übernahme, Reiter Funktionen und Bankverbindung mit IBAN-Abruf, Seite Funktionen, Filter, jeweils mit axe | `e2e/tests/grundausstattung.spec.ts` |

## 4j. Tests der Version 0.3.8 (E-Rechnung, S-5, AT-04)

| Bereich | Testfälle | Datei |
|---|---|---|
| Domäne | Pflichtangaben je Format (XRechnung strenger als ZUGFeRD), Steuernummer, BR-O-11 (nicht steuerbar nicht mischbar), kein Satz an O-Positionen, Steuernummer als Verkäuferkennung, Mengeneinheiten (UN/ECE), Ländercode, Auswertung des Prüfberichts | `tests/unit/test_einvoice_domain.py` |
| Einbindung mit dem Prüfwerkzeug | Vorgabe am Kontakt → Entwurf, änderbar und abwählbar; Beitragsrechnung nie (Datenbankregel); fehlende Angaben, nicht erreichbares bzw. ablehnendes Prüfwerkzeug: keine Festschreibung, keine Nummer; XRechnung festschreiben, archivieren (unveränderlich), XML und Prüfbericht herunterladen, Beträge = Rechnung, Versand mit PDF und XML an die E-Rechnungsadresse; ZUGFeRD: XML im PDF = Archiv, Gutschrift 381 mit Bezug, im Storno-PDF; Rechnung ohne E-Rechnung unverändert | `tests/api/test_einvoice.py` (mit `VEREIN_TEST_REQUIRE_EINVOICE_VALIDATOR=1` Pflicht, in der CI gegen das Image aus `deploy/einvoice-validator`) |
| Betrieb | Image baut mit Prüfsummenprüfung, Container schreibgeschützt ohne Capabilities `healthy`, gültige E-Rechnung 200, ungültige 406, Weboberfläche aus; im Compose-Stack vom Backend erreichbar; Trivy-Scan | CI (`backend`, `e2e`, `images`) |
| Oberfläche | Format und Käuferreferenz im Rechnungsdialog, gespeichert und wieder angezeigt; Abschnitt E-Rechnung in der Mitgliedsmaske; axe | `e2e/tests/grundausstattung.spec.ts` |

## 4k. Tests der Version 0.3.9 (ZUGFeRD als Voreinstellung, OE-22)

| Bereich | Testfälle | Datei |
|---|---|---|
| Einbindung | Voreinstellung ZUGFeRD ohne gespeicherte Einstellung; Kontakt mit „Vorgabe des Vereins“ erhält das Standardformat, Kontakt ohne Angabe keine E-Rechnung; Umstellung auf XRechnung bzw. keine E-Rechnung wirkt nur auf neue Entwürfe; Audit-Eintrag je Änderung | `backend/tests/api/test_einvoice.py` |
| Rechte | Einstellung nur mit „Abrechnungseinstellungen ändern“; ungültiges Format abgelehnt (422) | `backend/tests/api/test_einvoice.py` |
| Oberfläche | Standardformat in den Abrechnungseinstellungen voreingestellt ZUGFeRD; neuer Kontakt mit „Vorgabe des Vereins“ vorausgewählt und gespeichert; axe | `e2e/tests/grundausstattung.spec.ts` |

## 4l. Tests der Version 0.4.0 (Konten, Kassenbuch, offene Posten; K-1 bis K-8)

| Bereich | Testfälle | Datei |
|---|---|---|
| Rechte | Administration und Abrechnung ohne Zugriff auf Konten und offene Posten; Rolle „Finanzen“ mit allen fünf Rechten; Leserolle (Kassenprüfung) sieht offene Posten, darf weder ausgleichen noch Konten anlegen; Rechteabdeckungstest für alle neuen Endpunkte | `backend/tests/api/test_finance.py`, `test_policy_coverage.py` |
| Konten | IBAN-Prüfziffer und Pflicht bei Bankkonten, keine Bankverbindung bei Kassen, IBAN und Bezeichnung eindeutig, BIC-Normalisierung, Versionsprüfung beim Ändern | `backend/tests/api/test_finance.py` |
| Kassenbuch (K-1, K-2) | keine Buchung von Hand auf Bankkonten; Datum nicht vor Anfangsdatum und nicht in der Zukunft; Betrag ≠ 0 und höchstens zwei Nachkommastellen; laufender Kontostand und Summen; Storno nur mit Grund, genau einmal, nicht für Storno-Buchungen; Trigger verhindert Ändern und Löschen; Audit-Einträge | `backend/tests/api/test_finance.py` |
| Offene Posten (K-3 bis K-7) | Status offen/teilweise/ausgeglichen/überfällig mit Tagen; Zuordnung nur von Zahlungseingängen, höchstens freier Rest bzw. offener Betrag; Überzahlung bleibt am Umsatz; Zahlungsstatus in der Rechnungsliste; Storno-Sperre bei Zahlungen (K-5) und kein Storno eines zugeordneten Umsatzes; Lösen mit Grund, nur einmal, Trigger verhindert Löschen; Ausgleich (Zahlung ohne Umsatz, Erlass) mit Begründung, nicht über den offenen Betrag, nicht in der Zukunft; Rücknahme öffnet die Forderung; Filter, Suche, offene Summe und Altersstruktur; stornierte Rechnungen nehmen keine Zahlungen an | `backend/tests/api/test_finance.py` |
| Oberfläche | Rolle zuweisen; Konto mit ungültiger IBAN abgelehnt; Kasse mit Anfangssaldo; Einnahme und Ausgabe buchen, Kontostand; Storno mit Grund; Seite Offene Posten mit Altersstruktur; axe auf allen Dialogen und Seiten; Hilfsfunktionen (Vorzeichen, kleinerer Betrag ohne Gleitkommazahl, Statusanzeige) | `e2e/tests/grundausstattung.spec.ts`, `frontend/src/api/finance.test.ts` |

## 4m. Tests der Version 0.4.1 (Kontoauszug-Import, V-F-05, K-9 bis K-14)

| Bereich | Testfälle | Datei |
|---|---|---|
| Parser | Formaterkennung; CAMT.053 mit Salden, Status, Storno-Kennzeichen, aufgeteilter Sammelbuchung und Gegenseite; ZIP mit mehreren CAMT, verschlüsseltes ZIP abgelehnt; DTD/Entitäten abgelehnt (XXE, „Billion Laughs“); MT940 mit Fortsetzungszeilen, SEPA-Unterfeldern, BLZ/Konto; MT942 abgelehnt; CSV mit Windows-1252, Trennzeichen-Erkennung, Kopfzeile, Spaltenvorschlag, Soll/Haben, Beträge in deutscher und englischer Schreibweise; Grenzen | `backend/tests/unit/test_bank_statements.py` |
| Importlauf | Probelauf ohne Buchung; Übernahme mit Kontostand; erneuter Import → Dubletten über Bankreferenz und Hinweis „bereits übernommen“; MT940 desselben Zeitraums → vermutliche Dubletten, Einzelfreigabe; falsches Konto (IBAN und BLZ/Konto) sperrt; Anfangsdatum → „außerhalb“; Kasse, Virus (EICAR) und unbekanntes Format abgelehnt; CSV-Zuordnung (unbrauchbar, unbekannte Spalte, korrigiert), Profil je Konto; veralteter Probelauf wird neu berechnet; Verwerfen löscht Original; Download des Originals; Zuordnung einer importierten Zahlung; Trigger gegen Ändern; Storno importierter Umsätze nur mit Importrecht; Rechte (Leserolle, fremde Rolle) | `backend/tests/api/test_statement_import.py` |
| Oberfläche | CSV hochladen, Spaltenvorschlag, Vormerkung, Kontostand nach Übernahme, Übernahme, Herkunft in der Buchungsliste, erneuter Upload als vermutliche Dublette, Verwerfen; axe auf Upload, Vorschau und Buchungsliste; Hilfsfunktionen der Anzeige | `e2e/tests/grundausstattung.spec.ts`, `frontend/src/api/finance.test.ts` |

## 4n. Tests der Version 0.4.2 (SEPA-Lastschrift, V-F-06, AT-06, K-15 bis K-22)

| Bereich | Testfälle | Datei |
|---|---|---|
| Mandate | Referenz automatisch (`10.081-01`, `-02`) und von Hand, Zeichensatz und Eindeutigkeit, Gläubiger-ID Pflicht, Widerruf mit Grund, Löschen nur ungenutzt, Rechte; Status gültig/verfallen (36 Monate)/verbraucht; Kontowechsel bei genutztem Mandat setzt die Änderungsmeldung | `backend/tests/api/test_direct_debits.py` |
| Festschreiben | Lastschrift ohne Mandat bzw. ohne Gläubiger-ID gesperrt; Vorabinformation im PDF (Einzugstag, Mandatsreferenz, Gläubiger-ID); Fälligkeit nach Frist und Bankarbeitstag (Ostern) | `test_direct_debits.py` |
| Stapel und Datei | Kandidaten mit Gründen (nicht fällig, nicht versendet, Frist läuft), Einzugstag nur Bankarbeitstag und nach heute, Vier-Augen-Sperre, Freigabe, Export mit Schemaprüfung (XSD pain.008.001.08, ohne Netz), Inhalt der Datei (Nachrichten-ID, Summe, Ende-zu-Ende-Referenz, Mandat), Trigger gegen Ändern der Datei, Download mit Prüfsumme, kein Verwerfen nach Export, Storno einer Rechnung im offenen Stapel gesperrt | `test_direct_debits.py` |
| Gutschrift und Rücklastschrift | Sammelgutschrift, Einzelgutschriften über Ende-zu-Ende-Referenz, Rücklastschrift vor und nach der Gutschrift, Verrechnung der Rückbuchung, Rechnung wieder offen, erneuter Einzug | `test_direct_debits.py` |
| Datei-Baustein | Zeichensatz-Umschreibung, Feiertage (TARGET2), OOFF und Änderungsmeldung (SMNDA, ursprüngliche IBAN), Schemafehler | `test_pain008_amendment_one_off_and_calendar` |
| Oberfläche | Mandat erfassen mit Referenz aus der Mitgliedsnummer, Einstellungen (Frist 5 Tage, Vier-Augen aus), Lastschriften-Seite und Stapel vorbereiten; axe; Summenfunktion ohne Gleitkomma | `e2e/tests/grundausstattung.spec.ts`, `frontend/src/api/directDebits.test.ts` |

## 4o. Tests der Version 0.4.3 (Zuordnungsvorschläge und Umbuchungen, V-F-07, F-7, K-23 bis K-30)

| Bereich | Testfälle | Datei |
|---|---|---|
| Erkennung (reine Logik) | Rechnungsnummer mit Leerzeichen und Zeilenumbruch, Wortgrenzen; Mitgliedsnummer mit und ohne Tausenderpunkt (nicht in „100,81“, „10.0812“, „210081“); Betrag allein ergibt keinen Vorschlag; Teil- und Überzahlung; Sammelzahlung nur bei genau passender Summe; Mehrdeutigkeit nie „sicher“ | `backend/tests/unit/test_payment_matching.py` |
| Vorschläge (API) | Übernahme genau einmal mit Audit; Mitgliedsnummer und IBAN aus der Bankverbindung; veränderter oder manipulierter Schlüssel abgelehnt; Rechnungen in offenem Lastschriftstapel ausgeschlossen; Rechte | `backend/tests/api/test_payment_matching.py` |
| Umbuchungen (API) | Vorschlag Kasse ↔ Bank („möglich“) und mit IBAN des Vereinskontos („sicher“); Verknüpfen nur bei gleichem Betrag, verschiedenen Konten, ohne Zuordnung; nicht in Summen, offenen Eingängen und Zuordnung; Storno gesperrt; Lösen mit Grund; Gegenbuchung im Kassenbuch nur mit Kassenrecht | `test_payment_matching.py` |
| Oberfläche | Seite Zuordnung mit Filter und leerer Liste, Umbuchung mit Gegenbuchung im Kassenbuch, Kennzeichen und Summenzeile, Lösen; axe (Kontrast der Links in hervorgehobenen Zeilen behoben); Anzeige der Rechnungsnummern eines Sammelvorschlags | `e2e/tests/grundausstattung.spec.ts`, `frontend/src/api/finance.test.ts` |

## 4p. Tests der Version 0.4.4 (Bankabruf als Simulation, V-F-02, V-F-04, V-F-08, AT-05 teilweise, K-31 bis K-37)

| Bereich | Testfälle | Datei |
|---|---|---|
| Simulationsadapter (reine Logik) | gültiges CAMT.053 mit Salden, reproduzierbar; falsche PIN, falsche TAN, Verbindungsabbruch, App-Freigabe; TAN nur für Zeiträume älter als 90 Tage; Zeitraum vor dem Beginn und fremde IBAN abgelehnt | `backend/tests/unit/test_banking_simulation.py` |
| Bankzugänge und Vorgänge (API) | ohne Einstellung kein Adapter, auch kein FinTS; Synchronisieren mit TAN, Wiederanlauf nach falscher TAN; automatische Verknüpfung über die IBAN; Umsatzabruf als Kontoauszug-Import im Probelauf mit Herkunft „simulation“, Übernahme, erneuter Abruf nur Dubletten; Freigabe für ältere Zeiträume; PIN, TAN und Anmeldename weder im Zwischenstand noch im Audit-Protokoll noch im Klartext in der Datenbank; Sperre nach 3 falschen PINs und Zurücksetzen; nur ein offener Vorgang, Ablauf, Abbruch, Verbindungsabbruch, App-Freigabe, Versionskonflikt; fremde Zugänge 404; Abruf ohne Recht für Kontoauszüge 403 | `backend/tests/api/test_banking.py` |
| Oberfläche | Bankzugang einrichten, Synchronisieren mit PIN und TAN (PIN wird für die Freigabe erneut abgefragt), Verknüpfung, Umsatzabruf führt zum gekennzeichneten Kontoauszug im Probelauf; axe auf allen Dialogen; Zustandskennzeichen | `e2e/tests/grundausstattung.spec.ts`, `frontend/src/api/banking.test.ts` |

## 4zh. Tests der Version 0.7.6 (Budgets, Plan-Ist und Export für die Steuerberatung, V-A-03, BU-1 bis BU-8, KK-1 bis KK-8)

| Bereich | Testfälle | Datei |
|---|---|---|
| Budgets anlegen (BU-1, BU-2) | Ziel Pflicht, Verwendung passt zur Art und setzt sie, Richtung passt zur Art, Geschäftsjahr im erlaubten Bereich, kein negativer Plan, Kombination eindeutig, Projekt allein in beide Richtungen; Ändern mit Versionsprüfung, Löschen, Vorjahr übernehmen nur fehlender Kombinationen; Audit | `backend/tests/api/test_budgets.py` |
| Plan-Ist und Warnung (BU-3, BU-4) | Ist aus Teilpositionen mit Projektanteil, festgeschriebener Anteil, Warnschwelle und Überschreitung nur bei Ausgaben, Einnahmen ohne Stand, Schwelle einstellbar (50 bis 100), Überschneidung erkannt, Ist des Geschäftsjahres gesamt; Beträge als Decimal | `backend/tests/api/test_budgets.py` |
| Förderbudget (BU-5) | Förderbudget über die Laufzeit neben dem Jahresbudget | `backend/tests/api/test_budgets.py` |
| Hinweis beim Zuordnen und Kachel | Stand nach dem Speichern ohne Doppelzählung der bisherigen Zuordnung, keine Sperre, Einnahmen ohne Hinweis; Kachel nur mit Budgets, Link ins Geschäftsjahr | `backend/tests/api/test_budgets.py` |
| Export Plan-Ist | CSV mit Dezimalkomma, Excel, PDF; Audit | `backend/tests/api/test_budgets.py` |
| Kontonummern (BU-6) | nur Ziffern 1 bis 8, leeren, Versionskonflikt, Speichern der Art lässt die Nummer unberührt; Audit | `backend/tests/api/test_budgets.py` |
| Export Steuerberatung (BU-7) | nur festgeschriebene Teilpositionen, Umbuchung als Geldtransit, ohne Storno und offene Buchungen, „vorläufig“ mit Anzahl, fehlende Kontonummern, Summen, CSV und Excel, Zeitraum geprüft; Audit | `backend/tests/api/test_budgets.py` |
| Rechte (BU-8) | Pflege mit `accounting.master_data`, Ansehen mit Rechten der Buchhaltung, Export mit `accounting.export`; Kassenprüfung sieht und exportiert, ändert nicht; Administration ohne Zugriff; Rechteabdeckung | `backend/tests/api/test_budgets.py`, `backend/tests/api/test_policy_coverage.py` |
| Oberfläche | Kontonummer prüfen, Geschäftsjahre, nur geänderte Kontonummern senden; Budget anlegen, Plan-Ist, Warnschwelle, Kontonummer pflegen mit Fehlerhinweis, Exportstand (axe) | `frontend/src/api/budgets.test.ts`, `e2e/tests/grundausstattung.spec.ts` |

## 4zg. Tests der Version 0.7.5 (Gruppen, Haushalte, gesetzliche Vertretung, Ehrungen und Jubiläen, V-M-04, I-1 bis I-8, JJ-1 bis JJ-10)

| Bereich | Testfälle | Datei |
|---|---|---|
| Gruppen (JJ-1) | Bezeichnung eindeutig, Über-Gruppe ohne Schleife, höchstens 5 Ebenen, Löschen nur unbenutzt; Zugehörigkeit mit Zeitraum und Historie; Filter mit Untergruppen, nur heute gültig; Rechte (`members.functions` für Stammdaten, `members.write` für Zuordnung) | `backend/tests/api/test_member_relations.py` |
| Haushalte (JJ-2, JJ-3) | Anlegen mit Rolle, Hinzufügen, Rolle ändern, ein Haushalt je Kontakt, Auflösen beim letzten Austritt, Versionskonflikt; Filter; Rundschreiben „ein Brief je Haushalt“ nach Rolle, E-Mails weiter an jede Person | `backend/tests/api/test_member_relations.py` |
| Gesetzliche Vertretung (JJ-4 bis JJ-6) | verknüpft oder frei, höchstens zwei, nicht sich selbst; Zustimmung nicht in der Zukunft; Filter „Minderjährig ohne Vertretung“; Übernahme aus dem angenommenen Portal-Antrag mit Datum der Bestätigung | `backend/tests/api/test_member_relations.py`, `backend/tests/api/test_applications.py` |
| Ehrungen und Jubiläen (JJ-7, JJ-8) | Ehrungsarten eindeutig, deaktivierte nicht neu verleihen, kein Datum in der Zukunft; anrechenbares Eintrittsdatum; Jubiläumsjahre prüfen; Jubiläumsliste mit Austritt, 29.02. und möglicher Ehrung; Ehrungsliste nach Art und Zeitraum; Haushaltsliste | `backend/tests/api/test_member_relations.py` |
| Anonymisierung und Auskunft (JJ-9) | Haushalt, eigene Vertretungen und Zustimmungsdatum entfernt, Gruppen und Ehrungen bleiben; Abschnitte der Auskunft | `backend/tests/api/test_member_relations.py`, `backend/tests/api/test_privacy.py` |
| Oberfläche | Alter am Stichtag, Jubiläumsjahre aus Text; Listenparameter; Filter-Zusammenfassung mit Gruppe und Ehrung; Gruppe mit Unter-Gruppe, Ehrungsart, Zuordnung, Haushalt und Ehrung am Kontakt, Historie, Filter der Mitgliederliste (axe) | `frontend/src/pages/members/Relations.test.ts`, `frontend/src/pages/members/ListsDialog.test.ts`, `frontend/src/api/circulars.test.ts`, `e2e/tests/grundausstattung.spec.ts` |

## 4zf. Tests der Version 0.7.4 (Rundschreiben und Listen, V-M-05, G-1 bis G-8, HH-1 bis HH-10)

| Bereich | Testfälle | Datei |
|---|---|---|
| Listen (G-7, HH-1) | Adress-, Geburtstags- und Unterschriftenliste als PDF, CSV und Excel, Etiketten als PDF; Filter und Auswahl; Geburtstage über den Jahreswechsel, 29.02. im Gemeinjahr, runde Geburtstage, ohne Geburtsjahr; Grenzen (366 Tage, 5.000); Recht `members.export`, Audit | `backend/tests/api/test_member_lists.py`, `frontend/src/pages/members/ListsDialog.test.ts` |
| Regeln (HH-2, HH-5) | Platzhalterprüfung (unbekannt, einzelne Klammer), Briefanrede förmlich/persönlich/Organisation, Wegwahl je Art und Einstellung | `backend/tests/api/test_circulars.py` |
| Kommunikation am Kontakt (HH-3, HH-9) | Herkunft Pflicht, kein Zukunftsdatum, Widerruf nicht vor Einwilligung, Historie, Rechte (`members.write`, Liste nur mit `members.communicate`) | `backend/tests/api/test_circulars.py` |
| Verteiler (HH-7) | Name eindeutig, Filter neu ausgewertet, Löschen übergibt den Filter an Entwürfe | `backend/tests/api/test_circulars.py` |
| Vorschau | Mitteilung nur an Mitglieder, Newsletter nur mit Einwilligung, Brief bei fehlender Adresse, Widerspruch, leerer Entwurf mit Problemen | `backend/tests/api/test_circulars.py` |
| Anhänge (HH-6) | nur PDF, Anzahl und Gesamtgröße, Virus abgelehnt, Scanner aus abgelehnt | `backend/tests/api/test_circulars.py` |
| Versand (HH-4) | Testmail, Bestätigung der Zahl, Nummer RS, E-Mails mit gemeinsamem Anhang (SMTP-Testserver), Serienbrief-PDF, „gedruckt“, Historie; ohne SMTP bzw. ohne Empfänger abgelehnt | `backend/tests/api/test_circulars.py` |
| Löschliste und Anonymisierung (HH-8) | fällig nach drei Jahren, Freigabe durch zweite Person, Inhalte gelöscht, Anzahlen bleiben; Anonymisierung leert Empfängerzeilen und Einwilligung | `backend/tests/api/test_circulars.py` |
| Oberfläche | Filter in Adresse und zurück, Zusammenfassung, Anzahlen; Verteiler aus der Mitgliederliste, Platzhalterfehler, Vorschau, Versand mit Häkchen, Kommunikation am Kontakt mit Pflicht zur Herkunft (axe) | `frontend/src/api/circulars.test.ts`, `e2e/tests/grundausstattung.spec.ts` |

## 4ze. Tests der Version 0.7.3 (Spenden und Zuwendungsbestätigungen, V-S-01, E-1 bis E-8, FF-1 bis FF-10)

| Bereich | Testfälle | Datei |
|---|---|---|
| Regeln | Betrag in Worten (ein Euro, einhunderteins, Cent, Millionen); Prüfung des Bescheids (fehlende Angaben, genau 5 Jahre noch gültig, § 60a mit 3 Jahren und 29.02., Datum in der Zukunft); Wortlaut des Bescheidtextes je Art | `backend/tests/api/test_donations.py` |
| Rechte (E-8) | Administration und Abrechnung 403; Rolle „Finanzen“ beide Rechte; nur `donations.manage` darf nicht freigeben, keine Einstellungen, keine Druckliste | `backend/tests/api/test_donations.py` |
| Einzelbestätigung | Spende von Hand nur bis zum freien Rest, Umsatz danach verbraucht; Beiträge nicht bestätigt bei E-1 „aus“; Entwurf nur einmal je Zuwendung; Freigabe ohne Bescheid abgelehnt, mit Bescheid Nummer ZB, archiviertes PDF mit Muster, Betrag in Worten, Bescheid und Unterschriftszeile; Datenbank verhindert Änderung; bestätigte Spende nicht stornierbar; Versand mit Unterschrift nur über die Druckliste; Storno leert die Druckliste und öffnet die Zuwendungen; Audit-Einträge | `backend/tests/api/test_donations.py` |
| Sammelbestätigung | erst nach Ablauf des Jahres; Vorschläge mit Anzahl und Summe, ohne Anschrift gesperrt; PDF mit Zeitraum, Anlage, Gesamtsumme; bestätigte Zuordnung nicht lösbar, Umsatz nicht stornierbar; Rücklastschrift löst trotzdem und erzeugt einen Hinweis | `backend/tests/api/test_donations.py` |
| Einstellungen und Versand | maschinell nur nach Anzeige beim Finanzamt; Beiträge als Mitgliedsbeitrag bei E-1 „an“; geänderte Einstellung macht den Entwurf ungültig; maschinell erstellt per E-Mail mit Vorlage `zuwendungsbestaetigung_versand` und demselben PDF (lokaler SMTP-Testserver), ohne IBAN | `backend/tests/api/test_donations.py` |
| Oberfläche | Zustand einer Zuwendung, Jahresauswahl, PDF-Adressen; Seite mit Hinweis auf fehlenden Bescheid, Dialog Spende erfassen, Sammelbestätigungen, Einstellungen mit Fehlermeldung (axe); Felder unter sys → Organisation; Nummernkreis ZB unter Verein | `frontend/src/api/donations.test.ts`, `e2e/tests/grundausstattung.spec.ts` |

## 4zd. Tests der Version 0.7.2 (Übersicht, V-UI-03, DB-1 bis DB-8)

| Bereich | Testfälle | Datei |
|---|---|---|
| Rechte (DB-7) | Administration ohne fachliche Rechte 403; nur `members.read` → nur Mitgliederkacheln; nur `receivables.read` → nur Forderungen, ohne Verweis auf die Zuordnung; `accounting.read` und `portal.applications` → Ergebnis, Buchhaltung, Anträge | `backend/tests/api/test_dashboard.py` |
| Mitglieder (DB-1) | aktiv ohne Ausgetretene, künftige und Kontakte; Eintritte ab morgen bis + 30 Tage, Austritte ab heute; Verweise mit Filtern; die verlinkte Mitgliederliste liefert dieselben Personen (neuer Filter Austritt ab/bis) | `backend/tests/api/test_dashboard.py` |
| Finanzen (DB-2 bis DB-5) | offene und überfällige Forderung mit Betrag, Zahlungseingang ohne Rechnung, Kassenstand mit letzter Buchung und Verweis auf das Konto, kein Einzugstermin ohne Stapel; Ausgaben und Ergebnis im Geschäftsjahr | `backend/tests/api/test_dashboard.py` |
| Buchhaltung und Anträge (DB-6) | Umsatz ohne Zuordnung mit Verweis auf den Statusfilter, fehlender Beleg, keine offenen Anträge ohne Hervorhebung | `backend/tests/api/test_dashboard.py` |
| Oberfläche | Anzeige von Anzahl, Betrag und Datum; Kacheln auf der Startseite (axe); Klick auf „aktiv“, „davon überfällig“ und „Austritte“ öffnet die Liste mit dem Filter in Adresse und Feldern | `frontend/src/api/dashboard.test.ts`, `e2e/tests/grundausstattung.spec.ts` |

## 4zc. Tests der Version 0.7.1 (Mahnwesen und Stundung, V-B-07, C-1 bis C-8, DD-1 bis DD-8)

| Bereich | Testfälle | Datei |
|---|---|---|
| Regeln (C-1, C-5, C-6, DD-2, DD-3) | Erinnerung 14 Tage nach Fälligkeit; Folgestufe nach Wartezeit und Fristablauf; alle Stufen ausgeschöpft; Stundung sperrt bis einschließlich Stundungsende; Lastschrift ohne Rückbuchung gesperrt, Frist ab Rückbuchung; offener Stapel, Zuordnungsvorschlag und Entwurf sperren | `backend/tests/api/test_dunning.py` |
| Vorschläge (C-3, C-8) | ein Vorschlag je Zahler, Stufe nach der weitesten Rechnung, gestundete Rechnung als „nicht vorgeschlagen“ beim Zahler, Mindestbetrag; Platzhalterprüfung und Textvorschau | `backend/tests/api/test_dunning.py`, `frontend/src/api/dunning.test.ts` |
| Ablauf (DD-4, DD-5) | Entwurf, Vorschau-PDF, Freigabe mit Nummer MA-Jahr-00001, Briefdatum und Frist, PDF archiviert und gleichbleibend, Mahnstufe in den offenen Posten, Schreiben in der Datenbank unveränderlich; Teilzahlung nach dem Entwurf → Freigabe abgelehnt, Verwerfen mit Grund, neuer Vorschlag mit Restbetrag; Vier-Augen-Prinzip | `backend/tests/api/test_dunning.py` |
| Kontoumsätze (C-4) | Bankkonto ohne Kontoauszug → Warnung, Entwurf nur mit Bestätigung, Bestätigung am Schreiben gespeichert | `backend/tests/api/test_dunning.py` |
| Stundung (C-5, DD-1) | ohne `receivables.manage` 403; Datum in der Vergangenheit abgelehnt; neue Stundung ersetzt die bisherige; Mahnung erst nach Stundungsende plus Wartezeit; Aufheben nur mit Grund; Audit | `backend/tests/api/test_dunning.py` |
| Versand (DD-6) | ohne Adresse Druckliste, zweiter Versand ohne „erneut“ abgelehnt, Sammel-PDF, als gedruckt markiert; mit Adresse E-Mail über die Warteschlange, Anhang byte-gleich mit dem archivierten PDF; „alle noch nicht versendeten“ | `backend/tests/api/test_dunning.py` |
| Einstellungen und Gebühr (C-2, C-7, DD-7, DD-8) | Finanzen ohne Abrechnungsrechte 403; Einstellungen nur mit `billing.settings`; unbekannter Platzhalter und Gebühr ohne Erlös abgelehnt; Mindestbetrag; Gebühr erzeugt Rechnungsentwurf über den Erlös; Audit | `backend/tests/api/test_dunning.py` |
| Oberfläche | Menüpunkt Mahnungen, Vorschläge, Entwürfe, Einstellungen mit Hinweis auf unbekannten Platzhalter, Ablehnung durch den Server, Vorschau, Speichern und erneutes Laden; Nummernkreis MA unter sys; axe | `e2e/tests/grundausstattung.spec.ts` |

## 4zb. Tests der Version 0.7.0 (Auswertungen, V-A-02, AA-1 bis AA-8)

| Bereich | Testfälle | Datei |
|---|---|---|
| Mitgliederstatistik | Bestand am Stichtag ohne archivierte Kontakte und Nicht-Mitglieder; Eintritte/Austritte im Zeitraum; künftige und ohne Eintrittsdatum getrennt; Personenart, Beitrag (nur gültige Zuordnungen), Funktion mit Zeitraum und Mehrfachzählung, Altersgruppen; Verlauf je Monat (Austritt am Monatsende noch im Bestand); Vorjahr; 29.02.; Zeitraumgrenzen | `backend/tests/api/test_statistics.py` |
| Beitrags-Soll/Ist | Soll, bezahlt (Teilzahlung), erlassen, offen; Storno und Entwurf nicht im Soll, getrennt gezählt; je Beitrag und Monat; Filter auf einen Beitrag; unbekannter Beitrag 400 | `backend/tests/api/test_statistics.py` |
| Rechte und Audit | Statistik: lesen mit `members.read`, Download nur mit `members.export`, fremde Rolle 403; Soll/Ist: Rolle „Finanzen“ sieht, lädt nicht herunter, „Kassenprüfung“ lädt herunter, Mitgliederverwaltung 403; Audit je Download | `backend/tests/api/test_statistics.py` |
| XLSX | gleiche Zeilen und Werte wie CSV (Statistik, Soll/Ist); Beträge als Zahl, Datum als Datum, Postleitzahl als Text, Formeln nur als Text mit Präfix, kein Formelelement in der Datei; Auswertung der Buchhaltung und Belegliste der Förderprojekte als XLSX | `backend/tests/api/test_statistics.py`, `test_funding.py` |
| PDF-Kopf | Vereinslogo nur, wenn hochgeladen | `backend/tests/api/test_statistics.py` |
| Oberfläche | Seiten Statistik und Beitrags-Soll/Ist mit Vorjahr (axe), Excel- und CSV-Download, Excel in den Auswertungen | `e2e/tests/grundausstattung.spec.ts`, `frontend/src/api/statistics.test.ts` |

## 4za. Tests der Version 0.6.4 (zweiter Faktor je Konto, OE-34, Y-1 bis Y-7)

| Bereich | Testfälle | Datei |
|---|---|---|
| Verlangen | laufende Anmeldung ohne zweiten Faktor endet; Audit mit neuem Wert; nächste Anmeldung verlangt Einrichtung, vorher kein Zugriff; danach Code bei jeder Anmeldung; kein Selbst-Abschalten | `backend/tests/api/test_mfa_enforced.py` |
| Bestehender zweiter Faktor | Sitzungen bleiben; Aufheben stellt Selbst-Abschalten wieder her; Zurücksetzen verlangt Neueinrichtung | `backend/tests/api/test_mfa_enforced.py` |
| Rechte und Kontoarten | Verzeichniskonto; nur mit `system.users.manage` (Leserecht und fachliche Konten 403); Administrationskonten immer vorgeschrieben | `backend/tests/api/test_mfa_enforced.py` |
| Oberfläche | Schalter mit Bestätigung, Hinweis „verlangt durch die Administration“, Spalte in der Benutzerliste (axe), Anmeldung: Passwort ändern → Einrichtung, Mein Konto ohne Abschalten | `e2e/tests/grundausstattung.spec.ts` |

## 4z. Tests der Version 0.6.3 (Abnahme AT-12, Sicherheitsprüfung, TA-X07, X-1 bis X-7)

| Bereich | Testfälle | Datei |
|---|---|---|
| AT-12 Aufnahme | eingereicht, bestätigt, in Prüfung, Rückfrage: kein Kontakt, kein Beitrag; Annahme bei offener Rückfrage abgelehnt; erst die Annahme legt Mitglied und Beitrag an | `backend/tests/api/test_portal_acceptance.py` |
| AT-12 historischer Tarif | Rechnung des laufenden Jahres zum bisherigen Tarif; Genehmigung ab dem nächsten Jahr ändert sie nicht; bisherige Zuordnung endet am 31.12.; nächste Rechnung zum neuen Tarif | `backend/tests/api/test_portal_acceptance.py` |
| AT-12 fremder Zugriff | Nummer eines anderen Mitglieds mit eigener Adresse: keine E-Mail, gleiche Antwort; Link zeigt nur das eigene Mitglied, fremde Kennung im Antrag abgelehnt; verbrauchter, gefälschter, abgelaufener Link gleich abgelehnt; Links zweckgebunden; interne Schnittstellen ohne Anmeldung 401 | `backend/tests/api/test_portal_acceptance.py` |
| Missbrauch (X-1) | keine Cookies, kein CORS für fremde Ursprünge; Steuerzeichen in Antrag, Bemerkung und Antwort abgelehnt, Link bleibt gültig; zu große und kaputte Formulardaten, unbekannte Felder, Nachweis über 10 MB, ausführbare Datei als PDF | `backend/tests/api/test_portal_acceptance.py` |
| Besucheradresse (X-3) | Einstufung öffentlich, intern, unbekannt; nur mit Sys-Recht | `backend/tests/api/test_portal_acceptance.py` |
| Proxy-Grenze (X-2, X-4) | Sicherheits-Header auf `/portal/` und `/app/`, keine Serverversion, öffentliche Schnittstelle ohne Cookies und CORS, interne ohne Anmeldung 401, versteckte Pfade 404, Größengrenzen 413, Anfragegrenze 429 | `scripts/check-security.sh` (CI, e2e-Job) |
| Schwachstellenscan (TA-X07) | ZAP-Basisscan `/portal/` und `/app/` (CI); aktiver ZAP-Scan der öffentlichen Schnittstelle (lokal, einmalig zur Abnahme) | `.github/workflows/ci.yml`, Testreport |

## 4y. Tests der Version 0.6.2 (Beitragsänderung, V-P-03, W-9, W-10, W-13, V-1 bis V-12)

| Bereich | Testfälle | Datei |
|---|---|---|
| Grenze der öffentlichen Endpunkte | vier neue Endpunkte der Beitragsänderung in der festen Liste | `backend/tests/api/test_portal.py` |
| Identifizierung (V-1) | Link nur bei passender Nummer (auch ohne Punkt) und Adresse (Schreibweise egal); falsche Adresse, unbekannte Nummer, ausgetreten, ohne E-Mail, kein Mitglied: dieselbe Antwort ohne E-Mail; verstecktes Feld; ausgeschaltetes Portal 503 | `backend/tests/api/test_change_requests.py` |
| Formular und Termin (V-2, V-4, V-5) | bisheriger Beitrag, angebotene Beiträge, frühester und spätester Termin; Ansehen verbraucht den Link nicht; früher Termin monatlich und bei künftiger Rechnung | `backend/tests/api/test_change_requests.py` |
| Antrag (V-5, V-6) | Termin zu früh oder zu spät, keine Änderung, nicht angebotener Beitrag abgelehnt ohne Verbrauch des Links; Eingang mit Referenz, Benachrichtigung, Sammelpostfach ohne Inhalte; zweiter offener Antrag abgelehnt | `backend/tests/api/test_change_requests.py` |
| Bearbeitung (V-7, V-8) | Genehmigung legt Nachfolger an, bisherige Zuordnung endet am Vortag, E-Mail mit Beitrag und Termin; zu früher Termin abgelehnt; Rückfrage, Antwort, Zurückziehen über Link; Ablehnung mit Mitteilung; als zurückgezogen kennzeichnen; ohne Recht 403 | `backend/tests/api/test_change_requests.py`, `test_policy_coverage.py` |
| Löschliste (V-10) | abgelehnte Beitragsänderung und abgelehnter Aufnahmeantrag erst nach 6 Monaten fällig; Vorschlag und Freigabe durch zwei Personen löschen Antrag und Verlauf, Referenz bleibt; Anonymisierung löscht die Anträge der Person | `backend/tests/api/test_change_requests.py`, `test_privacy.py` |
| Auskunft (V-11) | Anträge aus dem Portal im Auskunfts-PDF | `backend/tests/api/test_change_requests.py` |
| Oberfläche | Link anfordern (falsche Adresse ohne E-Mail), Link aus der E-Mail-Simulation, Antrag in 360 px Breite ohne Cookies; Mitglieder → Beitragsänderungen, Details, Genehmigung, E-Mail; Löschliste zeigt Anträge; axe auf allen Seiten | `e2e/tests/grundausstattung.spec.ts`, `frontend/src/api/privacy.test.ts`, `frontend/src/api/applications.test.ts` |

## 4x. Tests der Version 0.6.1 (Aufnahmeantrag, V-P-02, W-2 bis W-16, U-1 bis U-12)

| Bereich | Testfälle | Datei |
|---|---|---|
| Grenze der öffentlichen Endpunkte | fünf neue Endpunkte des Antrags in der festen Liste; jeder weitere lässt den Test fehlschlagen | `backend/tests/api/test_portal.py` |
| Formular und Angebote (U-4) | nur aktive, im Portal angebotene Beiträge mit heutigem Betrag; Spenden nicht anbietbar; „Nachweis“ nur mit „anbieten“; ausgeschaltetes Portal 503 | `backend/tests/api/test_applications.py` |
| Prüfung je Feld (U-3, U-5, U-6) | Pflichtfelder Person/Organisation, Geburtsdatum, Eintritt außerhalb des Fensters, IBAN-Prüfziffer, zusätzlicher Betrag, unbestätigte Rechtstexte, Nachweis ohne Freigabe, falsche Dateiart; ohne Virenscanner abgelehnt | `backend/tests/api/test_applications.py` |
| Missbrauchsschutz (U-8) | verstecktes Feld und zu schnelles Absenden still verworfen; Grenzwert Bestätigungsmails ohne Antrag; Grenzwert je IP mit 429; Eingabefehler zählen nicht | `backend/tests/api/test_applications.py` |
| Ablauf (U-1, U-9) | Bestätigung erst per Link, zweite Einlösung abgelehnt; unbestätigt intern unsichtbar; Rückfrage, Antwort, Zurückziehen über Link; Annehmen bei offener Rückfrage abgelehnt; Ablehnen mit Mitteilung; als zurückgezogen kennzeichnen ohne E-Mail; Verlauf vollständig | `backend/tests/api/test_applications.py` |
| Annahme (U-7, U-10) | neues Mitglied mit Nummer aus dem Nummernkreis, Beitrag mit zusätzlichem Betrag ab Eintritt, Bankverbindung ohne Mandat; Nummer von Hand Pflicht bei ausgeschalteter Vergabe, vergebene Nummer 409; keine IBAN in E-Mails | `backend/tests/api/test_applications.py` |
| Minderjährige (U-2) | Vertretung Pflicht; Bestätigungsmail an die Vertretung; Nachweis verschlüsselt, Abruf protokolliert | `backend/tests/api/test_applications.py` |
| Rechte (U-10) | Administration, Benutzer ohne Rolle, Beitragsverwaltung und nur `members.read` 403; `portal.applications` in „Mitgliederverwaltung“ | `backend/tests/api/test_applications.py`, `test_policy_coverage.py` |
| Benachrichtigung (U-11) | Benachrichtigung an Berechtigte, Sammelpostfach nur mit Referenz und Link | `backend/tests/api/test_applications.py` |
| Aufräumen (U-1) | unbestätigte Anträge nach 7 Tagen gelöscht, mit Nachweisdatei | `backend/tests/api/test_applications.py` |
| Dubletten | gleiche E-Mail, Name mit Geburtsdatum, Anschrift als Hinweis | `backend/tests/api/test_applications.py` |
| Oberfläche | Pooleintrag „Im Portal anbieten“; Antrag in 360 px Breite ohne waagerechtes Scrollen, Fehler je Feld; Bestätigungslink aus der E-Mail-Simulation (Mailpit), Bestätigung per Klick, keine Cookies; interne Liste und Details (IBAN gekürzt), Prüfung beginnen, Annahme legt Mitglied an; Willkommens-E-Mail ohne IBAN; axe auf allen Seiten | `e2e/tests/grundausstattung.spec.ts`, `frontend/src/api/portal.test.ts`, `frontend/src/api/applications.test.ts` |

## 4w. Tests der Version 0.6.0 (Portal-Grundgerüst, V-P-01 teilweise, V-P-04, W-1, W-7, W-14, T-1 bis T-8)

| Bereich | Testfälle | Datei |
|---|---|---|
| Grenze der öffentlichen Endpunkte | Liste aller Endpunkte unter `/api/public/` abschließend festgelegt; jeder neue lässt den Test fehlschlagen | `backend/tests/api/test_portal.py` |
| Schalter (T-7) | voreingestellt aus; `/info` meldet „nicht verfügbar“, Impressum und Rechtstexte 503; Ausschalten jederzeit | `backend/tests/api/test_portal.py` |
| Voraussetzungen (T-2) | Einschalten ohne Anschrift, Vertretung, Rechtstexte, öffentliche Adresse und E-Mail-Versand abgelehnt mit Liste; danach möglich; öffentliche Angaben ohne interne Kennungen, ohne IBAN und Steuernummer | `backend/tests/api/test_portal.py` |
| Rechte (T-6) | fachliche Rolle 403; nur `system.portal.read` sieht, ändert und lädt nicht hoch; Administration alles | `backend/tests/api/test_portal.py` |
| Rechtstexte (T-3) | gültige, abgelöste, künftige Fassung; frühere Gültigkeit abgelehnt; gültige nicht zurückziehbar, künftige mit Grund; Dateiname bereinigt; kein PDF, leer, unbekannte Art abgelehnt; Virenfund und fehlender Scanner abgelehnt mit Protokoll | `backend/tests/api/test_portal.py` |
| Missbrauchsschutz (T-5) | Formular-Token zu schnell, gültig, abgelaufen, gefälscht, fehlend; verstecktes Feld; 5 Anträge je IP und Stunde; nur HMAC gespeichert | `backend/tests/api/test_portal.py` |
| E-Mail-Bestätigung (T-5) | Token nur als Hash; falscher Zweck, zweite Einlösung, abgelaufen abgelehnt; 3 Mails je Adresse und Tag; Aufräumen nach Fristen | `backend/tests/api/test_portal.py` |
| Einstellungen | Versionskonflikt, Grenzwerte, ungültiges Sammelpostfach, unbekannte Felder; Texte bereinigt; Protokoll ohne Texte | `backend/tests/api/test_portal.py` |
| Oberfläche | Portal ausgeschaltet; sys-Seite mit fehlenden Voraussetzungen; drei Rechtstexte hochladen; Organisation, öffentliche Adresse, E-Mail-Versand; einschalten; öffentliche Startseite und Impressum in 360 px Breite ohne waagerechtes Scrollen, ohne Cookies, ohne externe Anfragen; PDF abrufbar; ausschalten; axe auf allen Seiten | `e2e/tests/grundausstattung.spec.ts`, `frontend/src/api/portal.test.ts` |
| Proxy | Syntaxprüfung der Proxy-Vorlage mit `nginx -t` (lokal; im Betrieb nicht geprüft) | – |

## 4v. Tests der Version 0.5.5 (Löschliste und Auskunft, OE-15, Q-1 bis Q-10)

| Bereich | Testfälle | Datei |
|---|---|---|
| Rechte (Q-8) | ohne `privacy.deletions`/`privacy.disclosure` 403, auch für die Administration; keine Standardrolle enthält ein Datenschutzrecht | `backend/tests/api/test_privacy.py`, `test_policy_coverage.py` |
| Fälligkeit (Q-2) | Austritt 2026 → fällig 01.01.2030; Austritt 2028 noch nicht fällig; aktives Mitglied nie; Kontakt ohne Vorgang mit Grundlage „Angelegt“ | `backend/tests/api/test_privacy.py` |
| Vier-Augen und Ausführung (Q-5, Q-7) | doppelter Vorschlag abgelehnt; Freigabe des eigenen Vorschlags abgelehnt; Freigabe durch zweite Person anonymisiert Felder, Zusatzfelder, Ansprechpartner, Importrohwerte und Bankdaten; Eintrag archiviert; Wiederherstellen abgelehnt; keine Namen im Audit-Protokoll | `backend/tests/api/test_privacy.py` |
| Sperren und Zurückstellen (Q-4, Q-7) | Zahler für ein anderes Mitglied gesperrt; Grund und Datum (nach heute, höchstens 5 Jahre) geprüft; zurückgestellter Fall in eigener Liste; Vorschlag zurückstellen; zurückgestellter Vorschlag nicht freigebbar | `backend/tests/api/test_privacy.py` |
| Bankdaten (Q-3, Q-6) | widerrufenes Mandat → fällig 14 Monate danach mit Grundlage „Mandat beendet“; Ergebnis 1 Bankverbindung, 1 Mandat; gelöschte Verbindung: IBAN anzeigen, Bearbeiten und neues Mandat abgelehnt | `backend/tests/api/test_privacy.py` |
| Auskunft (Q-9) | PDF enthält Name, E-Mail, Ort; keine vollständige IBAN; Audit-Eintrag | `backend/tests/api/test_privacy.py` |
| Oberfläche | Hilfsfunktionen (Umfangstext, Fallbezeichnung, Wiedervorlage); Browser: Rolle mit beiden Rechten für zwei Personen, ehemaliges Mitglied anlegen, Auskunft als PDF, Vorschlag mit Hinweis, eigener Vorschlag nicht freigebbar, Freigabe durch zweite Person, Verlauf, anonymisierte Mitgliedsmaske ohne Wiederherstellen; axe auf Liste und Dialogen | `frontend/src/api/privacy.test.ts`, `e2e/tests/grundausstattung.spec.ts` |

## 4u. Tests der Version 0.5.4 (Förderprojekte, V-D-03, V-D-04, AT-10, P-13, O-1 bis O-10)

| Bereich | Testfälle | Datei |
|---|---|---|
| Förderangaben (O-1, O-2, O-7) | nur Förderprojekte in der Liste, anderes Projekt 404; Fördergeber und Budget Pflicht; förderfähige Arten gespeichert; Versionsprüfung, auch wenn sich nur die förderfähigen Arten ändern; Lesen mit `accounting.read`, kein Ändern und kein Download; ohne Buchhaltungsrecht 403 | `backend/tests/api/test_funding.py` |
| Übersicht (O-3 bis O-5, AT-10) | Teilbeträge aus Kasse und Bank, Projektanteil 80 € einer Kassenbuchung über 120 € (kein Doppelzählen); Einnahmen, Ausgaben, Restmittel, Restbudget; ein Bankumsatz ohne Kontoauszug als „Kontoauszug fehlt“ markiert, nach nachgereichtem Auszug vollständig; Kasse ohne Auszug vollständig; Förderfähigkeit nur bei Ausgaben; Zeitraum eingrenzen, ungültiger Zeitraum abgelehnt | `backend/tests/api/test_funding.py` |
| Nachweispaket (O-6, V-D-04) | ZIP mit Übersicht, Belegliste, Originalen, Kontoauszug, Projektunterlage und Manifest; Prüfsumme jeder Datei stimmt; Original byte-gleich; „UNVOLLSTÄNDIG“ in Manifest und PDF; Projektanteil und Umsatzbetrag in der Belegliste; Audit-Eintrag; PDF und CSV einzeln | `backend/tests/api/test_funding.py` |
| Geschwärzte Kopien (O-8) | Kopie übernimmt Angaben, steht nicht in der Belegliste, nur beim Original; nicht verknüpfbar; keine Kopie einer Kopie; Verweis per Trigger unveränderlich; im Paket nur auf Wunsch, gekennzeichnet | `backend/tests/api/test_funding.py` |
| Projektunterlagen (O-9) | doppelt abgelehnt; nicht im Belegeingang, nicht verwerfbar; Entfernen nur mit Grund | `backend/tests/api/test_funding.py` |
| Oberfläche | Projekt als Förderprojekt kennzeichnen, Pflichtangaben, Förderangaben mit förderfähiger Art, Übersicht mit Projektanteil „von −120,00 €“ und Kassenbuch, ZIP-Download; axe; Hilfsfunktionen für Budgetanteil, Nachweisstand und Exportparameter | `e2e/tests/grundausstattung.spec.ts`, `frontend/src/api/funding.test.ts` |

## 4t. Tests der Version 0.5.3 (Auswertungen, V-A-01, V-A-02 teilweise, V-D-02, V-K-05, AT-09, AT-11, N-1 bis N-8)

| Bereich | Testfälle | Datei |
|---|---|---|
| Rechte (N-3) | Ansehen mit `accounting.read`, Download nur mit `accounting.export`; Rolle „Kassenprüfung“; ohne Buchhaltungsrecht weder Ansicht noch Kontenliste | `backend/tests/api/test_reports.py` |
| Summen (N-1, N-2, AT-11) | Aufteilung 50/40/30 genau einmal gezählt; nicht zugeordneter Rest getrennt; Storno neutral und nur gezählt; Gesamtsaldo; Teilpositionen und Rest einzeln; Filter nach Klassifikation, Buchungs- und Belegstatus; ungültiger Zeitraum abgelehnt | `backend/tests/api/test_reports.py` |
| Jahresübersicht | Monate des Geschäftsjahres, Einnahmen/Ausgaben je Kategorie, nicht zugeordnet, Saldo; PDF und CSV | `backend/tests/api/test_reports.py` |
| Umsatzübersicht (N-4, AT-09) | Tag und Monat einschließlich, Anfangs-/Endsaldo, Kennzeichnung „kein Bank-Original“ in PDF und CSV; Hinweis vor Anfangsdatum; Bankkonto ohne Auszug, Lücken zwischen Auszügen, abweichender und bestätigter Endsaldo | `backend/tests/api/test_reports.py` |
| Kassenbericht (N-5) | Belegnummern, Bestand, Unterschriftszeilen im PDF; Bankkonto abgelehnt | `backend/tests/api/test_reports.py` |
| Kassenprüfung (N-6) | ohne Abschluss abgelehnt; zwei Halbjahresabschlüsse gelten als Jahresabschluss; CSV mit einer Zeile je Teilposition | `backend/tests/api/test_reports.py` |
| CSV (N-7) | Lücken-Berechnung, Kopfzeilen vor der Tabelle, Formelschutz, Beträge unverändert, deutsches Zahlen- und Datumsformat | `backend/tests/unit/test_reports_helpers.py` |
| Oberfläche | Auswertung mit aufgeklappter Kategorie und Teilpositionen, PDF-Download, Umsatzübersicht mit Kennzeichnung, Kassenbericht mit PDF, fehlende Belege, Kassenprüfung; axe auf allen Bereichen; Zeitraum-Hilfsfunktionen | `e2e/tests/grundausstattung.spec.ts`, `frontend/src/api/reports.test.ts` |

## 4s. Tests der Version 0.5.2 (Belege, V-D-01, V-D-02 teilweise, AT-08, M-1 bis M-9)

| Bereich | Testfälle | Datei |
|---|---|---|
| Dateiprüfung (P-9) | PDF, PNG, JPEG, WebP, XML, DOCX, XLSX erkannt; leer, Programmdatei, DOC/XLS, DOCM, Makro in DOCX, ZIP, XML mit DTD, nicht wohlgeformtes XML und über 20 MB abgelehnt | `backend/tests/unit/test_receipt_files.py` |
| E-Rechnung (P-11) | CII und UBL gelesen, ZUGFeRD-PDF mit eingebettetem XML, PDF ohne Anhang und fremdes XML ohne Ergebnis; Vorbelegung nur leerer Felder | `backend/tests/unit/test_receipt_files.py`, `backend/tests/api/test_receipts.py` |
| Rechte | Lesen mit `accounting.read`, kein Upload; ohne Buchhaltungsrecht weder Liste noch Datei | `backend/tests/api/test_receipts.py` |
| Ablage (M-1) | Datei verschlüsselt auf dem Datenträger, Abruf liefert das Original, Vorschau nur für Bilder/PDF mit Sandbox-Header, Office nur als Download; Dublette abgelehnt; veränderte Datei beim Abruf erkannt; Virus (EICAR) abgelehnt und protokolliert | `backend/tests/api/test_receipts.py` |
| Verknüpfung und Status (M-3, M-6) | Belegeingang; Verknüpfen, doppelt abgelehnt, ungültige Teilposition; Belegstatus und Filter; „nicht nötig“ setzen und zurücknehmen; Storno neutral; Lösen nur mit Grund; einmal verknüpft nicht mehr verwerfbar; Upload mit direkter Verknüpfung; festgeschriebene Buchung: Angaben fest, Lösen gesperrt, weitere Belege möglich | `backend/tests/api/test_receipts.py` |
| Ändern und Verwerfen (M-4, M-7) | Angaben ändern mit Aufbewahrungsende, Versionskonflikt; Verwerfen mit Grund entfernt die Datei, Eintrag bleibt; danach erneuter Upload derselben Datei möglich; Datenbank-Trigger gegen Ändern der Datei-Angaben und Löschen | `backend/tests/api/test_receipts.py` |
| Kontoauszug (M-5, P-10) | Verknüpfung aller Umsätze im Zeitraum, nicht als Beleg gezählt; später importierter Umsatz nachträglich verknüpft; Zeitraum geändert; Kassenkonto abgelehnt | `backend/tests/api/test_receipts.py` |
| Periodenabschluss | Lösen und „nicht nötig“ im abgeschlossenen Zeitraum gesperrt | `backend/tests/api/test_receipts.py` |
| Oberfläche | Upload einer Quittung, Angaben ergänzen, mit Umsatz verknüpfen, Belegstatus und Filter in den Buchungen, Beleg im Buchungsdialog; axe auf Belege, Beleg und Buchung; Hilfsfunktionen | `e2e/tests/grundausstattung.spec.ts`, `frontend/src/api/receipts.test.ts` |

## 4r. Tests der Version 0.5.1 (Vorbelegung, Festschreiben, Korrektur, Periodenabschluss; V-K-04, P-4 bis P-7, AT-07)

| Bereich | Testfälle | Datei |
|---|---|---|
| Rechte | Lesen erlaubt kein Festschreiben, keine Vorbelegung, keine Einstellungen; Rolle „Buchhaltung“ ohne Einstellungen und Wiederöffnen | `backend/tests/api/test_ledger.py` |
| Festschreiben (P-5) | Belegnummern je Konto und Jahr in Reihenfolge des Buchungstags; teilweise zugeordnet übersprungen mit Grund; kein Speichern, Storno oder zweites Festschreiben; Datenbank-Trigger gegen Ändern von Buchung und Teilpositionen; Statusfilter; Kürzel vorbelegt, eindeutig, nach dem ersten Beleg fest | `backend/tests/api/test_ledger.py` |
| Vier-Augen-Prinzip (P-6) | eigenes Recht für den Schalter; wer zuletzt gespeichert hat, schreibt nicht fest, eine andere Person schon | `backend/tests/api/test_ledger.py` |
| Korrektur (V-K-04) | Grund Pflicht, Versionskonflikt, neue Buchung mit kopierten Teilpositionen und Verlauf, neue Belegnummer; nur festgeschriebene Buchungen; ersetzte Buchung per Trigger fest | `backend/tests/api/test_ledger.py` |
| Periodenabschluss (P-7) | offene Umsätze verhindern den Abschluss; Bestätigung der Salden; nur vergangene Zeiträume; keine Überschneidung; Sperre für Kassenbuchung, Korrektur, Umbuchung lösen und Kontoauszug-Übernahme; Wiederöffnen nur mit Recht und Begründung; Jahresabschluss erkannt | `backend/tests/api/test_ledger.py`, `backend/tests/api/test_statement_import.py` |
| Vorbelegung (P-4) | Vorgabe je Pooleintrag, Ausgabe-Art abgelehnt; 40 € aus Rechnung, 10 € Überzahlung offen; Lösen entfernt Vorbelegung; von Hand gespeicherte Buchung unberührt; ohne Vorgabe offen, „nachholen“ nach Festlegen; Vorgabe entfernen | `backend/tests/api/test_ledger.py` |
| Oberfläche | Festschreiben per Auswahl, Belegnummer in der Liste, Korrektur mit Verlauf und erneutem Festschreiben, Jahresabschluss eines vergangenen Geschäftsjahres, kein Wiederöffnen ohne Recht; axe auf Buchungen, Korrektur und Periodenabschluss; Geschäftsjahresgrenzen | `e2e/tests/grundausstattung.spec.ts`, `frontend/src/api/accounting.test.ts` |

## 4q. Tests der Version 0.5.0 (Klassifikation und Teilpositionen, V-K-01 bis V-K-03, AT-07, AT-11 teilweise)

| Bereich | Testfälle | Datei |
|---|---|---|
| Rechte | Administration und Finanzen ohne Buchhaltung 403; nur Lesen erlaubt weder Einspielen noch Pflege | `backend/tests/api/test_accounting.py` |
| Vorschlagsliste | 14 Kategorien, „Allgemein“ je Art, Vorgabe-Bereich, nur einmal einspielbar, Audit-Eintrag | `backend/tests/api/test_accounting.py` |
| Aufteilung (AT-07) | 120 € → 50/40/30 vollständig; 50/40/29,99 teilweise mit 0,01 € Rest; Überschreitung abgelehnt; Projekt aus der Verwendung; Versionskonflikt; Statusfilter und Zähler | `backend/tests/api/test_accounting.py` |
| Ungültige Kombinationen (AT-11 teilweise) | Art nicht in Kategorie, Verwendung einer anderen Art, Einnahmeart auf Ausgabe, falsches Vorzeichen; deaktivierte Werte nur in bestehenden Teilpositionen; Namenshistorie; verwendete Werte nicht löschbar; Richtung, Gültigkeit und doppelte Codes | `backend/tests/api/test_accounting.py` |
| Neutrale Umsätze | Storno und Umbuchung erst nach Entfernen der Teilpositionen; stornierte und Storno-Buchungen sowie Umbuchungen neutral und nicht zuordenbar | `backend/tests/api/test_accounting.py` |
| Oberfläche | Rolle zuweisen, Vorschlagsliste, Projekt und Verwendung mit Projekt, Kassenbuchung aufteilen mit Restanzeige; axe auf Klassifikation, Dialogen und Buchungen; Cent-Rechnung ohne Gleitkommazahl | `e2e/tests/grundausstattung.spec.ts`, `frontend/src/api/accounting.test.ts` |

## 5. Geplante Tests späterer Phasen

| Phase | Tests |
|---|---|
| 0.2 (Rest) | AT-01 mit echter Exportstruktur nach OE-05; Test der Sicherheits-Header |
| 0.3 (Rest) | AT-02 an erzeugten Rechnungen, AT-03 (parallele Läufe, Worker-Wiederholung, automatische Erzeugung genau einmal je Zeitraum); PDF/A-3-Prüfung des ZUGFeRD-PDF, falls nach OE-21 gewünscht |
| 0.4 | AT-05 mit Simulationsadapter; Annahme einer pain.008-Datei durch die Bank des Vereins (manuell, mit Freigabe) |
| 0.5 | AT-07 bis AT-11; Eingang von E-Rechnungen (Prüfung, sichere Darstellung, Zuordnung als Beleg) |
| 0.6 | AT-12, Portal-Sicherheitstests |
| 0.9 | AT-05 real (Freigabe), AT-14, AT-15, ZAP, Gerätetests (TA-W04) |
