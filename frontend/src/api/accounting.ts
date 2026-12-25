/**
 * Klassifikation und Buchungen mit Teilpositionen (0.5.0, V-K-01 bis V-K-03).
 * Beträge kommen als Zeichenkette vom Server und werden hier nur in ganzen Cent verglichen, nie als Gleitkommazahl.
 */

export type Direction = "income" | "expense" | "both";
export type BookingStatus = "open" | "partial" | "complete" | "neutral";

interface ValueBase {
  id: string;
  code: string;
  name: string;
  sort_order: number;
  active: boolean;
  used: boolean;
  version: number;
}

export interface Purpose extends ValueBase {
  type_id: string;
  project_id: string | null;
  valid_from: string | null;
  valid_to: string | null;
}

export interface ClassType extends ValueBase {
  category_id: string;
  direction: Direction;
  default_sphere: string | null;
  valid_from: string | null;
  valid_to: string | null;
  purposes: Purpose[];
}

export interface Category extends ValueBase {
  direction: Direction;
  valid_from: string | null;
  valid_to: string | null;
  types: ClassType[];
}

export interface Project extends ValueBase {
  is_funding: boolean;
  starts_on: string | null;
  ends_on: string | null;
  description: string | null;
}

export interface Classification {
  categories: Category[];
  projects: Project[];
  spheres: Record<string, string>;
  can_seed: boolean;
}

export interface BookingRow {
  transaction_id: string;
  account_id: string;
  account_name: string;
  account_kind: "bank" | "cash";
  booking_date: string;
  value_date: string | null;
  amount: string;
  counterparty_name: string | null;
  purpose: string | null;
  status: BookingStatus;
  allocated: string;
  remaining: string;
  booking_text: string | null;
}

export interface BookingList {
  items: BookingRow[];
  total: number;
  counts: Partial<Record<BookingStatus, number>>;
}

export interface Split {
  position: number;
  amount: string;
  category_id: string;
  category_label: string;
  type_id: string;
  type_label: string;
  purpose_id: string;
  purpose_label: string;
  project_id: string | null;
  project_label: string | null;
  sphere: string | null;
  comment: string | null;
}

export interface BookingDetail {
  transaction_id: string;
  account_id: string;
  account_name: string;
  account_kind: "bank" | "cash";
  booking_date: string;
  value_date: string | null;
  amount: string;
  counterparty_name: string | null;
  counterparty_iban: string | null;
  purpose: string | null;
  bank_booking_text: string | null;
  bank_reference: string | null;
  mandate_reference: string | null;
  source: string;
  status: BookingStatus;
  neutral_reason: string | null;
  booking_text: string | null;
  splits: Split[];
  allocated: string;
  remaining: string;
  allocations: { invoice_number: string | null; amount: string }[];
  version: number | null;
  updated_at: string | null;
}

export const BOOKING_STATUS: Record<BookingStatus, [string, string]> = {
  open: ["offen", "badge warn"],
  partial: ["teilweise zugeordnet", "badge warn"],
  complete: ["vollständig zugeordnet", "badge ok"],
  neutral: ["neutral", "badge"],
};

export const DIRECTION_LABEL: Record<Direction, string> = {
  income: "Einnahme",
  expense: "Ausgabe",
  both: "Einnahme und Ausgabe",
};

/**
 * Betrag in ganze Cent: Serverformat „-12.50“ oder Eingabe „12,50“ bzw. „1.234,50“. Ungültig → null.
 * Rein über Zeichenketten, ohne Gleitkommazahl.
 */
export function toCents(input: string | null | undefined): number | null {
  if (input === null || input === undefined) return null;
  let v = input.trim().replace(/\s|€/g, "");
  if (!v) return null;
  const negative = v.startsWith("-");
  if (negative) v = v.slice(1);
  if (/^\d{1,3}(\.\d{3})+(,\d{1,2})?$/.test(v)) v = v.replace(/\./g, "").replace(",", ".");
  else v = v.replace(",", ".");
  const m = /^(\d+)(?:\.(\d{1,2}))?$/.exec(v);
  if (!m) return null;
  const cents = Number(m[1]) * 100 + Number(((m[2] ?? "") + "00").slice(0, 2));
  if (!Number.isSafeInteger(cents)) return null;
  return negative ? -cents : cents;
}

/** Ganze Cent in das Serverformat „-12.50“. */
export function centsToApi(cents: number): string {
  const negative = cents < 0;
  const abs = Math.abs(cents);
  const euros = Math.trunc(abs / 100);
  const rest = String(abs % 100).padStart(2, "0");
  return `${negative ? "-" : ""}${euros}.${rest}`;
}

/** Ob ein Wert zur Richtung des Umsatzes passt. */
export function fitsDirection(direction: Direction, amountCents: number): boolean {
  return direction === "both" || direction === (amountCents > 0 ? "income" : "expense");
}

/** Ob ein Wert am Buchungstag gilt (Datumsangaben als „JJJJ-MM-TT“, lexikalisch vergleichbar). */
export function validOn(v: { valid_from: string | null; valid_to: string | null }, day: string): boolean {
  return (!v.valid_from || v.valid_from <= day) && (!v.valid_to || v.valid_to >= day);
}

/**
 * Auswahl für die kaskadierende Zuordnung: nur aktive, am Buchungstag gültige Werte passender Richtung; bereits
 * gewählte Werte bleiben sichtbar, auch wenn sie inzwischen deaktiviert sind.
 */
export function selectable<T extends ValueBase & { valid_from: string | null; valid_to: string | null }>(
  values: T[],
  day: string,
  keep: string | null,
  direction?: (v: T) => Direction,
  amountCents?: number,
): T[] {
  return values.filter(
    (v) =>
      v.id === keep ||
      (v.active &&
        validOn(v, day) &&
        (direction === undefined || amountCents === undefined || fitsDirection(direction(v), amountCents))),
  );
}

/** Teilposition im Formular: Betrag ohne Vorzeichen, wie ihn die Person eingibt. */
export interface SplitDraft {
  key: string;
  amount: string;
  category_id: string;
  type_id: string;
  purpose_id: string;
  project_id: string;
  sphere: string;
  comment: string;
}

/** Restbetrag ohne Vorzeichen (Umsatz minus Summe der Teilbeträge); null bei ungültiger Eingabe. */
export function remainingCents(amount: string, drafts: Pick<SplitDraft, "amount">[]): number | null {
  const total = toCents(amount);
  if (total === null) return null;
  let sum = 0;
  for (const d of drafts) {
    const c = toCents(d.amount);
    if (c === null || c <= 0) return null;
    sum += c;
  }
  return Math.abs(total) - sum;
}

/** Teilpositionen für den Server: Betrag mit dem Vorzeichen des Umsatzes. */
export function splitsForApi(amount: string, drafts: SplitDraft[]) {
  const negative = (toCents(amount) ?? 0) < 0;
  return drafts.map((d) => {
    const c = toCents(d.amount) ?? 0;
    return {
      amount: centsToApi(negative ? -Math.abs(c) : Math.abs(c)),
      category_id: d.category_id,
      type_id: d.type_id,
      purpose_id: d.purpose_id,
      project_id: d.project_id || null,
      sphere: d.sphere || null,
      comment: d.comment.trim() || null,
    };
  });
}
