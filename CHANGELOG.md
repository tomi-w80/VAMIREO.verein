# Changelog

Alle nennenswerten Änderungen an VAMIREO.verein werden hier dokumentiert.
Format angelehnt an [Keep a Changelog](https://keepachangelog.com/de/1.1.0/), Versionierung nach [Semantic Versioning](https://semver.org/lang/de/). Vor 1.0.0 entspricht die Minor-Version der abgeschlossenen Entwicklungsphase (`0.<Phase>.<Korrektur>`).

## [Unveröffentlicht]

## [0.1.0] – 2026-12-21

Erste Fassung von VAMIREO.verein: Grundausstattung nach der VAMIREO-Systemvorgabe (Fassung 1.3), Planungsunterlagen und Vorarbeiten für die Mitgliederübernahme. **Nicht produktionsbereit.** Mitglieder, Beiträge und Finanzen sind noch nicht enthalten. Active Directory und E-Mail-Versand sind nur gegen Testsysteme geprüft (Simulation).

### Hinzugefügt

- **Anmeldung und Benutzer:** Lokale Konten mit Zwei-Faktor-Anmeldung (für Administratoren immer aktiv), Anmeldung mit dem AD-Konto (genau eine Zugangsgruppe) und Windows-Anmeldung auf Domänen-PCs. Neue Benutzer haben keine Rechte; Rollen werden nur in der Anwendung vergeben. Administratoren erhalten keine fachlichen Rechte.
- **Rollen und Rechte:** Rollen frei aus dem Rechtekatalog zusammenstellen; Geltungsbereich ist der gesamte Verein.
- **sys → Organisation:** Vereinsname, Anschrift, Kontaktdaten, Vereinsregister, vertretungsberechtigte Personen, Steuernummer, Gläubiger-Identifikationsnummer (mit Prüfung der Prüfziffer) und Beginn des Geschäftsjahres. Eigenes Vereinslogo mit Vorschau vor dem Speichern; das VAMIREO-Logo lässt sich wiederherstellen.
- **E-Mail:** Versand über eine Warteschlange mit Wiederholungen, E-Mail-Vorlagen und neues **Versandprotokoll** (sys → Versandprotokoll) mit Filter und „Erneut senden“ für fehlgeschlagene Nachrichten.
- **Benachrichtigungen:** Glocke in der Kopfzeile und Seite „Benachrichtigungen“; Aufbewahrungsdauer in den Einstellungen.
- **Links zu anderen VAMIREO-Anwendungen:** Frei pflegbare Liste in sys → Einstellungen (bis zu 20 Einträge, nur HTTPS); die Links stehen unten in der Navigation und öffnen sich in einem neuen Tab.
- **Navigation nach VAMIREO-Vorgabe:** Gruppen Benutzer und Rechte, Organisation, Anbindungen, System und Info; Benutzer mit ausschließlich Administrationsrechten landen direkt in der Systemverwaltung.
- **Farbgebung:** Eigene Navigationsfarbe (dunkles Violett) mit geprüften Kontrasten in hellem und dunklem Modus. Die Farbe ist freigegeben (21.12.2026).
- **Software-Info und Handbuch** in der Anwendung, Installation als App, Audit-Protokoll, Einstellungen zu Sitzungen und Anmeldeschutz.

### Technik

- Grundausstattung aus VAMIREO.recruiting 0.5.6 übernommen und auf eine Installation je Verein vereinfacht (ADR 0002). Fachcode des Bewerbermanagements, Karriereportal und Organisationseinheiten entfernt.
- **WISO-Mitgliederformat:** Lese- und Schreibmodul für den WISO-Mitgliederexport (55 Spalten, Semikolon, UTF-8/Windows-1252/ISO-8859-1, BOM, CRLF/LF, mehrzeilige Felder). Alle Werte bleiben unverändert als Text erhalten; Fehler werden mit Zeile und Spalte gemeldet. Zwei Exportarten: verlustfrei (Rückweg nach WISO) und gegen Formel-Einschleusung geschützt (Tabellenkalkulation). Noch ohne Oberfläche.
- Prüfung von Gläubiger-ID und IBAN nach ISO 7064 (MOD 97-10).
- Architekturentscheidung zur Bankanbindung, freigegeben am 21.12.2026 (ADR 0001: FinTS über python-fints hinter einer Adapter-Schnittstelle, Simulation für Tests; Umsetzung ab Phase 0.4). Es gibt noch keine Bankverbindung.
- Planungsunterlagen: Anforderungsmatrix mit allen `V-` und `TA-` Kennungen, Datenmodell, Rollenmatrix, Entwicklungsplan, offene Entscheidungen, Migrationsplan.
- Standardport 8490.

### Hinweise zum Update

- Erstinstallation; es gibt keine Vorgängerversion von VAMIREO.verein. Datenbankschema: Migration `20261221_0001`.
