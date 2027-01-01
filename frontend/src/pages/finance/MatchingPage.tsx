import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../../api/client";
import { formatEuro } from "../../api/contributions";
import {
  CONFIDENCE_BADGE,
  SUGGESTION_FILTERS,
  suggestionNumbers,
  type PaymentSuggestions,
  type Suggestion,
  type SuggestionFilter,
  type TransferSuggestion,
} from "../../api/finance";
import { useAction } from "../../api/hooks";
import { useAuth } from "../../auth/AuthContext";
import { formatDate } from "../../components/format";
import { Alert, ErrorAlert, Loading, SelectField, useConfirm } from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

const INVALIDATE = [
  ["payment-suggestions"],
  ["transfer-suggestions"],
  ["receivables"],
  ["receivable"],
  ["open-incoming"],
  ["finance-accounts"],
  ["finance-transactions"],
];

/**
 * Finanzen → Zuordnung (0.4.3, V-F-07): Vorschläge, welche offene Rechnung zu einem Zahlungseingang gehört, und
 * mögliche Umbuchungen zwischen Vereinskonten. Nichts wird automatisch übernommen (F-7).
 */
export function MatchingPage() {
  const { can } = useAuth();
  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Zuordnung</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Vorschläge aus Rechnungsnummer, Mitglieds- oder Debitorennummer, IBAN des Zahlers und
            Mandatsreferenz. Der Betrag allein ergibt nie einen Vorschlag. Übernommen wird nur, was Sie
            bestätigen; bei mehrdeutigen Treffern gibt es keinen „sicheren“ Vorschlag.
          </p>
        </div>
      </div>
      {can("receivables.manage") && <PaymentSection />}
      {can("finance.read") && <TransferSection editable={can("finance.transfers.manage")} />}
    </>
  );
}

function PaymentSection() {
  const [filter, setFilter] = useState<SuggestionFilter>("with");
  const [selected, setSelected] = useState<Record<string, string>>({});
  const { confirm, element } = useConfirm();
  const list = useQuery({
    queryKey: ["payment-suggestions", filter],
    queryFn: () => api.get<PaymentSuggestions[]>(`/finance/suggestions?only=${filter}`),
  });
  const accept = useAction(
    (keys: string[]) => api.post<{ allocations: number }>("/finance/suggestions/accept", { keys }),
    INVALIDATE,
  );
  const [done, setDone] = useState<number | null>(null);
  const keys = Object.values(selected);

  async function take(k: string[]) {
    setDone(null);
    const r = await accept.mutateAsync(k).catch(() => null);
    if (r) {
      setDone(r.allocations);
      setSelected({});
    }
  }
  async function takeSelected() {
    const ok = await confirm(
      `${keys.length} ausgewählte Vorschläge übernehmen? Die Zahlungen werden den genannten Rechnungen zugeordnet.`,
    );
    if (ok) await take(keys);
  }
  const toggle = (txId: string, key: string) =>
    setSelected((s) => {
      const next = { ...s };
      if (next[txId] === key) delete next[txId];
      else next[txId] = key;
      return next;
    });

  return (
    <section className="card" aria-labelledby="payments-head">
      <div className="row space-between">
        <h2 id="payments-head">Zahlungseingänge zuordnen</h2>
        <div className="row">
          <SelectField
            label="Anzeigen"
            value={filter}
            onChange={(v) => {
              setFilter(v as SuggestionFilter);
              setSelected({});
            }}
            options={SUGGESTION_FILTERS.map((f) => ({ value: f.key, label: f.label }))}
          />
          <button
            className="btn primary"
            type="button"
            disabled={keys.length === 0 || accept.isPending}
            onClick={takeSelected}
          >
            Ausgewählte übernehmen ({keys.length})
          </button>
        </div>
      </div>
      <ErrorAlert error={list.error ?? accept.error} />
      {done !== null && (
        <Alert kind="ok">{done === 1 ? "1 Zuordnung erfasst." : `${done} Zuordnungen erfasst.`}</Alert>
      )}
      {list.isLoading ? (
        <Loading />
      ) : (
        <div className="table-wrap" role="region" aria-label="Zahlungseingänge mit Vorschlägen" tabIndex={0}>
          <table>
            <thead>
              <tr>
                <th>Datum</th>
                <th>Zahlungseingang</th>
                <th className="num">Frei</th>
                <th>Vorschlag</th>
              </tr>
            </thead>
            <tbody>
              {(list.data ?? []).map((p) => (
                <tr key={p.transaction_id}>
                  <td>{formatDate(p.booking_date)}</td>
                  <td>
                    <div>{p.purpose || "–"}</div>
                    <div className="small muted">
                      {[p.counterparty_name, p.counterparty_iban_masked, p.account_name]
                        .filter(Boolean)
                        .join(" · ")}
                    </div>
                  </td>
                  <td className="num">
                    {formatEuro(p.unallocated)}
                    {p.unallocated !== p.amount && (
                      <div className="small muted">von {formatEuro(p.amount)}</div>
                    )}
                  </td>
                  <td>
                    {p.suggestions.length === 0 ? (
                      <span className="muted">kein Vorschlag – unter Offene Posten von Hand zuordnen</span>
                    ) : (
                      p.suggestions.map((s, i) => (
                        <SuggestionView
                          key={s.key}
                          s={s}
                          first={i === 0}
                          checked={selected[p.transaction_id] === s.key}
                          onToggle={() => toggle(p.transaction_id, s.key)}
                          onTake={() => take([s.key])}
                          busy={accept.isPending}
                        />
                      ))
                    )}
                  </td>
                </tr>
              ))}
              {list.data?.length === 0 && (
                <tr>
                  <td colSpan={4} className="muted">
                    Keine Zahlungseingänge für diese Auswahl.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
      {element}
    </section>
  );
}

function SuggestionView({
  s,
  first,
  checked,
  onToggle,
  onTake,
  busy,
}: {
  s: Suggestion;
  first: boolean;
  checked: boolean;
  onToggle: () => void;
  onTake: () => void;
  busy: boolean;
}) {
  const names = [...new Set(s.allocations.map((a) => a.recipient_name))].join(", ");
  const label = `Vorschlag ${suggestionNumbers(s)} auswählen`;
  return (
    <div className="suggestion" data-first={first || undefined}>
      <label className="check">
        <input type="checkbox" checked={checked} onChange={onToggle} aria-label={label} />
        <span>
          <strong>{suggestionNumbers(s)}</strong> · {names} · {formatEuro(s.total)}{" "}
          <span className={CONFIDENCE_BADGE[s.confidence]}>{s.confidence_label}</span>
          {s.ambiguous && <span className="badge warn">mehrdeutig</span>}
        </span>
      </label>
      <div className="small muted">{s.reasons.join(" · ")}</div>
      <button className="btn small" type="button" disabled={busy} onClick={onTake}>
        Übernehmen
      </button>
    </div>
  );
}

function TransferSection({ editable }: { editable: boolean }) {
  const list = useQuery({
    queryKey: ["transfer-suggestions"],
    queryFn: () => api.get<TransferSuggestion[]>("/finance/transfer-suggestions"),
  });
  const link = useAction(
    (s: TransferSuggestion) =>
      api.post("/finance/transfers", { out_transaction_id: s.out_tx.id, in_transaction_id: s.in_tx.id }),
    INVALIDATE,
  );
  return (
    <section className="card" aria-labelledby="transfers-head">
      <h2 id="transfers-head">Mögliche Umbuchungen zwischen Vereinskonten</h2>
      <p className="muted">
        Gleicher Betrag auf zwei Vereinskonten, höchstens fünf Tage auseinander. Verknüpfte Umbuchungen zählen
        nicht als Einnahme oder Ausgabe und lassen sich keiner Rechnung zuordnen. Einzelne Umsätze verknüpfen
        Sie auch in der Umsatzliste eines Kontos.
      </p>
      <ErrorAlert error={list.error ?? link.error} />
      {list.isLoading ? (
        <Loading />
      ) : (
        <div className="table-wrap" role="region" aria-label="Mögliche Umbuchungen" tabIndex={0}>
          <table>
            <thead>
              <tr>
                <th>Ausgang</th>
                <th>Eingang</th>
                <th className="num">Betrag</th>
                <th>Hinweis</th>
                {editable && <th>Aktionen</th>}
              </tr>
            </thead>
            <tbody>
              {(list.data ?? []).map((s) => (
                <tr key={`${s.out_tx.id}-${s.in_tx.id}`}>
                  <td>
                    {formatDate(s.out_tx.booking_date)} · {s.out_tx.account_name}
                    <div className="small muted">{s.out_tx.purpose}</div>
                  </td>
                  <td>
                    {formatDate(s.in_tx.booking_date)} · {s.in_tx.account_name}
                    <div className="small muted">{s.in_tx.purpose}</div>
                  </td>
                  <td className="num">{formatEuro(s.in_tx.amount)}</td>
                  <td>
                    <span className={CONFIDENCE_BADGE[s.confidence]}>{s.confidence_label}</span>
                    <div className="small muted">{s.reason}</div>
                  </td>
                  {editable && (
                    <td>
                      <button
                        className="btn small"
                        type="button"
                        disabled={link.isPending}
                        onClick={() => link.mutate(s)}
                      >
                        Verknüpfen
                      </button>
                    </td>
                  )}
                </tr>
              ))}
              {list.data?.length === 0 && (
                <tr>
                  <td colSpan={editable ? 5 : 4} className="muted">
                    Keine möglichen Umbuchungen.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
