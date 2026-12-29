// Typen und Hilfen für Mitglieder, Kontakte und den Import (WISO ab 0.2, Mitgliederliste ab 0.3.7).

export type MemberStatus = "active" | "future" | "exited" | "unknown" | "archived" | "contact";
export type Kind = "person" | "organization";

export interface MemberListItem {
  id: string;
  kind: Kind;
  is_member: boolean;
  number: string | null;
  salutation: string | null;
  title: string | null;
  last_name: string;
  first_name: string | null;
  street: string | null;
  postal_code: string | null;
  city: string | null;
  district: string | null;
  email: string | null;
  phone1: string | null;
  mobile: string | null;
  birth_date: string | null;
  entry_date: string | null;
  exit_date: string | null;
  status: MemberStatus;
}

export interface MemberList {
  total: number;
  items: MemberListItem[];
}

export interface ContactPerson {
  is_primary: boolean;
  salutation: string | null;
  title: string | null;
  last_name: string | null;
  first_name: string | null;
  function: string | null;
  phone1: string | null;
  phone2: string | null;
  fax: string | null;
  mobile: string | null;
  email: string | null;
}

export interface MemberDetail {
  id: string;
  version: number;
  kind: Kind;
  is_member: boolean;
  status: MemberStatus;
  number: string | null;
  debtor_number: string | null;
  art_raw: string | null;
  salutation: string | null;
  title: string | null;
  last_name: string;
  first_name: string | null;
  name_addition: string | null;
  street: string | null;
  country: string | null;
  postal_code: string | null;
  city: string | null;
  district: string | null;
  phone1: string | null;
  phone2: string | null;
  fax: string | null;
  mobile: string | null;
  email: string | null;
  website: string | null;
  birth_date: string | null;
  marital_status: string | null;
  entry_date: string | null;
  exit_date: string | null;
  active_from: string | null;
  active_to: string | null;
  notes: string | null;
  /** „default“ = Vorgabe des Vereins (Abrechnungseinstellungen, OE-22) */
  einvoice_format: "xrechnung" | "zugferd" | "default" | null;
  einvoice_buyer_reference: string | null;
  einvoice_email: string | null;
  custom_values: Record<string, string>;
  contact_persons: ContactPerson[];
  external_ids: { source: string; external_id: string }[];
  archived_at: string | null;
  /** Anonymisiert nach dem Löschkonzept (0.5.5); nicht wiederherstellbar */
  anonymized_at: string | null;
  archive_reason: string | null;
  created_at: string;
  updated_at: string;
}

export interface CustomFieldMeta {
  slot: number;
  label: string;
  field_type: "text" | "date" | "number" | "choice" | "bool";
  required: boolean;
  choices: string[];
  active: boolean;
}

export interface MemberMeta {
  statuses: Record<MemberStatus, string>;
  /** WISO FAMILIENSTATUS: Schlüssel 0–4 mit Bezeichnung */
  marital_statuses: Record<string, string>;
  custom_fields: CustomFieldMeta[];
  number_auto: boolean;
  can_write: boolean;
  can_archive: boolean;
  can_export: boolean;
  can_import: boolean;
  can_manage_functions: boolean;
  can_read_bank: boolean;
  can_write_bank: boolean;
}

/** Funktion im Verein, z. B. Vorstand oder Ehrenmitglied (0.3.7). */
export interface MemberFunction {
  id: string;
  name: string;
  active: boolean;
  sort_order: number;
  used: number;
  version: number;
}

/** Funktion eines Kontakts mit Zeitraum (0.3.7). */
export interface ContactFunction {
  id: string;
  function_id: string;
  name: string;
  valid_from: string | null;
  valid_to: string | null;
  current: boolean;
  version: number;
}

/** Bankverbindung eines Kontakts; die IBAN kommt nur maskiert (0.3.7). */
export interface BankAccount {
  id: string;
  /** null, wenn die Bankdaten nach dem Löschkonzept gelöscht sind (0.5.5) */
  iban_masked: string | null;
  erased_at: string | null;
  bic: string | null;
  account_holder: string | null;
  bank_name: string | null;
  valid_from: string | null;
  valid_to: string | null;
  current: boolean;
  created_at: string;
  version: number;
}

/** SEPA-Lastschriftmandat (0.4.2, F-1/F-2) */
export interface SepaMandate {
  id: string;
  bank_account_id: string;
  iban_masked: string | null;
  reference: string;
  mandate_type: "recurring" | "one_off";
  signed_on: string;
  creditor_id: string;
  evidence: string | null;
  note: string | null;
  status: "active" | "revoked" | "expired" | "used";
  status_label: string;
  expires_on: string;
  last_used_on: string | null;
  use_count: number;
  amendment_pending: boolean;
  revoked_on: string | null;
  revoke_reason: string | null;
  created_at: string;
  version: number;
}

export interface HistoryEntry {
  changed_at: string;
  changed_by: string | null;
  field: string;
  old_value: string | null;
  new_value: string | null;
  reason: string | null;
  from_import: boolean;
}

export const STATUS_BADGE: Record<MemberStatus, string> = {
  active: "ok",
  future: "",
  exited: "warn",
  unknown: "warn",
  archived: "err",
  contact: "",
};

export const KIND_LABELS: Record<Kind, string> = { person: "Person", organization: "Organisation" };

export const HISTORY_FIELDS: Record<string, string> = {
  is_member: "Mitglied",
  kind: "Art",
  number: "Nummer",
  entry_date: "Eintritt",
  exit_date: "Austritt",
  active_from: "Aktiv von",
  active_to: "Aktiv bis",
  archived: "Archiviert",
  function: "Funktion",
  circular_preference: "Rundschreiben",
  newsletter_consent_on: "Einwilligung in Newsletter",
  newsletter_consent_source: "Herkunft der Einwilligung",
  newsletter_withdrawn_on: "Widerruf der Einwilligung",
  circular: "Rundschreiben erhalten",
  group: "Gruppe",
  household: "Haushalt",
  guardian: "Gesetzliche Vertretung",
  guardian_consent_on: "Zustimmung der Vertretung",
  honor: "Ehrung",
  credited_entry_date: "Anrechenbares Eintrittsdatum",
};

export const MISSING_LABELS: Record<string, string> = {
  email: "E-Mail-Adresse",
  address: "Anschrift",
  birth_date: "Geburtsdatum",
  entry_date: "Eintrittsdatum",
  number: "Nummer",
};

/** Spalten der Liste und des CSV-Exports (Schlüssel wie im Backend). */
export const LIST_COLUMNS: Record<string, string> = {
  number: "Nummer",
  status: "Status",
  kind: "Art",
  salutation: "Anrede",
  title: "Titel",
  last_name: "Nachname/Firma",
  first_name: "Vorname",
  name_addition: "Zusatz",
  street: "Straße",
  postal_code: "PLZ",
  city: "Ort",
  district: "Ortsteil",
  country: "Land",
  email: "E-Mail",
  phone1: "Telefon 1",
  phone2: "Telefon 2",
  mobile: "Mobiltelefon",
  birth_date: "Geburtsdatum",
  entry_date: "Eintritt",
  exit_date: "Austritt",
  active_from: "Aktiv von (AKTIVVON)",
  active_to: "Aktiv bis (AKTIVBIS)",
  marital_status: "Familienstatus",
  debtor_number: "Debitorennummer",
};
/** In der Bildschirmliste verfügbare Spalten (Teilmenge, die die Liste liefert). */
export const SCREEN_COLUMNS = [
  "number",
  "status",
  "kind",
  "last_name",
  "first_name",
  "street",
  "postal_code",
  "city",
  "district",
  "email",
  "phone1",
  "mobile",
  "birth_date",
  "entry_date",
  "exit_date",
] as const;
export type ScreenColumn = (typeof SCREEN_COLUMNS)[number];
export const DEFAULT_SCREEN_COLUMNS: ScreenColumn[] = [
  "number",
  "last_name",
  "first_name",
  "postal_code",
  "city",
  "entry_date",
  "status",
];

// ------------------------------------------------------------------------------------------- Import

export type RowAction = "create" | "update" | "unchanged" | "skip" | "review" | "error";
export const ACTION_LABELS: Record<RowAction, string> = {
  create: "neu anlegen",
  update: "aktualisieren",
  unchanged: "unverändert",
  skip: "übersprungen",
  review: "zu prüfen",
  error: "fehlerhaft",
};
export const ACTION_BADGE: Record<RowAction, string> = {
  create: "ok",
  update: "ok",
  unchanged: "",
  skip: "",
  review: "warn",
  error: "err",
};

export interface ArtTarget {
  is_member: boolean;
  kind: Kind;
}

export interface ImportMessage {
  severity: "error" | "warning" | "review" | "info";
  column: string | null;
  message: string;
}

export interface ImportBatch {
  id: string;
  version: number;
  profile: string;
  profile_name: string;
  file_name: string;
  file_sha256: string;
  file_size: number;
  source_available: boolean;
  /** Automatische Löschung der Originaldatei (OE-17) */
  source_expires_at: string | null;
  encoding: string;
  date_profile: string;
  had_bom: boolean;
  line_ending: string;
  status: "analyzed" | "applied" | "discarded";
  mode: "skip" | "update" | "review";
  confirm_number_matches: boolean;
  art_mapping: Record<string, ArtTarget>;
  art_values: Record<string, number>;
  /** Mitgliederliste: Zuordnung der Kategorien, Tarif und erste Rechnung */
  options: Partial<ListImportOptions>;
  /** Mitgliederliste: Fachrechte, die für die Übernahme fehlen */
  missing_permissions: string[];
  file_issues: ImportMessage[];
  counts: Partial<Record<RowAction | "rows", number>>;
  analysis_hash: string | null;
  created_at: string;
  created_by: string | null;
  analyzed_at: string | null;
  applied_at: string | null;
  applied_by: string | null;
}

export const PROFILE_WISO = "wiso_members";
export const PROFILE_LIST = "member_list";

export interface CategoryTarget {
  action: "function" | "create" | "ignore";
  function_id?: string | null;
}

export interface ListImportOptions {
  category_mapping: Record<string, CategoryTarget>;
  contribution_type_id: string | null;
  next_invoice_date: string | null;
}

export interface ImportBatchListItem {
  id: string;
  profile: string;
  profile_name: string;
  file_name: string;
  status: ImportBatch["status"];
  created_at: string;
  created_by: string | null;
  applied_at: string | null;
  counts: ImportBatch["counts"];
}

export interface ImportRow {
  line: number;
  external_id: string | null;
  values: Record<string, string>;
  action: RowAction;
  messages: ImportMessage[];
  changes: string[];
  contact_id: string | null;
}

export const BATCH_STATUS: Record<ImportBatch["status"], { label: string; kind: string }> = {
  analyzed: { label: "Probelauf", kind: "warn" },
  applied: { label: "übernommen", kind: "ok" },
  discarded: { label: "verworfen", kind: "" },
};

/** Datei-Download über einen versteckten Link (Sitzungs-Cookie wird mitgesendet). */
export function downloadUrl(path: string, params?: URLSearchParams) {
  const a = document.createElement("a");
  a.href = `/api/internal/v1${path}${params && params.toString() ? `?${params}` : ""}`;
  a.rel = "noopener";
  document.body.appendChild(a);
  a.click();
  a.remove();
}

export function fullName(m: { last_name: string; first_name: string | null }) {
  return m.first_name ? `${m.last_name}, ${m.first_name}` : m.last_name;
}

// ------------------------------------------------------------- 0.7.5: Gruppen, Haushalte, Vertretung, Ehrungen

export interface MemberGroup {
  id: string;
  name: string;
  kind: string | null;
  parent_id: string | null;
  path: string;
  leader: string | null;
  active: boolean;
  sort_order: number;
  current: number;
  used: number;
  version: number;
}

export interface ContactGroup {
  id: string;
  group_id: string;
  name: string;
  path: string;
  valid_from: string | null;
  valid_to: string | null;
  current: boolean;
  version: number;
}

export type HouseholdRole = "parent" | "partner" | "child" | "other";
export const HOUSEHOLD_ROLES: Record<HouseholdRole, string> = {
  parent: "Elternteil",
  partner: "Partner/in",
  child: "Kind",
  other: "sonstige",
};

export interface Household {
  id: string;
  name: string;
  note: string | null;
  members: {
    id: string;
    contact_id: string;
    label: string;
    number: string | null;
    is_member: boolean;
    role: HouseholdRole;
    role_label: string;
  }[];
  version: number;
}

export interface Guardian {
  id: string;
  guardian_contact_id: string | null;
  label: string;
  relation: string | null;
  name: string | null;
  street: string | null;
  postal_code: string | null;
  city: string | null;
  email: string | null;
  phone: string | null;
  version: number;
}

export interface Guardianship {
  minor: boolean;
  missing: boolean;
  consent_on: string | null;
  contact_version: number;
  guardians: Guardian[];
  wards: { contact_id: string; label: string }[];
}

export interface HonorType {
  id: string;
  name: string;
  min_years: number | null;
  active: boolean;
  sort_order: number;
  used: number;
  version: number;
}

export interface Honors {
  honors: {
    id: string;
    honor_type_id: string;
    honor_type_name: string;
    awarded_on: string;
    note: string | null;
    version: number;
  }[];
  entry_date: string | null;
  credited_entry_date: string | null;
  membership_start: string | null;
  contact_version: number;
}

export interface JubileeSettings {
  years: number[];
  version: number;
}
