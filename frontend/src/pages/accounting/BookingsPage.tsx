import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import {
  BOOKING_STATUS,
  centsToApi,
  remainingCents,
  selectable,
  splitsForApi,
  toCents,
  type BookingDetail,
  type BookingList,
  type BookingRow,
  type BookingStatus,
  type Classification,
  type FinalizeResult,
  type Split,
  type SplitDraft,
} from "../../api/accounting";
import type { BudgetImpact } from "../../api/budgets";
import { api } from "../../api/client";
import { formatEuro } from "../../api/contributions";
import type { FinanceAccount } from "../../api/finance";
import { useAction } from "../../api/hooks";
import { RECEIPT_STATUS, type ReceiptStatus } from "../../api/receipts";
import { useAuth } from "../../auth/AuthContext";
import { formatDate } from "../../components/format";
import { BookingReceipts } from "./BookingReceipts";
import {
  Alert,
  Dialog,
  ErrorAlert,
  Field,
  Loading,
  SelectField,
  TextArea,
  fieldError,
} from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

const STATUS_FILTERS: { value: "" | BookingStatus; label: string }[] = [
  { value: "", label: "alle" },
  { value: "open", label: "offen" },
  { value: "partial", label: "teilweise zugeordnet" },
  { value: "complete", label: "vollständig zugeordnet" },
  { value: "finalized", label: "festgeschrieben" },
  { value: "neutral", label: "neutral (Umbuchung, Storno)" },
];

/**
 * Finanzen → Buchungen (0.5.0, V-K-01, V-K-03): Umsätze und Kassenbuchungen in Teilpositionen aufteilen und
 * klassifizieren. Der Umsatz selbst bleibt unverändert; Auswertungen zählen nur die Teilpositions-Beträge.
 * Ab 0.5.1: Vorbelegung aus Rechnungen nachholen, vollständig zugeordnete Buchungen festschreiben (Belegnummer),
 * festgeschriebene Buchungen mit Grund korrigieren (V-K-04).
 */
export function BookingsPage() {
  const { can } = useAuth();
  const [sp] = useSearchParams();
  // Sprung aus der Übersicht (0.7.2): Status- und Belegfilter aus der Adresse übernehmen
  const [status, setStatus] = useState<"" | BookingStatus>(() => {
    const s = sp.get("status");
    if (s && s in BOOKING_STATUS) return s as BookingStatus;
    return sp.has("receipt") ? "" : "open";
  });
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [account, setAccount] = useState("");
  const [direction, setDirection] = useState("");
  const [q, setQ] = useState("");
  const [receipt, setReceipt] = useState<"" | ReceiptStatus>(() => {
    const r = sp.get("receipt");
    return r && r in RECEIPT_STATUS ? (r as ReceiptStatus) : "";
  });
  const [open, setOpen] = useState<string | null>(null);
  const params = new URLSearchParams();
  if (status) params.set("status", status);
  if (from) params.set("date_from", from);
  if (to) params.set("date_to", to);
  if (account) params.set("account_id", account);
  if (direction) params.set("direction", direction);
  if (q.trim()) params.set("q", q.trim());
  if (receipt) params.set("receipt", receipt);
  const list = useQuery({
    queryKey: ["bookings", params.toString()],
    queryFn: () => api.get<BookingList>(`/accounting/bookings?${params.toString()}`),
  });
  const accounts = useQuery({
    queryKey: ["finance-accounts"],
    queryFn: () => api.get<FinanceAccount[]>("/finance/accounts"),
    enabled: can("finance.read"),
  });
  const counts = list.data?.counts ?? {};
  const canFinalize = can("accounting.finalize");
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [result, setResult] = useState<FinalizeResult | null>(null);
  const [prefilled, setPrefilled] = useState<number | null>(null);
  const finalizable = (list.data?.items ?? []).filter((r) => r.status === "complete");
  const chosen = finalizable.filter((r) => selected.has(r.transaction_id));
  const finalize = useAction(
    (ids: string[]) => api.post<FinalizeResult>("/accounting/bookings/finalize", { transaction_ids: ids }),
    [["bookings"], ["booking"]],
  );
  const prefill = useAction(
    () => api.post<{ changed: number }>("/accounting/bookings/prefill", {}),
    [["bookings"], ["booking"]],
  );
  function toggle(id: string) {
    setSelected((s) => {
      const n = new Set(s);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });
  }
  async function finalizeChosen() {
    const r = await finalize.mutateAsync(chosen.map((c) => c.transaction_id)).catch(() => null);
    if (r) {
      setResult(r);
      setSelected(new Set());
    }
  }
  const byId = new Map((list.data?.items ?? []).map((r) => [r.transaction_id, r]));

  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Buchungen</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Ordnen Sie jeden Umsatz und jede Kassenbuchung einer oder mehreren Teilpositionen zu. Erst wenn
            die Teilbeträge den Umsatz auf den Cent genau ergeben, ist die Buchung vollständig zugeordnet.
            Umbuchungen zwischen Vereinskonten und stornierte Buchungen sind neutral. Vollständig zugeordnete
            Buchungen werden festgeschrieben und erhalten eine Belegnummer.
          </p>
        </div>
        {can("accounting.write") && (
          <button
            className="btn"
            type="button"
            disabled={prefill.isPending}
            onClick={async () => {
              const r = await prefill.mutateAsync(undefined).catch(() => null);
              if (r) setPrefilled(r.changed);
            }}
          >
            Vorbelegung aus Rechnungen nachholen
          </button>
        )}
      </div>
      <ErrorAlert error={prefill.error ?? finalize.error} />
      {prefilled !== null && (
        <Alert kind="info">
          {prefilled === 0
            ? "Keine Buchung geändert."
            : `${prefilled} Buchung${prefilled === 1 ? "" : "en"} aus Rechnungen vorbelegt.`}
        </Alert>
      )}
      {result && (
        <Alert kind={result.skipped.length ? "warn" : "info"}>
          {result.finalized.length} Buchung{result.finalized.length === 1 ? "" : "en"} festgeschrieben
          {result.finalized.length > 0 &&
            ` (Belege ${result.finalized[0]?.receipt_number}${
              result.finalized.length > 1
                ? ` bis ${result.finalized[result.finalized.length - 1]?.receipt_number}`
                : ""
            })`}
          .
          {result.skipped.length > 0 && (
            <ul>
              {result.skipped.map((x) => (
                <li key={x.transaction_id}>
                  {byId.get(x.transaction_id)?.counterparty_name ?? "Umsatz"}: {x.reason}
                </li>
              ))}
            </ul>
          )}
        </Alert>
      )}
      <section className="card" aria-label="Filter">
        <div className="row">
          <SelectField
            label="Status"
            value={status}
            onChange={(v) => setStatus(v as "" | BookingStatus)}
            options={STATUS_FILTERS.map((s) => ({
              value: s.value,
              label: s.value ? `${s.label} (${counts[s.value] ?? 0})` : s.label,
            }))}
          />
          <Field label="Von" type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
          <Field label="Bis" type="date" value={to} onChange={(e) => setTo(e.target.value)} />
          {accounts.data && (
            <SelectField
              label="Konto"
              value={account}
              onChange={setAccount}
              options={[
                { value: "", label: "alle Konten" },
                ...accounts.data.map((a) => ({ value: a.id, label: a.name })),
              ]}
            />
          )}
          <SelectField
            label="Richtung"
            value={direction}
            onChange={setDirection}
            options={[
              { value: "", label: "Einnahmen und Ausgaben" },
              { value: "income", label: "nur Einnahmen" },
              { value: "expense", label: "nur Ausgaben" },
            ]}
          />
          <SelectField
            label="Belegstatus"
            value={receipt}
            onChange={(v) => setReceipt(v as "" | ReceiptStatus)}
            options={[
              { value: "", label: "alle" },
              { value: "missing", label: "Beleg fehlt" },
              { value: "present", label: "Beleg vorhanden" },
              { value: "not_needed", label: "Beleg nicht nötig" },
            ]}
          />
          <Field
            label="Suche"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Gegenpartei, Text"
          />
        </div>
      </section>
      <section className="card" aria-labelledby="bookings-head">
        <div className="row">
          <h2 id="bookings-head">Umsätze{list.data ? ` (${list.data.total})` : ""}</h2>
          {canFinalize && finalizable.length > 0 && (
            <button
              className="btn primary"
              type="button"
              disabled={chosen.length === 0 || finalize.isPending}
              onClick={finalizeChosen}
            >
              Ausgewählte festschreiben ({chosen.length})
            </button>
          )}
        </div>
        <ErrorAlert error={list.error} />
        {list.isLoading ? (
          <Loading />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  {canFinalize && (
                    <th>
                      {finalizable.length > 0 && (
                        <input
                          type="checkbox"
                          aria-label="Alle vollständig zugeordneten Buchungen dieser Seite auswählen"
                          checked={chosen.length === finalizable.length}
                          onChange={(e) =>
                            setSelected(
                              e.target.checked
                                ? new Set(finalizable.map((r) => r.transaction_id))
                                : new Set(),
                            )
                          }
                        />
                      )}
                    </th>
                  )}
                  <th>Datum</th>
                  <th>Konto</th>
                  <th>Gegenpartei und Text</th>
                  <th className="num">Betrag</th>
                  <th className="num">Rest</th>
                  <th>Status</th>
                  <th>Beleg</th>
                  <th>Aktionen</th>
                </tr>
              </thead>
              <tbody>
                {(list.data?.items ?? []).map((r) => (
                  <Row
                    key={r.transaction_id}
                    r={r}
                    onOpen={() => setOpen(r.transaction_id)}
                    select={
                      canFinalize
                        ? {
                            show: r.status === "complete",
                            checked: selected.has(r.transaction_id),
                            toggle: () => toggle(r.transaction_id),
                          }
                        : undefined
                    }
                  />
                ))}
                {list.data?.items.length === 0 && (
                  <tr>
                    <td colSpan={canFinalize ? 9 : 8} className="muted">
                      Keine Umsätze für diese Auswahl.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
            {list.data && list.data.total > list.data.items.length && (
              <p className="small muted">
                Angezeigt werden die neuesten {list.data.items.length} von {list.data.total} Umsätzen.
                Schränken Sie den Zeitraum ein, um ältere zu sehen.
              </p>
            )}
          </div>
        )}
      </section>
      {open && (
        <BookingDialog
          txId={open}
          onClose={() => setOpen(null)}
          editable={can("accounting.write")}
          canFinalize={canFinalize}
        />
      )}
    </>
  );
}

function Row({
  r,
  onOpen,
  select,
}: {
  r: BookingRow;
  onOpen: () => void;
  select?: { show: boolean; checked: boolean; toggle: () => void };
}) {
  const [label, cls] = BOOKING_STATUS[r.status];
  return (
    <tr>
      {select && (
        <td>
          {select.show && (
            <input
              type="checkbox"
              aria-label={`Buchung vom ${formatDate(r.booking_date)} (${r.counterparty_name ?? "ohne Gegenpartei"}) auswählen`}
              checked={select.checked}
              onChange={select.toggle}
            />
          )}
        </td>
      )}
      <td>{formatDate(r.booking_date)}</td>
      <td>{r.account_name}</td>
      <td>
        <strong>{r.counterparty_name ?? "–"}</strong>
        {r.purpose && <div className="small muted">{r.purpose}</div>}
        {r.booking_text && <div className="small">{r.booking_text}</div>}
      </td>
      <td className="num">{formatEuro(r.amount)}</td>
      <td className="num">{r.status === "neutral" ? "–" : formatEuro(r.remaining)}</td>
      <td>
        <span className={cls}>{label}</span>
      </td>
      <td>
        {r.receipt_number && <div>{r.receipt_number}</div>}
        <span className={RECEIPT_STATUS[r.receipt_status][1]}>{RECEIPT_STATUS[r.receipt_status][0]}</span>
      </td>
      <td className="actions">
        <button className="btn small" type="button" onClick={onOpen}>
          {r.status === "neutral" || r.status === "finalized" ? "Ansehen" : "Zuordnen"}
        </button>
      </td>
    </tr>
  );
}

let draftKey = 0;
const newKey = () => `d${++draftKey}`;

function toDrafts(d: BookingDetail): SplitDraft[] {
  return d.splits.map((s) => ({
    key: newKey(),
    amount: (s.amount.startsWith("-") ? s.amount.slice(1) : s.amount).replace(".", ","),
    category_id: s.category_id,
    type_id: s.type_id,
    purpose_id: s.purpose_id,
    project_id: s.project_id ?? "",
    sphere: s.sphere ?? "",
    comment: s.comment ?? "",
  }));
}

function BookingDialog({
  txId,
  onClose,
  editable,
  canFinalize,
}: {
  txId: string;
  onClose: () => void;
  editable: boolean;
  canFinalize: boolean;
}) {
  const detail = useQuery({
    queryKey: ["booking", txId],
    queryFn: () => api.get<BookingDetail>(`/accounting/bookings/${txId}`),
  });
  const tree = useQuery({
    queryKey: ["classification"],
    queryFn: () => api.get<Classification>("/accounting/classification"),
  });
  const d = detail.data;
  return (
    <Dialog
      open
      title={d?.receipt_number ? `Buchung ${d.receipt_number}` : "Buchung zuordnen"}
      onClose={onClose}
    >
      <ErrorAlert error={detail.error ?? tree.error} />
      {!d || !tree.data ? (
        <Loading />
      ) : (
        <BookingEditor
          key={`${d.version ?? 0}-${d.receipt_number ?? ""}`}
          d={d}
          tree={tree.data}
          editable={editable}
          canFinalize={canFinalize}
          onClose={onClose}
        />
      )}
      {d && <BookingReceipts txId={txId} amount={d.amount} />}
    </Dialog>
  );
}

function BookingEditor({
  d,
  tree,
  editable,
  canFinalize,
  onClose,
}: {
  d: BookingDetail;
  tree: Classification;
  editable: boolean;
  canFinalize: boolean;
  onClose: () => void;
}) {
  const [drafts, setDrafts] = useState<SplitDraft[]>(() => toDrafts(d));
  const [text, setText] = useState(d.booking_text ?? "");
  const [dirty, setDirty] = useState(false);
  const [correcting, setCorrecting] = useState(false);
  const [reason, setReason] = useState("");
  const neutral = d.status === "neutral";
  const finalized = d.status === "finalized";
  const canEdit = editable && !neutral && !finalized && !d.period_locked;
  const amountCents = toCents(d.amount) ?? 0;
  const rest = remainingCents(d.amount, drafts);
  // 0.7.6: Hinweis auf Ausgabenbudgets, die mit dieser Zuordnung die Warnschwelle erreichen (BU-3, nie eine Sperre)
  const impactLines =
    canEdit && amountCents < 0
      ? splitsForApi(d.amount, drafts)
          .filter((x) => x.type_id && x.amount !== "0.00")
          .map((x) => ({
            type_id: x.type_id,
            purpose_id: x.purpose_id || null,
            project_id: x.project_id,
            amount: x.amount,
          }))
      : [];
  const impact = useQuery({
    queryKey: ["budget-impact", d.transaction_id, JSON.stringify(impactLines)],
    queryFn: () =>
      api.post<BudgetImpact[]>("/accounting/budgets/impact", {
        transaction_id: d.transaction_id,
        lines: impactLines,
      }),
    enabled: impactLines.length > 0,
    staleTime: 30_000,
  });
  const save = useAction(
    (body: unknown) => api.put<BookingDetail>(`/accounting/bookings/${d.transaction_id}`, body),
    [["bookings"], ["booking", d.transaction_id], ["classification"]],
  );
  const finalizeOne = useAction(
    () => api.post<FinalizeResult>("/accounting/bookings/finalize", { transaction_ids: [d.transaction_id] }),
    [["bookings"], ["booking", d.transaction_id]],
  );
  const correct = useAction(
    (body: unknown) => api.post<BookingDetail>(`/accounting/bookings/${d.transaction_id}/correct`, body),
    [["bookings"], ["booking", d.transaction_id]],
  );
  const err = (k: string) => fieldError(save.error, k);
  const skipped = finalizeOne.data?.skipped[0]?.reason;

  function update(key: string, patch: Partial<SplitDraft>) {
    setDirty(true);
    setDrafts((list) => list.map((x) => (x.key === key ? { ...x, ...patch } : x)));
  }
  function add() {
    setDirty(true);
    const open = rest !== null && rest > 0 ? centsToApi(rest).replace(".", ",") : "";
    setDrafts((list) => [
      ...list,
      {
        key: newKey(),
        amount: open,
        category_id: "",
        type_id: "",
        purpose_id: "",
        project_id: "",
        sphere: "",
        comment: "",
      },
    ]);
  }
  async function submit(e: FormEvent) {
    e.preventDefault();
    const body = {
      booking_text: text.trim() || null,
      splits: splitsForApi(d.amount, drafts),
      version: d.version,
    };
    if (await save.mutateAsync(body).catch(() => null)) onClose();
  }

  return (
    <form onSubmit={submit} noValidate>
      <ErrorAlert error={save.error ?? finalizeOne.error ?? correct.error} />
      {skipped && <Alert kind="warn">{skipped}</Alert>}
      {impactLines.length > 0 && impact.data && impact.data.length > 0 && (
        <Alert kind="warn">
          Hinweis Budget:{" "}
          {impact.data
            .map(
              (b) =>
                `${b.label}: ${formatEuro(b.after)} von ${formatEuro(b.plan)}${b.percent === null ? "" : ` (${b.percent} %)`}${b.status === "over" ? " – überschritten" : ""}`,
            )
            .join("; ")}
          . Speichern ist trotzdem möglich.
        </Alert>
      )}
      <dl className="facts">
        <dt>Konto</dt>
        <dd>{d.account_name}</dd>
        <dt>Buchungstag</dt>
        <dd>
          {formatDate(d.booking_date)}
          {d.value_date && d.value_date !== d.booking_date && ` (Wertstellung ${formatDate(d.value_date)})`}
        </dd>
        <dt>Betrag</dt>
        <dd>
          <strong>{formatEuro(d.amount)}</strong> ({amountCents > 0 ? "Einnahme" : "Ausgabe"})
        </dd>
        <dt>Gegenpartei</dt>
        <dd>
          {d.counterparty_name ?? "–"}
          {d.counterparty_iban && <span className="small muted"> · {d.counterparty_iban}</span>}
        </dd>
        <dt>Verwendungszweck</dt>
        <dd>{d.purpose ?? "–"}</dd>
        {d.bank_booking_text && (
          <>
            <dt>Buchungstext der Bank</dt>
            <dd>{d.bank_booking_text}</dd>
          </>
        )}
        {d.receipt_number && (
          <>
            <dt>Beleg</dt>
            <dd>
              <strong>{d.receipt_number}</strong>
              {d.finalized_at && ` (festgeschrieben am ${formatDate(d.finalized_at.slice(0, 10))})`}
            </dd>
          </>
        )}
        {d.allocations.length > 0 && (
          <>
            <dt>Zugeordnete Rechnungen</dt>
            <dd>
              {d.allocations.map((a) => `${a.invoice_number ?? "–"} (${formatEuro(a.amount)})`).join(", ")}
            </dd>
          </>
        )}
      </dl>
      {neutral && (
        <Alert kind="info">Der Umsatz ist neutral ({d.neutral_reason}) und wird nicht zugeordnet.</Alert>
      )}
      {d.period_locked && (
        <Alert kind="info">
          Der Buchungstag liegt in einem abgeschlossenen Zeitraum. Änderungen sind gesperrt.
        </Alert>
      )}
      {finalized && !d.period_locked && (
        <Alert kind="info">
          Die Buchung ist festgeschrieben und unveränderlich. Eine Änderung legt mit „Korrigieren“ eine neue
          Buchung an; die bisherige bleibt im Verlauf erhalten.
        </Alert>
      )}
      {!neutral && tree.categories.length === 0 && (
        <Alert kind="warn">Es sind noch keine Kategorien angelegt (Finanzen → Klassifikation).</Alert>
      )}
      {!neutral && (
        <>
          <Field
            label="Eigener Buchungstext (optional)"
            value={text}
            onChange={(e) => {
              setText(e.target.value);
              setDirty(true);
            }}
            maxLength={200}
            disabled={!canEdit}
          />
          <h3>Teilpositionen</h3>
          {drafts.length === 0 && <p className="muted">Noch keine Teilposition.</p>}
          {drafts.map((x, i) => (
            <SplitEditor
              key={x.key}
              index={i}
              origin={d.splits[i] && !dirty ? d.splits[i] : undefined}
              x={x}
              tree={tree}
              day={d.booking_date}
              amountCents={amountCents}
              disabled={!canEdit}
              error={err(`splits.${i}`)}
              onChange={(p) => update(x.key, p)}
              onRemove={() => {
                setDirty(true);
                setDrafts((list) => list.filter((y) => y.key !== x.key));
              }}
            />
          ))}
          <p className={rest === 0 ? "ok-text" : "warn-text"} role="status">
            {rest === null
              ? "Bitte gültige Beträge (größer als 0) eingeben."
              : rest === 0
                ? "Vollständig zugeordnet."
                : rest > 0
                  ? `Noch nicht zugeordnet: ${formatEuro(centsToApi(rest))}`
                  : `Die Teilbeträge übersteigen den Umsatz um ${formatEuro(centsToApi(-rest))}.`}
          </p>
          {err("splits") && <p className="error">{err("splits")}</p>}
          {canFinalize && !finalized && d.status === "complete" && d.finalize_blocker && !dirty && (
            <p className="small muted">{d.finalize_blocker}</p>
          )}
          {correcting && (
            <section className="card" aria-label="Korrigieren">
              <TextArea
                label="Grund der Korrektur"
                value={reason}
                onChange={setReason}
                maxLength={500}
                required
                error={fieldError(correct.error, "reason")}
              />
              <button
                className="btn primary"
                type="button"
                disabled={!reason.trim() || correct.isPending}
                onClick={() => correct.mutate({ reason: reason.trim(), version: d.version })}
              >
                Korrektur anlegen
              </button>
            </section>
          )}
          {d.history.length > 0 && <History entries={d.history} />}
        </>
      )}
      <div className="dlg-foot">
        <button className="btn" type="button" onClick={onClose}>
          {canEdit ? "Abbrechen" : "Schließen"}
        </button>
        {canFinalize && finalized && !d.period_locked && !correcting && (
          <button className="btn" type="button" onClick={() => setCorrecting(true)}>
            Korrigieren
          </button>
        )}
        {canFinalize && d.status === "complete" && !dirty && (
          <button
            className="btn primary"
            type="button"
            disabled={finalizeOne.isPending || Boolean(d.finalize_blocker)}
            onClick={() => finalizeOne.mutate(undefined)}
          >
            Festschreiben
          </button>
        )}
        {canEdit && (
          <>
            <button className="btn" type="button" onClick={add}>
              Teilposition hinzufügen
            </button>
            <button
              className="btn primary"
              type="submit"
              disabled={save.isPending || rest === null || rest < 0}
            >
              Speichern
            </button>
          </>
        )}
      </div>
    </form>
  );
}

function History({ entries }: { entries: BookingDetail["history"] }) {
  return (
    <details>
      <summary>
        Verlauf: {entries.length} ersetzte Buchung{entries.length === 1 ? "" : "en"}
      </summary>
      {entries.map((h) => (
        <div key={h.receipt_number ?? h.superseded_at} className="small">
          <p>
            <strong>Beleg {h.receipt_number ?? "–"}</strong>
            {h.superseded_at && `, ersetzt am ${formatDate(h.superseded_at.slice(0, 10))}`}
            {h.correction_reason && ` – Grund: ${h.correction_reason}`}
          </p>
          <ul>
            {h.splits.map((s) => (
              <li key={s.position}>
                {formatEuro(s.amount)} · {s.type_label} · {s.purpose_label}
                {s.project_label && ` · ${s.project_label}`}
              </li>
            ))}
          </ul>
        </div>
      ))}
    </details>
  );
}

function SplitEditor({
  index,
  origin,
  x,
  tree,
  day,
  amountCents,
  disabled,
  error,
  onChange,
  onRemove,
}: {
  index: number;
  origin?: Split;
  x: SplitDraft;
  tree: Classification;
  day: string;
  amountCents: number;
  disabled: boolean;
  error?: string;
  onChange: (p: Partial<SplitDraft>) => void;
  onRemove: () => void;
}) {
  const cats = selectable(tree.categories, day, x.category_id || null, (c) => c.direction, amountCents);
  const cat = tree.categories.find((c) => c.id === x.category_id);
  const types = cat ? selectable(cat.types, day, x.type_id || null, (t) => t.direction, amountCents) : [];
  const typ = cat?.types.find((t) => t.id === x.type_id);
  const purposes = typ ? selectable(typ.purposes, day, x.purpose_id || null) : [];
  const pur = typ?.purposes.find((p) => p.id === x.purpose_id);
  const projects = tree.projects.filter((p) => p.active || p.id === x.project_id);
  const opt = (list: { id: string; code: string; name: string }[], withCode = true) => [
    { value: "", label: "Bitte wählen" },
    ...list.map((v) => ({ value: v.id, label: withCode ? `${v.code} ${v.name}` : v.name })),
  ];

  return (
    <fieldset className="split" aria-label={`Teilposition ${index + 1}`}>
      <legend>Teilposition {index + 1}</legend>
      {origin?.origin === "invoice" && (
        <p className="small muted">Vorbelegt aus Rechnung {origin.invoice_number ?? ""}</p>
      )}
      {error && <p className="error">{error}</p>}
      <div className="row">
        <Field
          label="Betrag in €"
          value={x.amount}
          onChange={(e) => onChange({ amount: e.target.value })}
          inputMode="decimal"
          disabled={disabled}
          hint="ohne Vorzeichen"
        />
        <SelectField
          label="Kategorie"
          value={x.category_id}
          onChange={(v) => onChange({ category_id: v, type_id: "", purpose_id: "" })}
          options={opt(cats)}
          disabled={disabled}
        />
        <SelectField
          label="Kosten-/Erlösart"
          value={x.type_id}
          onChange={(v) => {
            const t = cat?.types.find((y) => y.id === v);
            const usable = t ? selectable(t.purposes, day, null) : [];
            onChange({
              type_id: v,
              purpose_id: usable.length === 1 ? (usable[0]?.id ?? "") : "",
              sphere: x.sphere || t?.default_sphere || "",
            });
          }}
          options={opt(types)}
          disabled={disabled || !cat}
        />
        <SelectField
          label="Verwendung"
          value={x.purpose_id}
          onChange={(v) => {
            const p = typ?.purposes.find((y) => y.id === v);
            onChange({ purpose_id: v, project_id: p?.project_id ?? x.project_id });
          }}
          options={opt(purposes, false)}
          disabled={disabled || !typ}
        />
        <SelectField
          label="Projekt (optional)"
          value={x.project_id}
          onChange={(v) => onChange({ project_id: v })}
          options={[
            { value: "", label: "kein Projekt" },
            ...projects.map((p) => ({ value: p.id, label: `${p.code} ${p.name}` })),
          ]}
          disabled={disabled || Boolean(pur?.project_id)}
        />
        <SelectField
          label="Steuerlicher Bereich (optional)"
          value={x.sphere}
          onChange={(v) => onChange({ sphere: v })}
          options={[
            { value: "", label: "keine Angabe" },
            ...Object.entries(tree.spheres).map(([v, l]) => ({ value: v, label: l })),
          ]}
          disabled={disabled}
        />
        <Field
          label="Kommentar (optional)"
          value={x.comment}
          onChange={(e) => onChange({ comment: e.target.value })}
          maxLength={300}
          disabled={disabled}
        />
      </div>
      {!disabled && (
        <button className="btn small danger" type="button" onClick={onRemove}>
          Teilposition entfernen
        </button>
      )}
    </fieldset>
  );
}
