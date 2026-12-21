/** Rechnungen (Phase 0.3.1, V-B-04; Entscheidung B-12 „Entwurf mit Freigabe“; Festschreibung und Storno 0.3.3). */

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

export interface Invoice {
  id: string;
  member_contribution_id: string;
  contact_id: string;
  contact_name: string;
  recipient_contact_id: string;
  recipient_name: string;
  contribution_type_name: string;
  interval: string;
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
}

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

/** Ansehen dürfen Personen mit billing.prepare, billing.approve oder invoices.cancel (AuthContext.can mit „|“). */
export const BILLING_VIEW = "billing.prepare|billing.approve|invoices.cancel";

/** Hinweis an gesperrten Freigaben (B-11). */
export const FOUR_EYES_HINT =
  "Vier-Augen-Prinzip: Sie haben diesen Entwurf oder die zugrunde liegende Zuordnung bearbeitet. Die Freigabe muss eine andere Person erteilen.";

/** PDF einer festgeschriebenen Rechnung bzw. ihres Stornos (beim ersten Abruf erzeugt, danach archiviert). */
export const invoicePdfUrl = (id: string) => `${API}/billing/invoices/${id}/pdf`;
export const cancellationPdfUrl = (id: string) => `${API}/billing/invoices/${id}/cancellation.pdf`;
