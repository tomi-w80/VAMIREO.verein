/** Rechnungsentwürfe (Phase 0.3.1, V-B-04; Entscheidung B-12 „Entwurf mit Freigabe“). */

export type InvoiceStatus = "draft" | "approved" | "discarded";

export interface BillingMeta {
  statuses: Record<string, string>;
  origins: Record<string, string>;
  issues: Record<string, string>;
  max_backlog: number;
  can_prepare: boolean;
  can_approve: boolean;
  /** Vier-Augen-Prinzip bei der Freigabe eingeschaltet (B-11) */
  four_eyes: boolean;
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
  discarded: "",
};

/** Ansehen dürfen Personen mit billing.prepare oder billing.approve (siehe AuthContext.can mit „|“). */
export const BILLING_VIEW = "billing.prepare|billing.approve";

/** Hinweis an gesperrten Freigaben (B-11). */
export const FOUR_EYES_HINT =
  "Vier-Augen-Prinzip: Sie haben diesen Entwurf oder die zugrunde liegende Zuordnung bearbeitet. Die Freigabe muss eine andere Person erteilen.";
