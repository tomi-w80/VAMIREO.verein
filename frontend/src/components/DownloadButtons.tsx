import { downloadUrl } from "../api/members";
import { useAuth } from "../auth/AuthContext";

export type ExportFormat = "pdf" | "csv" | "xlsx";

export const FORMAT_LABEL: Record<ExportFormat, string> = {
  pdf: "PDF herunterladen",
  csv: "CSV herunterladen",
  xlsx: "Excel herunterladen",
};

/**
 * Download-Schaltflächen der Auswertungen: PDF, CSV und – ab 0.7.0 – Excel (XLSX) mit denselben Zeilen und Summen
 * wie die CSV-Datei (V-A-02). Ohne das Download-Recht erscheint ein Hinweis statt der Schaltflächen.
 */
export function DownloadButtons({
  base,
  params,
  formats = ["pdf", "csv", "xlsx"],
  disabled,
  perm,
  permLabel = "Auswertungen herunterladen",
}: {
  base: string;
  params: URLSearchParams | null;
  formats?: ExportFormat[];
  disabled?: boolean;
  perm: string;
  permLabel?: string;
}) {
  const { can } = useAuth();
  if (!can(perm)) {
    return <p className="small muted">Zum Herunterladen fehlt das Recht „{permLabel}“.</p>;
  }
  return (
    <div className="row">
      {formats.map((f) => (
        <button
          key={f}
          type="button"
          className="btn"
          disabled={disabled || !params}
          onClick={() => {
            if (!params) return;
            const p = new URLSearchParams(params);
            if (formats.length > 1 || f !== "pdf") p.set("format", f);
            downloadUrl(base, p);
          }}
        >
          {FORMAT_LABEL[f]}
        </button>
      ))}
    </div>
  );
}
