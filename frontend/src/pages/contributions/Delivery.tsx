/** Versand festgeschriebener Rechnungen und Stornos (0.3.4, Festlegung B-13): E-Mail mit PDF, ohne gültige
 * E-Mail-Adresse Druckliste für den Postversand. */
import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  DELIVERY_BADGE,
  type BillingMeta,
  type BulkSendResult,
  type Delivery,
  type Invoice,
  type SendPreview,
} from "../../api/billing";
import { api } from "../../api/client";
import { useAction } from "../../api/hooks";
import { formatDate } from "../../components/format";
import { Alert, Dialog, ErrorAlert, Loading, useConfirm } from "../../components/ui";

export const DELIVERY_INVALIDATE = [
  ["billing-invoices"],
  ["billing-meta"],
  ["billing-send-preview"],
  ["billing-print-list"],
  ["member-invoices"],
];

const KIND_LABEL = { invoice: "Rechnung", cancellation: "Storno" } as const;

/** Zeit, nach der eine laufende Vorbereitung erneut abgefragt wird */
export const PENDING_POLL_MS = 3000;

export const hasPending = (items: Invoice[] | undefined) =>
  !!items?.some((i) => i.deliveries.some((d) => d.state === "pending"));

function previewText(p: SendPreview): string {
  const parts = [`${p.email} per E-Mail`, `${p.print} über die Druckliste`];
  const why = [
    p.no_email ? `${p.no_email} ohne E-Mail-Adresse` : "",
    p.invalid_email ? `${p.invalid_email} mit ungültiger E-Mail-Adresse` : "",
  ].filter(Boolean);
  return (
    parts.join(", ") +
    (why.length ? ` (${why.join(", ")})` : "") +
    (p.cancellations ? `; darunter ${p.cancellations} Stornos` : "")
  );
}

/** Übersicht „Noch zu versenden“ mit Sammelversand. */
export function SendCard({ meta }: { meta: BillingMeta }) {
  const preview = useQuery({
    queryKey: ["billing-send-preview"],
    queryFn: () => api.post<SendPreview>("/billing/delivery/preview", {}),
  });
  const [result, setResult] = useState<BulkSendResult | null>(null);
  const send = useAction(() => api.post<BulkSendResult>("/billing/delivery/send", {}), DELIVERY_INVALIDATE);
  const { confirm, element } = useConfirm();
  const p = preview.data;
  const blocked = !!p && p.email > 0 && !p.smtp_ready;

  return (
    <section className="card" aria-labelledby="send-title">
      <div className="row space-between">
        <h2 id="send-title">Versand</h2>
        <button
          className="btn primary"
          type="button"
          disabled={!p || p.total === 0 || blocked || send.isPending}
          onClick={async () => {
            if (!p) return;
            const ok = await confirm(
              `${p.total === 1 ? "1 Dokument" : `${p.total} Dokumente`} versenden: ${previewText(p)}? ` +
                "E-Mails gehen mit dem PDF als Anhang hinaus; die übrigen Dokumente kommen auf die Druckliste.",
            );
            if (ok) setResult(await send.mutateAsync(undefined).catch(() => null));
          }}
        >
          Alle noch nicht versendeten versenden
        </button>
      </div>
      {preview.isLoading ? (
        <Loading />
      ) : (
        p && (
          <p>
            {p.total === 0
              ? "Alle festgeschriebenen Rechnungen und Stornos sind versendet."
              : `Noch zu versenden: ${p.total === 1 ? "1 Dokument" : `${p.total} Dokumente`} – ${previewText(p)}.`}
          </p>
        )
      )}
      {blocked && (
        <Alert kind="warn">
          Der E-Mail-Versand ist noch nicht eingerichtet (sys → E-Mail). Bis dahin lassen sich Rechnungen
          einzeln über „Versenden“ → „per Post“ auf die Druckliste setzen.
        </Alert>
      )}
      <ErrorAlert error={preview.error ?? send.error} />
      {result && (
        <Alert kind="ok">
          {result.requested === 1 ? "1 Versand angestoßen" : `${result.requested} Versände angestoßen`}
          {result.skipped ? `, ${result.skipped} übersprungen (zwischenzeitlich geändert)` : ""}. Die PDFs und
          E-Mails werden im Hintergrund vorbereitet.
        </Alert>
      )}
      {meta.deliveries_pending > 0 && (
        <p className="small muted">
          {meta.deliveries_pending === 1
            ? "1 Versand wird gerade vorbereitet."
            : `${meta.deliveries_pending} Versände werden gerade vorbereitet.`}
        </p>
      )}
      {meta.print_open > 0 && (
        <p>
          <Link to="/abrechnung/druckliste">
            Druckliste öffnen ({meta.print_open === 1 ? "1 Eintrag" : `${meta.print_open} Einträge`})
          </Link>
        </p>
      )}
      {element}
    </section>
  );
}

function deliveryText(d: Delivery, meta: BillingMeta): string {
  const state = meta.delivery_states[d.state] ?? d.state;
  const when =
    d.state === "printed" && d.printed_at
      ? ` am ${formatDate(d.printed_at)}`
      : d.processed_at
        ? ` (${formatDate(d.processed_at)})`
        : "";
  const to = d.channel === "email" && d.to_address ? ` an ${d.to_address}` : "";
  const why = d.channel === "print" && d.reason ? ` – ${d.reason}` : "";
  return `${KIND_LABEL[d.kind]}${d.sequence > 1 ? ` (${d.sequence}. Versand)` : ""}: ${state}${to}${when}${why}`;
}

/** Versandstand je Rechnung: letzter Versand je Dokument (Rechnung, Storno). */
export function DeliveryNote({ inv, meta }: { inv: Invoice; meta: BillingMeta }) {
  const latest = (["invoice", "cancellation"] as const)
    .map((k) => inv.deliveries.filter((d) => d.kind === k).at(-1))
    .filter((d): d is Delivery => !!d);
  if (latest.length === 0 && !inv.unsent) return null;
  return (
    <div className="small">
      {latest.map((d) => (
        <div key={d.id}>
          <span className={`badge ${DELIVERY_BADGE[d.state]}`}>
            {meta.delivery_states[d.state] ?? d.state}
          </span>{" "}
          <span className="muted">{deliveryText(d, meta)}</span>
          {d.error && d.state === "failed" && <div>{d.error}</div>}
        </div>
      ))}
      {inv.unsent && (
        <div className="muted">{inv.status === "cancelled" ? "Storno" : "Rechnung"} noch nicht versendet</div>
      )}
    </div>
  );
}

/** Versenden-Knöpfe je Rechnung (Rechnung bzw. Storno; erneut versenden). */
export function SendButtons({
  inv,
  meta,
  onSend,
}: {
  inv: Invoice;
  meta: BillingMeta;
  onSend: (s: SendTarget) => void;
}) {
  if (!meta.can_send) return null;
  const kind = inv.status === "cancelled" ? "cancellation" : inv.status === "finalized" ? "invoice" : null;
  if (!kind) return null;
  const mine = inv.deliveries.filter((d) => d.kind === kind);
  const open = mine.some((d) => d.state === "pending" || d.state === "print_open");
  if (open) return null;
  const counted = mine.some((d) => d.state !== "withdrawn" && d.state !== "failed");
  // Storno nur, wenn die Rechnung hinausgegangen ist (unsent) oder schon ein Storno-Versand besteht
  if (kind === "cancellation" && !inv.unsent && !counted) return null;
  const text =
    kind === "cancellation"
      ? counted
        ? "Storno erneut versenden"
        : "Storno versenden"
      : counted
        ? "Erneut versenden"
        : "Versenden";
  return (
    <button className="btn small" type="button" onClick={() => onSend({ inv, kind, resend: counted })}>
      {text}
    </button>
  );
}

export interface SendTarget {
  inv: Invoice;
  kind: "invoice" | "cancellation";
  resend: boolean;
}

export function SendDialog({
  target,
  meta,
  onClose,
}: {
  target: SendTarget;
  meta: BillingMeta;
  onClose: () => void;
}) {
  const { inv, kind, resend } = target;
  const [channel, setChannel] = useState<"auto" | "print">(meta.smtp_ready ? "auto" : "print");
  const send = useAction(
    () =>
      api.post<Invoice>(`/billing/invoices/${inv.id}/send`, {
        kind,
        resend,
        channel: channel === "print" ? "print" : null,
      }),
    DELIVERY_INVALIDATE,
  );
  const number = kind === "cancellation" ? inv.cancellation?.number : inv.number;
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (await send.mutateAsync(undefined).catch(() => null)) onClose();
  }
  return (
    <Dialog
      open
      title={`${KIND_LABEL[kind]} ${number ?? ""} ${resend ? "erneut versenden" : "versenden"}`}
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button className="btn primary" type="submit" form="send-form" disabled={send.isPending}>
            Versenden
          </button>
        </>
      }
    >
      <form id="send-form" onSubmit={submit} noValidate>
        <p>
          {inv.recipient_name}: {inv.document_title} {inv.number}
        </p>
        <ErrorAlert error={send.error} />
        <fieldset>
          <legend>Versandweg</legend>
          <label className="check">
            <input
              type="radio"
              name="channel"
              checked={channel === "auto"}
              disabled={!meta.smtp_ready}
              onChange={() => setChannel("auto")}
            />
            <span>Per E-Mail mit PDF, ohne gültige E-Mail-Adresse auf die Druckliste</span>
          </label>
          <label className="check">
            <input
              type="radio"
              name="channel"
              checked={channel === "print"}
              onChange={() => setChannel("print")}
            />
            <span>Per Post (auf die Druckliste)</span>
          </label>
        </fieldset>
        {!meta.smtp_ready && (
          <p className="small muted">Der E-Mail-Versand ist nicht eingerichtet (sys → E-Mail).</p>
        )}
        <p className="small muted">
          Die E-Mail-Adresse wird aus den aktuellen Kontaktdaten des Empfängers genommen. Verschickt wird
          immer das archivierte PDF, das auch unter „PDF“ abrufbar ist.
        </p>
      </form>
    </Dialog>
  );
}
