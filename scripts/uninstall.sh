#!/usr/bin/env bash
# Deinstallation von VAMIREO.verein (TA-B05).
#
#   scripts/uninstall.sh                Container und Netze entfernen; Daten (Volumes) bleiben erhalten
#   scripts/uninstall.sh --purge-data   zusätzlich alle Volumes löschen (Datenbank, Dokumente) – endgültig
#
# Secrets und Sicherungen werden nie automatisch gelöscht; das Skript nennt ihre Ablageorte.
# Vor --purge-data ist eine aktuelle Sicherung Pflicht; die Löschung von Altbeständen bedarf der
# Freigabe des Vereins (Löschkonzept, docs/DATENSCHUTZ.md).
# shellcheck source=scripts/lib.sh
. "$(dirname "$0")/lib.sh"
require_tools docker

if [ "${1:-}" = "--purge-data" ]; then
  if [ "${2:-}" = "--yes" ]; then export ASSUME_YES=1; fi
  confirm_word "ENDGUELTIG-LOESCHEN" \
    "ACHTUNG: Datenbank und Dokumentablage dieser Installation werden unwiderruflich gelöscht."
  compose down --volumes --remove-orphans
  info "Container, Netze und Volumes entfernt."
else
  compose down --remove-orphans
  info "Container und Netze entfernt. Die Daten (Volumes) bleiben erhalten; Neustart mit docker compose up -d."
fi
info "Nicht gelöscht: Secrets in $SECRETS_DIR, Sicherungen in $BACKUP_DIR, Images (docker image rm …)."
