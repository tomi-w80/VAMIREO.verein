/** Förderprojekte (0.5.4, V-D-03, V-D-04, AT-10, P-13). */
import type { DocRef } from "./reports";

export interface FundingSummary {
  id: string;
  code: string;
  name: string;
  active: boolean;
  funder: string | null;
  budget: string | null;
  income: string;
  expense: string;
  balance: string;
  budget_remaining: string | null;
  positions: number;
  missing: number;
  date_from: string;
  date_to: string;
}

export interface ProjectDocument {
  id: string;
  document_id: string;
  label: string;
  file_name: string;
  created_at: string;
}

export interface FundingProject {
  id: string;
  code: string;
  name: string;
  active: boolean;
  starts_on: string | null;
  ends_on: string | null;
  funder: string | null;
  file_reference: string | null;
  budget: string | null;
  own_share: string | null;
  report_date: string | null;
  retain_until: string | null;
  funding_note: string | null;
  eligible_type_ids: string[];
  eligible_purpose_ids: string[];
  documents: ProjectDocument[];
  default_from: string;
  default_to: string;
  version: number;
}

export interface FundingRow {
  number: number;
  transaction_id: string;
  split_id: string;
  position: number;
  booking_date: string;
  account_name: string;
  account_kind: "bank" | "cash";
  counterparty: string | null;
  purpose_text: string | null;
  bank_reference: string | null;
  receipt_number: string | null;
  finalized: boolean;
  tx_amount: string;
  amount: string;
  category: string;
  type: string;
  purpose: string;
  comment: string | null;
  receipts: DocRef[];
  statements: DocRef[];
  receipt_not_needed: boolean;
  eligible: boolean | null;
  missing: string[];
}

export interface FundingOverview {
  project_id: string;
  date_from: string;
  date_to: string;
  rows: FundingRow[];
  income: string;
  expense: string;
  balance: string;
  budget: string | null;
  budget_remaining: string | null;
  own_share: string | null;
  missing_count: number;
  not_finalized: number;
  not_eligible: number;
  eligible_labels: string[];
  complete: boolean;
  period_closed: boolean;
  created: string;
}

/** Anteil des Budgets, der ausgegeben ist, in ganzen Prozent (ohne Gleitkomma bei den Beträgen). */
export function budgetUsedPercent(budget: string | null, expense: string): number | null {
  if (!budget) return null;
  const cents = (v: string) => {
    const m = /^(-?)(\d+)(?:\.(\d{1,2}))?$/.exec(v.trim());
    if (!m) return null;
    const n = Number(m[2]) * 100 + Number((m[3] ?? "").padEnd(2, "0"));
    return m[1] ? -n : n;
  };
  const b = cents(budget);
  const e = cents(expense);
  if (b === null || e === null || b <= 0) return null;
  return Math.round((e * 100) / b);
}

/** Text für den Stand der Nachweise einer Übersicht. */
export function proofState(
  ov: Pick<FundingOverview, "complete" | "missing_count" | "rows">,
): [string, string] {
  if (ov.rows.length === 0) return ["Keine Positionen", "muted"];
  if (ov.complete) return ["Nachweise vollständig", "ok"];
  return [ov.missing_count === 1 ? "1 Nachweis fehlt" : `${ov.missing_count} Nachweise fehlen`, "warn"];
}

/** Ob das Paket bei erneuter Erzeugung gleich bleibt: Zeitraum abgeschlossen und alle Positionen festgeschrieben. */
export function repeatable(ov: Pick<FundingOverview, "period_closed" | "not_finalized">): boolean {
  return ov.period_closed && ov.not_finalized === 0;
}

export function exportParams(
  from: string,
  to: string,
  format: "zip" | "pdf" | "csv" | "xlsx",
  redacted: boolean,
): URLSearchParams {
  const p = new URLSearchParams({ date_from: from, date_to: to, format });
  if (format === "zip" && redacted) p.set("redacted", "true");
  return p;
}
