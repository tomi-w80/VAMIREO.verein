# Anforderungsmatrix – VAMIREO.verein

| Merkmal | Wert |
|---|---|
| Stand | 26.12.2026, Version 0.5.4 |
| Fachliche Grundlage | `docs/PFLICHTENHEFT_VAMIREO.verein.md`, Fassung 0.1 vom 21.12.2026 |
| Technische Grundlage | [VAMIREO.sys – Technische Anforderungen](https://github.com/tomi-w80/VAMIREO.sys/blob/main/TECHNISCHE_ANFORDERUNGEN_VAMIREO.md), Fassung 1.3 vom 11.12.2026 (Blob `e81d45b5`); wird referenziert, nicht kopiert |

## Lesehilfe

- **Stufe:** MUSS / SOLL / KANN laut Quelle.
- **Phase:** geplante Version laut `ENTWICKLUNGSPLAN.md`.
- **Status:**
  - `umgesetzt, getestet` – automatisierter Test in dieser Version ausgeführt und bestanden,
  - `umgesetzt, Simulation geprüft` – nur gegen Testsysteme geprüft (Samba-Test-AD, lokaler SMTP-Testserver),
  - `umgesetzt` – vorhanden, aber nur per Review oder ohne eigenen Test geprüft,
  - `teilweise` – Teile fehlen (genannt),
  - `vorbereitet` – technische Vorarbeit ohne Oberfläche oder Fachfunktion; **nicht** als Funktion nutzbar,
  - `offen` – noch nicht umgesetzt,
  - `nicht zutreffend` – mit Begründung.
- Kein Eintrag gilt als bestanden, ohne dass der Test ausgeführt wurde (TA-T03). Ergebnisse: `TESTREPORT.md`.

## 1. Fachliche Anforderungen (Pflichtenheft)

### 1.1 Grundsätze (§1)

| Kennung | Anforderung (Kurzform) | Stufe | Phase | Umsetzung / Nachweis | Status |
|---|---|---|---|---|---|
| V-G-01 | Sys-Vorgabe lesen, referenzieren, nicht kopieren | MUSS | 0.1 | Fassung 1.3 gelesen; Verweis in `CLAUDE.md`, `README.md`, dieser Matrix | umgesetzt |
| V-G-02 | Eigenes Repository, Verweis auf VAMIREO.sys, Vorlage übernehmen, keine zweite Grundausstattung ohne ADR | MUSS | 0.1 | Repository `tomi-w80/VAMIREO.verein`; Grundausstattung aus recruiting 0.5.6 (ADR 0002) | umgesetzt |
| V-G-03 | Getestete Zwischenstände, keine Platzhalter, kein fingiertes Banking, keine Datenverlustmigration, Doku fortführen, keine Änderung anderer Repositories | MUSS | alle | Navigationstest TA-N06; keine fachlichen Menüpunkte in 0.1; VAMIREO.sys und recruiting nur gelesen | umgesetzt (laufend) |
| V-G-04 | Selbst gehostet; Banking-Abweichungen vorab dokumentieren und freigeben | MUSS | 0.1 / 0.4 | ADR 0001 freigegeben 21.12.2026 (OE-03); Umsetzung ab 0.4 | teilweise |
| V-G-05 | Altsoftware erst nach Übernahme, Saldenabstimmung, Testläufen und Bankabnahme ablösen | MUSS | 0.9 | Entwicklungsplan Phase 0.9 | offen |

### 1.2 Oberfläche, Organisation und Rollen (§2)

| Kennung | Anforderung (Kurzform) | Stufe | Phase | Umsetzung / Nachweis | Status |
|---|---|---|---|---|---|
| V-UI-01 | VAMIREO-Schale mit Reitern verein/sys, Vereinslogo, Benachrichtigungen, Profil, PWA, Hell/Dunkel, eigene Navigationsfarbe | MUSS | 0.1 | Schale aus Vorlage; Farbe dunkles Violett mit Kontrasttest (`contrast.test.ts`); E2E | umgesetzt, getestet (Farbe freigegeben 21.12.2026, OE-02) |
| V-UI-02 | Navigation Übersicht, Mitglieder, Beiträge, Finanzen, Auswertungen, Stammdaten; Sys mit Gruppe „Vereinseinstellungen“ | MUSS | 0.2–0.6 | Übersicht, Mitglieder (0.2) und Sys-Gruppe „Vereinseinstellungen“ zwischen Anbindungen und System (`nav.test.ts`); Beiträge, Finanzen, Auswertungen, Stammdaten erscheinen erst mit ihrer Funktion (V-G-03) | teilweise |
| V-UI-03 | Dashboard mit Kennzahlen und Sprung in gefilterte Listen | SOLL | 0.5 | Übersicht zeigt in 0.1 nur Rollen und Verwaltungslinks | offen |
| V-R-01 | Organisationsstammdaten erweitert (Register, Vertretung, Steuer, Gläubiger-ID, Geschäftsjahr …) | MUSS | 0.1 / 0.3 / 0.4 | 0.1: Register, Vertretungsberechtigte, Steuernummer, USt-IdNr., Freistellung, Gläubiger-ID mit Prüfziffer, Geschäftsjahresbeginn (`test_organization_master_data`, E2E). Brief-/Rechnungskopf und Nummernkreis mit 0.3, Vereinskonto mit 0.4 | teilweise |
| V-R-02 | Granulare Rollen; Admin ohne Fachrechte; keine AD-Rechte; Export, Bank, Storno, Abschluss, Freigaben als eigene Rechte | MUSS | 0.1 / laufend | Rechtesystem und Admin-Trennung getestet (`test_authorization.py`); Mitgliederrechte einzeln (lesen, ändern, archivieren, exportieren, importieren) mit Begründungspflicht (`test_members.py`); weitere Fachrechte je Phase (`ROLLEN_RECHTE.md` §3) | teilweise |
| V-R-03 | Portalidentitäten getrennt; keine erratbaren IDs; objektbezogene Prüfung | MUSS | 0.6 | UUIDs, `visible_or_404` in `app/authz/policy.py`; Portal folgt | teilweise |

### 1.3 Migration von WISO MeinVerein Desktop (§3)

| Kennung | Anforderung (Kurzform) | Stufe | Phase | Umsetzung / Nachweis | Status |
|---|---|---|---|---|---|
| V-I-01 | Importprofil „WISO … Mitgliederstammdaten“ mit exakter Kopfzeile; Rückexport | MUSS | 0.2 | Importassistent und Rückexport aus der Datenbank; `test_at01_fixture_import_roundtrip_and_reimport` und `test_wiso_schreibweise_import_status_and_byte_exact_roundtrip` (byte-gleich), E2E. Kopfzeile und Schreibweise mit einem Originalexport abgeglichen (nur Strukturmerkmale, `MIGRATION.md` §2.1); Bedeutung von ART/AKTIVVON/AKTIVBIS offen (OE-05) | umgesetzt, getestet |
| V-I-02 | Feldzuordnung und Validierung | MUSS | 0.2 | alle 55 Spalten auf Kontakt, Ansprechpartner, Zusatzfelder und Originalwerte abgebildet; Längen, Datumswerte, Austritt vor Eintritt geprüft (`test_row_errors_and_warnings_are_reported`); ART je Import zugeordnet, vorbelegt 1 = natürliche, 0 = juristische Person, alle Mitglied; FAMILIENSTATUS 0–4, AKTIVBIS vor AKTIVVON als Warnung; INDIVIDUELL1–20 nach Vorgabe des Vereins nicht übernommen, Originalwerte im Rückexport (`test_unknown_marital_status_and_reversed_active_dates_are_kept_with_warning`, `test_saved_art_mapping_overrides_default`, `test_app_custom_value_wins_over_source_in_raw_export`) | umgesetzt, getestet |
| V-I-03 | Kodierungen, BOM, CRLF/LF, Mehrzeiligkeit, Datumsprofile, Vorschau, Mapping, zeilenbezogene Fehler, keine stillen Konvertierungen, Probelauf | MUSS | 0.2 | WISO-Schreibweise mit unverdoppelten Anführungszeichen und Windows-1252 (ab 0.2.1, `test_wiso_schreibweise_*`); Kodierungen, BOM, Zeilenenden, Mehrzeiligkeit, Datumsprofile, zeilen-/spaltenbezogene Meldungen, Warnung bei fehlenden/unbekannten Spalten, rein lesender Probelauf mit Vorschau vorher/nachher (`test_wiso_csv.py`, `test_member_import.py`, E2E). **Freies Spaltenmapping fehlt** (festes Profil); Dezimalkomma erst bei Finanzimporten (0.4) | teilweise |
| V-I-04 | Deduplizierung über Quelle + DBINDEX, Modi, atomar, Bericht, keine Dubletten bei Wiederholung | MUSS | 0.2 | Quelle `wiso` + DBINDEX eindeutig; Modi prüfen/überspringen/aktualisieren; Übernahme in einer Transaktion mit Prüfsumme des Probelaufs; CSV-Bericht; Wiederholimport „unverändert“ (`test_modes_for_existing_records`, `test_apply_refuses_when_data_changed_since_dry_run`, `test_number_match_requires_confirmation_and_hints_never_merge`, E2E) | umgesetzt, getestet |
| V-I-05 | Weitere CSV-Profile; Originalexporte anfordern | MUSS | 0.2–0.7 | Profil „Mitgliederliste (CSV)“ mit Probelauf, Zuordnung Kategorie → Funktion, Tarif und Spende, IBAN verschlüsselt, Wiederholimport ohne Dubletten, Rechteprüfung der Nebenwirkungen (`test_member_list_import.py`, `test_member_list_csv.py`, E2E mit axe, 0.3.7); Anforderungsliste in `MIGRATION.md`, Exporte E-04–E-07 noch angefordert | teilweise |
| V-I-06 | Stichtagsmigration, Abstimmung, Formelschutz im Export, Rohdatenexport | MUSS | 0.2 / 0.9 | Formelschutz im CSV- und WISO-Export, Rohdatenexport nur mit Importrecht (`test_raw_wiso_export_needs_import_right`, `test_list_csv_export_guards_formulas_and_is_audited`); Stichtagsverfahren und Abstimmung folgen (0.9) | teilweise |

### 1.4 Mitgliederverwaltung (§4)

| Kennung | Anforderung (Kurzform) | Stufe | Phase | Umsetzung / Nachweis | Status |
|---|---|---|---|---|---|
| V-M-01 | Mitgliederliste mit Suche, Filtern, Export | MUSS | 0.2 | Suche, Sortierung, Spaltenauswahl, Filter Status, fehlende Daten, Geburtstagsmonat, Eintrittsdatum; Massenauswahl; CSV- und WISO-Export mit Recht (`test_list_search_filter_sort_and_paging`, E2E). **Fehlen:** Filter Gruppen, Beitragsart, Zahlweise (mit 0.3/V-M-04), PDF-Export | teilweise |
| V-M-02 | Mitgliedsmaske mit acht Reitern | MUSS | 0.2–0.5 | Reiter Stammdaten, Mitgliedschaft, Ansprechpartner, Zusatzfelder, Historie (0.2), Beiträge & Spenden (0.3.0), Funktionen und Bankverbindung mit verschlüsselter IBAN (0.3.7) umgesetzt (`test_create_read_update_with_contact_persons_and_custom_fields`, `test_contributions.py`, `test_member_details.py`, E2E mit axe); Gruppen, SEPA-Mandate, Finanzen, Dokumente folgen ab 0.4 | teilweise |
| V-M-03 | Eindeutige Mitgliedsnummer, Nummernkreis, keine Wiederverwendung, Archivierung | MUSS | 0.2 | eindeutige Nummer, Nummernhistorie ohne Wiederverwendung, einstellbarer Nummernkreis, Mitglied/Kontakt, Archivieren statt Löschen (`test_member_numbers_are_unique_and_never_reused`, `test_automatic_number_range`, `test_numbers_keep_wiso_syntax_and_continue_above_highest`, `tests/unit/test_number_range.py`, `test_archive_and_restore_with_history`). Nummern in WISO-Schreibweise mit Tausenderpunkt nach Entscheidung OE-08; Anonymisierung nach dem Löschkonzept über die Löschliste mit Vier-Augen-Freigabe, Nummer bleibt (0.5.5, `test_privacy.py`, E2E) | umgesetzt, getestet |
| V-M-04 | Gruppen, Familien, Funktionen, Minderjährige | SOLL | 0.2 / 0.7 | Funktionen als Stammdaten, mehrere je Mitglied mit von/bis, Verlauf, Filter „Funktion (heute)“ (`test_member_details.py`, E2E, 0.3.7); Gruppen, Familien, Minderjährige offen | teilweise |
| V-M-05 | Serienbriefe, Rundmails, Listen | SOLL | 0.7 | Maildienst `queue_mail` vorhanden (TA-M04) | offen |

### 1.5 Beiträge, Abrechnung und Rechnungen (§5)

| Kennung | Anforderung (Kurzform) | Stufe | Phase | Umsetzung / Nachweis | Status |
|---|---|---|---|---|---|
| V-B-01 | Beitragstarife mit Versionen | MUSS | 0.3 | Nach Festlegung des Vereins als frei erweiterbarer Pool (Beitrag/Spende) mit Betrag ab Datum, keine rückwirkenden Versionen, Betrag am Rechnungsdatum (`test_pool_is_freely_extensible_and_names_unique`, `test_rates_change_only_from_a_date_and_never_retroactively`, `test_next_invoice_uses_rate_valid_on_invoice_date`, `tests/unit/test_contributions_domain.py`, E2E mit axe). Ab 0.3.2 je Eintrag Abrechnung individuell oder nach Geschäftsjahr mit wählbarer anteiliger Berechnung (B-4: `test_share_rules`, `test_fiscal_year_entry_is_prorated`, `test_proration_requires_fiscal_year_basis`, E2E) | umgesetzt, getestet |
| V-B-02 | Tarifzuordnung mit Gültigkeit, keine Überlappung | MUSS | 0.3 | Zuordnung je Kontakt mit zzgl. Betrag, Intervall, gültig von/bis, nächster Rechnung, Zahler, Zahlungsart, Textbaustein; „Ändern ab“ mit Vorgänger; keine Überschneidung desselben Eintrags (Dienst und Exclusion-Constraint), Ausschlussgruppe nur mit Begründung (`test_same_entry_must_not_overlap_and_group_needs_reason`, `test_database_rejects_overlapping_assignments_even_without_service`, `test_change_from_date_keeps_previous_state`, `test_end_assignment_stops_further_invoices`, `test_payer_and_correction`, E2E); unterjähriger Beginn nach Geschäftsjahr anteilig bis Rasterende, Austritt ohne Erstattung (B-5) (`test_fiscal_year_free_last_months_and_other_start`, `test_due_periods_in_fiscal_year_mode`); „Ändern ab“ ohne doppelt abgerechnete Zeiträume (`test_change_from_date_does_not_bill_period_twice`, `test_correcting_predecessor_must_not_reach_into_successor`) | umgesetzt, getestet |
| V-B-03 | Textbausteine mit sicheren Platzhaltern, Snapshot | MUSS | 0.3 | Feste Platzhalterliste ohne Template-Engine, unbekannte Platzhalter verhindern das Speichern, Vorschau mit erfundenen Werten (`test_text_templates_only_allow_known_placeholders`, `test_text_template_preview_uses_invented_sample_values`, `test_placeholders_check_and_render`, E2E). Snapshot der Texte mit eingesetzten Platzhaltern bei der Festschreibung (`test_finalize_assigns_number_snapshot_and_reference`, `test_template_placeholders_are_rendered_into_snapshot`) | umgesetzt, getestet |
| V-B-04 | Abrechnungslauf manuell/geplant, Vorschau, Freigabe, Eindeutigkeit | MUSS | 0.3 | Nach Festlegung B-12 täglicher Lauf und „Fällige jetzt erzeugen“, Vorschau der fälligen Rechnungen und Fälle zur Prüfung, Entwurf mit Freigabe (einzeln/gesammelt), Eindeutigkeit je Zuordnung und Zeitraum durch Zeilensperre und partiellen Unique-Index (`tests/api/test_billing.py`: `test_generate_creates_drafts_for_due_periods_and_advances`, `test_parallel_runs_create_each_period_once`, `test_unique_index_blocks_second_active_invoice`, `test_cases_without_rule_are_reported_not_billed`, `test_free_periods_create_no_invoice`, `test_approve_revoke_and_bulk`, `test_prepare_and_approve_can_be_split`, `test_daily_task_and_notification`; E2E). Vier-Augen-Prinzip nach B-11 einschaltbar mit eigenem Recht `billing.settings`, Sperre für vorbereitende Personen bei Einzel- und Sammelfreigabe (`test_four_eyes_settings_need_own_right`, `test_four_eyes_blocks_whoever_prepared`, `test_four_eyes_automatic_drafts_and_recalculation`; E2E). Abrechnungsbeginn nach B-15: Zeiträume vor dem Stichtag ohne Rechnung übersprungen (`test_due_periods_before_billing_start`, `test_billing_start_skips_old_periods_without_invoice`, `test_billing_start_does_not_count_towards_backlog`, `test_billing_start_with_fiscal_year_skips_whole_started_year`, `test_billing_start_settings_validated_and_audited`). Festschreibung folgt mit 0.3.3; getrennte Freigabe des Bankauftrags mit 0.4 | teilweise (Entwurf und Freigabe umgesetzt, getestet) |
| V-B-05 | Rechnungen, PDF, XRechnung, ZUGFeRD | MUSS | 0.3 | Beitragsrechnung und Storno als PDF auf dem Briefpapier des Vereins mit GiroCode, aus der Momentaufnahme erzeugt und unveränderlich archiviert (0.3.3; `test_invoice_pdf_from_snapshot_with_girocode`, `test_girocode_contents`, `test_cancellation_pdf`, `test_letterhead_used_for_pdf_and_kept_per_invoice`, `test_archived_pdf_is_immutable`, E2E). Versand des PDF per E-Mail als Anhang bzw. als Sammel-PDF der Druckliste (0.3.4; `test_email_with_pdf_attachment`, `test_print_list_pdf_mark_printed_and_withdraw`, E2E). Rechnungen über selbst hinterlegte Erlöse mit Steuerausweis je Satz, Befreiungshinweisen, Leistungsdatum und Steuernummer, PDF und Storno-PDF (0.3.5; `test_revenue_invoices.py`, `test_revenue_domain.py`, `revenues.test.ts`, E2E). Standardformat E-Rechnung des Vereins (voreingestellt ZUGFeRD) für Kontakte mit „Vorgabe des Vereins“, neue Kontakte vorausgewählt (0.3.9, OE-22; `test_club_default_format_applies_to_contacts_with_club_default`, `test_club_default_format_setting_via_api`, E2E). E-Rechnung als XRechnung (CII) und ZUGFeRD EN 16931 für Rechnungen über Erlöse, Vorgabe je Kontakt, beim Festschreiben mit dem KoSIT-Prüfwerkzeug geprüft, XML und Prüfbericht unveränderlich archiviert, Versand mit XML bzw. im PDF, Gutschrift zum Storno; Beitragsrechnungen nie (0.3.8; `test_einvoice.py`, `test_einvoice_domain.py`, E2E). Fehlen: bescheinigtes PDF/A-3 (OE-21), Eingang von E-Rechnungen (Phase 0.5) | teilweise |
| V-B-06 | Rechnungsstatus, offene Posten, Storno, Versand ohne Mehrfachsendung | MUSS | 0.3 / 0.4 | Status Entwurf, freigegeben, festgeschrieben, storniert, verworfen; Festschreibung mit lückenloser Nummer und Storno mit eigener Nummer, unveränderlich per Trigger (0.3.3; `test_invoice_finalize.py`). Versand ohne Mehrfachsendung (0.3.4, B-13): höchstens ein Erstversand je Dokument (eindeutiger Index), „Erneut versenden“ nur bewusst, idempotente Vorbereitung über die Outbox mit Schlüssel je Versand, Versandstand je Rechnung, Druckliste, Storno-Versand, Versandhistorie per Trigger geschützt (`test_invoice_delivery.py`, E2E). Offene Posten ab 0.4.0: Zahlungsstatus offen/teilweise/ausgeglichen/überfällig, Altersstruktur, Zuordnung von Zahlungseingängen und Ausgleich ohne Umsatz mit Begründung, Storno-Sperre bei Zahlungen (K-5), Zuordnungen und Ausgleiche per Trigger nur zurücknehmbar (`test_finance.py`, E2E Seite Offene Posten) | umgesetzt, getestet |
| V-B-07 | Erinnerungen und Mahnungen | SOLL | 0.7 | – | offen |

### 1.6 Bankkonten, FinTS, TAN, SEPA (§6)

| Kennung | Anforderung (Kurzform) | Stufe | Phase | Umsetzung / Nachweis | Status |
|---|---|---|---|---|---|
| V-F-01 | Mehrere Vereinskonten, getrennte Bankzugänge, Kasse | MUSS | 0.4 | Mehrere Bankkonten (IBAN geprüft, eindeutig) und Kassen mit Anfangssaldo und Kontostand, Kassenbuch mit unveränderlichen Buchungen und Storno-Gegenbuchung (K-1, K-2; Trigger), eigene Rechte `finance.*` und Rolle „Finanzen“ (0.4.0; `test_finance.py`, E2E). Getrennte Bankzugänge je Person folgen mit dem Bankabruf (0.4.4) | teilweise |
| V-F-02 | FinTS für Harzer Volksbank und Harzsparkasse | MUSS | 0.4 | 0.4.4: Adapter-Schnittstelle `BankingAdapter` (ADR 0001) vorbereitet; kein FinTS-Adapter enthalten, erscheint nirgends als verfügbar; Bankdaten zu bestätigen (OE-04), Echttest nur mit Freigabe | offen |
| V-F-03 | Architektur-Spike, Lizenzprüfung, ADR | MUSS | 0.1 | ADR 0001 (Vergleich hbci4java, Hibiscus Server, python-fints; Lizenzen geprüft), freigegeben 21.12.2026 (OE-03) | umgesetzt |
| V-F-04 | Bankabruf als Zustandsmaschine, keine TAN-Speicherung | MUSS | 0.4 | 0.4.4: `app/services/banking.py`, `app/api/internal/banking.py`, Finanzen → Bankzugänge; Zustände, Freigabe mit Ablauf, ein offener Vorgang, Sperre nach 3 falschen PINs, Wiederanlauf ohne automatische Wiederholung; PIN und TAN nie gespeichert oder protokolliert (K-31 bis K-37); `tests/unit/test_banking_simulation.py`, `tests/api/test_banking.py`, e2e | teilweise (nur mit Simulationsadapter; FinTS fehlt, V-F-02) |
| V-F-05 | Dateiimport CAMT/MT940/CSV | MUSS | 0.4 | 0.4.1: CAMT.053/052/054 (auch ZIP, `defusedxml`), MT940, CSV mit Spaltenzuordnung und Profil je Konto; Virenprüfung, Original mit SHA-256, Probelauf, Dubletten über Bankreferenz bzw. Fingerabdruck, Vormerkungen getrennt, Kontoprüfung, Saldenprüfung (K-9 bis K-14); `test_bank_statements.py`, `test_statement_import.py`, E2E – nur mit erfundenen Dateien, keine echten Bankdateien getestet | umgesetzt, getestet |
| V-F-06 | SEPA-Basislastschrift, pain.008 | MUSS | 0.4 | 0.4.2: SEPA-Mandate je Bankverbindung (Referenz eindeutig, Gläubiger-ID, Art, Unterschrift, Nachweis, Status und Gültigkeit 36 Monate, Änderungsmeldung bei Kontowechsel, Widerruf, letzte Nutzung); Zahlungsart Lastschrift mit Prüfung des Mandats beim Festschreiben und Rechnung als Vorabinformation (F-3); Stapel aus versendeten, fälligen Rechnungen mit Prüfung von Mandat, Frist und Bankarbeitstag, Vorschau, Freigabe (Vier-Augen einschaltbar), Datei pain.008.001.08 mit Schemaprüfung, Nachrichten-ID und SHA-256 unveränderlich gespeichert, kein erneuter Export; Sammel- und Einzelgutschrift aus dem Kontoauszug, Rücklastschrift öffnet die Forderung (K-15 bis K-22; `test_direct_debits.py`, `directDebits.test.ts`, E2E). Fehlen: Einreichung per FinTS (SOLL, nach Bankanbindung 0.4.4 und Freigabe), Bankstatus „bestätigt/abgelehnt“ ohne Bankanbindung nicht abrufbar, Kategorisierung der Bankgebühr (Phase 0.5); Annahme der Datei durch eine echte Bank nicht getestet | teilweise |
| V-F-07 | Zahlungsausgleichsvorschläge | SOLL | 0.4.3 | `app/domain/payment_matching.py`, `app/services/payment_matching.py`, `app/services/transfers.py`, Finanzen → Zuordnung; `tests/unit/test_payment_matching.py`, `tests/api/test_payment_matching.py`, e2e | teilweise (Vorschläge aus Rechnungs-, Mitglieds-, Debitorennummer, IBAN, Mandatsreferenz und Betrag, nie automatisch; Umbuchungen nicht als Ertrag/Aufwand; keine konfigurierbaren Regeln für automatische Zuordnung, nach F-7 bewusst nicht) |
| V-F-08 | Bankabnahme: Simulation in CI, danach freigegebene Echttests | MUSS | 0.4 / 0.9 | 0.4.4: Simulationsadapter (`VEREIN_BANKING_SIMULATION`, in CI eingeschaltet, überall als „Simulation“ gekennzeichnet) mit API- und Browser-Tests | teilweise (Simulation in CI; Echttests offen, nur nach Freigabe) |

### 1.7 Buchungen und Klassifikation (§7)

| Kennung | Anforderung (Kurzform) | Stufe | Phase | Umsetzung / Nachweis | Status |
|---|---|---|---|---|---|
| V-K-01 | Einnahmen/Ausgaben, Decimal, Bankumsatz unverändert | MUSS | 0.4 / 0.5 | 0.4.0: Umsätze unveränderlich (Trigger), `numeric`; 0.5.0: fachliche Zuordnung getrennt (`bookings`, `booking_splits`), eigener Buchungstext, Audit; Belegnummer folgt mit 0.5.1 | teilweise |
| V-K-02 | Dreistufige Klassifikation | MUSS | 0.5 | 0.5.0: `app/services/accounting.py`, Finanzen → Klassifikation; Kategorie → Art → Verwendung, Projekte, Richtung, Gültigkeit, Deaktivieren statt Löschen, Namenshistorie, kaskadierende Auswahl, serverseitige Prüfung; Vorschlagsliste (P-1); `backend/tests/api/test_accounting.py` | umgesetzt, getestet |
| V-K-03 | Aufteilung mit centgenauer Summenkontrolle | MUSS | 0.5 | 0.5.0: Teilpositionen mit Vorzeichen des Umsatzes, Restanzeige, Status teilweise/vollständig, Überschreitung abgelehnt; Detailansicht mit Umsatz und Teilpositionen; Belegbezug folgt mit 0.5.2, Auswertung auf Teilpositionen mit 0.5.3 | teilweise |
| V-K-04 | Status, Festschreibung, Periodenabschluss | MUSS | 0.5 | 0.5.0: Status offen/teilweise/vollständig; 0.5.1: `app/services/ledger.py`, `app/services/periods.py`: Festschreiben mit Belegnummer je Konto und Geschäftsjahr, Unveränderlichkeit per Trigger, Korrektur als neue Buchung mit Grund und Verlauf, Periodenabschluss mit Salden und Sperre, Wiederöffnen mit Recht und Begründung, Vier-Augen-Prinzip einschaltbar; Vorbelegung aus Rechnungen (P-4) | umgesetzt, getestet |
| V-K-05 | Vereinssphären, Kasse | SOLL | 0.5 / 0.7 | 0.5.0: steuerlicher Bereich optional je Art und Teilposition (P-8); Kasse seit 0.4.0; 0.5.3: Kassenbericht als PDF mit Belegnummern, Bestand und Unterschriftszeilen (P-14), Auswertung nach steuerlichem Bereich | umgesetzt, getestet |
| V-K-06 | Wiederverwendbare Aufteilungsregeln | KANN | nach 1.0 | – | offen |

### 1.8 Dokumente, Kontoauszüge, Fördermittel (§8)

| Kennung | Anforderung (Kurzform) | Stufe | Phase | Umsetzung / Nachweis | Status |
|---|---|---|---|---|---|
| V-D-01 | Mehrere Dokumente je Buchung, sichere Uploads | MUSS | 0.5 | 0.5.2: Belege mit Virenprüfung, Inhaltsprüfung (Positivliste, keine Makros), verschlüsselter Ablage; mehrere Belege je Umsatz und Teilposition, ein Beleg an mehreren Umsätzen; Belegeingang; E-Rechnung gelesen (`app/services/receipts.py`, `app/domain/receipt_files.py`, Seite Finanzen → Belege) | umgesetzt, getestet |
| V-D-02 | Kontoauszüge, interne Umsatzübersicht | MUSS | 0.5 | 0.5.2: Kontoauszug als PDF mit Konto, Nummer und Zeitraum, verknüpft mit allen Umsätzen des Zeitraums; 0.5.3: interne Umsatzübersicht je Konto (Tag, Monat, Zeitraum; PDF, CSV) mit Kennzeichnung „kein Bank-Original“, Hinweisen auf Datenlücken und Abgleich mit Kontoauszug-Salden | umgesetzt, getestet |
| V-D-03 | Förderprojekte | MUSS | 0.5 | 0.5.4: Förderangaben (Fördergeber, Aktenzeichen, Budget, Eigenanteil, Stichtag, Aufbewahren bis), förderfähige Kosten-/Erlösarten und Verwendungen als Prüfhilfe, Übersicht der Teilpositionen mit Einnahmen, Ausgaben, Restmitteln, Restbudget und fehlenden Nachweisen (`app/services/funding.py`, Seite Finanzen → Förderprojekte) | umgesetzt, getestet |
| V-D-04 | Nachweispaket | MUSS | 0.5 | 0.5.4: ZIP mit PDF-Übersicht, Belegliste (CSV), Originalen der Belege und Kontoauszüge, Projektunterlagen und Manifest mit SHA-256; unvollständige Pakete gekennzeichnet; geschwärzte Kopien nur als gekennzeichnete Kopien und nur auf Wunsch (P-13) | umgesetzt, getestet |

### 1.9 Auswertungen (§9)

| Kennung | Anforderung (Kurzform) | Stufe | Phase | Umsetzung / Nachweis | Status |
|---|---|---|---|---|---|
| V-A-01 | Frei filterbare Auswertung bis Teilbuchung | MUSS | 0.5 | 0.5.3: Finanzen → Auswertungen mit Filtern nach Zeitraum, Konto, Richtung, Klassifikation, Projekt, Bereich, Buchungs- und Belegstatus, aufklappbar bis zur Teilposition mit Belegen; PDF und CSV | umgesetzt, getestet |
| V-A-02 | Jahresübersicht, Mitgliederstatistik, Exporte | MUSS | 0.5 | 0.5.3: Jahresübersicht nach Monat und Kategorie, fehlende Belege, Export für die Kassenprüfung (CSV, PDF; P-12) | teilweise (Mitgliederstatistik, Beitrags-Soll/Ist, Fördermittelübersicht und XLSX offen) |
| V-A-03 | Budgets, Steuerberatungsexport | SOLL | 0.7 | – | offen |

### 1.10 Mitgliederportal (§10)

| Kennung | Anforderung (Kurzform) | Stufe | Phase | Umsetzung / Nachweis | Status |
|---|---|---|---|---|---|
| V-P-01 | Eigener öffentlicher Portalbereich, abschaltbar | MUSS | 0.6 | Kein öffentlicher Bereich in 0.1 (nginx leitet `/` auf `/app/`). Ab 0.6.0: `/portal/` auf der bestehenden Adresse mit eigener Schnittstelle (`/api/public/v1/portal`, Liste der öffentlichen Endpunkte im Test festgelegt), eigener Proxy-Grenze, Schalter (voreingestellt aus), Impressum aus sys → Organisation, Rechtstexte in Fassungen, mobil und barrierearm (axe, 360 px); `backend/tests/api/test_portal.py`, E2E. Anträge folgen (0.6.1, 0.6.2). **Abweichung vom Verein freigegeben (OE-07, W-1):** keine eigene Subdomain, interne Anwendung einschließlich Administration aus dem Internet erreichbar | teilweise |
| V-P-02 | Mitgliedsantrag | MUSS | 0.6 | Ab 0.6.1: Aufnahmeantrag im Portal mit Pflichtfeldern (W-2), Beiträgen aus dem Pool mit Kennzeichen „Im Portal anbieten“ und zusätzlichem Betrag (W-3), Nachweis-Upload mit Virenprüfung (W-4), IBAN verschlüsselt ohne Mandat (W-5), gesetzlicher Vertretung (W-6), Kenntnisnahme der gültigen Fassungen (W-7), Bestätigung per E-Mail-Link; Bearbeitung unter Mitglieder → Aufnahmeanträge mit Rückfrage, Annahme (Mitglied, Nummer, Beitrag, Bankverbindung) und Ablehnung (`backend/app/services/applications.py`, `test_applications.py`, E2E). Ab 0.6.2 abgelehnte und zurückgezogene Anträge nach 6 Monaten in der Löschliste (W-13). Offen: Abnahme und Sicherheitsprüfung (0.6.3), Veröffentlichung erst nach Freigabe | teilweise |
| V-P-03 | Antrag auf Beitragsänderung | MUSS | 0.6 | Ab 0.6.2: Mitgliedsnummer und hinterlegte E-Mail-Adresse, Einmallink (30 Minuten) nur an diese Adresse, Antwort immer gleich (W-9); anderer Beitrag oder zusätzlicher Betrag frühestens zum nächsten Abrechnungszeitraum (W-10); Bearbeitung unter Mitglieder → Beitragsänderungen mit Rückfrage, Genehmigung als „Ändern ab“ und Ablehnung (`backend/app/services/contribution_changes.py`, `test_change_requests.py`, E2E). Offen: Abnahme und Sicherheitsprüfung (0.6.3), Veröffentlichung erst nach Freigabe | teilweise |
| V-P-04 | Portal-Detaildefinition mit Freigabemeilenstein | MUSS | 0.6 | `KONZEPT_PHASE_0.6.md`, `ENTSCHEIDUNGSVORLAGE_0.6.md` (W-1 bis W-16 entschieden 27.12.2026); Detaildefinition am 27.12.2026 freigegeben (Freigabemeilenstein erreicht) | umgesetzt |
| V-P-05 | Self-Service | KANN | nach 1.0 | – | offen |

### 1.11 Weitere Funktionen (§11)

| Kennung | Anforderung (Kurzform) | Stufe | Phase | Umsetzung / Nachweis | Status |
|---|---|---|---|---|---|
| V-S-01 | Spendenverwaltung, Zuwendungsbestätigungen | SOLL | 0.7 | – | offen |
| V-S-02 | Allgemeine Ausgangsrechnungen | SOLL | 0.7 | – | offen |
| V-S-03 | Kalender, Protokolle, Inventar u. a. | KANN | nach 1.0 | – | offen |

### 1.12 Datenschutz, Sicherheit und Betrieb (§13)

| Kennung | Anforderung (Kurzform) | Stufe | Phase | Umsetzung / Nachweis | Status |
|---|---|---|---|---|---|
| V-X-01 | Alle Sys-Vorgaben; Daten rollenbezogen; keine PIN/TAN in Logs | MUSS | alle | siehe Abschnitt 2 | teilweise |
| V-X-02 | Verschlüsselte Backups, getestete Wiederherstellung | MUSS | 0.2 / 0.9 | `scripts/backup.sh` / `restore.sh`: Datenbank und Dokumente, GnuPG AES-256, Schlüssel getrennt; Wiederherstellung im CI-Stack geprüft. Restore nach Bankimport und Beitragslauf (AT-14) folgt mit diesen Funktionen | teilweise |
| V-X-03 | Append-only fachliche Historie | MUSS | ab 0.2 | Audit-Protokoll mit Hash-Kette; fachliche Historie der Mitgliedschaft (`member_status_history`, `test_archive_and_restore_with_history`); weitere Bereiche je Phase | teilweise |
| V-X-04 | Nur fiktive Testdaten | MUSS | alle | Fixture `backend/tests/fixtures/wiso/mitglieder_fiktiv.csv`, Regel in `CLAUDE.md` | umgesetzt |

## 2. Technische Anforderungen (VAMIREO.sys, Fassung 1.3)

Alle 156 Kennungen der Systemvorgabe. Die Spalte „Anforderung“ ist eine Kurzfassung; maßgeblich ist der Text in VAMIREO.sys.

| Kennung | Anforderung (Kurzfassung) | Stufe | Umsetzung | Test / Nachweis | Status |
|---|---|---|---|---|---|
| TA-G01 | Selbst gehostet: Betrieb auf einem eigenen Linux-Server mit Docker Compose, ohne Pflichtverbindung zu Cloud-Diensten. | MUSS | compose.yaml, deploy/ | Compose-Stack in der CI gebaut und gestartet (CI-Lauf 50767571122) | umgesetzt, getestet |
| TA-G02 | Keine externen Laufzeitabhängigkeiten: keine CDNs, Webfonts, Analyse-, CAPTCHA- oder KI-Dienste. | MUSS | nginx-CSP `default-src 'self'`, Systemschrift, keine CDN-Verweise | Review (CSP, keine externen Adressen im Build) | umgesetzt |
| TA-G03 | Eigenständig: Jede Anwendung wird in einem eigenen Repository entwickelt, eigenständig versioniert und betrieben und … | MUSS | eigenes Repository, VERSION, eigenes Compose-Projekt | Review | umgesetzt |
| TA-G04 | Parallelbetrieb: Mehrere VAMIREO-Anwendungen laufen auf demselben Server, ohne sich zu stören: eigener Compose-Projektname, … | MUSS | Projektname-Präfix, kein fester Containername, Port 8490 | scripts/check-parallel.sh (CI-Lauf 50767571122) | umgesetzt, getestet |
| TA-G05 | Sprache: Oberfläche, Fehlermeldungen und Dokumentation auf Deutsch. | MUSS | Oberfläche/Doku Deutsch, Code Englisch | Review | umgesetzt |
| TA-G06 | Zeit: Zeitpunkte in UTC speichern; fachlich in Europe/Berlin rechnen und anzeigen. | MUSS | app/core/time.py | tests/unit/test_core.py::test_berlin_time_dst | umgesetzt, getestet |
| TA-G07 | Datenschutz durch Technik: Datensparsamkeit, Rechteprüfung auf dem Server, keine personenbezogenen Daten in technischen Logs, … | MUSS | Rechteprüfung serverseitig, JSON-Logs ohne Personendaten; Datenschutzkonzept Entwurf | test_policy_coverage; DATENSCHUTZ.md (Entwurf) | teilweise |
| TA-G08 | Barrierefreiheit: WCAG 2.2 Stufe AA für alle Seiten, im hellen und dunklen Modus. | MUSS | axe-Prüfung der vorhandenen Seiten hell/dunkel | E2E mit axe (5 Seiten); manuelle Prüfung ausstehend | teilweise |
| TA-G09 | Keine Platzhalter als fertig: Nicht umgesetzte Funktionen sind in der Oberfläche nicht sichtbar. | MUSS | keine Menüpunkte/Rechte für nicht umgesetzte Fachfunktionen | nav.test.ts (TA-N06), Review | umgesetzt, getestet |
| TA-G10 | Keine Geheimnisse im Repository, in Logs oder API-Antworten. | MUSS | Secrets aus .env/Docker-Secrets; API gibt keine Geheimnisse aus | test_no_secrets_in_me_response, test_ldap_config_never_returns_secret, test_smtp_admin_never_returns_password | umgesetzt, getestet |
| TA-G11 | Lizenz: GNU General Public License Version 3 (GPL-3.0-or-later) für alle Anwendungen; Lizenztext in LICENSE, Hinweis in … | MUSS | Lizenz GPL-3.0-or-later; Lizenzprüfung Banking-Bibliotheken in ADR 0001 | Abhängigkeitslizenzen: Bericht ausstehend | teilweise |
| TA-B01 | Die Datenbank hat keinen veröffentlichten Port. | MUSS | compose.yaml: nur `proxy` mit Port | Review; Compose-Lauf ausstehend | umgesetzt |
| TA-B02 | Dateien liegen in einem Volume außerhalb des Webverzeichnisses; Abruf nur über die API mit Rechteprüfung. | MUSS | Logo im Daten-Volume, Abruf über API | test_custom_logo | umgesetzt |
| TA-B03 | Konfiguration über eine .env-Datei mit Vorlage .env.example. | MUSS | .env.example, scripts/generate-secrets.sh | Review | umgesetzt |
| TA-B04 | Gesundheitsprüfungen (/api/health) für alle Container; Start in der richtigen Reihenfolge. | MUSS | /api/health/live und /ready, Compose-Healthchecks | test_health_live; Compose-Lauf ausstehend | teilweise |
| TA-B05 | Skripte für Installation, Update (mit Migration), Backup, Wiederherstellung und Deinstallation; dokumentiert in … | MUSS | `scripts/install.sh`, `update.sh`, `backup.sh`, `restore.sh`, `uninstall.sh`; `INSTALLATION.md` §3.3, §5 | Backup und Wiederherstellung automatisiert (CI-Lauf 50781764824, Schritt „Sicherung und Wiederherstellung“); Installation, Update, Deinstallation nur Review und shellcheck | umgesetzt |
| TA-B06 | Backups sind verschlüsselt. | MUSS | GnuPG symmetrisch AES-256 mit `secrets/backup_key`, Datei `0600`; falscher Schlüssel bricht ab | CI-Lauf 50781764824 (Sicherung 2 s, Wiederherstellung 44 s); lokal: falscher Schlüssel, Abbruch ohne Terminal | umgesetzt, getestet |
| TA-B07 | Images bauen reproduzierbar mit festen Versionen und aktualisieren beim Bau die Systempakete. | MUSS | feste Basis-Image-Versionen, Trivy in CI | Trivy ohne Befund (CI-Lauf 50767571122) | umgesetzt, getestet |
| TA-B08 | Zugangsdaten zu Fremdsystemen (LDAP, SMTP, IMAP), die in der Oberfläche gepflegt werden, liegen verschlüsselt in der Datenbank. | MUSS | LDAP-/SMTP-Passwörter verschlüsselt (app/core/crypto.py) | test_secret_roundtrip_and_context_binding | umgesetzt, getestet |
| TA-V01 | Versionsnummer 0.<Phase>.<Korrektur> bis zur Freigabe, danach MAJOR.MINOR.PATCH (SemVer). | MUSS | VERSION = 0.3.0 | test_real_changelog_contains_running_version | umgesetzt, getestet |
| TA-V02 | CHANGELOG.md im Format „Keep a Changelog“ (Hinzugefügt / Geändert / Behoben / Sicherheit / Dokumentation). | MUSS | CHANGELOG.md | test_changelog_sections_and_plain_text | umgesetzt, getestet |
| TA-V03 | Arbeit auf einem Arbeitszweig, Übernahme nach main per Pull Request, Tag vX.Y.Z auf dem Merge-Commit. | MUSS | Arbeitszweig `claude/amazing-bell-2iri70` | Pull Request und Tag nach Freigabe | teilweise |
| TA-V04 | Eine Version wird erst zur Übernahme angeboten, wenn die CI vollständig grün ist. | MUSS | .github/workflows/ci.yml | CI-Lauf 50767571122: alle Jobs grün | umgesetzt, getestet |
| TA-V05 | Die Anwendung gilt erst nach erfüllter Definition of Done und Freigabe durch den Auftraggeber als produktionsbereit. | MUSS | überall „nicht produktionsbereit“ | Review | umgesetzt |
| TA-K01 | Links: Logo der Organisation (aus Sys → Organisation, Abschnitt 6), also austauschbar. | MUSS | Topbar: Organisationslogo, Fallback VAMIREO-Logo | test_custom_logo; E2E Logo | umgesetzt, getestet |
| TA-K02 | Rechts, in dieser Reihenfolge: Benachrichtigungen (Glocke mit Zähler), Benutzereinstellungen (Zahnrad), Profilbild. | MUSS | Topbar.tsx | E2E (Navigation) | umgesetzt |
| TA-K03 | Glocke: zeigt ungelesene Benachrichtigungen der Person; ein Klick öffnet eine Liste mit Sprung zum Vorgang und „alle als … | MUSS | Glocke mit Zähler, Liste, „Alle Benachrichtigungen“ | test_smtp_outage_retries_and_notifies_admins; E2E Benachrichtigungen | umgesetzt, getestet |
| TA-K04 | Zahnrad: öffnet „Benutzereinstellungen“: Profilbild, Darstellung (hell/dunkel/automatisch), Benachrichtigungen per E-Mail, … | MUSS | Benutzereinstellungen: Profilbild, Darstellung, Zwei-Faktor, Passwort; **E-Mail-Benachrichtigungen je Art fehlen** (siehe TA-M08) | E2E (Dunkelmodus) | teilweise |
| TA-K05 | Profilbild: eigenes Bild, ohne Bild die Initialen. | MUSS | Profilmenü mit Name, Anmeldeart, Benutzereinstellungen, Info und Handbuch, Abmelden | Review | umgesetzt |
| TA-K06 | Die Kopfzeile ist dunkel und neutral; sie trägt nicht die Farbe der Navigation. | SOLL | Kopfzeile `--shell-head` neutral | contrast.test.ts | umgesetzt, getestet |
| TA-N01 | Oben ein Umschalter mit zwei Reitern: Anwendungsbereich (Kurzname, z. | MUSS | Reiter „verein“ und „sys“ | E2E | umgesetzt, getestet |
| TA-N02 | Darunter die Menüpunkte des gewählten Bereichs, gegliedert in aufklappbare Gruppen mit Symbol. | MUSS | nav.ts mit Gruppen und Symbolen | nav.test.ts | umgesetzt, getestet |
| TA-N03 | Es erscheinen nur Punkte, für die die Person ein Recht hat. | MUSS | Sichtbarkeit nach Recht; sys nur mit Admin-Punkt; reine Admins landen in sys | nav.test.ts; E2E | umgesetzt, getestet |
| TA-N04 | Die Navigation lässt sich auf eine Symbolleiste einklappen. | MUSS | Sidebar einklappbar, Schublade mobil | Review; Gerätetest ausstehend | umgesetzt |
| TA-N05 | Vollständig per Tastatur bedienbar; die aktuelle Seite ist mit aria-current ausgezeichnet. | MUSS | Tastaturbedienung, aria-current | axe im E2E | umgesetzt |
| TA-N06 | Die Navigation wird aus einer Konfigurationsdatei erzeugt (Pfad, Bezeichnung, Symbol, benötigtes Recht). | SOLL | nav.ts als Konfiguration | nav.test.ts (Route und Recht je Punkt) | umgesetzt, getestet |
| TA-F01 | Jede Anwendung hat eine eigene Grundfarbe für die linke Navigation. | MUSS | dunkles Violett `#3a1d5c` | freigegeben 21.12.2026 (OE-02) | umgesetzt |
| TA-F02 | Lesbarkeit: Schrift auf der Navigationsfarbe mit mindestens 4,5 : 1 Kontrast, Symbole, Fokusrahmen und Markierung der aktiven … | MUSS | Kontrastwerte ≥ 4,5:1 bzw. ≥ 3:1 | src/styles/contrast.test.ts (23 Prüfungen) | umgesetzt, getestet |
| TA-F03 | Alle Farben stehen als benannte CSS-Variablen an einer Stelle, je eine Palette für hell und dunkel. | MUSS | alle Schalenfarben in tokens.css, hell und dunkel | contrast.test.ts liest tokens.css | umgesetzt, getestet |
| TA-F04 | Die gewählte Farbe und ihre Kontrastwerte werden in der Architektur-Dokumentation der Anwendung festgehalten. | SOLL | ARCHITEKTUR.md §6 | Review | umgesetzt |
| TA-Q01 | Unten in der Navigation stehen Links zu den anderen VAMIREO-Anwendungen, damit die Mitarbeitenden schnell wechseln können. | MUSS | Links unten in der Navigation | E2E (Einstellungen) | umgesetzt, getestet |
| TA-Q02 | Die Links werden unter Sys → Einstellungen → VAMIREO-Anwendungen gepflegt: als Liste mit Name (z. | MUSS | Liste in sys → Einstellungen, bis 20 Einträge | test_settings_partial_update_and_app_links; E2E | umgesetzt, getestet |
| TA-Q03 | Ein Link erscheint nur, wenn eine Adresse eingetragen ist. | MUSS | nur https (http nur localhost im Testbetrieb) | test_settings_partial_update_and_app_links; E2E | umgesetzt, getestet |
| TA-Q04 | Links öffnen in einem neuen Tab, mit rel="noopener". | MUSS | target=_blank, rel=noopener noreferrer, keine Parameter | E2E | umgesetzt, getestet |
| TA-D01 | Hell, dunkel und „wie das Gerät“; die Wahl liegt in den Benutzereinstellungen und wird vor dem ersten Zeichnen gesetzt (kein … | MUSS | hell/dunkel/automatisch vor erstem Zeichnen | E2E Dunkelmodus | umgesetzt, getestet |
| TA-D02 | Voll nutzbar von 360 px Breite (Smartphone) bis zu großen Bildschirmen; Bedienelemente auf Touch-Geräten mindestens 44 × 44 px. | MUSS | responsive Layout | Gerätetests ausstehend | teilweise |
| TA-D03 | Schrift ausschließlich aus dem System bzw. | MUSS | Systemschrift | CSP-Review | umgesetzt |
| TA-S01 | Die Gruppe Info ist für alle angemeldeten Personen sichtbar, auch ohne Sys-Rechte. | MUSS | Info für alle, Profilmenü „Info und Handbuch“ | nav.test.ts | umgesetzt, getestet |
| TA-S02 | Jede Sys-Seite prüft ihr eigenes Recht auf dem Server. | MUSS | jede Seite prüft ihr Recht serverseitig; getrennte Rechte `…read` (ansehen) und `…manage` (ändern, schließt Ansehen ein) je Seite, Oberfläche schreibgeschützt ohne `…manage` (0.3.4, OE-12) | test_admin_endpoints_require_system_permissions, `test_sys_view_rights.py`, nav.test.ts | umgesetzt, getestet |
| TA-S03 | Jede Änderung im Sys-Bereich wird im Audit-Protokoll festgehalten (wer, wann, was, vorher/nachher ohne Geheimnisse). | MUSS | audit.record bei jeder Sys-Änderung, Geheimnisse maskiert | test_role_grant_and_revoke_are_audited, test_organization_master_data | umgesetzt, getestet |
| TA-O01 | Unter Sys → Organisation werden Name, Kurzname, Anschrift, Telefon, E-Mail und Website der Organisation gepflegt. | MUSS | sys → Organisation | test_organization_master_data; E2E | umgesetzt, getestet |
| TA-O02 | Dort wird das Logo hochgeladen: PNG, JPEG oder WEBP, höchstens 1 MB, Vorschau vor dem Speichern, Zurücksetzen auf das … | MUSS | PNG/JPEG/WEBP ≤ 1 MB, Vorschau, Zurücksetzen | test_custom_logo; E2E | umgesetzt, getestet |
| TA-O03 | Das Logo erscheint oben links in der Kopfzeile, auf der Anmeldeseite, in PDF-Dokumenten und auf Wunsch in E-Mails. | MUSS | Kopfzeile und Anmeldeseite; in Rechnungs-PDFs über das Briefpapier des Vereins (Festlegung S-4, ab 0.3.3); E-Mail folgt mit dem Versand (0.3.4) | test_custom_logo, test_letterhead_used_for_pdf_and_kept_per_invoice | teilweise |
| TA-O04 | SVG wird nicht angenommen (eingebettete Skripte). | MUSS | SVG abgelehnt | test_custom_logo | umgesetzt, getestet |
| TA-O05 | VAMIREO als Branding: Das VAMIREO-Produktlogo bleibt unverändert und ist außerhalb der Kopfzeile sichtbar: auf der … | MUSS | VAMIREO-Logo auf Anmeldeseite und Software-Info | test_branding_returns_original_logo; E2E (bytegleich) | umgesetzt, getestet |
| TA-O06 | Mehrere Gesellschaften oder Einrichtungen mit eigener Anschrift sind möglich, wenn das Pflichtenheft es verlangt. | KANN | ein Verein je Installation (V-R-01) | – | nicht zutreffend |
| TA-A01 | Es gibt AD-Konten (Anmeldung mit dem Windows-Konto) und lokale Konten (Passwort in der Anwendung). | MUSS | AD- und lokale Konten | test_auth_local; tests/ldap | umgesetzt, Simulation geprüft |
| TA-A02 | Die Anmeldeseite hat ein Formular für AD- und lokale Konten; die Anwendung erkennt am Konto, ob gegen das AD oder lokal … | MUSS | ein Formular | tests/ldap; E2E | umgesetzt, Simulation geprüft |
| TA-A03 | Neue Konten haben keine Rechte. | MUSS | Rollen nur intern | test_new_user_has_no_rights; test_attribute_sync_keeps_internal_roles | umgesetzt, getestet |
| TA-A04 | Systemadministration hat keine fachlichen Rechte und kann sich selbst keine Rollen geben. | MUSS | Admin-Rolle ohne Fachrechte, keine Selbstzuweisung | test_sys_admin_role_contains_no_business_rights, test_admin_cannot_grant_roles_to_self | umgesetzt, getestet |
| TA-A05 | Ein lokales Konto mit AD-Namen wird nie still übernommen, sondern ausdrücklich „auf AD umgestellt“. | MUSS | Umstellung lokal → AD nur ausdrücklich | tests/ldap | umgesetzt, Simulation geprüft |
| TA-L01 | Jede Anwendung muss an das AD angebunden werden können; die Anbindung ist Teil der Abnahme. | MUSS | LDAP-Anbindung | tests/ldap gegen Samba-Test-AD (Simulation); Test im AD des Auftraggebers ausstehend | umgesetzt, Simulation geprüft |
| TA-L02 | Nur verschlüsselt: LDAPS (636) oder StartTLS (389). | MUSS | LDAPS/StartTLS, Prüfung nicht abschaltbar | test_ldap_has_no_option_to_disable_certificate_check; tests/unit/test_ldap_tls.py; tests/ldap | umgesetzt, getestet |
| TA-L03 | Dienstkonto nur mit Leserechten. | MUSS | nur lesend | tests/ldap | umgesetzt, Simulation geprüft |
| TA-L04 | Genau eine Zugangsgruppe je Anwendung (verschachtelte Gruppen werden aufgelöst). | MUSS | genau eine Zugangsgruppe, verschachtelt | tests/ldap | umgesetzt, Simulation geprüft |
| TA-L05 | Zuordnung über objectGUID, nicht über den Namen. | MUSS | objectGUID | tests/ldap | umgesetzt, Simulation geprüft |
| TA-L06 | Die erste Anmeldung legt ein Konto ohne Rechte an; zusätzlich kann die Administration Konten aus der Gruppe übernehmen und … | MUSS | Konto ohne Rechte; Übernahme aus Gruppe | tests/ldap | umgesetzt, Simulation geprüft |
| TA-L07 | Laufende Sitzungen von AD-Konten werden regelmäßig nachgeprüft (Richtwert 15 Minuten). | MUSS | Nachprüfung der Sitzung | tests/ldap | umgesetzt, Simulation geprüft |
| TA-L08 | Fällt das AD aus, bleiben lokale Konten nutzbar. | MUSS | lokale Konten unabhängig | tests/ldap | umgesetzt, Simulation geprüft |
| TA-L09 | „Verbindung testen“ in Sys → Anbindungen zeigt verständliche Fehlermeldungen (Zertifikat, Hostname, Dienstkonto, Gruppe nicht … | MUSS | Verbindungstest mit Fehlermeldungen | tests/ldap | umgesetzt, Simulation geprüft |
| TA-P01 | Die Anmeldung als Administration funktioniert immer ohne AD. | MUSS | Sys-Rechte nur lokal | test_admin_role_only_for_local_accounts | umgesetzt, getestet |
| TA-P02 | Zwei-Faktor-Verfahren: zeitbasierte Einmalcodes (TOTP nach RFC 6238) mit einer Authenticator-App, dazu 10 … | MUSS | TOTP + 10 Wiederherstellungscodes | test_totp_code_cannot_be_replayed, test_recovery_code_single_use | umgesetzt, getestet |
| TA-P03 | Für administrative lokale Konten ist die Zwei-Faktor-Anmeldung immer eingeschaltet. | MUSS | nicht abschaltbar | test_admin_without_mfa_must_set_it_up; E2E | umgesetzt, getestet |
| TA-P04 | Bei der Installation wird ein lokales Erst-Administrationskonto per Skript angelegt (Passwort nur einmal angezeigt, Wechsel … | MUSS | `verein-cli create-admin` | test_create_admin_cli | umgesetzt, getestet |
| TA-P05 | Zwei-Faktor zurücksetzen kann nur eine andere Person mit dem entsprechenden Recht; das wird protokolliert. | MUSS | Zurücksetzen durch andere Person, protokolliert | Review (aus Vorlage) | umgesetzt |
| TA-P06 | Passwortregeln für lokale Konten: mindestens 12 Zeichen, Prüfung gegen eine mitgelieferte Liste häufiger Passwörter, Argon2id. | MUSS | ≥ 12 Zeichen, Liste häufiger Passwörter, Argon2id | test_password_policy, test_password_hash_is_argon2id | umgesetzt, getestet |
| TA-P07 | Zwei-Faktor für lokale Konten ohne Sys-Rechte ist freiwillig einrichtbar. | KANN | freiwillige Zwei-Faktor-Einrichtung | Review | umgesetzt |
| TA-R01 | Sitzungs-Cookie HttpOnly, Secure, SameSite=Strict; Schutz gegen CSRF; Abmeldung nach Inaktivität (Richtwert 30 Minuten, … | MUSS | Cookie-Flags, CSRF, Inaktivität | test_session_cookie_flags, test_csrf_required_for_state_changes, test_idle_timeout | umgesetzt, getestet |
| TA-R02 | Begrenzung von Anmeldeversuchen je Konto und Adresse, mit verständlicher Meldung. | MUSS | Sperre je Konto und Adresse | test_local_lockout_after_threshold | umgesetzt, getestet |
| TA-R03 | Jede fachliche Aktion wird auf dem Server autorisiert (Recht und Geltungsbereich, objektbezogen). | MUSS | app/authz, Rechteabdeckungstest | test_every_internal_endpoint_is_authorized | umgesetzt, getestet |
| TA-R04 | An- und Abmeldungen, fehlgeschlagene Anmeldungen und Rechteänderungen werden protokolliert. | MUSS | Audit von An-/Abmeldung und Rechteänderungen | test_role_grant_and_revoke_are_audited | umgesetzt, getestet |
| TA-SSO01 | Jede Anwendung unterstützt die Anmeldung über den VAMIREO-Anmeldedienst mit OpenID Connect (Authorization Code Flow mit PKCE). | MUSS | OpenID Connect noch nicht umgesetzt (auch nicht in der Vorlage) | – (OE-14) | offen |
| TA-SSO02 | Ist die gemeinsame Anmeldung eingerichtet, zeigt die Anmeldeseite „Mit VAMIREO-Konto anmelden“ als Hauptweg. | MUSS | OpenID Connect noch nicht umgesetzt (auch nicht in der Vorlage) | – (OE-14) | offen |
| TA-SSO03 | Die Administration bleibt lokal: Die lokale Anmeldung mit Zwei-Faktor funktioniert in jeder Anwendung immer, auch wenn der … | MUSS | lokale Anmeldung mit Zwei-Faktor immer verfügbar | test_admin_login_with_mfa | umgesetzt, getestet |
| TA-SSO04 | Tokens verarbeitet nur das Backend. | MUSS | OpenID Connect noch nicht umgesetzt (auch nicht in der Vorlage) | – (OE-14) | offen |
| TA-SSO05 | Das Backend prüft Signatur, Aussteller, Empfänger, Gültigkeit und nonce der Tokens. | MUSS | OpenID Connect noch nicht umgesetzt (auch nicht in der Vorlage) | – (OE-14) | offen |
| TA-SSO06 | Zuordnung des Kontos über die unveränderliche AD-Kennung (objectGUID), die der Anmeldedienst mitliefert. | MUSS | OpenID Connect noch nicht umgesetzt (auch nicht in der Vorlage) | – (OE-14) | offen |
| TA-SSO07 | Zugang je Anwendung: Die Anwendung prüft weiter ihre eine Zugangsgruppe (TA-L04), anhand der Gruppen, die der Anmeldedienst … | MUSS | OpenID Connect noch nicht umgesetzt (auch nicht in der Vorlage) | – (OE-14) | offen |
| TA-SSO08 | Rollen und Rechte bleiben in der Anwendung. | MUSS | OpenID Connect noch nicht umgesetzt (auch nicht in der Vorlage) | – (OE-14) | offen |
| TA-SSO09 | Gemeinsames Abmelden: Abmelden in einer Anwendung meldet beim Anmeldedienst und damit in allen Anwendungen ab (Front-Channel- bzw. | MUSS | OpenID Connect noch nicht umgesetzt (auch nicht in der Vorlage) | – (OE-14) | offen |
| TA-SSO10 | Die direkte LDAP-Anmeldung (Abschnitt 7.2) bleibt einbaubar. | SOLL | OpenID Connect noch nicht umgesetzt (auch nicht in der Vorlage) | – (OE-14) | offen |
| TA-SSO11 | Ohne eingerichteten Anmeldedienst arbeitet die Anwendung wie bisher mit direkter LDAP-Anmeldung. | MUSS | ohne Anmeldedienst direkte LDAP-Anmeldung | tests/ldap | umgesetzt, Simulation geprüft |
| TA-SSO12 | Selbst gehostet als eigener Docker-Compose-Stack; vorgeschlagene Software: Keycloak (Open Source, Apache-2.0, OpenID Connect, … | MUSS | Anmeldedienst nicht vorhanden; Anforderung an den VAMIREO-Anmeldedienst selbst | – | nicht zutreffend |
| TA-SSO13 | Anbindung an das AD nur lesend und verschlüsselt (LDAPS/StartTLS mit Zertifikatsprüfung), keine Passwörter im Anmeldedienst … | MUSS | Anmeldedienst nicht vorhanden; Anforderung an den VAMIREO-Anmeldedienst selbst | – | nicht zutreffend |
| TA-SSO14 | Anmeldeseite im VAMIREO-Erscheinungsbild mit Organisationslogo, ohne externe Schriften oder Skripte (TA-G02), barrierefrei … | MUSS | Anmeldedienst nicht vorhanden; Anforderung an den VAMIREO-Anmeldedienst selbst | – | nicht zutreffend |
| TA-SSO15 | Jede Anwendung ist ein eigener Client mit eigenem Geheimnis und fest eingetragenen Rücksprungadressen. | MUSS | Anmeldedienst nicht vorhanden; Anforderung an den VAMIREO-Anmeldedienst selbst | – | nicht zutreffend |
| TA-SSO16 | Sitzungsdauer und Inaktivitätsgrenze zentral einstellbar (Richtwert: 30 Minuten Inaktivität, 10 Stunden höchstens); Begrenzung … | MUSS | Anmeldedienst nicht vorhanden; Anforderung an den VAMIREO-Anmeldedienst selbst | – | nicht zutreffend |
| TA-SSO17 | Ereignisprotokoll (Anmeldungen, Fehlversuche, Abmeldungen) ohne Passwörter; Backup, Update und Wiederherstellung wie bei jeder … | MUSS | Anmeldedienst nicht vorhanden; Anforderung an den VAMIREO-Anmeldedienst selbst | – | nicht zutreffend |
| TA-SSO18 | Zwei-Faktor-Anmeldung für AD-Konten im Anmeldedienst ist möglich, aber nicht vorgegeben. | KANN | Anmeldedienst nicht vorhanden; Anforderung an den VAMIREO-Anmeldedienst selbst | – | nicht zutreffend |
| TA-SSO19 | Die Anwendung nimmt die Windows-Anmeldung über SPNEGO/Kerberos an (HTTP-Header Authorization: Negotiate). | MUSS | Windows-Anmeldung (app/services/kerberos) | tests/ldap/test_kerberos.py gegen Samba-KDC; test_kerberos_keytab.py | umgesetzt, Simulation geprüft |
| TA-SSO20 | Nur Kerberos mit AES (Verschlüsselungstypen 17/18 oder neuer). | MUSS | Windows-Anmeldung (app/services/kerberos) | tests/ldap/test_kerberos.py gegen Samba-KDC; test_kerberos_keytab.py | umgesetzt, Simulation geprüft |
| TA-SSO21 | Es gelten dieselben Regeln wie bei der LDAP-Anmeldung: Bereich (Realm) passt zur Einrichtung, Konto im AD aktiv, Mitglied der … | MUSS | Windows-Anmeldung (app/services/kerberos) | tests/ldap/test_kerberos.py gegen Samba-KDC; test_kerberos_keytab.py | umgesetzt, Simulation geprüft |
| TA-SSO22 | Wiederverwendete Tickets werden erkannt und abgewiesen (Replay-Schutz in der Datenbank, zusätzlich zur Kerberos-Bibliothek). | MUSS | Windows-Anmeldung (app/services/kerberos) | tests/ldap/test_kerberos.py gegen Samba-KDC; test_kerberos_keytab.py | umgesetzt, Simulation geprüft |
| TA-SSO23 | Über die Windows-Anmeldung angemeldete Konten erhalten keine Sys-Rechte (TA-P01, TA-SSO03). | MUSS | Windows-Anmeldung (app/services/kerberos) | tests/ldap/test_kerberos.py gegen Samba-KDC; test_kerberos_keytab.py | umgesetzt, Simulation geprüft |
| TA-SSO24 | Einrichtung in Sys bei der AD-Anbindung: ein/aus, Kerberos-Bereich, automatische Anmeldung ein/aus; Statusanzeige der Keytab … | MUSS | Windows-Anmeldung (app/services/kerberos) | tests/ldap/test_kerberos.py gegen Samba-KDC; test_kerberos_keytab.py | umgesetzt, Simulation geprüft |
| TA-SSO25 | Die Anmeldeseite versucht die Windows-Anmeldung automatisch, wenn eingeschaltet; nach bewusstem Abmelden nicht sofort wieder. | MUSS | Windows-Anmeldung (app/services/kerberos) | tests/ldap/test_kerberos.py gegen Samba-KDC; test_kerberos_keytab.py | umgesetzt, Simulation geprüft |
| TA-SSO26 | Der Endpunkt ist gegen Anmeldung von fremden Seiten geschützt (eigener Kopf X-VAMIREO-Login, sonst 400) und unterliegt der … | MUSS | Windows-Anmeldung (app/services/kerberos) | tests/ldap/test_kerberos.py gegen Samba-KDC; test_kerberos_keytab.py | umgesetzt, Simulation geprüft |
| TA-SSO27 | Die Browser-Einstellungen für die Terminalserver und Domänen-PCs werden per Gruppenrichtlinie verteilt (Edge/Chrome: … | MUSS | Gruppenrichtlinie beim Auftraggeber | Terminalservertest ausstehend | offen |
| TA-I01 | Jede Person lädt ihr Profilbild selbst hoch (PNG, JPEG, WEBP, höchstens 1 MB) oder löscht es. | MUSS | Profilbild hochladen/löschen | Review (aus Vorlage) | umgesetzt |
| TA-I02 | Andere angemeldete Personen dürfen das Bild sehen, z. | MUSS | Profilbild für Angemeldete sichtbar | Review | umgesetzt |
| TA-M01 | Sys → Anbindungen → E-Mail-Versand: Server, Port, Verschlüsselung (STARTTLS oder SMTPS, Zertifikat geprüft, eigene CA … | MUSS | sys → E-Mail-Versand | test_smtp_validation, test_tls_certificate_is_verified, test_unencrypted_relay_forbids_login | umgesetzt, getestet |
| TA-M02 | „Testmail senden“ an eine frei eingegebene Adresse mit verständlicher Fehlermeldung. | MUSS | Testmail | test_mail (lokaler Testserver) | umgesetzt, Simulation geprüft |
| TA-M03 | Ausgangswarteschlange: Mails werden in der Datenbank abgelegt und vom Worker versendet; bei Fehlern automatische Wiederholung … | MUSS | Outbox mit gestaffelter Wiederholung | test_smtp_outage_retries_and_notifies_admins | umgesetzt, Simulation geprüft |
| TA-M04 | Schnittstelle für den Anwendungsbereich: eine Dienstfunktion, z. | MUSS | app/services/outbox.py::queue_mail | test_queue_mail_interface_is_idempotent | umgesetzt, getestet |
| TA-M05 | Vorlagen mit Betreff und Text, Platzhaltern und Vorschau; pflegbar in Sys. | MUSS | Vorlagen mit Platzhaltern und Vorschau | test_template_editing_rules, test_queue_mail_rejects_missing_required_placeholder | umgesetzt, getestet |
| TA-M06 | Versandprotokoll (Empfänger, Vorlage, Zeitpunkt, Status, Fehlermeldung) mit Filter; erneut senden möglich. | MUSS | sys → Versandprotokoll mit Filter und „Erneut senden“ | test_smtp_outage_retries_and_notifies_admins; E2E | umgesetzt, getestet |
| TA-M07 | Update-Mitteilung: Nach dem Einspielen einer neuen Version erhalten alle aktiven Personen mit E-Mail-Adresse einmalig die … | MUSS | Update-Mitteilung, abschaltbar | tests/api/test_release_notes.py | umgesetzt, getestet |
| TA-M08 | Benachrichtigungen aus dem Anwendungsbereich (z. | MUSS | E-Mail je Benachrichtigungsart abschaltbar | – (mit der ersten fachlichen Benachrichtigung, Phase 0.2) | offen |
| TA-M09 | Tests nutzen einen Testmailserver (Mailpit); solche Tests sind im Testreport als Simulation gekennzeichnet. | MUSS | lokaler Testserver statt Mailpit in Unit-Tests; Mailpit im Test-Stack | als Simulation gekennzeichnet | umgesetzt, Simulation geprüft |
| TA-M10 | Empfang aus einem Postfach (IMAP) gibt es nur, wenn das Pflichtenheft es verlangt; dann nur verschlüsselt (IMAPS oder … | KANN | kein Postfachempfang verlangt | – | nicht zutreffend |
| TA-SI01 | Zeigt: Anwendungsname mit Produktlogo, Version (Release-Stand) mit Datum, Status (z. | MUSS | Software-Info mit Version, Stand, Status, Lizenz, Komponenten | info.test.ts; E2E | umgesetzt, getestet |
| TA-SI02 | Version und Stand kommen aus der laufenden Anwendung (Datei VERSION und Build-Information), nie aus festem Text. | MUSS | aus VERSION und CHANGELOG beim Build | info.test.ts | umgesetzt, getestet |
| TA-C01 | Die Seite Changelog zeigt CHANGELOG.md der laufenden Version, neueste Version oben, aufklappbar je Version. | MUSS | Versionsliste auf der Seite Software-Info (aufklappbar); kein eigener Menüpunkt „Changelog“ | info.test.ts; Abweichung von TA-C01 vom Auftraggeber freigegeben (OE-13/C-1, 21.12.2026) | teilweise (freigegebene Abweichung) |
| TA-C02 | CHANGELOG.md ist die einzige Quelle: Software-Info, Changelog-Seite und Update-Mitteilung (TA-M07) lesen daraus. | MUSS | CHANGELOG.md einzige Quelle | info.test.ts, test_release_notes | umgesetzt, getestet |
| TA-C03 | Changelog-Texte sind für Mitarbeitende verständlich. | SOLL | Unterabschnitt „Technik“ | Review | umgesetzt |
| TA-H01 | Zwei Handbücher als Markdown im Repository: docs/BENUTZERHANDBUCH.md und docs/ADMINISTRATION.md. | MUSS | BENUTZERHANDBUCH.md, ADMINISTRATION.md | Review | umgesetzt |
| TA-H02 | Passt sich automatisch an: Die Handbücher werden beim Bauen in die Anwendung übernommen. | MUSS | beim Build übernommen | info.test.ts | umgesetzt, getestet |
| TA-H03 | Pflicht zur Fortschreibung: Jede Änderung an Bedienung oder Administration ändert im selben Commit das Handbuch. | MUSS | Regel in CLAUDE.md; CI-Hinweis fehlt | Review | teilweise |
| TA-H04 | Durchsuchbar: Suchfeld über dem Handbuch mit Volltextsuche (ohne externe Dienste), Trefferliste mit Abschnitt, Hervorhebung … | MUSS | Volltextsuche lokal | info.test.ts | umgesetzt, getestet |
| TA-H05 | Inhaltsverzeichnis mit Sprungmarken; jeder Abschnitt hat eine feste Adresse, die man verlinken kann. | MUSS | Inhaltsverzeichnis, feste Anker | info.test.ts | umgesetzt, getestet |
| TA-H06 | Druckbar: Schaltfläche „Drucken / als PDF speichern“. | MUSS | Druckansicht | Review | umgesetzt |
| TA-H07 | Hilfe im Kontext: Seiten können über ein „?“ direkt auf ihren Handbuchabschnitt verweisen. | SOLL | „?“-Verweise | – (mit den Fachseiten) | offen |
| TA-H08 | Bildschirmfotos im Handbuch zeigen nur fiktive Daten und werden per Skript (Playwright) erzeugt, damit sie bei Änderungen neu … | SOLL | Bildschirmfotos per Playwright | – | offen |
| TA-H09 | Das Administrationshandbuch ist nur mit Sys-Rechten sichtbar. | SOLL | Administrationshandbuch nur mit Sys-Rechten | Review | umgesetzt |
| TA-W01 | manifest.webmanifest mit Name, Kurzname, display: standalone, Start-Adresse, Themenfarbe (Navigationsfarbe), Symbolen 192 px, … | MUSS | manifest.webmanifest, Themenfarbe Navigationsfarbe | Build; Review | umgesetzt |
| TA-W02 | Service Worker: speichert nur die Programmdateien (HTML, JS, CSS, Symbole) zwischen, keine API-Antworten und keine … | MUSS | sw.js nur Programmdateien | Review | umgesetzt |
| TA-W03 | Neue Version: Erkennt die App eine neue Version, zeigt sie „Neue Version verfügbar – neu laden“. | MUSS | Hinweis „Neue Version verfügbar“ | Review | umgesetzt |
| TA-W04 | Installation getestet auf Android (Chrome), iOS/iPadOS (Safari, „Zum Home-Bildschirm“) und Windows/macOS (Chrome/Edge). | MUSS | Gerätetests | ausstehend (Android, iOS, Windows) | offen |
| TA-W05 | Die installierte App nutzt dieselbe Anmeldung und Sitzung wie die Webversion; die Zwei-Faktor-Anmeldung funktioniert in beiden. | MUSS | gleiche Sitzung | Review | umgesetzt |
| TA-W06 | Eingabe ohne Verbindung (Offline-Erfassung) gibt es nur, wenn das Pflichtenheft es verlangt; dann verschlüsselt auf dem Gerät … | KANN | Pflichtenheft verlangt keine Offline-Erfassung | – | nicht zutreffend |
| TA-W07 | Kamera-Zugriff (z. | KANN | kein Kamerazugriff | – | nicht zutreffend |
| TA-BN01 | Benachrichtigungen werden auf dem Server gespeichert (Person, Art, Text, Verweis, gelesen am) und über die Glocke angezeigt. | MUSS | Tabelle notifications, Glocke, Seite | test_notifications_are_private; E2E | umgesetzt, getestet |
| TA-BN02 | Der Text einer Benachrichtigung enthält nur so viele personenbezogene Daten wie nötig. | MUSS | Texte ohne unnötige Personendaten | Review | umgesetzt |
| TA-BN03 | Gelesene Benachrichtigungen werden nach einer einstellbaren Frist gelöscht (Richtwert 90 Tage). | SOLL | Aufbewahrungsfrist einstellbar (Standard 90 Tage) | Review | umgesetzt |
| TA-BN04 | Push-Benachrichtigungen aufs Gerät (Web Push) gibt es nicht; sie würden über die Server von Google, Apple oder Mozilla laufen … | MUSS | kein Web Push | Review (kein Push-Code) | umgesetzt, getestet |
| TA-X01 | Sicherheits-Header: Content-Security-Policy nur mit eigener Herkunft (default-src 'self'), HSTS, X-Content-Type-Options, … | MUSS | CSP, HSTS, weitere Header in nginx | Review; Compose-Lauf ausstehend | umgesetzt |
| TA-X02 | Uploads: Typprüfung nach Inhalt, Größenbegrenzung, Virenprüfung (ClamAV), Quarantäne bei Befund. | MUSS | Logo: Typprüfung, Größe; ClamAV-Anbindung aus Vorlage, hier nicht ausgeführt | test_custom_logo; ClamAV-Test ausstehend | teilweise |
| TA-X03 | HTML aus Editoren wird auf dem Server bereinigt (Positivliste). | MUSS | Vorlagen nur Text mit maskierten Platzhaltern | test_template_editing_rules | umgesetzt |
| TA-X04 | Audit-Protokoll unveränderlich (nur anfügen), Aufbewahrung einstellbar, ohne Geheimnisse. | MUSS | Hash-Kette, nur anfügen | test_audit_chain_and_immutability, test_audit_tampering_detected | umgesetzt, getestet |
| TA-X05 | Technische Logs ohne personenbezogene Daten, in JSON, mit Anfrage-Kennung. | MUSS | JSON-Logs mit Anfrage-Kennung | Review | umgesetzt |
| TA-X06 | Datenschutz-Dokumentation je Anwendung: Verarbeitungsverzeichnis-Beitrag, TOM, Löschkonzept; bei Bedarf DSFA. | MUSS | DATENSCHUTZ.md (Entwurf); Löschkonzept entschieden (OE-15), Löschliste für Personen und Bankdaten und Auskunft nach Art. 15 DSGVO umgesetzt (0.5.5, `test_privacy.py`, E2E); Belege nach 8 Jahren folgen mit 0.5.6 | Abstimmung mit Datenschutz ausstehend | teilweise |
| TA-X07 | Vor der Freigabe: automatischer Schwachstellenscan der laufenden Anwendung (OWASP ZAP) und Prüfung der Rechte für jeden Endpunkt. | MUSS | OWASP ZAP | – (vor Freigabe 0.9) | offen |
| TA-T01 | CI-Jobs: Backend (Lint, Typen, Tests mit echter PostgreSQL), Frontend (Lint, Typen, Tests, Build), Images (Bau und … | MUSS | .github/workflows/ci.yml (backend, frontend, e2e, images) | CI-Lauf 50767571122: alle Jobs grün | umgesetzt, getestet |
| TA-T02 | Pflichttests der Grundausstattung: Rechteabdeckung aller Endpunkte, Admin ohne fachliche Rechte, neue Konten ohne Rechte, LDAP … | MUSS | alle Pflichttests vorhanden | siehe TESTREPORT.md | umgesetzt, getestet |
| TA-T03 | Nicht ausgeführte Tests werden nie als bestanden ausgewiesen; Simulationen (Test-AD, Mailpit, Test-IMAP) werden gekennzeichnet. | MUSS | Testreport kennzeichnet Simulationen und nicht Ausgeführtes | TESTREPORT.md | umgesetzt, getestet |
| TA-Z01 | Die Grundausstattung (Schale, Sys-Pflichtseiten, Anmeldung, E-Mail, Info, PWA) wird nicht neu geschrieben, sondern aus der … | SOLL | aus VAMIREO.recruiting 0.5.6 übernommen | ADR 0002 | umgesetzt, getestet |

**Zusammenfassung Abschnitt 2:** 62 umgesetzt und getestet, 23 umgesetzt und nur gegen Testsysteme geprüft (Simulation), 32 umgesetzt ohne eigenen Test, 13 teilweise, 15 offen, 11 nicht zutreffend.

**Wesentliche Lücken der Grundausstattung** (auch in der Vorlage VAMIREO.recruiting nicht vorhanden; Vorschlag für die Vorlage, siehe ADR 0002):

| Kennung | Lücke | Geplant |
|---|---|---|
| TA-M08, TA-K04 | E-Mail je Benachrichtigungsart abschaltbar | mit den ersten fachlichen Benachrichtigungen (ab 0.3) |
| TA-SSO01–SSO10 | Gemeinsame Anmeldung über OpenID Connect | sobald der VAMIREO-Anmeldedienst existiert (OE-14) |
| TA-C01 | Eigener Info-Punkt „Changelog“ | nicht geplant: Auftraggeber hat die Versionsliste auf der Seite Software-Info gewählt (OE-13/C-1) |
| TA-X07, TA-W04 | ZAP-Scan, Gerätetests | vor Freigabe |

## 3. Fachliche Abnahmetests (Pflichtenheft §14)

| ID | Anforderungen | Phase | Automatisierung | Stand |
|---|---|---|---|---|
| AT-01 | V-I-01–V-I-04 | 0.2 | `test_member_import.py` und E2E mit zwei künstlichen Dateien (alle 55 Felder, Umlaute, PLZ 01234, leere Werte, Anführungszeichen in RFC- und in WISO-Schreibweise, Windows-1252): Import, Fehlerbericht, Wiederholimport ohne Dubletten, byte-gleicher Rundlauf. Abnahme durch den Auftraggeber mit einem Testimport auf seinem System nach `ABNAHME_AT-01.md` offen; Rundlauf ab 0.3.6 auch mit LF-Zeilenenden und ohne Zeilenende am Dateiende (`test_raw_export_keeps_line_ending_and_end_of_file_of_source`) | umgesetzt, getestet (künstliche Datei) |
| AT-02 | V-B-01, V-B-02 | 0.3 | Betrag am Rechnungsdatum, keine rückwirkende Version (`test_rates_change_only_from_a_date_and_never_retroactively`, `test_next_invoice_uses_rate_valid_on_invoice_date`, `test_rate_at_uses_version_valid_on_the_day`); an erzeugten Rechnungsentwürfen: 30 € vor und 50 € ab dem Änderungsdatum (`test_amount_follows_rate_at_invoice_date`); anteilige Beträge nach Geschäftsjahr am Entwurf und nach „Neu berechnen“ (`test_fiscal_year_entry_is_prorated`, `test_period_amounts_rounding_and_additional`). Unveränderlichkeit festgeschriebener Rechnungen folgt mit 0.3.3 | teilweise (Entwurfsebene umgesetzt, getestet) |
| AT-03 | V-B-04 | 0.3 | Zwei gleichzeitige Läufe gegen echte PostgreSQL (Threads) und Wiederholung: je Zuordnung und Zeitraum genau ein Entwurf (`test_parallel_runs_create_each_period_once`, `test_generate_creates_drafts_for_due_periods_and_advances`, `test_daily_task_and_notification`). Lückenlose Nummern folgen mit 0.3.3 | teilweise (Eindeutigkeit umgesetzt, getestet) |
| AT-04 | V-B-05 | 0.3 | Erfundene Rechnung (Raummiete 19 % und steuerfreier Kurs) als XRechnung und ZUGFeRD mit dem KoSIT-Prüfwerkzeug (Daemon, in der CI als Container) angenommen; Beträge im XML = Beträge der Rechnung (130,00 / 15,20 / 145,20), Nummer im PDF, ZUGFeRD-XML im PDF = archiviertes XML; Gutschrift 381; Beitragsrechnung ohne E-Rechnung durch Datenbankregel (`test_xrechnung_finalize_archive_download_and_send`, `test_zugferd_pdf_embeds_xml_and_cancel_creates_credit_note`, `test_contribution_invoices_never_get_einvoice`). PDF/A-3 nicht bescheinigt (OE-21); Abnahme durch den Auftraggeber offen | umgesetzt, getestet (erfundene Daten) |
| AT-05 | V-F-02, V-F-04, V-F-08 | 0.4 / 0.9 | Simulation automatisiert; Echtbank manuell mit Freigabe | teilweise (Simulation automatisiert ab 0.4.4; Echtbank offen) |
| AT-06 | V-F-06 | 0.4 | pytest + XSD + E2E (fehlendes/widerrufenes Mandat gesperrt, Stapel und Datei gegen XSD pain.008.001.08, Rücklastschrift öffnet die Forderung) | umgesetzt, getestet (Annahme durch die Bank des Vereins noch offen) |
| AT-07 | V-K-03 | 0.5 | pytest, Playwright | bestanden (0.5.0: Aufteilung und Restdifferenz; 0.5.1: Festschreiben nur bei vollständiger Zuordnung, teilweise zugeordnete Buchungen werden mit Grund übersprungen) |
| AT-08 | V-D-01, V-D-02 | 0.5 | pytest + E2E | teilweise: mit erfundenen Dateien bestanden (Rechnung und Kontoauszug am Umsatz, Beleg an Teilposition, Original unverändert abrufbar); Abnahme mit echtem Bankauszug beim Verein offen |
| AT-09 | V-D-02 | 0.5 | pytest, Playwright | bestanden mit fiktiven Daten (0.5.3: Tag, Monat und Zeitraum einschließlich, Hinweis bei unbekanntem Anfangssaldo und Auszugslücken, Kennzeichnung „kein Bank-Original“) |
| AT-10 | V-D-03, V-D-04 | 0.5 | pytest, Playwright | bestanden mit fiktiven Daten (0.5.4: Teilbeträge aus Kasse und Bank, Projektanteil ohne Doppelzählung, fehlender Kontoauszug markiert, Paket mit Originalen und Manifest, Prüfsummen geprüft) |
| AT-11 | V-K-02, V-A-01 | 0.5 | pytest | bestanden mit fiktiven Daten (0.5.0: ungültige Kombinationen abgelehnt; 0.5.3: Aufteilung genau einmal gezählt, Rest und neutrale Buchungen getrennt) |
| AT-12 | V-P-02, V-P-03, V-R-03 | 0.6 | pytest + E2E | offen |
| AT-13 | V-R-02 | ab 0.1 | Sys-Admin ohne Fachrechte (`test_sys_admin_role_contains_no_business_rights`, `test_admin_cannot_grant_roles_to_self`, `test_without_member_rights_everything_is_forbidden`, `test_without_contribution_rights_everything_is_forbidden`, E2E „Admin sieht keine Mitglieder“), Leserollen ohne Ändern/Export (`test_read_only_role_cannot_change_or_export`, `test_read_only_role_cannot_change`); Kassenprüfer und Bankfreigabe folgen | teilweise |
| AT-14 | V-X-02 | 0.9 | Skript + manuell | offen |
| AT-15 | V-I-06, V-G-05 | 0.9 | manuell mit Auftraggeber | offen |
