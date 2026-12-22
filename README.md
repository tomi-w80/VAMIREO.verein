# VAMIREO.verein

Eigenständige, selbst gehostete Vereinsverwaltung der VAMIREO-Familie: Mitglieder, Beiträge und Rechnungen,
Vereinsfinanzen mit Bankabruf und nachvollziehbare Mittelverwendung bei Förderprojekten. Nachfolger von
WISO MeinVerein Desktop.

> **Version 0.3.6 – Phase 0.3 (Beiträge und Spenden, Teil 6; Vorbereitung der Abnahme des WISO-Imports).**
> Umgesetzt ist die Grundausstattung nach der VAMIREO-Systemvorgabe: Anmeldung (lokal mit Zwei-Faktor, AD/LDAP,
> Windows-Anmeldung), Benutzer, Rollen und Rechte, Sys → Organisation mit Vereinsstammdaten, E-Mail-Versand mit
> Warteschlange, Vorlagen und Versandprotokoll, Benachrichtigungen, Einstellungen mit Links zu den übrigen
> VAMIREO-Anwendungen, Audit-Protokoll, Software-Info und Handbuch, Installation als App. Dazu kommen
> Mitglieder und Kontakte (Liste, Maske, Archivierung, Nummernkreis, Zusatzfelder, Export), der WISO-Import mit
> Probelauf und verlustfreiem Rückexport sowie Skripte für Installation, Update, verschlüsselte Sicherung,
> Wiederherstellung und Deinstallation. Die Architekturentscheidung zur Bankanbindung ist freigegeben
> (21.12.2026; Umsetzung ab Phase 0.4).
> Seit 0.3.0: Pool der Beiträge und Spenden mit Betrag ab Datum, Zahlungsarten, Textbausteine mit sicheren
> Platzhaltern und die Zuordnung je Mitglied mit zuzüglichem Betrag, Intervall, nächster Rechnung und Zahler.
> Neu in 0.3.1: Die fällige Rechnung entsteht täglich automatisch als **Entwurf** zur Prüfung und Freigabe,
> mit Schutz gegen Doppelabrechnung. Neu in 0.3.2: Abrechnung je Pooleintrag wahlweise nach Geschäftsjahr mit
> anteiligem Beitrag bei unterjährigem Eintritt (Regel je Satzung einstellbar) und ein einschaltbares
> Vier-Augen-Prinzip bei der Freigabe sowie ein Abrechnungsbeginn (Stichtag) für den Übergang aus WISO. Neu in
> 0.3.3: Festschreibung mit lückenloser Rechnungsnummer, Storno, Briefpapier des Vereins als PDF und
> Rechnungs-PDF mit GiroCode. Neu in 0.3.4: **Versand** von Rechnungen und Stornos per E-Mail mit PDF, ohne
> gültige E-Mail-Adresse über eine **Druckliste** mit Sammel-PDF für den Postversand. Neu in 0.3.5: selbst
> hinterlegte **Erlöse** und **Rechnungen über Erlöse** mit Steuerausweis je Satz. Neu in 0.3.7: **Funktionen**
> im Verein mit Zeitraum, **Bankverbindungen** mit verschlüsselter IBAN, Ortsteil und der Import einer
> **Mitgliederliste (CSV)**. Neu in 0.3.8: **E-Rechnung** (XRechnung, ZUGFeRD) für Rechnungen über Erlöse, geprüft
> mit dem Prüfwerkzeug der KoSIT. Die Finanzen fehlen noch. Beide Importe sind nur mit künstlichen
> Dateien geprüft. Die Anwendung ist **nicht produktionsbereit**.

## Dokumentation

| Dokument | Inhalt |
|---|---|
| [Pflichtenheft](docs/PFLICHTENHEFT_VAMIREO.verein.md) | Fachliche Anforderungen (Fassung 0.1) |
| [VAMIREO-Systemvorgabe](https://github.com/tomi-w80/VAMIREO.sys/blob/main/TECHNISCHE_ANFORDERUNGEN_VAMIREO.md) | Verbindliche technische Vorgabe (wird referenziert, nicht kopiert) |
| [Architektur](docs/ARCHITEKTUR.md) | Aufbau, Abweichungen, Navigationsfarbe |
| [Datenmodell](docs/DATENMODELL.md) | Tabellen der Grundausstattung und fachlicher Entwurf |
| [Rollen und Rechte](docs/ROLLEN_RECHTE.md) | Rechtekatalog, geplante Rollen, Rollenmatrix |
| [Entwicklungsplan](docs/ENTWICKLUNGSPLAN.md) | Phasen und aktueller Stand |
| [Anforderungsmatrix](docs/ANFORDERUNGSMATRIX.md) | Alle `V-` und `TA-` Kennungen → Umsetzung → Test |
| [Offene Entscheidungen](docs/OFFENE_ENTSCHEIDUNGEN.md) | Punkte für den Auftraggeber |
| [Migration](docs/MIGRATION.md) | WISO-Übernahme, benötigte Exporte |
| [ADRs](docs/adr/) | Architekturentscheidungen (Bankanbindung, Übernahme der Grundausstattung, Rechnungs-PDF und E-Rechnung – angenommen) |
| [Feinkonzept 0.3](docs/KONZEPT_PHASE_0.3.md) / [Entscheidungsvorlage 0.3](docs/ENTSCHEIDUNGSVORLAGE_0.3.md) | Vorbereitung Beiträge, Abrechnung und Rechnungen |
| [Installation](docs/INSTALLATION.md) · [Administration](docs/ADMINISTRATION.md) · [Benutzerhandbuch](docs/BENUTZERHANDBUCH.md) | Betrieb und Bedienung |
| [Datenschutz](docs/DATENSCHUTZ.md) | Datenkategorien, Zugriff, Löschung (Entwurf) |
| [Testplan](docs/TESTPLAN.md) / [Testreport](docs/TESTREPORT.md) | Teststrategie und Ergebnisse |
| [Changelog](CHANGELOG.md) | Änderungen je Version |

## Technologie-Stack

Python 3.12 · FastAPI · Pydantic 2 · SQLAlchemy 2 · Alembic · PostgreSQL 17 · Celery + Redis · React 19 +
TypeScript + Vite · nginx · ClamAV · Docker Compose · pytest · Vitest · Playwright mit axe.

## Schnellstart (Test-/Entwicklungsumgebung)

```bash
scripts/install.sh
```

```bash
docker compose exec backend verein-cli create-admin --username admin --first-name Vorname --last-name Nachname
```

Danach unter `http://127.0.0.1:8490/app/` anmelden (Zwei-Faktor-Einrichtung beim ersten Anmelden). Für den
Betrieb hinter einem Reverse-Proxy mit HTTPS, Sicherung, Wiederherstellung und Update siehe
[Installation](docs/INSTALLATION.md).

## Versionierung und Lizenz

Version in `VERSION`; vor 1.0.0 gilt `0.<Phase>.<Korrektur>`. Lizenz: GNU GPL v3 oder später (`LICENSE`).

## Branding

Das Original-Logo liegt unverändert unter `assets/branding/vamireo-verein-logo-original.webp`. Es darf nicht
verändert oder neu generiert werden; die App-Symbole werden mit `scripts/make-app-icons.py` daraus ausgeschnitten.
