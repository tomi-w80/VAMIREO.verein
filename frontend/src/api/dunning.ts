// Mahnwesen (0.7.1, V-B-07, C-1 bis C-8): Vorschläge, Entwürfe, Freigabe, Versand, Einstellungen.

export const DUNNING = "/finance/dunning";
export const DUNNING_INVALIDATE = [["dunning"], ["receivables"], ["receivable"], ["invoices"]];

export type LetterStatus = "draft" | "released" | "discarded";

export interface Freshness {
  has_bank_accounts: boolean;
  last_at: string | null;
  stale: boolean;
  stale_days: number;
}

export interface DunningMeta {
  can_prepare: boolean;
  can_approve: boolean;
  can_send: boolean;
  can_settings: boolean;
  four_eyes: boolean;
  level_labels: Record<string, string>;
  status_labels: Record<LetterStatus, string>;
  delivery_labels: Record<string, string>;
  freshness: Freshness;
  draft_count: number;
  unsent_count: number;
  print_open_count: number;
}

export interface Assessment {
  invoice_id: string;
  number: string;
  payer_id: string;
  payer_name: string;
  total: string;
  open_amount: string;
  due_date: string | null;
  level: number;
  level_label: string | null;
  next_level: number | null;
  next_label: string | null;
  anchor: string | null;
  eligible_on: string | null;
  /** Grund, warum die Rechnung (noch) nicht gemahnt wird; null = jetzt mahnbar */
  blocked: string | null;
}

export interface Proposal {
  payer_id: string;
  payer_name: string;
  member_number: string | null;
  email: string | null;
  level: number;
  level_label: string;
  total: string;
  fee: string;
  invoices: Assessment[];
  held: Assessment[];
}

export interface Proposals {
  ready: Proposal[];
  small: Proposal[];
  held: Assessment[];
  min_amount: string;
  freshness: Freshness;
}

export interface LetterBrief {
  id: string;
  status: LetterStatus;
  status_label: string;
  level: number;
  level_label: string;
  number: string | null;
  contact_id: string;
  contact_name: string;
  member_number: string | null;
  total: string;
  fee: string;
  invoice_count: number;
  letter_date: string | null;
  deadline: string | null;
  created_at: string;
  created_by: string | null;
  released_at: string | null;
  released_by: string | null;
  delivery_state: string | null;
  version: number;
}

export interface LetterItem {
  invoice_id: string;
  invoice_number: string;
  invoice_date: string;
  due_date: string;
  level: number;
  level_label: string;
  total: string;
  open_amount: string;
}

export interface LetterDelivery {
  id: string;
  sequence: number;
  channel: "email" | "print";
  status: "queued" | "print_open" | "printed" | "withdrawn";
  status_label: string;
  to_address: string | null;
  reason: string | null;
  message_status: string | null;
  requested_at: string;
  requested_by: string | null;
  printed_at: string | null;
}

export interface LetterDetail extends LetterBrief {
  items: LetterItem[];
  deliveries: LetterDelivery[];
  approval_blocked: boolean;
  stale_confirmed: boolean;
  discard_reason: string | null;
  fee_invoice_id: string | null;
  subject: string | null;
}

export interface PrintEntry {
  delivery_id: string;
  letter_id: string;
  number: string | null;
  level_label: string;
  contact_name: string;
  total: string;
  reason: string | null;
  requested_at: string;
}

export interface LevelText {
  subject: string;
  body: string;
}

export interface DunningSettings {
  waits: number[];
  deadline_days: number;
  min_amount: string;
  fees: string[];
  fee_revenue_item_id: string | null;
  texts: LevelText[];
  closing: string;
}

export interface DunningSettingsView extends DunningSettings {
  version: number;
  placeholders: Record<string, string>;
  sample_values: Record<string, string>;
  revenue_items: { id: string; name: string; active: boolean }[];
}

export const LETTER_BADGE: Record<LetterStatus, string> = {
  draft: "badge warn",
  released: "badge ok",
  discarded: "badge",
};

/** Bezeichnung der Stufe für die Einstellungen (1 = Zahlungserinnerung …). */
export const LEVEL_NAMES = ["Zahlungserinnerung", "1. Mahnung", "2. Mahnung"] as const;

/** Wartezeit-Beschriftung je Stufe (C-1). */
export const WAIT_LABELS = [
  "Zahlungserinnerung: Tage nach Fälligkeit",
  "1. Mahnung: Tage nach der Zahlungserinnerung",
  "2. Mahnung: Tage nach der 1. Mahnung",
] as const;

/** Platzhalter {name} im Text, die es nicht gibt (wie die Prüfung im Backend, für den Hinweis am Feld). */
export function unknownPlaceholders(text: string, known: Record<string, string>): string[] {
  const out: string[] = [];
  for (const m of text.matchAll(/\{([^{}]*)\}/g)) {
    const key = m[1] ?? "";
    if (!(key in known) && !out.includes(key)) out.push(key);
  }
  return out;
}

/** Vorschau eines Textes mit Beispielwerten. */
export function renderSample(text: string, values: Record<string, string>): string {
  return text.replace(/\{([^{}]*)\}/g, (all, key: string) => values[key] ?? all);
}

export function printPdfUrl(ids?: string[]): string {
  const q = new URLSearchParams();
  for (const id of ids ?? []) q.append("ids", id);
  const qs = q.toString();
  return `/api/internal/v1${DUNNING}/print-list/pdf${qs ? `?${qs}` : ""}`;
}
