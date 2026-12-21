#!/usr/bin/env bash
# Erstinstallation von VAMIREO.verein (TA-B05). Ausführlich: docs/INSTALLATION.md.
#
#   scripts/install.sh
#
# Legt .env aus .env.example an (falls nicht vorhanden), erzeugt fehlende Secrets, baut die Images,
# startet den Stack und wartet, bis alle Dienste betriebsbereit sind. Der erste Administrator wird
# danach ausdrücklich angelegt (Befehl wird angezeigt). Vorhandene Daten und Secrets bleiben unverändert.
# shellcheck source=scripts/lib.sh
. "$(dirname "$0")/lib.sh"
require_tools docker

if [ ! -f .env ]; then
  cp .env.example .env
  info ".env aus .env.example angelegt – bitte prüfen (Port, Reverse-Proxy, Ressourcen)."
fi
scripts/generate-secrets.sh "$SECRETS_DIR"
info "Baue die Images (Version $VERSION) …"
compose build --pull
wait_healthy 900
info
info "VAMIREO.verein $VERSION läuft auf ${VEREIN_HTTP_BIND:-127.0.0.1}:${VEREIN_HTTP_PORT:-8490}."
info "Ersten Administrator anlegen (lokales Konto, Passwort wird abgefragt):"
info "  docker compose exec backend verein-cli create-admin --username admin --first-name Vorname --last-name Nachname"
