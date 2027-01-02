// Mitgliederportal (0.6.0, OE-07): Typen der Sys-Seite und der öffentlichen Schnittstelle.
// Ab 0.6.1: Aufnahmeantrag (V-P-02).

import { ApiError } from "./client";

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
  /** Übungsinstallation (0.9.4) */
  training?: boolean;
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

// ------------------------------------------------------------------------------ Aufnahmeantrag (0.6.1)

export interface Offer {
  id: string;
  name: string;
  description: string | null;
  amount: string;
  interval_label: string;
  proof: boolean;
}

export interface ApplicationForm {
  form_token: string;
  offers: Offer[];
  entry: { earliest: string; latest: string; default: string };
  documents: (PublicDocument & { id: string })[];
  adult_age: number;
  max_proof_mb: number;
}

/** Senden ohne Anmeldung; Fehler mit Feldern wie bei der internen Schnittstelle. */
export async function publicSend<T>(path: string, body: BodyInit | object): Promise<T> {
  const isForm = body instanceof FormData;
  let res: Response;
  try {
    res = await fetch(PUBLIC_API + path, {
      method: "POST",
      credentials: "omit",
      headers: isForm
        ? { Accept: "application/json" }
        : { Accept: "application/json", "Content-Type": "application/json" },
      body: isForm ? body : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "network", "Der Server ist nicht erreichbar. Bitte prüfen Sie Ihre Verbindung.");
  }
  const data = await res.json().catch(() => null);
  if (!res.ok)
    throw new ApiError(
      res.status,
      data?.code ?? "error",
      data?.message ?? "Die Anfrage ist fehlgeschlagen.",
      data?.field_errors ?? {},
    );
  return data as T;
}

/** Alter in vollen Jahren an einem Stichtag (ISO-Datumsangaben). */
export function ageOn(birth: string, on: string): number | null {
  const pattern = /^(\d{4})-(\d{2})-(\d{2})$/;
  const b = pattern.exec(birth);
  const d = pattern.exec(on);
  if (!b || !d) return null;
  const [by, bm, bd] = [Number(b[1]), Number(b[2]), Number(b[3])];
  const [dy, dm, dd] = [Number(d[1]), Number(d[2]), Number(d[3])];
  return dy - by - (dm < bm || (dm === bm && dd < bd) ? 1 : 0);
}

/** Token aus dem Fragment des Links (#t=…): Es gelangt so nicht in Server-Protokolle. */
export function tokenFromHash(hash: string): string | null {
  const m = /(?:^#|&)t=([A-Za-z0-9_-]+)/.exec(hash);
  return m?.[1] ?? null;
}

/** Betrag im Format „40,00 €“ aus einem Dezimaltext „40.00“. */
export function euro(amount: string): string {
  const n = Number(amount);
  return Number.isFinite(n) ? n.toLocaleString("de-DE", { style: "currency", currency: "EUR" }) : amount;
}

// ------------------------------------------------------------------------------ Beitragsänderung (0.6.2)

export interface ChangeForm {
  member_name: string;
  member_number: string | null;
  current: {
    name: string | null;
    amount: string | null;
    additional_amount: string;
    interval_label: string | null;
  };
  offers: Offer[];
  current_type_id: string | null;
  earliest: string;
  latest: string;
  open_reference: string | null;
}
