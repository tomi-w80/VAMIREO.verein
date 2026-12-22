import { useQuery } from "@tanstack/react-query";
import { useId, useState, type FormEvent } from "react";
import type { Invoice } from "../../api/billing";
import { api } from "../../api/client";
import { euroInput, formatEuro, parseEuro, type PaymentTerm } from "../../api/contributions";
import { useAction } from "../../api/hooks";
import type { MemberList, MemberListItem } from "../../api/members";
import {
  DEFAULT_TEXTS,
  UNAVAILABLE_PLACEHOLDERS,
  centsToAmount,
  previewTotals,
  rateLabel,
  type RevenueInvoiceIn,
} from "../../api/revenues";
import { useAuth } from "../../auth/AuthContext";
import { Alert, Dialog, ErrorAlert, Field, SelectField, TextArea, fieldError } from "../../components/ui";
import { useRevenueItems } from "./RevenuesPage";

interface LineForm {
  key: number;
  revenue_item_id: string;
  quantity: string;
  label: string;
  detail: string;
  unit_price: string;
}

const today = () => new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Berlin" });

function contactName(c: {
  kind: string;
  first_name: string | null;
  last_name: string;
  number: string | null;
}) {
  const name = c.kind === "person" ? [c.first_name, c.last_name].filter(Boolean).join(" ") : c.last_name;
  return c.number ? `${name} (${c.number})` : name;
}

/** Rechnung über Erlöse anlegen bzw. als Entwurf bearbeiten (0.3.5, S-2). */
export function RevenueInvoiceDialog({
  invoice,
  onClose,
  invalidate,
}: {
  invoice: Invoice | null;
  onClose: () => void;
  invalidate: string[][];
}) {
  const { can } = useAuth();
  const items = useRevenueItems();
  const terms = useQuery({
    queryKey: ["payment-terms"],
    queryFn: () => api.get<PaymentTerm[]>("/contributions/payment-terms"),
    enabled: can("contributions.read"),
  });
  const [recipient, setRecipient] = useState<{ id: string; label: string } | null>(
    invoice ? { id: invoice.recipient_contact_id, label: invoice.recipient_name } : null,
  );
  const [start, setStart] = useState(invoice?.period_start ?? today());
  const [end, setEnd] = useState(
    invoice && invoice.period_end !== invoice.period_start ? invoice.period_end : "",
  );
  const [termId, setTermId] = useState(invoice?.payment_term_id ?? "");
  const [texts, setTexts] = useState({ ...DEFAULT_TEXTS, ...(invoice?.texts ?? {}) });
  const [nextKey, setNextKey] = useState(1000);
  // E-Rechnung (0.3.8): „default“ = Vorgabe des Empfängers übernehmen (nur bei neuen Entwürfen)
  const [einvoice, setEinvoice] = useState({
    format: invoice ? (invoice.einvoice_format ?? "") : "default",
    reference: invoice?.buyer_reference ?? "",
    email: invoice?.einvoice_email ?? "",
  });
  const [lines, setLines] = useState<LineForm[]>(
    invoice?.lines.map((l, i) => ({
      key: i,
      revenue_item_id: l.revenue_item_id,
      quantity: l.quantity.replace(/\.?0+$/, "").replace(".", ","),
      label: l.label,
      detail: l.detail ?? "",
      unit_price: euroInput(l.unit_price),
    })) ?? [],
  );
  const save = useAction((body: RevenueInvoiceIn) => {
    return invoice
      ? api.put<Invoice>(`/billing/invoices/${invoice.id}`, { ...body, version: invoice.version })
      : api.post<Invoice>("/billing/invoices", body);
  }, invalidate);

  const all = items.data ?? [];
  const selectable = all.filter((i) => i.active || lines.some((l) => l.revenue_item_id === i.id));
  const byId = new Map(all.map((i) => [i.id, i]));

  function addLine(itemId: string) {
    const item = byId.get(itemId);
    if (!item) return;
    setLines([
      ...lines,
      {
        key: nextKey,
        revenue_item_id: item.id,
        quantity: "1",
        label: item.name,
        detail: item.description ?? "",
        unit_price: euroInput(item.unit_price),
      },
    ]);
    setNextKey(nextKey + 1);
  }
  const update = (key: number, patch: Partial<LineForm>) =>
    setLines(lines.map((l) => (l.key === key ? { ...l, ...patch } : l)));

  const preview = previewTotals(
    lines.map((l) => {
      const item = byId.get(l.revenue_item_id);
      return {
        quantity: l.quantity,
        unitPrice: parseEuro(l.unit_price),
        category: item?.tax_category ?? "S",
        rate: item?.tax_rate ?? "0.00",
        note: item?.tax_note ?? null,
      };
    }),
  );

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!recipient) return;
    const body: RevenueInvoiceIn = {
      recipient_contact_id: recipient.id,
      service_start: start,
      service_end: end || null,
      payment_term_id: termId || null,
      ...texts,
      lines: lines.map((l) => ({
        revenue_item_id: l.revenue_item_id,
        quantity: l.quantity.trim().replace(",", "."),
        label: l.label.trim() || null,
        detail: l.detail.trim() || null,
        unit_price: parseEuro(l.unit_price) || null,
      })),
    };
    if (einvoice.format !== "default") {
      body.einvoice_format = (einvoice.format || null) as RevenueInvoiceIn["einvoice_format"];
      body.buyer_reference = einvoice.reference.trim() || null;
      body.einvoice_email = einvoice.email.trim() || null;
    }
    if (await save.mutateAsync(body).catch(() => null)) onClose();
  }

  const err = (k: string) => fieldError(save.error, k);
  return (
    <Dialog
      open
      title={invoice ? "Rechnung über Erlöse bearbeiten" : "Neue Rechnung über Erlöse"}
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button
            className="btn primary"
            type="submit"
            form="revenue-invoice-form"
            disabled={save.isPending || !recipient || lines.length === 0}
          >
            Als Entwurf speichern
          </button>
        </>
      }
    >
      <form id="revenue-invoice-form" onSubmit={submit} noValidate>
        <p className="small muted">
          Die Rechnung entsteht als Entwurf. Danach gilt derselbe Weg wie bei Beitragsrechnungen: freigeben,
          festschreiben (Nummer aus dem Kreis „Rechnung“), versenden; Korrekturen nur per Storno.
        </p>
        <ErrorAlert error={save.error ?? items.error} />
        <RecipientPicker value={recipient} onChange={setRecipient} error={err("recipient_contact_id")} />
        <div className="row">
          <Field
            label="Leistungsdatum bzw. Beginn"
            type="date"
            value={start}
            onChange={(e) => setStart(e.target.value)}
            error={err("service_start")}
            required
          />
          <Field
            label="Ende des Leistungszeitraums (optional)"
            type="date"
            value={end}
            min={start}
            onChange={(e) => setEnd(e.target.value)}
            error={err("service_end")}
          />
        </div>
        {can("contributions.read") && (
          <SelectField
            label="Zahlungsart"
            value={termId}
            onChange={setTermId}
            options={[
              { value: "", label: "Standard-Zahlungsart" },
              ...(terms.data ?? [])
                .filter((t) => t.active || t.id === termId)
                .map((t) => ({ value: t.id, label: `${t.name} (${t.due_days} Tage)` })),
            ]}
            error={err("payment_term_id")}
          />
        )}

        <fieldset className="plain">
          <legend>Positionen</legend>
          {lines.length === 0 && <p className="muted">Noch keine Position. Bitte einen Erlös hinzufügen.</p>}
          {lines.map((l, idx) => {
            const item = byId.get(l.revenue_item_id);
            return (
              <div key={l.key} className="line-box" aria-label={`Position ${idx + 1}`} role="group">
                <div className="row space-between">
                  <strong>
                    Position {idx + 1}: {item?.name ?? "Erlös"}{" "}
                    <span className="small muted">({item?.tax_label})</span>
                  </strong>
                  <button
                    className="btn small danger"
                    type="button"
                    onClick={() => setLines(lines.filter((x) => x.key !== l.key))}
                  >
                    Entfernen
                  </button>
                </div>
                <div className="row">
                  <Field
                    label="Bezeichnung"
                    value={l.label}
                    onChange={(e) => update(l.key, { label: e.target.value })}
                    maxLength={200}
                  />
                  <Field
                    label={`Menge${item?.unit ? ` (${item.unit})` : ""}`}
                    value={l.quantity}
                    onChange={(e) => update(l.key, { quantity: e.target.value })}
                    inputMode="decimal"
                    required
                  />
                  <Field
                    label="Einzelpreis netto in €"
                    value={l.unit_price}
                    onChange={(e) => update(l.key, { unit_price: e.target.value })}
                    inputMode="decimal"
                    required
                  />
                </div>
                <Field
                  label="Beschreibung (optional)"
                  value={l.detail}
                  onChange={(e) => update(l.key, { detail: e.target.value })}
                  maxLength={500}
                />
              </div>
            );
          })}
          <AddLine
            options={selectable.filter((i) => i.active).map((i) => ({ value: i.id, label: i.name }))}
            onAdd={addLine}
          />
          {err("lines") && <Alert kind="error">{err("lines")}</Alert>}
          {all.length === 0 && !items.isLoading && (
            <Alert kind="info">
              Es sind noch keine Erlöse hinterlegt. Bitte zuerst unter Beiträge → Erlöse anlegen.
            </Alert>
          )}
        </fieldset>

        {lines.length > 0 && (
          <div className="totals" aria-live="polite">
            {preview ? (
              <table>
                <tbody>
                  {preview.groups.some((g) => g.category === "S") && (
                    <tr>
                      <td>Summe netto</td>
                      <td className="num">{formatEuro(centsToAmount(preview.net))}</td>
                    </tr>
                  )}
                  {preview.groups
                    .filter((g) => g.category === "S")
                    .map((g) => (
                      <tr key={`${g.rate}`}>
                        <td>
                          zzgl. {rateLabel(g.rate)} USt. auf {formatEuro(centsToAmount(g.net))}
                        </td>
                        <td className="num">{formatEuro(centsToAmount(g.tax))}</td>
                      </tr>
                    ))}
                  <tr>
                    <th>Gesamtbetrag (Vorschau)</th>
                    <th className="num">{formatEuro(centsToAmount(preview.net + preview.tax))}</th>
                  </tr>
                </tbody>
              </table>
            ) : (
              <p className="small muted">
                Bitte Menge und Preis prüfen (Preis mit höchstens zwei Nachkommastellen).
              </p>
            )}
          </div>
        )}

        <h3>Texte</h3>
        <p className="small muted">
          Platzhalter wie {"{name}"}, {"{rechnungsnummer}"}, {"{betrag}"}, {"{faelligkeit}"} oder{" "}
          {"{vereinsname}"} werden beim Festschreiben ersetzt. Nicht verfügbar sind hier{" "}
          {UNAVAILABLE_PLACEHOLDERS.map((p) => `{${p}}`).join(" und ")}.
        </p>
        <Field
          label="Betreff (optional)"
          value={texts.subject}
          onChange={(e) => setTexts({ ...texts, subject: e.target.value })}
          error={err("subject")}
          maxLength={200}
        />
        <TextArea
          label="Einleitung (optional)"
          value={texts.intro}
          onChange={(v) => setTexts({ ...texts, intro: v })}
          error={err("intro")}
          rows={3}
        />
        <TextArea
          label="Zahlungshinweis (optional)"
          value={texts.payment_note}
          onChange={(v) => setTexts({ ...texts, payment_note: v })}
          error={err("payment_note")}
          rows={2}
        />
        <TextArea
          label="Schluss"
          value={texts.closing}
          onChange={(v) => setTexts({ ...texts, closing: v })}
          error={err("closing")}
          rows={2}
        />

        <h3>E-Rechnung</h3>
        <p className="small muted">
          Beim Festschreiben entsteht zusätzlich eine E-Rechnung nach EN 16931. Sie wird mit dem Prüfwerkzeug
          der KoSIT geprüft und archiviert; eine fehlerhafte E-Rechnung wird nicht festgeschrieben.
        </p>
        <SelectField
          label="Format"
          value={einvoice.format}
          onChange={(v) => setEinvoice({ ...einvoice, format: v })}
          error={err("einvoice_format")}
          options={[
            ...(invoice ? [] : [{ value: "default", label: "Vorgabe des Empfängers übernehmen" }]),
            { value: "", label: "Keine E-Rechnung" },
            { value: "xrechnung", label: "XRechnung (XML-Datei)" },
            { value: "zugferd", label: "ZUGFeRD (XML im PDF)" },
          ]}
        />
        {einvoice.format !== "default" && einvoice.format !== "" && (
          <div className="row">
            <Field
              label="Käuferreferenz / Leitweg-ID"
              value={einvoice.reference}
              onChange={(e) => setEinvoice({ ...einvoice, reference: e.target.value })}
              error={err("buyer_reference")}
              hint={einvoice.format === "xrechnung" ? "Bei XRechnung Pflicht." : undefined}
              maxLength={200}
            />
            <Field
              label="E-Mail für die E-Rechnung"
              type="email"
              value={einvoice.email}
              onChange={(e) => setEinvoice({ ...einvoice, email: e.target.value })}
              error={err("einvoice_email")}
              hint="Leer = allgemeine E-Mail-Adresse des Empfängers."
            />
          </div>
        )}
      </form>
    </Dialog>
  );
}

function AddLine({
  options,
  onAdd,
}: {
  options: { value: string; label: string }[];
  onAdd: (id: string) => void;
}) {
  const [choice, setChoice] = useState("");
  return (
    <div className="row">
      <SelectField
        label="Erlös hinzufügen"
        value={choice}
        onChange={setChoice}
        options={[{ value: "", label: "Bitte wählen" }, ...options]}
      />
      <button
        className="btn"
        type="button"
        disabled={!choice}
        onClick={() => {
          onAdd(choice);
          setChoice("");
        }}
      >
        Position hinzufügen
      </button>
    </div>
  );
}

/** Empfänger suchen: Mitglieder und Kontakte (auch Firmen ohne Mitgliedschaft). */
function RecipientPicker({
  value,
  onChange,
  error,
}: {
  value: { id: string; label: string } | null;
  onChange: (v: { id: string; label: string } | null) => void;
  error?: string;
}) {
  const [q, setQ] = useState("");
  const listId = useId();
  const term = q.trim();
  const found = useQuery({
    queryKey: ["recipient-search", term],
    queryFn: () =>
      api.get<MemberList>(`/members?${new URLSearchParams({ q: term, scope: "all", page_size: "10" })}`),
    enabled: term.length >= 2,
  });
  if (value)
    return (
      <div className="field">
        <span className="label">Empfänger</span>
        <div className="row">
          <strong>{value.label}</strong>
          <button className="btn small" type="button" onClick={() => onChange(null)}>
            Anderen Empfänger wählen
          </button>
        </div>
        {error && <span className="error">{error}</span>}
      </div>
    );
  return (
    <div>
      <Field
        label="Empfänger suchen (Name oder Mitgliedsnummer)"
        hint="Mitglieder und Kontakte, auch Firmen ohne Mitgliedschaft"
        type="search"
        value={q}
        onChange={(e) => setQ(e.target.value)}
        error={error}
        aria-controls={listId}
      />
      <ul id={listId} className="plain" aria-label="Suchergebnisse">
        {(found.data?.items ?? []).map((c: MemberListItem) => (
          <li key={c.id}>
            <button
              className="btn small"
              type="button"
              onClick={() => onChange({ id: c.id, label: contactName(c) })}
            >
              {contactName(c)}
            </button>{" "}
            <span className="small muted">
              {[c.street, [c.postal_code, c.city].filter(Boolean).join(" ")].filter(Boolean).join(", ") ||
                "ohne Anschrift"}
              {c.is_member ? "" : " · Kontakt"}
            </span>
          </li>
        ))}
        {term.length >= 2 && found.data?.items.length === 0 && <li className="muted">Keine Treffer.</li>}
      </ul>
    </div>
  );
}
