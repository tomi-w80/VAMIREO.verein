// Anzeige immer in Europe/Berlin (Pflichtenheft: fachliche Zeitzone).
const dt = new Intl.DateTimeFormat("de-DE", {
  timeZone: "Europe/Berlin",
  dateStyle: "medium",
  timeStyle: "short",
});
const d = new Intl.DateTimeFormat("de-DE", { timeZone: "Europe/Berlin", dateStyle: "medium" });

export const formatDateTime = (v: string | null | undefined) => (v ? dt.format(new Date(v)) : "–");
export const formatDate = (v: string | null | undefined) =>
  v ? d.format(new Date(v.length === 10 ? `${v}T12:00:00Z` : v)) : "–";

/** Geltungsbereich von Rollen: eine Installation verwaltet genau einen Verein, daher nur „global“. */
export const SCOPE_LABELS: Record<string, string> = { global: "Gesamter Verein" };

export const MAIL_STATUS: Record<string, { label: string; kind: "ok" | "warn" | "err" | "" }> = {
  ausstehend: { label: "Ausstehend", kind: "warn" },
  wird_gesendet: { label: "Wird gesendet", kind: "warn" },
  an_smtp_uebergeben: { label: "An Mailserver übergeben", kind: "ok" },
  fehlgeschlagen: { label: "Fehlgeschlagen", kind: "err" },
  abgebrochen: { label: "Abgebrochen", kind: "" },
};
export const formatBytes = (bytes: number) =>
  bytes >= 1024 * 1024
    ? `${(bytes / 1024 / 1024).toFixed(1).replace(".", ",")} MB`
    : `${Math.ceil(bytes / 1024)} KB`;
