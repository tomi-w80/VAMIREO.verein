/**
 * Budgets mit Plan-Ist (0.7.6, V-A-03, BU-1 bis BU-5) und Export für die Steuerberatung (BU-6 bis BU-8).
 * Beträge kommen als Zeichenkette vom Server; Vergleiche nur in ganzen Cent, nie als Gleitkommazahl.
 */

export type BudgetDirection = "income" | "expense";
export type BudgetStatus = "ok" | "warn" | "over";

export interface BudgetRow {
  id: string;
  fiscal_year: number;
  direction: BudgetDirection;
  type_id: string | null;
  purpose_id: string | null;
  project_id: string | null;
  label: string;
  category: string | null;
  type_label: string | null;
  purpose_label: string | null;
  project_label: string | null;
  plan: string;
  actual: string;
  finalized: string;
  rest: string;
  percent: number | null;
  status: BudgetStatus;
  funding_budget: string | null;
  funding_spent: string | null;
  note: string | null;
  version: number;
}

export interface CategorySum {
  direction: BudgetDirection;
  category: string;
  plan: string;
  actual: string;
  finalized: string;
  count: number;
}

export const NO_CATEGORY = "Projekte ohne Kosten-/Erlösart";

export interface PlanActual {
  year: number;
  date_from: string;
  date_to: string;
  current_year: number;
  warn_percent: number;
  settings_version: number;
  rows: BudgetRow[];
  /** Summe je Richtung und Kategorie (BU-1) */
  categories: CategorySum[];
  totals: {
    plan_income: string;
    plan_expense: string;
    plan_result: string;
    actual_income: string;
    actual_expense: string;
    actual_result: string;
  };
  year_income: string;
  year_expense: string;
  overlaps: boolean;
  closed: boolean;
  warn_count: number;
  over_count: number;
}

export interface BudgetImpact {
  budget_id: string;
  label: string;
  plan: string;
  actual: string;
  after: string;
  status: BudgetStatus;
  percent: number | null;
}

export interface TaxMappingType {
  id: string;
  code: string;
  name: string;
  category: string;
  direction: string;
  active: boolean;
  tax_account: string | null;
  version: number;
}

export interface TaxMappingAccount {
  id: string;
  short_code: string;
  name: string;
  kind: "bank" | "cash";
  active: boolean;
  tax_account: string | null;
  version: number;
}

export interface TaxMapping {
  types: TaxMappingType[];
  accounts: TaxMappingAccount[];
}

export interface TaxStatus {
  date_from: string;
  date_to: string;
  split_count: number;
  transfer_count: number;
  open_count: number;
  closed: boolean;
  provisional: boolean;
  missing_types: string[];
  missing_accounts: string[];
  income: string;
  expense: string;
  transfer: string;
  hints: string[];
}

export const STATUS_LABELS: Record<BudgetStatus, string> = {
  ok: "im Plan",
  warn: "Warnschwelle erreicht",
  over: "überschritten",
};

/** Kontonummer für die Steuerberatung: leer oder 1 bis 8 Ziffern (BU-6). */
export function validTaxAccount(v: string): boolean {
  const t = v.trim();
  return t === "" || /^[0-9]{1,8}$/.test(t);
}

/** Geschäftsjahre, für die ein Budget erfasst werden darf: 10 zurück bis 5 voraus. */
export function budgetYears(current: number): number[] {
  const out: number[] = [];
  for (let y = current + 5; y >= current - 10; y -= 1) out.push(y);
  return out;
}

/**
 * Änderungen der Kontenzuordnung: nur geänderte Einträge, leere Eingabe = Kontonummer entfernen.
 * `edits` hält die Eingaben je Schlüssel „type:ID“ bzw. „account:ID“.
 */
export function mappingChanges(
  mapping: TaxMapping,
  edits: Record<string, string>,
): { kind: "type" | "account"; id: string; tax_account: string | null; version: number }[] {
  const out: { kind: "type" | "account"; id: string; tax_account: string | null; version: number }[] = [];
  const add = (kind: "type" | "account", x: { id: string; tax_account: string | null; version: number }) => {
    const key = `${kind}:${x.id}`;
    const raw = edits[key];
    if (raw === undefined) return;
    const value = raw.trim() || null;
    if (value !== x.tax_account) out.push({ kind, id: x.id, tax_account: value, version: x.version });
  };
  mapping.types.forEach((t) => add("type", t));
  mapping.accounts.forEach((a) => add("account", a));
  return out;
}
