/** Auswertungen der Buchhaltung (0.5.3, V-A-01, V-A-02, V-D-02, V-K-05). */

export interface ReportAccount {
  id: string;
  name: string;
  kind: "bank" | "cash";
  short_code: string;
  iban: string | null;
  opening_date: string;
  active: boolean;
}

export interface Sums {
  income: string;
  expense: string;
  balance: string;
  count: number;
}

export interface ReportNode {
  level: "category" | "type" | "purpose";
  id: string;
  code: string;
  name: string;
  sums: Sums;
  children: ReportNode[];
}

export interface Evaluation {
  filter_lines: string[];
  nodes: ReportNode[];
  classified: Sums;
  unassigned: Sums | null;
  total: Sums;
  neutral_count: number;
  open_receivables: string;
  report_basis: string;
  date_basis: string;
  created: string;
}

export interface DocRef {
  id: string;
  label: string;
  doc_type: string;
}

export interface DrillRow {
  transaction_id: string;
  booking_date: string;
  account_name: string;
  text: string;
  amount: string;
  receipt_number: string | null;
  status: string;
  split_id: string | null;
  position: number | null;
  category: string | null;
  type: string | null;
  purpose: string | null;
  project: string | null;
  comment: string | null;
  documents: DocRef[];
}

export interface YearLine {
  key: string;
  label: string;
  months: string[];
  total: string;
}

export interface YearOverview {
  year: number;
  date_from: string;
  date_to: string;
  months: string[];
  income: YearLine[];
  expense: YearLine[];
  income_total: string[];
  expense_total: string[];
  balance: string[];
  created: string;
}

export interface FiscalYear {
  year: number;
  date_from: string;
  date_to: string;
  closed: boolean;
}

export interface MissingRow {
  transaction_id: string;
  booking_date: string;
  account_name: string;
  text: string;
  amount: string;
  status: string;
}

export interface OverviewRow {
  transaction_id: string;
  booking_date: string;
  value_date: string | null;
  text: string;
  reference: string | null;
  receipt_number: string | null;
  amount: string;
  balance: string;
  neutral: boolean;
}

export interface AccountOverview {
  account_id: string;
  account_name: string;
  account_kind: string;
  iban: string | null;
  date_from: string;
  date_to: string;
  effective_from: string;
  opening: string | null;
  closing: string | null;
  income: string;
  expense: string;
  rows: OverviewRow[];
  warnings: string[];
  confirmed: string[];
  created: string;
}

export interface AuditStatus {
  year: number;
  date_from: string;
  date_to: string;
  closed: boolean;
  closed_at: string | null;
}

export const REPORT_STATUS_LABEL: Record<string, string> = {
  open: "offen",
  partial: "teilweise",
  complete: "vollständig",
  finalized: "festgeschrieben",
  neutral: "neutral",
};

export type PeriodMode = "day" | "month" | "range";

function pad(n: number): string {
  return String(n).padStart(2, "0");
}

/** Zeitraum für Tag, Kalendermonat (Wert „JJJJ-MM“) oder frei (von/bis jeweils einschließlich, AT-09). */
export function periodRange(
  mode: PeriodMode,
  day: string,
  month: string,
  from: string,
  to: string,
): [string, string] | null {
  if (mode === "day") return day ? [day, day] : null;
  if (mode === "month") {
    const m = /^(\d{4})-(\d{2})$/.exec(month);
    if (!m) return null;
    const y = Number(m[1]);
    const mo = Number(m[2]);
    const last = new Date(Date.UTC(y, mo, 0)).getUTCDate();
    return [`${m[1]}-${m[2]}-01`, `${m[1]}-${m[2]}-${pad(last)}`];
  }
  if (!from || !to || to < from) return null;
  return [from, to];
}

/** Abfrageparameter ohne leere Werte. */
export function reportParams(values: Record<string, string | null | undefined>): URLSearchParams {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(values)) {
    if (v !== null && v !== undefined && v !== "") p.set(k, v);
  }
  return p;
}

/** Monat als „01/27“. */
export function monthLabel(iso: string): string {
  return `${iso.slice(5, 7)}/${iso.slice(2, 4)}`;
}

/** Zeile der Auswertung ist leer, wenn weder Einnahmen noch Ausgaben vorhanden sind. */
export function isEmptySums(s: Sums | null): boolean {
  return !s || (s.count === 0 && s.income === "0.00" && s.expense === "0.00");
}
