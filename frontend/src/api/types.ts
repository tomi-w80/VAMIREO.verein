export type SessionStage = "full" | "mfa_required" | "mfa_setup_required" | "password_change_required";
export interface MeUser {
  id: string;
  username: string;
  first_name: string;
  last_name: string;
  display_name: string;
  email: string | null;
  account_type: "local" | "ldap";
  mfa_enabled: boolean;
  mfa_mandatory: boolean;
  must_change_password: boolean;
}
export interface Grant {
  role_key: string;
  role_name: string;
  scope_type: string;
}
export interface AppLink {
  key: string;
  label: string;
  url: string;
}
export interface Workspace {
  organization_name: string;
  app_links: AppLink[];
  avatar_url: string | null;
}
export interface Me {
  user: MeUser;
  csrf_token: string;
  session_stage: SessionStage;
  permissions: string[];
  grants: Grant[];
  has_business_role: boolean;
  workspace: Workspace | null;
}
export interface Branding {
  product_name: string;
  version: string;
  logo_url: string;
  logo_custom: boolean;
  windows_login?: boolean;
  windows_login_auto?: boolean;
  /** Übungsinstallation (0.9.4): Kennzeichnung „ÜBUNG“ auf jeder Seite */
  training?: boolean;
}
export interface Assignment {
  id: string;
  role_id: string;
  role_name: string;
  role_key: string;
  scope_type: string;
  reason: string | null;
  granted_by: string | null;
  granted_at: string;
  valid_until: string | null;
  revoked_at: string | null;
  admin_rights_ineffective?: boolean;
}
export interface UserListItem {
  id: string;
  username: string;
  first_name: string;
  last_name: string;
  email: string | null;
  account_type: "local" | "ldap";
  is_active: boolean;
  mfa_enabled: boolean;
  mfa_enforced: boolean;
  last_login_at: string | null;
  role_names: string[];
}
export interface UserDetail extends UserListItem {
  directory_dn: string | null;
  ldap_last_sync_at: string | null;
  must_change_password: boolean;
  locked_until: string | null;
  created_at: string;
  version: number;
  mfa_mandatory: boolean;
  assignments: Assignment[];
}
export interface Permission {
  key: string;
  category: string;
  description: string;
  kind: "system" | "object";
}
export interface Role {
  id: string;
  key: string;
  name: string;
  description: string;
  is_system: boolean;
  version: number;
  permissions: string[];
  active_assignments: number;
}
export interface Option {
  id: string;
  label: string;
}
export interface LdapConfig {
  enabled: boolean;
  mode: "active_directory" | "generic";
  server_hosts: string[];
  port: number;
  security: "ldaps" | "starttls";
  base_dn: string;
  bind_dn: string;
  bind_password_set: boolean;
  user_filter: string;
  access_group_dn: string;
  nested_groups: boolean;
  active_filter: string | null;
  attr_username: string;
  attr_directory_id: string;
  attr_first_name: string;
  attr_last_name: string;
  attr_email: string;
  ca_certificates_pem: string;
  ca_certificates: { subject: string; not_after: string }[];
  revalidate_interval_seconds: number;
  timeout_seconds: number;
  version: number;
  updated_at: string | null;
}
export interface LdapTestResult {
  success: boolean;
  message: string;
  details: Record<string, unknown>;
}
export interface AppLinkSetting {
  name: string;
  url: string;
}
export interface SystemSettings {
  version: number;
  session_idle_minutes: number;
  session_absolute_hours: number;
  local_lockout_threshold: number;
  local_lockout_minutes: number;
  login_rate_limit_per_ip: number;
  app_base_url: string;
  release_mail_enabled: boolean;
  /** Freie Liste der Links zu weiteren Anwendungen (TA-Q02). */
  app_links: AppLinkSetting[];
  audit_retention_months: number;
  notification_retention_days: number;
  /** Zuletzt per E-Mail gemeldete Version (nur lesend). */
  release_notification: { version: string; notified_at: string; recipients: number } | null;
}
export interface AuditEntry {
  id: number;
  occurred_at: string;
  actor_type: string;
  actor_user_id: string | null;
  actor_name: string | null;
  action: string;
  object_type: string | null;
  object_id: string | null;
  details: Record<string, unknown>;
}
export interface SystemInfo {
  product: string;
  version: string;
  environment: string;
  database: { server_version: string; migration: string };
  redis: { reachable: boolean };
}
export interface OutboxMessage {
  id: string;
  audience: string;
  template_key: string | null;
  to_address: string;
  subject: string;
  status: "ausstehend" | "wird_gesendet" | "an_smtp_uebergeben" | "fehlgeschlagen" | "abgebrochen";
  attempts: number;
  max_attempts: number;
  next_attempt_at: string | null;
  handed_over_at: string | null;
  last_error: string | null;
  created_at: string;
  body_text?: string;
  created_by?: string | null;
  has_calendar?: boolean;
  is_copy?: boolean;
}
export interface AppNotification {
  id: string;
  type: string;
  text: string;
  link: string | null;
  read_at: string | null;
  created_at: string;
}
export interface MailLogEntry {
  id: string;
  created_at: string;
  to_address: string;
  template_key: string | null;
  subject: string;
  status: OutboxMessage["status"];
  attempts: number;
  last_error: string | null;
  handed_over_at: string | null;
  related_type: string | null;
}
export interface MailLogPage {
  items: MailLogEntry[];
  total: number;
}
export interface Representative {
  name: string;
  function: string;
}
/** Vereinsstammdaten (sys → Organisation). */
export interface Organization {
  version: number;
  logo_custom: boolean;
  name: string;
  short_name: string | null;
  street: string | null;
  postal_code: string | null;
  city: string | null;
  country: string;
  phone: string | null;
  email: string | null;
  website: string | null;
  register_court: string | null;
  register_number: string | null;
  representatives: Representative[];
  tax_office: string | null;
  tax_number: string | null;
  vat_id: string | null;
  exemption_notice_date: string | null;
  exemption_notice_note: string | null;
  /** Steuerbegünstigung für Zuwendungsbestätigungen (0.7.3, E-6) */
  exemption_kind: "notice" | "assessment_60a" | null;
  exemption_period: string | null;
  tax_privileged_purposes: string | null;
  creditor_id: string | null;
  /** Bankverbindung für Überweisungen und den GiroCode auf Rechnungen (B-14, 0.3.3) */
  bank_account_holder: string | null;
  iban: string | null;
  bic: string | null;
  bank_name: string | null;
  fiscal_year_start_month: number;
}

/** Satzspiegel der Rechnungen in Millimetern (Festlegung S-4). */
export interface DocumentLayout {
  margin_left: number;
  margin_right: number;
  address_top: number;
  body_top: number;
  follow_top: number;
  margin_bottom: number;
  sender_line: boolean;
  repeat_on_follow_pages: boolean;
}

export interface LetterheadState {
  letterhead: { filename: string; page_count: number; sha256: string; created_at: string } | null;
  layout: DocumentLayout & { version: number };
}
