# Rollen und Rechte – VAMIREO.verein

| Merkmal | Wert |
|---|---|
| Stand | 22.12.2026, Version 0.3.5 |
| Quelle der Wahrheit | `backend/app/authz/permissions.py` (Katalog und Standardrollen) |
| Anforderungen | V-R-02, V-R-03, TA-A03, TA-A04, TA-P01, TA-R03, TA-S02 |

## 1. Grundsätze

1. Jede Aktion wird auf dem Server geprüft: Recht und – bei fachlichen Objekten – Sichtbarkeit des Objekts. Fremde Objekte liefern „nicht gefunden“ (keine Auskunft über ihre Existenz).
2. **Neue Konten haben keine Rechte** (TA-A03). Rollen werden nur in der Anwendung vergeben, nie aus AD-Gruppen.
3. **Systemadministration hat keine fachlichen Rechte** und kann sich keine Rollen geben (TA-A04, V-R-02).
4. **Systemrechte (`system.*`) nur für lokale Konten** mit Zwei-Faktor-Anmeldung (TA-P01, TA-P03).
5. Fachliche Benutzer sind auch ohne AD möglich (lokale Konten).
6. **Export, Bankzugriff, Storno, Abschluss und Freigaben sind eigene Rechte** (V-R-02) und nicht in „Bearbeiten“ enthalten.
7. **Vier-Augen-Prinzip** für Zahlungs- und Bankfreigaben: Wer einen Lastschriftstapel erstellt, darf ihn nicht selbst freigeben (geplant, Phase 0.4; OE-06/OE-04).
8. **Geltungsbereich:** eine Installation je Verein, daher gilt jede Zuweisung für den gesamten Verein. Zuweisungen sind historisiert (wer, wann, warum, bis wann).
9. Rechte erscheinen erst im Katalog, wenn die zugehörige Funktion umgesetzt ist (TA-G09).

## 2. Katalog in Version 0.3.5

| Recht | Bereich | Bedeutung | Nur lokal + 2FA |
|---|---|---|---|
| `system.users.read` | System | Benutzer ansehen (ab 0.3.4, OE-12) | ja |
| `system.users.manage` | System | Benutzer anlegen, ändern, sperren, aus dem AD übernehmen, Zwei-Faktor zurücksetzen | ja |
| `system.roles.read` | System | Rollen und Einzelrechte ansehen (ab 0.3.4) | ja |
| `system.roles.manage` | System | Rollen und Einzelrechte pflegen, Rollen zuweisen und entziehen | ja |
| `system.org.read` | System | Vereinsstammdaten, Logo und Briefpapier ansehen (ab 0.3.4) | ja |
| `system.org.manage` | System | Vereinsstammdaten, Logo und Briefpapier ändern (sys → Organisation) | ja |
| `system.ldap.read` | System | Verzeichnisdienst und Windows-Anmeldung ansehen (ab 0.3.4) | ja |
| `system.ldap.manage` | System | Verzeichnisdienst und Windows-Anmeldung ändern, Verbindungstest | ja |
| `system.smtp.read` | System | E-Mail-Versand und Versandprotokoll ansehen (ab 0.3.4) | ja |
| `system.smtp.manage` | System | E-Mail-Versand ändern, Testmail, erneut senden | ja |
| `system.settings.read` | System | Einstellungen ansehen (ab 0.3.4) | ja |
| `system.settings.manage` | System | Einstellungen, Sitzungen, VAMIREO-Anwendungen ändern | ja |
| `system.info.read` | System | Systeminformationen | ja |
| `system.logs.read` | System | technische Protokolle (ohne Personendaten) | ja |
| `system.api_docs.read` | System | interne API-Beschreibung (wenn eingeschaltet) | ja |
| `system.association.read` | System | sys → Vereinseinstellungen ansehen (ab 0.3.4) | ja |
| `system.association.manage` | System | sys → Vereinseinstellungen ändern: Mitgliedsnummernkreis, Dokumentnummern, Zusatzfelder (keine Mitgliederdaten) | ja |
| `system.portal.read` | System | sys → Mitgliederportal ansehen: Einstellungen und Rechtstexte (ab 0.6.0, keine Mitgliederdaten) | ja |
| `system.portal.manage` | System | Portal ein- und ausschalten, Texte, Grenzwerte, Rechtstexte hochladen und zurückziehen (ab 0.6.0) | ja |
| `config.templates.read` | Konfiguration | E-Mail-Vorlagen ansehen, Vorschau (ab 0.3.4) | nein |
| `config.templates.manage` | Konfiguration | E-Mail-Vorlagen ändern | nein |
| `audit.read` | Protokoll | Audit-Protokoll lesen | nein |
| `audit.export` | Protokoll | Audit-Protokoll exportieren | nein |
| `members.read` | Mitglieder | Liste und Mitgliedsmaske ansehen | nein |
| `members.write` | Mitglieder | Mitglieder und Kontakte anlegen und ändern | nein |
| `members.archive` | Mitglieder | archivieren und wiederherstellen | nein |
| `members.export` | Mitglieder | CSV-Export, WISO-Export mit Formelschutz | nein |
| `portal.applications` | Mitglieder | Aufnahmeanträge aus dem Mitgliederportal ansehen (IBAN gekürzt, Nachweis mit Protokoll), Rückfragen stellen, annehmen (legt Mitglied, Beitrag und Bankverbindung an) und ablehnen (ab 0.6.1); ab 0.6.2 auch Anträge auf Beitragsänderung bearbeiten und genehmigen (legt die neue Beitragszuordnung an) | nein |
| `members.import` | Mitglieder | Import WISO und Mitgliederliste (Probelauf, Übernahme, Bericht), WISO-Rohdatenexport | nein |
| `members.functions` | Mitglieder | Funktionen im Verein pflegen (ab 0.3.7), ab 0.7.5 auch Gruppen, Ehrungsarten und Jubiläumsjahre; das Zuordnen am Mitglied braucht `members.write` | nein |
| `members.communicate` | Mitglieder | Rundschreiben (Vereinsmitteilungen, Newsletter) entwerfen, Testmail, versenden, Serienbrief; Verteiler pflegen; erhaltene Rundschreiben am Kontakt sehen (ab 0.7.4, G-4) | nein |
| `members.bank.read` | Mitglieder | Bankverbindungen gekürzt sehen, vollständige IBAN abrufen (mit Audit-Eintrag) (ab 0.3.7) | nein |
| `members.bank.write` | Mitglieder | Bankverbindungen anlegen, ändern, löschen (ab 0.3.7) | nein |
| `contributions.read` | Beiträge | Pool, Zahlungsarten, Textbausteine und Beiträge eines Mitglieds ansehen (ab 0.3.0) | nein |
| `contributions.write` | Beiträge | Pool mit Beträgen, Zahlungsarten und Textbausteine pflegen; Beiträge zuordnen, ändern, beenden (ab 0.3.0) | nein |
| `billing.prepare` | Abrechnung | Rechnungsentwürfe ansehen, fällige Rechnungen erzeugen, Entwürfe neu berechnen und verwerfen (ab 0.3.1); Rechnungen über Erlöse anlegen und als Entwurf bearbeiten (ab 0.3.5); Mahnvorschläge ansehen, Mahnentwürfe erstellen und verwerfen (ab 0.7.1) | nein |
| `billing.approve` | Abrechnung | Rechnungsentwürfe ansehen, freigeben, Freigaben zurücknehmen (ab 0.3.1); freigegebene Rechnungen festschreiben (ab 0.3.3); Mahnentwürfe freigeben – Nummer, PDF (ab 0.7.1) | nein |
| `invoices.cancel` | Abrechnung | Rechnungen ansehen, festgeschriebene Rechnungen stornieren – Storno mit eigener Nummer (ab 0.3.3) | nein |
| `invoices.send` | Abrechnung | Rechnungen ansehen, festgeschriebene Rechnungen und Stornos versenden (E-Mail mit PDF, sonst Druckliste), erneut versenden, Druckliste bearbeiten (ab 0.3.4, B-13); freigegebene Zahlungserinnerungen und Mahnungen versenden und deren Druckliste bearbeiten (ab 0.7.1) | nein |
| `revenues.write` | Abrechnung | Erlöse (z. B. Vermietung, Kurse, Sponsoring) mit Einzelpreis netto und steuerlicher Behandlung pflegen (ab 0.3.5, S-2); ansehen auch mit `billing.prepare` oder `billing.approve` | nein |
| `billing.settings` | Abrechnung | Abrechnungseinstellungen ändern, z. B. das Vier-Augen-Prinzip bei der Freigabe ein- und ausschalten (ab 0.3.2, B-11); Einstellungen des Mahnwesens ändern – Fristen, Mindestbetrag, Gebühren, Texte (ab 0.7.1); in keiner Standardrolle | nein |
| `finance.read` | Finanzen | Konten und Kassen mit Kontostand und Buchungen ansehen (ab 0.4.0) | nein |
| `finance.accounts.manage` | Finanzen | Konten und Kassen anlegen, ändern, deaktivieren (ab 0.4.0) | nein |
| `finance.cash.write` | Finanzen | Kassenbuch: Einnahmen und Ausgaben erfassen, Buchungen stornieren (ab 0.4.0, K-1, K-2) | nein |
| `finance.statements.import` | Finanzen | Kontoauszüge (CAMT, MT940, CSV) importieren, übernehmen oder verwerfen; importierte Umsätze stornieren (ab 0.4.1, K-10) | nein |
| `finance.debits.prepare` | Finanzen | Lastschriftstapel vorbereiten, verwerfen, Datei pain.008 erzeugen und herunterladen, Gutschriften zuordnen, Rücklastschriften erfassen (ab 0.4.2) | nein |
| `finance.debits.approve` | Finanzen | Lastschriftstapel freigeben (ab 0.4.2; Vier-Augen-Prinzip einschaltbar, F-5) | nein |
| `finance.transfers.manage` | Finanzen | Umbuchungen zwischen Vereinskonten verknüpfen und lösen; Gegenbuchung im Kassenbuch nur zusammen mit `finance.cash.write` (ab 0.4.3, K-29, K-30) | nein |
| `finance.banking.use` | Finanzen | Eigene Bankzugänge einrichten, synchronisieren und Umsätze abrufen; nur die eigenen Zugänge (K-33), der Abruf zusätzlich mit `finance.statements.import` (ab 0.4.4) | nein |
| `accounting.read` | Buchhaltung | Buchungen mit Teilpositionen, Klassifikation und Projekte ansehen (ab 0.5.0), Budgets mit Plan-Ist und Kontonummern ansehen (ab 0.7.6) | nein |
| `accounting.write` | Buchhaltung | Umsätze und Kassenbuchungen in Teilpositionen aufteilen und klassifizieren (ab 0.5.0), dabei Hinweis auf Budgets (ab 0.7.6) | nein |
| `accounting.master_data` | Buchhaltung | Kategorien, Kosten-/Erlösarten, Verwendungen und Projekte pflegen, Vorschlagsliste einspielen (ab 0.5.0), Vorgaben für Rechnungen (ab 0.5.1), Förderangaben und förderfähige Kosten (ab 0.5.4), Budgets, Warnschwelle und Kontonummern für die Steuerberatung (ab 0.7.6) | nein |
| `accounting.finalize` | Buchhaltung | Buchungen festschreiben und mit Grund korrigieren (ab 0.5.1) | nein |
| `accounting.close` | Buchhaltung | Zeitraum abschließen (ab 0.5.1) | nein |
| `accounting.reopen` | – (eigene Rolle) | abgeschlossenen Zeitraum mit Begründung wieder öffnen (ab 0.5.1) | nein |
| `accounting.settings` | – (eigene Rolle) | Einstellungen der Buchhaltung, Vier-Augen-Prinzip beim Festschreiben (ab 0.5.1) | nein |
| `documents.write` | Buchhaltung | Belege hochladen, pflegen, verknüpfen und lösen, Kontoauszüge als PDF ablegen, „Beleg nicht nötig“, nie verknüpfte Belege verwerfen (ab 0.5.2), geschwärzte Kopien und Projektunterlagen ablegen (ab 0.5.4) | nein |
| `receivables.read` | Finanzen | offene Posten, Zahlungsstand und Verlauf ansehen (ab 0.4.0) | nein |
| `receivables.manage` | Finanzen | Zahlungen zuordnen und lösen, Zuordnungsvorschläge übernehmen (ab 0.4.3, F-7), Ausgleich ohne Umsatz (Zahlung ohne erfassten Umsatz, Erlass, Ausbuchung) und Rücknahme (ab 0.4.0, K-3, K-4); Rechnungen stunden, Stundung ändern und aufheben (ab 0.7.1, C-5); schließt das Ansehen ein | nein |
| `donations.manage` | Spenden | Zuwendungen und Zuwendungsbestätigungen ansehen, Spenden aus einem Zahlungseingang erfassen und mit Grund stornieren, Entwürfe von Einzel- und Sammelbestätigungen erstellen und verwerfen (ab 0.7.3, E-8) | ja |
| `donations.confirm` | Spenden | Zuwendungsbestätigungen freigeben, versenden, mit Grund stornieren, Druckliste bearbeiten, Einstellungen ändern (ab 0.7.3, E-8) | ja |

**Standardrollen:**

- „Systemadministration“ = alle `system.*`-Rechte + `config.templates.manage` + `audit.read`, keine fachlichen Rechte.
- „Mitgliederverwaltung“ = alle `members.*`-Rechte + `portal.applications` (ab 0.6.1, W-11; nur bei Neuinstallation – bestehende Rollen erhalten es beim Update nicht).
- „Beitragsverwaltung“ (ab 0.3.0) = alle `contributions.*`-Rechte + `members.read`. Sie entspricht der Zeile „Tarife und Zuordnungen“ der Rollenmatrix (Schatzmeister); weitere Rechte des Schatzmeisters folgen mit 0.3.1 ff.
- „Abrechnung“ (ab 0.3.1) = `billing.prepare` + `billing.approve` + `invoices.cancel` (ab 0.3.3) + `invoices.send` (ab 0.3.4) + `revenues.write` (ab 0.3.5) – die drei letzten nur bei Neuinstallation; bestehende Rollen bleiben beim Update unverändert – + `contributions.read` + `members.read`. `billing.settings` ist bewusst nicht enthalten: Das Vier-Augen-Prinzip (B-11) soll nicht von denen abgeschaltet werden können, die es betrifft. Für den Vorstand wird eine eigene Rolle mit `billing.settings` angelegt. Zusätzlich lassen sich Vorbereiten und Freigeben auf zwei Rollen verteilen.

- Gruppen, Haushalte, gesetzliche Vertretung, Ehrungen und Jubiläen ab 0.7.5 ohne neues Recht (I-8): Stammdaten (Gruppen, Ehrungsarten, Jubiläumsjahre) pflegen mit `members.functions`, am Kontakt zuordnen mit `members.write`, ansehen mit `members.read`, Listen (Haushalte, Ehrungen, Jubiläen) mit `members.export`. Die Rolle „Mitgliederverwaltung“ hat alle; bestehende Rollen bleiben beim Update unverändert.
- Übersicht ab 0.7.2 ohne neues Recht (DB-7): Jede Kachel erscheint nur mit dem Recht der Zielliste (z. B. Mitgliederkacheln mit `members.read`, Forderungen mit `receivables.read` oder `receivables.manage`, Kontostände und Lastschriften mit `finance.read`); Konten ohne fachliche Rechte sehen keine Kennzahlen.
- Rundschreiben ab 0.7.4 (G-4): `members.communicate` gehört bei **Neuinstallation** zur Rolle „Mitgliederverwaltung“; **bestehende Rollen erhalten es beim Update nicht** – die Administration ergänzt es bei Bedarf. Weg für Rundschreiben und Einwilligung in Newsletter am Kontakt ändert, wer `members.write` hat; Listen (Adressen, Geburtstage, Etiketten, Unterschriften) brauchen `members.export`.
- Zuwendungsbestätigungen ab 0.7.3 (E-8): `donations.manage` (Zuwendungen ansehen, Spenden von Hand erfassen und stornieren, Entwürfe erstellen und verwerfen) und `donations.confirm` (freigeben, versenden, stornieren, Druckliste, Einstellungen). Beide gehören bei **Neuinstallation** zur Rolle „Finanzen“; **bestehende Rollen erhalten sie beim Update nicht** – die Administration vergibt sie bei Bedarf über eine eigene Rolle oder ergänzt „Finanzen“. Kein Vier-Augen-Prinzip (FF-9). Personenbezogene Rechte: Sie erscheinen in der Rechteübersicht mit Hinweis auf personenbezogene Daten.
- Mahnwesen ab 0.7.1 ohne neues Recht (C-7): Vorschläge und Entwürfe mit `billing.prepare`, Freigabe mit `billing.approve`, Versand mit `invoices.send`, Einstellungen mit `billing.settings`, Stundung mit `receivables.manage`. Die Rolle „Abrechnung“ kann damit mahnen, die Rolle „Finanzen“ stunden; bestehende Rollen bleiben beim Update unverändert.
- Auswertungen ab 0.7.0 ohne neues Recht (AA-6): Mitgliederstatistik ansehen mit `members.read`, herunterladen mit `members.export`; Beitrags-Soll/Ist ansehen mit `receivables.read`, `receivables.manage`, `accounting.read` oder `accounting.export`, herunterladen mit `accounting.export`. Die Rolle „Finanzen“ sieht das Soll/Ist, lädt es aber nicht herunter.
- Budgets und Steuerberatung ab 0.7.6 ohne neues Recht (BU-8): Pflege von Budgets, Warnschwelle und Kontonummern mit `accounting.master_data`, Ansehen mit einem Recht der Buchhaltung, Download von Plan-Ist und Export für die Steuerberatung mit `accounting.export`, Hinweis beim Zuordnen mit `accounting.write`. Bestehende Rollen bleiben beim Update unverändert.
- „Kassenprüfung“ (ab 0.5.3) = `accounting.read` + `accounting.export`: nur lesend, Auswertungen und Export für die Kassenprüfung herunterladen, ab 0.5.4 auch Nachweispakete der Förderprojekte, ab 0.7.6 Plan-Ist und Export für die Steuerberatung. Wird bei Neuinstallation und Update angelegt, aber niemandem zugewiesen. „Buchhaltung“ enthält `accounting.export` bei Neuinstallation; bestehende Rollen erhalten es beim Update nicht.
- Datenschutz (ab 0.5.5): `privacy.deletions` (Löschliste ansehen, vorschlagen, freigeben, zurückstellen) und `privacy.disclosure` (Auskunft nach Art. 15 DSGVO als PDF) gehören zu **keiner** Standardrolle, auch nicht bei Neuinstallation, und nie zur Administration. Die Löschliste braucht zwei Personen mit `privacy.deletions`: Die Freigabe des eigenen Vorschlags ist ausgeschlossen (Vier-Augen-Prinzip, nicht abschaltbar, Q-7, Q-8).
- „Finanzen“ (ab 0.4.0) = alle `finance.*`- und `receivables.*`-Rechte + `members.read` (ab 0.7.3 auch `donations.*`, ab 0.9.0 bei Neuinstallation `migration.reconcile`). Der Katalogabgleich legt die Rolle bei Neuinstallation und Update an, ohne sie jemandem zuzuweisen. Für die Kassenprüfung eine eigene Rolle mit `finance.read` und `receivables.read` anlegen.
- Datenübernahme ab 0.9.0 (M-5): `migration.reconcile` (Stichtag festlegen, Abstimmungsprotokolle anlegen, WISO-Werte und Begründungen eintragen, vorlegen, bestätigen, zurückweisen, PDF) gehört bei **Neuinstallation** zur Rolle „Finanzen“; **bestehende Rollen erhalten es beim Update nicht** – die Administration ergänzt es bei Bedarf (Begründungspflicht, da personenbezogene Kennzahlen). Bestätigen müssen zwei verschiedene Personen mit diesem Recht; die vorlegende Person darf eine davon sein (M-4). Nie für die Administration.

Alle `members.*`-, `contributions.*`-, `billing.*`-, `invoices.*`-, `finance.*`-, `receivables.*`- und (ab 0.9.0) `migration.*`-Rechte betreffen personenbezogene Daten: Wer eine Rolle mit einem dieser Rechte zuweist, muss eine Begründung angeben (Audit-Protokoll). Die Migration 0002 ergänzt `system.association.manage` in der bestehenden Rolle „Systemadministration“, die Migration 0024 ebenso `system.portal.read` und `system.portal.manage` (T-6); andere bestehende Rollen bleiben unverändert. Migration 0003 ordnet die neuen Rechte `contributions.*` keiner bestehenden Rolle zu; die Standardrolle „Beitragsverwaltung“ legt der Katalogabgleich an, ohne sie jemandem zuzuweisen. Ebenso Migration 0004 für `billing.*` und die Standardrolle „Abrechnung“. `billing.settings` (0.3.2) ordnet der Katalogabgleich keiner Rolle zu, ebenso `invoices.send` (0.3.4), `revenues.write` (0.3.5) und `finance.statements.import` (0.4.1) keiner bestehenden Rolle; bei Neuinstallation steckt `finance.statements.import` in der Standardrolle „Finanzen“.

**Ansehen und Ändern getrennt (TA-S02, Entscheidung OE-12, ab 0.3.4):** Jede Sys-Seite hat ein Recht zum Ansehen
(`…read`) und eines zum Ändern (`…manage`). „Ändern“ schließt das Ansehen der Seite ein, damit bestehende Rollen nach dem
Update unverändert funktionieren. Wer nur `…read` hat, sieht die Seite schreibgeschützt; der Server lehnt jede Änderung
ab. Die neuen `…read`-Rechte stecken bei Neuinstallationen in „Systemadministration“; bestehende Rollen erhalten sie
nicht automatisch (sie brauchen sie wegen `…manage` auch nicht). Für eine reine Prüferrolle eine eigene Rolle nur mit
`…read`-Rechten anlegen; wegen des Präfixes `system.` gilt auch für sie: nur lokale Konten mit Zwei-Faktor-Anmeldung.

## 3. Geplante fachliche Rechte (Einführung je Phase)

Die Mitgliederrechte (Phase 0.2) stehen jetzt im Katalog (§2). Anonymisierung und PDF-Export folgen später unter denselben Rechten.

| Recht (vorläufig) | Bedeutung | Phase |
|---|---|---|
| `members.bank.read` | Bankverbindungen und Mandate der Mitglieder ansehen | 0.4 |
| `members.bank.write` | Bankverbindungen und Mandate pflegen | 0.4 |
| `contributions.read` / `contributions.write` | umgesetzt in 0.3.0 (§2) | 0.3.0 |
| `billing.prepare` / `billing.approve` | umgesetzt in 0.3.1 (§2): Entwürfe vorbereiten bzw. freigeben; die Festschreibung gehört seit 0.3.3 zur Freigabe | 0.3.1 |
| `invoices.send` | umgesetzt in 0.3.4 (§2): Rechnungen und Stornos versenden, Druckliste | 0.3.4 |
| `invoices.cancel` | umgesetzt in 0.3.3 (§2): festgeschriebene Rechnungen stornieren | 0.3.3 |
| `revenues.write` | umgesetzt in 0.3.5 (§2): Erlöse mit Preis und steuerlicher Behandlung pflegen | 0.3.5 |
| `receivables.read` / `receivables.manage` | umgesetzt in 0.4.0 (§2): offene Posten, Zuordnung, Ausgleich ohne Umsatz, Erlass; Stundung ab 0.7.1 | 0.4.0 |
| `finance.read` / `finance.accounts.manage` / `finance.cash.write` | umgesetzt in 0.4.0 (§2): Konten, Kassen, Kassenbuch | 0.4.0 |
| `finance.statements.import` | umgesetzt in 0.4.1 (§2): Kontoauszug-Import | 0.4.1 |
| `finance.debits.prepare` / `finance.debits.approve` | umgesetzt in 0.4.2 (§2): SEPA-Lastschrift; Mandate über `members.bank.write` | 0.4.2 |
| `migration.reconcile` | umgesetzt in 0.9.0 (§2): Datenübernahme mit Abstimmungsprotokoll, zwei Bestätigungen; bei Neuinstallation in „Finanzen“ | 0.9.0 |
| `privacy.deletions` / `privacy.disclosure` | umgesetzt in 0.5.5 (§2): Löschliste mit Vier-Augen-Freigabe, Auskunft als PDF; keine Standardrolle | 0.5.5 |
| `finance.book` | Buchungen zuordnen und aufteilen | 0.5 |
| `finance.lock` | Buchungen festschreiben, Periodenabschluss | 0.5 |
| `finance.reopen` | Periode begründet wieder öffnen | 0.5 |
| `bank.fetch` | Bankabruf mit eigenem Bankzugang ausführen | 0.4 |
| `bank.connections.manage` | eigene Bankzugänge einrichten | 0.4 |
| `payments.prepare` | Lastschriftstapel erstellen | 0.4 |
| `payments.approve` | Lastschriftstapel freigeben / einreichen (nicht selbst erstellte) | 0.4 |
| `documents.read` / `documents.write` | Belege und Kontoauszüge | 0.5 |
| `funding.manage` | entfällt: Förderprojekte ab 0.5.4 über `accounting.master_data` (Förderangaben), `documents.write` (Unterlagen, geschwärzte Kopien) und `accounting.export` (Nachweispaket), O-7 | 0.5.4 |
| `reports.read` / `reports.export` | Auswertungen ansehen / exportieren | 0.5 |
| `masterdata.manage` | Kategorien, Kosten-/Erlösarten, Verwendungen | 0.5 |
| `portal.applications.review` | Portal-Anträge prüfen | 0.6 |
| `portal.applications.decide` | Anträge annehmen / ablehnen | 0.6 |
| `system.association.manage` (vorhanden) | weitere Vereinseinstellungen (Rechnungsparameter, Banking, Importprofile, Portal) – Systemrecht | 0.3–0.6 |

## 4. Rollenmatrix (Vorschlag, Bestätigung mit den jeweiligen Phasen)

Legende: ● Recht enthalten, ○ nur lesend, – kein Zugriff.

| Bereich | Mitgliederverwaltung | Vorstand | Schatzmeister | Buchungsbearbeitung | Bankzugang/Abruf | Zahlungsfreigabe | Kassenprüfung | Portal-Antragsbearbeitung | Systemadministration |
|---|---|---|---|---|---|---|---|---|---|
| Mitglieder ansehen | ● | ● | ● | ○ | – | – | ○ | ○ | – |
| Mitglieder bearbeiten, archivieren | ● | – | – | – | – | – | – | – | – |
| Mitglieder importieren | ● | – | – | – | – | – | – | – | – |
| Mitglieder exportieren | ● | ● | ● | – | – | – | ○ (Prüfexport) | – | – |
| Bankverbindungen/Mandate | ● | – | ● | – | – | – | ○ | – | – |
| Tarife und Zuordnungen | ○ | ○ | ● | – | – | – | ○ | – | – |
| Abrechnung vorbereiten | – | – | ● | – | – | – | – | – | – |
| Abrechnung festschreiben, versenden | – | ● | ● | – | – | – | – | – | – |
| Storno/Korrektur | – | – | ● | – | – | – | – | – | – |
| Offene Posten | ○ | ○ | ● | ● | – | – | ○ | – | – |
| Bankabruf (eigener Zugang) | – | – | ● | – | ● | – | – | – | – |
| Lastschriftstapel erstellen | – | – | ● | – | – | – | – | – | – |
| Lastschriftstapel freigeben (vier Augen) | – | ● | – | – | – | ● | – | – | – |
| Buchungen zuordnen/aufteilen | – | – | ● | ● | – | – | ○ | – | – |
| Festschreiben, Periodenabschluss | – | – | ● | – | – | – | – | – | – |
| Periode wieder öffnen (begründet) | – | ● | – | – | – | – | – | – | – |
| Belege, Kontoauszüge | – | ○ | ● | ● | – | – | ○ (inkl. Nachweise) | – | – |
| Förderprojekte, Nachweispakete | – | ○ | ● | ● | – | – | ○ | – | – |
| Auswertungen | ○ | ● | ● | ○ | – | – | ○ | – | – |
| Portal-Anträge prüfen/entscheiden | ● (prüfen) | ● (entscheiden) | – | – | – | – | – | ● (prüfen) | – |
| Klassifikations-Stammdaten | – | – | ● | – | – | – | ○ | – | – |
| Vereinseinstellungen (sys) | – | – | – | – | – | – | – | – | ● |
| Benutzer, Rollen, Anbindungen (sys) | – | – | – | – | – | – | – | – | ● |
| Audit-Protokoll | – | – | – | – | – | – | ○ | – | ● |

Hinweise:

- **Kassenprüfung** erhält ausschließlich Leserechte, einschließlich Belege und Nachweise (AT-13).
- **Bankzugang:** Jede Person verwendet ihren eigenen Bankzugang (V-F-01). PIN und TAN gibt nur diese Person ein; die Anwendung speichert keine TAN.
- **Systemadministration** sieht keine Mitglieder-, Beitrags- oder Finanzdaten. Soll dieselbe Person fachlich arbeiten, braucht sie ein zweites, fachliches Konto bzw. eine fachliche Rolle auf einem anderen Konto.
- Die Matrix ist ein Vorschlag nach Pflichtenheft V-R-02; die endgültige Zuordnung wird vor der jeweiligen Phase mit dem Auftraggeber bestätigt.

## 5. Tests

| Regel | Test |
|---|---|
| Jeder Endpunkt mit Rechteprüfung | `tests/api/test_policy_coverage.py::test_every_internal_endpoint_is_authorized` |
| Verwaltungsendpunkte nur mit Systemrecht | `test_admin_endpoints_require_system_permissions` |
| Neue Konten ohne Rechte | `test_new_user_has_no_rights`, `test_new_local_user_has_no_rights_and_must_change_password` |
| Admin ohne Fachrechte, keine Selbstvergabe | `test_sys_admin_role_contains_no_business_rights`, `test_admin_cannot_grant_roles_to_self`, `test_admin_cannot_edit_role_they_hold` |
| Systemrechte nur lokal | `test_admin_role_only_for_local_accounts` |
| AD-Abgleich lässt Rollen unberührt | `tests/ldap/test_ldap.py::test_attribute_sync_keeps_internal_roles` (Test-AD, Simulation) |
| Navigation entspricht den Rechten | `frontend/src/components/shell/nav.test.ts` |
| Mitglieder: ohne Recht alles 403, Leserolle ohne Ändern/Export, Admin ohne Zugriff | `tests/api/test_members.py::test_without_member_rights_everything_is_forbidden`, `test_read_only_role_cannot_change_or_export` |
| Mitgliederrechte nur mit Begründung vergeben | `test_granting_member_rights_requires_reason` |
| Rohdatenexport nur mit Importrecht | `test_raw_wiso_export_needs_import_right` |
| Import nur mit Importrecht | `tests/api/test_member_import.py::test_import_requires_import_right` |
| Vereinseinstellungen nur mit Systemrecht | `test_association_settings_require_system_right` |
