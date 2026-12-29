// Rundschreiben, Verteiler und Kommunikationsangaben (0.7.4, V-M-05, G-1 bis G-8).

export const CIRCULARS = "/circulars";
export const CIRCULARS_INVALIDATE = [
  ["circulars"],
  ["circular"],
  ["circular-preview"],
  ["distribution-lists"],
];

export type CircularKind = "notice" | "newsletter";
export type CircularStatus = "draft" | "sent" | "discarded";
export type Channel = "email" | "post" | "skipped";
export type Preference = "auto" | "post" | "none";

export const KIND_LABELS: Record<CircularKind, string> = {
  notice: "Vereinsmitteilung",
  newsletter: "Newsletter/Werbung",
};
export const STATUS_LABELS: Record<CircularStatus, string> = {
  draft: "Entwurf",
  sent: "Versendet",
  discarded: "Verworfen",
};
export const CHANNEL_LABELS: Record<Channel, string> = {
  email: "E-Mail",
  post: "Brief",
  skipped: "nicht versendet",
};
export const PREFERENCE_LABELS: Record<Preference, string> = {
  auto: "E-Mail, sonst Brief",
  post: "immer per Brief",
  none: "keine Rundschreiben (Widerspruch)",
};

/** Filter der Mitgliederliste, die ein Rundschreiben bzw. Verteiler speichern kann. */
export const FILTER_KEYS = [
  "q",
  "scope",
  "status",
  "missing",
  "birthday_month",
  "entry_from",
  "entry_to",
  "exit_from",
  "exit_to",
  "active_on",
  "active_dates",
  "function_id",
  "group_id",
  "household",
  "minor_without_guardian",
  "honor_type_id",
] as const;

export type Filter = Record<string, string[]>;

export interface ContactRef {
  id: string;
  name: string;
  number: string | null;
}

export interface Attachment {
  id: string;
  filename: string;
  size: number;
}

export interface CircularListItem {
  id: string;
  number: string | null;
  status: CircularStatus;
  kind: CircularKind;
  subject: string;
  created_at: string;
  sent_at: string | null;
  sent_by_name: string | null;
  email_count: number;
  post_count: number;
  skipped_count: number;
  printed_at: string | null;
  purged_at: string | null;
}

export interface Circular extends CircularListItem {
  version: number;
  body: string;
  greeting: "formal" | "personal";
  one_letter_per_household: boolean;
  distribution_list_id: string | null;
  distribution_list_name: string | null;
  filter: Filter;
  added: ContactRef[];
  removed: ContactRef[];
  attachments: Attachment[];
  test_sent_at: string | null;
  discarded_at: string | null;
  discard_reason: string | null;
  created_by_name: string | null;
  placeholders: Record<string, string>;
}

export interface CircularInput {
  kind: CircularKind;
  subject: string;
  body: string;
  greeting: "formal" | "personal";
  one_letter_per_household: boolean;
  distribution_list_id: string | null;
  filter: Filter;
  added_ids: string[];
  removed_ids: string[];
  version?: number;
}

export interface Planned {
  contact_id: string;
  name: string;
  number: string | null;
  channel: Channel;
  reason: string | null;
  email: string | null;
}

export interface Preview {
  email_count: number;
  post_count: number;
  skipped_count: number;
  recipients: Planned[];
  subject: string;
  body: string;
  sample_name: string | null;
  problems: string[];
}

export interface Recipient {
  contact_id: string | null;
  name: string;
  number: string | null;
  channel: Channel;
  to_address: string | null;
  state: string;
}

export interface DistributionList {
  id: string;
  version: number;
  name: string;
  description: string | null;
  filter: Filter;
  count: number | null;
  updated_at: string;
  updated_by_name: string | null;
}

export interface Communication {
  version: number;
  circular_preference: Preference;
  newsletter_consent_on: string | null;
  newsletter_consent_source: string | null;
  newsletter_withdrawn_on: string | null;
  newsletter_consent_valid: boolean;
  circulars: {
    circular_id: string;
    number: string | null;
    subject: string;
    kind: CircularKind;
    sent_at: string | null;
    channel: Channel;
    state: string;
  }[];
}

/** Filter aus der Adresszeile der Mitgliederliste (nur bekannte Schlüssel, leere Werte entfallen). */
export function filterFromSearch(sp: URLSearchParams): Filter {
  const out: Filter = {};
  for (const key of FILTER_KEYS) {
    const values = sp.getAll(key).filter((v) => v.trim() !== "");
    if (values.length) out[key] = values;
  }
  return out;
}

/** Filter als Adresszeile für die Mitgliederliste, z. B. für „Auswahl in der Mitgliederliste ansehen“. */
export function filterToSearch(f: Filter): string {
  const p = new URLSearchParams();
  for (const [k, vs] of Object.entries(f)) for (const v of vs) p.append(k, v);
  return p.toString();
}

const SCOPE_LABELS: Record<string, string> = {
  members: "Mitglieder",
  contacts: "Kontakte ohne Mitgliedschaft",
  all: "alle Kontakte",
};

/** Kurzbeschreibung eines Filters, z. B. „Mitglieder · Suche: Beispiel · Status: aktiv“. */
export function filterSummary(
  f: Filter,
  statusLabels: Record<string, string> = {},
  functionName?: (id: string) => string,
  names: { group?: (id: string) => string; honor?: (id: string) => string } = {},
): string {
  const parts = [SCOPE_LABELS[f.scope?.[0] ?? "members"] ?? f.scope?.[0] ?? "Mitglieder"];
  if (f.q) parts.push(`Suche: ${f.q[0]}`);
  if (f.status) parts.push(`Status: ${f.status.map((s) => statusLabels[s] ?? s).join(", ")}`);
  if (f.function_id)
    parts.push(`Funktion: ${functionName ? functionName(f.function_id[0] ?? "") : f.function_id[0]}`);
  if (f.group_id) parts.push(`Gruppe: ${names.group ? names.group(f.group_id[0] ?? "") : f.group_id[0]}`);
  if (f.household) parts.push(f.household[0] === "none" ? "ohne Haushalt" : "gehört einem Haushalt an");
  if (f.minor_without_guardian?.[0] === "true") parts.push("minderjährig ohne Vertretung");
  if (f.honor_type_id)
    parts.push(`Ehrung: ${names.honor ? names.honor(f.honor_type_id[0] ?? "") : f.honor_type_id[0]}`);
  if (f.birthday_month) parts.push(`Geburtsmonat ${f.birthday_month[0]}`);
  if (f.entry_from || f.entry_to)
    parts.push(`Eintritt ${f.entry_from?.[0] ?? "…"} bis ${f.entry_to?.[0] ?? "…"}`);
  if (f.exit_from || f.exit_to)
    parts.push(`Austritt ${f.exit_from?.[0] ?? "…"} bis ${f.exit_to?.[0] ?? "…"}`);
  if (f.missing) parts.push(`fehlt: ${f.missing.join(", ")}`);
  if (f.active_on) parts.push(`aktiv am ${f.active_on[0]}`);
  return parts.join(" · ");
}

/** Gesamtzahl der erreichten Empfänger, die beim Versand bestätigt wird (G-4). */
export function reachedCount(p: Pick<Preview, "email_count" | "post_count">): number {
  return p.email_count + p.post_count;
}

export function statusBadge(s: CircularStatus): string {
  return s === "sent" ? "badge ok" : s === "discarded" ? "badge" : "badge warn";
}
