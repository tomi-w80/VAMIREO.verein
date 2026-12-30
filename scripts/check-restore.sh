#!/usr/bin/env bash
# Abnahmetest AT-14 (V-X-02): Wiederherstellung nach Kontoauszug-Import und Beitragslauf.
#
# Voraussetzung: Der Stack läuft und enthält einen übernommenen Kontoauszug-Import, festgeschriebene Rechnungen und
# einen Lastschriftstapel (in der CI aus den Browser-Tests; nur fiktive Daten).
#
# Ablauf:
#   1. Prüfsummen über Kontakte, Rechnungen mit Positionen, Nummernkreise, Umsätze, Importe (Originaldateien),
#      Zuordnungen, Buchungen, Lastschriften, Belege, Audit-Protokoll und die Dokumentablage festhalten.
#   2. Sicherung erstellen (scripts/backup.sh).
#   3. Datenverlust nachstellen: Rechnungen, Umsätze, Importe, Lastschriften leeren, eine Belegdatei löschen.
#   4. Wiederherstellen (scripts/restore.sh --yes).
#   5. Alle Prüfsummen stimmen wieder; keine doppelte Rechnungsnummer, keine Rechnung doppelt in Lastschriften,
#      kein Umsatz doppelt; Nummernkreise stehen unverändert; die Anwendung ist bereit.
#
# Aufruf (aus dem Projektverzeichnis): VEREIN_COMPOSE_FILES="-f compose.yaml -f compose.test.yaml" scripts/check-restore.sh
# ACHTUNG: Schritt 3 löscht Daten. Nur in einer Test- oder Übungsinstallation ausführen, nie beim Verein.
set -euo pipefail

cd "$(dirname "$0")/.."
read -r -a FILES <<<"${VEREIN_COMPOSE_FILES:--f compose.yaml}"
C=(docker compose "${FILES[@]}")
URL="${VEREIN_CHECK_URL:-http://127.0.0.1:${VEREIN_HTTP_PORT:-8490}}/api/health/ready"
fail() { echo "FEHLER: $*" >&2; exit 1; }
ok() { echo "ok  – $*"; }
q() { "${C[@]}" exec -T db psql -U verein_owner -d verein -v ON_ERROR_STOP=1 -tAc "$1"; }

[ "${VEREIN_RESTORE_CHECK_CONFIRM:-}" = "ja" ] || fail "Nur in Test- oder Übungsinstallationen: VEREIN_RESTORE_CHECK_CONFIRM=ja setzen."

# 1. Voraussetzungen
imports=$(q "SELECT count(*) FROM statement_imports WHERE status = 'applied'")
invoices=$(q "SELECT count(*) FROM invoices WHERE number IS NOT NULL")
# Nur Testumgebung (CI): Die Browser-Tests legen keinen Lastschriftstapel an. VEREIN_RESTORE_CHECK_SEED=ja legt dann
# einen fiktiven, als "Testfall AT-14" gekennzeichneten Stapel mit einer Position an, damit die Prüfung auf doppelte
# Lastschriften einen Bestand hat. Beim Verein nie setzen.
if [ "${VEREIN_RESTORE_CHECK_SEED:-}" = "ja" ] && [ "$(q "SELECT count(*) FROM direct_debit_batches")" -eq 0 ]; then
  q "WITH acc AS (SELECT id FROM finance_accounts WHERE kind = 'bank' ORDER BY created_at LIMIT 1),
     man AS (SELECT id, contact_id FROM sepa_mandates WHERE revoked_on IS NULL ORDER BY created_at LIMIT 1),
     inv AS (SELECT id, number FROM invoices WHERE number IS NOT NULL ORDER BY number LIMIT 1),
     b AS (INSERT INTO direct_debit_batches (id, creditor_account_id, collection_date, status, note, created_at, updated_at, version)
           SELECT gen_random_uuid(), acc.id, CURRENT_DATE + 7, 'prepared', 'Testfall AT-14 (fiktiv, nur Test)', now(), now(), 1
           FROM acc RETURNING id)
INSERT INTO direct_debit_items (id, batch_id, invoice_id, mandate_id, amount, end_to_end_id, remittance, debtor_name,
                                iban_masked, status, created_at)
SELECT gen_random_uuid(), b.id, inv.id, man.id, 1.00, 'AT14-TESTFALL-1', 'Testfall AT-14 ' || inv.number,
       'Testfall AT-14', 'DE** **** **** **** **00 00', 'pending', now()
FROM b, man, inv;" >/dev/null
  ok "fiktiver Lastschriftstapel „Testfall AT-14“ angelegt (nur Testumgebung)"
fi
batches=$(q "SELECT count(*) FROM direct_debit_batches")
[ "$imports" -gt 0 ] || fail "kein übernommener Kontoauszug-Import im Bestand"
[ "$invoices" -gt 0 ] || fail "keine festgeschriebene Rechnung im Bestand"
[ "$batches" -gt 0 ] || fail "kein Lastschriftstapel im Bestand"
ok "Bestand: $imports Kontoauszug-Importe, $invoices festgeschriebene Rechnungen, $batches Lastschriftstapel"

TABLES=(contacts member_contributions invoices invoice_lines invoice_cancellations number_counters rendered_documents
  einvoice_documents finance_accounts account_transactions statement_imports statement_import_rows payment_allocations
  receivable_settlements account_transfers bookings booking_splits sepa_mandates direct_debit_batches
  direct_debit_items documents document_links)
fingerprint() {
  local sql="" t
  for t in "${TABLES[@]}"; do
    sql+="SELECT '$t', count(*), md5(coalesce(string_agg(x::text, '|' ORDER BY x::text), '')) FROM $t x UNION ALL "
  done
  q "${sql% UNION ALL }"
}
files() { "${C[@]}" exec -T backend sh -c 'cd /data/documents && find . -type f -exec sha256sum {} + | sort'; }

before=$(fingerprint)
files_before=$(files)
audit_last=$(q "SELECT hash FROM audit_log ORDER BY id DESC LIMIT 1")
audit_count=$(q "SELECT count(*) FROM audit_log")
[ -n "$files_before" ] || fail "keine Dateien in der Dokumentablage"

# 2. Sicherung
scripts/backup.sh
F=$(ls -t backups/*.tar.gpg | head -1)
ok "Sicherung erstellt: $F"

# 3. Datenverlust nachstellen
q "TRUNCATE direct_debit_items, direct_debit_batches, payment_allocations, statement_import_rows, invoice_lines,
   account_transactions, statement_imports, invoices CASCADE" >/dev/null
first=$(echo "$files_before" | head -1 | awk '{print $2}')
"${C[@]}" exec -T backend sh -c "rm -f '/data/documents/$first'"
[ "$(fingerprint)" != "$before" ] || fail "Datenverlust wurde nicht nachgestellt"
ok "Datenverlust nachgestellt (Rechnungen, Umsätze, Importe, Lastschriften, eine Belegdatei)"

# 4. Wiederherstellung
scripts/restore.sh --yes "$F"

# 5. Prüfungen
after=$(fingerprint)
if [ "$after" != "$before" ]; then
  diff <(echo "$before") <(echo "$after") || true
  fail "Prüfsummen nach der Wiederherstellung abweichend"
fi
ok "Summen, Originale (Importdateien), Verknüpfungen und Status identisch (${#TABLES[@]} Tabellen)"
# Das Audit-Protokoll kann zwischen Prüfsumme und Sicherung durch Hintergrundaufgaben wachsen: geprüft wird, dass
# der zuletzt gesehene Eintrag und alle früheren wieder da sind.
[ "$(q "SELECT count(*) FROM audit_log WHERE hash = '$audit_last'")" = 1 ] || fail "Audit-Protokoll unvollständig"
[ "$(q "SELECT count(*) FROM audit_log")" -ge "$audit_count" ] || fail "Audit-Protokoll unvollständig"
ok "Audit-Protokoll vollständig"
[ "$(files)" = "$files_before" ] || fail "Dokumentablage nach der Wiederherstellung abweichend"
ok "Dokumentablage identisch"
dup_numbers=$(q "SELECT count(*) - count(DISTINCT number) FROM invoices WHERE number IS NOT NULL")
dup_debits=$(q "SELECT count(*) FROM (SELECT invoice_id FROM direct_debit_items GROUP BY invoice_id, batch_id HAVING count(*) > 1) d")
dup_tx=$(q "SELECT count(*) - count(DISTINCT fingerprint) FROM account_transactions WHERE fingerprint IS NOT NULL")
[ "$dup_numbers" = 0 ] || fail "doppelte Rechnungsnummern: $dup_numbers"
[ "$dup_debits" = 0 ] || fail "Rechnungen doppelt im selben Lastschriftstapel: $dup_debits"
[ "$dup_tx" = 0 ] || fail "doppelte Umsätze: $dup_tx"
ok "keine doppelte Rechnung, Lastschrift oder Umsatz"
for i in $(seq 1 30); do
  curl -fsS "$URL" >/dev/null 2>&1 && { ok "Anwendung nach der Wiederherstellung bereit"; exit 0; }
  sleep 2
done
fail "Anwendung nach der Wiederherstellung nicht bereit"
