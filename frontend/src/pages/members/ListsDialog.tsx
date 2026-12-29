// Listen aus der Mitgliederliste (0.7.4, G-7): Adress-, Geburtstags- und Unterschriftenliste, Adressetiketten;
// ab 0.7.5 Haushalte, Ehrungen und Jubiläen (I-2, I-5, I-6).
import { useState } from "react";
import { downloadUrl } from "../../api/members";
import { Dialog, Field, SelectField } from "../../components/ui";
import { useHonorTypes } from "./Relations";

export type ListKind =
  "address" | "birthdays" | "signatures" | "labels" | "households" | "honors" | "jubilees";

export const LIST_KINDS: { value: ListKind; label: string }[] = [
  { value: "address", label: "Adressliste" },
  { value: "birthdays", label: "Geburtstagsliste" },
  { value: "labels", label: "Adressetiketten" },
  { value: "signatures", label: "Unterschriftenliste (z. B. Mitgliederversammlung)" },
  { value: "households", label: "Haushalte" },
  { value: "honors", label: "Ehrungen" },
  { value: "jubilees", label: "Jubiläumsliste" },
];

/** Voreinstellung der Jubiläumsliste: das laufende Kalenderjahr (wie im Backend). */
export function thisYearRange(today: Date): { from: string; to: string } {
  const y = today.getFullYear();
  return { from: `${y}-01-01`, to: `${y}-12-31` };
}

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
  jubileeFrom: string;
  jubileeTo: string;
  honorTypeId: string;
  honorFrom: string;
  honorTo: string;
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
  } else if (o.kind === "signatures") {
    if (o.title.trim()) p.set("title", o.title.trim());
    if (o.subtitle.trim()) p.set("subtitle", o.subtitle.trim());
  } else if (o.kind === "jubilees") {
    if (o.jubileeFrom) p.set("date_from", o.jubileeFrom);
    if (o.jubileeTo) p.set("date_to", o.jubileeTo);
  } else if (o.kind === "honors") {
    if (o.honorTypeId) p.set("list_honor_type_id", o.honorTypeId);
    if (o.honorFrom) p.set("date_from", o.honorFrom);
    if (o.honorTo) p.set("date_to", o.honorTo);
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
  const year = thisYearRange(new Date());
  const honorTypes = useHonorTypes();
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
    jubileeFrom: year.from,
    jubileeTo: year.to,
    honorTypeId: "",
    honorFrom: "",
    honorTo: "",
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
      {o.kind === "households" && (
        <p className="hint">
          Alle Haushalte, denen mindestens ein Kontakt aus der Liste angehört, jeweils mit allen Personen und
          Rollen.
        </p>
      )}
      {o.kind === "honors" && (
        <>
          <SelectField
            label="Ehrung"
            value={o.honorTypeId}
            onChange={(v) => set({ honorTypeId: v })}
            options={[
              { value: "", label: "alle Ehrungen" },
              ...(honorTypes.data ?? []).map((t) => ({ value: t.id, label: t.name })),
            ]}
          />
          <div className="row">
            <Field
              label="Verliehen ab (optional)"
              type="date"
              value={o.honorFrom}
              onChange={(e) => set({ honorFrom: e.target.value })}
            />
            <Field
              label="bis (optional)"
              type="date"
              value={o.honorTo}
              onChange={(e) => set({ honorTo: e.target.value })}
            />
          </div>
        </>
      )}
      {o.kind === "jubilees" && (
        <>
          <div className="row">
            <Field
              label="Jubiläen ab"
              type="date"
              value={o.jubileeFrom}
              onChange={(e) => set({ jubileeFrom: e.target.value })}
            />
            <Field
              label="bis"
              type="date"
              value={o.jubileeTo}
              onChange={(e) => set({ jubileeTo: e.target.value })}
              hint="Höchstens ein Jahr"
            />
          </div>
          <p className="hint">
            Mitgliedsjubiläen nach den Jahren unter Mitglieder → Ehrungen. Grundlage ist das anrechenbare
            Eintrittsdatum, sonst das Eintrittsdatum. Die Liste nennt verliehene und mögliche Ehrungen.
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
