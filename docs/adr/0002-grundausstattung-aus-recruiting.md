# ADR 0002 – Grundausstattung aus VAMIREO.recruiting 0.5.6 übernommen

| | |
|---|---|
| Status | angenommen (Vorgabe TA-Z01, V-G-02) |
| Datum | 21.12.2026 |
| Anforderungen | V-G-02, TA-Z01, TA §5.1, TA-Q02, TA-M04, TA-M06, TA-BN01–BN03, V-R-01 |

## Kontext

Die Systemvorgabe verlangt, die Grundausstattung (Schale, Sys-Pflichtseiten, Anmeldung, E-Mail, Info,
PWA) nicht neu zu schreiben, sondern aus der aktuellen Vorlage zu übernehmen (TA-Z01). Aktuelle Vorlage ist
VAMIREO.recruiting 0.5.6 (Commit `d05ef9f`). Das Repository VAMIREO.recruiting wurde dabei nur gelesen.

## Entscheidung

Übernommen wurden unverändert bzw. nur umbenannt: Anmeldung (lokal, LDAP/AD, Windows-Anmeldung über
Kerberos), Zwei-Faktor-Anmeldung, Sitzungen, Benutzer, Rollen und Rechte, Rechteabdeckungstest,
LDAP-Anbindung, E-Mail-Versand mit Warteschlange und Vorlagen, Einstellungen, Audit-Protokoll mit
Prüfkette, Systeminformationen, Software-Info und Handbuch, Profilbild, PWA, Compose-Stack, CI.

Entfernt wurde alles Bewerbungsspezifische (Stellen, Bewerbungen, Workflow, Portal, E-Mail-Eingang,
Datenschutz-/Löschregeln für Bewerbungen, Feiertage, Fristen, Statistik, Demo-Daten).

Angepasst bzw. ergänzt:

| Bereich | Änderung gegenüber der Vorlage | Grund |
|---|---|---|
| Organisation | **Organisationseinheiten, Stellvertretungen und Geltungsbereiche entfallen**; Rollen gelten für den gesamten Verein (`global`). Objektbezogene Prüfungen (z. B. eigener Bankzugang, Portalidentität) kommen in `app/authz/policy.py`. | Ein Verein je Installation (V-R-01); die Struktur der Vorlage (Gesellschaften, Einrichtungen) passt nicht. |
| Sys → Organisation | Vereinsstammdaten: Registergericht/-nummer, Vertretungsberechtigte, Finanzamt, Steuernummer, USt-IdNr., Freistellungsbescheid, Gläubiger-ID (mit Prüfziffer), Geschäftsjahr; Logo mit Vorschau vor dem Speichern | V-R-01, TA-O01–O02 |
| VAMIREO-Anwendungen | freie Liste (Name, Adresse, Reihenfolge) statt drei fester Felder; Links unten in der Navigation, neuer Tab | TA-Q01–Q04 (in der Vorlage noch offen) |
| E-Mail | Schnittstelle `queue_mail(template_key, recipient, context, related_object)`; Versandprotokoll als eigene Seite mit erneutem Senden | TA-M04, TA-M06 |
| Benachrichtigungen | allgemeines Modell (Art, Text, Verweis, gelesen am), Seite „Alle Benachrichtigungen“, Löschfrist einstellbar | TA-BN01–BN03 |
| Navigationsfarbe | dunkles Violett (V-UI-01, freigegeben 21.12.2026), Kontrast automatisch geprüft | TA-F01–F04 |
| Datenbank | neue Erst-Migration statt der Migrationskette der Vorlage | eigenständige Anwendung ohne Altbestand |

## Folgen

- Verbesserungen an der Grundausstattung (Linkliste, Logo-Vorschau, Versandprotokoll-Seite, Kontrasttest)
  sollten in die Vorlage zurückfließen (TA-Z01). Das ändert VAMIREO.recruiting nicht ohne Freigabe (V-G-03).
- Vorschlag für die Systemvorgabe VAMIREO.sys: TA-C01 verlangt eine eigene Seite „Changelog“. Der Auftraggeber
  hat für VAMIREO.verein die Versionsliste auf der Seite Software-Info gewählt (OE-13/C-1, 21.12.2026), wie es die
  Vorlage bereits umsetzt. Vorschlag: TA-C01 so fassen, dass die aufklappbare Versionsliste auf der Seite
  Software-Info genügt. Nur als Vorschlag dokumentiert; VAMIREO.sys wird nicht geändert (V-G-03).
- Vorschlag für die Vorlage (0.3.4): Die Outbox der Grundausstattung kennt jetzt **Anhänge** (Tabelle
  `email_attachments`, unveränderlich; `queue_mail(..., attachments=...)`, Anhänge nur beim ersten Einreihen
  gespeichert, damit die Idempotenz erhalten bleibt). Das ist für jede Anwendung nützlich, die Dokumente versendet,
  und könnte in VAMIREO.recruiting übernommen werden. Nur als Vorschlag dokumentiert (V-G-03).
- Vorschlag für die Vorlage (0.3.4, OE-12): Getrennte Rechte `…read`/`…manage` je Sys-Seite nach TA-S02, wobei
  `…manage` das Ansehen einschließt (bestehende Rollen bleiben gültig), dazu der Baustein `ReadOnlyScope` für
  schreibgeschützte Seiten. Nur als Vorschlag dokumentiert (V-G-03).
- Wird später doch eine Gliederung benötigt (z. B. Abteilungen mit eigenem Datenzugriff), ist das eine
  neue Entscheidung; Abteilungen als *fachliche Gruppen* von Mitgliedern (V-M-04) sind davon unabhängig.
