import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  FOUR_EYES_HINT,
  INVOICE_BADGE,
  cancellationPdfUrl,
  EINVOICE_LABELS,
  einvoiceReportUrl,
  einvoiceUrl,
  invoicePdfUrl,
  isRevenue,
  type BillingIssue,
  type BulkApproveResult,
  type BulkFinalizeResult,
  type BillingMeta,
  type DueInfo,
  type GenerateResult,
  type Invoice,
  type InvoicePage,
} from "../../api/billing";
import { api } from "../../api/client";
import { formatEuro } from "../../api/contributions";
import { paymentBadge, paymentLabel } from "../../api/finance";
import { useAction } from "../../api/hooks";
import { rateLabel } from "../../api/revenues";
import { useAuth } from "../../auth/AuthContext";
import { formatDate } from "../../components/format";
import { Alert, Dialog, ErrorAlert, Loading, TextArea, fieldError, useConfirm } from "../../components/ui";
import {
  DeliveryNote,
  PENDING_POLL_MS,
  SendButtons,
  SendCard,
  SendDialog,
  hasPending,
  type SendTarget,
} from "./Delivery";
import { RevenueInvoiceDialog } from "./RevenueInvoice";
import { HelpLink } from "../../components/help/HelpLink";

const FILTERS = [
  ["draft", "Entwürfe"],
  ["approved", "Freigegeben"],
  ["finalized", "Festgeschrieben"],
  ["unsent", "Zu versenden"],
  ["cancelled", "Storniert"],
  ["discarded", "Verworfen"],
  ["all", "Alle"],
] as const;
type Filter = (typeof FILTERS)[number][0];
const DOCUMENT_TYPES = [
  ["", "Alle Dokumenttypen"],
  ["contribution_invoice", "Beitragsrechnungen"],
  ["invoice", "Rechnungen über Erlöse"],
] as const;
const PAGE_SIZE = 50;
export const INVALIDATE = [
  ["billing-invoices"],
  ["billing-due"],
  ["billing-counts"],
  ["billing-meta"],
  ["billing-send-preview"],
  ["billing-print-list"],
  ["member-invoices"],
  ["member-contributions"],
  ["revenue-items"],
];

export const useBillingMeta = (enabled = true) =>
  useQuery({
    queryKey: ["billing-meta"],
    queryFn: () => api.get<BillingMeta>("/billing/meta"),
    enabled,
    // solange Versände im Hintergrund vorbereitet werden, den Stand nachladen
    refetchInterval: (q) => (q.state.data?.deliveries_pending ? PENDING_POLL_MS : false),
  });

/** Aktionen je Rechnung (Neu berechnen, Freigeben, Freigabe zurücknehmen, Festschreiben) – auch im
 * Mitgliederreiter. Verwerfen und Stornieren laufen über eigene Dialoge mit Grund. */
export function useInvoiceActions() {
  const call = (path: string) => (inv: Invoice) =>
    api.post<Invoice>(`/billing/invoices/${inv.id}/${path}`, { version: inv.version });
  const recalculate = useAction(call("recalculate"), INVALIDATE);
  const approve = useAction(call("approve"), INVALIDATE);
  const revoke = useAction(call("revoke"), INVALIDATE);
  const finalize = useAction(call("finalize"), INVALIDATE);
  const { confirm, element: confirmElement } = useConfirm();
  const error = recalculate.error ?? approve.error ?? revoke.error ?? finalize.error;
  return { recalculate, approve, revoke, finalize, confirm, confirmElement, error };
}

const FINALIZE_TEXT =
  "Festschreiben vergibt die Rechnungsnummer und setzt das Rechnungsdatum auf heute. Danach lässt sich die " +
  "Rechnung nicht mehr ändern oder verwerfen, sondern nur noch stornieren.";

export function BillingPage() {
  const meta = useBillingMeta();
  const { can } = useAuth();
  const [creating, setCreating] = useState(false);
  if (meta.isLoading) return <Loading />;
  if (meta.error) return <ErrorAlert error={meta.error} />;
  const m = meta.data!;
  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Rechnungen</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Die nächste Rechnung jeder Beitragszuordnung entsteht am Datum „Nächste Rechnung“ automatisch als
            Entwurf (täglicher Lauf). Prüfen Sie die Entwürfe, geben Sie sie frei und schreiben Sie sie fest:
            Erst dann erhält die Rechnung ihre Nummer und ist unveränderlich. Korrekturen danach nur per
            Storno. Festgeschriebene Rechnungen versenden Sie danach per E-Mail mit PDF; wer keine gültige
            E-Mail-Adresse hat, kommt auf die Druckliste für den Postversand.
          </p>
          <p className="muted">
            Rechnungen über Erlöse (z. B. Vermietung, Kurse, Sponsoring) legen Sie mit „Neue Rechnung“ von
            Hand an; sie durchlaufen denselben Weg.
          </p>
        </div>
        {m.can_prepare && can("revenues.write|billing.prepare") && (
          <button className="btn primary" type="button" onClick={() => setCreating(true)}>
            Neue Rechnung
          </button>
        )}
      </div>
      {creating && (
        <RevenueInvoiceDialog invoice={null} onClose={() => setCreating(false)} invalidate={INVALIDATE} />
      )}
      {m.can_approve && m.finalize_problems.length > 0 && (
        <Alert kind="info">Festschreiben ist noch nicht möglich: {m.finalize_problems.join(" ")}</Alert>
      )}
      <DueCard meta={m} />
      {m.can_send && <SendCard meta={m} />}
      <InvoiceList meta={m} />
    </>
  );
}

// ----------------------------------------------------------------------------------------------- Fällige

function DueCard({ meta }: { meta: BillingMeta }) {
  const due = useQuery({ queryKey: ["billing-due"], queryFn: () => api.get<DueInfo>("/billing/due") });
  const counts = useQuery({
    queryKey: ["billing-counts"],
    queryFn: async () => {
      const [draft, approved] = await Promise.all(
        ["draft", "approved"].map((s) => api.get<InvoicePage>(`/billing/invoices?status=${s}&page_size=1`)),
      );
      return { draft: draft!, approved: approved! };
    },
  });
  const [result, setResult] = useState<GenerateResult | null>(null);
  const generate = useAction(() => api.post<GenerateResult>("/billing/generate", {}), INVALIDATE);

  if (due.isLoading || counts.isLoading) return <Loading />;
  const d = due.data;
  return (
    <section className="card" aria-labelledby="due-title">
      <div className="row space-between">
        <h2 id="due-title">Stand</h2>
        {meta.can_prepare && (
          <button
            className="btn primary"
            type="button"
            disabled={generate.isPending || !d || d.due_count + d.free_count + d.before_start_count === 0}
            onClick={async () => setResult(await generate.mutateAsync(undefined).catch(() => null))}
          >
            Fällige jetzt erzeugen
          </button>
        )}
      </div>
      <ErrorAlert error={due.error ?? counts.error ?? generate.error} />
      {result && (
        <Alert kind={result.created ? "ok" : "info"}>
          {result.created === 1 ? "1 Entwurf erzeugt." : `${result.created} Entwürfe erzeugt.`}
          {result.free_periods > 0 &&
            ` ${result.free_periods} beitragsfreie Zeiträume ohne Rechnung übersprungen.`}
          {result.before_start > 0 &&
            ` ${result.before_start} Zeiträume vor dem Abrechnungsbeginn ohne Rechnung übersprungen.`}
          {result.issues.length > 0 && ` ${result.issues.length} Fälle zur Prüfung, siehe unten.`}
        </Alert>
      )}
      <div className="stat-grid">
        <div className="stat">
          <span className="stat-value">{counts.data?.draft.total_count ?? "–"}</span>
          <span className="stat-label">Entwürfe ({formatEuro(counts.data?.draft.sum_total)})</span>
        </div>
        <div className="stat">
          <span className="stat-value">{counts.data?.approved.total_count ?? "–"}</span>
          <span className="stat-label">Freigegeben ({formatEuro(counts.data?.approved.sum_total)})</span>
        </div>
        <div className="stat">
          <span className="stat-value">{d?.due_count ?? "–"}</span>
          <span className="stat-label">Heute fällig, noch nicht erzeugt ({formatEuro(d?.due_sum)})</span>
          {d && d.free_count > 0 && (
            <span className="small muted">
              dazu {d.free_count} beitragsfreie Zeiträume, für die keine Rechnung entsteht
            </span>
          )}
          {d && d.before_start_count > 0 && (
            <span className="small muted">
              dazu {d.before_start_count} Zeiträume vor dem Abrechnungsbeginn {formatDate(d.billing_start)}{" "}
              (Altbestand aus WISO), für die keine Rechnung entsteht
            </span>
          )}
        </div>
        <div className={`stat${d && d.issues.length ? " warn" : ""}`}>
          <span className="stat-value">{d?.issues.length ?? "–"}</span>
          <span className="stat-label">Fälle zur Prüfung</span>
        </div>
      </div>
      {d && d.issues.length > 0 && <IssueTable meta={meta} issues={d.issues} />}
    </section>
  );
}

function IssueTable({ meta, issues }: { meta: BillingMeta; issues: BillingIssue[] }) {
  return (
    <>
      <h3>Fälle zur Prüfung</h3>
      <p className="small muted">
        Für diese Zuordnungen entsteht kein Entwurf, bis der Fall geklärt ist; „Nächste Rechnung“ bleibt
        stehen. Korrigieren Sie die Zuordnung in der Mitgliedsmaske unter „Beiträge &amp; Spenden“.
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Mitglied</th>
              <th>Beitrag/Spende</th>
              <th>Zeitraum ab</th>
              <th>Grund</th>
            </tr>
          </thead>
          <tbody>
            {issues.map((i) => (
              <tr key={`${i.assignment_id}-${i.code}`}>
                <td>
                  <Link to={`/mitglieder/${i.contact_id}`}>{i.contact_name}</Link>
                </td>
                <td>{i.contribution_type_name}</td>
                <td>{formatDate(i.period_start)}</td>
                <td>
                  <strong>{meta.issues[i.code] ?? i.code}</strong>
                  <div className="small">{i.message}</div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

// ----------------------------------------------------------------------------------------------- Liste

function InvoiceList({ meta }: { meta: BillingMeta }) {
  const [filter, setFilter] = useState<Filter>("draft");
  const [docType, setDocType] = useState("");
  const [editing, setEditing] = useState<Invoice | null>(null);
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [discarding, setDiscarding] = useState<Invoice | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const params = new URLSearchParams({
    status: filter === "unsent" ? "all" : filter,
    page: String(page),
    page_size: String(PAGE_SIZE),
  });
  if (filter === "unsent") params.set("unsent", "true");
  if (q.trim()) params.set("q", q.trim());
  if (docType) params.set("document_type", docType);
  const list = useQuery({
    queryKey: ["billing-invoices", filter, docType, q.trim(), page],
    queryFn: () => api.get<InvoicePage>(`/billing/invoices?${params}`),
    refetchInterval: (query) => (hasPending(query.state.data?.items) ? PENDING_POLL_MS : false),
  });
  const [cancelling, setCancelling] = useState<Invoice | null>(null);
  const [sending, setSending] = useState<SendTarget | null>(null);
  const actions = useInvoiceActions();
  const ids = (items: Invoice[]) => ({ items: items.map((i) => ({ id: i.id, version: i.version })) });
  const bulk = useAction(
    (items: Invoice[]) => api.post<BulkApproveResult>("/billing/invoices/approve", ids(items)),
    INVALIDATE,
  );
  const bulkFinalize = useAction(
    (items: Invoice[]) => api.post<BulkFinalizeResult>("/billing/invoices/finalize", ids(items)),
    INVALIDATE,
  );
  const items = list.data?.items ?? [];
  const selectable = !meta.can_approve
    ? []
    : filter === "draft"
      ? items.filter((i) => i.status === "draft" && !i.approval_blocked)
      : filter === "approved" && meta.finalize_problems.length === 0
        ? items.filter((i) => i.status === "approved")
        : [];
  const chosen = selectable.filter((i) => selected.has(i.id));
  const pages = Math.max(1, Math.ceil((list.data?.total_count ?? 0) / PAGE_SIZE));
  const error = list.error ?? bulk.error ?? bulkFinalize.error ?? actions.error;

  function changeFilter(f: Filter) {
    setFilter(f);
    setPage(1);
    setSelected(new Set());
  }
  function toggle(id: string) {
    const next = new Set(selected);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setSelected(next);
  }

  return (
    <section className="card" aria-labelledby="list-title">
      <h2 id="list-title">Rechnungen</h2>
      <nav className="tabs" aria-label="Status">
        {FILTERS.map(([k, label]) => (
          <button
            key={k}
            type="button"
            className={filter === k ? "active" : undefined}
            aria-current={filter === k ? "page" : undefined}
            onClick={() => changeFilter(k)}
          >
            {label}
          </button>
        ))}
      </nav>
      <div className="row space-between">
        <div className="field">
          <label htmlFor="invoice-search">Suche nach Name oder Mitgliedsnummer</label>
          <input
            id="invoice-search"
            type="search"
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setPage(1);
            }}
          />
        </div>
        <div className="field">
          <label htmlFor="invoice-doctype">Dokumenttyp</label>
          <select
            id="invoice-doctype"
            value={docType}
            onChange={(e) => {
              setDocType(e.target.value);
              setPage(1);
              setSelected(new Set());
            }}
          >
            {DOCUMENT_TYPES.map(([v, label]) => (
              <option key={v} value={v}>
                {label}
              </option>
            ))}
          </select>
        </div>
        {meta.can_approve && filter === "draft" && (
          <button
            className="btn primary"
            type="button"
            disabled={chosen.length === 0 || bulk.isPending}
            onClick={async () => {
              const r = await bulk.mutateAsync(chosen).catch(() => null);
              if (r) {
                setSelected(new Set());
                setNotice(
                  `${r.approved} freigegeben` +
                    (r.skipped ? `, ${r.skipped} übersprungen (zwischenzeitlich geändert)` : "") +
                    (r.blocked ? `, ${r.blocked} wegen Vier-Augen-Prinzip nicht freigegeben` : "") +
                    ".",
                );
              }
            }}
          >
            Ausgewählte freigeben ({chosen.length})
          </button>
        )}
        {selectable.length > 0 && filter === "approved" && (
          <button
            className="btn primary"
            type="button"
            disabled={chosen.length === 0 || bulkFinalize.isPending}
            onClick={async () => {
              if (!(await actions.confirm(`${chosen.length} Rechnungen festschreiben? ${FINALIZE_TEXT}`)))
                return;
              const r = await bulkFinalize.mutateAsync(chosen).catch(() => null);
              if (r) {
                setSelected(new Set());
                setNotice(
                  `${r.finalized} festgeschrieben` +
                    (r.numbers.length ? ` (${r.numbers[0]} bis ${r.numbers[r.numbers.length - 1]})` : "") +
                    (r.skipped ? `, ${r.skipped} übersprungen (zwischenzeitlich geändert)` : "") +
                    (r.failed ? `, ${r.failed} nicht festschreibbar: ${r.messages.join("; ")}` : "") +
                    ".",
                );
              }
            }}
          >
            Ausgewählte festschreiben ({chosen.length})
          </button>
        )}
      </div>
      {meta.four_eyes && (
        <p className="small muted">
          Vier-Augen-Prinzip ist eingeschaltet: Wer einen Entwurf erzeugt, neu berechnet oder die zugrunde
          liegende Zuordnung zuletzt geändert hat, kann ihn nicht selbst freigeben.
        </p>
      )}
      <ErrorAlert error={error} />
      {notice && <Alert kind="ok">{notice}</Alert>}
      {list.isLoading ? (
        <Loading />
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                {selectable.length > 0 && (
                  <th>
                    <input
                      type="checkbox"
                      aria-label="Alle Rechnungen dieser Seite auswählen"
                      checked={chosen.length === selectable.length}
                      onChange={(e) =>
                        setSelected(e.target.checked ? new Set(selectable.map((i) => i.id)) : new Set())
                      }
                    />
                  </th>
                )}
                <th>Mitglied / Empfänger</th>
                <th>Beitrag/Spende bzw. Positionen und Zeitraum</th>
                <th>Nummer / Datum / fällig</th>
                <th>Betrag</th>
                <th>Status</th>
                <th>Aktionen</th>
              </tr>
            </thead>
            <tbody>
              {items.map((inv) => (
                <tr key={inv.id}>
                  {selectable.length > 0 && (
                    <td>
                      {selectable.includes(inv) && (
                        <input
                          type="checkbox"
                          aria-label={`Rechnung für ${inv.contact_name} auswählen`}
                          checked={selected.has(inv.id)}
                          onChange={() => toggle(inv.id)}
                        />
                      )}
                    </td>
                  )}
                  <td>
                    <Link to={`/mitglieder/${inv.contact_id}`}>{inv.contact_name}</Link>
                    {inv.recipient_contact_id !== inv.contact_id && (
                      <div className="small">Zahlung durch {inv.recipient_name}</div>
                    )}
                  </td>
                  <td>
                    <InvoiceSubject inv={inv} />
                  </td>
                  <td>
                    <InvoiceNumber inv={inv} />
                  </td>
                  <td>
                    <strong>{formatEuro(inv.total)}</strong>
                    {inv.tax_total !== "0.00" && (
                      <div className="small muted">
                        netto {formatEuro(inv.base_amount)} + USt. {formatEuro(inv.tax_total)}
                      </div>
                    )}
                    {inv.additional_amount !== "0.00" && (
                      <div className="small muted">
                        {formatEuro(inv.base_amount)} + {formatEuro(inv.additional_amount)}
                      </div>
                    )}
                    {inv.share_label && <div className="small muted">{inv.share_label}</div>}
                  </td>
                  <td>
                    <span className={`badge ${INVOICE_BADGE[inv.status]}`}>{meta.statuses[inv.status]}</span>
                    <div className="small muted">{meta.origins[inv.origin] ?? inv.origin}</div>
                    {inv.discard_reason && <div className="small">Grund: {inv.discard_reason}</div>}
                    <CancellationNote inv={inv} />
                    <DeliveryNote inv={inv} meta={meta} />
                    <PaymentNote inv={inv} />
                  </td>
                  <td className="actions">
                    <InvoiceButtons
                      meta={meta}
                      inv={inv}
                      actions={actions}
                      onDiscard={setDiscarding}
                      onCancel={setCancelling}
                      onSend={setSending}
                      onEdit={setEditing}
                    />
                  </td>
                </tr>
              ))}
              {items.length === 0 && (
                <tr>
                  <td colSpan={7} className="muted">
                    Keine Rechnungen in dieser Ansicht.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
      {list.data && list.data.total_count > 0 && (
        <p className="small muted">
          {list.data.total_count === 1 ? "1 Rechnung" : `${list.data.total_count} Rechnungen`}, Summe{" "}
          {formatEuro(list.data.sum_total)}
        </p>
      )}
      {pages > 1 && (
        <nav className="row" aria-label="Seiten">
          <button className="btn small" type="button" disabled={page <= 1} onClick={() => setPage(page - 1)}>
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
      {discarding && <DiscardDialog inv={discarding} onClose={() => setDiscarding(null)} />}
      {cancelling && <CancelDialog inv={cancelling} onClose={() => setCancelling(null)} />}
      {editing && (
        <RevenueInvoiceDialog invoice={editing} onClose={() => setEditing(null)} invalidate={INVALIDATE} />
      )}
      {sending && <SendDialog target={sending} meta={meta} onClose={() => setSending(null)} />}
      {actions.confirmElement}
    </section>
  );
}

/** Zahlungsstand festgeschriebener Rechnungen (0.4.0); Details unter Finanzen → Offene Posten. */
export function PaymentNote({ inv }: { inv: Invoice }) {
  if (!inv.payment_status) return null;
  return (
    <div className="small">
      <span className={`badge ${paymentBadge(inv.payment_status, inv.overdue)}`}>
        {paymentLabel(inv.payment_status, inv.overdue)}
      </span>
      {inv.payment_status === "partial" && <> offen {formatEuro(inv.open_amount)}</>}
    </div>
  );
}

/** Beitrag und Zeitraum bzw. bei Rechnungen über Erlöse die Positionen und das Leistungsdatum. */
export function InvoiceSubject({ inv }: { inv: Invoice }) {
  if (!isRevenue(inv))
    return (
      <>
        {inv.contribution_type_name}
        <div className="small muted">
          {formatDate(inv.period_start)} bis {formatDate(inv.period_end)}
        </div>
      </>
    );
  return (
    <>
      {inv.texts?.subject && <strong>{inv.texts.subject}</strong>}
      <ul className="invoice-lines small">
        {inv.lines.map((l) => (
          <li key={l.position}>
            {l.quantity.replace(/\.?0+$/, "").replace(".", ",")} × {l.label} ({formatEuro(l.net_amount)}{" "}
            netto, {l.tax_category === "S" ? `${rateLabel(l.tax_rate)} USt.` : (l.tax_note ?? "ohne USt.")})
          </li>
        ))}
      </ul>
      <div className="small muted">
        {inv.period_end !== inv.period_start
          ? `Leistungszeitraum ${formatDate(inv.period_start)} bis ${formatDate(inv.period_end)}`
          : `Leistungsdatum ${formatDate(inv.period_start)}`}
      </div>
    </>
  );
}

/** Nummer und Rechnungsdatum der festgeschriebenen Rechnung, sonst das geplante Rechnungsdatum. */
export function InvoiceNumber({ inv }: { inv: Invoice }) {
  if (!inv.number)
    return (
      <>
        {formatDate(inv.invoice_date)}
        <div className="small muted">fällig {formatDate(inv.due_date)}</div>
      </>
    );
  return (
    <>
      <strong>{inv.number}</strong>{" "}
      <a
        className="small"
        href={invoicePdfUrl(inv.id)}
        download
        aria-label={`PDF ${inv.number} herunterladen`}
      >
        PDF
      </a>
      <EInvoiceLinks inv={inv} kind="invoice" number={inv.number} />
      <div className="small muted">
        {inv.document_title} vom {formatDate(inv.issue_date)}, fällig {formatDate(inv.due_date)}
      </div>
    </>
  );
}

/** Geprüfte E-Rechnung und Prüfbericht; beim Festschreiben bzw. Stornieren immer erzeugt, wenn ein Format gewählt ist. */
function EInvoiceLinks({
  inv,
  kind,
  number,
}: {
  inv: Invoice;
  kind: "invoice" | "cancellation";
  number: string;
}) {
  if (!inv.einvoice_format) return null;
  const label = EINVOICE_LABELS[inv.einvoice_format];
  return (
    <>
      {" "}
      <a
        className="small"
        href={einvoiceUrl(inv.id, kind)}
        download
        aria-label={`${label} ${number} herunterladen`}
      >
        {label}
      </a>{" "}
      <a
        className="small"
        href={einvoiceReportUrl(inv.id, kind)}
        download
        aria-label={`Prüfbericht ${number} herunterladen`}
      >
        Prüfbericht
      </a>
    </>
  );
}

export function CancellationNote({ inv }: { inv: Invoice }) {
  if (!inv.cancellation) return null;
  return (
    <div className="small">
      Storno {inv.cancellation.number} vom {formatDate(inv.cancellation.issue_date)}:{" "}
      {inv.cancellation.reason}{" "}
      <a
        href={cancellationPdfUrl(inv.id)}
        download
        aria-label={`PDF ${inv.cancellation.number} herunterladen`}
      >
        PDF
      </a>
      <EInvoiceLinks inv={inv} kind="cancellation" number={inv.cancellation.number} />
    </div>
  );
}

export function InvoiceButtons({
  meta,
  inv,
  actions,
  onDiscard,
  onCancel,
  onSend,
  onEdit,
}: {
  meta: BillingMeta;
  inv: Invoice;
  actions: ReturnType<typeof useInvoiceActions>;
  onDiscard: (inv: Invoice) => void;
  onCancel: (inv: Invoice) => void;
  onSend?: (target: SendTarget) => void;
  /** Rechnung über Erlöse als Entwurf bearbeiten */
  onEdit?: (inv: Invoice) => void;
}) {
  return (
    <>
      {onSend && <SendButtons inv={inv} meta={meta} onSend={onSend} />}
      {meta.can_approve && inv.status === "draft" && !inv.approval_blocked && (
        <button className="btn small primary" type="button" onClick={() => actions.approve.mutate(inv)}>
          Freigeben
        </button>
      )}
      {meta.can_approve && inv.status === "draft" && inv.approval_blocked && (
        <span className="small muted" title={FOUR_EYES_HINT}>
          Freigabe durch andere Person
        </span>
      )}
      {meta.can_prepare && inv.status === "draft" && !isRevenue(inv) && (
        <button className="btn small" type="button" onClick={() => actions.recalculate.mutate(inv)}>
          Neu berechnen
        </button>
      )}
      {meta.can_prepare && inv.status === "draft" && isRevenue(inv) && onEdit && (
        <button className="btn small" type="button" onClick={() => onEdit(inv)}>
          Bearbeiten
        </button>
      )}
      {meta.can_approve && inv.status === "approved" && meta.finalize_problems.length === 0 && (
        <button
          className="btn small primary"
          type="button"
          onClick={async () => {
            if (await actions.confirm(`Rechnung für ${inv.contact_name} festschreiben? ${FINALIZE_TEXT}`))
              actions.finalize.mutate(inv);
          }}
        >
          Festschreiben
        </button>
      )}
      {meta.can_approve && inv.status === "approved" && (
        <button className="btn small" type="button" onClick={() => actions.revoke.mutate(inv)}>
          Freigabe zurücknehmen
        </button>
      )}
      {meta.can_prepare && (inv.status === "draft" || inv.status === "approved") && (
        <button className="btn small danger" type="button" onClick={() => onDiscard(inv)}>
          Verwerfen
        </button>
      )}
      {meta.can_cancel && inv.status === "finalized" && (
        <button className="btn small danger" type="button" onClick={() => onCancel(inv)}>
          Stornieren
        </button>
      )}
    </>
  );
}

function InvoiceSummary({ inv }: { inv: Invoice }) {
  return (
    <p>
      {inv.contact_name}: {inv.texts?.subject || inv.contribution_type_name}, {formatDate(inv.period_start)}
      {inv.period_end !== inv.period_start && <> bis {formatDate(inv.period_end)}</>}, {formatEuro(inv.total)}
    </p>
  );
}

export function DiscardDialog({ inv, onClose }: { inv: Invoice; onClose: () => void }) {
  const [reason, setReason] = useState("");
  const [rebill, setRebill] = useState(false);
  const discard = useAction(
    () => api.post<Invoice>(`/billing/invoices/${inv.id}/discard`, { version: inv.version, reason, rebill }),
    INVALIDATE,
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (await discard.mutateAsync(undefined).catch(() => null)) onClose();
  }
  return (
    <Dialog
      open
      title="Rechnung verwerfen"
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button className="btn danger" type="submit" form="discard-form" disabled={discard.isPending}>
            Verwerfen
          </button>
        </>
      }
    >
      <form id="discard-form" onSubmit={submit} noValidate>
        <InvoiceSummary inv={inv} />
        <ErrorAlert error={discard.error} />
        <TextArea
          label="Grund"
          value={reason}
          onChange={setReason}
          error={fieldError(discard.error, "reason")}
          required
          maxLength={500}
        />
        {!isRevenue(inv) && (
          <label className="check">
            <input type="checkbox" checked={rebill} onChange={(e) => setRebill(e.target.checked)} />
            <span>
              Zeitraum erneut abrechnen („Nächste Rechnung“ wird auf den {formatDate(inv.period_start)}{" "}
              zurückgesetzt; der Entwurf entsteht nach Korrektur der Zuordnung neu)
            </span>
          </label>
        )}
        {fieldError(discard.error, "rebill") && (
          <Alert kind="error">{fieldError(discard.error, "rebill")}</Alert>
        )}
        <p className="small muted">
          Der verworfene Eintrag bleibt mit Grund sichtbar.
          {!isRevenue(inv) && " Ohne erneute Abrechnung bleibt der Zeitraum unberechnet."}
        </p>
      </form>
    </Dialog>
  );
}

export function CancelDialog({ inv, onClose }: { inv: Invoice; onClose: () => void }) {
  const [reason, setReason] = useState("");
  const [rebill, setRebill] = useState(false);
  const cancel = useAction(
    () => api.post<Invoice>(`/billing/invoices/${inv.id}/cancel`, { version: inv.version, reason, rebill }),
    INVALIDATE,
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (await cancel.mutateAsync(undefined).catch(() => null)) onClose();
  }
  return (
    <Dialog
      open
      title={`Rechnung ${inv.number ?? ""} stornieren`}
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button className="btn danger" type="submit" form="cancel-form" disabled={cancel.isPending}>
            Stornieren
          </button>
        </>
      }
    >
      <form id="cancel-form" onSubmit={submit} noValidate>
        <InvoiceSummary inv={inv} />
        <ErrorAlert error={cancel.error} />
        <TextArea
          label="Grund"
          value={reason}
          onChange={setReason}
          error={fieldError(cancel.error, "reason")}
          required
          maxLength={500}
        />
        <label className="check">
          <input type="checkbox" checked={rebill} onChange={(e) => setRebill(e.target.checked)} />
          <span>
            {isRevenue(inv) ? (
              "Korrekturentwurf anlegen (Kopie der Rechnung als neuer Entwurf zum Bearbeiten)"
            ) : (
              <>
                Zeitraum erneut abrechnen („Nächste Rechnung“ wird auf den {formatDate(inv.period_start)}{" "}
                zurückgesetzt; ein neuer Entwurf entsteht beim nächsten Lauf)
              </>
            )}
          </span>
        </label>
        {fieldError(cancel.error, "rebill") && (
          <Alert kind="error">{fieldError(cancel.error, "rebill")}</Alert>
        )}
        <p className="small muted">
          Das Storno erhält eine eigene Nummer und verweist auf die Rechnung. Die Rechnung selbst bleibt
          unverändert erhalten und wird als „storniert“ geführt.
        </p>
      </form>
    </Dialog>
  );
}
