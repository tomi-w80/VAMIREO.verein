// Aufnahmeanträge aus dem Mitgliederportal (0.6.1, V-P-02, W-11): Typen der internen Bearbeitung.

export interface ApplicationRow {
  id: string;
  reference: string;
  status: ApplicationStatus;
  status_label: string;
  name: string;
  kind: "person" | "organization";
  contribution: string;
  confirmed_at: string | null;
  decided_at: string | null;
  minor: boolean;
}

export type ApplicationStatus = "received" | "in_review" | "question" | "accepted" | "rejected" | "withdrawn";

export interface ApplicationList {
  items: ApplicationRow[];
  open_count: number;
}

export interface ApplicationEvent {
  kind: string;
  label: string;
  text: string | null;
  created_at: string;
  by: string | null;
}

export interface DuplicateHint {
  contact_id: string;
  number: string | null;
  name: string;
  is_member: boolean;
  archived: boolean;
  reasons: string[];
}

export interface ApplicationDetail extends ApplicationRow {
  salutation: string | null;
  title: string | null;
  first_name: string | null;
  last_name: string;
  contact_person: string | null;
  birth_date: string | null;
  street: string;
  postal_code: string;
  city: string;
  district: string | null;
  email: string;
  phone: string | null;
  remark: string | null;
  guardian_name: string | null;
  guardian_email: string | null;
  contribution_type_id: string;
  additional_amount: string;
  payment_method: "transfer" | "direct_debit";
  iban_masked: string | null;
  account_holder: string | null;
  desired_entry: string;
  proof_file_name: string | null;
  proof_size: number | null;
  acknowledgements: { kind: string; label: string; version: string }[];
  acknowledged_at: string;
  created_at: string;
  decided_by: string | null;
  decision_note: string | null;
  contact_id: string | null;
  contact_number: string | null;
  events: ApplicationEvent[];
  duplicates: DuplicateHint[];
  suggested_number: string | null;
  version: number;
}

export const OPEN_STATUSES: ApplicationStatus[] = ["received", "in_review", "question"];

export function isOpen(status: ApplicationStatus): boolean {
  return OPEN_STATUSES.includes(status);
}

/** Badge-Klasse je Status. */
export function statusBadge(status: ApplicationStatus): string {
  if (status === "accepted") return "badge ok";
  if (status === "received" || status === "in_review") return "badge warn";
  if (status === "question") return "badge";
  return "badge";
}
