#!/usr/bin/env bash
# Sicherheitsprüfung der Proxy-Grenze (0.6.3): Header, öffentliche und interne Schnittstellen, Grenzwerte, Größen.
# Nur gegen die eigene Installation oder die Testumgebung ausführen. Verändert keine Daten.
#   scripts/check-security.sh [http://127.0.0.1:8490]
set -uo pipefail

BASE="${1:-http://127.0.0.1:8490}"
FAILS=0
ok() { printf '  ok    %s\n' "$1"; }
bad() { printf '  FEHLER %s\n' "$1"; FAILS=$((FAILS + 1)); }

headers() { curl -s -o /dev/null -D - "$@" | tr -d '\r'; }
status() { curl -s -o /dev/null -w '%{http_code}' "$@"; }
has() { grep -qi "^$2" <<<"$1"; }

check_page_headers() {
  local path="$1" h
  h=$(headers "$BASE$path")
  for want in \
    "content-security-policy: .*frame-ancestors 'none'" \
    "content-security-policy: .*script-src 'self'" \
    "x-frame-options: DENY" \
    "x-content-type-options: nosniff" \
    "referrer-policy: same-origin" \
    "permissions-policy: camera=()" \
    "cross-origin-opener-policy: same-origin" \
    "cache-control: no-store"; do
    if has "$h" "$want"; then ok "$path: $want"; else bad "$path: fehlt $want"; fi
  done
  if grep -qiE '^server: .*[0-9]' <<<"$h"; then bad "$path: Server-Header verrät die Version"; else ok "$path: keine Serverversion"; fi
}

echo "Seiten-Header"
check_page_headers /portal/
check_page_headers /app/

echo "Öffentliche Schnittstelle"
h=$(headers -H 'Origin: https://fremd.example' "$BASE/api/public/v1/portal/info")
has "$h" "HTTP/1.1 200" && ok "Portal-Info erreichbar" || bad "Portal-Info nicht erreichbar"
has "$h" "set-cookie:" && bad "Portal setzt Cookies" || ok "keine Cookies"
has "$h" "access-control-allow-origin:" && bad "fremder Ursprung erlaubt (CORS)" || ok "kein CORS für fremde Ursprünge"
has "$h" "x-content-type-options: nosniff" && ok "nosniff auf API-Antworten" || bad "nosniff fehlt auf API-Antworten"

echo "Interne Schnittstelle ohne Anmeldung"
for p in /api/internal/v1/members /api/internal/v1/applications /api/internal/v1/change-requests \
  /api/internal/v1/admin/users /api/internal/v1/admin/portal; do
  s=$(status "$BASE$p")
  [ "$s" = 401 ] && ok "$p → 401" || bad "$p → $s (erwartet 401)"
done
s=$(status -X POST -H 'Content-Type: application/json' -H 'Origin: https://fremd.example' -d '{}' \
  "$BASE/api/internal/v1/members")
[ "$s" = 401 ] || [ "$s" = 403 ] && ok "POST ohne Anmeldung → $s" || bad "POST ohne Anmeldung → $s"

echo "Nicht vorhandene und versteckte Pfade"
for p in / /.env /.git/config /api/docs /api/openapi.json /openapi.json /docs /app/../etc/passwd \
  /portal/../api/internal/v1/members /server-status; do
  s=$(status --path-as-is "$BASE$p")
  case "$p:$s" in
    /:302) ok "$p → 302 (Weiterleitung zur Anwendung)" ;;
    /portal/../api/internal/v1/members:401) ok "$p → 401 (normalisiert, Anmeldung nötig)" ;;
    *:404 | *:400) ok "$p → $s" ;;
    *:200)
      # Die Oberfläche beantwortet unbekannte /app/-Pfade mit index.html (Single-Page-Anwendung) – keine Datei
      body=$(curl -s --path-as-is "$BASE$p" | head -c 300)
      if grep -q '<!doctype html>\|<!DOCTYPE html>' <<<"$body"; then ok "$p → 200 (Seite der Anwendung, keine Datei)"; else bad "$p → 200 mit Inhalt"; fi ;;
    *) bad "$p → $s" ;;
  esac
done

echo "Größengrenzen"
s=$(head -c 3000000 /dev/zero | curl -s -o /dev/null -w '%{http_code}' -X POST -H 'Content-Type: application/octet-stream' \
  --data-binary @- "$BASE/api/internal/v1/members")
[ "$s" = 413 ] && ok "interne Schnittstelle: 3 MB → 413" || bad "interne Schnittstelle: 3 MB → $s (erwartet 413)"
s=$(head -c 13000000 /dev/zero | curl -s -o /dev/null -w '%{http_code}' -X POST -F 'data={}' -F 'proof=@-;filename=a.pdf' \
  "$BASE/api/public/v1/portal/application")
[ "$s" = 413 ] && ok "Portal: 13 MB → 413" || bad "Portal: 13 MB → $s (erwartet 413)"

echo "Grenzwert der Portal-Schnittstelle (5 je Sekunde, Spitzen bis 20)"
codes=$(for _ in $(seq 1 40); do status "$BASE/api/public/v1/portal/info" & done; wait)
n429=$(grep -o 429 <<<"$codes" | wc -l)
[ "$n429" -gt 0 ] && ok "40 gleichzeitige Anfragen: $n429 × 429" || bad "40 gleichzeitige Anfragen ohne 429"
sleep 5

echo
if [ "$FAILS" -eq 0 ]; then echo "Sicherheitsprüfung: alle Prüfungen bestanden"; else echo "Sicherheitsprüfung: $FAILS Fehler"; fi
exit "$FAILS"
