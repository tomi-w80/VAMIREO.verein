# Installation – VAMIREO.verein

| Merkmal | Wert |
|---|---|
| Version | 0.3.6 |
| Stand | 22.12.2026 |
| Status | Installation für Test- und Abnahmeumgebungen. **Nicht für den Produktivbetrieb freigegeben.** Skripte für Installation, Update, Sicherung, Wiederherstellung und Deinstallation: `scripts/` (TA-B05). |

## 1. Voraussetzungen

| Komponente | Anforderung |
|---|---|
| Betriebssystem | Linux-Server (x86_64) mit Docker Engine ≥ 24 und Docker Compose v2 |
| Ressourcen | 2 vCPU, 7 GB RAM (davon bis 2 GB für ClamAV und bis 768 MB für das Prüfwerkzeug der E-Rechnung), 20 GB freier Speicher zuzüglich Platz für Belege (ab Phase 0.5) |
| Netzwerk | Ein externer Reverse-Proxy (z. B. vorhandener Nginx, Traefik, HAProxy) übernimmt TLS und leitet auf den veröffentlichten Port weiter. Ausgehend: LDAPS/STARTTLS zum Domänencontroller, SMTP zum Mailserver, HTTPS zu den ClamAV-Signaturservern (`database.clamav.net`) oder einem internen Spiegel. Ab 0.9.1, sobald der FinTS-Abruf eingeschaltet ist, zusätzlich HTTPS (Port 443) zu den FinTS-Servern der Banken in `VEREIN_FINTS_ALLOWED_HOSTS` (ADR 0001; ADMINISTRATION.md 9). |
| Build | Zugriff auf Docker Hub, PyPI und npm beim Erstellen der Images, ab 0.3.8 zusätzlich auf `github.com` (Release-Dateien des KoSIT-Prüfwerkzeugs, Prüfsumme wird beim Bau geprüft) – oder vorab gebaute Images aus einer internen Registry |

Die Anwendung benötigt **keine** anderen VAMIREO-Anwendungen, keine gemeinsame Datenbank und keine externen Cloud-Dienste.

## 2. Aufbau

```
Browser ──HTTPS──▶ externer Reverse-Proxy ──HTTP──▶ proxy (nginx, Port 8490 auf 127.0.0.1)
                                                       ├── /app/      interne Oberfläche (statisch; / leitet dorthin)
                                                       ├── /portal/   Mitgliederportal (ab 0.6.0, voreingestellt aus)
                                                       └── /api/      ──▶ backend (FastAPI)
                                                                            ├── db (PostgreSQL 17)
                                                                            ├── redis (Celery-Broker)
                                                                            ├── Volume documents (Vereinslogo, ab 0.5 Belege)
                                                                            ├── einvoice-validator (Prüfwerkzeug E-Rechnung)
                                                                            └── LDAP/AD (ausgehend)
                                                     worker / scheduler (Celery) ──▶ db, redis, LDAP, SMTP, clamav
```

| Dienst | Aufgabe | Netzwerke |
|---|---|---|
| `proxy` | Auslieferung der Oberfläche, Weiterleitung `/api`, Sicherheits-Header, Rate-Limits | `edge` |
| `migrate` | Führt beim Start die Datenbankmigrationen aus und beendet sich | `internal` |
| `backend` | REST-API | `edge`, `internal`, `egress` |
| `worker` | Hintergrundaufgaben (E-Mail-Versand, LDAP-Nachprüfung, Update-Mitteilung, Bereinigung von Sitzungen und gelesenen Benachrichtigungen) | `internal`, `egress` |
| `scheduler` | Zeitplan der Hintergrundaufgaben (Celery Beat) | `internal` |
| `db` | PostgreSQL 17 | `internal` |
| `redis` | Nachrichtenbroker (mit Passwort) | `internal` |
| `clamav` | Virenscanner (`clamd`) für Uploads; Signaturaktualisierung mit `freshclam` | `internal`, `clamav_update` |
| `einvoice-validator` | Prüfwerkzeug der KoSIT für E-Rechnungen (Java, ab 0.3.8), ohne Weboberfläche | `internal` |

- Netzwerk `internal` ist als `internal: true` angelegt: Datenbank und Redis haben keinen Internetzugang und keinen veröffentlichten Port.
- Alle Netzwerk- und Volume-Namen beginnen mit dem Compose-Projektnamen (Standard `vamireo-verein`). Mehrere Installationen oder andere Projekte auf demselben Host kollidieren deshalb nicht, solange Projektname und Port verschieden sind.
- Alle Container der Anwendung laufen mit schreibgeschütztem Dateisystem, ohne zusätzliche Linux-Capabilities und mit `no-new-privileges`. Ausnahme: Das offizielle ClamAV-Image braucht ein beschreibbares Dateisystem; es läuft mit `no-new-privileges` und ist nur aus dem internen Netz erreichbar.
- Volumes: `db_data` (Datenbank), `redis_data`, `documents` (Vereinslogo; ab Phase 0.5 Belege; nur `backend` und `worker`), `clamav_db` (Virensignaturen). `documents` gehört in jede Datensicherung zusammen mit der Datenbank.
- Nach dem ersten Start lädt ClamAV die Signaturen herunter. Das dauert einige Minuten; bis dahin ist der Dienst nicht `healthy` und `worker` startet nicht.

## 3. Installation

### 3.1 Repository und Konfiguration

Installiert wird immer eine **freigegebene Version**: Jede Version steht auf `main` und trägt einen Tag `vX.Y.Z`
(z. B. `v0.9.4`). Die Liste der Versionen zeigt `git tag --list 'v*'`, die Neuerungen `CHANGELOG.md`.

```bash
git clone https://github.com/tomi-w80/VAMIREO.verein.git vamireo-verein
```

```bash
cd vamireo-verein && git checkout v0.9.4
```

```bash
cp .env.example .env
```

In `.env` anpassen:

| Variable | Bedeutung | Standard |
|---|---|---|
| `COMPOSE_PROJECT_NAME` | Projektname, Präfix für Container, Netzwerke, Volumes | `vamireo-verein` |
| `VEREIN_HTTP_BIND` / `VEREIN_HTTP_PORT` | Adresse und Port, auf dem der externe Reverse-Proxy die Anwendung erreicht | `127.0.0.1` / `8490` |
| `VEREIN_TRUSTED_PROXIES` | IP/CIDR des externen Reverse-Proxys; nur von dort wird `X-Forwarded-For` übernommen | `127.0.0.1/32` |
| `VEREIN_SECRETS_DIR` | Verzeichnis mit den Secrets (außerhalb des Repositorys empfohlen) | `./secrets` |
| `VEREIN_SESSION_COOKIE_SECURE` | Sitzungs-Cookie nur über HTTPS. In Produktion zwingend `true`; die Anwendung startet sonst nicht. | `true` |
| `VEREIN_API_DOCS_ENABLED` | OpenAPI-Beschreibung für Berechtigte unter `/api/internal/v1/openapi.json` | `false` |
| `VEREIN_*_CPUS`, `VEREIN_*_MEMORY` | Ressourcenlimits je Dienst | siehe `.env.example` |
| `VEREIN_BACKUP_KEEP_DAYS` | Aufbewahrung der Datensicherungen in Tagen (§5.1; `0` = nie löschen) | `30` |
| `VEREIN_VERSION` | Kennzeichnung der Images; die Skripte setzen sie automatisch aus der Datei `VERSION` | aktuelle Version |
| `VEREIN_CLAMAV_NO_FRESHCLAMD` | `true` schaltet die Signaturaktualisierung ab (nur sinnvoll, wenn die Signaturen anderweitig in das Volume `clamav_db` gelangen) | `false` |

`.env` enthält keine Passwörter. Passwörter und Schlüssel liegen ausschließlich im Secrets-Verzeichnis.

### 3.2 Secrets erzeugen

```bash
scripts/generate-secrets.sh
```

Das Skript erzeugt `master_key`, `db_owner_password`, `db_app_password`, `redis_password` und `backup_key` (Schlüssel der Datensicherungen, §5.1) mit Zufallswerten sowie die leere Datei `kerberos.keytab` (für die Windows-Anmeldung, Administrationshandbuch §5.1; ohne Einrichtung bleibt sie leer). Vorhandene Dateien überschreibt es nie. Das Verzeichnis erhält die Rechte `0700`. Die Dateien sind `0644`, damit die Container-Benutzer sie lesen können.

> **Master-Key sichern.** Mit dem Master-Key sind das LDAP-Bind-Passwort, das SMTP-Passwort und die MFA-Geheimnisse verschlüsselt. Geht er verloren, müssen diese neu eingerichtet werden. Den Schlüssel getrennt von den Datensicherungen aufbewahren.

> **Sicherungsschlüssel sichern.** `secrets/backup_key` (Rechte `0600`) verschlüsselt jede Datensicherung. Ohne ihn lässt sich keine Sicherung wiederherstellen. Eine Kopie gehört an einen getrennten, geschützten Ort (z. B. Tresor oder Passwortverwaltung des Vereins), nicht neben die Sicherungsdateien.

### 3.3 Images bauen und starten

Kurzweg: `scripts/install.sh` legt `.env` aus `.env.example` an (falls nicht vorhanden), erzeugt fehlende Secrets, baut die Images, startet den Stack und wartet, bis alle Dienste betriebsbereit sind. Vorhandene Daten und Secrets bleiben unverändert. Einzeln geht es so:

```bash
docker compose build
```

```bash
docker compose up -d
```

Beim Bauen werden die Systempakete der Basis-Images aktualisiert (Debian-Spiegel `deb.debian.org`, Alpine-Spiegel). Ist der Spiegel nicht erreichbar, bricht der Build ab, damit kein veraltetes Image entsteht. Ein HTTP-Proxy wird über die Umgebungsvariablen `http_proxy`/`https_proxy` an den Build weitergegeben.

Hinter einem TLS-prüfenden Proxy kann beim Bauen eine zusätzliche CA übergeben werden. Sie wird nur während des Builds verwendet und gelangt nicht ins Image:

```bash
DOCKER_BUILDKIT=1 docker build --secret id=extra_ca,src=/pfad/zur/proxy-ca.pem -f backend/Dockerfile -t vamireo-verein-backend:0.9.4 .
```

```bash
DOCKER_BUILDKIT=1 docker build --secret id=extra_ca,src=/pfad/zur/proxy-ca.pem -f frontend/Dockerfile -t vamireo-verein-proxy:0.9.4 .
```

```bash
DOCKER_BUILDKIT=1 docker build --secret id=extra_ca,src=/pfad/zur/proxy-ca.pem -t vamireo-verein-einvoice-validator:0.3.8 deploy/einvoice-validator
```

Kontrolle:

```bash
docker compose ps
```

```bash
curl -s http://127.0.0.1:8490/api/health/ready
```

Alle Dienste müssen `healthy` sein (`migrate` endet mit `exited (0)`). Die Bereitschaftsprüfung liefert `{"status":"ok"}`.

### 3.4 Ersten Administrator anlegen

```bash
docker compose exec backend verein-cli create-admin --username admin --first-name Vorname --last-name Nachname
```

Das Passwort wird verdeckt abgefragt (mindestens 12 Zeichen, darf den Benutzernamen nicht enthalten). Der Befehl verweigert die Ausführung, wenn bereits ein Administrator existiert. Bei der ersten Anmeldung (Schaltfläche „Lokales Konto“) muss der Administrator die Zwei-Faktor-Anmeldung (TOTP, z. B. mit einer Authenticator-App) einrichten und erhält einmalig verwendbare Wiederherstellungscodes, die er sicher aufbewahrt.

Die Administratorrolle enthält **keine** fachlichen Rechte und kann sich keine geben. Für die fachliche Arbeit legt der Administrator unter sys → Benutzer ein **eigenes Konto** an (lokal oder aus dem AD) und weist ihm die Rollen zu, z. B. „Mitgliederverwaltung“, „Beitragsverwaltung“ und „Abrechnung“ (Begründung erforderlich; siehe `ADMINISTRATION.md` und `ROLLEN_RECHTE.md`).

**Anmeldung nur über HTTPS:** Im Betrieb (`VEREIN_ENVIRONMENT=production`) ist das Sitzungs-Cookie auf HTTPS beschränkt; über `http://<Server-IP>:8490` ist keine Anmeldung möglich. Zugang über den externen Reverse-Proxy mit TLS (§3.5). Für eine erste Prüfung ohne Reverse-Proxy genügt ein SSH-Tunnel, weil Browser `localhost` als sicher behandeln: `ssh -L 8490:127.0.0.1:8490 <benutzer>@<server>` und dann im eigenen Browser `http://localhost:8490/app/` öffnen.

### 3.5 Externer Reverse-Proxy

Beispiel für Nginx (TLS-Terminierung auf dem Host):

```nginx
server {
    listen 443 ssl;
    server_name verein.example.invalid;
    ssl_certificate     /etc/ssl/certs/verein.pem;
    ssl_certificate_key /etc/ssl/private/verein.key;
    client_max_body_size 60m;

    location / {
        proxy_pass http://127.0.0.1:8490;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto https;
    }
}
```

Die Oberfläche ist unter `https://<host>/app/` erreichbar (`https://<host>/` leitet dorthin weiter). Ab 0.6.0 liegt das Mitgliederportal unter `https://<host>/portal/`; der Beispielabschnitt oben leitet es bereits weiter. Es ist nach Installation und Update ausgeschaltet und wird erst nach Abnahme und Freigabe des Vereins eingeschaltet (ADMINISTRATION.md §14a). Die öffentliche Adresse muss in sys → Einstellungen als „Öffentliche Adresse der Anwendung“ eingetragen werden; daraus entstehen die Links in E-Mails. Die Anwendung setzt ein Sitzungs-Cookie mit dem Präfix `__Host-` und benötigt deshalb HTTPS.

**Besucheradresse (`VEREIN_TRUSTED_PROXIES`, ab 0.6.3 prüfbar):** Grenzwerte für Anmeldung und Portal gelten je
Besucheradresse. Die Anwendung übernimmt die Adresse aus `X-Forwarded-For` nur, wenn die Anfrage von einer Adresse aus
`VEREIN_TRUSTED_PROXIES` kommt. Läuft der Reverse-Proxy auf demselben Server und ist der Port wie vorgegeben nur an
`127.0.0.1` gebunden, kommen seine Anfragen bei Docker meist **nicht** von `127.0.0.1`, sondern vom Gateway des
Docker-Netzes (z. B. `172.18.0.1`). Dann teilen sich alle Besucher die Grenzwerte. Prüfen: sys → Vereinseinstellungen →
Mitgliederportal aus dem Internet öffnen; die Seite zeigt die erkannte Adresse. Erscheint eine interne Adresse, das
Gateway ermitteln und eintragen:

```bash
docker network inspect "$(basename "$PWD")_edge" --format '{{(index .IPAM.Config 0).Gateway}}'
```

Den Wert mit `/32` in `.env` als `VEREIN_TRUSTED_PROXIES` eintragen (z. B. `172.18.0.1/32`) und `docker compose up -d`
ausführen. Das ist nur sicher, solange der Port an `127.0.0.1` gebunden bleibt (`VEREIN_HTTP_BIND`); sonst könnten
Besucher, die den Port direkt erreichen, eine falsche Adresse vortäuschen. Läuft der Reverse-Proxy auf einem anderen
Rechner, dessen Adresse eintragen und den Port per Firewall nur für diesen Rechner öffnen. Einzelheiten:
`ADMINISTRATION.md` §14b.

## 4. Anbindung an das Active Directory

Die LDAP-Konfiguration erfolgt in der Oberfläche unter **sys → Verzeichnisdienst (LDAP)** und wirkt ohne Neustart. Einzelheiten: `ADMINISTRATION.md` §4. Erforderlich sind:

- Domänencontroller (Hostname, der im Serverzertifikat steht), Port, LDAPS oder STARTTLS,
- Base-DN, Bind-Konto mit Leserechten,
- DN der **einen** Zugangsgruppe,
- das CA-Zertifikat (PEM), das das Serverzertifikat des Domänencontrollers ausgestellt hat.

Unverschlüsselte Verbindungen und das Abschalten der Zertifikatsprüfung sind nicht vorgesehen.

## 5. Betrieb

| Aufgabe | Befehl |
|---|---|
| Status | `docker compose ps` |
| Protokolle | `docker compose logs -f backend worker` |
| Stoppen | `docker compose stop` |
| Starten | `docker compose start` |
| Integrität des Audit-Protokolls prüfen | `docker compose exec backend verein-cli verify-audit` |
| Alte Audit-Einträge entfernen (Vorschau, dann ausführen) | `docker compose run --rm migrate verein-cli purge-audit-log --dry-run` bzw. ohne `--dry-run` |
| Datensicherung | `scripts/backup.sh` (§5.1) |
| Wiederherstellung | `scripts/restore.sh DATEI` (§5.2) |
| Update | `scripts/update.sh` (§5.3) |
| Deinstallation | `scripts/uninstall.sh` (§5.4) |

Technische Protokolle enthalten keine Mitgliederdaten und keine Passwörter.

Alle Skripte lesen `.env` und berücksichtigen `COMPOSE_PROJECT_NAME`, `VEREIN_SECRETS_DIR` und `VEREIN_BACKUP_DIR`. Weitere Compose-Dateien (z. B. für eigene Anpassungen) werden über `VEREIN_COMPOSE_FILES` übergeben, etwa `VEREIN_COMPOSE_FILES="-f compose.yaml -f compose.override.yaml"`.

### 5.1 Datensicherung

```bash
scripts/backup.sh
```

Die Sicherung läuft bei laufendem Betrieb. Sie enthält die Datenbank (`pg_dump`, Custom-Format) und die Dokumentablage (Volume `documents`) sowie ein Manifest mit Version, Migrationsstand, Zeitpunkt (UTC) und Prüfsummen. Das Ganze wird mit `secrets/backup_key` symmetrisch verschlüsselt (GnuPG, AES-256) und als `backups/verein-<Zeitpunkt>-v<Version>.tar.gpg` mit den Rechten `0600` abgelegt (anderer Ort: `VEREIN_BACKUP_DIR`). Die Skripte brauchen auf dem Host `docker`, `gpg`, `tar` und `sha256sum`.

- **Nicht enthalten** sind die Secrets (Master-Key, Datenbank-Passwörter, Sicherungsschlüssel). Sie werden getrennt gesichert (§3.2).
- **Vorgabe des Vereins (OE-18, 22.12.2026):** täglich sichern, **30 Tage** aufbewahren, zusätzlich eine Kopie auf einem **getrennten System** (z. B. NAS in einem anderen Raum), den **Sicherungsschlüssel** `secrets/backup_key` getrennt davon **im Tresor** des Vereins.
- **Aufbewahrung:** Nach jeder erfolgreichen Sicherung löscht das Skript Sicherungen in diesem Verzeichnis, die älter als `VEREIN_BACKUP_KEEP_DAYS` Tage sind (Standard **30**, Einstellung in `.env`; `0` = nie löschen). Gelöscht werden nur Dateien nach dem Muster `verein-*-v*.tar.gpg`, nie die eben erstellte; scheitert die Sicherung, wird nichts gelöscht. Die Kopie auf dem getrennten System verwaltet der Verein mit derselben Frist.
- **Täglicher Zeitplan** auf dem Host, z. B. per Cron um 01:30 Uhr mit anschließender Kopie (Zielpfad anpassen):

  ```cron
  30 1 * * * cd /opt/vamireo-verein && scripts/backup.sh >> /var/log/vamireo-verein-backup.log 2>&1 && rsync -a --delete-after --include='verein-*.tar.gpg' --exclude='*' backups/ /mnt/nas/vamireo-verein/
  ```

  Mit `--delete-after` übernimmt die Kopie die Aufbewahrung von 30 Tagen. Das Protokoll enthält keine Daten, nur Dateinamen, Größe und Dauer.
- Wiederherstellung regelmäßig auf einem Testsystem üben (TA-B06).

### 5.2 Wiederherstellung

```bash
scripts/restore.sh backups/verein-20261221T101801Z-v0.2.0.tar.gpg
```

Ablauf:

1. Die Sicherung wird entschlüsselt und anhand der Prüfsummen geprüft. Bei falschem Schlüssel oder beschädigter Datei bricht das Skript ab, ohne etwas zu verändern.
2. Eine Sicherung aus einer **neueren** Version wird abgelehnt; zuerst diese Version bereitstellen.
3. Nach Eingabe von `WIEDERHERSTELLEN` werden die laufenden Anwendungsdienste gestoppt, die Datenbank neu angelegt und eingespielt und die Dokumentablage ersetzt. **Alle seit der Sicherung erfassten Daten gehen dabei verloren.**
4. Die zuvor laufenden Dienste starten wieder; der Dienst `migrate` bringt eine ältere Sicherung auf den aktuellen Datenbankstand. Das Skript zeigt die Dauer an.

Ohne Terminal (z. B. in Skripten) ist `--yes` nötig: `scripts/restore.sh --yes DATEI`. Gemessene Dauer im automatisierten Test: siehe `TESTREPORT.md`.

Abnahmetest AT-14 (ab 0.9.0): `scripts/check-restore.sh` prüft in der CI, dass nach einem Kontoauszug-Import und
einem Beitragslauf eine Sicherung alles wiederherstellt (Prüfsummen über Rechnungen, Umsätze, Importe mit
Originaldateien, Zuordnungen, Buchungen, Lastschriften, Belege, Audit-Protokoll und Dokumentablage; keine doppelte
Rechnung, Lastschrift oder Umsatz). Das Skript **löscht dabei Daten** und läuft nur mit
`VEREIN_RESTORE_CHECK_CONFIRM=ja`: nur in einer Test- oder Übungsinstallation, **nie beim Verein**. Fehlt ein
Lastschriftstapel, legt es mit `VEREIN_RESTORE_CHECK_SEED=ja` einen fiktiven Stapel „Testfall AT-14“ an (so in der CI,
deren Browser-Tests keinen Stapel erzeugen).

### 5.3 Update

Zuerst die neue Version bereitstellen. Updates erfolgen über die **Versionsnummer** (Tag `vX.Y.Z` auf `main`),
nicht über einen Entwicklungszweig:

```bash
git fetch --tags origin
```

```bash
git checkout v0.3.8
```

Die Versionsnummer ersetzen Sie durch die gewünschte Version. Den Tag setzt der Auftraggeber auf GitHub, bevor er
aktualisiert (Releases → „Draft a new release“ → Tag `vX.Y.Z` auf `main`); den passenden Commit nennt die
Entwicklung mit jeder Version. Liefert `git checkout` „did not match any file(s)“, ist der Tag noch nicht gesetzt. `git checkout` meldet dabei „detached HEAD“; das ist
bei einer Installation über Tags so gewollt. Eine Installation, die bisher einem Entwicklungszweig folgte, wechselt
mit denselben zwei Befehlen auf die Tags. Danach:

```bash
scripts/update.sh
```

Das Skript ergänzt fehlende Secrets einer neuen Version (vorhandene bleiben unverändert), erstellt eine Sicherung (§5.1; nur mit `--no-backup` entfällt sie), baut die Images neu und startet den Stack. Die Datenbankmigrationen laufen automatisch, sind vorwärtsgerichtet und verlustfrei. Rückweg bei Problemen: vorherige Version bereitstellen und `scripts/restore.sh` mit der eben erstellten Sicherung ausführen.

### 5.4 Deinstallation

```bash
scripts/uninstall.sh
```

Entfernt Container und Netze; Datenbank und Dokumente (Volumes) bleiben erhalten. Erst `scripts/uninstall.sh --purge-data` löscht nach Eingabe von `ENDGUELTIG-LOESCHEN` auch die Volumes – endgültig. Vorher ist eine aktuelle Sicherung Pflicht, und die Löschung des Datenbestands bedarf der Freigabe des Vereins. Secrets und Sicherungen löscht das Skript nie; es nennt ihre Ablageorte.

## 6. Nur für Test- und Entwicklungsumgebungen

| Zweck | Befehl |
|---|---|
| Entwicklungsdienste (PostgreSQL, Redis, Test-AD auf `127.0.0.1`) | `docker compose -f compose.dev.yaml up -d` |
| Stack mit Test-AD und Mailpit (Simulation), ClamAV ohne Signaturaktualisierung | `docker compose -f compose.yaml -f compose.test.yaml up -d` |

Das Test-AD ist ein Samba-Container mit fiktiven Konten und einer eigenen Test-CA. Ergebnisse dagegen gelten als **Simulation** (TA-T03).

**Übungsinstallation für Schulungen (ab 0.9.4):** `scripts/uebung.sh anlegen` legt neben der echten Installation eine
getrennte Installation mit erfundenen Daten an (eigenes Compose-Projekt `vamireo-verein-uebung`, Port 8491, eigene
Datenbank und Secrets, E-Mails gesperrt, Bankabruf nur simuliert). Ausführlich: `ADMINISTRATION.md` §14c.

## 7. Noch nicht enthalten (folgt laut Entwicklungsplan)

- Eingang von E-Rechnungen (OE-21).
- Bankabruf per FinTS ist ab 0.9.1 enthalten (nur lesend, ADR 0001), aber mit keiner Bank abgenommen; der Echttest
  (AT-05) erfolgt nur nach gesonderter Freigabe des Vereins. Das Mitgliederportal (ab 0.6.0) ist ausgeschaltet, bis der
  Verein es freigibt (`ADMINISTRATION.md` §14b).
