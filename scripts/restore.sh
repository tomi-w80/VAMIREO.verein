#!/usr/bin/env bash
# Wiederherstellung einer verschlüsselten Sicherung (TA-B05, TA-B06).
#
#   scripts/restore.sh [--yes] <Sicherungsdatei>
#
# Ersetzt den gesamten Datenbestand (Datenbank und Dokumentablage) durch den Stand der Sicherung.
# Die Anwendung ist währenddessen nicht erreichbar. Vorher wird die Sicherung entschlüsselt und anhand
# der Prüfsummen geprüft; bei Abweichungen wird nichts verändert. Eine Sicherung einer neueren Version
# als der installierten wird abgelehnt. Nach dem Einspielen bringt die Migration ältere Stände auf den
# aktuellen Stand. Der Master-Key muss derselbe sein wie beim Erstellen der Sicherung.
# shellcheck source=scripts/lib.sh
. "$(dirname "$0")/lib.sh"
require_tools gpg sha256sum tar

export ASSUME_YES=0
if [ "${1:-}" = "--yes" ]; then export ASSUME_YES=1; shift; fi
FILE="${1:-}"
[ -n "$FILE" ] && [ -f "$FILE" ] || fail "Aufruf: scripts/restore.sh [--yes] <Sicherungsdatei>"
KEY="$SECRETS_DIR/backup_key"
[ -s "$KEY" ] || fail "Backup-Schlüssel $KEY fehlt."

umask 077
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
START=$(date +%s)

info "Entschlüssele und prüfe die Sicherung …"
gpg --batch --quiet --pinentry-mode loopback --passphrase-file "$KEY" -d "$FILE" | tar -C "$WORK" -xf - \
  || fail "Die Sicherung lässt sich nicht entschlüsseln (falscher Schlüssel oder beschädigte Datei)."
for f in manifest.txt db.dump documents.tar; do [ -f "$WORK/$f" ] || fail "Die Sicherung ist unvollständig ($f fehlt)."; done
get() { sed -n "s/^$1=//p" "$WORK/manifest.txt"; }
[ "$(get product)" = "VAMIREO.verein" ] || fail "Keine Sicherung von VAMIREO.verein."
[ "$(sha256sum "$WORK/db.dump" | cut -d' ' -f1)" = "$(get db_sha256)" ] || fail "Prüfsumme der Datenbank stimmt nicht."
[ "$(sha256sum "$WORK/documents.tar" | cut -d' ' -f1)" = "$(get documents_sha256)" ] \
  || fail "Prüfsumme der Dokumentablage stimmt nicht."
BACKUP_VERSION="$(get version)"
if [ "$(printf '%s\n%s\n' "$BACKUP_VERSION" "$VERSION" | sort -V | tail -1)" != "$VERSION" ]; then
  fail "Die Sicherung stammt von Version $BACKUP_VERSION, installiert ist $VERSION. Bitte zuerst aktualisieren."
fi
info "Sicherung vom $(get created_utc) (UTC), Version $BACKUP_VERSION, Migration $(get migration)."

confirm_word WIEDERHERSTELLEN \
  "ACHTUNG: Der aktuelle Datenbestand (Datenbank und Dokumente) wird vollständig durch die Sicherung ersetzt."

RUNNING="$(running_services)"
APP_SERVICES=()
for s in proxy backend worker scheduler; do
  if grep -qx "$s" <<< "$RUNNING"; then APP_SERVICES+=("$s"); fi
done
[ ${#APP_SERVICES[@]} -gt 0 ] && compose stop "${APP_SERVICES[@]}" >/dev/null
grep -qx db <<< "$RUNNING" || compose up -d --wait db >/dev/null

info "Spiele die Datenbank ein …"
db_psql -d postgres -q <<'SQL'
DROP DATABASE IF EXISTS verein WITH (FORCE);
CREATE DATABASE verein OWNER verein_owner;
REVOKE ALL ON DATABASE verein FROM PUBLIC;
GRANT CONNECT ON DATABASE verein TO verein_app;
SQL
compose exec -T db pg_restore -U verein_owner -d verein --exit-on-error < "$WORK/db.dump"
db_psql -d verein -q -c 'REVOKE CREATE ON SCHEMA public FROM PUBLIC'

info "Spiele die Dokumentablage ein …"
compose run --rm --no-deps -T --entrypoint sh backend \
  -c 'find /data/documents -mindepth 1 -delete && tar -C /data/documents -xf -' < "$WORK/documents.tar"

info "Starte die Anwendung (die Migration läuft automatisch) …"
if [ ${#APP_SERVICES[@]} -gt 0 ]; then
  wait_healthy 600 "${APP_SERVICES[@]}"
else
  compose run --rm migrate >/dev/null
fi
info "Wiederherstellung abgeschlossen (Dauer $(( $(date +%s) - START )) s)."
