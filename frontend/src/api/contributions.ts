// Typen und Hilfen für Beiträge und Spenden (Phase 0.3.0). Beträge kommen als Zeichenkette (Decimal) vom Server
// und werden nie als Gleitkommazahl gerechnet (V-K-01).

export interface PlaceholderMeta {
  name: string;
  description: string;
  available: boolean;
  sample: string;
}

export interface ContributionMeta {
  intervals: Record<string, string>;
  kinds: Record<string, string>;
  payment_methods: Record<string, string>;
  placeholders: PlaceholderMeta[];
  can_write: boolean;
  billing_bases: Record<string, string>;
  prorations: Record<string, string>;
  /** Beginnmonat des Geschäftsjahres (sys → Organisation) */
  fiscal_year_start_month: number;
}

export interface Rate {
  id: string;
  valid_from: string;
  amount: string;
  note: string | null;
  deletable: boolean;
}

export interface ContributionType {
  id: string;
  name: string;
  kind: string;
  description: string | null;
  default_interval: string;
  exclusive_group: string | null;
  default_payment_term_id: string | null;
  default_text_template_id: string | null;
  active: boolean;
  billing_basis: string;
  proration: string;
  free_last_months: number | null;
  prorate_additional: boolean;
  portal_offered: boolean;
  portal_proof: boolean;
  version: number;
  current_amount: string | null;
  next_rate: Rate | null;
  rates: Rate[];
  assigned_count: number;
}

export interface PaymentTerm {
  id: string;
  name: string;
  method: string;
  due_days: number;
  is_default: boolean;
  active: boolean;
  version: number;
}

export interface Problem {
  field: string;
  message: string;
  severity: "error" | "warning";
}

export interface TextTemplate {
  id: string;
  name: string;
  title: string;
  line_label: string;
  intro: string;
  closing: string;
  payment_note: string;
  is_default: boolean;
  active: boolean;
  version: number;
  problems: Problem[];
}

export interface TemplatePreview {
  title: string;
  line_label: string;
  intro: string;
  closing: string;
  payment_note: string;
  problems: Problem[];
}

export interface NextInvoice {
  invoice_date: string;
  period_from: string;
  period_to: string;
  base_amount: string | null;
  additional_amount: string;
  total: string | null;
  due_date: string | null;
  /** z. B. „anteilig 5 von 12 Monaten“; null bei vollem Betrag */
  share_label: string | null;
}

export type AssignmentState = "active" | "future" | "ended";

export interface Assignment {
  id: string;
  contact_id: string;
  contribution_type_id: string;
  contribution_type_name: string;
  kind: string;
  additional_amount: string;
  interval: string;
  valid_from: string;
  valid_to: string | null;
  next_invoice_date: string | null;
  payer_contact_id: string | null;
  payer_name: string | null;
  payment_term_id: string | null;
  payment_term_name: string | null;
  text_template_id: string | null;
  text_template_name: string | null;
  note: string | null;
  overlap_reason: string | null;
  previous_id: string | null;
  state: AssignmentState;
  next_invoice: NextInvoice | null;
  version: number;
}

export interface AssignmentList {
  can_write: boolean;
  items: Assignment[];
}

export const STATE_LABELS: Record<AssignmentState, string> = {
  active: "Aktiv",
  future: "Künftig",
  ended: "Beendet",
};
export const STATE_BADGE: Record<AssignmentState, string> = { active: "ok", future: "warn", ended: "" };

export const TEMPLATE_FIELDS = [
  ["title", "Titel"],
  ["line_label", "Positionsbezeichnung"],
  ["intro", "Einleitung"],
  ["payment_note", "Zahlungshinweis"],
  ["closing", "Schluss"],
] as const;

/** Betrag aus dem Server (z. B. "1234.50") für die Anzeige. Nur zur Darstellung, nicht zum Rechnen. */
export function formatEuro(v: string | null | undefined): string {
  if (v === null || v === undefined || v === "") return "–";
  const [int = "0", frac = ""] = v.split(".");
  // Ganzzahl- und Nachkommateil getrennt formatieren, damit keine Rundung über Gleitkommazahlen entsteht
  const cents = (frac + "00").slice(0, 2);
  const negative = int.startsWith("-");
  const digits = negative ? int.slice(1) : int;
  const grouped = digits.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return `${negative ? "-" : ""}${grouped},${cents} €`;
}

/** Eingabe „12,50“ oder „12.50“ in das Serverformat „12.50“; ungültige Eingaben bleiben erhalten (Server prüft). */
export function parseEuro(input: string): string {
  const v = input.trim().replace(/\s|€/g, "");
  if (/^\d{1,3}(\.\d{3})+(,\d{1,2})?$/.test(v)) return v.replace(/\./g, "").replace(",", ".");
  return v.replace(",", ".");
}

/** Serverformat „12.50“ in die Eingabeform „12,50“. */
export const euroInput = (v: string | null | undefined) => (v ? v.replace(".", ",") : "");
