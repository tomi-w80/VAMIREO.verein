/** Bankzugänge und Abruf (0.4.4, 0.9.1, V-F-02, V-F-04, V-F-08). PIN und TAN werden nur gesendet, nie gespeichert. */

export interface BankAdapter {
  code: string;
  label: string;
  simulation: boolean;
}

/** Bank aus sys → Bankanbindung (0.9.1); accepted_on = Abnahme AT-05 bestanden am (FT-6). */
export interface FintsBankOption {
  id: string;
  name: string;
  bank_code: string;
  accepted_on: string | null;
}

/** Rückmeldung der Bank (FT-7): nur Code und gekürzter Text, nie Nachrichteninhalte. */
export interface BankMessage {
  code: string;
  text: string;
}

export interface TanMethod {
  code: string;
  name: string;
  decoupled: boolean;
}

export interface BankLinkedAccount {
  id: string;
  iban: string;
  name: string;
  currency: string;
  finance_account_id: string | null;
  finance_account_name: string | null;
}

export type RunState = "tan_required" | "completed" | "failed" | "cancelled" | "expired";

export interface BankRun {
  id: string;
  connection_id: string;
  kind: "sync" | "statement";
  state: RunState;
  simulation: boolean;
  finance_account_id: string | null;
  date_from: string | null;
  date_to: string | null;
  tan_challenge: string | null;
  /** photoTAN-Grafik abrufbar unter /finance/banking/runs/{id}/tan-image, nur solange der Vorgang offen ist */
  tan_image: boolean;
  decoupled: boolean;
  expires_at: string | null;
  bank_messages: BankMessage[];
  statement_import_id: string | null;
  error: string | null;
  created_at: string;
  finished_at: string | null;
}

export type ConnectionStatus = "created" | "synchronized" | "locked";

export interface BankConnection {
  id: string;
  label: string;
  adapter: string;
  simulation: boolean;
  available: boolean;
  bank: FintsBankOption | null;
  login_hint: string;
  status: ConnectionStatus;
  failed_pin_count: number;
  tan_method: string | null;
  tan_methods: TanMethod[];
  tan_medium: string | null;
  tan_media: string[];
  last_synced_at: string | null;
  accounts: BankLinkedAccount[];
  runs: BankRun[];
  version: number;
}

export interface BankingOverview {
  adapters: BankAdapter[];
  banks: FintsBankOption[];
  connections: BankConnection[];
}

export const CONNECTION_STATUS: Record<ConnectionStatus, [string, string]> = {
  created: ["noch nicht synchronisiert", "badge warn"],
  synchronized: ["synchronisiert", "badge ok"],
  locked: ["gesperrt", "badge err"],
};

export const RUN_STATE: Record<RunState, [string, string]> = {
  tan_required: ["wartet auf Freigabe", "badge warn"],
  completed: ["abgeschlossen", "badge ok"],
  failed: ["fehlgeschlagen", "badge err"],
  cancelled: ["abgebrochen", "badge"],
  expired: ["abgelaufen", "badge"],
};

export const RUN_KIND: Record<BankRun["kind"], string> = {
  sync: "Synchronisierung",
  statement: "Umsatzabruf",
};

/** Ein offener Vorgang (höchstens einer je Bankzugang). */
export function openRun(c: BankConnection): BankRun | undefined {
  return c.runs.find((r) => r.state === "tan_required");
}

/** FT-6: Hinweis, solange die Bank eines FinTS-Zugangs die Abnahme AT-05 noch nicht bestanden hat. */
export function notAccepted(bank: FintsBankOption | null | undefined): boolean {
  return !!bank && !bank.accepted_on;
}
