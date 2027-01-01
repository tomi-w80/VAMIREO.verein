# Architektur – VAMIREO.verein

| Merkmal | Wert |
|---|---|
| Stand | 21.12.2026, Version 0.1.0 |
| Verbindliche Vorgabe | [VAMIREO.sys – Technische Anforderungen](https://github.com/tomi-w80/VAMIREO.sys/blob/main/TECHNISCHE_ANFORDERUNGEN_VAMIREO.md), Fassung 1.3 |
| Entscheidungen | `docs/adr/` (0001 Bankanbindung – angenommen, 0002 Übernahme der Grundausstattung, 0003 Rechnungs-PDF und E-Rechnung – angenommen) |

Dieses Dokument beschreibt nur den Aufbau von VAMIREO.verein und die **Abweichungen** von der Systemvorgabe.
Was dort steht, wird hier nicht wiederholt.

## 1. Grundsätze

- Ein Verein je Installation (V-R-01); mehrere Konten je Verein ab Phase 0.4.
- Fachlogik im Backend; die Oberfläche zeigt nur an, was der Server erlaubt (TA-R03).
- Originaldaten (Importzeilen, Bankumsätze, Belege) bleiben unverändert; fachliche Zuordnung liegt getrennt daneben (V-I-03, V-K-01).
- Geldbeträge als `Decimal`/`numeric(14,2)`, nie als Gleitkommazahl (V-K-01).
- Zeitpunkte in UTC (`timestamptz`), Fachdaten (Beitragszeitraum, Buchungstag) als `date` in Europe/Berlin (TA-G06).
- Wiederholbare Hintergrundaufträge sind idempotent: Eindeutigkeitsschlüssel in der Datenbank statt Prüfung im Code (V-B-04, V-F-06).

## 2. Technologie

| Bereich | Technik |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic 2, SQLAlchemy 2, Alembic |
| Datenbank | PostgreSQL 17 |
| Hintergrundaufträge | Celery mit Redis als Broker; Zeitplan über `scheduler` (Celery beat) |
| Oberfläche | React 19, TypeScript, Vite, TanStack Query; Systemschrift, keine externen Dateien |
| Proxy | nginx (CSP `default-src 'self'`, HSTS, Rate-Limits) |
| Virenprüfung | ClamAV (`clamd`, INSTREAM über das interne Netz) |
| Anmeldung | lokal (Argon2id, TOTP), LDAP/AD (LDAPS/StartTLS), Windows-Anmeldung (Kerberos/SPNEGO) |
| Tests | pytest (echte PostgreSQL), Vitest, Playwright mit axe |
| Kontoauszug-Import (0.4.1) | eigene Parser für CAMT (XML über `defusedxml` 0.7.1, PSF-Lizenz, GPL-verträglich), MT940 und CSV; keine Verbindung zu einer Bank |
| SEPA-Lastschrift (0.4.2) | Datei pain.008.001.08 aus eigenem Baustein (`app/domain/pain008.py`), Schemaprüfung mit `lxml` 6.2.1 (BSD-3-Lizenz, GPL-verträglich) gegen das ISO-20022-Schema (aus `sepaxml` 2.7.0, MIT) ohne Netzzugriff; Datei verschlüsselt in der Datenbank; keine Verbindung zu einer Bank |
| Excel-Export (0.7.0) | `openpyxl` 3.1.5 (MIT-Lizenz, GPL-verträglich), lokal; Texte nie als Formel |
| Bankanbindung (0.4.4, 0.9.1) | nach ADR 0001: `BankingAdapter`-Schnittstelle, Simulation für Tests; ab 0.9.1 FinTS 3.0 nur lesend mit `fints` (python-fints) 5.0.1 (LGPL-3.0-or-later, GPL-verträglich, unverändert als Bibliothek eingebunden). Mitgebracht: `mt-940` 5.1.3 (BSD-3), `sepaxml` 2.7.0 (MIT) mit `xmlschema`/`elementpath` (MIT) und `text-unidecode` (Artistic/GPL), `enum-tools` 0.12.0 (LGPL-3.0-or-later), `bleach` 6.4.0 (Apache-2.0, Ausnahme GHSA-g75f-g53v-794x: OE-46), `requests` (Apache-2.0). Verbindung nur zu Servern der Positivliste |

## 3. Container und Netze

```mermaid
flowchart LR
  U[Browser / App] -->|HTTPS über Reverse-Proxy| P[proxy<br/>nginx]
  subgraph edge
    P
  end
  P --> B[backend]
  subgraph internal
    B --> DB[(db<br/>PostgreSQL)]
    B --> R[(redis)]
    W[worker] --> DB
    W --> R
    S[scheduler] --> R
    B --> C[clamav]
    W --> C
  end
  B -->|egress: LDAP, SMTP| X[AD / Mailserver]
  W -->|egress: SMTP| X
```

| Dienst | Aufgabe | Netze |
|---|---|---|
| `proxy` | einziger veröffentlichter Port (Standard 8490), statische Dateien, Weiterleitung `/api/` | edge |
| `migrate` | Alembic-Migrationen vor dem Start | internal |
| `backend` | API | edge, internal, egress |
| `worker` | Mailversand, LDAP-Nachprüfung, Bereinigung | internal, egress |
| `scheduler` | Zeitplan | internal |
| `db`, `redis` | ohne veröffentlichten Port (TA-B01) | internal |
| `clamav` | Virenprüfung; Signaturaktualisierung über eigenes Netz | internal, clamav_update |

Geplante Erweiterung in Phase 0.4: ausgehende TLS-Verbindungen nur zu den bestätigten FinTS-Adressen
(Allowlist im Proxy-/Firewall-Konzept, ADR 0001 Punkt 7). Falls Plan B (HBCI4Java) nötig wird, kommt ein
interner Dienst `banking` ohne veröffentlichten Port hinzu.

Testergänzungen (`compose.test.yaml`): `mailpit` (SMTP-Simulation), `test-ad` (Samba-AD mit Kerberos, Simulation).

## 4. Backend

```text
backend/app/
├── api/internal/        Router (dünn): auth, notifications, admin/*
├── authn/               Anmeldung, Sitzungen, CSRF
├── authz/               Rechtekatalog, Principal, Policies (visible_or_404)
├── domain/              reine Fachfunktionen ohne Datenbank: sepa.py, wiso_csv.py
├── services/            Anwendungslogik: outbox (queue_mail), organization, settings, ldap, kerberos …
├── models/              SQLAlchemy-Modelle (siehe DATENMODELL.md)
├── workers/             Celery-Aufgaben und Zeitplan
└── cli.py               verein-cli (create-admin, Bereinigung)
```

- **Rechteprüfung:** Jeder interne Endpunkt hängt an `require(...)` aus `app/authz`; `tests/api/test_policy_coverage.py` schlägt fehl, wenn ein Endpunkt ohne Prüfung hinzukommt.
- **`app/domain`:** Funktionen ohne Seiteneffekte (Prüfziffern, CSV-Format). Sie sind einzeln getestet und werden von den Diensten der späteren Phasen genutzt.
- **WISO-Format (`domain/wiso_csv.py`):** liest Bytes strikt in der gewählten Kodierung, behält jeden Wert als Text, meldet Probleme als `Issue(line, column, message, severity)` und schreibt wahlweise verlustfrei (`RAW`) oder mit Formelschutz (`SAFE`). Einzelheiten: `MIGRATION.md` §2.
- **E-Mail:** transaktionale Outbox (`email_messages`); fachliche Module rufen nur `queue_mail(template_key, recipient, context, related, idempotency_key)` auf (TA-M04).

## 5. Oberfläche

```text
frontend/src/
├── components/shell/    Kopfzeile, Navigation (nav.ts ist die Konfiguration), Theme
├── pages/               Übersicht, Konto, Benachrichtigungen
├── pages/admin/         sys-Seiten
├── pages/info/          Software-Info, Handbuch (aus docs/ beim Build)
└── styles/tokens.css    alle Farben (hell und dunkel)
```

- Navigation aus `nav.ts`; `nav.test.ts` prüft die Reihenfolge der Sys-Gruppen, das Recht jedes Punktes und dass jede Route dasselbe Recht verlangt (TA-N06).
- Fachliche Menügruppen (Mitglieder, Beiträge, Finanzen, Auswertungen, Stammdaten) kommen erst mit ihrer Phase hinzu.

## 6. Navigationsfarbe (TA-F01–F04)

**Dunkles Violett** – vom Auftraggeber freigegeben am 21.12.2026 (OE-02). Die Farbe unterscheidet
sich deutlich von recruiting (Petrol) und dem VAMIREO-Gesamtsystem (Blau `#0069B4`) und passt zum violetten
Anteil des VAMIREO.verein-Logos.

| Variable | Hell | Dunkel |
|---|---|---|
| `--shell-nav` (Grundfarbe) | `#3a1d5c` | `#2e1749` |
| `--shell-nav-hover` | `#472870` | `#3d2160` |
| `--shell-nav-active` | `#563580` | `#4d2e74` |
| `--shell-tab-active` | `#4c2b76` | `#42256a` |
| `--shell-head` (Kopfzeile, neutral) | `#1e252e` | `#12161b` |
| `--shell-text` | `#ffffff` | `#ffffff` |
| `--shell-accent` (Markierung, Fokus) | `#dcb8ff` | `#dcb8ff` |
| `--shell-muted` | `#dccdee` | `#dccdee` |
| `--shell-org` (Organisationsname) | `#e4d6f5` | `#e4d6f5` |

Gemessene Kontraste (WCAG 2.2, automatisch geprüft in `frontend/src/styles/contrast.test.ts`):

| Paar | Hell | Dunkel | Mindestwert |
|---|---|---|---|
| Schrift auf Navigation | 13,9 : 1 | 15,7 : 1 | 4,5 : 1 |
| Schrift auf Hover | 11,6 : 1 | 13,3 : 1 | 4,5 : 1 |
| Schrift auf aktivem Punkt | 9,5 : 1 | 10,7 : 1 | 4,5 : 1 |
| Schrift auf aktivem Reiter | 11,0 : 1 | 12,3 : 1 | 4,5 : 1 |
| Markierung/Fokus auf Navigation | 8,2 : 1 | 9,2 : 1 | 3 : 1 |
| Markierung/Fokus auf aktivem Punkt | 5,6 : 1 | 6,3 : 1 | 3 : 1 |
| gedämpfte Schrift auf Navigation | 9,3 : 1 | 10,5 : 1 | 4,5 : 1 |
| Organisationsname auf Kopfzeile | 11,2 : 1 | 13,2 : 1 | 4,5 : 1 |

Manifest und `theme-color` verwenden `#3a1d5c`.

## 7. Abweichungen von der Systemvorgabe und der Vorlage

| Thema | Umsetzung | Begründung / Stand |
|---|---|---|
| Geltungsbereiche von Rollen | nur „Gesamter Verein“; Organisationseinheiten und Stellvertretungen der Vorlage entfernt | ein Verein je Installation (V-R-01); Sys-Vorgabe verlangt Geltungsbereiche nur, wo fachlich nötig. Objektbezogene Prüfung bleibt (`visible_or_404`) |
| Sehen/Ändern je Sys-Seite (TA-S02) | `…read` und `…manage` je Seite, „ändern“ schließt Ansehen ein | Trennung in 0.3.4 (OE-12); Vorschlag für die Vorlage |
| Changelog (TA-C01) | Versionsliste auf der Seite Software-Info | wie Vorlage; nach OE-13/C-1 kein eigener Punkt (freigegebene Abweichung) |
| Gemeinsame Anmeldung (TA-SSO01–10) | nicht vorhanden | Anmeldedienst existiert noch nicht (OE-14) |
| Skripte install/update/backup/restore/uninstall (TA-B05) | fehlen | Phase 0.2 |
| Linkliste zu VAMIREO-Anwendungen | freie Liste (bis 20) statt drei fester Felder | erfüllt TA-Q02; Verbesserung für die Vorlage |
| Banking | zusätzliche externe Verbindung zu Banken | ausdrücklich gewollt (V-G-04); ADR 0001, freigegeben 21.12.2026 |

Verbesserungsvorschläge für die Vorlage (VAMIREO.recruiting / VAMIREO.sys) sind in ADR 0002 gesammelt; an
anderen Repositories wurde nichts geändert (V-G-03).

## 8. Betrieb

- Installation, Update und Sicherung: `INSTALLATION.md`, `ADMINISTRATION.md`.
- Standardport 8490 (Testbetrieb); produktiv hinter einem Reverse-Proxy mit HTTPS.
- Build hinter TLS-prüfenden Proxys: optionales BuildKit-Secret `extra_ca` (siehe `INSTALLATION.md`).
