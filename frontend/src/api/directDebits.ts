// SEPA-Lastschrift (0.4.2, V-F-06): Kandidaten, Stapel, Datei pain.008.001.08, Gutschrift, Rücklastschrift.

export type BatchStatus = "prepared" | "approved" | "exported" | "booked" | "cancelled";
export type ItemStatus = "pending" | "paid" | "returned" | "cancelled";

export interface DebitMeta {
  can_prepare: boolean;
  can_approve: boolean;
  four_eyes: boolean;
  prenotification_days: number;
  batch_statuses: Record<BatchStatus, string>;
  item_statuses: Record<ItemStatus, string>;
  return_reasons: Record<string, string>;
  suggested_date: string;
  creditor_id_missing: boolean;
}

export interface DebitCandidate {
  invoice_id: string;
  number: string | null;
  contact_id: string;
  name: string;
  member_number: string | null;
  amount: string;
  due_date: string | null;
  sent_on: string | null;
  mandate_reference: string | null;
  /** Grund, warum die Rechnung am Einzugstag nicht eingezogen werden kann (null = möglich) */
  problem: string | null;
}

export interface BatchBrief {
  id: string;
  collection_date: string;
  status: BatchStatus;
  account_name: string;
  count: number;
  total: string;
  note: string | null;
  created_at: string;
  created_by: string | null;
  exported_at: string | null;
  version: number;
}

export interface DebitItem {
  id: string;
  invoice_id: string;
  invoice_number: string | null;
  contact_id: string;
  debtor_name: string;
  iban_masked: string;
  mandate_reference: string;
  amount: string;
  end_to_end_id: string;
  remittance: string;
  status: ItemStatus;
  return_reason_code: string | null;
  return_note: string | null;
}

export interface BatchDetail extends BatchBrief {
  creditor_account_id: string;
  message_id: string | null;
  file_name: string | null;
  file_sha256: string | null;
  approved_at: string | null;
  approved_by: string | null;
  exported_by: string | null;
  booked_at: string | null;
  cancelled_at: string | null;
  cancel_reason: string | null;
  settlement_transaction_id: string | null;
  approval_blocked: boolean;
  items: DebitItem[];
}

export interface OpenCredit {
  id: string;
  booking_date: string;
  amount: string;
  rest: string;
  counterparty_name: string | null;
  purpose: string | null;
}

export interface ReturnDebit {
  id: string;
  booking_date: string;
  amount: string;
  purpose: string | null;
}

export const BATCH_BADGE: Record<BatchStatus, string> = {
  prepared: "badge",
  approved: "badge warn",
  exported: "badge warn",
  booked: "badge ok",
  cancelled: "badge err",
};

export const ITEM_BADGE: Record<ItemStatus, string> = {
  pending: "badge",
  paid: "badge ok",
  returned: "badge err",
  cancelled: "badge",
};

/** Summe der gewählten Kandidaten als Zeichenkette mit zwei Nachkommastellen (ohne Gleitkomma-Rundung). */
export function sumAmounts(amounts: string[]): string {
  const cents = amounts.reduce((acc, a) => {
    const [euro = "0", frac = ""] = a.split(".");
    const sign = euro.startsWith("-") ? -1n : 1n;
    return acc + sign * (BigInt(euro.replace("-", "")) * 100n + BigInt((frac + "00").slice(0, 2)));
  }, 0n);
  const neg = cents < 0n;
  const abs = neg ? -cents : cents;
  return `${neg ? "-" : ""}${abs / 100n}.${String(abs % 100n).padStart(2, "0")}`;
}
