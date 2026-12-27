// Mitgliederportal (0.6.0, OE-07): Typen der Sys-Seite und der öffentlichen Schnittstelle.

export interface PortalSettings {
  enabled: boolean;
  intro_text: string;
  imprint_extra: string;
  notification_address: string | null;
  min_fill_seconds: number;
  submissions_per_hour_per_ip: number;
  mails_per_day_per_address: number;
}

export interface LegalDocument {
  id: string;
  kind: string;
  kind_label: string;
  version_label: string;
  valid_from: string;
  filename: string;
  size_bytes: number;
  sha256: string;
  created_at: string;
  withdrawn_at: string | null;
  withdrawn_reason: string | null;
  state: "gilt heute" | "gilt künftig" | "abgelöst" | "zurückgezogen";
}

export interface PortalAdmin {
  settings: PortalSettings;
  version: number;
  public_path: string;
  missing: string[];
  documents: LegalDocument[];
  kinds: Record<string, string>;
}

export interface PublicDocument {
  kind: string;
  label: string;
  version_label: string;
  valid_from: string;
  url: string;
}

export interface PortalInfo {
  enabled: boolean;
  name: string;
  message: string | null;
  intro_text: string;
  logo_url: string | null;
  documents: PublicDocument[];
}

export interface Imprint {
  name: string;
  street: string | null;
  postal_code: string | null;
  city: string | null;
  phone: string | null;
  email: string | null;
  website: string | null;
  register_court: string | null;
  register_number: string | null;
  representatives: { name: string; function: string }[];
  vat_id: string | null;
  extra: string;
}

export const PUBLIC_API = "/api/public/v1/portal";

/** Badge-Klasse je Zustand einer Fassung. */
export function stateBadge(state: LegalDocument["state"]): string {
  if (state === "gilt heute") return "badge ok";
  if (state === "gilt künftig") return "badge warn";
  return "badge";
}

/** Text mit Leerzeilen in Absätze teilen (Begrüßung, Impressum); einfache Zeilenumbrüche bleiben im Absatz. */
export function paragraphs(text: string): string[] {
  return text
    .split(/\n\s*\n/)
    .map((p) => p.trim())
    .filter(Boolean);
}

/** Abruf ohne Anmeldung: sendet keine Cookies der internen Anwendung mit. */
export async function publicGet<T>(path: string): Promise<T> {
  let res: Response;
  try {
    res = await fetch(PUBLIC_API + path, { headers: { Accept: "application/json" }, credentials: "omit" });
  } catch {
    throw new Error("Der Server ist nicht erreichbar. Bitte prüfen Sie Ihre Verbindung.");
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new Error(data?.message ?? "Die Seite konnte nicht geladen werden.");
  return data as T;
}
