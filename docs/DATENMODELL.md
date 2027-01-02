# Datenmodell – VAMIREO.verein

| Merkmal | Wert |
|---|---|
| Stand | 21.12.2026, Version 0.2.0 |
| Schema | Alembic-Migrationen `20261221_0001` (Grundausstattung), `20261221_0002` (Mitglieder und Import) |
| Grundlage | Pflichtenheft §12 (fachlicher Mindestentwurf), VAMIREO.sys |

## 1. Regeln für alle Tabellen

- **Technische IDs** sind UUIDv7 (zeitlich sortierbar, nicht erratbar) und unabhängig von Mitglieds-, Rechnungs- oder Belegnummern (V-R-03, §12).
- **Zeitpunkte** als `timestamptz` in UTC; **Fachdaten** (Eintritt, Beitragszeitraum, Buchungstag) als `date` in Europe/Berlin (TA-G06).
- **Geldbeträge** als `numeric(14,2)` bzw. `Decimal`; nie `float` (V-K-01).
- **Fremdschlüssel ohne unkontrollierte Kaskadenlöschung.** Verbuchte oder abgerechnete Daten werden archiviert oder storniert, nicht gelöscht.
- **Optimistische Sperre** über eine Spalte `version` bei allen bearbeitbaren Stammdaten (Konflikt → HTTP 409).
- **Eindeutigkeit in der Datenbank** statt nur im Code: Nummernkreise, Abrechnungsperiode je Zuordnung, Bankreferenz je Konto, Import-Quelle + externe ID.
- **Originalwerte unverändert** (Importzeilen, Bankumsätze, Belegdateien); fachliche Zuordnung in eigenen Tabellen.
- Kein zweiter, unabgestimmter Saldo: Salden werden aus Umsätzen berechnet bzw. gegen Bankauszüge abgestimmt.

## 2. Tabellen der Grundausstattung (umgesetzt in 0.1.0)

```mermaid
erDiagram
  users ||--o{ user_role_assignments : erhält
  roles ||--o{ user_role_assignments : "wird vergeben"
  roles ||--o{ role_permissions : enthält
  permissions ||--o{ role_permissions : ""
  users ||--o{ sessions : hat
  users ||--o| user_avatars : hat
  users ||--o{ notifications : erhält
  email_templates ||--o{ email_messages : "Vorlage für"
  users ||--o{ email_messages : "Empfänger (optional)"
```

| Tabelle | Inhalt | Hinweise |
|---|---|---|
| `users` | lokale und AD-Konten | `account_type` lokal/ldap; AD-Zuordnung über `directory_id` (objectGUID); Passwort nur als Argon2id-Hash; TOTP-Geheimnis verschlüsselt; Wiederherstellungscodes gehasht |
| `roles`, `permissions`, `role_permissions` | Rollen und Rechtekatalog | Katalog aus `app/authz/permissions.py`, bei jeder Migration abgeglichen |
| `user_role_assignments` | Rollenzuweisung | `scope_type` nur `global` (ein Verein je Installation); Begründung, Ablaufdatum, Entzug mit Zeitpunkt (historisiert, nicht gelöscht) |
| `sessions` | Sitzungen | nur Hash des Tokens; Inaktivitäts- und Höchstdauer; Nachprüfung bei AD-Konten |
| `login_attempts` | Anmeldeversuche | Benutzername und IP nur als Hash |
| `kerberos_replay` | Schutz vor Wiedereinspielen von Kerberos-Tickets | nur Hash, wird bereinigt |
| `user_avatars` | Profilbilder | PNG/JPEG/WebP, ≤ 1 MB |
| `settings` | versionierte Einstellungen als JSON je Schlüssel | u. a. `system` (Sitzungen, Anmeldeschutz, App-Links, Aufbewahrung), `organization` (Vereinsstammdaten V-R-01) |
| `branding_assets` | Vereinslogo | ohne Eintrag gilt das VAMIREO-Logo |
| `ldap_config` | Verzeichnisdienst | Bind-Passwort verschlüsselt, nie in API-Antworten |
| `smtp_config` | E-Mail-Versand | Passwort verschlüsselt |
| `email_templates` | Vorlagen | Version je Änderung, Pflichtplatzhalter |
| `email_messages` | Outbox und Versandprotokoll | `idempotency_key` eindeutig; Status ausstehend → wird gesendet → an SMTP übergeben / fehlgeschlagen / abgebrochen; `related_type`/`related_id` verweisen auf den fachlichen Vorgang |
| `notifications` | Benachrichtigungen | je Person; `dedup_key`; gelesene werden nach Frist gelöscht; ab 0.9.2 wählt jede Person in `users.notification_email` die Arten, die zusätzlich per E-Mail kommen (Migration 0035) |
| `audit_log` | Audit-Protokoll | nur anfügen (Datenbankrechte), Hash-Kette (`prev_hash`, `hash`), keine Geheimnisse |

**Vereinsstammdaten** (`settings`, Schlüssel `organization`): Name, Kurzname, Anschrift, Land, Telefon, E-Mail,
Website, Registergericht, Registernummer, vertretungsberechtigte Personen (Name, Funktion), Finanzamt,
Steuernummer, USt-IdNr., Freistellungsbescheid (Datum, Hinweis), Gläubiger-ID (normalisiert, Prüfziffer geprüft),
Beginn des Geschäftsjahres (Monat). Brief-/Rechnungskopf, bevorzugtes Vereinskonto und Rechnungsnummernkreis
kommen mit 0.3/0.4 als eigene Felder bzw. Tabellen hinzu.

## 3. Mitglieder und Import (umgesetzt in 0.2.0)

```mermaid
erDiagram
  contacts ||--o{ contact_persons : Ansprechpartner
  contacts ||--o{ member_status_history : Historie
  contacts ||--o{ number_history : "vergebene Nummern"
  contacts ||--o{ external_identities : "Quelle + externe ID"
  import_batches ||--o{ import_rows : Zeilen
  import_rows }o--o| contacts : "erzeugt/aktualisiert"
  custom_field_defs ||--o{ contacts : "beschreibt INDIVIDUELL1–20"
```

| Tabelle | Inhalt | Regeln |
|---|---|---|
| `contacts` | Mitglieder und Kontakte ohne Mitgliedschaft in einer Tabelle: `kind` (Person/Organisation), `is_member`, `number`, Debitorennummer, Anrede bis Webseite als Text, Geburts-, Eintritts-, Austritts-, AKTIVVON-/AKTIVBIS-Datum, Notizen, `art_raw` (ART-Originalwert), `custom_values` (JSON, Schlüssel `"1"`–`"20"`), Archivierung (Zeitpunkt, Person, Begründung), `version` | Nummer eindeutig (Teilindex, nur wenn gesetzt); Austritt nicht vor Eintritt (Check); PLZ als Text; Status wird abgeleitet, nicht gespeichert; kein Löschen, nur Archivieren |
| `contact_persons` | Ansprechpartner (die zehn WISO-Felder, zusätzlich Funktion, Reihenfolge) | höchstens ein primärer je Kontakt (Teilindex) |
| `number_history` | jede je vergebene Nummer mit Kontakt und Herkunft (manuell, automatisch, Import) | Primärschlüssel ist die Nummer: eine Nummer gehört für immer zu genau einem Kontakt, wird nie wiederverwendet |
| `member_status_history` | Änderungen an Mitgliedschaft, Nummer, Eintritt, Austritt, Aktiv von/bis, Archivierung | Zeitpunkt (UTC), Person, vorher, nachher, Begründung, ggf. Importlauf |
| `custom_field_defs` | Beschreibung der Zusatzfelder 1–20: Beschriftung, Typ, Pflicht, Auswahlwerte, aktiv | Typwechsel nur, wenn alle Werte passen; Originalwerte bleiben in `contacts.custom_values` |
| `external_identities` | Herkunft eines Kontakts: Quelle (`wiso`) + externe ID (DBINDEX), Originalwerte der letzten Übernahme (`source_values`) | (Quelle, externe ID) eindeutig; Grundlage für Wiederholimport ohne Dubletten und verlustfreien Rückexport |
| `import_batches` | ein Importlauf: Profil, Dateiname, SHA-256, Größe, Originaldatei (bis zur Löschung), erkannte Kodierung, BOM, Zeilenende, Datumsformat, Modus, ART-Zuordnung, Zählung, Prüfsumme des Probelaufs, Status (Probelauf/übernommen/verworfen) | Übernahme nur, wenn der Probelauf noch zum Datenbestand passt; Originaldatei löschbar nach Übernahme |
| `import_rows` | Ergebnis je Zeile: Zeilennummer, externe ID, Werte, Aktion, Meldungen, geplante Änderungen, Kontakt | (Lauf, Zeile) eindeutig |

**Einstellungen** (`settings`): `member_numbers` (Nummernkreis: automatisch, Präfix, nächste Nummer, Stellen),
`wiso_art_mapping` (zuletzt verwendete ART-Zuordnung).

**Abweichung vom Entwurf:** Statt getrennter Tabellen `contacts`/`members` und `custom_field_values` stehen
Mitgliedschaftsangaben und Zusatzfeldwerte in `contacts`. Das hält den WISO-Rundlauf einfach (eine Zeile je
Kontakt) und verhindert Mitglieder ohne Kontakt. Bankverbindungen und Mandate (0.4) bekommen eigene Tabellen.

## 3c. Funktionen, Bankverbindungen, Ortsteil (umgesetzt in 0.3.7, Migration 0011)

| Tabelle / Feld | Inhalt | Regeln |
|---|---|---|
| `contacts.district` | Ortsteil (Text, höchstens 200 Zeichen) | erscheint in Rechnungsanschrift und Momentaufnahme hinter dem Ort |
| `member_functions` | Funktionen im Verein: Bezeichnung, aktiv, Reihenfolge, `version` | Bezeichnung eindeutig ohne Groß-/Kleinschreibung; löschbar nur, wenn nicht zugeordnet |
| `contact_functions` | Funktion je Kontakt mit `valid_from`/`valid_to` (beides freiwillig), `version` | bis nicht vor von (Check); mehrere je Kontakt, auch dieselbe Funktion in verschiedenen Zeiträumen; Änderungen in `member_status_history` |
| `member_bank_accounts` | `iban_encrypted` (AES-256-GCM, Kontext je Datensatz), `iban_masked`, `iban_hmac` (Abgleich ohne Entschlüsselung), BIC, Kontoinhaber, Bank, Gültigkeit, Herkunft (manuell/Import), `version` | IBAN nie im Klartext gespeichert; SEPA-Mandate (0.4) verweisen später auf diese Tabelle |
| `import_batches.options` | Einstellungen des Probelaufs der Mitgliederliste: Zuordnung der Kategorien, Tarif, Datum der ersten Rechnung | Teil der Prüfsumme des Probelaufs; Originaldatei der Mitgliederliste verschlüsselt in `source_data` |

**Profil** in `import_batches.profile`: `wiso_members` (0.2) oder `member_list` (0.3.7). Kontakte aus der
Mitgliederliste tragen in `external_identities` die Quelle `mitgliederliste` mit der Mitgliedsnummer als externer ID.

## 3a. Beiträge und Spenden (umgesetzt in 0.3.0)

```mermaid
erDiagram
  contribution_types ||--o{ contribution_rates : "Betrag ab Datum"
  contribution_types ||--o{ member_contributions : Zuordnungen
  contacts ||--o{ member_contributions : "Mitglied"
  contacts ||--o{ member_contributions : "Zahler (optional)"
  payment_terms ||--o{ member_contributions : ""
  text_templates ||--o{ member_contributions : ""
  member_contributions ||--o| member_contributions : "Vorgänger (Ändern ab)"
```

| Tabelle | Inhalt | Regeln |
|---|---|---|
| `contribution_types` | Pool: Bezeichnung, Art (Beitrag/Spende), Beschreibung, Intervall-Vorgabe, Ausschlussgruppe, Vorgaben für Zahlungsart und Textbaustein, aktiv; ab 0.3.2 (Migration 0005, B-4) Abrechnungsgrundlage `billing_basis` (`individual`/`fiscal_year`), Regel `proration` (`none`, `month_started`, `month_following`, `quarter_started`, `half_started`, `day`), `free_last_months` (1–11), `prorate_additional` | anteilige Regel und `free_last_months` nur bei `fiscal_year` (Check-Constraint); bestehende Einträge `individual`/`none`; Name eindeutig (ohne Groß-/Kleinschreibung); zugeordnete Einträge nicht löschbar |
| `contribution_rates` | Betrag (`numeric(12,2)`) ab `valid_from` | (Eintrag, `valid_from`) eindeutig; Betrag ≥ 0; keine rückwirkenden neuen Versionen, nur künftige löschbar (Dienst) |
| `payment_terms` | Bezeichnung, Zahlungsweise (Überweisung/bar), Zahlungsziel in Tagen, Standard, aktiv | höchstens ein Standard (Teilindex) |
| `text_templates` | Titel, Positionsbezeichnung, Einleitung, Zahlungshinweis, Schluss; Standard, aktiv | höchstens ein Standard; nur bekannte Platzhalter (Dienst) |
| `member_contributions` | Kontakt, Pooleintrag, zzgl. Betrag, Intervall, gültig von/bis, nächste Rechnung, Ankertag, Zahler, Zahlungsart, Textbaustein, Notiz, Begründung einer Überschneidung, Vorgänger, `version` | Exclusion-Constraint `ex_member_contributions_no_overlap`: (Kontakt, Pooleintrag, `daterange(von, bis, '[]')`) überschneidet sich nicht (Erweiterung `btree_gist`); bis ≥ von; nächste Rechnung ≥ von; Zahler ≠ Kontakt; Ausschlussgruppen mit Begründung (Dienst, unter Zeilensperre des Kontakts) |

Startdaten der Migration: Zahlungsart „Überweisung 30 Tage“ (Standard) und Textbaustein „Standard“, beide änderbar.

## 3b. Rechnungsentwürfe (umgesetzt in 0.3.1, Migration 0004)

| Tabelle | Wesentliche Spalten | Regeln |
|---|---|---|
| `invoices` | Zuordnung, Mitglied, Empfänger (Zahler oder Mitglied), Pooleintrag, Intervall, Zeitraum von/bis, Rechnungsdatum (= Zeitraumbeginn), Fälligkeit, Betrag des Pooleintrags, zzgl. Betrag, Summe, Zahlungsart, Textbaustein, Status (`draft`/`approved`/`discarded`), Herkunft (`automatic`/`manual`), erstellt/freigegeben/verworfen mit Person und Zeit, Grund des Verwerfens, `version` | **partieller Unique-Index `uq_invoices_assignment_period`** auf (Zuordnung, Zeitraumbeginn) für alle nicht verworfenen Rechnungen (Schutz gegen Doppelabrechnung, AT-03); Summe = Betrag + zzgl. Betrag; Beträge ≥ 0 (`numeric(12,2)`); verworfen nur mit Grund; freigegeben nur mit Zeitpunkt; alle Fremdschlüssel `RESTRICT` (Zuordnungen und Kontakte mit Rechnungen lassen sich nicht löschen) |

Die Rechnung hält ihre Beträge selbst fest; spätere Änderungen an Pool oder Zuordnung wirken nur über „Neu berechnen“
eines Entwurfs.

**Festschreibung und Storno (umgesetzt in 0.3.3, Migration 0007; Festlegungen S-1, S-3, B-14):**

| Tabelle / Spalten | Inhalt | Regeln |
|---|---|---|
| `invoices`: `document_type` (`contribution_invoice`, ab 0.3.5 `invoice`), `number`, `issue_date`, `finalized_at`, `finalized_by`, `payment_reference`, `recipient_snapshot`, `issuer_snapshot`, `text_snapshot` (JSONB); Status zusätzlich `finalized`/`cancelled` | Nummer, Rechnungsdatum, Verwendungszweck und Momentaufnahme von Empfänger, Verein (mit Bankverbindung) und gerenderten Texten | Nummer eindeutig; Check `finalized_complete`: festgeschrieben bzw. storniert ⇔ Nummer gesetzt, dann alle Angaben vollständig. **Trigger `invoices_protect_finalized`:** Eine Rechnung mit Nummer ist unveränderlich (Beträge, Zeitraum, Bezüge, Snapshots) und nicht löschbar; erlaubt ist nur der Statuswechsel `finalized` → `cancelled`. Der Unique-Index `uq_invoices_assignment_period` gilt für alle nicht verworfenen und nicht stornierten Rechnungen |
| `number_counters` | (Dokumenttyp, Jahr) → nächste laufende Nummer | Vergabe unter Zeilensperre in der Transaktion der Festschreibung: lückenlos, ein Abbruch gibt die Nummer zurück (keine Datenbank-Sequenz) |
| `invoice_cancellations` | Rechnung (eindeutig), eigene Nummer, Datum, Grund, stornierter Betrag (> 0), erneut abrechnen ja/nein, Person und Zeit | **Trigger `invoice_cancellations_immutable`:** weder änderbar noch löschbar |

**Briefpapier und PDF (umgesetzt in 0.3.3, Migration 0008; Festlegungen S-4, B-14):**

| Tabelle / Spalten | Inhalt | Regeln |
|---|---|---|
| `letterheads` | Dateiname, PDF (`bytea`), SHA-256, Seitenzahl (1 oder 2), aktiv, Person und Zeit des Hochladens | höchstens ein aktives (Teilindex `uq_letterheads_active`); **Trigger `letterheads_protect`:** nicht löschbar, Inhalt unveränderlich, nur „aktiv“ darf wechseln |
| `rendered_documents` | Rechnung, Art (`invoice`/`cancellation`), Nummer, PDF (`bytea`), SHA-256, Zeit | eindeutig je Rechnung und Art; **Trigger `rendered_documents_immutable`:** weder änderbar noch löschbar; Fremdschlüssel `RESTRICT` |
| `invoice_cancellations.layout_snapshot` (JSONB) | Überschrift, Absender und Briefpapier mit Rändern zum Zeitpunkt des Stornos | wie die übrige Storno-Zeile unveränderlich |

Die Momentaufnahme der Rechnung enthält in `issuer_snapshot.layout` die Kennung des Briefpapiers und die Ränder zum
Zeitpunkt der Festschreibung. Ränder und Optionen liegen in `settings` (Schlüssel `document_layout`).

Format und Überschrift je Dokumenttyp liegen in `settings` (Schlüssel `document_numbers`, sys → Vereinseinstellungen),
die Bankverbindung des Vereins in `settings` (Schlüssel `organization`). Positionen (`invoice_lines`) folgen mit den
Erlösen (0.3.5).

Versand ab 0.3.4 (Migration 0009, Festlegung B-13):

| Tabelle | Inhalt | Regeln |
|---|---|---|
| `invoice_deliveries` | Rechnung, Art (`invoice`/`cancellation`), laufende Nummer des Versands, Kanal (`email`/`print`), Zustand (`pending`, `queued`, `print_open`, `printed`, `withdrawn`, `failed`), E-Mail-Adresse zum Zeitpunkt des Anstoßens, Grund für die Druckliste, Verweis auf die E-Mail in der Outbox, Fehler, Zeiten und Personen (angestoßen, vorbereitet, gedruckt, zurückgenommen) | höchstens ein Erstversand je Dokument (eindeutiger Index auf Rechnung, Art, Nummer); `queued` nur mit E-Mail, `printed` nur mit Zeitpunkt; **Trigger `invoice_deliveries_protect`:** nie löschbar, Bezug, Kanal und Adresse unveränderlich, nur der Zustand schreitet fort |
| `email_attachments` | Anhang einer E-Mail der zentralen Outbox: Dateiname, Medientyp, Inhalt (`bytea`), Reihenfolge | gehört zur Nachricht (`CASCADE`); **Trigger `email_attachments_immutable`:** nicht änderbar |

Der Versandstand an der Rechnung ergibt sich aus `invoice_deliveries` und, bei E-Mail, aus dem Zustand der Nachricht in
`email_messages` (ausstehend, übergeben, fehlgeschlagen). Ein zurückgenommener oder gescheiterter Versand zählt nicht:
Das Dokument gilt dann wieder als „noch zu versenden“. Ein Storno gilt als zu versenden, wenn die Rechnung selbst per
E-Mail hinausging oder als gedruckt markiert wurde.

Ab 0.3.2 (Migration 0005): `share_numerator`, `share_denominator`, `share_unit` (`month`/`day`) halten bei anteiliger
Berechnung nach Geschäftsjahr den angewandten Anteil fest; Betrag und zzgl. Betrag sind dann die anteiligen Werte
(Summe = Betrag + zzgl. Betrag gilt weiter). Alle drei leer = voller Betrag; sonst 0 ≤ Zähler < Nenner.

Ab 0.3.2 (Migration 0006, B-11): `recalculated_by` (Person, die den Entwurf zuletzt neu berechnet hat, `SET NULL`
beim Löschen des Kontos). Zusammen mit `created_by` (bei Herkunft „manual“) und `updated_by` der Zuordnung bestimmt
es, wer bei eingeschaltetem Vier-Augen-Prinzip nicht freigeben darf. Die Einstellung selbst steht in `settings`,
Schlüssel `billing` (`four_eyes`, Voreinstellung `false`; `billing_start`, Abrechnungsbeginn nach B-15, Voreinstellung leer).

Ab 0.3.5 (Migration 0010, Festlegungen S-1 und S-2): **Erlöse und Rechnungen über Erlöse.**

| Tabelle / Feld | Inhalt | Regeln |
|---|---|---|
| `revenue_items` | Bezeichnung, Beschreibung, Mengeneinheit, Einzelpreis **netto** (`numeric(12,2)`), Steuerkategorie (`S` Umsatzsteuer, `E` steuerbefreit, `O` nicht steuerbar), Steuersatz (`numeric(5,2)`), Hinweis, aktiv, erstellt/geändert, `version` | Bezeichnung eindeutig ohne Groß-/Kleinschreibung; Check `tax_consistent`: `S` mit Satz zwischen 0 und 100 (ausschließlich 0) und ohne Hinweis, `E`/`O` mit Satz 0 und Pflichthinweis; nur löschbar, solange keine Position darauf verweist |
| `invoice_lines` | Rechnung, Position, Erlös, Bezeichnung, Beschreibung, Menge (`numeric(10,3)` > 0), Einheit, Einzelpreis netto, Positionsbetrag netto, Steuerkategorie, Steuersatz, Hinweis (Kopie aus dem Erlös) | Position je Rechnung eindeutig; Erlös `RESTRICT`; **Trigger `invoice_lines_protect_finalized`:** Positionen einer Rechnung mit Nummer lassen sich weder anlegen, ändern noch löschen |
| `invoices`: `tax_total`, `tax_summary` (JSONB: Kategorie, Satz, Netto, Steuer, Hinweis je Gruppe), `draft_texts` (JSONB: Betreff, Einleitung, Schluss, Zahlungshinweis) | Steuerausweis und Texte der Rechnung über Erlöse | Check `total_sum`: Summe = Betrag + zzgl. Betrag + Steuer; `tax_total ≥ 0`. Check `document_kind`: Beitragsrechnung ⇔ Zuordnung, Pooleintrag und Intervall gesetzt, Steuer 0; Rechnung über Erlöse ⇔ diese drei leer, kein zzgl. Betrag und Anteil, Steuerausweis vorhanden, Kontakt = Empfänger, Herkunft „manual“. Der Schutz-Trigger sperrt nach der Festschreibung zusätzlich Steuer, Steuerausweis und Texte |

Berechnung (EN 16931): Positionsbetrag = Menge × Einzelpreis, kaufmännisch auf Cent gerundet; Steuer je Gruppe
(Kategorie, Satz, Hinweis) = Summe der Positionsbeträge × Satz, einmal auf Cent gerundet; `base_amount` = Summe netto.
Bei Rechnungen über Erlöse bedeutet `period_start`/`period_end` Leistungsdatum bzw. -zeitraum.

## 3d. E-Rechnung (umgesetzt in 0.3.8, Migration 0012)

| Tabelle / Feld | Inhalt | Regeln |
|---|---|---|
| `contacts`: `einvoice_format`, `einvoice_buyer_reference`, `einvoice_email` | Vorgabe je Kontakt: `xrechnung`, `zugferd` oder leer; Käuferreferenz/Leitweg-ID; Empfangsadresse | Check auf die zwei Formate |
| `invoices`: `einvoice_format`, `buyer_reference`, `einvoice_email` | Kopie der Vorgabe in die Rechnung, im Entwurf änderbar | Check `einvoice_revenue_only`: nur bei Dokumenttyp „Rechnung“; nach der Festschreibung durch den Trigger `invoices_protect_finalized` gesperrt |
| `einvoice_documents` | Rechnung, Art (`invoice` = Rechnung, `cancellation` = Gutschrift zum Storno), Format, Nummer, XML, SHA-256, Prüfbericht der KoSIT, Name und Version des Prüfwerkzeugs, Zeitpunkt, Person | je Rechnung und Art eindeutig; Rechnung `RESTRICT`; **Trigger `einvoice_documents_immutable`:** weder änderbar noch löschbar |

## 3e. Konten, Kassenbuch und offene Posten (umgesetzt in 0.4.0, Migration 0014)

Konzept und Festlegungen K-1 bis K-8: `KONZEPT_PHASE_0.4.md`. Statt der geplanten Tabellen `bank_accounts` und
`bank_transactions` heißen die Tabellen `finance_accounts` und `account_transactions`, weil sie auch die Kasse abbilden.

| Tabelle | Inhalt | Regeln |
|---|---|---|
| `finance_accounts` | Art (`bank`, `cash`), Bezeichnung, IBAN, BIC, Bank, Kontoinhaber, Währung, Anfangssaldo, Anfangsdatum, aktiv, Notiz, Version | Währung nur EUR (K-8); IBAN genau bei Bankkonten, per Prüfziffer geprüft, eindeutig; Bezeichnung eindeutig (ohne Groß-/Kleinschreibung); Art nach der ersten Buchung fest |
| `account_transactions` | Konto, Buchungs- und Wertstellungsdatum, Betrag mit Vorzeichen (≠ 0), Gegenseite, Verwendungszweck, Quelle (0.4.0 nur `manual`), Bezug auf die stornierte Buchung mit Grund | **Trigger `account_transactions_immutable`:** weder änderbar noch löschbar (nur `created_by` darf beim Löschen eines Benutzers leer werden); höchstens ein Storno je Buchung (eindeutiger Index) |
| `payment_allocations` | Umsatz, Rechnung, Betrag (> 0), Notiz, angelegt; gelöst am/von/Grund | Summe je Umsatz ≤ Betrag des Umsatzes, Summe je Rechnung (mit Ausgleichen) ≤ Rechnungsbetrag, geprüft unter Zeilensperre; **Trigger `payment_allocations_protect`:** nur einmal lösbar, nicht löschbar |
| `receivable_settlements` | Rechnung, Art (`external_payment`, `waiver`, `write_off`), Betrag, Datum, Begründung; zurückgenommen am/von/Grund | **Trigger `receivable_settlements_protect`:** nur einmal zurücknehmbar, nicht löschbar |

Der Zahlungsstatus einer festgeschriebenen Rechnung wird nicht gespeichert, sondern aus den aktiven Zuordnungen und
Ausgleichen berechnet (offen, teilweise bezahlt, ausgeglichen; überfällig nach Fälligkeitsdatum). Eine Rechnung mit
aktiven Zuordnungen oder Ausgleichen lässt sich nicht stornieren (K-5).

## 3f. Kontoauszug-Import (umgesetzt in 0.4.1, Migration 0015)

| Tabelle / Spalte | Inhalt | Regeln |
|---|---|---|
| `statement_imports` | Konto, Format (`camt.053`, `camt.052`, `camt.054`, `mt940`, `csv`), Dateiname, SHA-256, Größe, Originaldatei, Status (`analyzed`, `applied`, `discarded`), CSV-Zuordnung, Zusammenfassung (Zählung, Fehler, Hinweise, Salden laut Datei, Zeitraum), angelegt/übernommen/verworfen am/von, Version | Originaldatei bleibt bis zum Verwerfen erhalten (Check `source_kept`); eine Übernahme nur aus dem Status `analyzed` mit aktueller Version |
| `statement_import_rows` | Import, laufende Nummer, gelesene Werte (JSON), Ergebnis (`new`, `duplicate`, `possible_duplicate`, `pending`, `outside`, `error`), Meldungen, „trotzdem übernehmen“, entstandener Umsatz | beim Verwerfen gelöscht; beim Löschen des Imports mitgelöscht |
| `account_transactions` (neu) | Quelle `import`, Import, Buchungstext, Gegen-IBAN, Gegen-BIC, Bankreferenz, End-to-End-Referenz, Mandatsreferenz, Fingerabdruck | Check `import_source`: Quelle `import` genau dann, wenn ein Import gesetzt ist; Bankreferenz je Konto eindeutig (Teilindex `uq_account_transactions_bank_reference`); unveränderlich wie alle Buchungen (Trigger aus 0.4.0) |
| `finance_accounts.csv_profile` | zuletzt übernommene CSV-Spaltenzuordnung des Kontos (JSON) | Vorschlag für den nächsten CSV-Import |

**Dubletten:** Bankreferenz (CAMT `AcctSvcrRef`, bei aufgeteilten Sammelbuchungen mit laufender Nummer; CSV-Spalte
„Bankreferenz“) → sichere Dublette. Sonst Fingerabdruck SHA-256 aus Buchungstag, Betrag, Gegen-IBAN und
normalisiertem Verwendungszweck bzw. Buchungstag und Betrag → vermutliche Dublette. Gezählt wird je Vorkommen: Zwei
gleiche Umsätze in der Datei gelten nur dann als Dublette, wenn es auf dem Konto ebenfalls zwei gibt.

## 3g. SEPA-Lastschrift (umgesetzt in 0.4.2, Migration 0016)

| Tabelle / Spalte | Inhalt | Regeln |
|---|---|---|
| `sepa_mandates` | Kontakt, Bankverbindung (`member_bank_accounts`), Referenz, Art (`recurring`, `one_off`), Datum der Unterschrift, Gläubiger-ID, Nachweis, Notiz, letzte Nutzung, Zahl der Einzüge, Änderung offen (ursprüngliche IBAN verschlüsselt, ursprüngliche Gläubiger-ID), Widerruf (Datum, Zeitpunkt, Person, Grund), angelegt/geändert, Version | Referenz eindeutig und im SEPA-Zeichensatz (Check `reference_format`, höchstens 35 Zeichen); Widerruf vollständig oder gar nicht; Kontakt und Bankverbindung `RESTRICT` (Bankverbindung mit Mandat nicht löschbar) |
| `direct_debit_batches` | Vereinskonto, Einzugstag, Status (`prepared`, `approved`, `exported`, `booked`, `cancelled`), Notiz, Nachrichten-ID, Kontrollsumme, Anzahl, Dateiname, SHA-256, Datei (verschlüsselt), Sammelgutschrift, angelegt/freigegeben/exportiert/verbucht/verworfen am/von, vorbereitet von, Grund des Verwerfens, Version | nach dem Export ist die Datei Pflicht (Check `file_after_export`); Datei, Prüfsumme und Nachrichten-ID unveränderlich (Trigger `trg_direct_debit_file_immutable`) |
| `direct_debit_items` | Stapel, Rechnung, Mandat, Betrag, Ende-zu-Ende-Referenz, Verwendungszweck, Zahlername, IBAN gekürzt, Status (`pending`, `paid`, `returned`, `cancelled`), Gutschrift, Zuordnung, Rückgabe (Zeitpunkt, Person, Grund-Code, Notiz, Rückbuchung) | Betrag > 0; Ende-zu-Ende-Referenz eindeutig; je Rechnung höchstens eine offene oder bezahlte Position (Teilindex) |
| `transaction_offsets` | Gutschrift, Rückbuchung, Betrag, Position, angelegt von | Rückbuchung nur einmal; Verrechnung zählt bei der Zuordnung wie eine Zuordnung, damit die Rückbuchung keine offene Zahlung wird |
| `payment_terms.method` | zusätzlich `direct_debit` | Check `method` neu angelegt |
| Abrechnungseinstellungen (`settings`) | `debit_four_eyes`, `prenotification_days` (1–30, Voreinstellung 5) | Änderung mit `billing.settings`, Audit `billing.settings_changed` |

Die Rechnung hält bei Lastschrift in ihrer Momentaufnahme Mandatsreferenz, Gläubiger-ID und gekürzte IBAN fest.

## 3h. Umbuchungen zwischen Vereinskonten (umgesetzt in 0.4.3, Migration 0017)

| Tabelle | Inhalt | Regeln |
|---|---|---|
| `account_transfers` | Ausgangsbuchung, Eingangsbuchung (`account_transactions`), Notiz, angelegt am/von, gelöst am/von, Grund des Lösens | beide Buchungen verschieden (Check `distinct_transactions`); Lösen vollständig oder gar nicht (Check `release_complete`); je Buchung höchstens eine aktive Umbuchung (Teilindizes `uq_account_transfers_out` und `uq_account_transfers_in` mit `released_at IS NULL`); wird gelöst statt gelöscht |

Zuordnungsvorschläge (0.4.3) werden nicht gespeichert, sondern bei jedem Abruf aus offenen Rechnungen, Umsätzen,
Bankverbindungen (Abgleich über `iban_hmac`) und Mandaten berechnet; übernommene Vorschläge sind gewöhnliche
`payment_allocations` mit Audit-Eintrag.

## 3i. Bankzugänge und Abruf (umgesetzt in 0.4.4, Migration 0018)

| Tabelle | Inhalt | Regeln |
|---|---|---|
| `bank_connections` | Person (`user_id`), Bezeichnung, Adapter (`simulation`, ab 0.9.1 `fints` mit `fints_bank_id`, gewähltes und gemeldete TAN-Medien `tan_medium`/`tan_media`, Dialogstand ohne PIN verschlüsselt `client_state`), Bankleitzahl, Anmeldename verschlüsselt (`login_encrypted`) und gekürzt (`login_hint`), gewähltes und gemeldete TAN-Verfahren, Status (`created`, `synchronized`, `locked`), Zähler falscher PINs, letzte Synchronisierung | gehört genau einer Person (wird mit ihr gelöscht); keine PIN, keine TAN |
| `bank_connection_accounts` | Konten der Bank je Zugang: IBAN, Name, Währung, verknüpftes Vereinskonto (`finance_account_id`) | je Zugang jede IBAN einmal (`uq_bank_connection_accounts_iban`) |
| `bank_sync_runs` | Vorgang: Art (`sync`, `statement`), Zustand (`tan_required`, `completed`, `failed`, `cancelled`, `expired`), Simulation ja/nein, Vereinskonto und Zeitraum, Hinweistext der Freigabe, entkoppelt ja/nein, verschlüsselter Zwischenstand, Ablaufzeit, Zahl der Prüfungen, erzeugter Kontoauszug-Import, Fehlertext | Zwischenstand nur solange offen (Check `resume_only_while_open`); Umsatzabruf mit Konto und gültigem Zeitraum (Check `statement_period`); je Zugang höchstens ein offener Vorgang (Teilindex `uq_bank_sync_runs_open`) |

## 3j. Klassifikation und Buchungen (umgesetzt in 0.5.0, Migration 0019)

| Tabelle | Inhalt | Regeln |
|---|---|---|
| `class_categories` | Kategorie: Code, Name, Richtung (`income`, `expense`, `both`), Sortierung, aktiv, gültig von/bis | Code eindeutig (ohne Groß-/Kleinschreibung); verwendete Werte nur deaktivierbar |
| `class_types` | Kosten-/Erlösart: Kategorie, Code, Name, Richtung, Vorgabe für den steuerlichen Bereich (`ideell`, `vermoegen`, `zweck`, `wirtschaft`), Sortierung, aktiv, gültig von/bis | Richtung passt zur Kategorie; verwendete Art lässt sich keiner anderen Kategorie zuordnen |
| `class_purposes` | Verwendung: Art, Code, Name, optional Projekt, Sortierung, aktiv, gültig von/bis | Code je Art eindeutig; gebuchte Verwendung behält Art und Projekt |
| `projects` | Projekt: Code, Name, Förderprojekt ja/nein, Laufzeit, Beschreibung, Sortierung, aktiv | Code eindeutig; Förderangaben folgen mit 0.5.4 |
| `class_name_history` | frühere Codes und Namen je Wert mit Zeitpunkt und Person | wird bei jeder Umbenennung geschrieben |
| `bookings` | Buchung je Umsatz bzw. Kassenbuchung: Status (`open`, `partial`, `complete`), eigener Buchungstext, Version | höchstens eine je Umsatz (`uq_bookings_transaction`); neutrale Umsätze (Umbuchung, Storno) erhalten keine Teilpositionen |
| `booking_splits` | Teilposition: Position, Betrag mit dem Vorzeichen des Umsatzes, Kategorie, Art, Verwendung, Projekt, steuerlicher Bereich, Kommentar | Betrag ≠ 0; Summe höchstens der Umsatz (Prüfung im Dienst); Kombination Kategorie → Art → Verwendung, Richtung, Gültigkeit und Aktivstatus serverseitig geprüft |

## 3k. Festschreiben, Korrektur und Periodenabschluss (umgesetzt in 0.5.1, Migration 0020)

| Tabelle | Inhalt | Regeln |
|---|---|---|
| `bookings` (erweitert) | festgeschrieben am/von, Belegnummer, ersetzt Buchung (`replaces_id`), ersetzt am/von, Korrekturgrund | höchstens eine **aktive** (nicht ersetzte) Buchung je Umsatz; festgeschrieben nur vollständig zugeordnet und mit Belegnummer; Belegnummer eindeutig; Trigger `bookings_protect`: festgeschriebene Buchung nur einmal als ersetzt markierbar, sonst unveränderlich und nicht löschbar |
| `booking_splits` (erweitert) | Herkunft (`manual`, `invoice`), Rechnung | Trigger `booking_splits_protect`: Teilpositionen festgeschriebener Buchungen unveränderlich |
| `finance_accounts` (erweitert) | Kürzel für die Belegnummer (A–Z, 0–9, bis 12 Zeichen) | eindeutig; Migration belegt es aus der Kontoart; nach dem ersten Beleg unveränderlich (Dienst) |
| `class_defaults` | Vorgabe-Klassifikation je Pooleintrag (`pool`), zzgl. Betrag (`pool_extra`) und Erlös (`revenue`) | eindeutig je Objekt; Kombination und Richtung (Einnahme) geprüft |
| `receipt_counters` | letzte Belegnummer je Konto und Geschäftsjahr | Vergabe unter Zeilensperre, lückenlos |
| `period_locks` | abgeschlossener Zeitraum: von, bis, Jahresabschluss ja/nein, Salden je Konto (JSON), Bemerkung, abgeschlossen am/von, wiedergeöffnet am/von mit Grund, Version | keine Überschneidung aktiver Abschlüsse (Dienst); Wiederöffnen nur mit Grund (Check) |

## 3l. Belege (umgesetzt in 0.5.2, Migration 0021)

| Tabelle | Inhalt | Regeln |
|---|---|---|
| `documents` | Beleg: Art (Rechnung, Lieferschein, Kontoauszug, Zahlungsnachweis, Förderbescheid, Sonstiges), Nummer, Datum, Aussteller, Beschreibung, Betrag laut Beleg, Dateiname, erkannte Dateiart und MIME-Typ, Größe, SHA-256, Ablageort, Zeitpunkt der Virenprüfung, erkannte E-Rechnung (UBL, CII); beim Kontoauszug Konto, Auszugsnummer, Zeitraum, Salden; Aufbewahren bis; erstmals verknüpft am; verworfen am/von mit Grund; Version | Datei verschlüsselt in der Dokumentablage (`<2 Zeichen>/<id>.bin`, AES-256-GCM, Kontext = Beleg-ID); Prüfsumme eindeutig unter nicht verworfenen Belegen; Kontoauszug nur mit Konto und Zeitraum (Check); Trigger `documents_protect`: Datei-Angaben unveränderlich, Löschen verboten |
| `document_links` | Beleg ↔ Umsatz bzw. Kassenbuchung, optional Teilposition (Nummer), Herkunft (`manual`, `statement`) | je Beleg und Umsatz höchstens einmal |
| `receipt_exemptions` | „Beleg nicht nötig“ je Umsatz mit Grund | ein Eintrag je Umsatz |

## 3m. Auswertungen (0.5.3, keine Migration)

Auswertungen, interne Umsatzübersicht, Kassenbericht und Kassenprüfungsexport werden bei jedem Aufruf aus den
vorhandenen Tabellen berechnet (`account_transactions`, Buchungen und Teilpositionen, Klassifikation, `documents`,
`period_locks`, angewendete `statement_imports` für Kontoauszug-Zeiträume und -Salden). Es gibt keine neuen Tabellen und
keine gespeicherten Berichte; jeder Download steht im Audit-Protokoll (`reports.exported`).

## 3n. Förderprojekte (0.5.4, Migration 0022)

| Tabelle / Spalte | Inhalt |
|---|---|
| `projects` (ergänzt) | `funder` (Fördergeber), `file_reference` (Aktenzeichen/Bescheid), `budget` und `own_share` (`numeric(12,2)`, je ≥ 0, Prüfbedingungen `ck_projects_budget`, `ck_projects_own_share`), `report_date` (Stichtag des Verwendungsnachweises), `retain_until` (Aufbewahren bis, OE-15; Auswertung erst mit der Löschliste), `funding_note`. Alle Spalten optional; Pflicht sind Fördergeber und Budget erst beim Speichern der Förderangaben eines Förderprojekts. |
| `project_eligibilities` | förderfähige Kosten als Prüfhilfe: je Zeile entweder eine Kosten-/Erlösart (`type_id`) oder eine Verwendung (`purpose_id`), nie beides (Prüfbedingung); eindeutig je Projekt; Löschen des Projekts löscht die Zeilen, Klassifikationswerte sind geschützt (`RESTRICT`). |
| `project_documents` | Projektunterlagen (Förderbescheid, Antrag, Schriftwechsel): Verweis Projekt ↔ Beleg (`documents`), eindeutig je Paar, mit Zeitpunkt und Person. Die Datei selbst liegt wie jeder Beleg verschlüsselt in der Dokumentablage. |
| `documents.redacted_of_id` | geschwärzte Kopie: Verweis auf das Original (`RESTRICT`, Index `ix_documents_redacted_of`). Der Trigger `documents_protect` schützt den Verweis wie die Dateifelder vor Änderungen. Kopien werden nie mit Umsätzen verknüpft. |

Übersicht und Nachweispaket werden bei jedem Abruf aus den Teilpositionen mit `project_id`, den verknüpften Belegen und
Kontoauszügen, den Befreiungen „Beleg nicht nötig“ und den Periodenabschlüssen berechnet und nicht gespeichert; jeder
Download steht im Audit-Protokoll (`reports.exported`, `report: funding`). Die Migration verändert keine bestehenden
Daten.

## 3o. Löschliste und Anonymisierung (0.5.5, Migration 0023)

| Tabelle / Spalte | Inhalt |
|---|---|
| `deletion_requests` | Vorschlag, Freigabe oder Zurückstellung eines Falls: `kind` (`contact` \| `bank_account`), `status` (`proposed` \| `executed` \| `deferred`), `contact_id` und bei Bankdaten `bank_account_id` (je `RESTRICT`), `due_on`, Vorschlag (`proposed_at`, `proposed_by`, `proposal_note`), Freigabe (`approved_by`, `executed_at`, `result` als Zähler ohne Inhalte), Zurückstellung (`decided_at`, `decided_by`, `decision_reason`, `deferred_until`), `version`. Prüfbedingungen: Bankfall mit Bankverbindung, vollständige Ausführung bzw. Zurückstellung, **`approved_by <> proposed_by`** (Vier-Augen-Prinzip in der Datenbank). Höchstens ein offener Vorschlag je Person bzw. Bankverbindung (Teilindizes `uq_deletion_requests_open_contact`, `uq_deletion_requests_open_bank`) |
| `contacts.anonymized_at`, `anonymized_by` | Zeitpunkt und Person der Anonymisierung; anonymisierte Kontakte sind archiviert und nicht wiederherstellbar |
| `member_bank_accounts.erased_at`, `erased_by` | Bankdaten gelöscht; `iban_encrypted`, `iban_masked`, `iban_hmac` sind dann leer, ebenso BIC, Kontoinhaber und Bank (Prüfbedingungen `ck_member_bank_accounts_iban_present`, `ck_member_bank_accounts_erased_empty`) |
| `sepa_mandates.erased_at` | Mandatsangaben geleert (Nachweis, Notiz, frühere IBAN und Gläubiger-ID); Referenz, Unterschriftsdatum und Nutzung bleiben |

Fälligkeit und Sperrgründe werden bei jedem Aufruf berechnet und nicht gespeichert (Q-2 bis Q-4). Die Auskunft nach
Art. 15 DSGVO wird bei jedem Abruf aus den gespeicherten Daten erzeugt und nicht abgelegt. Die Migration verändert
keine bestehenden Daten.

## 3p. Mitgliederportal, Grundgerüst (0.6.0, Migration 0024)

| Tabelle | Inhalt |
|---|---|
| `legal_documents` | Rechtstexte in Fassungen: `kind` (`satzung` \| `beitragsordnung` \| `datenschutz`), `version_label`, `valid_from`, `filename`, `content` (PDF, öffentlich, unverschlüsselt), `size_bytes`, `sha256`, `created_at/by`; Zurückziehen (`withdrawn_at/by`, `withdrawn_reason`, Prüfbedingung: Grund Pflicht). Gültig ist die Fassung mit dem spätesten `valid_from` bis heute (T-3) |
| `portal_verifications` | E-Mail-Bestätigungen und Einmallinks: `purpose` (`application` \| `change`), `token_hash` (SHA-256, eindeutig), `email_hmac`, `subject_id` (Antrag bzw. Mitglied ab 0.6.1/0.6.2), `expires_at`, `used_at`; nach Ablauf + 7 Tagen gelöscht |
| `portal_rate_events` | Zählereignisse der Anfragebegrenzung: `action`, `key_hmac` (HMAC von IP bzw. E-Mail, kein Klartext), `created_at`; nach 2 Tagen gelöscht |
| `settings` (Schlüssel `portal`) | Schalter, Begrüßung, Ergänzung zum Impressum, Sammelpostfach, Grenzwerte |

Die Migration ergänzt die Rechte `system.portal.read` und `system.portal.manage` in der Rolle „Systemadministration“
und verändert keine bestehenden Daten.

## 3q. Aufnahmeanträge (0.6.1, Migration 0025)

| Tabelle | Inhalt |
|---|---|
| `membership_applications` | Antrag aus dem Portal: `reference` (A- und 8 Zeichen, eindeutig), `status` (`unconfirmed` \| `received` \| `in_review` \| `question` \| `accepted` \| `rejected` \| `withdrawn`), `kind` (`person` \| `organization`), Anrede, Titel, Vor- und Nachname bzw. Name der Organisation, `contact_person`, `birth_date`, Anschrift mit Ortsteil, `email`, `phone`, `remark`; `guardian_name/email` (Minderjährige); `contribution_type_id` (RESTRICT), `additional_amount` (numeric, ≥ 0), `payment_method` (`transfer` \| `direct_debit`), `iban_encrypted` (Master-Key, Kontext je Antrag) und `iban_masked` – Prüfbedingung: IBAN genau bei Lastschrift; `account_holder`, `desired_entry`; Nachweis (`proof_storage_key`, Dateiname, Art, Größe, `proof_sha256`; Datei verschlüsselt unter `antraege/`); `acknowledgements` (JSONB: Art, Fassung, Prüfsumme der bestätigten Rechtstexte), `acknowledged_at`; `created_at`, `confirmed_at` (Pflicht außer bei `unconfirmed`), `decided_at/by`, `decision_note`, `contact_id` (RESTRICT, Pflicht bei `accepted`), `version` |
| `application_events` | Verlauf je Antrag: `kind` (`submitted`, `confirmed`, `review`, `question`, `answer`, `accepted`, `rejected`, `withdrawn`, `proof_viewed`), `text` (Rückfrage, Antwort, Mitteilung), `created_at`, `created_by` (leer bei Antragsteller und System); wird mit dem Antrag gelöscht |
| `contribution_types` | neu `portal_offered` und `portal_proof` (beide voreingestellt `false`) |
| `portal_verifications` | `purpose` zusätzlich `question` (Antwortlink einer Rückfrage) |

Die Migration ändert keine bestehenden Daten; bestehende Pooleinträge sind im Portal nicht angeboten.

## 3r. Beitragsänderungen und Anträge in der Löschliste (0.6.2, Migration 0026)

| Tabelle | Inhalt |
|---|---|
| `contribution_change_requests` | Antrag eines Mitglieds aus dem Portal: `reference` (B- und 8 Zeichen, eindeutig), `status` (`received` \| `in_review` \| `question` \| `approved` \| `rejected` \| `withdrawn`), `contact_id` (RESTRICT), `assignment_id` (Zuordnung beim Antrag, SET NULL), `contribution_type_id` (RESTRICT), `additional_amount` (numeric, ≥ 0), `earliest_from`, `desired_from` (≥ `earliest_from`), `remark`, `created_at`, `decided_at/by`, `decision_note`, `effective_from` und `new_assignment_id` (Pflicht bzw. gesetzt bei `approved`), `version`. Höchstens ein offener Antrag je Kontakt (eindeutiger Teilindex) |
| `change_request_events` | Verlauf je Antrag: `kind` (`submitted`, `review`, `question`, `answer`, `approved`, `rejected`, `withdrawn`), `text`, `created_at`, `created_by`; wird mit dem Antrag gelöscht |
| `deletion_requests` | `kind` zusätzlich `application` und `change_request`; neu `application_id` und `change_request_id` (SET NULL: nach der Ausführung leer) und `object_reference` (Referenz des gelöschten Antrags); `contact_id` darf bei Aufnahmeanträgen leer sein. Offene Vorschläge verweisen immer auf ihren Antrag; je Antrag höchstens ein offener Vorgang |
| `portal_verifications` | Zweck `change` (Einmallink zur Beitragsänderung, 30 Minuten) |

Die Migration ändert keine bestehenden Daten.

## 3s. Datenübernahme (0.9.0, Migration 0033)

| Tabelle | Inhalt |
|---|---|
| `reconciliations` | Abstimmungsprotokoll: `title`, `cutoff_date` (Stichtag beim Anlegen), `status` (`draft` \| `submitted` \| `confirmed`), `entries` (WISO-Wert und Begründung je Zeile, JSONB), `free_rows` (freie Zeilen, JSONB), `snapshot` (beim Vorlegen festgehaltene Zeilen mit Werten der Anwendung und Hinweisen), Vorlage, erste und zweite Bestätigung (Zeit, Person; zweite ≠ erste, Prüfregel), `confirmed_names`, Zurückweisung mit Grund, `pdf` mit `pdf_sha256`, `version` (optimistische Sperre). Trigger `reconciliations_protect`: Bestätigte Protokolle unveränderlich (nur Personenverweise dürfen beim Löschen eines Kontos leer werden) und nicht löschbar; vorgelegte nur in Status und Bestätigung änderbar; Löschen nur im Entwurf |
| `settings` | Schlüssel `migration`: Stichtag der Übernahme (`cutoff_date`) |

Werte werden als Zeichenkette mit Dezimalpunkt gespeichert (Anzahl ganzzahlig, Beträge auf den Cent), nie als
Gleitkommazahl. Die Migration ändert keine bestehenden Daten.

## 3t. FinTS-Abruf (0.9.1, Migration 0034)

| Tabelle | Inhalt | Regeln |
|---|---|---|
| `fints_banks` | Bank für FinTS: Name, Bankleitzahl, FinTS-Adresse, aktiv, Abnahme AT-05 bestanden am (`accepted_on`), Notiz | Name eindeutig (ohne Groß-/Kleinschreibung); Bankleitzahl 8 Ziffern, Adresse nur `https://` (Checks); löschen nur ohne Bankzugänge (Fremdschlüssel `RESTRICT`) |
| `bank_connections` | neu: `fints_bank_id`, `tan_medium`, `tan_media` (JSONB), `client_state` (verschlüsselt, ohne PIN) | `adapter = 'fints'` genau dann mit Bank (Check) |
| `bank_sync_runs` | neu: `tan_image`, `tan_image_type` (photoTAN-Grafik), `bank_messages` (JSONB, Rückmeldecodes mit gekürztem Text) | Grafik nur solange offen (Check `image_only_while_open`) |
| `finance_accounts` | neu: `bank_balance`, `bank_balance_date`, `bank_balance_fetched_at` (Kontostand laut Bank beim letzten Abruf, `numeric(12,2)`) | Abweichung wird beim Anzeigen berechnet, nicht gespeichert |
| `settings` | Schlüssel `fints`: Produkt-ID | nur gekürzt angezeigt |

Schalter und Positivliste der Bankserver stehen nicht in der Datenbank, sondern in `.env`
(`VEREIN_BANKING_FINTS`, `VEREIN_FINTS_ALLOWED_HOSTS`). Die Migration ändert keine bestehenden Daten.

## 3u. Löschung von Buchhaltungsunterlagen (0.9.3, Migration 0036)

| Tabelle | Inhalt |
|---|---|
| `invoices`, `account_transactions`, `documents`, `statement_imports`, `direct_debit_batches`, `dunning_letters`, `donations`, `donation_receipts` | neu `purged_at`: Zeitpunkt der Bereinigung nach dem Löschkonzept. Danach sind Dateien, Personenbezug (Namen, Anschriften, IBAN, Verwendungszweck, Buchungstexte, Bemerkungen) und verknüpfte E-Mails gelöscht; Beträge, Daten, Nummern und Klassifikation bleiben. Kontaktverweise (`invoices.contact_id`, `recipient_contact_id`, `dunning_letters.contact_id`, `donations.contact_id`, `donation_receipts.contact_id`) dürfen nur bei bereinigten Zeilen leer sein (Prüfbedingung `contact_or_purged`); die Pflichtdatei von Kontoauszug-Importen, exportierten Lastschriftstapeln, Mahnschreiben und Bestätigungen darf nach der Bereinigung fehlen. Die Schutz-Trigger für festgeschriebene Unterlagen lassen Änderungen nur zu, wenn die Transaktion `verein.retention_purge` setzt (nur die Freigabe in der Löschliste) |
| `deletion_requests` | `kind` zusätzlich `records`; neu `records_year` (Kalenderjahr), Pflicht genau bei `records`, ohne Kontakt; höchstens ein offener Vorgang je Jahr (Teilindex `uq_deletion_requests_open_records`) |

## 4. Fachliches Modell (Entwurf, umgesetzt ab 0.3)

Der Entwurf setzt Pflichtenheft §12 um. Tabellennamen sind vorläufig; jede Phase legt ihre Tabellen mit eigener
Migration an und aktualisiert diesen Abschnitt. `members` steht im Diagramm für `contacts` mit `is_member`.

```mermaid
erDiagram
  contribution_types ||--o{ member_contributions : "Pool (§3a)"
  members ||--o{ member_contributions : Zuordnungen
  members ||--o{ member_bank_accounts : Bankverbindungen
  member_bank_accounts ||--o{ sepa_mandates : Mandate
  member_contributions ||--o{ invoices : "Rechnung je Zeitraum (§3b)"
  invoices ||--o{ invoice_lines : Positionen
  member_contributions ||--o{ invoice_lines : "Periode (eindeutig)"
  bank_accounts ||--o{ bank_transactions : "Originalumsätze"
  banking_connections ||--o{ bank_sync_runs : Abrufe
  bank_transactions ||--o| bookings : Zuordnung
  bookings ||--o{ booking_splits : Teilbeträge
  booking_splits }o--|| purposes : Verwendung
  purposes }o--|| cost_revenue_types : ""
  cost_revenue_types }o--|| categories : ""
  booking_splits }o--o| funding_projects : Projekt
  documents ||--o{ document_links : Verknüpfungen
  invoices ||--o{ payment_allocations : ""
  bank_transactions ||--o{ payment_allocations : ""
  direct_debit_batches ||--o{ direct_debit_items : ""
```

| Bereich | Tabellen | Wichtige Regeln | Phase |
|---|---|---|---|
| Beiträge | umgesetzt in 0.3.0, siehe §3a (Pool statt Tarifversionen) | – | 0.3.0 |
| Abrechnung | `invoices` (Entwürfe umgesetzt in 0.3.1, Festschreibung und Storno in 0.3.3, §3b), `number_counters`, `invoice_cancellations`, `letterheads`, `rendered_documents` (0.3.3), `invoice_lines` (0.3.5) | Eindeutigkeit (Zuordnung, Periode); Nummernvergabe unter Sperre; festgeschriebene Rechnungen unveränderlich, Korrektur per Storno | 0.3 |
| Bank und SEPA | `finance_accounts` (inkl. Kasse als Kontotyp; umgesetzt in 0.4.0, §3e), `banking_connections` (je Person, ohne PIN), `bank_sync_runs`, `bank_transactions` (unverändert, Quelle, Hash), `member_bank_accounts` (0.3.7), `sepa_mandates`, `direct_debit_batches`, `direct_debit_items`, `payment_allocations` (n:m Forderung ↔ Umsatz; umgesetzt in 0.4.0 mit `account_transactions` und `receivable_settlements`) | Bankreferenz je Konto eindeutig; Vormerkungen getrennt; Stapel nie blind wiederholen | 0.4 |
| Buchung und Klassifikation | `categories`, `cost_revenue_types`, `purposes`, `funding_projects`, `bookings`, `booking_splits` (Betrag, Klassifikation, Projekt), `period_locks` | Summe der Teilbeträge = Originalbetrag (Prüfung vor Festschreibung); gültige Kombination Kategorie → Art → Verwendung serverseitig | 0.5 |
| Dokumente | `documents` (Original, Hash, MIME, Größe, Virenstatus), `document_links` (an Buchung, Teilbuchung, Rechnung, Mitglied), `bank_statements`, `statement_transactions` | ein Original, mehrere Verknüpfungen; gebundene Originale nicht löschbar | 0.5 |
| Portal | `portal_identities` (getrennt von `users`), `membership_applications`, `contribution_change_requests` | keine Verbindung zu internen Konten oder Sys | 0.6 |

Fachliche Historie (V-X-03) über `audit_log` plus fachliche Statusgeschichten in den jeweiligen Tabellen.
