/** Vereinskonten, Kassenbuch und offene Posten (Phase 0.4.0, docs/KONZEPT_PHASE_0.4.md).
 * Es gibt keine Verbindung zu einer Bank: Bankumsätze kommen ab 0.4.1 per Kontoauszug-Import. */

export type AccountKind = "bank" | "cash";

export const ACCOUNT_KIND_LABELS: Record<AccountKind, string> = { bank: "Bankkonto", cash: "Kasse" };

export interface FinanceAccount {
  id: string;
  kind: AccountKind;
  name: string;
  iban: string | null;
  iban_formatted: string | null;
  bic: string | null;
  bank_name: string | null;
  holder: string | null;
  currency: string;
  opening_balance: string;
  opening_date: string;
  active: boolean;
  note: string | null;
  /** Anfangssaldo + erfasste Buchungen */
  balance: string;
  last_booking_date: string | null;
  has_transactions: boolean;
  updated_at: string;
  version: number;
}

export interface FinanceAccountIn {
  kind: AccountKind;
  name: string;
  iban: string | null;
  bic: string | null;
  bank_name: string | null;
  holder: string | null;
  opening_balance: string;
  opening_date: string;
  active: boolean;
  note: string | null;
}

export interface AllocationBrief {
  id: string;
  invoice_id: string;
  invoice_number: string | null;
  amount: string;
  released: boolean;
}

export interface AccountTransaction {
  id: string;
  account_id: string;
  booking_date: string;
  value_date: string | null;
  /** + Eingang, − Ausgang */
  amount: string;
  counterparty_name: string | null;
  purpose: string | null;
  source: string;
  reverses_id: string | null;
  reversal_reason: string | null;
  reversed: boolean;
  running_balance: string | null;
  allocated: string;
  unallocated: string;
  allocations: AllocationBrief[];
  created_at: string;
}

export interface TransactionPage {
  account: FinanceAccount;
  items: AccountTransaction[];
  sum_in: string;
  sum_out: string;
}

export interface OpenIncoming {
  id: string;
  account_id: string;
  account_name: string;
  booking_date: string;
  amount: string;
  unallocated: string;
  counterparty_name: string | null;
  purpose: string | null;
}

export type PaymentStatus = "open" | "partial" | "paid";

export const PAYMENT_STATUS_LABELS: Record<PaymentStatus, string> = {
  open: "offen",
  partial: "teilweise bezahlt",
  paid: "ausgeglichen",
};

/** Badge-Klasse für den Zahlungsstatus; überfällige offene Posten als Fehler hervorheben. */
export function paymentBadge(status: PaymentStatus, overdue: boolean): string {
  if (status === "paid") return "ok";
  return overdue ? "err" : "warn";
}

export function paymentLabel(status: PaymentStatus, overdue: boolean): string {
  return overdue ? `${PAYMENT_STATUS_LABELS[status]}, überfällig` : PAYMENT_STATUS_LABELS[status];
}

export type ReceivableState = "open" | "overdue" | "partial" | "paid" | "all";

export const RECEIVABLE_FILTERS: [ReceivableState, string][] = [
  ["open", "Offen"],
  ["overdue", "Überfällig"],
  ["partial", "Teilweise bezahlt"],
  ["paid", "Ausgeglichen"],
  ["all", "Alle"],
];

export interface Receivable {
  invoice_id: string;
  document_type: string;
  number: string | null;
  issue_date: string | null;
  due_date: string | null;
  contact_id: string;
  contact_name: string;
  recipient_contact_id: string;
  recipient_name: string;
  total: string;
  paid: string;
  settled: string;
  open_amount: string;
  payment_status: PaymentStatus;
  overdue: boolean;
  days_overdue: number;
  aging: string;
}

export interface ReceivablePage {
  items: Receivable[];
  total_count: number;
  open_sum: string;
  aging: { key: string; label: string; amount: string }[];
  page: number;
  page_size: number;
}

export type SettlementKind = "external_payment" | "waiver" | "write_off";

export const SETTLEMENT_KIND_LABELS: Record<SettlementKind, string> = {
  external_payment: "Zahlung ohne erfassten Umsatz",
  waiver: "Erlass",
  write_off: "Ausbuchung (uneinbringlich)",
};

export interface AllocationEntry {
  id: string;
  transaction_id: string;
  account_name: string;
  booking_date: string;
  counterparty_name: string | null;
  purpose: string | null;
  amount: string;
  note: string | null;
  created_at: string;
  released_at: string | null;
  release_reason: string | null;
}

export interface SettlementEntry {
  id: string;
  kind: SettlementKind;
  kind_label: string;
  amount: string;
  settled_on: string;
  reason: string;
  created_at: string;
  revoked_at: string | null;
  revoke_reason: string | null;
}

export interface ReceivableDetail extends Receivable {
  allocations: AllocationEntry[];
  settlements: SettlementEntry[];
}

/** Kassenbuch: Betrag aus Richtung und positivem Betrag, z. B. ("out", "12,50") → "-12.50". */
export function signedAmount(direction: "in" | "out", amount: string): string {
  const v = amount.trim();
  return direction === "out" && v !== "" ? `-${v.replace(/^[-+]/, "")}` : v.replace(/^\+/, "");
}

/** Kleinerer der beiden Beträge im Serverformat ("12.50"), ohne Gleitkommarechnung (V-K-01). */
export function minAmount(a: string, b: string): string {
  const cents = (v: string) => {
    const [int = "0", frac = ""] = v.split(".");
    const sign = int.startsWith("-") ? -1n : 1n;
    return sign * (BigInt(int.replace("-", "")) * 100n + BigInt((frac + "00").slice(0, 2)));
  };
  return cents(a) <= cents(b) ? a : b;
}
