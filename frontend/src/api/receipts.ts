// Belege (0.5.2, V-D-01, V-D-02): Belegeingang, Kontoauszüge als PDF, Belegstatus je Umsatz.
import { API } from "./client";

export type DocType =
  "invoice" | "delivery_note" | "bank_statement" | "payment_proof" | "funding_notice" | "other";
export type ReceiptStatus = "present" | "missing" | "not_needed";

export const DOC_TYPES: { value: DocType; label: string }[] = [
  { value: "invoice", label: "Rechnung" },
  { value: "delivery_note", label: "Lieferschein" },
  { value: "bank_statement", label: "Kontoauszug" },
  { value: "payment_proof", label: "Zahlungsnachweis" },
  { value: "funding_notice", label: "Förderbescheid" },
  { value: "other", label: "Sonstiges" },
];

export const RECEIPT_STATUS: Record<ReceiptStatus, [string, string]> = {
  present: ["vorhanden", "badge ok"],
  missing: ["fehlt", "badge warn"],
  not_needed: ["nicht nötig", "badge"],
};

/** Erlaubte Dateien (P-9); die Prüfung erfolgt serverseitig am Inhalt. */
export const ACCEPT = ".pdf,.xml,.jpg,.jpeg,.png,.webp,.docx,.xlsx";
export const MAX_BYTES = 20 * 1024 * 1024;

export interface DocLink {
  id: string;
  transaction_id: string;
  account_name: string;
  booking_date: string;
  amount: string;
  counterparty_name: string | null;
  purpose: string | null;
  split_position: number | null;
  source: "manual" | "statement";
  receipt_number: string | null;
  removable: boolean;
}

export interface ReceiptDocument {
  id: string;
  doc_type: DocType;
  type_label: string;
  number: string | null;
  doc_date: string | null;
  issuer: string | null;
  description: string | null;
  amount: string | null;
  file_name: string;
  kind: string;
  mime_type: string;
  file_size: number;
  sha256: string;
  previewable: boolean;
  einvoice_syntax: "ubl" | "cii" | null;
  account_id: string | null;
  account_name: string | null;
  statement_number: string | null;
  period_from: string | null;
  period_to: string | null;
  opening_balance: string | null;
  closing_balance: string | null;
  retain_until: string;
  created_at: string;
  created_by_name: string | null;
  discarded_at: string | null;
  discard_reason: string | null;
  link_count: number;
  frozen: boolean;
  discardable: boolean;
  /** geschwärzte Kopie dieses Belegs (0.5.4, P-13) */
  redacted_of_id?: string | null;
  version: number;
}

export interface RedactedCopy {
  id: string;
  file_name: string;
  created_at: string;
  created_by_name: string | null;
}

export interface ReceiptDocumentDetail extends ReceiptDocument {
  links: DocLink[];
  prefilled: string[];
  redacted_copies?: RedactedCopy[];
}

export interface ReceiptDocumentList {
  items: ReceiptDocument[];
  total: number;
  counts: Record<string, number>;
}

export interface TransactionDoc {
  link_id: string;
  document_id: string;
  type_label: string;
  doc_type: DocType;
  number: string | null;
  doc_date: string | null;
  issuer: string | null;
  file_name: string;
  kind: string;
  previewable: boolean;
  split_position: number | null;
  source: "manual" | "statement";
  statement_number: string | null;
}

export interface TransactionReceipts {
  transaction_id: string;
  receipt_status: ReceiptStatus;
  exemption_reason: string | null;
  documents: TransactionDoc[];
  editable: boolean;
}

export const fileUrl = (id: string, inline = false) =>
  `${API}/accounting/documents/${id}/file${inline ? "?inline=true" : ""}`;

/** Dateigröße lesbar (z. B. „1,2 MB“). */
export function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toLocaleString("de-DE", { maximumFractionDigits: 1 })} MB`;
}

/** Kurzbezeichnung eines Belegs für Listen. */
export function docLabel(d: {
  type_label: string;
  number: string | null;
  statement_number?: string | null;
  file_name: string;
}) {
  const nr = d.number ?? d.statement_number;
  return nr ? `${d.type_label} ${nr}` : `${d.type_label} (${d.file_name})`;
}

export const PREFILL_LABEL: Record<string, string> = {
  number: "Nummer",
  issuer: "Aussteller",
  doc_date: "Datum",
  amount: "Betrag",
};

/** Formulardaten für den Upload; leere Felder werden nicht gesendet. */
export function uploadForm(file: File, fields: Record<string, string | number | null | undefined>): FormData {
  const fd = new FormData();
  fd.append("file", file);
  for (const [k, v] of Object.entries(fields)) {
    if (v !== null && v !== undefined && String(v).trim() !== "") fd.append(k, String(v).trim());
  }
  return fd;
}
