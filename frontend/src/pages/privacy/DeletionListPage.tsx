import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api/client";
import { useAction } from "../../api/hooks";
import {
  approveWarning,
  caseKey,
  caseLabel,
  caseTarget,
  defaultDeferUntil,
  recordCountsText,
  resultText,
  type DeletionCandidate,
  type DeletionOverview,
  type DeletionRequest,
} from "../../api/privacy";
import { formatDate, formatDateTime } from "../../components/format";
import { Alert, Dialog, ErrorAlert, Field, fieldError, Loading, TextArea } from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

const BASE = "/privacy/deletions";
const INVALIDATE = [["privacy-deletions"], ["member"], ["members"]];

/**
 * Mitglieder → Löschliste (0.5.5, OE-15): fällige Personen und Bankverbindungen nach dem Löschkonzept. Eine Person
 * schlägt vor, eine zweite gibt frei; erst mit der Freigabe wird anonymisiert bzw. werden die Bankdaten gelöscht.
 */
export function DeletionListPage() {
  const q = useQuery({ queryKey: ["privacy-deletions"], queryFn: () => api.get<DeletionOverview>(BASE) });
  const [proposeFor, setProposeFor] = useState<DeletionCandidate | null>(null);
  const [deferCase, setDeferCase] = useState<DeletionCandidate | null>(null);
  const [deferRequest, setDeferRequest] = useState<DeletionRequest | null>(null);
  const [approveFor, setApproveFor] = useState<DeletionRequest | null>(null);
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <ErrorAlert error={q.error} />;
  const ov = q.data;
  return (
    <div className="page">
      <div className="page-title">
        <h1>Löschliste</h1>
        <HelpLink />
      </div>
      <p className="muted">
        Zur Löschung fällig nach dem Löschkonzept des Vereins (Stichtag {formatDate(ov.today)}): ausgetretene
        Mitglieder und Kontakte 3 Jahre nach Ende des Jahres von Austritt bzw. letztem Vorgang,
        Bankverbindungen und Mandate 14 Monate nach dem letzten Einzug bzw. dem Ende der Nutzung. Die
        Anwendung löscht nichts selbst: Eine Person schlägt vor, eine <strong>zweite Person</strong> gibt
        frei. Buchhaltungsunterlagen (Rechnungen, Belege, Kontoumsätze, Lastschriften, Mahnungen) erscheinen
        je Kalenderjahr 8 Jahre nach Ende des Jahres, Zuwendungen und Zuwendungsbestätigungen nach 10 Jahren;
        Unterlagen von Förderprojekten erst nach „Aufbewahren bis“.
      </p>

      <section className="card" aria-labelledby="del-proposals">
        <h2 id="del-proposals">Offene Vorschläge ({ov.proposals.length})</h2>
        {ov.proposals.length === 0 ? (
          <p className="muted">Keine offenen Vorschläge.</p>
        ) : (
          <table className="table compact" aria-labelledby="del-proposals">
            <thead>
              <tr>
                <th>Fall</th>
                <th>Art</th>
                <th>Fällig seit</th>
                <th>Vorgeschlagen</th>
                <th>Stand</th>
                <th>
                  <span className="sr-only">Aktionen</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {ov.proposals.map((r) => (
                <tr key={r.id}>
                  <td>
                    <CaseLink c={r} />
                    {r.kind === "records" && (
                      <div className="muted small">{recordCountsText(r.record_counts)}</div>
                    )}
                    {r.proposal_note && <div className="muted small">{r.proposal_note}</div>}
                  </td>
                  <td>{r.kind_label}</td>
                  <td>{formatDate(r.due_on)}</td>
                  <td>
                    {r.proposed_by_name ?? "–"}
                    <div className="muted small">{formatDateTime(r.proposed_at)}</div>
                  </td>
                  <td>
                    <RequestState r={r} />
                  </td>
                  <td className="actions">
                    <button
                      type="button"
                      className="btn danger"
                      disabled={!r.can_approve || r.blockers === null || r.blockers.length > 0}
                      title={r.can_approve ? undefined : "Die Freigabe erteilt eine zweite Person."}
                      onClick={() => setApproveFor(r)}
                    >
                      Freigeben
                    </button>
                    <button type="button" className="btn" onClick={() => setDeferRequest(r)}>
                      Zurückstellen
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section className="card" aria-labelledby="del-due">
        <h2 id="del-due">Zur Löschung fällig ({ov.candidates.length})</h2>
        {ov.candidates.length === 0 ? (
          <p className="muted">Derzeit ist nichts fällig.</p>
        ) : (
          <CandidateTable
            labelledBy="del-due"
            items={ov.candidates}
            actions={(c) => (
              <>
                <button
                  type="button"
                  className="btn primary"
                  disabled={c.blockers.length > 0}
                  onClick={() => setProposeFor(c)}
                >
                  Vorschlagen
                </button>
                <button type="button" className="btn" onClick={() => setDeferCase(c)}>
                  Zurückstellen
                </button>
              </>
            )}
          />
        )}
      </section>

      {ov.deferred.length > 0 && (
        <section className="card" aria-labelledby="del-deferred">
          <h2 id="del-deferred">Zurückgestellt ({ov.deferred.length})</h2>
          <CandidateTable labelledBy="del-deferred" items={ov.deferred} />
        </section>
      )}

      <section className="card" aria-labelledby="del-history">
        <h2 id="del-history">Verlauf</h2>
        {ov.history.length === 0 ? (
          <p className="muted">Noch keine Löschungen oder Zurückstellungen.</p>
        ) : (
          <table className="table compact" aria-labelledby="del-history">
            <thead>
              <tr>
                <th>Datum</th>
                <th>Fall</th>
                <th>Ergebnis</th>
                <th>Beteiligte</th>
              </tr>
            </thead>
            <tbody>
              {ov.history.map((r) => (
                <tr key={r.id}>
                  <td>{formatDateTime(r.executed_at ?? r.decided_at)}</td>
                  <td>
                    {caseLabel(r)}
                    <div className="muted small">{r.kind_label}</div>
                  </td>
                  <td>
                    {r.status === "executed" ? (
                      <>
                        <span className="badge ok">ausgeführt</span> {resultText(r.result)}
                      </>
                    ) : (
                      <>
                        <span className="badge warn">zurückgestellt bis {formatDate(r.deferred_until)}</span>{" "}
                        {r.decision_reason}
                      </>
                    )}
                  </td>
                  <td>
                    {r.status === "executed"
                      ? `vorgeschlagen: ${r.proposed_by_name ?? "–"}, freigegeben: ${r.approved_by_name ?? "–"}`
                      : (r.decided_by_name ?? "–")}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      {proposeFor && <ProposeDialog c={proposeFor} onClose={() => setProposeFor(null)} />}
      {deferCase && <DeferDialog today={ov.today} c={deferCase} onClose={() => setDeferCase(null)} />}
      {deferRequest && (
        <DeferDialog today={ov.today} r={deferRequest} onClose={() => setDeferRequest(null)} />
      )}
      {approveFor && <ApproveDialog r={approveFor} onClose={() => setApproveFor(null)} />}
    </div>
  );
}

function RequestState({ r }: { r: DeletionRequest }) {
  if (r.blockers === null) return <span className="badge err">nicht mehr fällig – bitte zurückstellen</span>;
  if (r.blockers.length > 0) return <span className="badge err">gesperrt: {r.blockers.join("; ")}</span>;
  if (!r.can_approve) return <span className="badge warn">wartet auf Freigabe durch eine zweite Person</span>;
  return <span className="badge ok">bereit zur Freigabe</span>;
}

function CandidateTable({
  items,
  labelledBy,
  actions,
}: {
  items: DeletionCandidate[];
  labelledBy: string;
  actions?: (c: DeletionCandidate) => ReactNode;
}) {
  return (
    <table className="table compact" aria-labelledby={labelledBy}>
      <thead>
        <tr>
          <th>Fall</th>
          <th>Art</th>
          <th>Fällig seit</th>
          <th>Grundlage</th>
          <th>{actions ? "Sperre" : "Zurückgestellt"}</th>
          {actions && (
            <th>
              <span className="sr-only">Aktionen</span>
            </th>
          )}
        </tr>
      </thead>
      <tbody>
        {items.map((c) => (
          <tr key={caseKey(c)}>
            <td>
              <CaseLink c={c} />
              <div className="muted small">
                {c.kind === "records"
                  ? recordCountsText(c.record_counts)
                  : c.kind === "application"
                    ? "Antrag aus dem Mitgliederportal"
                    : c.is_member
                      ? "Mitglied"
                      : "Kontakt (kein Mitglied)"}
              </div>
            </td>
            <td>{c.kind_label}</td>
            <td>{formatDate(c.due_on)}</td>
            <td>{c.basis}</td>
            <td>
              {actions ? (
                c.blockers.length > 0 ? (
                  <span className="badge err">{c.blockers.join("; ")}</span>
                ) : (
                  "–"
                )
              ) : (
                <>
                  bis {formatDate(c.deferred_until)}
                  <div className="muted small">{c.deferred_reason}</div>
                </>
              )}
            </td>
            {actions && <td className="actions">{actions(c)}</td>}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function ProposeDialog({ c, onClose }: { c: DeletionCandidate; onClose: () => void }) {
  const [note, setNote] = useState("");
  const propose = useAction((body: unknown) => api.post(BASE, body), INVALIDATE);
  async function submit(e: FormEvent) {
    e.preventDefault();
    await propose
      .mutateAsync({ ...caseTarget(c), note })
      .then(onClose)
      .catch(() => null);
  }
  return (
    <Dialog
      open
      title="Zur Löschung vorschlagen"
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Abbrechen
          </button>
          <button type="submit" form="propose-form" className="btn primary" disabled={propose.isPending}>
            Vorschlagen
          </button>
        </>
      }
    >
      <form id="propose-form" onSubmit={submit} noValidate>
        <ErrorAlert error={propose.error} />
        <p>
          <strong>{caseLabel(c)}</strong> – {c.kind_label}. Gelöscht wird erst, wenn eine zweite Person den
          Vorschlag freigibt.
        </p>
        <TextArea
          label="Hinweis für die freigebende Person (optional)"
          value={note}
          onChange={setNote}
          maxLength={500}
          error={fieldError(propose.error, "note")}
        />
      </form>
    </Dialog>
  );
}

function DeferDialog({
  today,
  c,
  r,
  onClose,
}: {
  today: string;
  c?: DeletionCandidate;
  r?: DeletionRequest;
  onClose: () => void;
}) {
  const [reason, setReason] = useState("");
  const [until, setUntil] = useState(defaultDeferUntil(today));
  const defer = useAction(
    (body: unknown) => (r ? api.post(`${BASE}/${r.id}/defer`, body) : api.post(`${BASE}/defer`, body)),
    INVALIDATE,
  );
  const target = (r ?? c)!;
  async function submit(e: FormEvent) {
    e.preventDefault();
    const body = r ? { version: r.version, reason, until } : { ...caseTarget(c!), reason, until };
    await defer
      .mutateAsync(body)
      .then(onClose)
      .catch(() => null);
  }
  return (
    <Dialog
      open
      title={r ? "Vorschlag zurückstellen" : "Fall zurückstellen"}
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Abbrechen
          </button>
          <button type="submit" form="defer-form" className="btn primary" disabled={defer.isPending}>
            Zurückstellen
          </button>
        </>
      }
    >
      <form id="defer-form" onSubmit={submit} noValidate>
        <ErrorAlert error={defer.error} />
        <p>
          <strong>{caseLabel(target)}</strong>. Der Fall erscheint ab dem gewählten Datum wieder in der Liste.
        </p>
        <TextArea
          label="Grund"
          value={reason}
          onChange={setReason}
          maxLength={500}
          required
          error={fieldError(defer.error, "reason")}
        />
        <Field
          label="Wieder vorlegen ab"
          type="date"
          value={until}
          onChange={(e) => setUntil(e.target.value)}
          required
          error={fieldError(defer.error, "until")}
        />
      </form>
    </Dialog>
  );
}

function ApproveDialog({ r, onClose }: { r: DeletionRequest; onClose: () => void }) {
  const approve = useAction(
    (version: number) => api.post(`${BASE}/${r.id}/approve`, { version }),
    INVALIDATE,
  );
  return (
    <Dialog
      open
      title="Löschung freigeben"
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Abbrechen
          </button>
          <button
            type="button"
            className="btn danger"
            disabled={approve.isPending}
            onClick={() =>
              approve
                .mutateAsync(r.version)
                .then(onClose)
                .catch(() => null)
            }
          >
            Endgültig löschen
          </button>
        </>
      }
    >
      <ErrorAlert error={approve.error} />
      <Alert kind="warn">{approveWarning(r.kind)}</Alert>
      {r.kind === "records" && <p>Fällig: {recordCountsText(r.record_counts)}.</p>}
      <p>
        <strong>{caseLabel(r)}</strong>, vorgeschlagen von {r.proposed_by_name ?? "–"}
        {r.proposal_note ? ` („${r.proposal_note}“)` : ""}.
      </p>
    </Dialog>
  );
}

/** Fall mit Verweis auf den Kontakt; Aufnahmeanträge ohne Kontakt nur als Text. */
function CaseLink({ c }: { c: DeletionCandidate | DeletionRequest }) {
  if (c.kind === "circular" && c.circular_id)
    return <Link to={`/mitglieder/rundschreiben/${c.circular_id}`}>{caseLabel(c)}</Link>;
  return c.contact_id ? <Link to={`/mitglieder/${c.contact_id}`}>{caseLabel(c)}</Link> : <>{caseLabel(c)}</>;
}
