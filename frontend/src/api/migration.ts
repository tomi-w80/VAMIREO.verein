/**
 * Datenübernahme (0.9.0, V-I-06, AT-15, M-1 bis M-8): Stichtag und Abstimmungsprotokolle mit Vergleichswerten aus WISO.
 * Werte kommen als Zeichenkette vom Server („12.50“, „42“); verglichen wird nur in ganzen Cent bzw. Stück, nie als
 * Gleitkommazahl.
 */
import { centsToApi, toCents } from "./accounting";

export type ReconciliationStatus = "draft" | "submitted" | "confirmed";
export type RowStatus = "match" | "deviation" | "missing";
export type Unit = "count" | "amount";

export interface ReconciliationSummary {
  id: string;
  title: string;
  cutoff_date: string;
  status: ReconciliationStatus;
  created_at: string;
  created_by: string | null;
  submitted_at: string | null;
  confirmed_at: string | null;
  confirmed_by: string[];
  match: number | null;
  deviation: number | null;
  missing: number | null;
}

export interface MigrationOverview {
  cutoff_date: string | null;
  settings_version: number;
  billing_start: string | null;
  fiscal_year_start_month: number;
  hints: string[];
  items: ReconciliationSummary[];
}

export interface ReconciliationRow {
  key: string;
  group: string;
  label: string;
  unit: Unit;
  app: string | null;
  wiso: string | null;
  difference: string | null;
  status: RowStatus;
  reason: string | null;
  needs_reason: boolean;
  free: boolean;
}

export interface ReconciliationDetail extends ReconciliationSummary {
  rows: ReconciliationRow[];
  hints: string[];
  version: number;
  submitted_by: string | null;
  first_confirmed_by_me: boolean;
  confirmations: { name: string; at: string }[];
  rejected_at: string | null;
  rejected_by: string | null;
  reject_reason: string | null;
  min_reason: number;
}

export const STATUS_LABELS: Record<ReconciliationStatus, string> = {
  draft: "Entwurf",
  submitted: "vorgelegt",
  confirmed: "bestätigt",
};

export const ROW_STATUS: Record<RowStatus, { label: string; badge: string }> = {
  match: { label: "stimmt überein", badge: "badge ok" },
  deviation: { label: "weicht ab", badge: "badge err" },
  missing: { label: "nicht verglichen", badge: "badge warn" },
};

export const FREE_GROUP = "Weitere Vergleiche";

/**
 * Eingabe in Ganzzahl (Stück bzw. Cent): Anzahlen ohne Nachkommastellen (Tausenderpunkte erlaubt), Beträge wie
 * „1.234,56“ oder „-12,5“. Leer → null, ungültig → undefined.
 */
export function parseValue(input: string, unit: Unit): number | null | undefined {
  const v = input.trim();
  if (!v) return null;
  if (unit === "amount") return toCents(v) ?? undefined;
  const t = v.replace(/\./g, "");
  if (!/^\d{1,9}$/.test(t)) return undefined;
  return Number(t);
}

/** Ganzzahl (Stück bzw. Cent) in das Serverformat. */
export function toApi(n: number, unit: Unit): string {
  return unit === "amount" ? centsToApi(n) : String(n);
}

/** Serverwert in Ganzzahl (Stück bzw. Cent). */
export function fromApi(v: string | null, unit: Unit): number | null {
  if (v === null) return null;
  return unit === "amount" ? toCents(v) : Number(v.split(".")[0] ?? "");
}

/** Serverwert für ein Eingabefeld: Beträge mit Komma, Anzahlen als Zahl. */
export function inputValue(v: string | null, unit: Unit): string {
  if (v === null) return "";
  return unit === "amount" ? v.replace(".", ",") : (v.split(".")[0] ?? "");
}

const count = new Intl.NumberFormat("de-DE", { maximumFractionDigits: 0 });
const money = new Intl.NumberFormat("de-DE", { style: "currency", currency: "EUR" });

/** Anzeige einer Ganzzahl (Stück bzw. Cent); Cent werden erst bei der Anzeige geteilt. */
export function formatValue(n: number | null, unit: Unit, signed = false): string {
  if (n === null) return "–";
  const text = unit === "amount" ? money.format(n / 100) : count.format(n);
  return signed && n > 0 ? `+${text}` : text;
}

/** Ergebnis einer Zeile wie auf dem Server: Abweichung = WISO − VAMIREO.verein; ohne WISO-Wert „nicht verglichen“. */
export function rowState(
  app: number | null,
  wiso: number | null,
): { status: RowStatus; difference: number | null } {
  if (wiso === null || app === null) return { status: "missing", difference: null };
  const difference = wiso - app;
  return { status: difference === 0 ? "match" : "deviation", difference };
}

/** Ob eine Begründung fehlt (M-3: jede Abweichung und jeder fehlende WISO-Wert braucht mindestens `min` Zeichen). */
export function reasonMissing(status: RowStatus, reason: string, min: number): boolean {
  return status !== "match" && reason.trim().length < min;
}

/** Zeilen nach Gruppe in der Reihenfolge des Servers. */
export function groupRows<T extends { group: string }>(rows: T[]): [string, T[]][] {
  const out = new Map<string, T[]>();
  for (const r of rows) out.set(r.group, [...(out.get(r.group) ?? []), r]);
  return [...out.entries()];
}

/** Erster Tag eines Geschäftsjahres (M-8): 1. des Monats, mit dem das Geschäftsjahr beginnt. */
export function isFiscalYearStart(day: string, startMonth: number): boolean {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(day);
  return !!m && Number(m[3]) === 1 && Number(m[2]) === startMonth;
}
