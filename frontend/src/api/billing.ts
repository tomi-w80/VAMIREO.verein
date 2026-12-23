/** Rechnungen (Phase 0.3.1, V-B-04; Entscheidung B-12 „Entwurf mit Freigabe“; Festschreibung und Storno 0.3.3;
 * Versand per E-Mail, sonst Druckliste 0.3.4, B-13). */

import { API } from "./client";

export type InvoiceStatus = "draft" | "approved" | "finalized" | "cancelled" | "discarded";

export interface BillingMeta {
  statuses: Record<string, string>;
  origins: Record<string, string>;
  issues: Record<string, string>;
  max_backlog: number;
  can_prepare: boolean;
  can_approve: boolean;
  can_cancel: boolean;
  can_send: boolean;
  /** E-Mail-Versand eingerichtet (sys → E-Mail); sonst geht nur der Postweg */
  smtp_ready: boolean;
  /** Bezeichnungen der Versandzustände (DeliveryState) */
  delivery_states: Record<string, string>;
  /** Versände, die noch im Hintergrund vorbereitet werden */
  deliveries_pending: number;
  /** offene Einträge der Druckliste */
  print_open: number;
  /** Vier-Augen-Prinzip bei der Freigabe eingeschaltet (B-11) */
  four_eyes: boolean;
  /** Fehlende Voraussetzungen für jede Festschreibung (leer: keine) */
  finalize_problems: string[];
  /** Nächste Nummer je Dokumenttyp im laufenden Jahr (nur Anzeige) */
  next_numbers: Record<string, string>;
}

/** Abrechnungseinstellungen (B-11); ändern nur mit billing.settings */
export interface BillingSettings {
  four_eyes: boolean;
  /** Abrechnungsbeginn (Stichtag, B-15); früher beginnende Zeiträume bleiben bei WISO */
  billing_start: string | null;
  /** Format der E-Rechnung für Kontakte mit „Vorgabe des Vereins“ (OE-22); null = keine E-Rechnung */
  einvoice_default_format: "zugferd" | "xrechnung" | null;
  /** Lastschriftstapel nur durch eine zweite Person freigeben (F-5) */
  debit_four_eyes: boolean;
  /** Frist der Vorabinformation in Tagen (F-3) */
  prenotification_days: number;
  version: number;
  can_manage: boolean;
}

export interface BulkApproveResult {
  approved: number;
  skipped: number;
  /** wegen Vier-Augen-Prinzip nicht freigegeben (B-11) */
  blocked: number;
}

export interface BulkFinalizeResult {
  finalized: number;
  skipped: number;
  failed: number;
  messages: string[];
  numbers: string[];
}

export interface Cancellation {
  number: string;
  issue_date: string;
  reason: string;
  rebill: boolean;
  created_at: string;
}

export type DeliveryState =
  | "pending"
  | "email_waiting"
  | "email_sent"
  | "email_failed"
  | "print_open"
  | "printed"
  | "withdrawn"
  | "failed";

/** Versand einer Rechnung bzw. ihres Stornos (B-13) */
export interface Delivery {
  id: string;
  kind: "invoice" | "cancellation";
  sequence: number;
  channel: "email" | "print";
  state: DeliveryState;
  to_address: string | null;
  reason: string | null;
  error: string | null;
  requested_at: string;
  processed_at: string | null;
  printed_at: string | null;
}

export interface SendPreview {
  total: number;
  email: number;
  print: number;
  no_email: number;
  invalid_email: number;
  cancellations: number;
  smtp_ready: boolean;
}

export interface BulkSendResult extends SendPreview {
  requested: number;
  skipped: number;
}

export interface PrintItem {
  delivery_id: string;
  invoice_id: string;
  kind: "invoice" | "cancellation";
  number: string;
  invoice_number: string;
  recipient_name: string;
  address: string[];
  total: string;
  reason: string | null;
  requested_at: string;
}

export interface PrintList {
  items: PrintItem[];
  pending: number;
}

/** Position einer Rechnung über Erlöse (0.3.5) */
export interface InvoiceLine {
  position: number;
  revenue_item_id: string;
  label: string;
  detail: string | null;
  quantity: string;
  unit: string | null;
  unit_price: string;
  net_amount: string;
  tax_category: "S" | "E" | "O";
  tax_rate: string;
  tax_note: string | null;
}

export interface TaxGroup {
  category: "S" | "E" | "O";
  rate: string;
  net: string;
  tax: string;
  note: string | null;
  label: string;
}

export interface Invoice {
  id: string;
  /** null bei Rechnungen über Erlöse */
  member_contribution_id: string | null;
  contact_id: string;
  contact_name: string;
  recipient_contact_id: string;
  recipient_name: string;
  /** Beitrag bzw. bei Rechnungen über Erlöse die erste Position („Raummiete (+1)“) */
  contribution_type_name: string;
  interval: string | null;
  /** Abrechnungszeitraum bzw. Leistungsdatum/-zeitraum (Rechnung über Erlöse) */
  period_start: string;
  period_end: string;
  invoice_date: string;
  due_date: string | null;
  base_amount: string;
  additional_amount: string;
  total: string;
  /** z. B. „anteilig 5 von 12 Monaten“ (Abrechnung nach Geschäftsjahr); null bei vollem Betrag */
  share_label: string | null;
  status: InvoiceStatus;
  origin: string;
  created_at: string;
  approved_at: string | null;
  discarded_at: string | null;
  discard_reason: string | null;
  version: number;
  /** Vier-Augen-Prinzip: die angemeldete Person hat diesen Entwurf vorbereitet und darf ihn nicht freigeben (B-11) */
  approval_blocked: boolean;
  /** Festschreibung (0.3.3) */
  document_type: string;
  document_title: string | null;
  number: string | null;
  issue_date: string | null;
  finalized_at: string | null;
  payment_reference: string | null;
  cancellation: Cancellation | null;
  /** Versände, älteste zuerst (0.3.4) */
  deliveries: Delivery[];
  /** Rechnung bzw. Storno ist noch zu versenden */
  unsent: boolean;
  /** Zahlungsstand (0.4.0), nur bei festgeschriebenen Rechnungen */
  payment_status: "open" | "partial" | "paid" | null;
  open_amount: string | null;
  overdue: boolean;
  /** Rechnungen über Erlöse (0.3.5): base_amount = Summe netto */
  tax_total: string;
  tax_groups: TaxGroup[];
  lines: InvoiceLine[];
  /** Texte des Entwurfs (Betreff, Einleitung, Schluss, Zahlungshinweis) */
  texts: Record<"subject" | "intro" | "closing" | "payment_note", string> | null;
  payment_term_id: string | null;
  /** E-Rechnung (0.3.8): Format, Käuferreferenz, Empfangsadresse und die geprüften, archivierten Dateien */
  einvoice_format: "xrechnung" | "zugferd" | null;
  buyer_reference: string | null;
  einvoice_email: string | null;
  einvoices: EInvoiceFile[];
}

export interface EInvoiceFile {
  kind: "invoice" | "cancellation";
  format: "xrechnung" | "zugferd";
  number: string;
  sha256: string;
  validator: string;
  created_at: string;
}

export const EINVOICE_LABELS = { xrechnung: "XRechnung", zugferd: "ZUGFeRD" } as const;

/** Dokumenttyp „Rechnung“ über selbst hinterlegte Erlöse (S-1, S-2) */
export const isRevenue = (inv: Invoice) => inv.document_type === "invoice";

export interface InvoicePage {
  items: Invoice[];
  total_count: number;
  sum_total: string;
  page: number;
  page_size: number;
}

export interface BillingIssue {
  assignment_id: string;
  contact_id: string;
  contact_name: string;
  contribution_type_name: string;
  period_start: string;
  code: string;
  message: string;
}

export interface DueInfo {
  today: string;
  due_count: number;
  due_sum: string;
  /** beitragsfreie Zeiträume, die ohne Rechnung übersprungen werden (B-10) */
  free_count: number;
  /** Zeiträume vor dem Abrechnungsbeginn, die ohne Rechnung übersprungen werden (B-15) */
  before_start_count: number;
  billing_start: string | null;
  issues: BillingIssue[];
}

export interface GenerateResult {
  created: number;
  already_billed: number;
  skipped_locked: number;
  free_periods: number;
  before_start: number;
  issues: BillingIssue[];
}

export const INVOICE_BADGE: Record<InvoiceStatus, string> = {
  draft: "warn",
  approved: "ok",
  finalized: "ok",
  cancelled: "",
  discarded: "",
};

/** Ansehen dürfen Personen mit billing.prepare, billing.approve, invoices.cancel oder invoices.send
 * (AuthContext.can mit „|“). */
export const BILLING_VIEW = "billing.prepare|billing.approve|invoices.cancel|invoices.send";

/** Hinweis an gesperrten Freigaben (B-11). */
export const FOUR_EYES_HINT =
  "Vier-Augen-Prinzip: Sie haben diesen Entwurf oder die zugrunde liegende Zuordnung bearbeitet. Die Freigabe muss eine andere Person erteilen.";

/** PDF einer festgeschriebenen Rechnung bzw. ihres Stornos (beim ersten Abruf erzeugt, danach archiviert). */
export const invoicePdfUrl = (id: string) => `${API}/billing/invoices/${id}/pdf`;
export const cancellationPdfUrl = (id: string) => `${API}/billing/invoices/${id}/cancellation.pdf`;
/** Archivierte E-Rechnung (XML) und Prüfbericht der KoSIT; kind „cancellation“ = Gutschrift zum Storno (0.3.8) */
export const einvoiceUrl = (id: string, kind: "invoice" | "cancellation" = "invoice") =>
  `${API}/billing/invoices/${id}/einvoice.xml?kind=${kind}`;
export const einvoiceReportUrl = (id: string, kind: "invoice" | "cancellation" = "invoice") =>
  `${API}/billing/invoices/${id}/einvoice-report.xml?kind=${kind}`;
/** Sammel-PDF der Druckliste: ohne ids alle offenen Einträge */
export const printListPdfUrl = (ids?: string[]) =>
  `${API}/billing/print-list.pdf` +
  (ids && ids.length ? "?" + new URLSearchParams(ids.map((i) => ["ids", i])).toString() : "");

/** Badge-Klasse je Versandzustand */
export const DELIVERY_BADGE: Record<DeliveryState, string> = {
  pending: "warn",
  email_waiting: "warn",
  email_sent: "ok",
  email_failed: "err",
  print_open: "warn",
  printed: "ok",
  withdrawn: "",
  failed: "err",
};
