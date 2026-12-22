import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../../api/client";
import {
  STATE_BADGE,
  STATE_LABELS,
  euroInput,
  formatEuro,
  parseEuro,
  type Assignment,
  type AssignmentList,
  type ContributionMeta,
} from "../../api/contributions";
import { BILLING_VIEW, INVOICE_BADGE, type Invoice } from "../../api/billing";
import { useAction } from "../../api/hooks";
import { fullName, type MemberList } from "../../api/members";
import { useAuth } from "../../auth/AuthContext";
import { formatDate } from "../../components/format";
import { Dialog, ErrorAlert, Field, Loading, SelectField, fieldError, useConfirm } from "../../components/ui";
import {
  useContributionMeta,
  useContributionTypes,
  usePaymentTerms,
  useTextTemplates,
} from "./ContributionsPage";
import {
  CancelDialog,
  CancellationNote,
  DiscardDialog,
  INVALIDATE,
  InvoiceButtons,
  PaymentNote,
  InvoiceNumber,
  InvoiceSubject,
  useBillingMeta,
  useInvoiceActions,
} from "./BillingPage";
import { DeliveryNote, PENDING_POLL_MS, SendDialog, hasPending, type SendTarget } from "./Delivery";
import { RevenueInvoiceDialog } from "./RevenueInvoice";

type Mode = { kind: "new" } | { kind: "correct"; a: Assignment } | { kind: "change"; a: Assignment };

/** Reiter „Beiträge & Spenden“ in der Mitgliedsmaske (V-B-02). */
export function MemberContributions({ contactId, archived }: { contactId: string; archived: boolean }) {
  const meta = useContributionMeta();
  const list = useQuery({
    queryKey: ["member-contributions", contactId],
    queryFn: () => api.get<AssignmentList>(`/contributions/members/${contactId}`),
  });
  const [mode, setMode] = useState<Mode | null>(null);
  const [ending, setEnding] = useState<Assignment | null>(null);
  const [showEnded, setShowEnded] = useState(false);
  const { confirm, element: confirmDialog } = useConfirm();
  const remove = useAction(
    (id: string) => api.del(`/contributions/assignments/${id}`),
    [["member-contributions", contactId], ["contribution-types"]],
  );

  if (list.isLoading || meta.isLoading) return <Loading />;
  if (list.error || meta.error) return <ErrorAlert error={list.error ?? meta.error} />;
  const m = meta.data!;
  const canWrite = list.data!.can_write && !archived;
  const items = list.data!.items.filter((a) => showEnded || a.state !== "ended");
  const endedCount = list.data!.items.length - list.data!.items.filter((a) => a.state !== "ended").length;

  return (
    <div className="card">
      {confirmDialog}
      <div className="row space-between">
        <h2>Beiträge &amp; Spenden</h2>
        {canWrite && (
          <button className="btn primary" type="button" onClick={() => setMode({ kind: "new" })}>
            Beitrag oder Spende zuordnen
          </button>
        )}
      </div>
      <p className="muted">
        Betrag = Betrag des Pooleintrags am Rechnungsdatum zuzüglich des persönlichen Betrags. Am Datum
        „Nächste Rechnung“ entsteht die Rechnung automatisch als Entwurf zur Freigabe; danach rückt das Datum
        um ein Intervall weiter.
      </p>
      <ErrorAlert error={remove.error} />
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Beitrag/Spende</th>
              <th>Zeitraum</th>
              <th>Nächste Rechnung</th>
              <th>Zahlung</th>
              {canWrite && <th>Aktionen</th>}
            </tr>
          </thead>
          <tbody>
            {items.map((a) => (
              <tr key={a.id}>
                <td>
                  <strong>{a.contribution_type_name}</strong>
                  <div className="small">
                    {m.kinds[a.kind] ?? a.kind}, {m.intervals[a.interval] ?? a.interval}, zzgl.{" "}
                    {formatEuro(a.additional_amount)}
                  </div>
                  {a.overlap_reason && <div className="small">Überschneidung: {a.overlap_reason}</div>}
                  {a.note && <div className="small muted">{a.note}</div>}
                </td>
                <td>
                  {formatDate(a.valid_from)} – {a.valid_to ? formatDate(a.valid_to) : "offen"}
                  <div>
                    <span className={`badge ${STATE_BADGE[a.state]}`}>{STATE_LABELS[a.state]}</span>
                  </div>
                </td>
                <td>
                  {a.next_invoice ? (
                    <>
                      <strong>{formatDate(a.next_invoice.invoice_date)}</strong>:{" "}
                      {formatEuro(a.next_invoice.total)}
                      <div className="small muted">
                        {formatEuro(a.next_invoice.base_amount)} +{" "}
                        {formatEuro(a.next_invoice.additional_amount)} für{" "}
                        {formatDate(a.next_invoice.period_from)} – {formatDate(a.next_invoice.period_to)}
                        {a.next_invoice.due_date && `, fällig ${formatDate(a.next_invoice.due_date)}`}
                      </div>
                      {a.next_invoice.share_label && (
                        <div className="small">{a.next_invoice.share_label}</div>
                      )}
                      {a.next_invoice.base_amount === null && (
                        <div className="small error">Kein Betrag des Pooleintrags zu diesem Datum</div>
                      )}
                    </>
                  ) : (
                    "–"
                  )}
                </td>
                <td>
                  Durch: {a.payer_name ?? "Mitglied selbst"}
                  <div className="small">
                    {a.payment_term_name ?? "–"} · Text: {a.text_template_name ?? "–"}
                  </div>
                </td>
                {canWrite && (
                  <td className="actions">
                    {a.state !== "ended" && (
                      <>
                        <button
                          className="btn small"
                          type="button"
                          onClick={() => setMode({ kind: "change", a })}
                        >
                          Ändern ab …
                        </button>
                        <button className="btn small" type="button" onClick={() => setEnding(a)}>
                          Beenden
                        </button>
                      </>
                    )}
                    <button
                      className="btn small"
                      type="button"
                      onClick={() => setMode({ kind: "correct", a })}
                    >
                      Korrigieren
                    </button>
                    <button
                      className="btn small danger"
                      type="button"
                      onClick={async () => {
                        if (
                          await confirm(
                            "Zuordnung als Erfassungsfehler löschen? Für ein Ende „Beenden“ verwenden.",
                          )
                        )
                          remove.mutate(a.id);
                      }}
                    >
                      Löschen
                    </button>
                  </td>
                )}
              </tr>
            ))}
            {items.length === 0 && (
              <tr>
                <td colSpan={5} className="muted">
                  Keine Beiträge oder Spenden zugeordnet.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {endedCount > 0 && (
        <label className="check">
          <input type="checkbox" checked={showEnded} onChange={(e) => setShowEnded(e.target.checked)} />
          <span>Beendete Zuordnungen anzeigen ({endedCount})</span>
        </label>
      )}
      {mode && <AssignmentDialog contactId={contactId} meta={m} mode={mode} onClose={() => setMode(null)} />}
      {ending && <EndDialog contactId={contactId} a={ending} onClose={() => setEnding(null)} />}
    </div>
  );
}

/** Rechnungen des Mitglieds, auch solche, die es als Zahler für andere erhält (0.3.1). */
export function MemberInvoices({ contactId }: { contactId: string }) {
  const { can } = useAuth();
  const allowed = can(BILLING_VIEW);
  const meta = useBillingMeta(allowed);
  const list = useQuery({
    queryKey: ["member-invoices", contactId],
    queryFn: () => api.get<Invoice[]>(`/billing/members/${contactId}`),
    enabled: allowed,
    refetchInterval: (q) => (hasPending(q.state.data) ? PENDING_POLL_MS : false),
  });
  const actions = useInvoiceActions();
  const [discarding, setDiscarding] = useState<Invoice | null>(null);
  const [cancelling, setCancelling] = useState<Invoice | null>(null);
  const [sending, setSending] = useState<SendTarget | null>(null);
  const [editing, setEditing] = useState<Invoice | null>(null);
  if (!allowed) return null;
  if (list.isLoading || meta.isLoading) return <Loading />;
  if (list.error || meta.error) return <ErrorAlert error={list.error ?? meta.error} />;
  const m = meta.data!;
  const error = actions.error;
  return (
    <div className="card">
      <h2>Rechnungen</h2>
      <ErrorAlert error={error} />
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Beitrag/Spende bzw. Positionen und Zeitraum</th>
              <th>Nummer / Datum</th>
              <th>Betrag</th>
              <th>Status</th>
              <th>Aktionen</th>
            </tr>
          </thead>
          <tbody>
            {list.data!.map((inv) => (
              <tr key={inv.id}>
                <td>
                  <InvoiceSubject inv={inv} />
                  {inv.contact_id !== contactId && <div className="small">für {inv.contact_name}</div>}
                  {inv.contact_id === contactId && inv.recipient_contact_id !== contactId && (
                    <div className="small">Zahlung durch {inv.recipient_name}</div>
                  )}
                </td>
                <td>
                  <InvoiceNumber inv={inv} />
                </td>
                <td>
                  {formatEuro(inv.total)}
                  {inv.share_label && <div className="small muted">{inv.share_label}</div>}
                </td>
                <td>
                  <span className={`badge ${INVOICE_BADGE[inv.status]}`}>{m.statuses[inv.status]}</span>
                  {inv.discard_reason && <div className="small">Grund: {inv.discard_reason}</div>}
                  <CancellationNote inv={inv} />
                  <DeliveryNote inv={inv} meta={m} />
                  <PaymentNote inv={inv} />
                </td>
                <td className="actions">
                  <InvoiceButtons
                    meta={m}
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
            {list.data!.length === 0 && (
              <tr>
                <td colSpan={5} className="muted">
                  Noch keine Rechnungen.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {discarding && <DiscardDialog inv={discarding} onClose={() => setDiscarding(null)} />}
      {cancelling && <CancelDialog inv={cancelling} onClose={() => setCancelling(null)} />}
      {sending && <SendDialog target={sending} meta={m} onClose={() => setSending(null)} />}
      {editing && (
        <RevenueInvoiceDialog invoice={editing} onClose={() => setEditing(null)} invalidate={INVALIDATE} />
      )}
      {actions.confirmElement}
    </div>
  );
}

interface AForm {
  contribution_type_id: string;
  additional_amount: string;
  interval: string;
  valid_from: string;
  valid_to: string;
  next_invoice_date: string;
  payer_contact_id: string;
  payer_label: string;
  payment_term_id: string;
  text_template_id: string;
  note: string;
  overlap_reason: string;
}

const todayIso = () => new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Berlin" });

function toForm(mode: Mode): AForm {
  const a = mode.kind === "new" ? undefined : mode.a;
  return {
    contribution_type_id: a?.contribution_type_id ?? "",
    additional_amount: euroInput(a?.additional_amount ?? "0.00"),
    interval: a?.interval ?? "",
    valid_from: mode.kind === "change" ? todayIso() : (a?.valid_from ?? todayIso()),
    valid_to: a?.valid_to ?? "",
    next_invoice_date: mode.kind === "change" ? "" : (a?.next_invoice_date ?? ""),
    payer_contact_id: a?.payer_contact_id ?? "",
    payer_label: a?.payer_name ?? "",
    payment_term_id: a?.payment_term_id ?? "",
    text_template_id: a?.text_template_id ?? "",
    note: a?.note ?? "",
    overlap_reason: a?.overlap_reason ?? "",
  };
}

const TITLES = {
  new: "Beitrag oder Spende zuordnen",
  correct: "Zuordnung korrigieren",
  change: "Zuordnung ab einem Datum ändern",
};

function AssignmentDialog({
  contactId,
  meta,
  mode,
  onClose,
}: {
  contactId: string;
  meta: ContributionMeta;
  mode: Mode;
  onClose: () => void;
}) {
  const types = useContributionTypes();
  const terms = usePaymentTerms();
  const templates = useTextTemplates();
  const [form, setForm] = useState<AForm>(() => toForm(mode));
  const save = useAction(
    (body: Record<string, unknown>) => {
      if (mode.kind === "new") return api.post(`/contributions/members/${contactId}`, body);
      const withVersion = { ...body, version: mode.a.version };
      return mode.kind === "change"
        ? api.post(`/contributions/assignments/${mode.a.id}/change`, withVersion)
        : api.put(`/contributions/assignments/${mode.a.id}`, withVersion);
    },
    [["member-contributions", contactId], ["contribution-types"]],
  );
  const err = (n: string) => fieldError(save.error, n);
  const needsReason = !!err("overlap_reason") || !!form.overlap_reason;
  const selectedType = types.data?.find((t) => t.id === form.contribution_type_id);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const body = {
      contribution_type_id: form.contribution_type_id,
      additional_amount: parseEuro(form.additional_amount || "0"),
      interval: form.interval || null,
      valid_from: form.valid_from,
      valid_to: form.valid_to || null,
      next_invoice_date: form.next_invoice_date || null,
      payer_contact_id: form.payer_contact_id || null,
      payment_term_id: form.payment_term_id || null,
      text_template_id: form.text_template_id || null,
      note: form.note || null,
      overlap_reason: form.overlap_reason || null,
    };
    if (await save.mutateAsync(body).catch(() => null)) onClose();
  }

  const typeOptions = [
    { value: "", label: "Bitte wählen" },
    ...(types.data ?? [])
      .filter((t) => t.active || t.id === form.contribution_type_id)
      .map((t) => ({
        value: t.id,
        label: `${t.name} (${formatEuro(t.current_amount)}, ${meta.kinds[t.kind] ?? t.kind})`,
      })),
  ];
  const fromLabel = mode.kind === "change" ? "Neue Angaben gelten ab" : "Beginn";
  return (
    <Dialog
      open
      title={TITLES[mode.kind]}
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button className="btn primary" type="submit" form="assignment-form" disabled={save.isPending}>
            Speichern
          </button>
        </>
      }
    >
      <form id="assignment-form" onSubmit={submit} noValidate>
        {mode.kind === "change" && (
          <p className="muted">
            Die bisherige Zuordnung endet am Vortag und bleibt als früherer Stand erhalten. Für
            Erfassungsfehler „Korrigieren“ verwenden.
          </p>
        )}
        <ErrorAlert error={save.error} />
        <SelectField
          label="Beitrag/Spende aus dem Pool"
          value={form.contribution_type_id}
          onChange={(v) => setForm({ ...form, contribution_type_id: v })}
          options={typeOptions}
          error={err("contribution_type_id")}
          required
        />
        <div className="grid-2">
          <Field
            label="Zzgl. Betrag in €"
            value={form.additional_amount}
            onChange={(e) => setForm({ ...form, additional_amount: e.target.value })}
            error={err("additional_amount")}
            inputMode="decimal"
            hint="Persönlicher Betrag zusätzlich zum Betrag des Pooleintrags"
          />
          <SelectField
            label="Intervall"
            value={form.interval}
            onChange={(v) => setForm({ ...form, interval: v })}
            options={[
              {
                value: "",
                label: `Vorgabe${selectedType ? ` (${meta.intervals[selectedType.default_interval]})` : ""}`,
              },
              ...Object.entries(meta.intervals).map(([value, label]) => ({ value, label })),
            ]}
            error={err("interval")}
          />
        </div>
        <div className="grid-3">
          <Field
            label={fromLabel}
            type="date"
            value={form.valid_from}
            onChange={(e) => setForm({ ...form, valid_from: e.target.value })}
            error={err("valid_from")}
            required
          />
          <Field
            label="Ende (optional)"
            type="date"
            value={form.valid_to}
            onChange={(e) => setForm({ ...form, valid_to: e.target.value })}
            error={err("valid_to")}
          />
          <Field
            label="Nächste Rechnung"
            type="date"
            value={form.next_invoice_date}
            onChange={(e) => setForm({ ...form, next_invoice_date: e.target.value })}
            error={err("next_invoice_date")}
            hint={
              mode.kind === "change"
                ? "Leer: nach dem letzten Zeitraum, den die bisherige Zuordnung abrechnet (frühestens am Datum der Änderung). So wird kein Zeitraum doppelt abgerechnet."
                : "Leer: am Beginn. Der Abrechnungszeitraum beginnt an diesem Datum."
            }
          />
        </div>
        <PayerPicker
          contactId={contactId}
          value={form.payer_contact_id}
          label={form.payer_label}
          error={err("payer_contact_id")}
          onChange={(id, label) => setForm({ ...form, payer_contact_id: id, payer_label: label })}
        />
        <div className="grid-2">
          <SelectField
            label="Zahlungsart"
            value={form.payment_term_id}
            onChange={(v) => setForm({ ...form, payment_term_id: v })}
            options={[
              { value: "", label: "Vorgabe des Eintrags bzw. Standard" },
              ...(terms.data ?? [])
                .filter((t) => t.active || t.id === form.payment_term_id)
                .map((t) => ({ value: t.id, label: t.name })),
            ]}
            error={err("payment_term_id")}
          />
          <SelectField
            label="Textbaustein"
            value={form.text_template_id}
            onChange={(v) => setForm({ ...form, text_template_id: v })}
            options={[
              { value: "", label: "Vorgabe des Eintrags bzw. Standard" },
              ...(templates.data ?? [])
                .filter((t) => t.active || t.id === form.text_template_id)
                .map((t) => ({ value: t.id, label: t.name })),
            ]}
            error={err("text_template_id")}
          />
        </div>
        <Field
          label="Notiz"
          value={form.note}
          onChange={(e) => setForm({ ...form, note: e.target.value })}
          error={err("note")}
          maxLength={500}
        />
        {needsReason && (
          <Field
            label="Begründung für die Überschneidung"
            value={form.overlap_reason}
            onChange={(e) => setForm({ ...form, overlap_reason: e.target.value })}
            error={err("overlap_reason")}
            maxLength={500}
            required
          />
        )}
      </form>
    </Dialog>
  );
}

/** Abweichender Zahler (z. B. ein Elternteil). Sucht in den Kontakten; leer = das Mitglied selbst. */
function PayerPicker({
  contactId,
  value,
  label,
  error,
  onChange,
}: {
  contactId: string;
  value: string;
  label: string;
  error?: string;
  onChange: (id: string, label: string) => void;
}) {
  const [q, setQ] = useState("");
  const search = useQuery({
    queryKey: ["payer-search", q],
    queryFn: () => api.get<MemberList>(`/members?scope=all&page_size=10&q=${encodeURIComponent(q.trim())}`),
    enabled: q.trim().length >= 2,
  });
  const options = (search.data?.items ?? []).filter((c) => c.id !== contactId);
  return (
    <fieldset className="field">
      <legend>Zahlung durch</legend>
      <p className="small">
        {value ? (
          <>
            {label}{" "}
            <button className="btn small link" type="button" onClick={() => onChange("", "")}>
              Entfernen (Mitglied zahlt selbst)
            </button>
          </>
        ) : (
          "Mitglied selbst"
        )}
      </p>
      <Field
        label="Anderen Kontakt suchen (Name oder Nummer)"
        value={q}
        onChange={(e) => setQ(e.target.value)}
        error={error}
      />
      {options.length > 0 && (
        <ul className="small">
          {options.map((c) => (
            <li key={c.id}>
              <button
                className="btn small link"
                type="button"
                onClick={() => {
                  onChange(c.id, `${fullName(c)}${c.number ? ` (${c.number})` : ""}`);
                  setQ("");
                }}
              >
                {fullName(c)}
                {c.number ? ` (${c.number})` : ""}
                {c.city ? `, ${c.city}` : ""}
              </button>
            </li>
          ))}
        </ul>
      )}
    </fieldset>
  );
}

function EndDialog({ contactId, a, onClose }: { contactId: string; a: Assignment; onClose: () => void }) {
  const [end, setEnd] = useState(a.valid_to ?? todayIso());
  const save = useAction(
    (body: Record<string, unknown>) => api.post(`/contributions/assignments/${a.id}/end`, body),
    [["member-contributions", contactId], ["contribution-types"]],
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (await save.mutateAsync({ valid_to: end, version: a.version }).catch(() => null)) onClose();
  }
  return (
    <Dialog
      open
      title={`„${a.contribution_type_name}“ beenden`}
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button className="btn primary" type="submit" form="end-form" disabled={save.isPending}>
            Beenden
          </button>
        </>
      }
    >
      <form id="end-form" onSubmit={submit} noValidate>
        <p className="muted">
          Nach dem letzten Tag entstehen keine weiteren Rechnungen. Liegt „Nächste Rechnung“ danach, entfällt
          sie.
        </p>
        <ErrorAlert error={save.error} />
        <Field
          label="Letzter Tag"
          type="date"
          value={end}
          onChange={(e) => setEnd(e.target.value)}
          error={fieldError(save.error, "valid_to")}
          required
        />
      </form>
    </Dialog>
  );
}
