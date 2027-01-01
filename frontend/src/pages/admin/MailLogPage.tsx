import { useAuth } from "../../auth/AuthContext";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../../api/client";
import { useAction } from "../../api/hooks";
import type { MailLogPage as MailLogData } from "../../api/types";
import { MAIL_STATUS, formatDateTime } from "../../components/format";
import { ErrorAlert, Loading, SelectField } from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

const PAGE = 50;

/** sys → Anbindungen → Versandprotokoll (TA-M06): Empfänger, Betreff, Status – ohne Nachrichtentext. */
export function MailLogPage() {
  const { can } = useAuth();
  const canRequeue = can("system.smtp.manage");
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);
  const params = new URLSearchParams({ offset: String(offset), limit: String(PAGE) });
  if (status) params.set("status", status);
  if (q.trim()) params.set("q", q.trim());
  const key = ["mail-log", status, q, offset];
  const page = useQuery({
    queryKey: key,
    queryFn: () => api.get<MailLogData>(`/admin/smtp/messages?${params}`),
  });
  const requeue = useAction((id: string) => api.post(`/admin/smtp/messages/${id}/requeue`), [["mail-log"]]);
  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Versandprotokoll</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Alle von der Anwendung versendeten E-Mails mit Status. Der Nachrichtentext wird hier nicht
            angezeigt. Fehlgeschlagene Nachrichten können erneut in die Warteschlange gestellt werden.
          </p>
        </div>
      </div>
      <div className="card">
        <div className="row" style={{ marginBottom: 12 }}>
          <div style={{ flex: "1 1 260px" }}>
            <label htmlFor="m-q" className="sr-only">
              Empfänger oder Vorlage
            </label>
            <input
              id="m-q"
              type="search"
              placeholder="Empfänger oder Vorlage"
              value={q}
              onChange={(e) => {
                setQ(e.target.value);
                setOffset(0);
              }}
            />
          </div>
          <SelectField
            label="Status"
            value={status}
            onChange={(v) => {
              setStatus(v);
              setOffset(0);
            }}
            options={[
              { value: "", label: "Alle" },
              ...Object.entries(MAIL_STATUS).map(([value, s]) => ({ value, label: s.label })),
            ]}
          />
        </div>
        <ErrorAlert error={page.error ?? requeue.error} />
        {page.isLoading ? (
          <Loading />
        ) : page.data?.items.length === 0 ? (
          <p className="muted">Keine Nachrichten.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Erstellt</th>
                  <th>Empfänger</th>
                  <th>Betreff</th>
                  <th>Vorlage</th>
                  <th>Status</th>
                  <th>Versuche</th>
                  <th>
                    <span className="sr-only">Aktionen</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {page.data?.items.map((m) => {
                  const st = MAIL_STATUS[m.status];
                  return (
                    <tr key={m.id}>
                      <td style={{ whiteSpace: "nowrap" }}>{formatDateTime(m.created_at)}</td>
                      <td style={{ wordBreak: "break-all" }}>{m.to_address}</td>
                      <td>{m.subject}</td>
                      <td className="mono">{m.template_key ?? "–"}</td>
                      <td>
                        <span className={`badge ${st?.kind ?? ""}`}>{st?.label ?? m.status}</span>
                        {m.handed_over_at && (
                          <div className="small muted">{formatDateTime(m.handed_over_at)}</div>
                        )}
                        {m.last_error && <div className="small">{m.last_error}</div>}
                      </td>
                      <td>{m.attempts}</td>
                      <td className="actions">
                        {canRequeue && m.status === "fehlgeschlagen" && (
                          <button
                            className="btn small"
                            disabled={requeue.isPending}
                            onClick={() => void requeue.mutateAsync(m.id).catch(() => null)}
                          >
                            Erneut senden
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        {page.data && page.data.total > PAGE && (
          <div className="row" style={{ marginTop: 12 }}>
            <span className="muted">{page.data.total} Nachrichten</span>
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
