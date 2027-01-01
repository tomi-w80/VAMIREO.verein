/** Vereinskonten, Kassenbuch, offene Posten (0.4.0) und Import von Kontoauszügen (0.4.1),
 * docs/KONZEPT_PHASE_0.4.md. Es gibt keine Verbindung zu einer Bank: Bankumsätze kommen per Dateiimport. */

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
  /** Kürzel für die Belegnummer (0.5.1, P-5) */
  short_code: string;
  /** Anfangssaldo + erfasste Buchungen */
  balance: string;
  last_booking_date: string | null;
  /** Kontostand laut Bank beim letzten Abruf (0.9.1, FT-4), sonst null */
  bank_balance: string | null;
  bank_balance_date: string | null;
  bank_balance_fetched_at: string | null;
  /** Stand in VAMIREO.verein am Tag des Banksaldos minus Banksaldo; 0.00 = übereinstimmend */
  bank_balance_difference: string | null;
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
  short_code: string | null;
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
  booking_text: string | null;
  counterparty_iban: string | null;
  counterparty_bic: string | null;
  bank_reference: string | null;
  end_to_end_id: string | null;
  mandate_reference: string | null;
  import_id: string | null;
  reverses_id: string | null;
  reversal_reason: string | null;
  reversed: boolean;
  running_balance: string | null;
  allocated: string;
  unallocated: string;
  allocations: AllocationBrief[];
  /** aktive Umbuchung zu einem anderen Vereinskonto (0.4.3) */
  transfer: TransferBrief | null;
  created_at: string;
}

export interface TransferBrief {
  id: string;
  counterpart_transaction_id: string;
  counterpart_account_id: string;
  counterpart_account_name: string;
  note: string | null;
}

export interface TransactionPage {
  account: FinanceAccount;
  items: AccountTransaction[];
  /** Einnahmen und Ausgaben ohne Umbuchungen zwischen Vereinskonten */
  sum_in: string;
  sum_out: string;
  transfer_in: string;
  transfer_out: string;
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
  /** Mahnwesen (0.7.1): wirksame Stundung und erreichte Mahnstufe */
  deferred_until: string | null;
  dunning_level: number;
  dunning_label: string | null;
}

export interface Deferral {
  id: string;
  until: string;
  reason: string;
  created_at: string;
  revoked_at: string | null;
  revoke_reason: string | null;
}

export interface DunningRef {
  letter_id: string;
  number: string | null;
  status: "draft" | "released" | "discarded";
  level_label: string;
  letter_date: string | null;
  deadline: string | null;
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
  deferrals: Deferral[];
  dunning_letters: DunningRef[];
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

// ------------------------------------------------------------------------------------------- Kontoauszug-Import

export type ImportAction = "new" | "duplicate" | "possible_duplicate" | "pending" | "outside" | "error";

export const IMPORT_ACTION_LABELS: Record<ImportAction, string> = {
  new: "neu",
  duplicate: "Dublette",
  possible_duplicate: "vermutliche Dublette",
  pending: "Vormerkung",
  outside: "außerhalb des Kontozeitraums",
  error: "fehlerhaft",
};

export const IMPORT_STATUS_LABELS: Record<string, string> = {
  analyzed: "Probelauf",
  applied: "übernommen",
  discarded: "verworfen",
};

export interface ImportCounts {
  new?: number;
  duplicate?: number;
  possible_duplicate?: number;
  pending?: number;
  outside?: number;
  error?: number;
  to_import?: number;
  total?: number;
  sum_in?: string;
  sum_out?: string;
}

export interface StatementImportBrief {
  id: string;
  account_id: string;
  format: string;
  format_label: string;
  file_name: string;
  file_size: number;
  status: string;
  period: [string, string] | null;
  counts: ImportCounts;
  imported: number | null;
  created_at: string;
  created_by: string | null;
  applied_at: string | null;
  /** Herkunft (0.4.4): hochgeladene Datei, Abruf bei der Bank oder Abruf über die Simulation */
  origin: "file" | "bank" | "simulation";
}

export interface CsvMapping {
  delimiter: string | null;
  header_row: number | null;
  columns: Record<string, string>;
  date_format: string;
  decimal: string;
  pending_values: string[];
  debit_values: string[];
}

export interface StatementInfo {
  account_iban: string | null;
  account_ref: string | null;
  statement_id: string | null;
  opening_balance: string | null;
  opening_date: string | null;
  closing_balance: string | null;
  closing_date: string | null;
  entry_sum: string;
  entry_count: number;
  balance_ok: boolean | null;
}

export interface StatementImportDetail extends StatementImportBrief {
  file_sha256: string;
  account_name: string;
  account_iban: string | null;
  errors: string[];
  warnings: string[];
  statements: StatementInfo[];
  needs_mapping: boolean;
  headers: string[];
  csv_mapping: CsvMapping | null;
  csv_fields: Record<string, string>;
  date_formats: string[];
  balance_now: string;
  balance_after: string;
  has_source: boolean;
  version: number;
  can_import: boolean;
}

export interface StatementImportRow {
  id: string;
  position: number;
  action: ImportAction;
  action_label: string;
  messages: string[];
  include: boolean;
  transaction_id: string | null;
  values: {
    booking_date: string | null;
    value_date: string | null;
    amount: string | null;
    currency: string;
    counterparty_name: string | null;
    counterparty_iban: string | null;
    purpose: string | null;
    booking_text: string | null;
    bank_reference: string | null;
    end_to_end_id: string | null;
    pending: boolean;
  };
}

export interface StatementImportRowPage {
  items: StatementImportRow[];
  total: number;
  page: number;
  page_size: number;
}

/** Badge-Klasse je Ergebnis der Prüfung. */
export function importActionBadge(action: ImportAction): string {
  if (action === "new") return "badge ok";
  if (action === "possible_duplicate" || action === "outside") return "badge warn";
  if (action === "error") return "badge err";
  return "badge";
}

// ---------------------------------------------------------------------- Zuordnungsvorschläge und Umbuchungen (0.4.3)

export type Confidence = "sure" | "likely" | "possible";

/** Badge-Klasse je Sicherheit eines Vorschlags; Vorschläge werden nie automatisch übernommen (F-7). */
export const CONFIDENCE_BADGE: Record<Confidence, string> = {
  sure: "badge ok",
  likely: "badge",
  possible: "badge warn",
};

export interface SuggestedAllocation {
  invoice_id: string;
  number: string | null;
  contact_id: string;
  contact_name: string;
  recipient_name: string;
  due_date: string | null;
  open_amount: string;
  amount: string;
}

export interface Suggestion {
  key: string;
  allocations: SuggestedAllocation[];
  total: string;
  confidence: Confidence;
  confidence_label: string;
  ambiguous: boolean;
  reasons: string[];
}

export interface PaymentSuggestions {
  transaction_id: string;
  account_id: string;
  account_name: string;
  booking_date: string;
  amount: string;
  unallocated: string;
  counterparty_name: string | null;
  counterparty_iban_masked: string | null;
  purpose: string | null;
  suggestions: Suggestion[];
}

export type SuggestionFilter = "with" | "sure" | "without" | "all";

export const SUGGESTION_FILTERS: { key: SuggestionFilter; label: string }[] = [
  { key: "with", label: "mit Vorschlag" },
  { key: "sure", label: "nur sichere Vorschläge" },
  { key: "without", label: "ohne Vorschlag" },
  { key: "all", label: "alle offenen Zahlungseingänge" },
];

export interface TxBrief {
  id: string;
  account_id: string;
  account_name: string;
  booking_date: string;
  amount: string;
  counterparty_name: string | null;
  purpose: string | null;
}

export interface TransferSuggestion {
  out_tx: TxBrief;
  in_tx: TxBrief;
  confidence: Confidence;
  confidence_label: string;
  reason: string;
}

/** Rechnungsnummern eines Vorschlags, z. B. „BR-2027-00001, BR-2027-00002“. */
export function suggestionNumbers(s: Suggestion): string {
  return s.allocations.map((a) => a.number ?? "ohne Nummer").join(", ");
}
