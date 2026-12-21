# Testreport – VAMIREO.verein

Ergebnisse je Version. Nicht ausgeführte Tests sind als solche aufgeführt; Tests gegen Testsysteme sind als
**Simulation** gekennzeichnet (TA-T03). Testdaten sind ausschließlich fiktiv (V-X-04).

## Version 0.1.0 – 21.12.2026

**Umgebung:** Entwicklungscontainer (Linux), Python 3.12.3, Node 22, PostgreSQL 17.12 (Container), Redis
(Container), Samba-Test-AD 4.19.5 mit Test-CA und KDC (Container), Playwright 1.63 mit Chromium.
Lauf am 21.12.2026, 09:10–09:13 UTC.

### Ergebnisse

| Prüfung | Befehl | Ergebnis | Hinweis |
|---|---|---|---|
| Backend Unit | `pytest tests/unit` | **59 bestanden** | inkl. 21 Tests WISO-Format, 17 Tests SEPA-Prüfziffern |
| Backend API | `pytest tests/api` | **62 bestanden** | echte PostgreSQL 17, eingeschränkte Anwendungsrolle; E-Mail gegen lokalen SMTP-Testserver (**Simulation**) |
| LDAP und Windows-Anmeldung | `pytest tests/ldap` mit `VEREIN_TEST_REQUIRE_LDAP=1` | **33 bestanden** | gegen Samba-Test-AD und dessen KDC (**Simulation**); nicht gegen das AD des Vereins und nicht mit einem Windows-Browser |
| Backend gesamt | `pytest -q -rs` | **154 bestanden, 0 übersprungen, 0 fehlgeschlagen** | |
| Lint / Format Backend | `ruff check .`, `ruff format --check .` | bestanden | |
| Typprüfung Backend | `mypy app` | bestanden (81 Dateien) | |
| Frontend Lint / Format | `eslint .`, `prettier --check` | bestanden | |
| Frontend Typprüfung | `tsc -b --noEmit` | bestanden | |
| Frontend Unit | `vitest run` | **37 bestanden** (4 Dateien) | Navigation (TA-N03, TA-N06), Info/Handbuch, Kontrast (23 Prüfungen, TA-F02), Formatierung |
| Frontend Build | `vite build` | bestanden | |
| End-to-End mit axe | `playwright test` | **5 bestanden** | siehe Einschränkung unten |

**Einschränkung E2E:** Die Browser-Tests liefen gegen Backend (uvicorn) und Oberfläche (`vite preview`) direkt,
**nicht** gegen den Compose-Stack mit nginx. Sicherheits-Header, CSP und Rate-Limits des Proxys sind damit nicht
geprüft. In der CI ist der vollständige Compose-Lauf vorgesehen.

**Korrektur während des Testlaufs:** Der E2E-Test deckte auf, dass ein reiner Administrator auch beim bewussten
Wechsel auf den Reiter „verein“ sofort nach sys umgeleitet wurde. Behoben (Umleitung nur beim Ankommen nach der
Anmeldung); danach alle Tests erneut ausgeführt.

### E2E-Tests im Einzelnen

| Test | Prüft |
|---|---|
| Anmeldeseite | Original-Logo bytegleich ausgeliefert, axe ohne Befund |
| Administrator | Zwei-Faktor-Pflicht beim ersten Anmelden (TA-P03), Start direkt in sys (TA-N03), Sys-Gruppen in der Reihenfolge der Vorgabe (TA §5.1), ohne fachliche Rechte nur „Übersicht“ im Reiter verein, axe |
| Organisation | ungültige Gläubiger-ID abgewiesen (Prüfziffer), gültige gespeichert, Vereinsname in der Kopfzeile (V-R-01, TA-O01) |
| Einstellungen | VAMIREO-Anwendungen als Liste, `http://` abgewiesen, `https://` gespeichert, Link mit `target="_blank"` und `rel="noopener noreferrer"` (TA-Q01–Q04) |
| Versandprotokoll, Benachrichtigungen, Info | Seiten erreichbar, axe ohne Befund, dunkler Modus |

### CI auf GitHub

Lauf [50767571122](https://github.com/tomi-w80/VAMIREO.verein/actions/runs/50767571122) zum Commit `e2c3a18` am 21.12.2026: **alle vier Jobs erfolgreich.**

| Job | Schritte |
|---|---|
| backend | ruff, mypy, pytest mit echter PostgreSQL und Test-AD (**Simulation**), pip-audit |
| frontend | ESLint/Prettier, tsc, Vitest, Build, npm audit (hoch/kritisch) |
| e2e | Compose-Stack mit nginx, Test-AD und Mailpit (**Simulation**) gebaut und gestartet, Playwright mit axe über den Proxy, Parallelbetrieb `check-parallel.sh` |
| images | Images gebaut, Trivy-Scan beider Images (kritisch/hoch) ohne Befund |

Damit liefen die Browser-Tests in der CI auch über nginx. Die Sicherheits-Header selbst prüft noch kein eigener Test.

### Nicht ausgeführt

| Prüfung | Grund | Wann |
|---|---|---|
| Eigener Test der Sicherheits-Header (CSP, HSTS) | noch kein Test vorhanden | Phase 0.2 |
| ClamAV-Prüfung | in 0.1.0 kein Datei-Upload außer dem Logo (Typ- und Größenprüfung getestet) | Phase 0.5 |
| OWASP ZAP (TA-X07) | vor der Freigabe | 0.9 |
| Gerätetests der App-Installation (TA-W04) | keine Geräte in dieser Umgebung | 0.9 |
| AD des Vereins, Terminalserver mit Windows-Anmeldung | Zugang beim Auftraggeber | Testumgebung des Auftraggebers |
| Mailserver des Vereins | Zugang beim Auftraggeber | Testumgebung des Auftraggebers |
| Backup und Wiederherstellung (TA-B06, AT-14) | Skripte fehlen noch | Phase 0.2 |
| Bankanbindung (AT-05) | noch nicht umgesetzt; keine Verbindung zu Banken | ab 0.4 (Simulation), real nur nach Freigabe |

### Bewertung

Die Grundausstattung und die Vorarbeiten der Phase 0.1 sind automatisiert geprüft. Die Anwendung enthält noch
keine fachlichen Funktionen und ist **nicht produktionsbereit**.
