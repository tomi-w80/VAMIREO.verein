import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../../api/client";
import { useAction } from "../../api/hooks";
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

interface CustomField {
  slot: number;
  defined: boolean;
  label: string;
  field_type: string;
  required: boolean;
  choices: string[];
  active: boolean;
  version: number;
}
interface NumberRange {
  auto: boolean;
  prefix: string;
  next: number;
  width: number;
  grouping: boolean;
  version: number;
  preview: string;
  highest_assigned: string | null;
}

/** Wie das Backend: Tausenderpunkte von rechts („10081“ → „10.081“). */
function formatNumber(r: Pick<NumberRange, "prefix" | "width" | "grouping">, n: number): string {
  const digits = String(n).padStart(r.width, "0");
  return r.prefix + (r.grouping ? digits.replace(/\B(?=(\d{3})+(?!\d))/g, ".") : digits);
}
function parseNumber(r: Pick<NumberRange, "prefix" | "grouping">, s: string): number | null {
  if (!s.startsWith(r.prefix)) return null;
  const rest = s.slice(r.prefix.length);
  const ok = r.grouping ? /^\d{1,3}(\.\d{3})*$/.test(rest) : /^\d+$/.test(rest);
  return ok ? Number(rest.replace(/\./g, "")) : null;
}
interface AssociationSettings {
  custom_fields: CustomField[];
  number_range: NumberRange;
  custom_field_types: Record<string, string>;
}

/** sys → Vereinseinstellungen: Zusatzfelder und Mitgliedsnummernkreis (keine Mitgliederdaten). */
export function AssociationPage() {
  const q = useQuery({
    queryKey: ["association-settings"],
    queryFn: () => api.get<AssociationSettings>("/admin/association"),
  });
  const [editing, setEditing] = useState<CustomField | null>(null);
  // Erfolgsmeldung außerhalb der Karte: die Karte wird mit jeder neuen Version neu aufgebaut
  const [rangeSaved, setRangeSaved] = useState(false);
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <ErrorAlert error={q.error} />;
  const types = q.data.custom_field_types;
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Vereinseinstellungen</h1>
          <p className="muted">
            Einstellungen für die Mitgliederverwaltung. Mitgliederdaten selbst sind hier nicht sichtbar.
          </p>
        </div>
      </div>
      <NumberRangeCard
        key={q.data.number_range.version}
        range={q.data.number_range}
        saved={rangeSaved}
        onSaved={setRangeSaved}
      />
      <div className="card">
        <h2 className="h4">Zusatzfelder</h2>
        <p className="muted">
          Beschriftung, Typ und Pflichtstatus von 20 Zusatzfeldern für eigene Angaben des Vereins. Der
          WISO-Import füllt sie nicht; beim WISO-Export werden sie als INDIVIDUELL1–20 geschrieben. Ein
          Typwechsel ist nur möglich, wenn alle vorhandenen Werte zum neuen Typ passen.
        </p>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Feld</th>
                <th>Beschriftung</th>
                <th>Typ</th>
                <th>Pflicht</th>
                <th>Status</th>
                <th>
                  <span className="sr-only">Aktion</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {q.data.custom_fields.map((f) => (
                <tr key={f.slot}>
                  <td className="mono">INDIVIDUELL{f.slot}</td>
                  <td>{f.defined ? f.label : <span className="muted">nicht festgelegt</span>}</td>
                  <td>
                    {f.defined ? types[f.field_type] : ""}
                    {f.field_type === "choice" && f.choices.length ? ` (${f.choices.join(", ")})` : ""}
                  </td>
                  <td>{f.defined && f.required ? "ja" : ""}</td>
                  <td>
                    {f.defined &&
                      (f.active ? (
                        <span className="badge ok">aktiv</span>
                      ) : (
                        <span className="badge">ausgeblendet</span>
                      ))}
                  </td>
                  <td>
                    <button className="btn" type="button" onClick={() => setEditing(f)}>
                      Bearbeiten
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      {editing && <FieldDialog field={editing} types={types} onClose={() => setEditing(null)} />}
    </>
  );
}

function NumberRangeCard({
  range,
  saved,
  onSaved,
}: {
  range: NumberRange;
  saved: boolean;
  onSaved: (saved: boolean) => void;
}) {
  const qc = useQueryClient();
  const [form, setForm] = useState(range);
  const save = useAction(
    (body: NumberRange) =>
      api.put<NumberRange>("/admin/association/number-range", {
        version: range.version,
        auto: body.auto,
        prefix: body.prefix,
        next: body.next,
        width: body.width,
        grouping: body.grouping,
      }),
    [["association-settings"], ["member-meta"]],
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    onSaved(false);
    const r = await save.mutateAsync(form).catch(() => null);
    if (!r) return;
    onSaved(true);
    qc.invalidateQueries({ queryKey: ["association-settings"] });
  }
  // Neue Nummern folgen der höchsten vergebenen Nummer, frühestens „Nächste Nummer“ (wie im Backend)
  const highest = range.highest_assigned !== null ? parseNumber(range, range.highest_assigned) : null;
  const preview = formatNumber(form, Math.max(form.next, highest !== null ? highest + 1 : 1));
  return (
    <form className="card" onSubmit={submit}>
      <h2 className="h4">Mitgliedsnummernkreis</h2>
      <Alert kind="info">
        Nummern behalten die Schreibweise aus WISO mit Tausenderpunkt (z. B. 10.081). Die automatische Vergabe
        setzt oberhalb der höchsten vergebenen Nummer fort; Lücken werden nicht aufgefüllt, einmal vergebene
        Nummern nie wiederverwendet.
      </Alert>
      <ErrorAlert error={save.error} />
      {saved && !save.isPending && <Alert kind="ok">Gespeichert.</Alert>}
      <label className="check">
        <input
          type="checkbox"
          checked={form.auto}
          onChange={(e) => setForm({ ...form, auto: e.target.checked })}
        />
        <span>Automatische Vergabe anbieten</span>
      </label>
      <label className="check">
        <input
          type="checkbox"
          checked={form.grouping}
          onChange={(e) => setForm({ ...form, grouping: e.target.checked })}
        />
        <span>Tausenderpunkt wie in WISO (10.081)</span>
      </label>
      <div className="grid-3">
        <Field
          label="Präfix"
          value={form.prefix}
          maxLength={10}
          hint="Buchstaben, Ziffern, Bindestrich"
          error={fieldError(save.error, "prefix")}
          onChange={(e) => setForm({ ...form, prefix: e.target.value })}
        />
        <Field
          label="Nächste Nummer"
          type="number"
          min={1}
          value={form.next}
          error={fieldError(save.error, "next")}
          onChange={(e) => setForm({ ...form, next: Number(e.target.value) })}
        />
        <Field
          label="Mindeststellen"
          type="number"
          min={0}
          max={12}
          value={form.width}
          hint="Mit führenden Nullen auffüllen"
          error={fieldError(save.error, "width")}
          onChange={(e) => setForm({ ...form, width: Number(e.target.value) })}
        />
      </div>
      <p>
        Höchste vergebene Nummer:{" "}
        <strong className="mono">{range.highest_assigned ?? "keine in dieser Schreibweise"}</strong>
        <br />
        Nächste Nummer: <strong className="mono">{preview}</strong>
      </p>
      <button className="btn primary" type="submit" disabled={save.isPending}>
        Speichern
      </button>
    </form>
  );
}

function FieldDialog({
  field,
  types,
  onClose,
}: {
  field: CustomField;
  types: Record<string, string>;
  onClose: () => void;
}) {
  const [form, setForm] = useState({
    label: field.label,
    field_type: field.field_type,
    required: field.required,
    active: field.defined ? field.active : true,
    choices: field.choices.join("\n"),
  });
  const save = useAction(
    () =>
      api.put(`/admin/association/custom-fields/${field.slot}`, {
        version: field.version,
        label: form.label,
        field_type: form.field_type,
        required: form.required,
        active: form.active,
        choices: form.field_type === "choice" ? form.choices.split("\n") : [],
      }),
    [["association-settings"], ["member-meta"]],
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    const r = await save.mutateAsync(undefined).catch(() => null);
    if (r) onClose();
  }
  return (
    <Dialog
      open
      title={`INDIVIDUELL${field.slot}`}
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button className="btn primary" type="submit" form="custom-field-form" disabled={save.isPending}>
            Speichern
          </button>
        </>
      }
    >
      <form id="custom-field-form" onSubmit={submit}>
        <ErrorAlert error={save.error} />
        <Field
          label="Beschriftung"
          value={form.label}
          required
          maxLength={100}
          error={fieldError(save.error, "label")}
          onChange={(e) => setForm({ ...form, label: e.target.value })}
        />
        <SelectField
          label="Typ"
          value={form.field_type}
          onChange={(v) => setForm({ ...form, field_type: v })}
          error={fieldError(save.error, "field_type")}
          options={Object.entries(types).map(([value, label]) => ({ value, label }))}
        />
        {form.field_type === "choice" && (
          <TextArea
            label="Auswahlwerte (ein Wert je Zeile)"
            value={form.choices}
            rows={5}
            error={fieldError(save.error, "choices")}
            onChange={(v) => setForm({ ...form, choices: v })}
          />
        )}
        <label className="check">
          <input
            type="checkbox"
            checked={form.required}
            onChange={(e) => setForm({ ...form, required: e.target.checked })}
          />
          <span>Pflichtfeld (gilt beim Speichern in der Mitgliedsmaske)</span>
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={form.active}
            onChange={(e) => setForm({ ...form, active: e.target.checked })}
          />
          <span>In der Mitgliedsmaske anzeigen</span>
        </label>
      </form>
    </Dialog>
  );
}
