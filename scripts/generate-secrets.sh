#!/usr/bin/env bash
# Erzeugt die Docker-Secrets für VAMIREO.verein (einmalig vor dem ersten Start).
# Vorhandene Dateien werden nie überschrieben – insbesondere der Master-Key nicht, da sonst
# verschlüsselte Einstellungen (LDAP-Bind-Passwort, MFA-Geheimnisse) unlesbar würden.
set -euo pipefail
DIR="${1:-${VEREIN_SECRETS_DIR:-$(cd "$(dirname "$0")/.." && pwd)/secrets}}"
umask 077
mkdir -p "$DIR"
gen() {  # datei länge
  if [ -s "$DIR/$1" ]; then echo "vorhanden: $1 (unverändert)"; return; fi
  head -c "$2" /dev/urandom | base64 | tr -d '\n' > "$DIR/$1"
  echo "erzeugt:   $1"
}
gen master_key 32
gen db_owner_password 24
gen db_app_password 24
gen redis_password 24
# Schlüssel der verschlüsselten Datensicherung (scripts/backup.sh); nur auf dem Host, nicht im Container.
gen backup_key 48
# Keytab der Windows-Anmeldung (Kerberos): wird von der IT erzeugt und hier abgelegt; leer = nicht eingerichtet.
if [ ! -e "$DIR/kerberos.keytab" ]; then : > "$DIR/kerberos.keytab"; echo "erzeugt:   kerberos.keytab (leer)"; fi
# Schutz über das Verzeichnis (0700): Auf dem Host kann nur der Eigentümer hineinsehen.
# Die Dateien selbst sind 0644, damit die Container-Benutzer (Backend uid 10001, PostgreSQL uid 70)
# sie über die Docker-Secret-Einbindung lesen können.
chmod 700 "$DIR"
chmod 644 "$DIR"/master_key "$DIR"/db_owner_password "$DIR"/db_app_password "$DIR"/redis_password \
  "$DIR"/kerberos.keytab
echo
echo "Secrets liegen in $DIR (Verzeichnis nur für den Eigentümer zugänglich)."
chmod 600 "$DIR"/backup_key
echo "Bitte Master-Key und Backup-Schlüssel zusätzlich sicher und getrennt von den Sicherungen aufbewahren."
