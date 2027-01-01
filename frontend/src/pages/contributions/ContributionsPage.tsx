import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../../api/client";
import {
  TEMPLATE_FIELDS,
  euroInput,
  formatEuro,
  parseEuro,
  type ContributionMeta,
  type ContributionType,
  type PaymentTerm,
  type TemplatePreview,
  type TextTemplate,
} from "../../api/contributions";
import { useAction } from "../../api/hooks";
import { formatDate } from "../../components/format";
import {
  Alert,
  Dialog,
  ErrorAlert,
  Field,
  Loading,
  SelectField,
  TextArea,
  fieldError,
  useConfirm,
} from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

const TABS = [
  ["pool", "Beiträge und Spenden"],
  ["zahlungsarten", "Zahlungsarten"],
  ["textbausteine", "Textbausteine"],
] as const;
type Tab = (typeof TABS)[number][0];

export const useContributionMeta = () =>
  useQuery({
    queryKey: ["contribution-meta"],
    queryFn: () => api.get<ContributionMeta>("/contributions/meta"),
  });
export const usePaymentTerms = () =>
  useQuery({
    queryKey: ["payment-terms"],
    queryFn: () => api.get<PaymentTerm[]>("/contributions/payment-terms"),
  });
export const useTextTemplates = () =>
  useQuery({
    queryKey: ["text-templates"],
    queryFn: () => api.get<TextTemplate[]>("/contributions/text-templates"),
  });
export const useContributionTypes = (enabled = true) =>
  useQuery({
    queryKey: ["contribution-types"],
    queryFn: () => api.get<ContributionType[]>("/contributions/types"),
    enabled,
  });

export function ContributionsPage() {
  const [tab, setTab] = useState<Tab>("pool");
  const meta = useContributionMeta();
  if (meta.isLoading) return <Loading />;
  if (meta.error) return <ErrorAlert error={meta.error} />;
  const m = meta.data!;
  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Beiträge und Spenden</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Frei erweiterbarer Pool mit Betrag je Eintrag. Den Mitgliedern ordnen Sie Einträge in der
            Mitgliedsmaske unter „Beiträge &amp; Spenden“ zu, mit zuzüglichem Betrag, Intervall und Datum der
            nächsten Rechnung.
          </p>
        </div>
      </div>
      <nav className="tabs" aria-label="Bereiche">
        {TABS.map(([k, label]) => (
          <button
            key={k}
            type="button"
            className={tab === k ? "active" : undefined}
            aria-current={tab === k ? "page" : undefined}
            onClick={() => setTab(k)}
          >
            {label}
          </button>
        ))}
      </nav>
      {tab === "pool" && <Pool meta={m} />}
      {tab === "zahlungsarten" && <PaymentTerms meta={m} />}
      {tab === "textbausteine" && <TextTemplates meta={m} />}
    </>
  );
}

// ----------------------------------------------------------------------------------------------- Pool

interface TypeForm {
  name: string;
  kind: string;
  description: string;
  default_interval: string;
  exclusive_group: string;
  default_payment_term_id: string;
  default_text_template_id: string;
  active: boolean;
  billing_basis: string;
  proration: string;
  free_last_months: string;
  prorate_additional: boolean;
  portal_offered: boolean;
  portal_proof: boolean;
  amount: string;
  valid_from: string;
}

const MONTHS = [
  "Januar",
  "Februar",
  "März",
  "April",
  "Mai",
  "Juni",
  "Juli",
  "August",
  "September",
  "Oktober",
  "November",
  "Dezember",
];

const today = () => new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Berlin" });

function toTypeForm(t?: ContributionType): TypeForm {
  return {
    name: t?.name ?? "",
    kind: t?.kind ?? "contribution",
    description: t?.description ?? "",
    default_interval: t?.default_interval ?? "yearly",
    exclusive_group: t?.exclusive_group ?? "",
    default_payment_term_id: t?.default_payment_term_id ?? "",
    default_text_template_id: t?.default_text_template_id ?? "",
    active: t?.active ?? true,
    billing_basis: t?.billing_basis ?? "individual",
    proration: t?.proration ?? "none",
    free_last_months: t?.free_last_months ? String(t.free_last_months) : "",
    prorate_additional: t?.prorate_additional ?? true,
    portal_offered: t?.portal_offered ?? false,
    portal_proof: t?.portal_proof ?? false,
    amount: "",
    valid_from: today(),
  };
}

function Pool({ meta }: { meta: ContributionMeta }) {
  const types = useContributionTypes();
  const terms = usePaymentTerms();
  const templates = useTextTemplates();
  const [editing, setEditing] = useState<ContributionType | "new" | null>(null);
  const [rateFor, setRateFor] = useState<ContributionType | null>(null);
  const { confirm, element: confirmDialog } = useConfirm();
  const remove = useAction((id: string) => api.del(`/contributions/types/${id}`), [["contribution-types"]]);
  const removeRate = useAction(
    ({ t, rate }: { t: string; rate: string }) => api.del(`/contributions/types/${t}/rates/${rate}`),
    [["contribution-types"]],
  );

  if (types.isLoading) return <Loading />;
  return (
    <div className="card">
      {confirmDialog}
      <div className="row space-between">
        <h2>Pool</h2>
        {meta.can_write && (
          <button className="btn primary" type="button" onClick={() => setEditing("new")}>
            Neuer Eintrag
          </button>
        )}
      </div>
      <ErrorAlert error={types.error ?? remove.error ?? removeRate.error} />
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Bezeichnung</th>
              <th>Art</th>
              <th>Betrag heute</th>
              <th>Künftiger Betrag</th>
              <th>Intervall</th>
              <th>Abrechnung</th>
              <th>Gruppe</th>
              <th>Zugeordnet</th>
              <th>Status</th>
              {meta.can_write && <th>Aktionen</th>}
            </tr>
          </thead>
          <tbody>
            {types.data?.map((t) => (
              <tr key={t.id}>
                <td>
                  <strong>{t.name}</strong>
                  {t.description && <div className="small muted">{t.description}</div>}
                </td>
                <td>{meta.kinds[t.kind] ?? t.kind}</td>
                <td>{formatEuro(t.current_amount)}</td>
                <td>
                  {t.next_rate ? (
                    <>
                      {formatEuro(t.next_rate.amount)} ab {formatDate(t.next_rate.valid_from)}
                    </>
                  ) : (
                    "–"
                  )}
                </td>
                <td>{meta.intervals[t.default_interval] ?? t.default_interval}</td>
                <td>
                  {meta.billing_bases[t.billing_basis] ?? t.billing_basis}
                  {t.billing_basis === "fiscal_year" && (
                    <div className="small muted">
                      Eintritt: {meta.prorations[t.proration] ?? t.proration}
                      {t.free_last_months ? `; letzte ${t.free_last_months} Monate beitragsfrei` : ""}
                    </div>
                  )}
                </td>
                <td>{t.exclusive_group ?? "–"}</td>
                <td>{t.assigned_count}</td>
                <td>
                  <span className={`badge ${t.active ? "ok" : ""}`}>
                    {t.active ? "Aktiv" : "Deaktiviert"}
                  </span>
                </td>
                {meta.can_write && (
                  <td className="actions">
                    <button className="btn small" type="button" onClick={() => setEditing(t)}>
                      Bearbeiten
                    </button>
                    <button className="btn small" type="button" onClick={() => setRateFor(t)}>
                      Betrag ändern
                    </button>
                    {t.assigned_count === 0 && (
                      <button
                        className="btn small danger"
                        type="button"
                        onClick={async () => {
                          if (
                            await confirm(
                              `„${t.name}“ löschen? Zugeordnete Einträge lassen sich nur deaktivieren.`,
                            )
                          )
                            remove.mutate(t.id);
                        }}
                      >
                        Löschen
                      </button>
                    )}
                  </td>
                )}
              </tr>
            ))}
            {types.data?.length === 0 && (
              <tr>
                <td colSpan={9} className="muted">
                  Noch keine Einträge. Legen Sie z. B. „Normaltarif“ und „ermäßigt“ an.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {types.data?.some((t) => t.rates.length > 1) && (
        <details>
          <summary>Betragsversionen</summary>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Eintrag</th>
                  <th>Gültig ab</th>
                  <th>Betrag</th>
                  <th>Hinweis</th>
                  {meta.can_write && <th>Aktionen</th>}
                </tr>
              </thead>
              <tbody>
                {types.data.flatMap((t) =>
                  t.rates.map((r) => (
                    <tr key={r.id}>
                      <td>{t.name}</td>
                      <td>{formatDate(r.valid_from)}</td>
                      <td>{formatEuro(r.amount)}</td>
                      <td>{r.note ?? ""}</td>
                      {meta.can_write && (
                        <td className="actions">
                          {r.deletable && (
                            <button
                              className="btn small danger"
                              type="button"
                              onClick={() => removeRate.mutate({ t: t.id, rate: r.id })}
                            >
                              Künftige Version löschen
                            </button>
                          )}
                        </td>
                      )}
                    </tr>
                  )),
                )}
              </tbody>
            </table>
          </div>
        </details>
      )}

      {editing && (
        <TypeDialog
          meta={meta}
          type={editing === "new" ? undefined : editing}
          terms={terms.data ?? []}
          templates={templates.data ?? []}
          onClose={() => setEditing(null)}
        />
      )}
      {rateFor && <RateDialog type={rateFor} onClose={() => setRateFor(null)} />}
    </div>
  );
}

function TypeDialog({
  meta,
  type,
  terms,
  templates,
  onClose,
}: {
  meta: ContributionMeta;
  type?: ContributionType;
  terms: PaymentTerm[];
  templates: TextTemplate[];
  onClose: () => void;
}) {
  const [form, setForm] = useState<TypeForm>(() => toTypeForm(type));
  const save = useAction(
    (body: Record<string, unknown>) =>
      type
        ? api.put<ContributionType>(`/contributions/types/${type.id}`, { ...body, version: type.version })
        : api.post<ContributionType>("/contributions/types", body),
    [["contribution-types"]],
  );
  const err = (n: string) => fieldError(save.error, n);
  const set = (k: keyof TypeForm) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm({ ...form, [k]: e.target.value });
  const fiscal = form.billing_basis === "fiscal_year";
  const fyStart = MONTHS[meta.fiscal_year_start_month - 1];

  async function submit(e: FormEvent) {
    e.preventDefault();
    const body: Record<string, unknown> = {
      name: form.name,
      kind: form.kind,
      description: form.description || null,
      default_interval: form.default_interval,
      exclusive_group: form.exclusive_group || null,
      default_payment_term_id: form.default_payment_term_id || null,
      default_text_template_id: form.default_text_template_id || null,
      active: form.active,
      billing_basis: form.billing_basis,
      proration: fiscal ? form.proration : "none",
      free_last_months: fiscal && form.free_last_months ? Number(form.free_last_months) : null,
      prorate_additional: form.prorate_additional,
      portal_offered: form.kind === "contribution" && form.portal_offered,
      portal_proof: form.kind === "contribution" && form.portal_offered && form.portal_proof,
    };
    if (!type) Object.assign(body, { amount: parseEuro(form.amount), valid_from: form.valid_from });
    if (await save.mutateAsync(body).catch(() => null)) onClose();
  }

  const optional = (items: { id: string; name: string; active: boolean }[], current: string) => [
    { value: "", label: "Standard verwenden" },
    ...items.filter((i) => i.active || i.id === current).map((i) => ({ value: i.id, label: i.name })),
  ];
  return (
    <Dialog
      open
      title={type ? `„${type.name}“ bearbeiten` : "Neuer Eintrag im Pool"}
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button className="btn primary" type="submit" form="type-form" disabled={save.isPending}>
            Speichern
          </button>
        </>
      }
    >
      <form id="type-form" onSubmit={submit} noValidate>
        <ErrorAlert error={save.error} />
        <Field
          label="Bezeichnung"
          value={form.name}
          onChange={set("name")}
          error={err("name")}
          required
          maxLength={100}
        />
        <SelectField
          label="Art"
          value={form.kind}
          onChange={(v) => setForm({ ...form, kind: v })}
          options={Object.entries(meta.kinds).map(([value, label]) => ({ value, label }))}
          error={err("kind")}
        />
        {!type && (
          <div className="grid-2">
            <Field
              label="Betrag in €"
              value={form.amount}
              onChange={set("amount")}
              error={err("amount")}
              inputMode="decimal"
              required
              hint="Bei Spenden ohne festen Betrag 0,00; der persönliche Betrag kommt bei der Zuordnung hinzu."
            />
            <Field
              label="Gültig ab"
              type="date"
              value={form.valid_from}
              onChange={set("valid_from")}
              error={err("valid_from")}
              required
            />
          </div>
        )}
        <SelectField
          label="Intervall (Vorgabe)"
          value={form.default_interval}
          onChange={(v) => setForm({ ...form, default_interval: v })}
          options={Object.entries(meta.intervals).map(([value, label]) => ({ value, label }))}
          error={err("default_interval")}
        />
        <fieldset>
          <legend>Abrechnungszeitraum (laut Satzung)</legend>
          <SelectField
            label="Abrechnung"
            value={form.billing_basis}
            onChange={(v) => setForm({ ...form, billing_basis: v })}
            options={Object.entries(meta.billing_bases).map(([value, label]) => ({ value, label }))}
            error={err("billing_basis")}
            hint={
              fiscal
                ? `Zeiträume folgen dem Geschäftsjahr ab 1. ${fyStart} (sys → Organisation), je nach Intervall als Jahr, Halbjahr, Quartal oder Monat. Einmalige Beträge werden nicht anteilig berechnet.`
                : "Jeder Zeitraum beginnt am Datum „Nächste Rechnung“ und dauert ein Intervall; immer voller Betrag."
            }
          />
          {fiscal && (
            <>
              <SelectField
                label="Unterjähriger Beginn (z. B. Eintritt)"
                value={form.proration}
                onChange={(v) => setForm({ ...form, proration: v })}
                options={Object.entries(meta.prorations).map(([value, label]) => ({ value, label }))}
                error={err("proration")}
                hint="Beginnt ein Zeitraum nicht am Anfang des Geschäftsjahres bzw. Rasterzeitraums, wird er bis zu dessen Ende so berechnet. Beim Austritt gibt es keine Erstattung."
              />
              <SelectField
                label="Beitragsfrei bei Beginn in den letzten Monaten des Geschäftsjahres"
                value={form.free_last_months}
                onChange={(v) => setForm({ ...form, free_last_months: v })}
                options={[
                  { value: "", label: "nein" },
                  ...Array.from({ length: 11 }, (_, i) => ({
                    value: String(i + 1),
                    label: i === 0 ? "im letzten Monat" : `in den letzten ${i + 1} Monaten`,
                  })),
                ]}
                error={err("free_last_months")}
                hint="Z. B. „Bei Eintritt ab 1. Oktober ist das laufende Jahr beitragsfrei“: bei Geschäftsjahr = Kalenderjahr „in den letzten 3 Monaten“."
              />
              <label className="check">
                <input
                  type="checkbox"
                  checked={form.prorate_additional}
                  onChange={(e) => setForm({ ...form, prorate_additional: e.target.checked })}
                />
                <span>Persönlichen zzgl. Betrag ebenfalls anteilig berechnen</span>
              </label>
            </>
          )}
        </fieldset>
        {form.kind === "contribution" && (
          <fieldset>
            <legend>Mitgliederportal</legend>
            <label className="check">
              <input
                type="checkbox"
                checked={form.portal_offered}
                onChange={(e) => setForm({ ...form, portal_offered: e.target.checked })}
              />
              <span>Im Portal anbieten (im Aufnahmeantrag wählbar)</span>
            </label>
            {err("portal_offered") && <span className="error">{err("portal_offered")}</span>}
            <label className="check">
              <input
                type="checkbox"
                checked={form.portal_proof}
                disabled={!form.portal_offered}
                onChange={(e) => setForm({ ...form, portal_proof: e.target.checked })}
              />
              <span>Nachweis im Portal (z. B. bei Ermäßigung; Hochladen als PDF oder Bild möglich)</span>
            </label>
            {err("portal_proof") && <span className="error">{err("portal_proof")}</span>}
          </fieldset>
        )}
        <Field
          label="Ausschlussgruppe"
          value={form.exclusive_group}
          onChange={set("exclusive_group")}
          error={err("exclusive_group")}
          maxLength={50}
          hint="Einträge mit derselben Gruppe (z. B. „Grundbeitrag“ für Normaltarif und ermäßigt) schließen sich zeitlich aus; Überschneidungen nur mit Begründung."
        />
        <SelectField
          label="Zahlungsart (Vorgabe)"
          value={form.default_payment_term_id}
          onChange={(v) => setForm({ ...form, default_payment_term_id: v })}
          options={optional(terms, form.default_payment_term_id)}
          error={err("default_payment_term_id")}
        />
        <SelectField
          label="Textbaustein (Vorgabe)"
          value={form.default_text_template_id}
          onChange={(v) => setForm({ ...form, default_text_template_id: v })}
          options={optional(templates, form.default_text_template_id)}
          error={err("default_text_template_id")}
        />
        <TextArea
          label="Beschreibung"
          value={form.description}
          onChange={(v) => setForm({ ...form, description: v })}
          error={err("description")}
          maxLength={2000}
          hint="Z. B. für wen der Eintrag gilt (Rentner, Schüler, Studenten …)."
        />
        <label className="check">
          <input
            type="checkbox"
            checked={form.active}
            onChange={(e) => setForm({ ...form, active: e.target.checked })}
          />
          <span>Aktiv (deaktivierte Einträge lassen sich nicht neu zuordnen)</span>
        </label>
        {type && (
          <p className="small muted">
            Den Betrag ändern Sie über „Betrag ändern“ ab einem Datum. Bereits gültige Beträge bleiben
            unverändert.
          </p>
        )}
      </form>
    </Dialog>
  );
}

function RateDialog({ type, onClose }: { type: ContributionType; onClose: () => void }) {
  const [form, setForm] = useState({ amount: euroInput(type.current_amount), valid_from: "", note: "" });
  const save = useAction(
    (body: Record<string, unknown>) => api.post(`/contributions/types/${type.id}/rates`, body),
    [["contribution-types"]],
  );
  const err = (n: string) => fieldError(save.error, n);
  async function submit(e: FormEvent) {
    e.preventDefault();
    const body = { amount: parseEuro(form.amount), valid_from: form.valid_from, note: form.note || null };
    if (await save.mutateAsync(body).catch(() => null)) onClose();
  }
  return (
    <Dialog
      open
      title={`Betrag „${type.name}“ ändern`}
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button className="btn primary" type="submit" form="rate-form" disabled={save.isPending}>
            Neuen Betrag speichern
          </button>
        </>
      }
    >
      <form id="rate-form" onSubmit={submit} noValidate>
        <p className="muted">
          Aktueller Betrag: {formatEuro(type.current_amount)}. Der neue Betrag gilt für Rechnungen ab dem
          gewählten Datum; frühere Zeiträume bleiben unverändert (keine rückwirkende Änderung).
        </p>
        <ErrorAlert error={save.error} />
        <div className="grid-2">
          <Field
            label="Neuer Betrag in €"
            value={form.amount}
            onChange={(e) => setForm({ ...form, amount: e.target.value })}
            error={err("amount")}
            inputMode="decimal"
            required
          />
          <Field
            label="Gültig ab"
            type="date"
            min={today()}
            value={form.valid_from}
            onChange={(e) => setForm({ ...form, valid_from: e.target.value })}
            error={err("valid_from")}
            required
          />
        </div>
        <Field
          label="Hinweis (z. B. Beschluss der Mitgliederversammlung)"
          value={form.note}
          onChange={(e) => setForm({ ...form, note: e.target.value })}
          error={err("note")}
          maxLength={500}
        />
      </form>
    </Dialog>
  );
}

// ----------------------------------------------------------------------------------------- Zahlungsarten

function PaymentTerms({ meta }: { meta: ContributionMeta }) {
  const terms = usePaymentTerms();
  const [editing, setEditing] = useState<PaymentTerm | "new" | null>(null);
  const remove = useAction(
    (id: string) => api.del(`/contributions/payment-terms/${id}`),
    [["payment-terms"]],
  );
  if (terms.isLoading) return <Loading />;
  return (
    <div className="card">
      <div className="row space-between">
        <h2>Zahlungsarten</h2>
        {meta.can_write && (
          <button className="btn primary" type="button" onClick={() => setEditing("new")}>
            Neue Zahlungsart
          </button>
        )}
      </div>
      <p className="muted">Die Lastschrift folgt mit der SEPA-Anbindung (Phase 0.4).</p>
      <ErrorAlert error={terms.error ?? remove.error} />
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Bezeichnung</th>
              <th>Zahlungsweise</th>
              <th>Zahlungsziel</th>
              <th>Status</th>
              {meta.can_write && <th>Aktionen</th>}
            </tr>
          </thead>
          <tbody>
            {terms.data?.map((t) => (
              <tr key={t.id}>
                <td>
                  {t.name} {t.is_default && <span className="badge ok">Standard</span>}
                </td>
                <td>{meta.payment_methods[t.method] ?? t.method}</td>
                <td>{t.due_days === 0 ? "sofort" : `${t.due_days} Tage`}</td>
                <td>{t.active ? "Aktiv" : "Deaktiviert"}</td>
                {meta.can_write && (
                  <td className="actions">
                    <button className="btn small" type="button" onClick={() => setEditing(t)}>
                      Bearbeiten
                    </button>
                    <button className="btn small danger" type="button" onClick={() => remove.mutate(t.id)}>
                      Löschen
                    </button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {editing && (
        <PaymentTermDialog
          meta={meta}
          term={editing === "new" ? undefined : editing}
          onClose={() => setEditing(null)}
        />
      )}
    </div>
  );
}

function PaymentTermDialog({
  meta,
  term,
  onClose,
}: {
  meta: ContributionMeta;
  term?: PaymentTerm;
  onClose: () => void;
}) {
  const [form, setForm] = useState({
    name: term?.name ?? "",
    method: term?.method ?? "transfer",
    due_days: String(term?.due_days ?? 30),
    is_default: term?.is_default ?? false,
    active: term?.active ?? true,
  });
  const save = useAction(
    (body: Record<string, unknown>) =>
      term
        ? api.put(`/contributions/payment-terms/${term.id}`, { ...body, version: term.version })
        : api.post("/contributions/payment-terms", body),
    [["payment-terms"]],
  );
  const err = (n: string) => fieldError(save.error, n);
  async function submit(e: FormEvent) {
    e.preventDefault();
    const body = { ...form, due_days: Number(form.due_days) };
    if (await save.mutateAsync(body).catch(() => null)) onClose();
  }
  return (
    <Dialog
      open
      title={term ? "Zahlungsart bearbeiten" : "Neue Zahlungsart"}
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button className="btn primary" type="submit" form="term-form" disabled={save.isPending}>
            Speichern
          </button>
        </>
      }
    >
      <form id="term-form" onSubmit={submit} noValidate>
        <ErrorAlert error={save.error} />
        <Field
          label="Bezeichnung"
          value={form.name}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
          error={err("name")}
          required
          maxLength={100}
        />
        <SelectField
          label="Zahlungsweise"
          value={form.method}
          onChange={(v) => setForm({ ...form, method: v })}
          options={Object.entries(meta.payment_methods).map(([value, label]) => ({ value, label }))}
          error={err("method")}
        />
        <Field
          label="Zahlungsziel in Tagen"
          type="number"
          min={0}
          max={365}
          value={form.due_days}
          onChange={(e) => setForm({ ...form, due_days: e.target.value })}
          error={err("due_days")}
          hint="Fälligkeit = Rechnungsdatum + Zahlungsziel"
        />
        <label className="check">
          <input
            type="checkbox"
            checked={form.is_default}
            onChange={(e) => setForm({ ...form, is_default: e.target.checked })}
          />
          <span>Standard für neue Zuordnungen</span>
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={form.active}
            onChange={(e) => setForm({ ...form, active: e.target.checked })}
          />
          <span>Aktiv</span>
        </label>
      </form>
    </Dialog>
  );
}

// ----------------------------------------------------------------------------------------- Textbausteine

function TextTemplates({ meta }: { meta: ContributionMeta }) {
  const templates = useTextTemplates();
  const [editing, setEditing] = useState<TextTemplate | "new" | null>(null);
  const remove = useAction(
    (id: string) => api.del(`/contributions/text-templates/${id}`),
    [["text-templates"]],
  );
  if (templates.isLoading) return <Loading />;
  return (
    <div className="card">
      <div className="row space-between">
        <h2>Textbausteine</h2>
        {meta.can_write && (
          <button className="btn primary" type="button" onClick={() => setEditing("new")}>
            Neuer Textbaustein
          </button>
        )}
      </div>
      <p className="muted">
        Texte für Beitragsrechnungen. Platzhalter in geschweiften Klammern, z. B. {"{name}"}, werden beim
        Erzeugen ersetzt. Andere Ausdrücke sind nicht möglich.
      </p>
      <ErrorAlert error={templates.error ?? remove.error} />
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Titel</th>
              <th>Hinweise</th>
              <th>Status</th>
              {meta.can_write && <th>Aktionen</th>}
            </tr>
          </thead>
          <tbody>
            {templates.data?.map((t) => (
              <tr key={t.id}>
                <td>
                  {t.name} {t.is_default && <span className="badge ok">Standard</span>}
                </td>
                <td>{t.title}</td>
                <td>{t.problems.map((p) => p.message).join("; ") || "–"}</td>
                <td>{t.active ? "Aktiv" : "Deaktiviert"}</td>
                {meta.can_write && (
                  <td className="actions">
                    <button className="btn small" type="button" onClick={() => setEditing(t)}>
                      Bearbeiten
                    </button>
                    <button className="btn small danger" type="button" onClick={() => remove.mutate(t.id)}>
                      Löschen
                    </button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {editing && (
        <TemplateDialog
          meta={meta}
          tpl={editing === "new" ? undefined : editing}
          onClose={() => setEditing(null)}
        />
      )}
    </div>
  );
}

function TemplateDialog({
  meta,
  tpl,
  onClose,
}: {
  meta: ContributionMeta;
  tpl?: TextTemplate;
  onClose: () => void;
}) {
  const [form, setForm] = useState({
    name: tpl?.name ?? "",
    title: tpl?.title ?? "Mitgliedsbeitrag",
    line_label: tpl?.line_label ?? "{tarif} für den Zeitraum {zeitraum_von} bis {zeitraum_bis}",
    intro: tpl?.intro ?? "",
    closing: tpl?.closing ?? "",
    payment_note: tpl?.payment_note ?? "",
    is_default: tpl?.is_default ?? false,
    active: tpl?.active ?? true,
  });
  const save = useAction(
    (body: Record<string, unknown>) =>
      tpl
        ? api.put(`/contributions/text-templates/${tpl.id}`, { ...body, version: tpl.version })
        : api.post("/contributions/text-templates", body),
    [["text-templates"]],
  );
  const preview = useAction(
    (body: Record<string, unknown>) =>
      api.post<TemplatePreview>("/contributions/text-templates/preview", body),
    [],
  );
  const err = (n: string) => fieldError(save.error, n);
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (await save.mutateAsync(form).catch(() => null)) onClose();
  }
  const p = preview.data;
  return (
    <Dialog
      open
      title={tpl ? "Textbaustein bearbeiten" : "Neuer Textbaustein"}
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button className="btn" type="button" onClick={() => preview.mutate(form)}>
            Vorschau
          </button>
          <button className="btn primary" type="submit" form="tpl-form" disabled={save.isPending}>
            Speichern
          </button>
        </>
      }
    >
      <form id="tpl-form" onSubmit={submit} noValidate>
        <ErrorAlert error={save.error ?? preview.error} />
        <Field
          label="Name"
          value={form.name}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
          error={err("name")}
          required
          maxLength={100}
        />
        {TEMPLATE_FIELDS.map(([k, label]) =>
          k === "title" || k === "line_label" ? (
            <Field
              key={k}
              label={label}
              value={form[k]}
              onChange={(e) => setForm({ ...form, [k]: e.target.value })}
              error={err(k)}
              required
              maxLength={k === "title" ? 200 : 300}
            />
          ) : (
            <TextArea
              key={k}
              label={label}
              value={form[k]}
              onChange={(v) => setForm({ ...form, [k]: v })}
              error={err(k)}
              maxLength={5000}
            />
          ),
        )}
        <label className="check">
          <input
            type="checkbox"
            checked={form.is_default}
            onChange={(e) => setForm({ ...form, is_default: e.target.checked })}
          />
          <span>Standard für neue Zuordnungen</span>
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={form.active}
            onChange={(e) => setForm({ ...form, active: e.target.checked })}
          />
          <span>Aktiv</span>
        </label>
        <details>
          <summary>Verfügbare Platzhalter</summary>
          <ul className="small">
            {meta.placeholders.map((ph) => (
              <li key={ph.name}>
                <code>{`{${ph.name}}`}</code> – {ph.description}
                {!ph.available && " (noch ohne Wert)"}
              </li>
            ))}
          </ul>
        </details>
      </form>
      {p && (
        <section aria-label="Vorschau mit Beispielwerten" className="card">
          <p className="small muted">Vorschau mit erfundenen Beispielwerten</p>
          {p.problems.map((pr, i) => (
            <Alert key={i} kind={pr.severity === "error" ? "error" : "warn"}>
              {pr.message}
            </Alert>
          ))}
          <h3>{p.title}</h3>
          <p className="pre-line">{p.intro}</p>
          <p>
            <strong>{p.line_label}</strong>
          </p>
          <p className="pre-line">{p.payment_note}</p>
          <p className="pre-line">{p.closing}</p>
        </section>
      )}
    </Dialog>
  );
}
