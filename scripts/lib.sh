#!/usr/bin/env bash
# Gemeinsame Hilfen der Betriebsskripte (install, update, backup, restore, uninstall).
# Wird mit "source" eingebunden. Alle Skripte laufen im Projektverzeichnis auf dem Docker-Host.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
# Konfigurationsdatei: .env; die Übungsinstallation (scripts/uebung.sh) nutzt .env.uebung.
ENV_FILE="${VEREIN_ENV_FILE:-.env}"
if [ -f "$ENV_FILE" ]; then
  set -a
  # shellcheck disable=SC1090
  . "./$ENV_FILE"
  set +a
fi
SECRETS_DIR="${VEREIN_SECRETS_DIR:-$ROOT/secrets}"
case "$SECRETS_DIR" in /*) ;; *) SECRETS_DIR="$ROOT/${SECRETS_DIR#./}" ;; esac
export VEREIN_SECRETS_DIR="$SECRETS_DIR"
BACKUP_DIR="${VEREIN_BACKUP_DIR:-$ROOT/backups}"
VERSION="$(cat "$ROOT/VERSION")"
# Images immer mit der bereitgestellten Version kennzeichnen, auch wenn .env noch eine ältere nennt
export VEREIN_VERSION="$VERSION"
# Weitere Compose-Dateien, z. B. für Tests: VEREIN_COMPOSE_FILES="-f compose.yaml -f compose.test.yaml"
read -r -a COMPOSE_FILES <<< "${VEREIN_COMPOSE_FILES:--f compose.yaml}"

info() { printf '%s\n' "$*"; }
fail() { printf 'FEHLER: %s\n' "$*" >&2; exit 1; }
compose() {
  if [ -f "$ENV_FILE" ]; then docker compose --env-file "$ENV_FILE" "${COMPOSE_FILES[@]}" "$@"
  else docker compose "${COMPOSE_FILES[@]}" "$@"; fi
}

require_tools() {
  for tool in "$@"; do
    command -v "$tool" >/dev/null 2>&1 || fail "Das Programm $tool wird benötigt, ist aber nicht installiert."
  done
  docker compose version >/dev/null 2>&1 || fail "Docker Compose (Plugin docker compose) wird benötigt."
}

# Bestätigung durch Eintippen eines Worts; --yes überspringt (nur für automatisierte Abläufe).
confirm_word() {
  local word="$1" prompt="$2"
  if [ "${ASSUME_YES:-0}" = "1" ]; then return 0; fi
  [ -t 0 ] || fail "Keine Eingabe möglich. Zum Bestätigen ohne Rückfrage --yes angeben."
  printf '%s\nZum Fortfahren „%s“ eingeben: ' "$prompt" "$word"
  local answer
  read -r answer
  [ "$answer" = "$word" ] || fail "Abgebrochen."
}

running_services() { compose ps --services --status running 2>/dev/null || true; }
is_running() { grep -qx "$1" <<< "$(running_services)"; }

wait_healthy() {
  local timeout="${1:-300}"
  info "Warte auf betriebsbereite Dienste (höchstens ${timeout} s) …"
  compose up -d --wait --wait-timeout "$timeout" "${@:2}" >/dev/null
}

db_psql() { compose exec -T db psql -v ON_ERROR_STOP=1 -U verein_owner "$@"; }
