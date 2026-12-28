// Anträge auf Beitragsänderung aus dem Mitgliederportal (0.6.2, V-P-03, W-9 bis W-11).

import type { ApplicationEvent } from "./applications";

export type ChangeStatus = "received" | "in_review" | "question" | "approved" | "rejected" | "withdrawn";

export interface ChangeRow {
  id: string;
  reference: string;
  status: ChangeStatus;
  status_label: string;
  contact_id: string;
  member_number: string | null;
  name: string;
  contribution: string;
  additional_amount: string;
  desired_from: string;
  created_at: string;
  decided_at: string | null;
}

export interface ChangeList {
  items: ChangeRow[];
  open_count: number;
}

export interface ChangeDetail extends ChangeRow {
  email: string | null;
  remark: string | null;
  requested: {
    contribution_type_id: string;
    name: string;
    amount: string | null;
    interval_label: string | null;
  };
  current: {
    assignment_id: string | null;
    name: string | null;
    amount: string | null;
    additional_amount: string;
    interval_label: string | null;
    valid_from: string | null;
    valid_to: string | null;
    next_invoice_date: string | null;
  };
  earliest_at_submission: string;
  earliest_now: string | null;
  proposed_from: string | null;
  drafts_after: number;
  assignment_changed: boolean;
  decided_by: string | null;
  decision_note: string | null;
  effective_from: string | null;
  new_assignment_id: string | null;
  events: ApplicationEvent[];
  version: number;
}

export function isChangeOpen(status: ChangeStatus): boolean {
  return status === "received" || status === "in_review" || status === "question";
}

export function changeBadge(status: ChangeStatus): string {
  if (status === "approved") return "badge ok";
  if (status === "received" || status === "in_review") return "badge warn";
  return "badge";
}
