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
  version: number;
  preview: string;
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
      <NumberRangeCard key={q.data.number_range.version} range={q.data.number_range} />
      <div className="card">
        <h2 className="h4">Zusatzfelder (WISO INDIVIDUELL1–20)</h2>
        <p className="muted">
          Beschriftung, Typ und Pflichtstatus der 20 Zusatzfelder. Importierte Originalwerte bleiben
          unverändert; ein Typwechsel ist nur möglich, wenn alle vorhandenen Werte zum neuen Typ passen.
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

function NumberRangeCard({ range }: { range: NumberRange }) {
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
      }),
    [["association-settings"], ["member-meta"]],
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    const r = await save.mutateAsync(form).catch(() => null);
    if (r) qc.invalidateQueries({ queryKey: ["association-settings"] });
  }
  const preview = `${form.prefix}${String(form.next).padStart(form.width, "0")}`;
  return (
    <form className="card" onSubmit={submit}>
      <h2 className="h4">Mitgliedsnummernkreis</h2>
      <Alert kind="info">
        Vorschlag bis zur Entscheidung des Vereins (offene Entscheidung OE-08): Nummern aus WISO bleiben
        erhalten, neue Nummern werden manuell oder fortlaufend vergeben. Einmal vergebene Nummern werden nie
        wiederverwendet; belegte Nummern überspringt die automatische Vergabe.
      </Alert>
      <ErrorAlert error={save.error} />
      {save.isSuccess && <Alert kind="ok">Gespeichert.</Alert>}
      <label className="check">
        <input
          type="checkbox"
          checked={form.auto}
          onChange={(e) => setForm({ ...form, auto: e.target.checked })}
        />
        <span>Automatische Vergabe anbieten</span>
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
