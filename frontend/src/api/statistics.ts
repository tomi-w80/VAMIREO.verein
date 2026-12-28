/** Mitgliederstatistik und Beitrags-Soll/Ist (0.7.0, V-A-02). */

export interface CountRow {
  key: string;
  label: string;
  value: number;
  previous: number | null;
}

export interface MonthRow {
  month: string;
  active: number;
  entries: number;
  exits: number;
}

export interface MemberStatistics {
  date_from: string;
  date_to: string;
  compare: boolean;
  previous_from: string | null;
  previous_to: string | null;
  active: number;
  entries: number;
  exits: number;
  future: number;
  without_entry: number;
  previous_active: number | null;
  previous_entries: number | null;
  previous_exits: number | null;
  by_kind: CountRow[];
  by_contribution: CountRow[];
  by_function: CountRow[];
  by_age: CountRow[];
  months: MonthRow[];
  notes: string[];
  created: string;
}

export interface Amounts {
  count: number;
  base: string;
  additional: string;
  target: string;
  paid: string;
  waived: string;
  written_off: string;
  open: string;
}

export interface TargetRow {
  key: string;
  label: string;
  current: Amounts;
  previous: Amounts | null;
}

export interface ContributionStatus {
  date_from: string;
  date_to: string;
  contribution_type_id: string | null;
  compare: boolean;
  previous_from: string | null;
  previous_to: string | null;
  by_type: TargetRow[];
  by_month: TargetRow[];
  total: Amounts;
  previous_total: Amounts | null;
  pending_count: number;
  pending_sum: string;
  cancelled_count: number;
  cancelled_sum: string;
  notes: string[];
  created: string;
}

export interface StatisticsType {
  id: string;
  name: string;
  active: boolean;
}

/** Abfrageparameter; leere Werte entfallen, der Vorjahresvergleich nur, wenn gewählt. */
export function statisticsParams(values: {
  date_from: string;
  date_to: string;
  compare: boolean;
  contribution_type_id?: string;
}): URLSearchParams {
  const p = new URLSearchParams({ date_from: values.date_from, date_to: values.date_to });
  if (values.contribution_type_id) p.set("contribution_type_id", values.contribution_type_id);
  if (values.compare) p.set("compare", "true");
  return p;
}

/** Veränderung zum Vorjahr als Text, z. B. „+2“, „−1“ oder „±0“; ohne Vorjahr leer. */
export function changeLabel(current: number, previous: number | null): string {
  if (previous === null) return "";
  const d = current - previous;
  if (d === 0) return "±0";
  return d > 0 ? `+${d}` : `−${-d}`;
}

/** Monat „2027-02-01“ als „02/2027“. */
export function monthYear(iso: string): string {
  const [y, m] = iso.split("-");
  return `${m}/${y}`;
}
