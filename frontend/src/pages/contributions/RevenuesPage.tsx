import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../../api/client";
import { euroInput, formatEuro, parseEuro } from "../../api/contributions";
import { useAction } from "../../api/hooks";
import {
  TAX_CATEGORY_LABELS,
  type RevenueItem,
  type RevenueItemIn,
  type TaxCategory,
} from "../../api/revenues";
import { useAuth } from "../../auth/AuthContext";
import {
  Alert,
  Dialog,
  ErrorAlert,
  Field,
  Loading,
  SelectField,
  fieldError,
  useConfirm,
} from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

const INVALIDATE = [["revenue-items"]];

export const useRevenueItems = (includeInactive = true) =>
  useQuery({
    queryKey: ["revenue-items", includeInactive],
    queryFn: () => api.get<RevenueItem[]>(`/revenues/items?include_inactive=${includeInactive}`),
  });

/** Erlöse des Vereins (0.3.5, S-2): Bezeichnung, Einzelpreis netto und steuerliche Behandlung. */
export function RevenuesPage() {
  const { can } = useAuth();
  const editable = can("revenues.write");
  const items = useRevenueItems();
  const [editing, setEditing] = useState<RevenueItem | "new" | null>(null);
  const { confirm, element } = useConfirm();
  const remove = useAction(
    (i: RevenueItem) => api.del(`/revenues/items/${i.id}?version=${i.version}`),
    INVALIDATE,
  );
  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Erlöse</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Hinterlegen Sie hier, wofür der Verein Rechnungen stellt, z. B. Vermietung, Kurse oder Sponsoring:
            Bezeichnung, Einzelpreis netto und die steuerliche Behandlung. Die Anwendung entscheidet nichts
            selbst: Steuersatz bzw. Befreiungshinweis erscheinen so auf der Rechnung, wie Sie sie hier
            festlegen. Rechnungen übernehmen die Angaben als Kopie; spätere Änderungen wirken nicht auf
            bestehende Rechnungen.
          </p>
        </div>
        {editable && (
          <button className="btn primary" type="button" onClick={() => setEditing("new")}>
            Neuer Erlös
          </button>
        )}
      </div>
      <section className="card" aria-labelledby="revenue-list-title">
        <h2 id="revenue-list-title">Hinterlegte Erlöse</h2>
        <ErrorAlert error={items.error ?? remove.error} />
        {items.isLoading ? (
          <Loading />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Bezeichnung</th>
                  <th>Einzelpreis netto</th>
                  <th>Steuer</th>
                  <th>Einzelpreis brutto</th>
                  <th>Status</th>
                  {editable && <th>Aktionen</th>}
                </tr>
              </thead>
              <tbody>
                {(items.data ?? []).map((i) => (
                  <tr key={i.id}>
                    <td>
                      <strong>{i.name}</strong>
                      {i.description && <div className="small muted">{i.description}</div>}
                    </td>
                    <td>
                      {formatEuro(i.unit_price)}
                      {i.unit && <span className="small muted"> je {i.unit}</span>}
                    </td>
                    <td>
                      {i.tax_label}
                      {i.tax_note && <div className="small muted">{i.tax_note}</div>}
                    </td>
                    <td>{formatEuro(i.gross_price)}</td>
                    <td>
                      <span className={`badge ${i.active ? "ok" : ""}`}>
                        {i.active ? "aktiv" : "deaktiviert"}
                      </span>
                      {i.used && <div className="small muted">in Rechnungen verwendet</div>}
                    </td>
                    {editable && (
                      <td className="actions">
                        <button className="btn small" type="button" onClick={() => setEditing(i)}>
                          Bearbeiten
                        </button>
                        {!i.used && (
                          <button
                            className="btn small danger"
                            type="button"
                            onClick={async () => {
                              if (await confirm(`Erlös „${i.name}“ löschen?`)) remove.mutate(i);
                            }}
                          >
                            Löschen
                          </button>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
                {items.data?.length === 0 && (
                  <tr>
                    <td colSpan={editable ? 6 : 5} className="muted">
                      Noch keine Erlöse hinterlegt.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </section>
      {editing && (
        <RevenueItemDialog item={editing === "new" ? null : editing} onClose={() => setEditing(null)} />
      )}
      {element}
    </>
  );
}

function RevenueItemDialog({ item, onClose }: { item: RevenueItem | null; onClose: () => void }) {
  const [form, setForm] = useState({
    name: item?.name ?? "",
    description: item?.description ?? "",
    unit: item?.unit ?? "",
    unit_price: euroInput(item?.unit_price),
    // Neue Erlöse ohne Vorauswahl: Der Verein entscheidet bewusst, ob steuerpflichtig oder steuerfrei
    tax_category: (item?.tax_category ?? "") as TaxCategory | "",
    tax_rate: item && item.tax_category === "S" ? item.tax_rate.replace(".", ",").replace(/,00$/, "") : "19",
    tax_note: item?.tax_note ?? "",
    active: item?.active ?? true,
  });
  const [missingCategory, setMissingCategory] = useState(false);
  const set = (k: keyof typeof form) => (v: string | boolean) => setForm({ ...form, [k]: v });
  const save = useAction((body: RevenueItemIn) => {
    return item
      ? api.put<RevenueItem>(`/revenues/items/${item.id}`, { ...body, version: item.version })
      : api.post<RevenueItem>("/revenues/items", body);
  }, INVALIDATE);
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!form.tax_category) {
      setMissingCategory(true);
      return;
    }
    setMissingCategory(false);
    const body: RevenueItemIn = {
      name: form.name,
      description: form.description || null,
      unit: form.unit || null,
      unit_price: parseEuro(form.unit_price),
      tax_category: form.tax_category,
      tax_rate: form.tax_category === "S" ? form.tax_rate.trim().replace(",", ".") : "0",
      tax_note: form.tax_category === "S" ? null : form.tax_note || null,
      active: form.active,
    };
    if (await save.mutateAsync(body).catch(() => null)) onClose();
  }
  const err = (k: string) => fieldError(save.error, k);
  return (
    <Dialog
      open
      title={item ? `Erlös „${item.name}“ bearbeiten` : "Neuer Erlös"}
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button className="btn primary" type="submit" form="revenue-item-form" disabled={save.isPending}>
            Speichern
          </button>
        </>
      }
    >
      <form id="revenue-item-form" onSubmit={submit} noValidate>
        <ErrorAlert error={save.error} />
        {item?.used && (
          <Alert kind="info">
            Der Erlös wird in Rechnungen verwendet. Änderungen gelten nur für neue Rechnungen und Entwürfe,
            die danach bearbeitet werden.
          </Alert>
        )}
        <Field
          label="Bezeichnung"
          value={form.name}
          onChange={(e) => set("name")(e.target.value)}
          error={err("name")}
          required
          maxLength={200}
        />
        <Field
          label="Beschreibung (optional, erscheint unter der Bezeichnung)"
          value={form.description}
          onChange={(e) => set("description")(e.target.value)}
          error={err("description")}
          maxLength={500}
        />
        <div className="row">
          <Field
            label="Einzelpreis netto in €"
            value={form.unit_price}
            onChange={(e) => set("unit_price")(e.target.value)}
            error={err("unit_price")}
            inputMode="decimal"
            required
          />
          <Field
            label="Mengeneinheit (optional)"
            hint="z. B. Stunde, Tag, Teilnahme"
            value={form.unit}
            onChange={(e) => set("unit")(e.target.value)}
            error={err("unit")}
            maxLength={30}
          />
        </div>
        <SelectField
          label="Umsatzsteuer"
          value={form.tax_category}
          onChange={set("tax_category")}
          options={[
            { value: "", label: "Bitte wählen" },
            ...Object.entries(TAX_CATEGORY_LABELS).map(([value, label]) => ({ value, label })),
          ]}
          error={
            missingCategory
              ? "Bitte wählen, ob der Erlös steuerpflichtig oder steuerfrei ist."
              : err("tax_category")
          }
          required
        />
        {form.tax_category === "" ? null : form.tax_category === "S" ? (
          <Field
            label="Steuersatz in %"
            hint="z. B. 19 oder 7"
            value={form.tax_rate}
            onChange={(e) => set("tax_rate")(e.target.value)}
            error={err("tax_rate")}
            inputMode="decimal"
            required
          />
        ) : (
          <>
            <p className="small">
              Umsatzsteuer: <strong>0 %</strong>. Auf der Rechnung erscheint kein Steuerbetrag, nur der
              Hinweis.
            </p>
            <Field
              label="Hinweis auf der Rechnung"
              hint="z. B. „Steuerfrei nach § 4 Nr. 22 UStG“ oder „Gemäß § 19 UStG wird keine Umsatzsteuer berechnet.“"
              value={form.tax_note}
              onChange={(e) => set("tax_note")(e.target.value)}
              error={err("tax_note")}
              required
              maxLength={300}
            />
          </>
        )}
        <label className="check">
          <input type="checkbox" checked={form.active} onChange={(e) => set("active")(e.target.checked)} />
          <span>Aktiv (für neue Rechnungen auswählbar)</span>
        </label>
        <p className="small muted">
          Ist der Verein nicht umsatzsteuerpflichtig, wählen Sie „Steuerfrei – 0 %“. Die steuerliche
          Behandlung legt der Verein fest; im Zweifel bitte mit der Steuerberatung klären.
        </p>
      </form>
    </Dialog>
  );
}
