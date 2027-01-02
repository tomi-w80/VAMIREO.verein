#!/usr/bin/env bash
# Übungsinstallation von VAMIREO.verein (0.9.4, AB-2, AB-3). Ausführlich: docs/ADMINISTRATION.md „Übungsinstallation“.
#
#   scripts/uebung.sh anlegen     getrennte Installation anlegen, starten und mit erfundenen Daten füllen
#   scripts/uebung.sh starten     Übungsinstallation starten
#   scripts/uebung.sh stoppen     Übungsinstallation anhalten (Daten bleiben)
#   scripts/uebung.sh entfernen   Übungsinstallation samt Daten löschen (Rückfrage, --yes überspringt sie)
#
# Die Übung läuft als eigenes Compose-Projekt mit eigener Konfiguration (.env.uebung), eigenen Secrets
# (secrets-uebung/), eigener Datenbank und eigenem Port (Voreinstellung 8491). Sie berührt die echte Installation
# nicht. Jede Seite, jedes PDF und jede E-Mail trägt „ÜBUNG – erfundene Daten“; E-Mails werden nicht versendet,
# der Bankabruf ist nur simuliert. Das Füllen verweigert der Server, wenn die Datenbank schon Fachdaten enthält.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ENV_UEBUNG="$ROOT/.env.uebung"
PROJECT="vamireo-verein-uebung"

write_env() {
  [ -f "$ENV_UEBUNG" ] && return 0
  sed -e "s/^COMPOSE_PROJECT_NAME=.*/COMPOSE_PROJECT_NAME=$PROJECT/" \
      -e "s/^VEREIN_HTTP_PORT=.*/VEREIN_HTTP_PORT=${UEBUNG_PORT:-8491}/" \
      -e "s|^VEREIN_SECRETS_DIR=.*|VEREIN_SECRETS_DIR=./secrets-uebung|" \
      -e "s/^VEREIN_BANKING_SIMULATION=.*/VEREIN_BANKING_SIMULATION=true/" \
      -e "s/^VEREIN_BANKING_FINTS=.*/VEREIN_BANKING_FINTS=false/" \
      -e "s/^VEREIN_FINTS_ALLOWED_HOSTS=.*/VEREIN_FINTS_ALLOWED_HOSTS=/" \
      -e "s/^VEREIN_TRAINING_MODE=.*/VEREIN_TRAINING_MODE=true/" \
      "$ROOT/.env.example" > "$ENV_UEBUNG"
  printf '%s\n' ".env.uebung angelegt (Port ${UEBUNG_PORT:-8491}, Übungsmodus an)."
}

action="${1:-}"
case "$action" in anlegen|starten|stoppen|entfernen) ;; *)
  printf 'Aufruf: %s anlegen|starten|stoppen|entfernen [--yes]\n' "$0" >&2; exit 2 ;;
esac
if [ "${2:-}" = "--yes" ]; then export ASSUME_YES=1; fi
[ "$action" = "anlegen" ] && write_env
[ -f "$ENV_UEBUNG" ] || { printf 'FEHLER: Keine Übungsinstallation (.env.uebung fehlt).\n' >&2; exit 1; }

export VEREIN_ENV_FILE=.env.uebung
# shellcheck source=scripts/lib.sh
. "$ROOT/scripts/lib.sh"
require_tools docker

# Schutz der echten Installation: nur mit eigenem Projektnamen, eigenen Secrets und eingeschaltetem Übungsmodus
[ "${COMPOSE_PROJECT_NAME:-}" = "$PROJECT" ] || fail ".env.uebung muss COMPOSE_PROJECT_NAME=$PROJECT enthalten."
[ "${VEREIN_TRAINING_MODE:-false}" = "true" ] || fail ".env.uebung muss VEREIN_TRAINING_MODE=true enthalten."
[ "${VEREIN_BANKING_FINTS:-false}" = "false" ] || fail "In der Übungsinstallation bleibt FinTS aus."
case "$SECRETS_DIR" in "$ROOT/secrets"|"$ROOT/secrets/") fail "Die Übung braucht eigene Secrets (secrets-uebung).";; esac

case "$action" in
  anlegen)
    scripts/generate-secrets.sh "$SECRETS_DIR" >/dev/null
    info "Baue bzw. verwende die Images (Version $VERSION) …"
    compose build
    wait_healthy 900
    pw_file="$SECRETS_DIR/uebung_passwort"
    if [ ! -s "$pw_file" ]; then
      (umask 077; head -c 24 /dev/urandom | base64 | tr -d '\n/+=' | cut -c1-20 > "$pw_file")
    fi
    pw="$(cat "$pw_file")"
    info "Lege den Übungsadministrator an …"
    printf '%s\n' "$pw" | compose exec -T backend verein-cli create-admin --username uebung.admin \
      --first-name Übung --last-name Administration --password-stdin
    info "Fülle die Übung mit erfundenen Daten …"
    printf '%s\n' "$pw" | compose exec -T backend verein-cli training-data --password-stdin
    info
    info "Übungsinstallation läuft auf ${VEREIN_HTTP_BIND:-127.0.0.1}:${VEREIN_HTTP_PORT:-8491}."
    info "Alle Übungskonten (uebung.admin, uebung.mitglieder, …) haben das Passwort in $pw_file."
    info "uebung.admin richtet bei der ersten Anmeldung den zweiten Faktor ein."
    ;;
  starten) wait_healthy 600; info "Übungsinstallation läuft auf Port ${VEREIN_HTTP_PORT:-8491}." ;;
  stoppen) compose stop; info "Übungsinstallation angehalten." ;;
  entfernen)
    confirm_word "ÜBUNG" "Die Übungsinstallation ($PROJECT) wird samt Daten gelöscht. Die echte Installation bleibt unberührt."
    compose down -v --remove-orphans
    rm -rf "${SECRETS_DIR:?}" "$ENV_UEBUNG"
    info "Übungsinstallation entfernt."
    ;;
esac
