#!/usr/bin/env bash
# Verschlüsselte Datensicherung von VAMIREO.verein (TA-B05, TA-B06, V-X-02).
#
#   scripts/backup.sh [Zielverzeichnis]
#
# Inhalt: Datenbank (pg_dump, Custom-Format), Dokumentablage und eine Beschreibung mit Version,
# Migrationsstand und Prüfsummen. Das Archiv wird mit GnuPG symmetrisch verschlüsselt (AES-256,
# integritätsgeschützt) mit dem Schlüssel aus secrets/backup_key. Unverschlüsselte Zwischenstände
# liegen nur in einem temporären Verzeichnis mit Rechten 0700 und werden danach gelöscht.
#
# Nicht enthalten: das Secrets-Verzeichnis (Master-Key, Passwörter, Backup-Schlüssel). Es muss getrennt
# und sicher aufbewahrt werden – ohne Master-Key sind verschlüsselte Einstellungen nach einer
# Wiederherstellung nicht lesbar, ohne Backup-Schlüssel ist die Sicherung selbst nicht lesbar.
# shellcheck source=scripts/lib.sh
. "$(dirname "$0")/lib.sh"
require_tools gpg sha256sum tar

TARGET="${1:-$BACKUP_DIR}"
KEY="$SECRETS_DIR/backup_key"
[ -s "$KEY" ] || fail "Backup-Schlüssel $KEY fehlt. Bitte scripts/generate-secrets.sh ausführen."
is_running db || fail "Die Datenbank läuft nicht. Bitte den Stack starten (docker compose up -d)."

umask 077
mkdir -p "$TARGET"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
START=$(date +%s)

info "Sichere Datenbank …"
compose exec -T db pg_dump -U verein_owner -d verein -Fc > "$WORK/db.dump"
REVISION="$(db_psql -d verein -tAc 'SELECT version_num FROM alembic_version')"

info "Sichere Dokumentablage …"
if is_running backend; then
  compose exec -T backend tar -C /data/documents -cf - . > "$WORK/documents.tar"
else
  compose run --rm --no-deps -T --entrypoint tar backend -C /data/documents -cf - . > "$WORK/documents.tar"
fi

cat > "$WORK/manifest.txt" <<MANIFEST
product=VAMIREO.verein
version=$VERSION
migration=$REVISION
created_utc=$STAMP
db_sha256=$(sha256sum "$WORK/db.dump" | cut -d' ' -f1)
documents_sha256=$(sha256sum "$WORK/documents.tar" | cut -d' ' -f1)
MANIFEST

OUT="$TARGET/verein-$STAMP-v$VERSION.tar.gpg"
tar -C "$WORK" -cf - manifest.txt db.dump documents.tar \
  | gpg --batch --yes --quiet --pinentry-mode loopback --passphrase-file "$KEY" \
      --symmetric --cipher-algo AES256 --compress-algo none -o "$OUT"
chmod 600 "$OUT"
info "Sicherung erstellt: $OUT ($(du -h "$OUT" | cut -f1), Dauer $(( $(date +%s) - START )) s)"
info "Bitte die Sicherung regelmäßig an einen getrennten Ort kopieren und die Wiederherstellung üben."
