// Listen aus der Mitgliederliste (0.7.4, G-7): Adress-, Geburtstags- und Unterschriftenliste, Adressetiketten.
import { useState } from "react";
import { downloadUrl } from "../../api/members";
import { Dialog, Field, SelectField } from "../../components/ui";

export type ListKind = "address" | "birthdays" | "signatures" | "labels";

export const LIST_KINDS: { value: ListKind; label: string }[] = [
  { value: "address", label: "Adressliste" },
  { value: "birthdays", label: "Geburtstagsliste" },
  { value: "labels", label: "Adressetiketten" },
  { value: "signatures", label: "Unterschriftenliste (z. B. Mitgliederversammlung)" },
];

/** Voreinstellung der Geburtstagsliste: der nächste Kalendermonat (wie im Backend). */
export function nextMonthRange(today: Date): { from: string; to: string } {
  const first = new Date(Date.UTC(today.getFullYear(), today.getMonth() + 1, 1));
  const last = new Date(Date.UTC(first.getUTCFullYear(), first.getUTCMonth() + 1, 0));
  const iso = (d: Date) => d.toISOString().slice(0, 10);
  return { from: iso(first), to: iso(last) };
}

export interface ListOptions {
  kind: ListKind;
  format: string;
  sort: string;
  withPhone: boolean;
  withEmail: boolean;
  dateFrom: string;
  dateTo: string;
  hideYear: boolean;
  labelFormat: string;
  skip: string;
  title: string;
  subtitle: string;
  onlySelected: boolean;
}

/** Abfrageparameter der Liste: Filter bzw. Auswahl der Mitgliederliste plus Optionen der Liste. */
export function listParams(
  o: ListOptions,
  filters: URLSearchParams,
  selected: Iterable<string>,
): URLSearchParams {
  const p = o.onlySelected
    ? new URLSearchParams({ scope: "all", include_archived: "true" })
    : new URLSearchParams(filters);
  if (o.onlySelected) for (const id of selected) p.append("ids", id);
  p.set("format", o.kind === "labels" ? "pdf" : o.format);
  if (o.kind === "address") {
    p.set("sort", o.sort);
    if (o.withPhone) p.set("with_phone", "true");
    if (o.withEmail) p.set("with_email", "true");
  } else if (o.kind === "birthdays") {
    if (o.dateFrom) p.set("date_from", o.dateFrom);
    if (o.dateTo) p.set("date_to", o.dateTo);
    if (o.hideYear) p.set("hide_year", "true");
  } else if (o.kind === "labels") {
    p.set("label_format", o.labelFormat);
    p.set("skip", o.skip || "0");
  } else {
    if (o.title.trim()) p.set("title", o.title.trim());
    if (o.subtitle.trim()) p.set("subtitle", o.subtitle.trim());
  }
  return p;
}

export function ListsDialog({
  total,
  selected,
  filters,
  onClose,
}: {
  total: number;
  selected: Set<string>;
  filters: URLSearchParams;
  onClose: () => void;
}) {
  const range = nextMonthRange(new Date());
  const [o, setO] = useState<ListOptions>({
    kind: "address",
    format: "pdf",
    sort: "name",
    withPhone: false,
    withEmail: false,
    dateFrom: range.from,
    dateTo: range.to,
    hideYear: false,
    labelFormat: "70x37",
    skip: "0",
    title: "Anwesenheitsliste",
    subtitle: "",
    onlySelected: selected.size > 0,
  });
  const set = (changes: Partial<ListOptions>) => setO({ ...o, ...changes });
  const count = o.onlySelected ? selected.size : total;
  return (
    <Dialog
      open
      title="Listen"
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button
            className="btn primary"
            type="button"
            onClick={() => downloadUrl(`/members/lists/${o.kind}`, listParams(o, filters, selected))}
          >
            Herunterladen
          </button>
        </>
      }
    >
      <p className="muted">
        Die Liste enthält die {o.onlySelected ? "ausgewählten" : "gefilterten"} Einträge ({count});
        anonymisierte Kontakte erscheinen nie. Jeder Abruf wird protokolliert.
      </p>
      {selected.size > 0 && (
        <SelectField
          label="Umfang"
          value={o.onlySelected ? "selected" : "list"}
          onChange={(v) => set({ onlySelected: v === "selected" })}
          options={[
            { value: "selected", label: `Auswahl (${selected.size})` },
            { value: "list", label: `Gefilterte Liste (${total})` },
          ]}
        />
      )}
      <SelectField
        label="Liste"
        value={o.kind}
        onChange={(v) => set({ kind: v as ListKind })}
        options={LIST_KINDS}
      />
      {o.kind !== "labels" && (
        <SelectField
          label="Dateiformat"
          value={o.format}
          onChange={(v) => set({ format: v })}
          options={[
            { value: "pdf", label: "PDF" },
            { value: "csv", label: "CSV (Semikolon, UTF-8)" },
            { value: "xlsx", label: "Excel (XLSX)" },
          ]}
        />
      )}
      {o.kind === "address" && (
        <>
          <SelectField
            label="Sortierung"
            value={o.sort}
            onChange={(v) => set({ sort: v })}
            options={[
              { value: "name", label: "Name" },
              { value: "postal_code", label: "Postleitzahl" },
              { value: "district", label: "Ortsteil" },
              { value: "number", label: "Mitgliedsnummer" },
            ]}
          />
          <label className="check">
            <input
              type="checkbox"
              checked={o.withPhone}
              onChange={(e) => set({ withPhone: e.target.checked })}
            />
            Telefon aufnehmen
          </label>
          <label className="check">
            <input
              type="checkbox"
              checked={o.withEmail}
              onChange={(e) => set({ withEmail: e.target.checked })}
            />
            E-Mail-Adresse aufnehmen
          </label>
        </>
      )}
      {o.kind === "birthdays" && (
        <>
          <div className="row">
            <Field
              label="Geburtstage ab"
              type="date"
              value={o.dateFrom}
              onChange={(e) => set({ dateFrom: e.target.value })}
            />
            <Field
              label="bis"
              type="date"
              value={o.dateTo}
              onChange={(e) => set({ dateTo: e.target.value })}
              hint="Höchstens ein Jahr"
            />
          </div>
          <label className="check">
            <input
              type="checkbox"
              checked={o.hideYear}
              onChange={(e) => set({ hideYear: e.target.checked })}
            />
            Ohne Alter (Geburtsjahr nicht erkennbar)
          </label>
          <p className="hint">
            Nur Personen mit Geburtsdatum. Der 29. Februar steht in Gemeinjahren am 28. Februar. Runde
            Geburtstage (jedes Vielfache von 10, ab 75 auch von 5) sind hervorgehoben.
          </p>
        </>
      )}
      {o.kind === "labels" && (
        <>
          <SelectField
            label="Etikettenbogen (DIN A4)"
            value={o.labelFormat}
            onChange={(v) => set({ labelFormat: v })}
            options={[
              { value: "70x37", label: "70 × 37 mm, 3 × 8 je Bogen" },
              { value: "70x36", label: "70 × 36 mm, 3 × 8 je Bogen" },
            ]}
          />
          <Field
            label="Bereits verbrauchte Etiketten auf dem ersten Bogen"
            type="number"
            min={0}
            max={23}
            value={o.skip}
            onChange={(e) => set({ skip: e.target.value })}
            hint="Zeilenweise von links oben gezählt"
          />
          <p className="hint">
            Kontakte ohne Straße, Postleitzahl oder Ort werden ausgelassen; der Filter „Fehlende Angabe:
            Anschrift“ zeigt sie.
          </p>
        </>
      )}
      {o.kind === "signatures" && (
        <>
          <Field
            label="Überschrift"
            value={o.title}
            maxLength={200}
            onChange={(e) => set({ title: e.target.value })}
          />
          <Field
            label="Zusatzzeile"
            value={o.subtitle}
            maxLength={300}
            placeholder="z. B. Mitgliederversammlung am 15.03.2027"
            onChange={(e) => set({ subtitle: e.target.value })}
          />
        </>
      )}
    </Dialog>
  );
}
