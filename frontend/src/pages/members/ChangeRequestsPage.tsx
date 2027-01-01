import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { changeBadge, isChangeOpen, type ChangeDetail, type ChangeList } from "../../api/changeRequests";
import { api } from "../../api/client";
import { useAction } from "../../api/hooks";
import { euro } from "../../api/portal";
import { formatDate, formatDateTime } from "../../components/format";
import {
  Alert,
  Dialog,
  ErrorAlert,
  Field,
  fieldError,
  Loading,
  SelectField,
  TextArea,
} from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

const BASE = "/change-requests";
const INVALIDATE = [["change-requests"], ["change-request"], ["assignments"], ["members"]];

const FILTERS = [
  { value: "open", label: "Offen" },
  { value: "", label: "Alle" },
  { value: "approved", label: "Genehmigt" },
  { value: "rejected", label: "Abgelehnt" },
  { value: "withdrawn", label: "Zurückgezogen" },
];

/** Mitglieder → Beitragsänderungen (0.6.2, V-P-03): Anträge von Mitgliedern aus dem Portal. */
export function ChangeRequestsPage() {
  const [filter, setFilter] = useState("open");
  const q = useQuery({
    queryKey: ["change-requests", filter],
    queryFn: () => api.get<ChangeList>(`${BASE}${filter ? `?status=${filter}` : ""}`),
  });
  return (
    <div className="page">
      <div className="page-title">
        <h1>Beitragsänderungen</h1>
        <HelpLink />
      </div>
      <p className="muted">
        Mitglieder beantragen im Mitgliederportal einen anderen Beitrag oder einen anderen zusätzlichen
        Betrag, nachdem sie sich über einen Link an ihre hinterlegte E-Mail-Adresse ausgewiesen haben. Nichts
        ändert sich automatisch: Sie prüfen, fragen bei Bedarf nach und genehmigen oder lehnen ab.
      </p>
      <div className="toolbar">
        <SelectField label="Anzeigen" value={filter} onChange={setFilter} options={FILTERS} />
      </div>
      {q.isLoading && <Loading />}
      {q.error && <ErrorAlert error={q.error} />}
      {q.data && (
        <section className="card" aria-labelledby="changes-head">
          <h2 id="changes-head">
            {q.data.items.length} {q.data.items.length === 1 ? "Antrag" : "Anträge"}
            {filter !== "open" && q.data.open_count > 0 && (
              <span className="muted small"> ({q.data.open_count} offen)</span>
            )}
          </h2>
          {q.data.items.length === 0 ? (
            <p className="muted">Keine Anträge.</p>
          ) : (
            <table className="table compact" aria-labelledby="changes-head">
              <thead>
                <tr>
                  <th>Referenz</th>
                  <th>Mitglied</th>
                  <th>Neuer Beitrag</th>
                  <th>Gewünscht ab</th>
                  <th>Eingegangen</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {q.data.items.map((r) => (
                  <tr key={r.id}>
                    <td>
                      <Link to={`/mitglieder/beitragsaenderungen/${r.id}`}>{r.reference}</Link>
                    </td>
                    <td>
                      {r.member_number ? `${r.member_number} ` : ""}
                      {r.name}
                    </td>
                    <td>
                      {r.contribution}
                      {Number(r.additional_amount) > 0 && <> + {euro(r.additional_amount)}</>}
                    </td>
                    <td>{formatDate(r.desired_from)}</td>
                    <td>{formatDateTime(r.created_at)}</td>
                    <td>
                      <span className={changeBadge(r.status)}>{r.status_label}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      )}
    </div>
  );
}

type Dlg = "question" | "approve" | "reject" | "withdrawn" | null;

export function ChangeRequestPage() {
  const { id = "" } = useParams();
  const q = useQuery({
    queryKey: ["change-request", id],
    queryFn: () => api.get<ChangeDetail>(`${BASE}/${id}`),
  });
  const [dlg, setDlg] = useState<Dlg>(null);
  const review = useAction(
    (version: number) => api.post<ChangeDetail>(`${BASE}/${id}/review`, { version }),
    INVALIDATE,
  );
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <ErrorAlert error={q.error} />;
  const r = q.data;
  const open = isChangeOpen(r.status);
  const cur = r.current;
  return (
    <div className="page">
      <p>
        <Link to="/mitglieder/beitragsaenderungen">← Alle Beitragsänderungen</Link>
      </p>
      <div className="page-title">
        <h1>
          Beitragsänderung {r.reference} <span className={changeBadge(r.status)}>{r.status_label}</span>
        </h1>
        <HelpLink />
      </div>
      {r.status === "approved" && (
        <Alert kind="ok">
          Genehmigt{r.decided_by ? ` von ${r.decided_by}` : ""} am {formatDateTime(r.decided_at)}, gültig ab{" "}
          {formatDate(r.effective_from)}. Die neue Beitragszuordnung steht beim{" "}
          <Link to={`/mitglieder/${r.contact_id}`}>Mitglied</Link>.
        </Alert>
      )}
      {(r.status === "rejected" || r.status === "withdrawn") && (
        <Alert>
          {r.status_label} am {formatDateTime(r.decided_at)}
          {r.decided_by ? ` von ${r.decided_by}` : ""}
          {r.decision_note ? `: ${r.decision_note}` : "."}
        </Alert>
      )}
      {r.status === "question" && (
        <Alert kind="warn">
          Rückfrage gesendet – der Antrag wartet auf die Antwort (Link 14 Tage gültig).
        </Alert>
      )}
      {open && r.assignment_changed && (
        <Alert kind="warn">
          Die Beitragszuordnung des Mitglieds hat sich seit dem Antrag geändert. Bitte vor der Genehmigung
          prüfen.
        </Alert>
      )}
      {open && r.drafts_after > 0 && (
        <Alert kind="warn">
          Es gibt {r.drafts_after} Rechnungsentwurf/-entwürfe der bisherigen Zuordnung ab dem vorgeschlagenen
          Termin. Bitte die Entwürfe vor der Genehmigung verwerfen.
        </Alert>
      )}
      {open && (
        <div className="toolbar">
          {r.status === "received" && (
            <button
              type="button"
              className="btn"
              onClick={() => review.mutate(r.version)}
              disabled={review.isPending}
            >
              Prüfung beginnen
            </button>
          )}
          {r.status !== "question" && (
            <>
              <button type="button" className="btn primary" onClick={() => setDlg("approve")}>
                Genehmigen …
              </button>
              <button type="button" className="btn" onClick={() => setDlg("question")}>
                Rückfrage …
              </button>
            </>
          )}
          <button type="button" className="btn" onClick={() => setDlg("reject")}>
            Ablehnen …
          </button>
          <button type="button" className="btn" onClick={() => setDlg("withdrawn")}>
            Als zurückgezogen kennzeichnen …
          </button>
        </div>
      )}
      <ErrorAlert error={review.error} />
      <section className="card" aria-labelledby="chg-member">
        <h2 id="chg-member">Mitglied</h2>
        <dl className="facts">
          <dt>Mitglied</dt>
          <dd>
            <Link to={`/mitglieder/${r.contact_id}`}>
              {r.member_number ? `${r.member_number} ` : ""}
              {r.name}
            </Link>
          </dd>
          <dt>E-Mail</dt>
          <dd>{r.email ?? "–"}</dd>
          <dt>Bemerkung</dt>
          <dd className="pre-line">{r.remark ?? "–"}</dd>
        </dl>
      </section>
      <section className="card" aria-labelledby="chg-contrib">
        <h2 id="chg-contrib">Beitrag</h2>
        <dl className="facts">
          {open && (
            <>
              <dt>Bisher</dt>
              <dd>
                {cur.name ? (
                  <>
                    {cur.name}
                    {cur.amount && ` – ${euro(cur.amount)} ${cur.interval_label ?? ""}`}
                    {Number(cur.additional_amount) > 0 && ` zuzüglich ${euro(cur.additional_amount)}`}
                    <span className="muted small">
                      {" "}
                      (seit {formatDate(cur.valid_from)}
                      {cur.next_invoice_date ? `, nächste Rechnung ${formatDate(cur.next_invoice_date)}` : ""}
                      )
                    </span>
                  </>
                ) : (
                  "keine Beitragszuordnung"
                )}
              </dd>
            </>
          )}
          <dt>Beantragt</dt>
          <dd>
            {r.requested.name}
            {r.requested.amount && ` – ${euro(r.requested.amount)} ${r.requested.interval_label ?? ""}`}
            {Number(r.additional_amount) > 0 && ` zuzüglich ${euro(r.additional_amount)}`}
          </dd>
          <dt>Gewünscht ab</dt>
          <dd>{formatDate(r.desired_from)}</dd>
          {open && (
            <>
              <dt>Frühestens</dt>
              <dd>
                {formatDate(r.earliest_now)}
                <span className="muted small"> (Beginn des nächsten Abrechnungszeitraums)</span>
              </dd>
            </>
          )}
        </dl>
      </section>
      <section className="card" aria-labelledby="chg-events">
        <h2 id="chg-events">Verlauf</h2>
        <ol className="app-events">
          {r.events.map((e, i) => (
            <li key={i}>
              <strong>{e.label}</strong> <span className="muted small">{formatDateTime(e.created_at)}</span>
              {e.by && <span className="muted small"> – {e.by}</span>}
              {e.text && <div className="pre-line">{e.text}</div>}
            </li>
          ))}
        </ol>
      </section>
      {dlg === "question" && <QuestionDialog r={r} onClose={() => setDlg(null)} />}
      {dlg === "approve" && <ApproveDialog r={r} onClose={() => setDlg(null)} />}
      {(dlg === "reject" || dlg === "withdrawn") && (
        <DecisionDialog r={r} kind={dlg} onClose={() => setDlg(null)} />
      )}
    </div>
  );
}

function QuestionDialog({ r, onClose }: { r: ChangeDetail; onClose: () => void }) {
  const [text, setText] = useState("");
  const ask = useAction(() => api.post(`${BASE}/${r.id}/question`, { version: r.version, text }), INVALIDATE);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (await ask.mutateAsync(undefined).catch(() => null)) onClose();
  };
  return (
    <Dialog
      open
      title={`Rückfrage zu ${r.reference}`}
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Abbrechen
          </button>
          <button type="submit" form="cq-form" className="btn primary" disabled={ask.isPending}>
            Rückfrage senden
          </button>
        </>
      }
    >
      <p className="muted">
        Die Rückfrage geht per E-Mail an die hinterlegte Adresse des Mitglieds, mit einem Link zur Antwort (14
        Tage gültig). Bitte keine Bankdaten in die Nachricht schreiben.
      </p>
      <ErrorAlert error={ask.error} />
      <form id="cq-form" onSubmit={submit} noValidate>
        <TextArea
          label="Rückfrage"
          value={text}
          onChange={setText}
          rows={5}
          maxLength={4000}
          required
          error={fieldError(ask.error, "text")}
        />
      </form>
    </Dialog>
  );
}

function ApproveDialog({ r, onClose }: { r: ChangeDetail; onClose: () => void }) {
  const [from, setFrom] = useState(r.proposed_from ?? r.desired_from);
  const approve = useAction(
    () =>
      api.post<ChangeDetail>(`${BASE}/${r.id}/approve`, { version: r.version, effective_from: from || null }),
    INVALIDATE,
  );
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (await approve.mutateAsync(undefined).catch(() => null)) onClose();
  };
  return (
    <Dialog
      open
      title={`Beitragsänderung ${r.reference} genehmigen`}
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Abbrechen
          </button>
          <button type="submit" form="approve-form" className="btn primary" disabled={approve.isPending}>
            Genehmigen
          </button>
        </>
      }
    >
      <p className="muted">
        Ab dem Termin gilt eine neue Beitragszuordnung „{r.requested.name}“
        {Number(r.additional_amount) > 0 ? ` zuzüglich ${euro(r.additional_amount)}` : ""}; die bisherige
        endet am Vortag („Ändern ab“). Bereits ausgestellte Rechnungen bleiben unverändert. Das Mitglied
        erhält eine E-Mail.
      </p>
      <ErrorAlert error={approve.error} />
      <form id="approve-form" onSubmit={submit} noValidate>
        <Field
          label="Gültig ab"
          type="date"
          min={r.earliest_now ?? undefined}
          value={from}
          onChange={(e) => setFrom(e.target.value)}
          hint={`Frühestens ${formatDate(r.earliest_now)}; gewünscht war ${formatDate(r.desired_from)}.`}
          error={fieldError(approve.error, "effective_from")}
        />
      </form>
    </Dialog>
  );
}

function DecisionDialog({
  r,
  kind,
  onClose,
}: {
  r: ChangeDetail;
  kind: "reject" | "withdrawn";
  onClose: () => void;
}) {
  const [reason, setReason] = useState("");
  const [message, setMessage] = useState("");
  const reject = kind === "reject";
  const act = useAction(
    () =>
      reject
        ? api.post(`${BASE}/${r.id}/reject`, { version: r.version, reason, message: message || null })
        : api.post(`${BASE}/${r.id}/withdrawn`, { version: r.version, note: reason }),
    INVALIDATE,
  );
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (await act.mutateAsync(undefined).catch(() => null)) onClose();
  };
  return (
    <Dialog
      open
      title={
        reject ? `Antrag ${r.reference} ablehnen` : `Antrag ${r.reference} als zurückgezogen kennzeichnen`
      }
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Abbrechen
          </button>
          <button type="submit" form="cdecision-form" className="btn primary" disabled={act.isPending}>
            {reject ? "Ablehnen" : "Kennzeichnen"}
          </button>
        </>
      }
    >
      <ErrorAlert error={act.error} />
      <form id="cdecision-form" onSubmit={submit} noValidate>
        <TextArea
          label={reject ? "Interne Begründung" : "Wie wurde der Rückzug mitgeteilt?"}
          value={reason}
          onChange={setReason}
          maxLength={2000}
          required
          hint={reject ? "Nur intern sichtbar, nicht in der E-Mail." : "Es wird keine E-Mail gesendet."}
          error={fieldError(act.error, reject ? "reason" : "note")}
        />
        {reject && (
          <TextArea
            label="Mitteilung an das Mitglied"
            value={message}
            onChange={setMessage}
            maxLength={4000}
            rows={4}
            hint="Optional; erscheint in der E-Mail zur Ablehnung."
          />
        )}
      </form>
    </Dialog>
  );
}
