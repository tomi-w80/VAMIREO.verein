# Datenschutz – VAMIREO.verein

| Merkmal | Wert |
|---|---|
| Version | 0.3.0 (Phase 0.3.0) |
| Stand | 21.12.2026 |
| Status | **Entwurf** zur Prüfung durch den Verein bzw. seine Datenschutzberatung. Rechtsgrundlagen, Verzeichnis von Verarbeitungstätigkeiten und eine etwaige Datenschutz-Folgenabschätzung verantwortet der Verein (TA-X06). |

## 1. Grundsätze

- **Selbst gehostet, keine externen Dienste.** Keine Cloud, keine externe KI, keine Webfonts, kein CDN, kein CAPTCHA- oder Analysedienst. Ausgehend nur: LDAP (eigenes AD), SMTP (eigener Mailserver), Signaturaktualisierung des Virenscanners und – nach Freigabe, ab Phase 0.4 – FinTS zu den beiden Vereinsbanken (V-G-04, ADR 0001).
- **Zugriff nach Rolle.** Mitglieder-, Bank- und Förderdaten sehen nur Personen mit der passenden fachlichen Rolle; die Systemadministration hat keine fachlichen Rechte (`ROLLEN_RECHTE.md`).
- **Keine Bank-PIN und keine TAN** in Datenbank, Protokollen, E-Mails oder Tickets (V-F-04). Ab 0.4.4 wird die PIN bei jedem Vorgang eingegeben und nur an den Bankadapter weitergereicht, auch während einer Freigabe nicht gehalten (K-31); eine dauerhafte Speicherung käme nur nach ausdrücklicher Freigabe und verschlüsselt in Frage.
- **Technische Protokolle ohne personenbezogene Daten** (JSON mit Anfrage-Kennung). Das Audit-Protokoll enthält Verweise (Objekt-ID), keine Inhalte und keine vertraulichen Werte.
- **Nur fiktive Daten** in Entwicklung, Tests, Bildschirmfotos und Tickets (V-X-04). Echte WISO-Exporte bleiben im Vereinsnetz.
- **Keine automatisierten Entscheidungen** über Mitglieder: Aufnahme, Beitragsänderung, Mahnung und Ausbuchung bleiben menschliche Entscheidungen mit Freigabe.

## 2. Datenkategorien

| Kategorie | Beispiele | Seit | Speicherort |
|---|---|---|---|
| Benutzerkonten | Name, Benutzername, E-Mail, Kontoart, Rollen, Profilbild | 0.1 | `users`, `user_role_assignments`, `user_avatars` |
| Anmeldedaten | Passwort-Hash (Argon2id), verschlüsseltes TOTP-Geheimnis, gehashte Wiederherstellungscodes | 0.1 | `users` |
| Sitzungen und Anmeldeversuche | Token-Hash, Zeitpunkte, Benutzername/IP nur als Hash | 0.1 | `sessions`, `login_attempts` |
| Vereinsstammdaten | Name, Anschrift, Vertretungsberechtigte (Namen, Funktion), Steuer- und Freistellungsdaten, Gläubiger-ID | 0.1 | `settings` (`organization`) |
| E-Mail-Versand | Empfängeradresse, Betreff, Text, Status | 0.1 | `email_messages` |
| Benachrichtigungen | kurzer Text mit Link, gelesen am | 0.1 | `notifications` |
| Audit-Protokoll | wer, wann, was, Objektverweis | 0.1 | `audit_log` |
| Mitglieder und Kontakte | Stammdaten, Geburtsdatum, Familienstatus, Ein-/Austritt, Zusatzfelder, Ansprechpartner, Notizen, Historie | 0.2 | `contacts`, `contact_persons`, `member_status_history`, `number_history` |
| Importe (WISO, Mitgliederliste) | Originaldatei, Zeilenwerte, Ergebnis je Zeile, Originalwerte der letzten Übernahme; bei der Mitgliederliste ist die Originaldatei verschlüsselt (AES-256-GCM) und Zeilenwerte enthalten die IBAN nur gekürzt | 0.2 / 0.3.7 | `import_batches`, `import_rows`, `external_identities` |
| Funktionen im Verein | Funktion je Kontakt mit Zeitraum (z. B. Vorstand, Ehrenmitglied) | 0.3.7 | `member_functions` (ohne Personenbezug), `contact_functions`; Zugriff mit `members.read`, Pflege mit `members.functions` |
| Datensicherungen | vollständige Kopie von Datenbank und Dokumenten, verschlüsselt | 0.2 | Verzeichnis `backups/` bzw. `VEREIN_BACKUP_DIR` auf dem Host |
| SEPA-Mandate und Lastschriften | Mandatsreferenz, Datum der Unterschrift, Nachweis, Widerruf mit Grund; Lastschriftdatei pain.008 mit Name und IBAN der Zahler (verschlüsselt mit dem Master-Key, SHA-256), Positionen mit gekürzter IBAN, Rückgabegründe | 0.4.2 | `sepa_mandates`, `direct_debit_batches`, `direct_debit_items`; Mandate mit `members.bank.read`/`.write`, Lastschriften mit `finance.debits.*`; jeder Download der Datei im Audit-Protokoll |
| Zuordnungsvorschläge und Umbuchungen | Vorschläge werden bei jedem Abruf berechnet und nicht gespeichert; die IBAN des Zahlers wird über den HMAC der Bankverbindung abgeglichen, ohne die gespeicherte IBAN zu entschlüsseln, und in der Liste nur gekürzt angezeigt (`DE89 … 3000`); Umbuchungen enthalten nur Verweise auf Buchungen und eine Notiz | 0.4.3 | `account_transfers`; Vorschläge mit `receivables.manage`, Umbuchungen mit `finance.transfers.manage`; übernommene Vorschläge, Verknüpfen und Lösen im Audit-Protokoll |
| Bankzugänge (Bankabruf) | Anmeldename bei der Bank (verschlüsselt, AES-256-GCM mit dem Master-Key; angezeigt nur gekürzt), TAN-Verfahren, Konten der Bank mit IBAN, Vorgänge mit Zeitraum, Fehlertext und verschlüsseltem Zwischenstand nur während einer offenen Freigabe (höchstens 5 Minuten); nie PIN oder TAN | 0.4.4 | `bank_connections`, `bank_connection_accounts`, `bank_sync_runs`; nur die Person selbst (`finance.banking.use`), auch die Administration nicht; Audit `banking.*` ohne PIN, TAN und Anmeldenamen; wird mit dem Benutzerkonto gelöscht |
| Buchungen und Klassifikation | Teilpositionen mit Betrag, Klassifikation, Projekt, steuerlichem Bereich und Kommentar; eigener Buchungstext. Gegenpartei und Verwendungszweck bleiben nur am Umsatz gespeichert und werden in der Buchungsansicht angezeigt; Kommentare sollen keine Personendaten enthalten | 0.5.0 | `bookings`, `booking_splits`, `class_*`, `projects`, ab 0.5.1 `period_locks`, `class_defaults`; sichtbar mit `accounting.read`; festgeschriebene Buchungen samt ersetzter Fassungen sind unveränderlich (Aufbewahrung 8 Jahre, S-6); Korrekturgründe und Wiederöffnungsgründe sollen keine Personendaten enthalten; Löschung folgt dem Löschkonzept (OE-15) |
| Bankverbindungen der Mitglieder | IBAN (verschlüsselt, AES-256-GCM mit dem Master-Key; zusätzlich gekürzt und als HMAC für den Abgleich ohne Entschlüsselung), BIC, Kontoinhaber, Bank, Gültigkeit | 0.3.7 | `member_bank_accounts`; gekürzt sichtbar mit `members.bank.read`, vollständige IBAN nur auf ausdrücklichen Abruf mit Audit-Eintrag; Pflege mit `members.bank.write`; Audit-Protokoll und Historie nur mit gekürzter IBAN |
| SEPA-Mandate | Mandatsreferenz, Datum, Art | 0.4 | geplant |
| Beiträge und Spenden | Zuordnung je Kontakt: Pooleintrag, persönlicher zzgl. Betrag, Intervall, Zeitraum, nächste Rechnung, abweichender Zahler (Bezug zwischen zwei Personen, z. B. Elternteil), Notiz, Begründung einer Überschneidung | 0.3.0 | `member_contributions` (Pool, Zahlungsarten, Textbausteine ohne Personenbezug) |
| Rechnungsentwürfe | Mitglied und Empfänger (Zahler), Beitrag, Zeitraum, Beträge, Fälligkeit, Status, freigebende bzw. verwerfende Person mit Zeit und Grund | 0.3.1 | `invoices`; Zugriff nur mit `billing.prepare` oder `billing.approve` (Vergabe mit Begründung); Aufbewahrung nach den Fristen für Rechnungen, sobald festgeschrieben (Löschkonzept OE-15) |
| Festgeschriebene Rechnungen und Stornos | Nummer, Momentaufnahme von Empfänger und Anschrift (bei abweichendem Zahler auch Name und Nummer des Mitglieds), Beträge, Verwendungszweck; erzeugte PDFs | 0.3.3 | `invoices`, `invoice_cancellations`, `rendered_documents`; unveränderlich (Aufbewahrungspflicht); Zugriff nur mit `billing.prepare`, `billing.approve` oder `invoices.cancel`; Löschung nach Ablauf der Fristen über das Löschkonzept (OE-15, S-6) |
| Rechnungsversand | je Versand: Kanal, E-Mail-Adresse des Empfängers zum Zeitpunkt des Versands, Zustand, Zeiten und handelnde Personen; E-Mail mit Rechnungs-PDF als Anhang | 0.3.4 | `invoice_deliveries`, `email_messages`, `email_attachments`; nie gelöscht, Anhänge unveränderlich; Zugriff auf den Versandstand mit den Rechnungsrechten, auf das Versandprotokoll nur `system.smtp.manage` (ohne Nachrichtentext); Audit-Protokoll ohne E-Mail-Adresse; Löschung mit den Rechnungen über das Löschkonzept (OE-15) |
| Briefpapier | PDF des Vereins ohne Personenbezug (ggf. Namen des Vorstands im Briefkopf) | 0.3.3 | `letterheads`; nur `system.org.manage` |
| Finanzdaten | Zahlungen, Umsätze mit Verwendungszweck und Gegenpartei | 0.4–0.5 | geplant |
| Belege | Rechnungen, Quittungen, Kontoauszüge, Förderbescheide als Datei (können Namen, Anschriften und Bankdaten enthalten); verschlüsselt in der Dokumentablage, Abruf nur über die Anwendung mit Protokoll | 0.5.2 | umgesetzt; Löschung nach Frist über die Löschliste (geplant 0.5.6) |
| Portal-Anträge | Antragsdaten, Kenntnisnahmen, Einwilligungen | 0.6 | geplant |

Besondere Kategorien (Art. 9 DSGVO) werden nicht gezielt erhoben. Freitextfelder (z. B. INDIVIDUELL1–20 aus WISO) können solche Angaben enthalten; ihre Bedeutung wird bei der Migration geklärt (`MIGRATION.md`, E-09).

## 3. Technische und organisatorische Maßnahmen (Auszug)

| Bereich | Maßnahme |
|---|---|
| Zugang | AD mit einer Zugangsgruppe, lokale Konten mit Passwortrichtlinie, Zwei-Faktor-Pflicht für Administration, Sperre nach Fehlversuchen |
| Sitzungen | Cookie `HttpOnly`, `Secure`, `SameSite=Strict`, CSRF-Schutz, Abmeldung nach Inaktivität |
| Zugriff | serverseitige Prüfung jeder Aktion, Rechteabdeckungstest, nicht erratbare IDs |
| Übertragung | HTTPS über den Reverse-Proxy, LDAPS/StartTLS und SMTP mit Zertifikatsprüfung |
| Speicherung | Geheimnisse verschlüsselt (Master-Key getrennt), Datenbank ohne veröffentlichten Port |
| Integrität | Audit-Protokoll nur anfügbar mit Hash-Kette |
| Uploads | Typprüfung nach Inhalt, Größenbegrenzung, Virenprüfung (ab Belegen, Phase 0.5) |
| Verfügbarkeit | verschlüsselte Sicherungen (GnuPG, AES-256, Schlüssel getrennt) mit automatisiert getesteter Wiederherstellung (`INSTALLATION.md` §5.1–5.2); täglich, Aufbewahrung 30 Tage, Kopie auf getrenntem System, Schlüssel im Tresor (OE-18) |
| Bankverbindungen | IBAN verschlüsselt gespeichert, Anzeige gekürzt, vollständige IBAN nur mit eigenem Recht und Audit-Eintrag; nie in Logs, Berichten oder Audit-Protokoll im Klartext (ab 0.3.7) |
| Mitgliederdaten | Zugriff nur mit `members.*`-Rechten, Vergabe mit Begründung; Administration ohne Zugriff; Exporte im Audit-Protokoll (ohne Inhalte); CSV-Export mit Formelschutz; keine Speicherung auf Endgeräten (App) |
| Löschliste und Auskunft | Löschen und Anonymisieren nur nach Vorschlag und Freigabe durch zwei verschiedene Personen (auch in der Datenbank geprüft, `deletion_requests`); Rechte `privacy.deletions` und `privacy.disclosure` in keiner Standardrolle, nie für die Administration; Audit ohne Namen; Auskunfts-PDF wird nicht gespeichert (ab 0.5.5) |
| Mitgliederportal (Grundgerüst) | Öffentlicher Teil unter `/portal/`, voreingestellt aus; eigene Schnittstelle ohne Anmeldung und ohne Mitgliederdaten; eigene Anfragegrenze im Proxy; kein CAPTCHA- oder anderer externer Dienst; Anfragebegrenzung und E-Mail-Bestätigung speichern nur HMAC-Werte von IP- und E-Mail-Adressen bzw. den Hash des Tokens, gelöscht nach 2 bzw. 7 Tagen (ab 0.6.0, T-5) |
| Rundschreiben (ab 0.7.4) | Newsletter nur an Kontakte mit eingetragener Einwilligung (Datum, Herkunft, Widerruf; Hinweis auf den Widerruf in jeder E-Mail); Widerspruch „keine Rundschreiben“ je Kontakt; keine Bankdaten in Platzhaltern; Versand nur mit `members.communicate` nach Bestätigung der Empfängerzahl; Empfängerliste und Zustellstand bleiben nachvollziehbar, ohne Öffnungs- oder Klickverfolgung; Serienbrief-Download im Audit-Protokoll |
| Gruppen, Haushalte, Vertretung, Ehrungen (ab 0.7.5) | Haushalte und gesetzliche Vertretung nur ausdrücklich erfasst, nie aus Namen oder Anschrift abgeleitet; verknüpfte Vertretung nutzt die Angaben des Kontakts statt einer Kopie; Ansehen mit `members.read`, Ändern mit `members.write`, Listen mit `members.export` und Audit-Eintrag; jede Änderung in der Historie; die Auskunft nach Art. 15 DSGVO nennt Gruppen, Haushalt, Vertretungen und Ehrungen |
| Aufnahmeanträge (Portal) | Antrag erst nach Bestätigung per E-Mail-Link sichtbar (Token nur als Hash, im Fragment des Links); unbestätigte Anträge nach 7 Tagen gelöscht; IBAN verschlüsselt, intern gekürzt, nie in E-Mails; Nachweise verschlüsselt in der Dokumentablage, Abruf protokolliert; Bearbeitung nur mit `portal.applications`; Sammelpostfach erhält nur Referenz und Link; gespeichert wird, welche Fassung der Rechtstexte bestätigt wurde. Abgelehnte und zurückgezogene Anträge: Löschliste nach 6 Monaten (W-13, ab 0.6.2) |
| Beitragsänderung (Portal) | Link nur an die beim Verein hinterlegte E-Mail-Adresse, 30 Minuten gültig, einmal nutzbar; Antwort im Portal immer gleich, sodass sich nicht ermitteln lässt, ob eine Mitgliedsnummer oder Adresse existiert; das Portal zeigt nur Name, Nummer und Beitrag des Mitglieds, keine Anschrift und keine Bankdaten (ab 0.6.2) |

## 4. Aufbewahrung und Löschung (Löschkonzept, entschieden 25.12.2026, OE-15)

Grundlage sind die Entscheidungen des Vereins vom 25.12.2026 (OE-15) und S-6. Die Fristen orientieren sich an § 147 AO
(Buchungsbelege 8 Jahre, Bücher und Jahresabschlüsse 10 Jahre), an der regelmäßigen Verjährung (§§ 195, 199 BGB: 3 Jahre
ab Ende des Jahres) und an der Frist des SEPA-Lastschriftverfahrens für Rückgaben nicht autorisierter Lastschriften
(13 Monate, aufgerundet auf 14). Das ist keine Rechtsberatung; der Verein hat die Fristen selbst festgelegt.

**Ablauf (L-A):** Nach Ablauf einer Frist löscht die Anwendung **nichts selbst**. Sie führt eine Liste **„Zur
Löschung fällig“**. Eine Person mit dem neuen Recht „Löschungen freigeben“ schlägt vor, eine **zweite Person** mit
demselben Recht gibt frei (Vier-Augen-Prinzip). Erst dann wird gelöscht bzw. anonymisiert, mit Eintrag im
Audit-Protokoll. Das Recht gehört zu keiner Standardrolle; die Administration erhält es nie.

| Daten | Frist und Behandlung | Stand |
|---|---|---|
| Gelesene Benachrichtigungen | 90 Tage (einstellbar) | umgesetzt |
| Audit-Protokoll | 24 Monate (einstellbar), Löschung per Befehl | umgesetzt |
| Sitzungen, Anmeldeversuche | automatische Bereinigung | umgesetzt |
| Ausgetretene Mitglieder | **3 Jahre nach Ende des Jahres, in dem die Mitgliedschaft endete**, und nur ohne offene Posten: Vorschlag zur Anonymisierung. Name, Anschrift, Geburtsdatum, Telefon, E-Mail, Bankverbindung und freie Texte werden entfernt, ab 0.7.5 auch die eigenen gesetzlichen Vertretungen, das Zustimmungsdatum und die Haushaltszugehörigkeit; Mitgliedsnummer (nie wiederverwendet), Mitgliedszeitraum, Personenart, Funktionen, Gruppen und Ehrungen bleiben ohne Personenbezug für Statistiken. Festgeschriebene Rechnungen behalten ihre eigene Kopie von Name und Anschrift bis zum Ende ihrer Frist. Beispiel: Austritt 2027 → fällig ab 01.01.2031 | umgesetzt (0.5.5, Q-2, Q-5) |
| Kontakte ohne Mitgliedschaft (Spender, Lieferanten, Mieter) | **3 Jahre nach Ende des Jahres der letzten Rechnung oder Zahlung**, ohne offene Posten; Kontakte ganz ohne Vorgang 3 Jahre nach Ende des Jahres der Anlage; Behandlung wie bei Mitgliedern | umgesetzt (0.5.5) |
| Rechnungen, Stornos, E-Rechnungen, Belege, Lastschriftdateien, Kontoauszüge | **8 Jahre** ab Ende des Kalenderjahres der Erstellung (S-6). Danach werden **Dateien und Personenbezug** gelöscht: Belegdateien, Rechnungs-PDFs, E-Rechnungen, Kontoauszug-Originale und Lastschriftdateien; Namen, Anschriften, IBAN und Verwendungszwecke in Rechnungen und Umsätzen werden entfernt. Beträge, Datum, Rechnungs- und Belegnummer und Klassifikation bleiben für Auswertungen über die Jahre. Ein Eintrag je Kalenderjahr in der Löschliste mit Vier-Augen-Freigabe; die Verknüpfung zum Kontakt wird entfernt, auch E-Mails und Bemerkungen werden gelöscht (LB-1, LB-2). **Mahnschreiben** ebenfalls 8 Jahre (LB-3) | umgesetzt (0.9.3, frühestens fällig 01.01.2035) |
| Zuwendungen und Doppel der Zuwendungsbestätigungen | **10 Jahre** ab Ende des Kalenderjahres der Zuwendung bzw. der Bestätigung (LB-3); danach Personenbezug, Zweck und PDF gelöscht, Nummer, Datum und Betrag bleiben | umgesetzt (0.9.3) |
| Jahresabschlüsse (Periodenabschluss als Jahresabschluss, Salden) | **10 Jahre** ab Ende des Kalenderjahres, in dem das Geschäftsjahr endete (S-6); enthalten keine Personendaten, daher **keine Löschung nötig**: Abschluss, Sperre und Salden bleiben dauerhaft (LB-4) | entschieden (0.9.3) |
| Belege und Buchungen von Förderprojekten | frühestens nach dem am Förderprojekt eingetragenen **„Aufbewahren bis“** (ab 0.5.4), auch wenn die 8 Jahre schon um sind; bis dahin bleiben Umsätze mit Teilposition im Projekt, ihre Belege, Kontoauszug-Importe und die Projektunterlagen außen vor | umgesetzt (0.9.3) |
| Anträge aus dem Mitgliederportal | Unbestätigte Aufnahmeanträge 7 Tage (automatisch, U-1). Abgelehnte und zurückgezogene Aufnahmeanträge und Anträge auf Beitragsänderung **6 Monate nach der Entscheidung** über die Löschliste (W-13); gelöscht werden Antrag, Verlauf und Nachweis. Angenommene Aufnahmeanträge und Anträge auf Beitragsänderung eines Mitglieds werden mit dessen Anonymisierung gelöscht | umgesetzt (0.6.1, 0.6.2, V-10) |
| Rundschreiben | **3 Jahre** ab Ende des Versandjahres über die Löschliste (G-8, HH-8): Text, Anhänge, Empfängerliste, E-Mails und Historieneinträge werden gelöscht, Nummer, Betreff, Versanddatum und Anzahlen bleiben. Beim Anonymisieren eines Kontakts werden seine Empfängerangaben und seine Einwilligung geleert | umgesetzt (0.7.4) |
| SEPA-Mandate und Bankverbindungen der Mitglieder | **14 Monate nach dem letzten Einzug** bzw. nach Ende (Widerruf, Verfall) des Mandats; bei Bankverbindungen ohne Mandat 14 Monate nach Ende der Nutzung bzw. nach dem Austritt. Danach werden IBAN, BIC, Kontoinhaber und Mandatsangaben gelöscht; die Mandatsreferenz bleibt, weil sie in Lastschriftdateien und Umsätzen steht | umgesetzt (0.5.5, Q-3, Q-6) |
| Importquelldateien | geschützt in der Datenbank (Mitgliederliste verschlüsselt); Löschung von Hand nach Abstimmung, automatisch 90 Tage nach dem Hochladen (nie übernommene Importe werden dabei samt Vorschau verworfen) | umgesetzt (0.3.4) – OE-17 |
| Datensicherungen | 30 Tage, Kopie auf getrenntem System mit derselben Frist; gelöschte Daten verschwinden aus den Sicherungen spätestens nach 30 Tagen | umgesetzt (0.3.4, `scripts/backup.sh`) – OE-18 |

Löschungen verbuchter Daten erfolgen nicht stillschweigend, sondern nur über die Liste mit Freigabe (V-X-03).
Altbestände werden nicht ohne Freigabe gelöscht. Seit 0.5.5 führt die Anwendung die Liste unter Mitglieder →
Löschliste (Rechte `privacy.deletions`, `privacy.disclosure`, in keiner Standardrolle). Rechnungs-, Buchungs- und
Belegdaten löscht sie erst mit 0.5.6. Die Festlegungen der Umsetzung stehen in `KONZEPT_PHASE_0.5.md` §3.5 (Q-1 bis
Q-10, OE-29).

## 5. Betroffenenrechte

Stand 0.5.5:

- **Auskunft:** ab 0.5.5 „Auskunft (PDF)“ in der Mitgliedsmaske (Recht `privacy.disclosure`, Q-9); daneben „Auswahl als CSV“ in der Mitgliederliste.
- **Berichtigung:** in der Mitgliedsmaske; jede Änderung an Mitgliedschaftsangaben steht in der Historie.
- **Einschränkung:** Archivieren (schreibgeschützt, aus dem laufenden Bestand genommen).
- **Löschung/Anonymisierung:** ab 0.5.5 über Mitglieder → Löschliste mit Vier-Augen-Freigabe (§4, Q-1 bis Q-8). Ein Löschverlangen vor Ablauf der Frist bearbeitet der Verein gesondert; die Anwendung bietet dafür keine vorgezogene Löschung.
- **Auskunftsdokument (Art. 15 DSGVO):** umgesetzt in 0.5.5 (Q-9): PDF je Person, eigenes Recht, jeder Abruf im Audit-Protokoll.
