# Datenschutz – VAMIREO.verein

| Merkmal | Wert |
|---|---|
| Version | 0.1.0 (Phase 0.1) |
| Stand | 21.12.2026 |
| Status | **Entwurf** zur Prüfung durch den Verein bzw. seine Datenschutzberatung. Rechtsgrundlagen, Verzeichnis von Verarbeitungstätigkeiten und eine etwaige Datenschutz-Folgenabschätzung verantwortet der Verein (TA-X06). |

## 1. Grundsätze

- **Selbst gehostet, keine externen Dienste.** Keine Cloud, keine externe KI, keine Webfonts, kein CDN, kein CAPTCHA- oder Analysedienst. Ausgehend nur: LDAP (eigenes AD), SMTP (eigener Mailserver), Signaturaktualisierung des Virenscanners und – nach Freigabe, ab Phase 0.4 – FinTS zu den beiden Vereinsbanken (V-G-04, ADR 0001).
- **Zugriff nach Rolle.** Mitglieder-, Bank- und Förderdaten sehen nur Personen mit der passenden fachlichen Rolle; die Systemadministration hat keine fachlichen Rechte (`ROLLEN_RECHTE.md`).
- **Keine Bank-PIN und keine TAN** in Datenbank, Protokollen, E-Mails oder Tickets (V-F-04). Die PIN wird bevorzugt nur für die laufende Sitzung gehalten; eine dauerhafte Speicherung käme nur nach ausdrücklicher Freigabe und verschlüsselt in Frage.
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
| Mitglieder und Kontakte | Stammdaten, Geburtsdatum, Familienstatus, Ein-/Austritt, Zusatzfelder, Ansprechpartner | 0.2 | geplant |
| Bankdaten | IBAN, BIC, Kontoinhaber, SEPA-Mandate | 0.4 | geplant |
| Beitrags- und Finanzdaten | Tarife, Rechnungen, Zahlungen, Umsätze mit Verwendungszweck und Gegenpartei | 0.3–0.5 | geplant |
| Belege | Rechnungen, Kontoauszüge, Förderbescheide | 0.5 | geplant |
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
| Verfügbarkeit | verschlüsselte Backups mit getesteter Wiederherstellung – **noch offen** (Phase 0.2) |

## 4. Aufbewahrung und Löschung (Entwurf)

| Daten | Vorschlag | Stand |
|---|---|---|
| Gelesene Benachrichtigungen | 90 Tage (einstellbar) | umgesetzt |
| Audit-Protokoll | 24 Monate (einstellbar), Löschung per Befehl | umgesetzt |
| Sitzungen, Anmeldeversuche | automatische Bereinigung | umgesetzt |
| Ausgetretene Mitglieder ohne offene Vorgänge | Archivierung, Anonymisierung nach Frist | offen – OE-15 |
| Rechnungen, Buchungen, Belege | steuer- und handelsrechtliche Aufbewahrungsfristen | offen – OE-09, OE-15 |
| SEPA-Mandate | nach letzter Nutzung entsprechend den Vorgaben des Lastschriftverfahrens | offen – OE-15 |
| Importquelldateien | geschützt, Frist nach Löschkonzept | offen – OE-15 |

Löschungen verbuchter Daten erfolgen nicht stillschweigend, sondern nach bestätigtem Löschkonzept (V-X-03).
Altbestände werden nicht ohne Freigabe gelöscht.

## 5. Betroffenenrechte

Auskunft, Berichtigung, Einschränkung und Löschung werden mit dem Mitgliedermodul (Phase 0.2) technisch
unterstützt (Export der Daten einer Person, Archivierung, Anonymisierung). Bis dahin verarbeitet die Anwendung
nur Daten der Benutzerkonten und des Vereins.
