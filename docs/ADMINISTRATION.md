# Administration – VAMIREO.verein

| Merkmal | Wert |
|---|---|
| Version | 0.3.1 (Phase 0.3.1 – Rechnungsentwürfe) |
| Stand | 21.12.2026 |
| Umfang | Benutzer, Rollen, Organisation (Vereinsstammdaten, Logo), Verzeichnisdienst und Windows-Anmeldung, E-Mail-Versand, Versandprotokoll, E-Mail-Vorlagen, Einstellungen, Audit-Protokoll, Systeminformationen, Update-Mitteilungen. Fachliche Einstellungen (Rechnungsparameter, Banking, Importprofile, Portal) folgen mit ihren Phasen. |

Alle Verwaltungsseiten liegen im Bereich **sys**. Sichtbar ist nur, wofür die angemeldete Person ein Recht besitzt. Jede Änderung wird auf dem Server geprüft und im Audit-Protokoll festgehalten.

## 0. Bereich „sys“

Oben in der Seitennavigation wechseln Sie zwischen **verein** (Vereinsarbeit) und **sys** (Verwaltung). Gliederung nach der VAMIREO-Systemvorgabe:

| Gruppe | Seiten |
|---|---|
| Benutzer und Rechte | Benutzer, Rollen und Rechte |
| Organisation | Organisation |
| Anbindungen | Verzeichnisdienst (LDAP), E-Mail-Versand, Versandprotokoll, E-Mail-Vorlagen |
| Vereinseinstellungen | Nummern und Zusatzfelder |
| System | Einstellungen, Audit-Protokoll, Systeminformationen |
| Info | Software-Info, Handbuch |

Die Gruppe **Info** sehen alle angemeldeten Personen. Den Reiter **sys** sieht nur, wer mindestens eine Verwaltungsseite öffnen darf. Wer ausschließlich Verwaltungsrechte hat, landet nach der Anmeldung direkt in sys. Die Gruppe **Vereinseinstellungen** enthält die vereinsspezifischen Verwaltungsseiten; sie steht nach der Systemvorgabe zwischen „Anbindungen“ und „System“. Weitere Seiten (Rechnungsparameter, Banking, Portal) folgen mit ihren Phasen.

## 1. Grundsätze

- **Administration hat keine fachlichen Rechte.** Die Rolle „Systemadministration“ erlaubt die technische Verwaltung, aber keinen Zugriff auf Mitglieder-, Beitrags- oder Finanzdaten. Wer diese bearbeiten soll, braucht eine fachliche Rolle, z. B. „Mitgliederverwaltung“. Die Vereinseinstellungen (Nummernkreis, Zusatzfelder) enthalten keine Mitgliederdaten und gehören deshalb zur Administration.
- **Neue Benutzer haben keine Rechte** – lokal angelegte Konten ebenso wie Konten, die bei der ersten AD-Anmeldung entstehen.
- **Keine Selbstvergabe.** Niemand kann sich selbst Rollen zuweisen oder eine Rolle ändern, die er selbst innehat.
- **Administration nur mit lokalen Konten.** Rollen mit Systemrechten lassen sich nur lokalen Konten zuweisen; so bleibt die Verwaltung auch bei einem AD-Ausfall möglich. Fachliche Rollen dürfen AD-Konten erhalten.
- **Zwei-Faktor-Anmeldung für Administration immer an.** Wer Systemrechte hat, muss die Zwei-Faktor-Anmeldung einrichten und kann sie nicht abschalten.
- **Genau eine AD-Gruppe.** Die AD-Gruppe entscheidet nur, *ob* sich jemand anmelden darf. Rollen werden ausschließlich hier vergeben.
- **Interne Deaktivierung hat Vorrang** vor der AD-Gruppe und beendet laufende Sitzungen sofort.
- **Gleichzeitige Bearbeitung:** Haben zwei Personen denselben Datensatz geöffnet, wird die zweite Änderung abgewiesen („Der Datensatz wurde zwischenzeitlich geändert“). Seite neu laden und die Änderung erneut vornehmen.
- **Keine Bank-PIN, keine TAN, keine Passwörter** in Tickets, E-Mails oder Notizfeldern.

## 2. Benutzer

**sys → Benutzer und Rechte → Benutzer** (Recht `system.users.manage`)

| Aktion | Hinweise |
|---|---|
| Lokales Konto anlegen | Benutzername, Vorname, Nachname, optional E-Mail, Startpasswort. Bei der ersten Anmeldung muss das Passwort geändert werden. |
| AD-Konten | Entstehen bei der ersten Anmeldung eines Mitglieds der Zugangsgruppe oder durch Übernahme aus der Gruppe. Name und E-Mail werden bei jeder Anmeldung aus dem AD aktualisiert; Rollen bleiben unberührt. |
| Deaktivieren / Aktivieren | Deaktivierung beendet alle Sitzungen des Kontos sofort. |
| Passwort zurücksetzen (lokal) | Setzt ein neues Startpasswort; laufende Sitzungen werden beendet. |
| Zwei-Faktor-Anmeldung zurücksetzen | Für Personen, die Gerät und Wiederherstellungscodes verloren haben. Nur durch eine andere Person; wird protokolliert. |
| Zwei-Faktor verlangen (ab 0.6.4, OE-34) | Verlangt den zweiten Faktor für dieses Konto, auch ohne Administrationsrechte und auch bei Windows-Anmeldung. Ist er noch nicht eingerichtet, enden laufende Anmeldungen sofort; bei der nächsten Anmeldung muss die Person ihn einrichten. Solange er verlangt ist, kann die Person ihn nicht selbst abschalten. „Zwei-Faktor nicht mehr verlangen“ hebt das auf. Die Benutzerliste zeigt den Stand in der Spalte Zwei-Faktor. Empfehlung, weil die Anwendung aus dem Internet erreichbar ist: für alle Konten mit Zugriff auf Mitglieder-, Bank- oder Buchhaltungsdaten verlangen. |

**Passwortrichtlinie (lokale Konten):** mindestens 12 Zeichen, nicht der Benutzername, keine verbreiteten Passwörter. Bewusst keine Pflicht zu Sonderzeichen (Länge vor Komplexität).

**Sperre:** Nach mehreren Fehlversuchen wird ein lokales Konto vorübergehend gesperrt (Standard 5 Versuche, 15 Minuten; einstellbar, siehe 9). Die Meldung verrät nicht, ob ein Konto existiert.

**Letzte Administration:** Es bleibt immer mindestens ein aktives lokales Konto mit Benutzer- und Rollenverwaltung. Änderungen, die das verletzen würden, werden abgewiesen.

## 3. Rollen und Rechte

**sys → Benutzer und Rechte → Rollen und Rechte** (Recht `system.roles.manage`, ansehen mit `system.roles.read`); zugewiesen wird auf der Seite des Benutzers.

**Ansehen und Ändern (ab 0.3.4, Entscheidung OE-12):** Jede Verwaltungsseite unter sys hat zwei Rechte: `…read` zum Ansehen und `…manage` zum Ändern (z. B. `system.org.read` und `system.org.manage`). Wer nur ansehen darf, sieht die Seite mit dem Hinweis „Nur Ansicht“; Eingaben und Schaltflächen sind gesperrt, und der Server lehnt Änderungen ab. Wer ändern darf, darf auch ansehen. Bestehende Rollen bleiben beim Update unverändert und funktionieren weiter. Beispiel für eine **Prüferrolle**: eine eigene Rolle mit `system.users.read`, `system.roles.read`, `system.org.read`, `system.smtp.read`, `system.settings.read` und `audit.read`; sie ist wie alle `system.*`-Rechte nur für lokale Konten mit Zwei-Faktor-Anmeldung zulässig. Die vollständige Liste steht in `ROLLEN_RECHTE.md` §2.

| Rolle | Zweck |
|---|---|
| Systemadministration | Technische Verwaltung (Benutzer, Rollen, Organisation, Anbindungen, Vereinseinstellungen, Einstellungen, Vorlagen, Audit-Protokoll), keine fachlichen Rechte |
| Mitgliederverwaltung | Mitglieder und Kontakte ansehen, anlegen, ändern, archivieren, exportieren und aus WISO importieren |
| Beitragsverwaltung | Pool der Beiträge und Spenden, Zahlungsarten und Textbausteine pflegen, Mitgliedern Beiträge zuordnen; Mitglieder ansehen (ab 0.3.0) |
| Abrechnung | Rechnungsentwürfe prüfen, neu berechnen, verwerfen und freigeben (ab 0.3.1), Rechnungen festschreiben und stornieren (ab 0.3.3), versenden (ab 0.3.4), Erlöse pflegen und Rechnungen über Erlöse anlegen (ab 0.3.5); Beiträge und Mitglieder ansehen |
| Finanzen | Konten und Kassen pflegen, Kassenbuch führen, offene Posten ansehen, Zahlungen zuordnen und Rechnungen ohne Umsatz ausgleichen (ab 0.4.0); Mitglieder ansehen |

**Fachliche Rechte (Mitglieder):**

| Recht | Erlaubt |
|---|---|
| `members.read` | Liste und Mitgliedsmaske ansehen |
| `members.write` | anlegen und ändern |
| `members.archive` | archivieren und wiederherstellen |
| `members.export` | CSV-Export und WISO-Export mit Formelschutz |
| `members.import` | Import (WISO und Mitgliederliste) sowie WISO-Export als Rohdaten (verlustfrei, ohne Formelschutz) |
| `members.functions` | Liste der Funktionen pflegen: anlegen, ändern, deaktivieren, löschen (ab 0.3.7); ab 0.7.5 ebenso Gruppen, Ehrungsarten und Jubiläumsjahre. Das Zuordnen zu einem Mitglied (Reiter „Funktionen“, „Gruppen“, „Familie & Vertretung“, „Ehrungen“) braucht `members.write` |
| `members.communicate` | Rundschreiben und Verteiler: Entwurf, Testmail, Versand, Serienbrief (ab 0.7.4). Bei Neuinstallation in „Mitgliederverwaltung“; **beim Update auf 0.7.4 erhält eine bestehende Rolle das Recht nicht** – bitte bei Bedarf unter sys → Rollen ergänzen |
| `members.bank.read` | Bankverbindungen der Mitglieder gekürzt sehen und die vollständige IBAN abrufen; jeder Abruf steht im Audit-Protokoll (ab 0.3.7) |
| `members.bank.write` | Bankverbindungen anlegen, ändern und löschen (ab 0.3.7) |

**Bei einem Update auf 0.3.7** erhält eine bestehende Rolle „Mitgliederverwaltung“ die drei neuen Rechte nicht
automatisch, weil bestehende Rollen bei Updates nie verändert werden. Die Administration ergänzt sie bei Bedarf (sys →
Rollen; Begründung erforderlich). Bankdaten sind besonders schutzwürdig: `members.bank.read` und
`members.bank.write` nur an Personen vergeben, die sie für Beiträge und Lastschriften brauchen. Der Import einer
Mitgliederliste mit IBAN, neuen Funktionen oder Tarif verlangt zusätzlich diese Rechte bzw. `contributions.write`.

**Fachliche Rechte (Beiträge, ab 0.3.0):**

| Recht | Erlaubt |
|---|---|
| `contributions.read` | Pool, Zahlungsarten, Textbausteine und den Reiter „Beiträge & Spenden“ eines Mitglieds ansehen |
| `contributions.write` | Pool mit Beträgen, Zahlungsarten und Textbausteine pflegen; Mitgliedern Beiträge zuordnen, ändern, beenden |

Für den Reiter in der Mitgliedsmaske und die Suche nach einem abweichenden Zahler braucht die Person zusätzlich `members.read`; die Standardrolle „Beitragsverwaltung“ enthält es.

**Fachliche Rechte (Abrechnung, ab 0.3.1):**

| Recht | Erlaubt |
|---|---|
| `billing.prepare` | Rechnungsentwürfe ansehen, fällige Rechnungen sofort erzeugen, Entwürfe neu berechnen und verwerfen; Rechnungen über Erlöse anlegen und als Entwurf bearbeiten (ab 0.3.5) |
| `billing.approve` | Rechnungsentwürfe ansehen, freigeben und Freigaben zurücknehmen; freigegebene Rechnungen festschreiben (ab 0.3.3) |
| `invoices.cancel` | Rechnungen ansehen und festgeschriebene Rechnungen stornieren (ab 0.3.3) |
| `invoices.send` | Rechnungen ansehen, festgeschriebene Rechnungen und Stornos versenden (E-Mail, sonst Druckliste), erneut versenden und die Druckliste bearbeiten (ab 0.3.4) |
| `revenues.write` | Erlöse (z. B. Vermietung, Kurse, Sponsoring) mit Einzelpreis und steuerlicher Behandlung pflegen (ab 0.3.5); ansehen dürfen die Erlöse auch `billing.prepare` und `billing.approve` |

Die Standardrolle „Abrechnung“ enthält diese fünf Rechte sowie `contributions.read` und `members.read` (für den Reiter in der Mitgliedsmaske). **Bei einem Update** einer bestehenden Installation erhält die Rolle „Abrechnung“ neue Rechte wie `invoices.cancel` (0.3.3), `invoices.send` (0.3.4) und `revenues.write` (0.3.5) nicht automatisch, weil bestehende Rollen bei Updates nie verändert werden: Die Administration ergänzt sie in der Rolle oder legt eigene Rollen an, z. B. eine Rolle „Versand“ nur mit `invoices.send`. Für ein **Vier-Augen-Prinzip** zwei eigene Rollen anlegen, eine mit `billing.prepare`, eine mit `billing.approve` (jeweils mit `members.read`), und verschiedenen Personen zuweisen. Zusätzlich gibt es ab 0.3.2 eine eingebaute **Vier-Augen-Sperre** (Entscheidung B-11): Ist sie eingeschaltet, kann niemand einen Entwurf freigeben, den er selbst vorbereitet hat. Als vorbereitet gilt ein Entwurf für die Person, die die Erzeugung von Hand gestartet, den Entwurf neu berechnet oder die zugrunde liegende Beitragszuordnung zuletzt geändert hat. Entwürfe aus dem täglichen automatischen Lauf, die niemand bearbeitet hat, darf jede Person mit Freigaberecht freigeben. Die Sperre ist zunächst **aus**. Ein- und ausschalten darf nur, wer das eigene Recht `billing.settings` hat (verein → Beiträge → Abrechnungseinstellungen). Dieses Recht steckt in keiner Standardrolle, auch nicht in „Abrechnung“ und nicht in „Systemadministration“: Für den Vorstand eine eigene Rolle mit `billing.settings` anlegen und zuweisen (Begründung erforderlich). Jede Umstellung steht im Audit-Protokoll (`billing.settings_changed`). Erst einschalten, wenn mindestens zwei Personen `billing.approve` haben. Auf derselben Seite legt diese Rolle den **Abrechnungsbeginn** (Stichtag, B-15) für den Übergang aus WISO fest; bitte vor dem ersten echten Abrechnungslauf setzen (Benutzerhandbuch §8.5, `MIGRATION.md` §4).

**Fachliche Rechte (Finanzen, ab 0.4.0):**

| Recht | Erlaubt |
|---|---|
| `finance.read` | Konten und Kassen mit Kontostand und Buchungen ansehen |
| `finance.accounts.manage` | Konten und Kassen anlegen, ändern und deaktivieren |
| `finance.cash.write` | Kassenbuch führen: Einnahmen und Ausgaben erfassen, Buchungen stornieren |
| `finance.statements.import` | Kontoauszüge (CAMT, MT940, CSV) importieren, übernehmen oder verwerfen; importierte Umsätze stornieren (ab 0.4.1) |
| `finance.debits.prepare` | Lastschriftstapel vorbereiten, Positionen entfernen, Stapel verwerfen, Datei pain.008 erzeugen und herunterladen, Gutschriften zuordnen, Rücklastschriften erfassen (ab 0.4.2) |
| `finance.debits.approve` | Lastschriftstapel freigeben (ab 0.4.2) |
| `finance.transfers.manage` | Umbuchungen zwischen Vereinskonten verknüpfen und lösen; die Gegenbuchung im Kassenbuch nur zusammen mit `finance.cash.write` (ab 0.4.3) |
| `finance.banking.use` | Eigene Bankzugänge einrichten, synchronisieren und Umsätze abrufen; nur die eigenen Zugänge, der Abruf braucht zusätzlich `finance.statements.import` (ab 0.4.4) |
| `accounting.read` | Buchungen mit Teilpositionen, Klassifikation und Projekte ansehen (ab 0.5.0) |
| `accounting.write` | Umsätze und Kassenbuchungen in Teilpositionen aufteilen und klassifizieren (ab 0.5.0) |
| `accounting.master_data` | Kategorien, Kosten-/Erlösarten, Verwendungen und Projekte pflegen, Vorschlagsliste einspielen (ab 0.5.0); ab 0.5.1 auch die Vorgaben für Rechnungen; ab 0.5.4 auch Förderangaben und förderfähige Kosten der Förderprojekte |
| `accounting.finalize` | Buchungen festschreiben (Belegnummer) und festgeschriebene Buchungen mit Grund korrigieren (ab 0.5.1) |
| `accounting.close` | Zeitraum abschließen, Salden bestätigen (ab 0.5.1) |
| `accounting.reopen` | abgeschlossenen Zeitraum mit Begründung wieder öffnen (ab 0.5.1; nicht in der Rolle „Buchhaltung“) |
| `accounting.settings` | Einstellungen der Buchhaltung, z. B. Vier-Augen-Prinzip beim Festschreiben (ab 0.5.1; nicht in der Rolle „Buchhaltung“) |
| `accounting.export` | Auswertungen, interne Umsatzübersicht, Kassenbericht und Export für die Kassenprüfung als PDF oder CSV herunterladen (ab 0.5.3); ab 0.5.4 auch Nachweispakete der Förderprojekte (ZIP, PDF, CSV) |
| `documents.write` | Belege hochladen, Angaben pflegen, mit Umsätzen verknüpfen und lösen, Kontoauszüge als PDF ablegen, „Beleg nicht nötig“ setzen, nie verknüpfte Belege verwerfen (ab 0.5.2); ab 0.5.4 auch geschwärzte Kopien und Projektunterlagen ablegen |
| `receivables.read` | offene Posten mit Zahlungsstand, Altersstruktur und Verlauf ansehen |
| `privacy.deletions` | Löschliste ansehen, Fälle zur Löschung vorschlagen, Vorschläge anderer freigeben, Fälle zurückstellen (ab 0.5.5; in keiner Standardrolle) |
| `privacy.disclosure` | Auskunft nach Art. 15 DSGVO als PDF erzeugen (ab 0.5.5; in keiner Standardrolle) |
| `receivables.manage` | Zahlungseingänge zuordnen und lösen, Zuordnungsvorschläge ansehen und übernehmen (ab 0.4.3), Rechnungen ohne Umsatz ausgleichen (Zahlung ohne erfassten Umsatz, Erlass, Ausbuchung) und Ausgleiche zurücknehmen; schließt das Ansehen der offenen Posten ein |

**Datenschutz (ab 0.5.5):** Die Rechte `privacy.deletions` und `privacy.disclosure` gehören zu **keiner
Standardrolle**, auch nicht bei Neuinstallation; die Administration erhält sie nie. Für die Löschliste braucht der Verein
**zwei Personen** mit `privacy.deletions` (Vier-Augen-Prinzip, nicht abschaltbar): Legen Sie z. B. eine Rolle
„Datenschutz“ mit beiden Rechten an und weisen Sie sie zwei Vorstandsmitgliedern zu (Begründung erforderlich). Die
Migration 0023 legt die Tabelle `deletion_requests` an, ergänzt `contacts.anonymized_at`/`anonymized_by`,
`member_bank_accounts.erased_at`/`erased_by` und `sepa_mandates.erased_at` und lässt IBAN-Felder gelöschter
Bankverbindungen leer; bestehende Daten bleiben unverändert. Die Anwendung löscht nichts selbst: Erst die Freigabe
durch die zweite Person anonymisiert bzw. löscht. Audit: `privacy.deletion.proposed`, `privacy.deletion.executed`,
`privacy.deletion.deferred`, `privacy.disclosure.created` (ohne Namen). Gelöschte Daten verschwinden aus den
Datensicherungen spätestens nach 30 Tagen.

Die Standardrolle **„Buchhaltung“** (ab 0.5.0) enthält die Rechte `accounting.*` außer `accounting.reopen` und `accounting.settings`, ab 0.5.2 auch `documents.write`, ab 0.5.3 auch `accounting.export`. **Bei einem Update auf 0.7.6** gibt es **kein neues Recht**, bestehende Rollen bleiben unverändert: Budgets, Warnschwelle und Kontonummern für die Steuerberatung pflegt, wer `accounting.master_data` hat; ansehen kann, wer ein Recht der Buchhaltung hat; den Plan-Ist und den Export für die Steuerberatung lädt herunter, wer `accounting.export` hat (auch die Rolle „Kassenprüfung“). Den Hinweis auf Budgets beim Zuordnen sieht, wer `accounting.write` hat. Die Migration 0032 legt die Tabelle `budgets` an und ergänzt leere Kontonummern (`tax_account`) an `class_types` und `finance_accounts`; bestehende Daten bleiben unverändert, es gibt keine Vorbelegung mit einem Kontenrahmen. Audit: `accounting.budget_created`, `accounting.budget_changed`, `accounting.budget_deleted`, `accounting.budgets_copied`, `accounting.budget_settings_changed`, `accounting.tax_account_changed`, Downloads als `reports.exported` mit `report: plan_actual` bzw. `tax_export`. **Bei einem Update auf 0.5.4** gibt es **kein neues Recht**: Förderangaben pflegt, wer `accounting.master_data` hat, Projektunterlagen und geschwärzte Kopien legt ab, wer `documents.write` hat, Nachweispakete lädt herunter, wer `accounting.export` hat. Fehlt einer bestehenden Rolle „Buchhaltung“ noch `documents.write` (0.5.2) oder `accounting.export` (0.5.3), ergänzen Sie es wie dort beschrieben. Die Migration 0022 ergänzt die Förderangaben an `projects`, die Tabellen `project_eligibilities` und `project_documents` sowie den Verweis geschwärzter Kopien auf ihr Original (`documents.redacted_of_id`, per Trigger unveränderlich); bestehende Daten bleiben unverändert. Geschwärzte Kopien und Projektunterlagen liegen wie alle Belege verschlüsselt in der Dokumentablage. Audit: `accounting.project.funding_saved`, `accounting.project.document_added`, `accounting.project.document_removed`, Downloads als `reports.exported` mit `report: funding`. **Bei einem Update auf 0.5.3** erhält die bestehende Rolle „Buchhaltung“ das neue Recht `accounting.export` **nicht automatisch**: Die Administration ergänzt es unter sys → Rollen → „Buchhaltung“ (Begründung erforderlich); ohne dieses Recht zeigt Finanzen → Auswertungen alles an, bietet aber keine Downloads. Die neue Standardrolle **„Kassenprüfung“** (`accounting.read` und `accounting.export`, nur lesend) wird beim Update automatisch angelegt, aber **niemandem zugewiesen**. Jeder Download einer Auswertung steht im Audit-Protokoll (`reports.exported`, mit Art, Format und Zeitraum). 0.5.3 bringt keine Datenbankmigration. **Bei einem Update auf 0.5.2** erhält die bestehende Rolle „Buchhaltung“ das neue Recht `documents.write` **nicht automatisch**: Die Administration ergänzt es unter sys → Rollen → „Buchhaltung“ (Begründung erforderlich). Ohne dieses Recht zeigt Finanzen → Belege die Belege nur an. Belegdateien liegen verschlüsselt (Schlüssel aus `secrets/master_key`) in der Dokumentablage (Volume `documents`) und sind Teil der Datensicherung (`documents.tar`); ohne den Master-Key lassen sie sich nicht mehr öffnen. Uploads laufen durch ClamAV; ist der Virenscanner nicht erreichbar, wird der Upload abgelehnt. Audit: `documents.*`. **Bei einem Update auf 0.5.1** erhält die bestehende Rolle „Buchhaltung“ die neuen Rechte `accounting.finalize` und `accounting.close` **nicht automatisch**: Die Administration ergänzt sie unter sys → Rollen → „Buchhaltung“ (Begründung erforderlich). Wiederöffnen und Einstellungen vergeben Sie bewusst getrennt, z. B. über eine eigene Rolle „Vorstand Buchhaltung“ mit `accounting.reopen` und `accounting.settings`. Die Migration 0020 belegt das neue **Kürzel** jedes Kontos aus der Kontoart (KASSE, BANK, ab dem zweiten Konto mit Ziffer); es lässt sich bis zum ersten Beleg unter Finanzen → Konten und Kassen ändern. Festgeschriebene Buchungen und ihre Teilpositionen sind per Datenbank-Trigger unveränderlich. Festschreiben, Korrekturen, Vorbelegungen, Abschlüsse und Wiederöffnungen stehen im Audit-Protokoll (`accounting.booking.*`, `accounting.period.*`, `accounting.defaults.*`, `accounting.settings_changed`). **Bei einem Update auf 0.5.0** wird sie automatisch angelegt, aber **niemandem zugewiesen**; die Administration weist sie zu (Begründung erforderlich). Für eine Kassenprüfung, die nur ansehen darf, genügt eine eigene Rolle mit `accounting.read`. Die Seite Buchungen zeigt den Kontofilter nur mit `finance.read`. Änderungen an Klassifikation und Teilpositionen stehen im Audit-Protokoll (`accounting.*`). Die Standardrolle **„Finanzen“** enthält diese zehn Rechte und `members.read`. **Bei einem Update auf 0.9.0** erhält die bestehende Rolle „Finanzen“ das neue Recht `migration.reconcile` (Finanzen → Datenübernahme: Stichtag, Abstimmungsprotokolle, Bestätigung, PDF) **nicht automatisch**: Die Administration ergänzt es unter sys → Rollen oder legt eine eigene Rolle an, z. B. für zwei Vorstandsmitglieder (Begründung erforderlich). Für die Bestätigung durch zwei Personen müssen mindestens zwei Personen das Recht haben. Bei Neuinstallation steckt es in „Finanzen“. Die Migration 0033 legt die Tabelle `reconciliations` an; bestätigte Protokolle sind per Datenbank-Trigger unveränderlich und nicht löschbar, Entwürfe lassen sich löschen. Der Stichtag liegt in der Einstellung `migration`. Audit: `migration.settings_changed`, `migration.reconciliation_created`, `migration.reconciliation_submitted`, `migration.reconciliation_confirmed`, `migration.reconciliation_rejected`, `migration.reconciliation_deleted`, `migration.reconciliation_pdf`. **Bei einem Update auf 0.9.1** gibt es **kein neues Recht**: sys → Bankanbindung pflegt, wer `system.settings.manage` hat (ansehen mit `system.settings.read`); FinTS-Bankzugänge richtet ein, wer `finance.banking.use` hat, Umsätze abrufen zusätzlich mit `finance.statements.import`. FinTS bleibt aus, bis Schalter, Positivliste, Produkt-ID und eine Bank eingetragen sind (Abschnitt 9). Die Migration 0034 legt die Tabelle `fints_banks` an und ergänzt leere Spalten an `bank_connections` (Bank, TAN-Medium, Dialogstand), `bank_sync_runs` (photoTAN-Grafik, Rückmeldungen der Bank) und `finance_accounts` (Kontostand laut Bank); bestehende Daten bleiben unverändert. Audit: `banking.fints_product_id_changed`, `banking.fints_bank_created`, `banking.fints_bank_changed`, `banking.fints_bank_deleted`. **Bei einem Update auf 0.9.2** gibt es **kein neues Recht**, bestehende Rollen bleiben unverändert: Die Benachrichtigungen per E-Mail stellt jede Person in ihren Benutzereinstellungen selbst ein (Voreinstellung aus); angeboten werden die Arten, die sie über ihre Rechte erhält. Die Mitgliederliste als PDF lädt herunter, wer `members.export` hat. Die Migration 0035 ergänzt die Spalte `users.notification_email` (leer für alle Konten); bestehende Daten bleiben unverändert. Der neue Worker-Auftrag `verein.reminders_notify` (täglich 06:11 Uhr) meldet Mahnvorschläge (höchstens einmal täglich) und fällige Einträge der Löschliste (höchstens einmal im Monat). Die E-Mails nutzen die vorhandene Vorlage „Benachrichtigung per E-Mail (intern)“ (sys → E-Mail-Vorlagen); der Link darin braucht die Adresse der Anwendung unter sys → Einstellungen. Audit: `user.notification_email_changed`, Downloads als `members.exported` mit `format: pdf`. **Bei einem Update auf 0.9.3** gibt es **kein neues Recht**, bestehende Rollen bleiben unverändert: Die Buchhaltungsunterlagen je Jahr schlägt in der Löschliste vor und gibt frei, wer `privacy.deletions` hat (zwei verschiedene Personen). Die Migration 0036 ergänzt leere Spalten `purged_at` an `invoices`, `account_transactions`, `documents`, `statement_imports`, `direct_debit_batches`, `dunning_letters`, `donations` und `donation_receipts`, erlaubt leere Kontaktverweise nur bei bereinigten Rechnungen, Mahnschreiben, Zuwendungen und Bestätigungen und ergänzt `deletion_requests.records_year`; bestehende Daten bleiben unverändert, früher als 01.01.2035 wird nichts fällig. Die Schutz-Trigger für festgeschriebene Unterlagen bleiben wirksam; nur die Freigabe in der Löschliste schaltet sie in ihrer eigenen Transaktion für die Bereinigung ab. Belegdateien werden erst nach erfolgreichem Abschluss aus der Dokumentablage entfernt. Audit: `privacy.deletion.executed` mit `object_type: accounting_records` und den Anzahlen. **Bei einem Update auf 0.4.4** erhält die bestehende Rolle „Finanzen“ das neue Recht `finance.banking.use` **nicht automatisch**: Die Administration ergänzt es unter sys → Rollen → „Finanzen“ (Begründung erforderlich). Ohne dieses Recht fehlt der Menüpunkt Finanzen → Bankzugänge. Solange die Bankabruf-Simulation nicht eingeschaltet ist (siehe unten), bietet die Seite keinen Bankzugang an; ein echter Bankabruf (FinTS) ist noch nicht enthalten. Bankzugänge gehören der Person, die sie einrichtet; auch die Administration sieht sie nicht. Anmeldenamen liegen verschlüsselt (Master-Key) in der Tabelle `bank_connections`; PIN und TAN werden nie gespeichert oder protokolliert. Audit: `banking.*`. **Bei einem Update auf 0.4.3** erhält die bestehende Rolle „Finanzen“ das neue Recht `finance.transfers.manage` **nicht automatisch**: Die Administration ergänzt es unter sys → Rollen → „Finanzen“ (Begründung erforderlich). Ohne dieses Recht fehlen „Verknüpfen“, „Als Umbuchung“ und „Umbuchung lösen“; die Zuordnungsvorschläge (Finanzen → Zuordnung) brauchen kein neues Recht, nur `receivables.manage`. Verknüpfen, Lösen und übernommene Vorschläge stehen im Audit-Protokoll (`finance.transfer_linked`, `finance.transfer_released`, `receivables.suggestion_accepted`). **Bei einem Update auf 0.4.2** erhält die bestehende Rolle „Finanzen“ die neuen Rechte `finance.debits.prepare` und `finance.debits.approve` **nicht automatisch**: Die Administration ergänzt sie unter sys → Rollen → „Finanzen“ (Begründung erforderlich). Für ein Vier-Augen-Prinzip bei Lastschriften verteilen Sie die beiden Rechte auf zwei Rollen oder schalten die eingebaute Sperre in den Abrechnungseinstellungen ein (Recht `billing.settings`). SEPA-Mandate pflegt, wer `members.bank.write` hat (Rolle „Mitgliederverwaltung“). Voraussetzung für Mandate und Lastschriften ist die **Gläubiger-Identifikationsnummer** unter sys → Organisation. Die Lastschriftdateien liegen verschlüsselt (Master-Key) in der Datenbank (Tabelle `direct_debit_batches`) und sind damit Teil der Datensicherung; ohne `secrets/master_key` lassen sie sich nicht mehr herunterladen. **Bei einem Update auf 0.4.1** erhält die bestehende Rolle „Finanzen“ das neue Recht `finance.statements.import` **nicht automatisch**, weil bestehende Rollen bei Updates nie verändert werden: Die Administration ergänzt es unter sys → Rollen → „Finanzen“ (Begründung erforderlich). Ohne dieses Recht fehlt auf dem Bankkonto die Schaltfläche „Kontoauszug importieren“. Hochgeladene Kontoauszüge laufen durch ClamAV; ist der Virenscanner nicht erreichbar, wird der Upload abgelehnt. Die Originaldateien bleiben in der Datenbank (Tabelle `statement_imports`) und sind damit Teil der Datensicherung. **Bei einem Update auf 0.4.0** wird sie automatisch angelegt (neue Standardrollen werden ergänzt), aber **niemandem zugewiesen**: Die Administration weist sie der Kassenführung zu (sys → Benutzer → Rolle zuweisen, Begründung erforderlich). Für eine **Kassenprüfung**, die nur ansehen darf, eine eigene Rolle mit `finance.read` und `receivables.read` anlegen. Wer stornieren darf (`invoices.cancel`), braucht für Rechnungen mit Zahlungen zusätzlich jemanden mit `receivables.manage`, der die Zuordnungen vorher löst (K-5). Zuordnungen, Ausgleiche, Kassenbuchungen und Stornos stehen im Audit-Protokoll (`finance.*`, `receivables.*`).

Diese Rechte betreffen personenbezogene Daten: Ihre Vergabe verlangt eine **Begründung**, die im Audit-Protokoll steht. Die Rollen „Mitgliederverwaltung“, „Beitragsverwaltung“, „Abrechnung“ und „Finanzen“ werden nicht automatisch vergeben, auch nicht an die Administration. Rollen mit Mitgliederrechten dürfen AD-Konten erhalten. Für eine reine Auskunftsrolle (z. B. Vorstand nur lesend) eine eigene Rolle mit `members.read` anlegen.

Eigene Rollen lassen sich aus den Einzelrechten des Katalogs zusammenstellen. Weitere fachliche Rechte und Standardrollen (Vorstand, Schatzmeister, Kassenprüfung …) kommen mit den Phasen, in denen ihre Funktionen fertig sind. Den geplanten Katalog zeigt `ROLLEN_RECHTE.md`. Bestehende Rollen werden bei einem Update nie verändert; neue Standardrollen werden nur ergänzt.

**Geltungsbereich:** Jede Zuweisung gilt für den **gesamten Verein** (eine Installation je Verein). Optional kann ein Ablaufdatum gesetzt werden. Vergabe und Entzug wirken bei der nächsten Anfrage der betroffenen Person, ohne neue Anmeldung.

## 4. Verzeichnisdienst (LDAP/Active Directory)

**sys → Anbindungen → Verzeichnisdienst (LDAP)** (Recht `system.ldap.manage`). Änderungen wirken sofort, ohne Neustart.

| Feld | Hinweis |
|---|---|
| Aktiviert | Ohne Aktivierung ist nur die lokale Anmeldung möglich. |
| Modus | Active Directory (Kontostatus über `userAccountControl`) oder generisches LDAP |
| Server | Ein oder mehrere Domänencontroller. Der Name muss zum Serverzertifikat passen. |
| Port / Verschlüsselung | LDAPS (636) oder STARTTLS (389). Unverschlüsselt ist nicht möglich. |
| Base-DN, Bind-DN, Bind-Passwort | Das Bind-Passwort wird verschlüsselt gespeichert und nie wieder angezeigt („gesetzt“/„nicht gesetzt“). Leer lassen = unverändert. |
| Benutzerfilter | Platzhalter `{username}`, z. B. `(&(objectClass=user)(sAMAccountName={username}))` |
| Zugangsgruppe (DN) | Die **eine** Gruppe, deren Mitglieder sich anmelden dürfen |
| Verschachtelte Gruppen | Standard aus. Im AD-Modus über `LDAP_MATCHING_RULE_IN_CHAIN`. |
| Attribute | Benutzername, stabile Verzeichnis-ID (AD: `objectGUID`), Vorname, Nachname, E-Mail |
| CA-Zertifikate | PEM, ein oder mehrere Zertifikate. Ungültige Eingaben werden abgewiesen. Eine Option zum Abschalten der Prüfung gibt es nicht. |
| Prüfintervall | Wie oft laufende LDAP-Sitzungen gegen das AD geprüft werden (Standard 300 s, 60–3600 s) |
| Zeitlimit | Verbindungs- und Antwortzeit je Anfrage (1–30 s) |

**Prüffunktionen** auf derselben Seite:

1. *Verbindung testen* – TLS-Aufbau, Zertifikat und Bind.
2. *Benutzer testen* – Sucht ein Konto und meldet Kontostatus und Gruppenmitgliedschaft; mit Passwort zusätzlich die Anmeldung.

**Verhalten im Betrieb:**

- Konto im AD deaktiviert oder aus der Gruppe entfernt → keine neue Anmeldung; bestehende Sitzungen enden spätestens nach dem Prüfintervall.
- AD nicht erreichbar → keine neue LDAP-Anmeldung; bestehende LDAP-Sitzungen werden nach Ablauf des Prüfintervalls gesperrt, bis das AD wieder antwortet. Lokale Konten (insbesondere der Administrator) funktionieren weiter.
- Es gibt keinen automatischen Rückfall von LDAP auf lokale Anmeldung. Die Kontoart wird auf der Anmeldeseite ausdrücklich gewählt.
- AD-Passwörter werden weder gespeichert noch protokolliert.

### 4.1 Windows-Anmeldung (Single Sign-on)

Auf den **Terminalservern** und auf PCs der Domäne meldet der Browser die Person mit ihrer Windows-Anmeldung an (Kerberos über „Negotiate“). Eine erneute Passworteingabe entfällt. Dafür braucht es keinen zusätzlichen Anmeldedienst; die Anwendung prüft das Kerberos-Ticket selbst.

**Was geprüft wird:** wie bei der Passwortanmeldung per LDAP – Konto aktiv und nicht abgelaufen, Mitglied der Zugangsgruppe, intern nicht deaktiviert. Neue Personen erhalten keine Rechte. Sitzungen aus der Windows-Anmeldung werden im selben Intervall gegen das AD nachgeprüft. **Voraussetzung ist deshalb eine funktionierende LDAP-Anbindung (Abschnitt 4).**

**Was nicht geht (bewusst):**
- Administration per Windows-Anmeldung: Systemrechte haben nur lokale Konten (Abschnitt 1).
- NTLM: Wird abgewiesen. Funktioniert Kerberos nicht (z. B. Aufruf über die IP-Adresse statt über den Namen), erscheint die normale Anmeldeseite.
- Jedes Ticket gilt nur einmal (Schutz vor Wiedereinspielen).

**Einrichtung durch die IT (einmalig):**

1. **DNS-Name festlegen**, unter dem alle die Anwendung aufrufen, z. B. `verein.firma.local`. Kerberos funktioniert nur über diesen Namen, nicht über die IP-Adresse und nicht über einen CNAME, der auf einen anderen Namen zeigt (dann den Ziel-A-Eintrag verwenden).
2. **Dienstkonto im AD anlegen**, z. B. `svc-verein-http`: ohne Anmelderechte an Rechnern, Passwort läuft nicht ab. Unter *Konto* „Dieses Konto unterstützt Kerberos AES 256-Bit-Verschlüsselung“ aktivieren.
3. **SPN eintragen** (auf einem DC, als Domänen-Administrator):
   `setspn -S HTTP/verein.firma.local FIRMA\svc-verein-http`
4. **Keytab erzeugen** (nur AES, kein RC4):
   `ktpass /princ HTTP/verein.firma.local@FIRMA.LOCAL /mapuser FIRMA\svc-verein-http /crypto AES256-SHA1 /ptype KRB5_NT_PRINCIPAL /pass * /out verein.keytab`
   `ktpass` setzt dabei das Passwort des Dienstkontos neu. Die Keytab ist ein Schlüssel: nur verschlüsselt übertragen und nicht aufbewahren, wo andere sie lesen können.
5. **Keytab auf dem Server ablegen** als `secrets/kerberos.keytab` (Rechte wie die übrigen Secrets) und das Backend neu starten: `docker compose up -d backend`.
6. **sys → Verzeichnisdienst (LDAP) → Windows-Anmeldung:** Realm eintragen (z. B. `FIRMA.LOCAL`), „Windows-Anmeldung einschalten“, speichern. Die Seite zeigt die Prinzipale und die Verschlüsselung der Keytab und nennt fehlende Voraussetzungen. Die Schlüssel selbst werden nie angezeigt.
7. **Browser auf den Terminalservern freigeben** (Gruppenrichtlinie), damit sie das Ticket senden:
   - **Edge und Chrome:** Richtlinie `AuthServerAllowlist` = `verein.firma.local` (Edge: *Microsoft Edge → HTTP-Authentifizierung*; Chrome: *Google Chrome → HTTP-Authentifizierung*). Alternativ die Adresse in die Zone „Lokales Intranet“ aufnehmen (*Internetsteuerung → Sicherheit → Site-zu-Zonen-Zuweisungsliste*, Wert 1).
   - **Firefox:** Richtlinie `Authentication → SPNEGO` = `verein.firma.local` (entspricht `network.negotiate-auth.trusted-uris`).

**Einstellungen:**

| Feld | Hinweis |
|---|---|
| Windows-Anmeldung einschalten | Aus = die Schaltfläche erscheint nicht, der Anmeldeendpunkt antwortet nicht. |
| Kerberos-Realm | Die Domäne in Großbuchstaben. Tickets aus anderen Realms werden abgewiesen. |
| Automatisch anmelden | An: Die Anmeldeseite versucht die Windows-Anmeldung sofort und leitet bei Erfolg direkt weiter. Aus: nur über die Schaltfläche „Mit Windows-Anmeldung anmelden“. Nach dem Abmelden wird im selben Browserfenster nicht automatisch neu angemeldet. |

Optional lässt sich in der `.env` mit `VEREIN_KERBEROS_SERVICE_PRINCIPAL=HTTP/verein.firma.local@FIRMA.LOCAL` festlegen, dass nur genau dieser Prinzipal der Keytab angenommen wird.

**Fehlersuche:**
- *„Dieser Rechner hat kein Windows-Anmeldeticket gesendet“*: Browser-Richtlinie aus Schritt 7 fehlt, Aufruf nicht über den eingetragenen Namen, oder der Rechner ist nicht in der Domäne. Auf dem Terminalserver mit `klist` prüfen, ob ein Ticket für `HTTP/verein.firma.local` geholt wurde.
- *Windows-Anmeldung fehlgeschlagen*: Im Audit-Protokoll steht bei „Anmeldung fehlgeschlagen“ der Grund, z. B. `invalid_ticket` (Keytab passt nicht zum SPN oder die Schlüsselversion ist veraltet – nach erneutem `ktpass` die neue Keytab ablegen), `not_in_group`, `account_disabled`, `foreign_realm`, `ntlm_not_allowed`.
- Die Uhrzeit von Server und Domänencontrollern darf höchstens 5 Minuten abweichen (NTP).

## 5. Organisation

**sys → Organisation** (Recht `system.org.manage`)

| Bereich | Felder | Hinweise |
|---|---|---|
| Verein | Name, Kurzname, Anschrift, Telefon, E-Mail, Website, Beginn des Geschäftsjahres | Der Kurzname (sonst der Name) steht in der Kopfzeile. PLZ bleibt Text (führende Null). Website nur mit `https://` bzw. `http://`. Der **Beginn des Geschäftsjahres** bestimmt das Raster aller Pooleinträge, die „nach Geschäftsjahr“ abgerechnet werden (Benutzerhandbuch §8.1); eine Änderung wirkt ab der jeweils nächsten Rechnung und kann dort einen anteiligen Zeitraum erzeugen. Bitte nur zusammen mit der Beitragsverwaltung ändern. |
| Vereinsregister und Vertretung | Registergericht, Registernummer, vertretungsberechtigte Personen mit Funktion | Liste beliebig erweiterbar |
| Steuerliche Angaben | Finanzamt, Steuernummer, USt-IdNr., Art und Datum des Bescheids, Hinweis, ab 0.7.3 Veranlagungszeitraum und steuerbegünstigte Zwecke | vertraulich: nur auf dieser Seite sichtbar; im Audit-Protokoll steht nur „geändert“, nicht der Wert. Ausnahme ab 0.3.5: **Rechnungen über Erlöse** brauchen nach § 14 Abs. 4 UStG die Steuernummer oder USt-IdNr.; sie wird beim Festschreiben in die Rechnung übernommen und steht auf dem PDF. Ohne eine der beiden lässt sich keine Rechnung über Erlöse festschreiben. |
| SEPA-Lastschrift | Gläubiger-Identifikationsnummer | Prüfziffer wird geprüft (ISO 7064); Leerzeichen und Kleinbuchstaben werden vereinheitlicht. Lastschriften selbst folgen in Phase 0.4. |
| Bankverbindung für Rechnungen (ab 0.3.3) | Kontoinhaber, IBAN, BIC, Kreditinstitut | Erscheint auf Rechnungen für Überweisungen und im Platzhalter `{vereins_iban}` (Festlegung B-14). Die IBAN wird mit Prüfziffer geprüft, Leerzeichen sind erlaubt; Kontoinhaber leer = Name des Vereins. **Ohne IBAN lassen sich Rechnungen mit Zahlungsart Überweisung nicht festschreiben**, ohne Anschrift des Vereins gar keine. Eine Änderung wirkt nur auf künftig festgeschriebene Rechnungen. |

**Zuwendungsbestätigungen (ab 0.7.3, E-6):** Finanzamt, Steuernummer, **Art des Bescheids** (Freistellungsbescheid als Anlage zum Körperschaftsteuerbescheid oder Feststellung der satzungsmäßigen Voraussetzungen nach § 60a AO), **Datum des Bescheids**, beim Freistellungsbescheid der **Veranlagungszeitraum** (z. B. „2023 bis 2025“) und die **steuerbegünstigten Zwecke** im Wortlaut des Bescheids (z. B. „der Jugendhilfe und der Bildung“) erscheinen in jeder Zuwendungsbestätigung. Fehlt eine dieser Angaben oder ist der Bescheid zu alt (Freistellungsbescheid älter als 5 Jahre, Feststellung älter als 3 Jahre, gerechnet ab dem Datum), lässt sich keine Bestätigung freigeben; die Seite Zuwendungsbestätigungen nennt dann den Grund. Ein neuer Bescheid wird einfach hier eingetragen; bereits ausgestellte Bestätigungen behalten ihre Angaben. Die Angaben werden in den JSON-Einstellungen gespeichert, keine Datenbankänderung.

Briefkopf und Fuß der Rechnungen kommen vom Briefpapier des Vereins (Festlegung S-4, Abschnitt 5.2). Rechnungsnummernkreise: Abschnitt 14. Für **E-Rechnungen** (ab 0.3.8) werden zusätzlich Anschrift, Steuernummer oder USt-IdNr. und IBAN, bei XRechnung auch **Telefon und E-Mail** des Vereins verlangt; Registergericht und -nummer sowie die erste vertretungsberechtigte Person gehen als Registereintrag bzw. Ansprechpartner in die E-Rechnung ein (§5.3).

### 5.1 Logo

Am Seitenende: **Logo hochladen** (PNG, JPEG oder WebP, höchstens 1 MB; SVG wird abgelehnt, der Inhalt wird geprüft). Vor dem Speichern zeigt die Seite eine **Vorschau**; erst „Logo speichern“ übernimmt es. Das Logo erscheint oben links in der Kopfzeile, auf der Anmeldeseite und ab 0.7.0 oben rechts auf der ersten Seite der PDF-Auswertungen (Mitgliederstatistik, Beitrags-Soll/Ist, Auswertungen der Buchhaltung, Förderprojekte). **„VAMIREO-Logo wiederherstellen“** entfernt das eigene Logo. Das VAMIREO.verein-Produktlogo bleibt unabhängig davon auf der Anmeldeseite, in der Software-Info und als App-Symbol sichtbar.

### 5.2 Briefpapier für Rechnungen (ab 0.3.3)

Rechnungen und Stornos werden auf das Briefpapier des Vereins gedruckt (Festlegung S-4). Briefkopf, Fußzeile, Logo und alle Angaben darauf (z. B. Vorstand, Registereintrag, Bankverbindung in der Fußzeile) stammen **allein aus dem Briefpapier**; die Anwendung druckt nur den Inhalt der Rechnung in die eingestellten Ränder.

- **Hochladen:** „PDF auswählen“, dann **„Briefpapier übernehmen“**. Zulässig ist eine PDF-Datei im Format **DIN A4 hoch** mit **einer oder zwei Seiten** (Seite 1 und optional eine Folgeseite), höchstens 5 MB, nicht verschlüsselt, ohne Skripte, Aktionen, Formularfelder oder eingebettete Dateien. Links im PDF (z. B. auf die Webseite) sind erlaubt, werden aber nicht übernommen. Jede Datei durchläuft die **Virenprüfung** (ClamAV); ist sie nicht erreichbar, wird das Hochladen abgelehnt. Am besten das Briefpapier aus dem Textprogramm als PDF exportieren, ohne Brieftext.
- **Folgeseiten:** Hat das Briefpapier zwei Seiten, nutzen Folgeseiten Seite 2. Bei einseitigem Briefpapier wird Seite 1 auch für Folgeseiten verwendet; das lässt sich unter den Rändern abschalten.
- **Ränder** in Millimetern, voreingestellt nach DIN 5008 Form B: linker Rand 25, rechter Rand 20, Anschrift ab 45 (Abstand vom oberen Blattrand auf Seite 1), Brieftext ab 98, oberer Rand der Folgeseiten 30, unterer Rand 30. Der Brieftext muss mindestens 40 mm unter der Oberkante der Anschrift beginnen. Optional druckt die Anwendung eine kleine **Absenderzeile** (Name und Anschrift des Vereins) über der Anschrift – abschalten, wenn das Briefpapier sie schon enthält. Folgeseiten erhalten oben rechts „Seite x von y“.
- **Vorschau:** „Vorschau mit erfundenen Angaben (PDF)“ zeigt eine Beispielrechnung an Erika Musterfrau auf dem gespeicherten Briefpapier mit den gespeicherten Rändern. Erst Ränder speichern, dann die Vorschau öffnen. Die Vorschau wird nicht gespeichert.
- **Abschalten:** „Briefpapier abschalten“. Ohne Briefpapier erhalten Rechnungen einen einfachen Kopf mit dem Namen des Vereins und eine Fußzeile mit Anschrift, Kontakt und Bankverbindung aus Abschnitt 5.
- **Wirkung:** Briefpapier und Ränder gelten für alle **ab dann festgeschriebenen** Rechnungen. Jede Rechnung merkt sich bei der Festschreibung (ein Storno beim Stornieren), welches Briefpapier und welche Ränder galten. Ein ersetztes oder abgeschaltetes Briefpapier wird deshalb **nie gelöscht**, sondern nur deaktiviert; die Datenbank verhindert Änderung und Löschung. Erzeugte Rechnungs-PDFs werden ebenfalls unveränderlich aufbewahrt.
- **Audit-Protokoll:** `config.letterhead.updated` (Dateiname, Prüfsumme, Seitenzahl), `config.letterhead.removed`, `config.letterhead.rejected` (Fund der Virenprüfung) und `config.document_layout.updated`.

### 5.3 E-Rechnung und Prüfwerkzeug (ab 0.3.8)

**Ab 0.3.9:** Das Standardformat (voreingestellt ZUGFeRD) stellt nicht die Administration ein, sondern wer das fachliche Recht „Abrechnungseinstellungen ändern“ hat (verein → Beiträge → Abrechnungseinstellungen, Benutzerhandbuch §8.8). Das Update ändert keine bestehenden Kontakte: Sie bleiben ohne E-Rechnung, bis jemand in der Mitgliedsmaske „Vorgabe des Vereins“ oder ein Format wählt. Neue Kontakte haben „Vorgabe des Vereins“ vorausgewählt. Datenbankänderung: Migration 0013 lässt am Kontakt zusätzlich den Wert „Vorgabe des Vereins“ zu.

E-Rechnungen (XRechnung, ZUGFeRD EN 16931) entstehen beim Festschreiben von Rechnungen über Erlöse, wenn für den Empfänger bzw. die Rechnung ein Format gewählt ist (Benutzerhandbuch §8.8). Jede E-Rechnung wird vor dem Festschreiben mit dem **Prüfwerkzeug der KoSIT** (Version 1.6.3, Prüfkonfiguration XRechnung 3.0.2 vom 31.08.2026) geprüft. Das Werkzeug läuft als eigener Container `einvoice-validator` nur im internen Netz, ohne Internetzugang und ohne Weboberfläche (ADR 0003).

- **Archiv:** E-Rechnung (XML) und Prüfbericht werden mit Prüfsumme in der Datenbank archiviert und sind dort gegen Änderung und Löschung gesperrt. Download über die Rechnungsliste (Recht zum Ansehen der Rechnungen).
- **Ausfall des Prüfwerkzeugs:** Rechnungen mit E-Rechnung lassen sich nicht festschreiben oder stornieren, solange der Container nicht läuft; alles andere arbeitet weiter. Prüfen mit `docker compose ps einvoice-validator` und `docker compose logs --tail 50 einvoice-validator`.
- **Audit-Protokoll:** `invoice.finalized` bzw. `invoice.cancelled` vermerken Format und Prüfsumme der E-Rechnung.
- **Aktualisierung der Prüfregeln:** Neue Fassungen von Werkzeug und Prüfkonfiguration kommen mit einer neuen Version der Anwendung (feste Versionen und Prüfsummen im Image, `deploy/einvoice-validator/Dockerfile`).

## 6. Versandprotokoll

**sys → Anbindungen → Versandprotokoll** (Recht `system.smtp.manage`)

- Liste aller E-Mails mit Empfänger, Vorlage, Zeitpunkt, Versuchen, Status und letzter Fehlermeldung – **ohne** Nachrichtentext.
- Filter nach Status (ausstehend, wird gesendet, übergeben, fehlgeschlagen, abgebrochen) und Suche nach Empfänger oder Vorlage.
- **Erneut senden** bei fehlgeschlagenen Nachrichten: Dieselbe Nachricht wird erneut eingereiht; es entsteht keine zweite Nachricht. Die Aktion wird protokolliert (`email.requeued`).
- Zahlungserinnerungen und Mahnungen (ab 0.7.1) erscheinen mit der Vorlage `mahnung_versand`, ebenfalls mit dem archivierten PDF als Anhang.
- Maschinell erstellte Zuwendungsbestätigungen (ab 0.7.3) erscheinen mit der Vorlage `zuwendungsbestaetigung_versand` und dem archivierten PDF.
- Rechnungen und Stornos per E-Mail (ab 0.3.4) erscheinen hier mit der Vorlage `rechnung_versand` bzw. `storno_versand`; das PDF hängt an und wird mit der Nachricht aufbewahrt (Tabelle `email_attachments`, unveränderlich). Den Versandstand sieht die Abrechnung zusätzlich direkt an der Rechnung („E-Mail in Warteschlange“, „per E-Mail versendet“, „E-Mail fehlgeschlagen“). Eine hier erneut gesendete Nachricht ändert den Stand an der Rechnung entsprechend.

## 7. E-Mail-Versand (SMTP)

**sys → Anbindungen → E-Mail-Versand** (Recht `system.smtp.manage`)

| Feld | Hinweis |
|---|---|
| Server, Port | Mailserver des Vereins |
| Verbindungssicherheit | `STARTTLS` (Standard, meist Port 587), `TLS` (Port 465) oder „ohne Verschlüsselung – nur internes Relay“. Die letzte Option muss ausdrücklich bestätigt werden und erlaubt keine Anmeldung mit Benutzername und Passwort. |
| CA-Zertifikat (PEM) | optional; nötig, wenn das Serverzertifikat von einer internen CA stammt. Die Zertifikatsprüfung ist nicht abschaltbar. |
| Benutzername, Passwort | Das Passwort wird verschlüsselt gespeichert und nie angezeigt. Leer lassen = unverändert; „Passwort löschen“ entfernt es. |
| Absenderadresse, Absendername, Antwortadresse | Absenderadresse ist Pflicht, sobald der Versand aktiv ist |
| Zustellversuche, Zeitlimit | Standard 6 Versuche; Abstände 1 min, 5 min, 15 min, 1 h, 4 h |

**Testversand:** Schickt eine Testnachricht an eine frei wählbare Adresse und meldet Erfolg oder den Fehler des Servers. Der Test wird protokolliert.

**Verhalten im Betrieb:** E-Mails werden zusammen mit dem auslösenden Vorgang gespeichert und anschließend vom Hintergrunddienst versendet. Fällt der Mailserver aus, wird der Versand mit wachsenden Abständen wiederholt. Nach dem letzten Versuch gilt die Nachricht als „fehlgeschlagen“, und alle Personen mit dem Recht `system.smtp.manage` erhalten eine Benachrichtigung (Glocke).

**Rechnungsversand (ab 0.3.4, Festlegung B-13):** Ist der E-Mail-Versand nicht eingerichtet oder deaktiviert, lehnt die Anwendung den Versand von Rechnungen per E-Mail ab, statt sie unbemerkt in der Warteschlange liegen zu lassen; der Postweg über die Druckliste bleibt möglich. Die PDFs und E-Mails eines Sammelversands bereitet der Hintergrunddienst vor (Aufgabe `verein.invoice_deliveries_process`, sofort angestoßen und minütlich als Rückfall). Läuft der Hintergrunddienst nicht, bleiben angestoßene Versände im Zustand „wird vorbereitet“; ein Einzelversand aus der Liste wird dagegen sofort vorbereitet. Scheitert die Vorbereitung (z. B. PDF), zeigt die Rechnung „Vorbereitung fehlgeschlagen“, das Audit-Protokoll enthält `invoice.delivery.failed`, Einzelheiten stehen im Protokoll des Hintergrunddienstes; die Rechnung gilt dann wieder als „noch zu versenden“.

## 8. E-Mail-Vorlagen

**sys → Anbindungen → E-Mail-Vorlagen** (Recht `config.templates.manage`)

- Version 0.1.0 enthält die interne Vorlage **„Benachrichtigung per E-Mail“**; ab 0.9.2 nutzen sie alle Benachrichtigungen, die eine Person in ihren Benutzereinstellungen auch per E-Mail gewählt hat (Betreff „Neuer Hinweis: ‹Art›“). Ab 0.3.4 kommen die Vorlagen an Mitglieder **„Rechnung per E-Mail“** (`rechnung_versand`) und **„Storno per E-Mail“** (`storno_versand`) hinzu, ab 0.7.1 **„Zahlungserinnerung und Mahnung per E-Mail“** (`mahnung_versand`, Platzhalter `{{dokument}}`, `{{mahnnummer}}`, `{{summe}}`, `{{frist}}`), ab 0.7.3 **„Zuwendungsbestätigung per E-Mail“** (`zuwendungsbestaetigung_versand`, Platzhalter `{{dokument}}`, `{{bestaetigungsnummer}}`, `{{summe}}`; nur für maschinell erstellte Bestätigungen, solche mit Unterschrift gehen immer per Post); das PDF hängt jeweils an. Sie werden bei der Installation bzw. beim Update angelegt, falls sie fehlen, und danach nie überschrieben. Vorlagen für die Vorabinformation zur Lastschrift und Portal-Bestätigungen folgen mit ihren Phasen.
- Platzhalter in doppelten geschweiften Klammern: `{{vorname}}`, `{{nachname}}`, `{{verein}}`, für den Rechnungsversand `{{name}}` (Empfänger), `{{mitgliedsnummer}}`, `{{dokument}}` (z. B. Beitragsrechnung), `{{rechnungsnummer}}`, `{{stornonummer}}`, `{{betrag}}`, `{{faelligkeit}}` und `{{zahlungshinweis}}` (bei Überweisung mit Bankverbindung und Verwendungszweck) sowie nur intern `{{betreff}}`, `{{hinweis}}`, `{{link}}`. Unbekannte Platzhalter, interne Platzhalter in Vorlagen an Mitglieder und fehlende Pflichtplatzhalter werden beim Speichern abgewiesen. Werte werden beim Einsetzen maskiert; Vorlagen können keinen Code ausführen.
- **Vorschau mit Beispieldaten** zeigt den eingegebenen Text mit fiktiven Werten.
- Jede Änderung erhöht die Version; versendete Nachrichten merken sich die verwendete Version.

## 9. Einstellungen

**sys → System → Einstellungen** (Recht `system.settings.manage`)

| Einstellung | Standard | Bereich / Hinweis |
|---|---|---|
| Abmeldung nach Inaktivität | 30 min | 5–480 min |
| Maximale Sitzungsdauer | 10 h | 1–24 h |
| Sperre lokaler Konten nach Fehlversuchen | 5 | 3–20 |
| Sperrdauer | 15 min | 1–1440 min |
| Anmeldeversuche je IP-Adresse (15 Minuten) | 20 | 5–1000 |
| Öffentliche Adresse der Anwendung | leer | z. B. `https://verein.example.invalid`; Grundlage für Links in E-Mails. Ohne Adresse enthalten E-Mails keinen Link. |
| VAMIREO-Anwendungen | VAMIREO.doku, VAMIREO.erp, VAMIREO.project ohne Adresse | Liste mit Name und Adresse, bis zu 20 Einträge, Reihenfolge mit den Pfeilen. Ein Eintrag erscheint unten in der Navigation nur mit Adresse. Nur `https://` (im Testbetrieb auch `http://localhost`). Links öffnen sich in einem neuen Tab und übergeben keine Anmeldedaten. |
| Aufbewahrung des Audit-Protokolls | 24 Monate | 6–120 Monate; Grundlage für `purge-audit-log` (siehe 10) |
| Gelesene Benachrichtigungen löschen nach | 90 Tage | 7–730 Tage; täglich um 02:17 Uhr |

**Tägliche Rechnungsentwürfe (ab 0.3.1):** Der Hintergrunddienst (Celery beat im Dienst `worker`) erzeugt täglich um 05:23 Uhr (Europe/Berlin) die fälligen Rechnungen als Entwurf (Benutzerhandbuch §8.5). Der Lauf ist wiederholbar und erzeugt nichts doppelt; fällt er aus, holt der nächste Lauf oder „Fällige jetzt erzeugen“ die Zeiträume nach (höchstens 12 je Zuordnung, darüber hinaus Meldung als Fall zur Prüfung). Er versendet nichts. Personen mit `billing.prepare` oder `billing.approve` erhalten eine Benachrichtigung, wenn neue Entwürfe entstanden sind.
| Update-Mitteilungen | ein | siehe 12 |

Die Zwei-Faktor-Pflicht für Administration ist immer an und erscheint deshalb nicht als Einstellung.

**Bankabruf-Simulation (ab 0.4.4):** Die Umgebungsvariable `VEREIN_BANKING_SIMULATION` in `.env` (Vorgabe `false`)
schaltet unter Finanzen → Bankzugänge einen **Simulationsadapter** frei: erfundene Konten mit Beispiel-IBANs und
erfundene Umsätze, keine Verbindung zu einer Bank, überall als „Simulation“ gekennzeichnet. **Nur auf Test- oder
Schulungsinstallationen einschalten, nie im Echtbetrieb:** übernommene simulierte Umsätze lassen sich nur stornieren,
nicht löschen. Nach dem Ändern `docker compose up -d` ausführen. Die Variable gilt für die ganze Installation; sie
erscheint bewusst nicht als Einstellung in der Oberfläche.

**FinTS-Abruf, nur lesend (ab 0.9.1, ADR 0001, FT-1 bis FT-8):** holt Kontostand und Umsätze direkt bei der Bank;
Zahlungen, Überweisungen und Lastschriften gibt es darüber nicht (Lastschriften weiter als Datei). Drei Dinge müssen
zusammenkommen, sonst erscheint FinTS nirgends als verfügbar:

1. **Schalter und Positivliste in `.env`:** `VEREIN_BANKING_FINTS=true` und `VEREIN_FINTS_ALLOWED_HOSTS` mit den
   Hostnamen der FinTS-Server laut Bank (durch Komma getrennt, z. B. `fints.bank-a.example, banking.bank-b.example`).
   Danach `docker compose up -d`. Die Liste schützt davor, dass über die Oberfläche eine fremde Adresse eingetragen
   wird, an die PIN und Anmeldename gingen.
2. **Produkt-ID** unter **sys → Bankanbindung** (Recht `system.settings.manage`, Ansehen mit
   `system.settings.read`). Sie kommt mit der Registrierung bei der Deutschen Kreditwirtschaft und wird nur gekürzt
   angezeigt.
3. **Banken** unter sys → Bankanbindung: Name, Bankleitzahl (8 Ziffern) und FinTS-Adresse (nur `https://`, Server aus
   der Positivliste). Die Angaben stammen von der Bank (OE-04); es ist nichts vorbelegt. Eine Bank, die noch von
   Bankzugängen genutzt wird, lässt sich nicht löschen und ihre Bankleitzahl nicht ändern, nur deaktivieren.

**Abnahme AT-05 (FT-6):** Je Bank gibt es das Feld „Abnahme AT-05 bestanden am“. Bis es gesetzt ist, zeigen die
Bankzugänge dieser Bank den Hinweis „Mit dieser Bank noch nicht abgenommen“; Abrufe sind trotzdem möglich, damit der
Test selbst laufen kann. **Den ersten Abruf mit einem echten Vereinskonto nur nach ausdrücklicher Freigabe durch den
Vorstand durchführen** (V-F-08) und das Ergebnis mit dem Kontoauszug der Bank vergleichen (Umsätze, Saldo).

**Sicherheit:** Die Verbindung geht nur per HTTPS mit Zertifikatsprüfung (nicht abschaltbar), ohne Weiterleitungen,
mit Zeitlimit. PIN und TAN werden nie gespeichert, protokolliert oder wiederholt gesendet; den Dialogstand mit der
Bank legt die Anwendung ohne PIN verschlüsselt (Master-Key) am Bankzugang ab. Am Vorgang bleiben nur die
Rückmeldecodes der Bank mit gekürztem Text (FT-7), z. B. „9931 Sperrung des Kontos …“; Ziffernfolgen ab fünf Stellen
werden unkenntlich gemacht. Eine Bildgrafik für photoTAN wird nur gehalten, solange der Vorgang offen ist.
Fehlermeldungen der Bibliothek erscheinen weder in der Oberfläche noch im Log.

## 10. Audit-Protokoll

**sys → System → Audit-Protokoll** (Recht `audit.read`)

- Erfasst Anmeldungen und Fehlversuche, Rollenvergaben und -entzüge sowie jede Änderung im Bereich sys.
- Einträge enthalten Akteur, Zeitpunkt, Aktion und Objektverweis, aber keine Passwörter und keine vertraulichen Werte.
- Die Einträge sind durch eine Hash-Kette verknüpft; die Datenbankrolle der Anwendung darf sie nur anlegen. „Integrität prüfen“ prüft die Kette, auf der Kommandozeile `verein-cli verify-audit`.
- Filter nach Aktion, Objekt und Zeitraum; **Export CSV** mit dem zusätzlichen Recht `audit.export` (wird selbst protokolliert).
- Einträge älter als die Aufbewahrungsfrist entfernt der Befehl

  ```bash
  docker compose run --rm migrate verein-cli purge-audit-log --dry-run
  ```

  ```bash
  docker compose run --rm migrate verein-cli purge-audit-log
  ```

  `--dry-run` zeigt nur die Anzahl. Der Befehl hinterlässt den Eintrag `audit.purged`.

## 11. Systeminformationen

**sys → System → Systeminformationen** (Recht `system.info.read`) zeigt Version, Umgebung, Datenbankversion, Migrationsstand und die Erreichbarkeit von Redis – keine Zugangsdaten.

## 12. Update-Mitteilungen per E-Mail

VAMIREO.verein informiert alle Mitarbeitenden per E-Mail, sobald eine neue Version läuft.

- **Empfänger:** alle aktiven Benutzerkonten mit E-Mail-Adresse, lokal und aus dem AD, unabhängig von Rollen. Deaktivierte Konten und Konten ohne E-Mail-Adresse erhalten nichts.
- **Inhalt:** Betreff „VAMIREO.verein ‹Version›: Neuerungen“, persönliche Anrede und die Änderungen der Version aus dem Changelog – derselbe Text wie unter sys → Info → Software-Info, als reiner Text. Wurden beim Update Versionen übersprungen, enthält die Mitteilung alle Versionen seit der zuletzt gemeldeten. Ist die öffentliche Adresse gesetzt (9), steht ein Link auf die Software-Info darunter. Die Mitteilung enthält keine Mitgliederdaten.
- **Zeitpunkt:** Der Hintergrunddienst prüft beim Start und danach alle 5 Minuten. Jede Version wird **genau einmal** gemeldet, jede Person erhält sie höchstens einmal – auch nach Neustarts. Nach einem Rückgriff auf eine ältere Version wird nichts versendet.
- **Voraussetzung:** Der E-Mail-Versand (7) ist eingerichtet und aktiv. Solange er aus ist, wird gewartet; sobald er eingeschaltet wird, geht die Mitteilung für die laufende Version hinaus.
- **Abschalten:** sys → Einstellungen → „Update-Mitteilungen“. Wird die Option später wieder eingeschaltet, geht die Mitteilung für die laufende Version hinaus, falls diese noch nicht gemeldet wurde.
- **Nachweis:** Die Nachrichten laufen wie alle E-Mails über die Versandwarteschlange mit Wiederholungen (7). Der Versand der Mitteilung wird im Audit-Protokoll als `release.notified` mit Version und Anzahl der Empfänger festgehalten.
## 13. Software-Info und Handbuch

**sys → Info** (für alle angemeldeten Personen; auch über das Profilmenü „Info und Handbuch“)

- **Software-Info:** Version, Projektstatus und die Änderungen je Version. Quelle sind `VERSION`, `docs/ENTWICKLUNGSPLAN.md` und `CHANGELOG.md`; sie werden beim Bau übernommen und passen immer zur installierten Version.
- **Handbuch:** Benutzerhandbuch und Administrationshandbuch (nur mit Verwaltungsrechten) mit Inhaltsverzeichnis, **Suche** über beide Handbücher und **Druckansicht**. Die Suche läuft im Browser; Suchbegriffe werden nicht an den Server gesendet.
- **Hilfe zur Seite (ab 0.9.2):** Das „?“ neben dem Seitentitel öffnet den passenden Abschnitt im Handbuch in einem neuen Tab; Seiten unter sys verweisen auf dieses Administrationshandbuch. Ein Test prüft beim Bau, dass jeder Verweis auf einen vorhandenen Abschnitt zeigt – wer eine Überschrift im Handbuch umbenennt, passt `frontend/src/components/help/help.ts` im selben Commit an.

## 14. Vereinseinstellungen: Nummern und Zusatzfelder

**sys → Vereinseinstellungen → Nummern und Zusatzfelder** (Recht `system.association.manage`, in der Rolle „Systemadministration“ enthalten). Die Seite enthält keine Mitglieder- oder Rechnungsdaten.

**Mitgliedsnummernkreis**

| Feld | Bedeutung |
|---|---|
| Automatische Vergabe anbieten | Zeigt in der Mitgliedsmaske „Nummer automatisch aus dem Nummernkreis vergeben“; der WISO-Import vergibt dann Nummern für Zeilen ohne Nummer. Ohne Häkchen werden Nummern nur von Hand eingetragen. |
| Präfix | optional, Buchstaben, Ziffern, Bindestrich (z. B. `M`) |
| Nächste Nummer | frühester Startwert; die Vergabe setzt in jedem Fall oberhalb der höchsten vergebenen Nummer fort |
| Mindeststellen | mit führenden Nullen auffüllen (z. B. 4 → `M0007`, nur ohne Tausenderpunkt sinnvoll) |
| Tausenderpunkt wie in WISO | voreingestellt: Nummern in der WISO-Schreibweise `10.081` |

Die Seite zeigt die **höchste vergebene Nummer** in dieser Schreibweise (auch importierte) und die **nächste Nummer**. Lücken werden nicht aufgefüllt. **Einmal vergebene Nummern werden nie wiederverwendet**, auch nicht nach Archivierung oder Änderung. Entscheidung des Vereins (OE-08): Die Nummern behalten die WISO-Schreibweise mit Tausenderpunkt; ob neue Nummern automatisch vergeben werden, legt der Verein mit dem Häkchen fest.

**Dokumenttypen und Rechnungsnummern** (ab 0.3.3, Festlegungen S-1 und S-3)

Je Dokumenttyp ein eigener Nummernkreis im Format `Präfix-Jahr-laufende Nummer`. Voreinstellung:

| Dokumenttyp | Überschrift | Präfix | Beispiel | Verwendung |
|---|---|---|---|---|
| Beitragsrechnung | Beitragsrechnung | `BR` | `BR-2027-00001` | Beiträge und Spenden aus dem Pool (ohne Umsatzsteuer, ohne E-Rechnung) |
| Rechnung | Rechnung | `RE` | `RE-2027-00001` | selbst hinterlegte Erlöse (ab 0.3.5) |
| Storno | Storno | `ST` | `ST-2027-00001` | Storno einer festgeschriebenen Rechnung |
| Mahnung | Mahnung | `MA` | `MA-2027-00001` | Zahlungserinnerung und Mahnungen (ab 0.7.1); Nummer bei der Freigabe des Schreibens, Jahr des Briefdatums. Die Überschrift im Schreiben ist die Stufe (Zahlungserinnerung, 1. Mahnung, 2. Mahnung) |
| Zuwendungsbestätigung | Zuwendungsbestätigung | `ZB` | `ZB-2027-00001` | Einzel- und Sammelbestätigungen über Geldzuwendungen (ab 0.7.3); Nummer bei der Freigabe, Jahr des Ausstellungsdatums. Die Überschrift im Dokument gibt das amtliche Muster vor |

Einstellbar sind **Überschrift** (erscheint auf dem Dokument), **Präfix** (Buchstaben und Ziffern, je Typ verschieden) und **Stellen der laufenden Nummer** (3 bis 9). Die Nummer wird erst beim **Festschreiben** vergeben, lückenlos: Schlägt eine Festschreibung fehl, wird die Nummer nicht verbraucht. Die laufende Nummer beginnt jedes Kalenderjahr (Jahr des Rechnungsdatums) bei 1. Bereits vergebene Nummern ändern sich bei einer Änderung nicht; die laufende Nummer zählt weiter. Die Seite zeigt die nächste Nummer je Typ. Jede Änderung steht im Audit-Protokoll (`config.document_numbers.updated`).

**Zusatzfelder (WISO INDIVIDUELL1–20)**

Die 20 Zusatzfelder werden hier beschrieben. Der WISO-Import übernimmt die WISO-Felder INDIVIDUELL1–20 nicht (Festlegung des Vereins); die Felder hier sind für eigene Angaben des Vereins und werden beim WISO-Export als INDIVIDUELL1–20 geschrieben. Je Feld: **Beschriftung**, **Typ** (Text, Datum, Zahl, Auswahl, Ja/Nein), bei Auswahl die **Auswahlwerte** (ein Wert je Zeile), **Pflichtfeld** und **In der Mitgliedsmaske anzeigen**.

- Ausgeblendete Felder erscheinen in der Mitgliedsmaske nur noch, wenn ein Wert vorhanden ist; die Werte bleiben gespeichert und gehen beim WISO-Export mit hinaus.
- Ein **Typwechsel** ist nur möglich, wenn alle vorhandenen Werte zum neuen Typ passen; sonst nennt die Meldung die Anzahl der abweichenden Einträge (ohne Inhalte).
- Pflichtfelder gelten beim Speichern in der Mitgliedsmaske.

## 14a. Mitgliederportal (ab 0.6.0)

**sys → Vereinseinstellungen → Mitgliederportal** (Rechte `system.portal.read` zum Ansehen, `system.portal.manage` zum
Ändern; beide in der Rolle „Systemadministration“). Die Seite enthält keine Mitgliederdaten.

Das Portal liegt unter **`https://<host>/portal/`**, also auf derselben Adresse wie die interne Anwendung (Entscheidung
des Vereins W-1). Es ist nach Installation und Update **ausgeschaltet**; Besucher sehen dann nur „Das Portal ist derzeit
nicht verfügbar.“ Das Portal zeigt **Begrüßung, Rechtstexte und Impressum** und ab 0.6.1 den **Aufnahmeantrag**
(Bearbeitung im Bereich verein, Benutzerhandbuch §11). Die Beitragsänderung folgt mit 0.6.2. **Veröffentlichen Sie das Portal erst nach der Abnahme (0.6.3) und
Ihrer Freigabe.**

**Status:** Schalter „Portal einschalten“ / „Portal ausschalten“. Einschalten geht erst, wenn alles vorhanden ist; die
Seite listet, was fehlt:

- eigener Vereinsname, Anschrift, E-Mail-Adresse und mindestens eine vertretungsberechtigte Person (sys → Organisation),
- je eine gültige Fassung von Satzung, Beitragsordnung und Datenschutzhinweisen (unten auf der Seite),
- öffentliche Adresse der Anwendung (sys → System → Einstellungen),
- eingeschalteter E-Mail-Versand (sys → Anbindungen → E-Mail-Versand).

**Texte und Grenzwerte:**

| Feld | Bedeutung |
|---|---|
| Begrüßung auf der Startseite | Text des Vereins; Absätze durch Leerzeilen |
| Ergänzung zum Impressum | z. B. inhaltlich verantwortliche Person. Name, Anschrift, Kontakt, Vereinsregister, Vertretung und USt-IdNr. kommen aus sys → Organisation |
| Sammelpostfach | E-Mail-Adresse des Vereins für Hinweise auf neue Anträge, nur mit Referenz und Link (W-12, ab 0.6.1). Leer: kein Hinweis per E-Mail, nur die Benachrichtigung in der Anwendung |
| Mindestausfüllzeit | schneller abgeschickte Formulare werden still verworfen (Voreinstellung 5 Sekunden) |
| Anträge je IP-Adresse und Stunde | Voreinstellung 5 |
| Bestätigungsmails je Adresse und Tag | Voreinstellung 3 |

Gespeichert werden nur HMAC-Werte von IP-Adressen und E-Mail-Adressen; abgelaufene Bestätigungen löscht ein nächtlicher
Job nach 7 Tagen, Zählereignisse nach 2 Tagen. Externe Dienste wie CAPTCHA werden nicht verwendet.

**Rechtstexte:** Satzung, Beitragsordnung und Datenschutzhinweise als PDF (höchstens 10 MB, mit Virenprüfung). Jede
Fassung erhält eine Bezeichnung (z. B. „Fassung vom 12.03.2027“) und ein „gültig ab“. Es gilt die Fassung mit dem
spätesten „gültig ab“ bis heute; eine neue Fassung muss später gelten als die letzte. Fassungen sind unveränderlich.
Eine noch nicht gültige Fassung kann mit Grund **zurückgezogen** werden; die Datei bleibt gespeichert. Anträge
speichern ab 0.6.1, welche Fassung bestätigt wurde.

**Sicherheit:** Der mitgelieferte Proxy hat für `/portal/` und die Portal-Schnittstelle (`/api/public/v1/portal/`)
eigene Abschnitte mit einer engeren Anfragegrenze (5 je Sekunde und Adresse, Spitzen bis 20). Das Portal liest keine
Anmeldung der internen Anwendung. Der Verein hat entschieden, dass die interne Anwendung einschließlich sys weiter aus
dem Internet erreichbar bleibt (W-1); das weicht von der Empfehlung im Pflichtenheft ab (V-P-01). Eine spätere Trennung
(eigene Subdomain oder Beschränkung von `/app/` auf bestimmte Netze) ist allein über den externen Reverse-Proxy möglich.
Jede Änderung steht im Audit-Protokoll (`config.portal.updated` ohne Texte, `config.portal.document_added`,
`config.portal.document_withdrawn`, `config.portal.document_rejected`).

**Aufnahmeanträge (ab 0.6.1):** Das fachliche Recht `portal.applications` gehört bei Neuinstallation zur Rolle
„Mitgliederverwaltung“ (W-11). **Bestehende Rollen erhalten es beim Update nicht**: Ergänzen Sie es unter sys → Rollen
bei der Rolle, die Anträge bearbeiten soll. Die Annahme legt Mitglied, Beitrag und Bankverbindung an; weitere Rechte sind
dafür nicht nötig, jede Annahme steht im Audit-Protokoll. Neue E-Mail-Vorlagen unter sys → E-Mail-Vorlagen:
`portal_antrag_bestaetigen`, `portal_antrag_zustimmung` (gesetzliche Vertretung), `portal_antrag_eingang`,
`portal_antrag_rueckfrage`, `portal_antrag_annahme`, `portal_antrag_ablehnung` und `portal_antrag_intern`
(Sammelpostfach). Bankdaten gehören nicht in die Vorlagen. Nachweise liegen verschlüsselt in der Dokumentablage
(`antraege/`, Teil der Datensicherung); unbestätigte Anträge löscht der nächtliche Job nach 7 Tagen mit ihrem Nachweis.
Prüfen Sie nach dem Einschalten, dass der E-Mail-Versand zustellt: Ohne Bestätigungsmail geht kein Antrag ein.

**Beitragsänderungen (ab 0.6.2):** kein neues Recht; wer `portal.applications` hat, bearbeitet auch Anträge auf
Beitragsänderung unter Mitglieder → Beitragsänderungen. Neue E-Mail-Vorlagen: `portal_aenderung_link` (Einmallink,
30 Minuten), `portal_aenderung_eingang`, `portal_aenderung_rueckfrage`, `portal_aenderung_genehmigt`,
`portal_aenderung_ablehnung` und `portal_aenderung_intern` (Sammelpostfach). Mitglieder erhalten den Link nur an die
beim Verein hinterlegte Adresse; ohne Adresse bleibt nur der schriftliche Weg. Abgelehnte und zurückgezogene Anträge
(Aufnahme und Beitragsänderung) erscheinen 6 Monate nach der Entscheidung in der Löschliste (W-13).

## 14b. Portal hinter dem Reverse-Proxy: Betrieb und Einschalten (ab 0.6.3)

Das Portal liegt unter `/portal/` auf derselben Adresse wie die Anwendung (W-1). Auf Wunsch des Vereins ist auch die
interne Anwendung einschließlich sys aus dem Internet erreichbar (W-1a, W-1b; Abweichung von V-P-01, OE-07).

**Externer Reverse-Proxy (TLS):** Beispiel in `INSTALLATION.md` §3.5. Zusätzlich empfohlen:

| Einstellung | Zweck |
|---|---|
| Nur HTTPS, HTTP leitet auf HTTPS um; `Strict-Transport-Security: max-age=31536000` am Reverse-Proxy | Verbindung immer verschlüsselt (HSTS setzt nur der Reverse-Proxy, weil nur er TLS kennt) |
| `client_max_body_size` mindestens `12m` | Nachweise im Aufnahmeantrag bis 10 MB; mit dem Standardwert von 1 MB scheitert der Upload |
| `X-Forwarded-For $proxy_add_x_forwarded_for` und `VEREIN_TRUSTED_PROXIES` passend (INSTALLATION.md §3.5) | Grenzwerte je Besucher statt für alle gemeinsam |
| keine Zwischenspeicherung (Cache) für `/api/` und `/portal/` | Antworten enthalten persönliche Angaben bzw. einmal gültige Links |

Der mitgelieferte nginx setzt die Sicherheits-Header (Content-Security-Policy, X-Frame-Options, Permissions-Policy,
Cross-Origin-Opener-Policy und -Resource-Policy, Referrer-Policy, nosniff), begrenzt Anfragen (Anmeldung 10 je Minute,
Portal-Schnittstelle 5 je Sekunde mit Spitzen bis 20, übrige Schnittstelle 20 je Sekunde) und die Größe (Portal 12 MB,
sonst 2 MB). Die Anwendung selbst begrenzt Anträge je Adresse und Stunde und Bestätigungsmails je Adresse und Tag
(Portal-Einstellungen).

**Prüfen nach Installation und Update:** `scripts/check-security.sh http://127.0.0.1:8490` auf dem Server prüft
Header, Schnittstellen ohne Anmeldung, versteckte Pfade, Größen- und Anfragegrenzen. Das Skript verändert keine Daten.
Die CI führt es bei jeder Version gegen den vollständigen Stack aus, dazu einen automatischen Schwachstellenscan (OWASP
ZAP) von Portal und Anwendung.

**Checkliste vor dem Einschalten** (sys → Vereinseinstellungen → Mitgliederportal):

1. Voraussetzungen auf der Seite erfüllt (Organisation, Impressum, drei Rechtstexte, öffentliche Adresse mit
   `https://`, E-Mail-Versand).
2. Die Seite aus dem Internet geöffnet: Sie zeigt eine öffentliche Adresse (sonst `VEREIN_TRUSTED_PROXIES` anpassen).
3. Probe-E-Mail aus sys → E-Mail-Versand kommt an; Link in einer Test-E-Mail führt auf `https://<host>/portal/`.
4. Beiträge mit „Im Portal anbieten“ gekennzeichnet; E-Mail-Vorlagen `portal_…` geprüft.
5. Recht `portal.applications` an die Personen vergeben, die Anträge bearbeiten; Sammelpostfach eingetragen; für diese
   und alle anderen Konten mit Zugriff auf Mitglieder-, Bank- oder Buchhaltungsdaten „Zwei-Faktor verlangen“ (ab 0.6.4).
6. `scripts/check-security.sh` ohne Fehler.
7. Datensicherung aktuell.

Erst dann einschalten. Das Ausschalten wirkt sofort; offene Anträge bleiben erhalten.

**Restrisiken (Stand 0.6.4):** Die interne Anwendung ist aus dem Internet erreichbar. Konten mit Administrationsrechten
melden sich immer mit zweitem Faktor an; fachliche Konten nur, wenn die Administration es für das Konto verlangt (ab
0.6.4, OE-34, §2 „Zwei-Faktor verlangen“). Bitte für alle Konten mit Zugriff auf Mitglieder-, Bank- oder
Buchhaltungsdaten einschalten, bevor das Portal eingeschaltet wird.
Nicht automatisch gescannt wurde die interne Schnittstelle mit Anmeldung; ihre Rechte prüfen die automatischen Tests
je Endpunkt. Die Antwortzeit der Beitragsänderung kann sich je nachdem, ob ein Link verschickt wird, um Millisekunden
unterscheiden; die Grenzwerte je Adresse und Tag begrenzen das Ausprobieren.

## 14c. Übungsinstallation (ab 0.9.4)

Für Schulung und zum Ausprobieren gibt es eine **getrennte Übungsinstallation** mit erfundenen Daten (Entscheidungen
AB-2, AB-3). Sie läuft neben der echten Installation auf demselben Docker-Host, aber als eigenes Compose-Projekt
`vamireo-verein-uebung` mit eigener Konfiguration (`.env.uebung`), eigenen Secrets (`secrets-uebung/`), eigener Datenbank
und eigenem Port (Voreinstellung **8491**). Die echte Installation bleibt unberührt.
Sie braucht etwa so viel Arbeitsspeicher wie die echte Installation (mit Virenprüfung rund 4 GB); bitte vorher prüfen,
ob der Docker-Host das zusätzlich hat, und die Übung nach der Schulung mit `scripts/uebung.sh stoppen` anhalten.

Im Projektverzeichnis (dieselbe Version wie die echte Installation):

```bash
scripts/uebung.sh anlegen
```

Das Skript legt `.env.uebung` an (Übungsmodus an, Bankabruf-Simulation an, FinTS aus), erzeugt eigene Secrets, startet
die Dienste, legt den Übungsadministrator `uebung.admin` an und füllt die Datenbank mit erfundenen Daten: Verein
„Übungsverein Musterstadt e. V.“, etwa 60 Mitglieder und Kontakte mit Familien, Minderjährigen, Ausgetretenen, Gruppen,
Funktionen und Ehrungen, Beiträge mit Lastschrift und Überweisung, ein abgerechnetes Jahr mit Rechnungen, Zahlungen,
einer Rücklastschrift und offenen Posten, Bankkonto und Kasse mit Umsätzen, Buchungen, Belegen, einer Spende, einem
Förderprojekt, Budgets und Mahnvorschlägen. Für jede Standardrolle außer der Administration gibt es ein Übungskonto (`uebung.mitglieder`,
`uebung.beitraege`, `uebung.abrechnung`, `uebung.finanzen`, `uebung.buchhaltung`, `uebung.kassenpruefung`), dazu
`uebung.vorstand` und `uebung.vorstand2` mit der Rolle „Übung Vorstand“ (Löschliste, Auskunft, Abrechnungs- und
Buchhaltungseinstellungen; zwei Konten, damit Vorschlag und Freigabe durch verschiedene Personen geübt werden können).
Alle Übungskonten haben dasselbe zufällige Passwort und keinen zweiten Faktor; das Passwort steht in
`secrets-uebung/uebung_passwort`. Ist die Virenprüfung beim Füllen noch nicht bereit, fehlen die Beispielbelege; das
Skript meldet das. Enthält die Datenbank schon Fachdaten, verweigert die
Anwendung das Füllen.

Die Übung erreichen Sie wie die echte Installation über den Reverse-Proxy (eigener Hostname, z. B.
`uebung.verein.example`) oder nur lokal auf dem Docker-Host. Bitte die Übung **nicht** ohne Zugangsschutz ins Internet
stellen; die Übungskonten teilen ein Passwort.

**Kennzeichnung und Sperren im Übungsmodus** (`VEREIN_TRAINING_MODE=true`):

- Jede Seite zeigt oben das rote Band **„ÜBUNG – erfundene Daten“**, der Browser-Tab beginnt mit „ÜBUNG –“.
- Jedes PDF (Rechnungen, Mahnungen, Listen, Auswertungen) trägt auf jeder Seite das Band „ÜBUNG – erfundene Daten –
  kein gültiges Dokument“ und ein großes „ÜBUNG“.
- **E-Mails werden nicht versendet.** Sie entstehen mit „[ÜBUNG]“ im Betreff und bleiben im Versandprotokoll als
  „ausstehend“ stehen; der Test unter sys → E-Mail-Versand ist gesperrt.
- **Kein Bankabruf:** FinTS ist ausgeschaltet, die Bankabruf-Simulation an.
- Lastschriftdateien heißen `UEBUNG-NICHT-EINREICHEN-…`; bitte nie im Onlinebanking hochladen.
- Das Portal der Übung zeigt ebenfalls das Band.

Weitere Befehle: `scripts/uebung.sh stoppen` hält die Übung an, `scripts/uebung.sh starten` startet sie wieder,
`scripts/uebung.sh entfernen` löscht sie samt Daten, Secrets und `.env.uebung` (Rückfrage „ÜBUNG“). Zum Zurücksetzen
nach einer Schulung: entfernen und neu anlegen. Die Übung wird mit der echten Installation aktualisiert, indem Sie nach
dem Update `scripts/uebung.sh entfernen` und `scripts/uebung.sh anlegen` ausführen; Übungsdaten werden nicht
gesichert.

**Nie** `VEREIN_TRAINING_MODE=true` in der `.env` der echten Installation setzen: Dann gehen keine E-Mails hinaus und
alle PDFs tragen „ÜBUNG“. Umgekehrt verweigert `scripts/uebung.sh` den Start, wenn `.env.uebung` nicht auf das Projekt
`vamireo-verein-uebung`, eigene Secrets und den Übungsmodus zeigt.

## 14d. Kurzanleitung Systemadministration (ab 0.9.4)

Die Kurzanleitungen der fachlichen Rollen stehen im Benutzerhandbuch, Abschnitt 12. Für die Administration (Rolle
„Systemadministration“, nur lokale Konten mit zweitem Faktor):

1. **Neue Person einrichten:** sys → Benutzer; bei AD-Anmeldung entsteht das Konto bei der ersten Anmeldung, sonst
   **Lokales Konto anlegen** mit Startpasswort (§2). Danach auf der Seite des Benutzers die **fachliche Rolle**
   zuweisen (§3). Die Administration weist Rollen zu, gibt sich selbst aber keine.
2. **Person verlässt den Verein oder ein Amt:** Rolle entziehen oder Konto **deaktivieren**; laufende Sitzungen enden
   sofort (§2). Bei Verlust des Smartphones: **Zwei-Faktor-Anmeldung zurücksetzen** (durch eine andere Person).
3. **Nach jedem Update:** Software-Info lesen (§13); neue Rechte werden bestehenden Rollen nicht automatisch gegeben –
   bei Bedarf unter sys → Rollen und Rechte ergänzen.
4. **Regelmäßig prüfen:** sys → **Versandprotokoll** auf fehlgeschlagene E-Mails (§6), sys → **Systeminformationen**
   auf Warnungen (§11), die Datensicherung (`INSTALLATION.md` §5).
5. **Audit-Protokoll** (§10) bei Fragen „wer hat was geändert“; die Hash-Kette prüft
   `docker compose exec backend verein-cli verify-audit`.
6. **Schulung vorbereiten:** Übungsinstallation anlegen (§14c) und den Teilnehmenden die Übungskonten nennen.

## 15. Noch nicht enthalten

- Gemeinsame Anmeldung über den VAMIREO-Anmeldedienst (OpenID Connect), sobald dieser verfügbar ist.
- Weitere Vereinseinstellungen: Banking, Importprofile. Grundgerüst des Portals ab 0.6.0, Aufnahmeantrag ab 0.6.1, Beitragsänderung ab 0.6.2 (§14a); Abnahme und Sicherheitsprüfung mit 0.6.3. Benachrichtigungen per E-Mail je Art sind ab 0.9.2 enthalten (Benutzerhandbuch §1.2).
- Eingang von E-Rechnungen; PDF/A-3 für das ZUGFeRD-PDF (OE-21). Erlöse und Rechnungen mit Umsatzsteuer sind ab 0.3.5 enthalten, die E-Rechnung ab 0.3.8 (§5.3). Festschreibung mit Nummer, Storno, Briefpapier und Rechnungs-PDF mit GiroCode sind ab 0.3.3 enthalten, der Versand per E-Mail und Druckliste ab 0.3.4 (§7). Pool, Zahlungsarten und Textbausteine pflegt die Beitragsverwaltung im Bereich verein (Benutzerhandbuch §8), nicht die Administration.
- Vorlagen einzelner Fördergeber (P-13). Die Löschliste für Personen und Bankdaten und die Auskunft als PDF sind ab 0.5.5 enthalten (§3), die Löschung der Buchhaltungsunterlagen nach 8 bzw. 10 Jahren mit „Aufbewahren bis“ der Förderprojekte ab 0.9.3 (frühestens fällig 01.01.2035; Jahresabschlüsse werden nie gelöscht, LB-4), Auswertungen als XLSX, Mitgliederstatistik, Beitrags-Soll/Ist und Vorjahresvergleich ab 0.7.0. Klassifikation und Buchungen mit Teilpositionen sind ab 0.5.0 enthalten, Vorbelegung, Festschreiben und Periodenabschluss ab 0.5.1, Belege ab 0.5.2, Auswertungen, interne Umsatzübersicht, Kassenbericht und Export für die Kassenprüfung (PDF, CSV) ab 0.5.3, Förderprojekte mit Nachweispaket und geschwärzten Kopien ab 0.5.4 (Benutzerhandbuch §10).
- Abruf bei echten Banken per FinTS: ab 0.9.1 enthalten (nur lesend, siehe 9), aber **noch mit keiner Bank abgenommen** (AT-05); die Bankdaten (OE-04) und die Produkt-ID fehlen noch. Getestet nur mit nachgebildeten Bankantworten. Zuordnungsvorschläge und Umbuchungen sind ab 0.4.3 enthalten; Konten, Kassenbuch und offene Posten sind ab 0.4.0 enthalten, der Kontoauszug-Import ab 0.4.1, SEPA-Mandate und Lastschrift (Datei zum Hochladen im Onlinebanking) ab 0.4.2 (Benutzerhandbuch §6.7, §9.4 bis §9.7).
- Familienbeiträge, die je Haushalt berechnet werden (I-3: Beiträge bleiben je Person). Gruppen, Haushalte, gesetzliche Vertretung, Ehrungen und Jubiläen sind ab 0.7.5 enthalten, Funktionen ab 0.3.7, PDF-Listen ab 0.7.4 (Benutzerhandbuch §6).

Betriebsaufgaben (Datensicherung, Wiederherstellung, Update, Deinstallation) beschreibt `INSTALLATION.md` §5.
