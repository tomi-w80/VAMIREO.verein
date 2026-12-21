#!/usr/bin/env bash
# Parallelbetriebstest (TA-G04): VAMIREO.verein neben einem anderen Compose-Projekt.
#
# Prüft:
#   1. Alle Netze und Volumes von VAMIREO.verein tragen den Projektnamen; keine festen Containernamen.
#   2. Ein Fremdprojekt mit gleichen Dienstnamen (db, redis) startet ohne Konflikt daneben.
#   3. Neustart aller Verein-Container beeinträchtigt das Fremdprojekt nicht
#      (Container laufen ununterbrochen weiter, Daten bleiben erreichbar).
#   4. VAMIREO.verein ist nach dem Neustart wieder bereit.
#
# Aufruf (aus dem Projektverzeichnis, Stack läuft bereits):
#   scripts/check-parallel.sh [--env-file .env] [-f compose.yaml ...]
# Das Fremdprojekt wird am Ende samt Volume entfernt. Am Verein-Stack werden keine Daten verändert.
set -euo pipefail

cd "$(dirname "$0")/.."
ARGS=("$@")
[ ${#ARGS[@]} -eq 0 ] && ARGS=(-f compose.yaml)
C=(docker compose "${ARGS[@]}")
F=(docker compose -f scripts/parallel/fremdprojekt.compose.yaml)
PROJECT=$("${C[@]}" config --format json | python3 -c 'import json,sys; print(json.load(sys.stdin)["name"])')
URL="${VEREIN_CHECK_URL:-http://127.0.0.1:${VEREIN_HTTP_PORT:-8490}}/api/health/ready"
fail() { echo "FEHLER: $*" >&2; exit 1; }
ok() { echo "ok  – $*"; }

# 1. Namensräume
CFG=$(mktemp)
trap 'rm -f "$CFG"' EXIT
"${C[@]}" config --format json > "$CFG"
python3 - "$PROJECT" "$CFG" <<'PY' || fail "Namensprüfung"
import json, sys
project, cfg = sys.argv[1], json.load(open(sys.argv[2]))
bad = [f"Netz {n['name']}" for n in cfg.get("networks", {}).values() if not n["name"].startswith(project + "_")]
bad += [f"Volume {v['name']}" for v in cfg.get("volumes", {}).values() if not v["name"].startswith(project + "_")]
bad += [f"Container {s}" for s, d in cfg["services"].items() if d.get("container_name")]
if bad:
    print("Nicht projektspezifisch:", ", ".join(bad)); sys.exit(1)
PY
ok "Netze und Volumes projektspezifisch (${PROJECT}_*), keine festen Containernamen"

curl -fsS "$URL" >/dev/null || fail "VAMIREO.verein ist nicht bereit ($URL)"

# 2. Fremdprojekt starten
trap 'rm -f "$CFG"; "${F[@]}" down -v >/dev/null 2>&1 || true' EXIT
"${F[@]}" up -d --wait >/dev/null
"${F[@]}" exec -T redis redis-cli set marker parallelbetrieb >/dev/null
"${F[@]}" exec -T db psql -U postgres -qc "CREATE TABLE IF NOT EXISTS marker(v text); INSERT INTO marker VALUES ('parallelbetrieb');"
before=$(docker inspect -f '{{.Name}} {{.State.StartedAt}}' $("${F[@]}" ps -q) | sort)
ok "Fremdprojekt mit gleichen Dienstnamen gestartet"

# 3. Verein neu starten
"${C[@]}" restart >/dev/null 2>&1
for _ in $(seq 1 60); do curl -fsS "$URL" >/dev/null 2>&1 && break; sleep 2; done
curl -fsS "$URL" >/dev/null || fail "VAMIREO.verein nach Neustart nicht bereit"
ok "VAMIREO.verein nach Neustart wieder bereit"

after=$(docker inspect -f '{{.Name}} {{.State.StartedAt}}' $("${F[@]}" ps -q) | sort)
[ "$before" = "$after" ] || fail "Fremdprojekt-Container wurden neu gestartet"
[ "$("${F[@]}" exec -T redis redis-cli get marker | tr -d '\r')" = parallelbetrieb ] || fail "Fremd-Redis-Daten fehlen"
[ "$("${F[@]}" exec -T db psql -U postgres -tAc 'SELECT v FROM marker' | tr -d '\r')" = parallelbetrieb ] || fail "Fremd-DB-Daten fehlen"
ok "Fremdprojekt unbeeinträchtigt (Container nicht neu gestartet, Daten erreichbar)"

echo "Parallelbetriebstest bestanden."
