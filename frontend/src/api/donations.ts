// Spenden und Zuwendungsbestätigungen (0.7.3, V-S-01, Entscheidungen E-1 bis E-8).

export const DONATIONS = "/donations";
export const DONATIONS_INVALIDATE = [["donations"], ["finance"], ["receivables"]];

export type ReceiptStatus = "draft" | "released" | "cancelled" | "discarded";
export type ZuwendungState = "open" | "confirmed" | "all";

export interface Exemption {
  kind: "notice" | "assessment_60a" | null;
  kind_label: string | null;
  notice_date: string | null;
  valid_until: string | null;
  /** Gründe, warum keine Bestätigung freigegeben werden kann (E-6); leer = alles vorhanden */
  problems: string[];
}

export interface DonationsMeta {
  can_manage: boolean;
  can_confirm: boolean;
  members_deductible: boolean;
  signature_mode: "signature" | "machine";
  exemption: Exemption;
  kind_labels: Record<string, string>;
  status_labels: Record<ReceiptStatus, string>;
  delivery_labels: Record<string, string>;
  default_year: number;
  draft_count: number;
  unsent_count: number;
  print_open_count: number;
}

export interface Zuwendung {
  source: "allocation" | "donation";
  id: string;
  contact_id: string;
  contact_name: string;
  contact_number: string | null;
  kind: "donation" | "membership_fee";
  kind_label: string;
  donation_date: string;
  amount: string;
  label: string;
  purpose: string | null;
  invoice_id: string | null;
  invoice_number: string | null;
  receipt_id: string | null;
  receipt_number: string | null;
  receipt_status: ReceiptStatus | null;
  /** Version der Spende von Hand (nur source = donation), für das Stornieren */
  donation_version: number | null;
}

export interface Incoming {
  id: string;
  account_name: string;
  booking_date: string;
  amount: string;
  unallocated: string;
  counterparty_name: string | null;
  purpose: string | null;
}

export interface ContactChoice {
  id: string;
  number: string | null;
  name: string;
  city: string | null;
  address_complete: boolean;
}

export interface Proposal {
  contact_id: string;
  contact_name: string;
  contact_number: string | null;
  count: number;
  total: string;
  problems: string[];
}

export interface ReceiptBrief {
  id: string;
  kind: "single" | "collective";
  year: number;
  status: ReceiptStatus;
  status_label: string;
  number: string | null;
  receipt_date: string | null;
  contact_id: string;
  contact_name: string;
  contact_number: string | null;
  total: string;
  item_count: number;
  signature_mode: "signature" | "machine";
  created_at: string;
  created_by: string | null;
  released_at: string | null;
  released_by: string | null;
  delivery_state: string | null;
  has_issues: boolean;
  version: number;
}

export interface ReceiptItem {
  position: number;
  kind: string;
  kind_label: string;
  donation_date: string;
  amount: string;
  label: string;
  purpose: string | null;
}

export interface ReceiptDelivery {
  id: string;
  sequence: number;
  channel: "email" | "print";
  status: string;
  status_label: string;
  to_address: string | null;
  reason: string | null;
  message_status: string | null;
  requested_at: string;
  requested_by: string | null;
  printed_at: string | null;
}

export interface ReceiptDetail extends ReceiptBrief {
  items: ReceiptItem[];
  deliveries: ReceiptDelivery[];
  issues: string[];
  release_problems: string[];
  members_deductible: boolean;
  cancel_reason: string | null;
  cancelled_at: string | null;
  discard_reason: string | null;
}

export interface PrintEntry {
  delivery_id: string;
  receipt_id: string;
  number: string | null;
  kind: "single" | "collective";
  contact_name: string;
  total: string;
  reason: string | null;
  requested_at: string;
}

export interface DonationSettings {
  members_deductible: boolean;
  signature_mode: "signature" | "machine";
  machine_notified: boolean;
  signatory_name: string | null;
  signatory_function: string | null;
  place: string | null;
  version: number;
}

export const RECEIPT_BADGE: Record<ReceiptStatus, string> = {
  draft: "badge warn",
  released: "badge ok",
  cancelled: "badge err",
  discarded: "badge",
};

export const RECEIPT_KIND_LABELS: Record<ReceiptBrief["kind"], string> = {
  single: "Einzelbestätigung",
  collective: "Sammelbestätigung",
};

/** Zustand einer Zuwendung für die Liste: offen, im Entwurf oder bestätigt (mit Nummer). */
export function zuwendungState(z: Pick<Zuwendung, "receipt_status" | "receipt_number">): string {
  if (z.receipt_status === "released") return `bestätigt (${z.receipt_number ?? "–"})`;
  if (z.receipt_status === "draft") return "im Entwurf";
  return "offen";
}

/** Auswählbare Jahre: das laufende und die vier Jahre davor, neueste zuerst. */
export function yearChoices(current: number, count = 5): number[] {
  return Array.from({ length: count }, (_, i) => current - i);
}

export function receiptPdfUrl(id: string): string {
  return `/api/internal/v1${DONATIONS}/receipts/${id}/pdf`;
}

export function printPdfUrl(ids?: string[]): string {
  const q = new URLSearchParams();
  for (const id of ids ?? []) q.append("ids", id);
  const qs = q.toString();
  return `/api/internal/v1${DONATIONS}/print-list/pdf${qs ? `?${qs}` : ""}`;
}
