/**
 * Projektunterlagen, die beim Build aus dem Repository übernommen werden (keine Laufzeitabhängigkeit).
 * Quelle der Wahrheit bleiben die Dateien im Repository; diese Seiten zeigen sie nur an.
 */
import adminHandbook from "../../../../docs/ADMINISTRATION.md?raw";
import userHandbook from "../../../../docs/BENUTZERHANDBUCH.md?raw";
import plan from "../../../../docs/ENTWICKLUNGSPLAN.md?raw";
import changelog from "../../../../CHANGELOG.md?raw";
import version from "../../../../VERSION?raw";

export const DOCS = { adminHandbook, userHandbook, changelog };
export const APP_VERSION = version.trim();

/** Zeile „Aktueller Projektstatus“ aus dem Entwicklungsplan (Markdown-Tabelle). */
export function projectStatus(): string {
  const line = plan.split("\n").find((l) => l.startsWith("| Aktueller Projektstatus |"));
  if (!line) return "";
  return line.split("|").slice(2, -1).join("|").trim();
}

export interface Release {
  version: string;
  date: string;
  body: string;
}

/** Zerlegt den Changelog in Versionen (Überschriften „## [x.y.z] – Datum“). */
export function releases(): Release[] {
  const parts = changelog.split(/^## /m).slice(1);
  return parts
    .map((part) => {
      const nl = part.indexOf("\n");
      const head = part.slice(0, nl === -1 ? undefined : nl).trim();
      const body = nl === -1 ? "" : part.slice(nl + 1).trim();
      const m = /^\[([^\]]+)\]\s*(?:[–-]\s*(.+))?$/.exec(head);
      return { version: m?.[1] ?? head, date: m?.[2]?.trim() ?? "", body };
    })
    .filter((r) => r.body !== "" || r.version !== "Unveröffentlicht");
}
