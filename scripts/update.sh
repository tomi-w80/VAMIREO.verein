#!/usr/bin/env bash
# Update auf die bereitgestellte Version (TA-B05). Ausführlich: docs/INSTALLATION.md.
#
#   scripts/update.sh [--no-backup]
#
# Vorher die neue Version bereitstellen: git fetch --tags origin && git checkout vX.Y.Z (siehe docs/INSTALLATION.md).
# Ablauf: verschlüsselte Sicherung (Pflicht, außer --no-backup), Images bauen, Stack neu starten.
# Der Dienst „migrate“ führt die Datenbankmigrationen vor dem Start des Backends aus; Migrationen sind
# vorwärtsgerichtet und verlustfrei. Rückweg bei Problemen: vorherige Version bereitstellen und
# scripts/restore.sh mit der eben erstellten Sicherung.
# shellcheck source=scripts/lib.sh
. "$(dirname "$0")/lib.sh"
require_tools docker

# Neue Secrets einer Version ergänzen (z. B. backup_key ab 0.2.0); vorhandene bleiben unverändert.
scripts/generate-secrets.sh "$SECRETS_DIR"

if [ "${1:-}" != "--no-backup" ]; then
  if is_running db; then
    scripts/backup.sh
  else
    fail "Die Datenbank läuft nicht – vor dem Update ist eine Sicherung nötig. Stack starten oder --no-backup."
  fi
fi
info "Baue die Images (Version $VERSION) …"
compose build --pull
compose up -d --remove-orphans --wait --wait-timeout 900 >/dev/null
info "Update abgeschlossen: VAMIREO.verein $VERSION läuft."
info "Neuerungen: Software-Info in der Anwendung bzw. CHANGELOG.md."
