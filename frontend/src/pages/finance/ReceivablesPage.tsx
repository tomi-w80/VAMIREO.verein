import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../../api/client";
import { euroInput, formatEuro, parseEuro } from "../../api/contributions";
import {
  RECEIVABLE_FILTERS,
  SETTLEMENT_KIND_LABELS,
  minAmount,
  paymentBadge,
  paymentLabel,
  CONFIDENCE_BADGE,
  type OpenIncoming,
  type PaymentSuggestions,
  type Receivable,
  type ReceivableDetail,
  type ReceivablePage,
  type ReceivableState,
  type SettlementKind,
} from "../../api/finance";
import { useAction } from "../../api/hooks";
import { useAuth } from "../../auth/AuthContext";
import { formatDate, formatDateTime } from "../../components/format";
import { Dialog, ErrorAlert, Field, Loading, SelectField, TextArea, fieldError } from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

const INVALIDATE = [
  ["receivables"],
  ["dunning"],
  ["receivable"],
  ["open-incoming"],
  ["payment-suggestions"],
  ["finance-accounts"],
  ["finance-transactions"],
  ["invoices"],
];
const PAGE_SIZE = 50;
const today = () => new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Berlin" });

/** Offene Posten (0.4.0): festgeschriebene Rechnungen mit Zahlungsstatus, Altersstruktur und Ausgleich. */
export function ReceivablesPage() {
  const [sp] = useSearchParams();
  // Sprung aus der Übersicht (0.7.2): Filter aus der Adresse übernehmen
  const [filter, setFilter] = useState<ReceivableState>(() => {
    const s = sp.get("state");
    return RECEIVABLE_FILTERS.some(([k]) => k === s) ? (s as ReceivableState) : "open";
  });
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<string | null>(null);
  const params = new URLSearchParams({ state: filter, page: String(page), page_size: String(PAGE_SIZE) });
  if (q.trim()) params.set("search", q.trim());
  const list = useQuery({
    queryKey: ["receivables", filter, q, page],
    queryFn: () => api.get<ReceivablePage>(`/finance/receivables?${params.toString()}`),
  });
  const pages = list.data ? Math.max(1, Math.ceil(list.data.total_count / PAGE_SIZE)) : 1;
  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Offene Posten</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Festgeschriebene Rechnungen und ihr Zahlungsstand. Zahlungseingänge ordnen Sie hier einer Rechnung
            zu; ohne erfassten Umsatz gleichen Sie eine Rechnung mit Begründung aus (Zahlung ohne erfassten
            Umsatz, Erlass, Ausbuchung). Eine Stundung setzt Mahnungen bis zu einem Datum aus; die Mahnungen
            selbst bereiten Sie unter Beiträge → Mahnungen vor.
          </p>
        </div>
      </div>
      {list.data && (
        <section className="card" aria-labelledby="aging-title">
          <h2 id="aging-title">Altersstruktur der offenen Beträge</h2>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  {list.data.aging.map((a) => (
                    <th key={a.key}>{a.label}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                <tr>
                  {list.data.aging.map((a) => (
                    <td key={a.key}>{formatEuro(a.amount)}</td>
                  ))}
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      )}
      <section className="card" aria-labelledby="receivables-title">
        <h2 id="receivables-title">Rechnungen</h2>
        <nav className="tabs" aria-label="Zahlungsstand">
          {RECEIVABLE_FILTERS.map(([k, label]) => (
            <button
              key={k}
              type="button"
              className={filter === k ? "active" : undefined}
              aria-current={filter === k ? "page" : undefined}
              onClick={() => {
                setFilter(k);
                setPage(1);
              }}
            >
              {label}
            </button>
          ))}
        </nav>
        <div className="field">
          <label htmlFor="receivable-search">Suche nach Rechnungsnummer, Name oder Mitgliedsnummer</label>
          <input
            id="receivable-search"
            type="search"
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setPage(1);
            }}
          />
        </div>
        <ErrorAlert error={list.error} />
        {list.isLoading ? (
          <Loading />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Nummer / fällig</th>
                  <th>Empfänger</th>
                  <th>Betrag</th>
                  <th>Bezahlt / ausgeglichen</th>
                  <th>Offen</th>
                  <th>Status</th>
                  <th>Aktionen</th>
                </tr>
              </thead>
              <tbody>
                {list.data!.items.map((r) => (
                  <tr key={r.invoice_id}>
                    <td>
                      <strong>{r.number}</strong>
                      <div className="small muted">fällig {formatDate(r.due_date)}</div>
                    </td>
                    <td>
                      {r.recipient_name}
                      {r.recipient_contact_id !== r.contact_id && (
                        <div className="small muted">für {r.contact_name}</div>
                      )}
                    </td>
                    <td>{formatEuro(r.total)}</td>
                    <td>
                      {formatEuro(r.paid)}
                      {r.settled !== "0.00" && (
                        <div className="small muted">ausgeglichen {formatEuro(r.settled)}</div>
                      )}
                    </td>
                    <td>{formatEuro(r.open_amount)}</td>
                    <td>
                      <span className={`badge ${paymentBadge(r.payment_status, r.overdue)}`}>
                        {paymentLabel(r.payment_status, r.overdue)}
                      </span>
                      {r.overdue && <div className="small muted">seit {r.days_overdue} Tagen</div>}
                      {r.dunning_label && <div className="small">{r.dunning_label}</div>}
                      {r.deferred_until && (
                        <div className="small muted">gestundet bis {formatDate(r.deferred_until)}</div>
                      )}
                    </td>
                    <td className="actions">
                      <button className="btn small" type="button" onClick={() => setSelected(r.invoice_id)}>
                        Zahlungen
                      </button>
                    </td>
                  </tr>
                ))}
                {list.data!.items.length === 0 && (
                  <tr>
                    <td colSpan={7} className="muted">
                      Keine Rechnungen für diesen Filter.
                    </td>
                  </tr>
                )}
              </tbody>
              <tfoot>
                <tr>
                  <td colSpan={4}>
                    {list.data!.total_count} Rechnung{list.data!.total_count === 1 ? "" : "en"}, offen
                    insgesamt
                  </td>
                  <td>{formatEuro(list.data!.open_sum)}</td>
                  <td colSpan={2} />
                </tr>
              </tfoot>
            </table>
          </div>
        )}
        {pages > 1 && (
          <nav className="row" aria-label="Seiten">
            <button
              className="btn small"
              type="button"
              disabled={page <= 1}
              onClick={() => setPage(page - 1)}
            >
              Zurück
            </button>
            <span>
              Seite {page} von {pages}
            </span>
            <button
              className="btn small"
              type="button"
              disabled={page >= pages}
              onClick={() => setPage(page + 1)}
            >
              Weiter
            </button>
          </nav>
        )}
      </section>
      {selected && <ReceivableDialog invoiceId={selected} onClose={() => setSelected(null)} />}
    </>
  );
}

type Sub =
  | { kind: "allocate" }
  | { kind: "settle" }
  | { kind: "release"; id: string; label: string }
  | { kind: "revoke"; id: string; label: string }
  | { kind: "defer" }
  | { kind: "undefer"; id: string; label: string };

/** Zahlungsverlauf einer Rechnung mit Zuordnen, Ausgleichen, Lösen und Zurücknehmen. */
function ReceivableDialog({ invoiceId, onClose }: { invoiceId: string; onClose: () => void }) {
  const { can } = useAuth();
  const manage = can("receivables.manage");
  const detail = useQuery({
    queryKey: ["receivable", invoiceId],
    queryFn: () => api.get<ReceivableDetail>(`/finance/receivables/${invoiceId}`),
  });
  const [sub, setSub] = useState<Sub | null>(null);
  const r = detail.data;
  const open = r ? r.open_amount !== "0.00" && !r.open_amount.startsWith("-") : false;
  return (
    <Dialog
      open
      title={r ? `Zahlungen zu ${r.number}` : "Zahlungen"}
      onClose={onClose}
      footer={
        <button className="btn" type="button" onClick={onClose}>
          Schließen
        </button>
      }
    >
      <ErrorAlert error={detail.error} />
      {!r ? (
        <Loading />
      ) : sub ? (
        <SubForm detail={r} sub={sub} onDone={() => setSub(null)} />
      ) : (
        <>
          <p>
            {r.recipient_name} · Betrag {formatEuro(r.total)} · fällig {formatDate(r.due_date)} ·{" "}
            <span className={`badge ${paymentBadge(r.payment_status, r.overdue)}`}>
              {paymentLabel(r.payment_status, r.overdue)}
            </span>
          </p>
          <p>
            Offen: <strong>{formatEuro(r.open_amount)}</strong>
          </p>
          {manage && open && (
            <div className="row">
              <button className="btn primary" type="button" onClick={() => setSub({ kind: "allocate" })}>
                Zahlungseingang zuordnen
              </button>
              <button className="btn" type="button" onClick={() => setSub({ kind: "settle" })}>
                Ohne Umsatz ausgleichen
              </button>
              <button className="btn" type="button" onClick={() => setSub({ kind: "defer" })}>
                {r.deferred_until ? "Stundung ändern" : "Stunden"}
              </button>
            </div>
          )}
          <h3>Zugeordnete Zahlungen</h3>
          {r.allocations.length === 0 ? (
            <p className="muted">Keine.</p>
          ) : (
            <ul className="plain">
              {r.allocations.map((a) => (
                <li key={a.id}>
                  {formatDate(a.booking_date)} · {a.account_name} · {formatEuro(a.amount)} · {a.purpose}
                  {a.released_at ? (
                    <div className="small muted">
                      gelöst am {formatDateTime(a.released_at)}, Grund: {a.release_reason}
                    </div>
                  ) : (
                    manage && (
                      <button
                        className="btn small"
                        type="button"
                        onClick={() =>
                          setSub({
                            kind: "release",
                            id: a.id,
                            label: `${formatEuro(a.amount)} vom ${formatDate(a.booking_date)}`,
                          })
                        }
                      >
                        Zuordnung lösen
                      </button>
                    )
                  )}
                </li>
              ))}
            </ul>
          )}
          <h3>Ausgleich ohne Umsatz</h3>
          {r.settlements.length === 0 ? (
            <p className="muted">Keiner.</p>
          ) : (
            <ul className="plain">
              {r.settlements.map((s) => (
                <li key={s.id}>
                  {formatDate(s.settled_on)} · {s.kind_label} · {formatEuro(s.amount)}
                  <div className="small">Grund: {s.reason}</div>
                  {s.revoked_at ? (
                    <div className="small muted">
                      zurückgenommen am {formatDateTime(s.revoked_at)}, Grund: {s.revoke_reason}
                    </div>
                  ) : (
                    manage && (
                      <button
                        className="btn small"
                        type="button"
                        onClick={() =>
                          setSub({
                            kind: "revoke",
                            id: s.id,
                            label: `${s.kind_label} über ${formatEuro(s.amount)}`,
                          })
                        }
                      >
                        Zurücknehmen
                      </button>
                    )
                  )}
                </li>
              ))}
            </ul>
          )}
          <h3>Stundung und Mahnungen</h3>
          {r.deferrals.length === 0 && r.dunning_letters.length === 0 ? (
            <p className="muted">Keine.</p>
          ) : (
            <ul className="plain">
              {r.deferrals.map((d) => (
                <li key={d.id}>
                  Gestundet bis {formatDate(d.until)} (eingetragen am {formatDateTime(d.created_at)})
                  <div className="small">Grund: {d.reason}</div>
                  {d.revoked_at ? (
                    <div className="small muted">
                      aufgehoben am {formatDateTime(d.revoked_at)}, Grund: {d.revoke_reason}
                    </div>
                  ) : (
                    manage && (
                      <button
                        className="btn small"
                        type="button"
                        onClick={() =>
                          setSub({ kind: "undefer", id: d.id, label: `Stundung bis ${formatDate(d.until)}` })
                        }
                      >
                        Stundung aufheben
                      </button>
                    )
                  )}
                </li>
              ))}
              {r.dunning_letters.map((l) => (
                <li key={l.letter_id}>
                  {l.level_label} {l.number ?? "(Entwurf)"}
                  {l.letter_date && ` vom ${formatDate(l.letter_date)}, Frist ${formatDate(l.deadline)}`}
                </li>
              ))}
            </ul>
          )}
          {r.payment_status !== "open" && (
            <p className="small muted">
              Eine Rechnung mit Zahlungen oder Ausgleich lässt sich erst stornieren, wenn diese gelöst bzw.
              zurückgenommen sind.
            </p>
          )}
          <p className="small">
            <Link to={`/mitglieder/${r.contact_id}`}>Zum Mitglied</Link>
          </p>
        </>
      )}
    </Dialog>
  );
}

function SubForm({ detail, sub, onDone }: { detail: Receivable; sub: Sub; onDone: () => void }) {
  if (sub.kind === "allocate") return <AllocateForm detail={detail} onDone={onDone} />;
  if (sub.kind === "settle") return <SettleForm detail={detail} onDone={onDone} />;
  if (sub.kind === "defer") return <DeferForm detail={detail} onDone={onDone} />;
  return <ReasonForm sub={sub} invoiceId={detail.invoice_id} onDone={onDone} />;
}

function AllocateForm({ detail, onDone }: { detail: Receivable; onDone: () => void }) {
  const [search, setSearch] = useState("");
  const [txId, setTxId] = useState("");
  const [amount, setAmount] = useState("");
  const [note, setNote] = useState("");
  const incoming = useQuery({
    queryKey: ["open-incoming", search],
    queryFn: () => api.get<OpenIncoming[]>(`/finance/open-incoming?search=${encodeURIComponent(search)}`),
  });
  // Vorschläge für diese Rechnung (0.4.3): oben einsortiert und gekennzeichnet, nie automatisch übernommen
  const suggested = useQuery({
    queryKey: ["payment-suggestions", "invoice", detail.invoice_id],
    queryFn: () => api.get<PaymentSuggestions[]>(`/finance/suggestions/invoice/${detail.invoice_id}`),
  });
  const hint = new Map((suggested.data ?? []).map((p) => [p.transaction_id, p.suggestions[0]] as const));
  const options = [...(incoming.data ?? [])].sort((a, b) => Number(hint.has(b.id)) - Number(hint.has(a.id)));
  const save = useAction(
    () =>
      api.post("/finance/allocations", {
        transaction_id: txId,
        invoice_id: detail.invoice_id,
        amount: parseEuro(amount),
        note: note || null,
      }),
    INVALIDATE,
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (await save.mutateAsync(undefined).catch(() => null)) onDone();
  }
  const choose = (t: OpenIncoming) => {
    setTxId(t.id);
    setAmount(euroInput(minAmount(t.unallocated, detail.open_amount)));
  };
  return (
    <form onSubmit={submit} noValidate aria-label="Zahlungseingang zuordnen">
      <h3>Zahlungseingang zuordnen</h3>
      <ErrorAlert error={save.error} />
      <Field
        label="Umsätze suchen (Verwendungszweck oder Name)"
        type="search"
        value={search}
        onChange={(e) => setSearch(e.target.value)}
      />
      {incoming.isLoading ? (
        <Loading />
      ) : (incoming.data ?? []).length === 0 ? (
        <p className="muted">
          Keine passenden Zahlungseingänge mit nicht zugeordnetem Betrag. Suchbegriff leeren, um alle zu
          sehen.
        </p>
      ) : (
        <fieldset className="plain">
          <legend>Umsatz</legend>
          {options.map((t) => {
            const s = hint.get(t.id);
            return (
              <label className="check" key={t.id}>
                <input type="radio" name="tx" checked={txId === t.id} onChange={() => choose(t)} />
                <span>
                  {s && (
                    <>
                      <span className={CONFIDENCE_BADGE[s.confidence]}>
                        Vorschlag: {s.confidence_label}
                      </span>{" "}
                    </>
                  )}
                  {formatDate(t.booking_date)} · {t.account_name} · {formatEuro(t.unallocated)} frei
                  {t.unallocated !== t.amount && <> (von {formatEuro(t.amount)})</>} · {t.purpose}
                  {t.counterparty_name && <> · {t.counterparty_name}</>}
                  {s && <span className="small muted"> ({s.reasons.join(", ")})</span>}
                </span>
              </label>
            );
          })}
        </fieldset>
      )}
      <Field
        label="Betrag in €"
        value={amount}
        onChange={(e) => setAmount(e.target.value)}
        error={fieldError(save.error, "amount")}
        inputMode="decimal"
        required
      />
      <Field
        label="Notiz (optional)"
        value={note}
        onChange={(e) => setNote(e.target.value)}
        maxLength={500}
      />
      <div className="row">
        <button className="btn" type="button" onClick={onDone}>
          Zurück
        </button>
        <button className="btn primary" type="submit" disabled={!txId || save.isPending}>
          Zuordnen
        </button>
      </div>
    </form>
  );
}

function SettleForm({ detail, onDone }: { detail: Receivable; onDone: () => void }) {
  const [form, setForm] = useState({
    kind: "external_payment" as SettlementKind,
    amount: euroInput(detail.open_amount),
    settled_on: today(),
    reason: "",
  });
  const set = (k: keyof typeof form) => (v: string) => setForm({ ...form, [k]: v });
  const save = useAction(
    () =>
      api.post("/finance/settlements", {
        invoice_id: detail.invoice_id,
        kind: form.kind,
        amount: parseEuro(form.amount),
        settled_on: form.settled_on,
        reason: form.reason,
      }),
    INVALIDATE,
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (await save.mutateAsync(undefined).catch(() => null)) onDone();
  }
  const err = (k: string) => fieldError(save.error, k);
  return (
    <form onSubmit={submit} noValidate aria-label="Ohne Umsatz ausgleichen">
      <h3>Ohne Umsatz ausgleichen</h3>
      <ErrorAlert error={save.error} />
      <SelectField
        label="Art"
        value={form.kind}
        onChange={set("kind")}
        options={Object.entries(SETTLEMENT_KIND_LABELS).map(([value, label]) => ({ value, label }))}
        hint="„Zahlung ohne erfassten Umsatz“ z. B. für eine Überweisung vor dem ersten Kontoauszug-Import."
      />
      <div className="row">
        <Field
          label="Betrag in €"
          value={form.amount}
          onChange={(e) => set("amount")(e.target.value)}
          error={err("amount")}
          inputMode="decimal"
          required
        />
        <Field
          label="Datum"
          type="date"
          value={form.settled_on}
          onChange={(e) => set("settled_on")(e.target.value)}
          error={err("settled_on")}
          required
        />
      </div>
      <TextArea
        label="Begründung"
        hint="z. B. Vorstandsbeschluss oder Kontoauszug, auf den sich der Ausgleich stützt"
        value={form.reason}
        onChange={set("reason")}
        error={err("reason")}
        required
        maxLength={2000}
      />
      <div className="row">
        <button className="btn" type="button" onClick={onDone}>
          Zurück
        </button>
        <button className="btn primary" type="submit" disabled={save.isPending}>
          Ausgleichen
        </button>
      </div>
    </form>
  );
}

function ReasonForm({
  sub,
  onDone,
}: {
  sub: Extract<Sub, { kind: "release" | "revoke" | "undefer" }>;
  invoiceId: string;
  onDone: () => void;
}) {
  const [reason, setReason] = useState("");
  const path =
    sub.kind === "release"
      ? `/finance/allocations/${sub.id}/release`
      : sub.kind === "undefer"
        ? `/finance/deferrals/${sub.id}/revoke`
        : `/finance/settlements/${sub.id}/revoke`;
  const save = useAction(() => api.post(path, { reason }), INVALIDATE);
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (await save.mutateAsync(undefined).catch(() => null)) onDone();
  }
  const title =
    sub.kind === "release"
      ? "Zuordnung lösen"
      : sub.kind === "undefer"
        ? "Stundung aufheben"
        : "Ausgleich zurücknehmen";
  return (
    <form onSubmit={submit} noValidate aria-label={title}>
      <h3>{title}</h3>
      <p>{sub.label}</p>
      <ErrorAlert error={save.error} />
      <TextArea
        label="Grund"
        value={reason}
        onChange={setReason}
        error={fieldError(save.error, "reason")}
        required
        maxLength={500}
      />
      <div className="row">
        <button className="btn" type="button" onClick={onDone}>
          Zurück
        </button>
        <button className="btn danger" type="submit" disabled={save.isPending}>
          {title}
        </button>
      </div>
    </form>
  );
}

/** Stundung (0.7.1, C-5): bis zum Datum keine Mahnung; danach gilt das Stundungsende als neue Fälligkeit. */
function DeferForm({ detail, onDone }: { detail: Receivable; onDone: () => void }) {
  const [until, setUntil] = useState(detail.deferred_until ?? "");
  const [reason, setReason] = useState("");
  const save = useAction(
    () => api.post(`/finance/receivables/${detail.invoice_id}/deferral`, { until, reason }),
    INVALIDATE,
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (await save.mutateAsync(undefined).catch(() => null)) onDone();
  }
  return (
    <form onSubmit={submit} noValidate aria-label="Rechnung stunden">
      <h3>Rechnung stunden</h3>
      <p>
        Bis einschließlich zum gewählten Tag wird {detail.number} nicht gemahnt. Danach gilt der Folgetag als
        neue Fälligkeit. {detail.deferred_until && "Die bisherige Stundung wird ersetzt."}
      </p>
      <ErrorAlert error={save.error} />
      <Field
        label="Gestundet bis"
        type="date"
        min={today()}
        value={until}
        onChange={(e) => setUntil(e.target.value)}
        error={fieldError(save.error, "until")}
        required
      />
      <TextArea
        label="Grund"
        value={reason}
        onChange={setReason}
        error={fieldError(save.error, "reason")}
        required
        maxLength={500}
      />
      <div className="row">
        <button className="btn" type="button" onClick={onDone}>
          Zurück
        </button>
        <button className="btn primary" type="submit" disabled={save.isPending}>
          Stundung speichern
        </button>
      </div>
    </form>
  );
}
