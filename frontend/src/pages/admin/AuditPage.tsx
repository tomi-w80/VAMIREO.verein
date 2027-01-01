import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../../api/client";
import type { AuditEntry } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { formatDateTime } from "../../components/format";
import { Alert, ErrorAlert, Loading } from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

const PAGE = 50;

export function AuditPage() {
  const [action, setAction] = useState("");
  const [objectId, setObjectId] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const { can } = useAuth();
  const [offset, setOffset] = useState(0);
  const [verify, setVerify] = useState<{
    valid: boolean;
    checked: number;
    first_invalid_id: number | null;
  } | null>(null);
  const [verifyError, setVerifyError] = useState<unknown>(null);
  const params = new URLSearchParams({ offset: String(offset), limit: String(PAGE) });
  if (action) params.set("action", action);
  if (objectId) params.set("object_id", objectId);
  if (from) params.set("date_from", from);
  if (to) params.set("date_to", to);
  const exportParams = new URLSearchParams(params);
  exportParams.delete("offset");
  exportParams.delete("limit");
  const page = useQuery({
    queryKey: ["audit", action, objectId, from, to, offset],
    queryFn: () => api.get<{ items: AuditEntry[]; total: number }>(`/admin/audit?${params}`),
  });
  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Audit-Protokoll</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Unveränderliches Protokoll aller sicherheits- und fachlich relevanten Aktionen. Personenbezogene
            Inhalte werden nicht protokolliert, nur Referenzen.
          </p>
        </div>
        <div className="row">
          {can("audit.export") && (
            <a className="btn" href={`/api/internal/v1/admin/audit/export?${exportParams}`}>
              Export CSV
            </a>
          )}
          <button
            className="btn"
            onClick={async () => {
              setVerifyError(null);
              try {
                setVerify(await api.post("/admin/audit/verify"));
              } catch (e) {
                setVerifyError(e);
              }
            }}
          >
            Integrität prüfen
          </button>
        </div>
      </div>
      <ErrorAlert error={verifyError} />
      {verify &&
        (verify.valid ? (
          <Alert kind="ok">
            Integrität bestätigt: {verify.checked} Einträge geprüft, keine Veränderung festgestellt.
          </Alert>
        ) : (
          <Alert kind="error">
            Die Prüfkette ist ab Eintrag {verify.first_invalid_id} unterbrochen. Bitte Datenschutz und
            IT-Sicherheit informieren.
          </Alert>
        ))}
      <div className="card">
        <div className="row" style={{ marginBottom: 12 }}>
          <div style={{ flex: "1 1 220px" }}>
            <label htmlFor="a-action" className="sr-only">
              Aktion
            </label>
            <input
              id="a-action"
              type="search"
              placeholder="Aktion, z. B. user. oder auth.login"
              value={action}
              onChange={(e) => {
                setAction(e.target.value);
                setOffset(0);
              }}
            />
          </div>
          <div style={{ flex: "1 1 220px" }}>
            <label htmlFor="a-obj" className="sr-only">
              Objekt-ID
            </label>
            <input
              id="a-obj"
              type="search"
              placeholder="Objekt-ID"
              value={objectId}
              onChange={(e) => {
                setObjectId(e.target.value.trim());
                setOffset(0);
              }}
            />
          </div>
          <div>
            <label htmlFor="a-from" className="sr-only">
              Von
            </label>
            <input
              id="a-from"
              type="date"
              title="Von"
              value={from}
              onChange={(e) => {
                setFrom(e.target.value);
                setOffset(0);
              }}
            />
          </div>
          <div>
            <label htmlFor="a-to" className="sr-only">
              Bis
            </label>
            <input
              id="a-to"
              type="date"
              title="Bis"
              value={to}
              onChange={(e) => {
                setTo(e.target.value);
                setOffset(0);
              }}
            />
          </div>
        </div>
        {can("audit.export") && (
          <p className="muted">Ohne Zeitraum umfasst der Export die letzten 90 Tage.</p>
        )}
        <ErrorAlert error={page.error} />
        {page.isLoading ? (
          <Loading />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Zeitpunkt</th>
                  <th>Handelnd</th>
                  <th>Aktion</th>
                  <th>Objekt</th>
                  <th>Details</th>
                </tr>
              </thead>
              <tbody>
                {page.data?.items.map((e) => (
                  <tr key={e.id}>
                    <td style={{ whiteSpace: "nowrap" }}>{formatDateTime(e.occurred_at)}</td>
                    <td>
                      {e.actor_name ??
                        (e.actor_type === "system"
                          ? "System"
                          : e.actor_type === "anonymous"
                            ? "Anonym"
                            : "–")}
                    </td>
                    <td className="mono">{e.action}</td>
                    <td className="mono" style={{ wordBreak: "break-all" }}>
                      {e.object_type ? `${e.object_type}: ${e.object_id ?? ""}` : "–"}
                    </td>
                    <td className="mono" style={{ fontSize: "0.8rem", wordBreak: "break-word" }}>
                      {Object.keys(e.details).length ? JSON.stringify(e.details) : ""}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {page.data && (
          <div className="row" style={{ marginTop: 12 }}>
            <span className="muted">{page.data.total} Einträge</span>
            <button
              className="btn small"
              disabled={offset === 0}
              onClick={() => setOffset(Math.max(0, offset - PAGE))}
            >
              Zurück
            </button>
            <button
              className="btn small"
              disabled={offset + PAGE >= page.data.total}
              onClick={() => setOffset(offset + PAGE)}
            >
              Weiter
            </button>
          </div>
        )}
      </div>
    </>
  );
}
