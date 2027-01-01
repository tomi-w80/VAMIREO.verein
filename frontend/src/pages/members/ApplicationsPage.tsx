import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { isOpen, statusBadge, type ApplicationDetail, type ApplicationList } from "../../api/applications";
import { api } from "../../api/client";
import type { ContributionType, PaymentTerm } from "../../api/contributions";
import { useAction } from "../../api/hooks";
import { downloadUrl } from "../../api/members";
import { euro } from "../../api/portal";
import { formatBytes, formatDate, formatDateTime } from "../../components/format";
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

const BASE = "/applications";
const INVALIDATE = [["applications"], ["application"], ["members"]];

const FILTERS = [
  { value: "open", label: "Offen" },
  { value: "", label: "Alle" },
  { value: "accepted", label: "Angenommen" },
  { value: "rejected", label: "Abgelehnt" },
  { value: "withdrawn", label: "Zurückgezogen" },
];

/** Mitglieder → Anträge (0.6.1, V-P-02): Aufnahmeanträge aus dem Mitgliederportal, nach Bestätigung per E-Mail. */
export function ApplicationsPage() {
  const [filter, setFilter] = useState("open");
  const q = useQuery({
    queryKey: ["applications", filter],
    queryFn: () => api.get<ApplicationList>(`${BASE}${filter ? `?status=${filter}` : ""}`),
  });
  return (
    <div className="page">
      <div className="page-title">
        <h1>Aufnahmeanträge</h1>
        <HelpLink />
      </div>
      <p className="muted">
        Anträge aus dem Mitgliederportal erscheinen hier, sobald die antragstellende Person (bei
        Minderjährigen die gesetzliche Vertretung) sie per E-Mail bestätigt hat. Nichts wird automatisch
        aufgenommen: Sie prüfen, fragen bei Bedarf nach und nehmen an oder lehnen ab.
      </p>
      <div className="toolbar">
        <SelectField label="Anzeigen" value={filter} onChange={setFilter} options={FILTERS} />
      </div>
      {q.isLoading && <Loading />}
      {q.error && <ErrorAlert error={q.error} />}
      {q.data && (
        <section className="card" aria-labelledby="apps-head">
          <h2 id="apps-head">
            {q.data.items.length} {q.data.items.length === 1 ? "Antrag" : "Anträge"}
            {filter !== "open" && q.data.open_count > 0 && (
              <span className="muted small"> ({q.data.open_count} offen)</span>
            )}
          </h2>
          {q.data.items.length === 0 ? (
            <p className="muted">Keine Anträge.</p>
          ) : (
            <table className="table compact" aria-labelledby="apps-head">
              <thead>
                <tr>
                  <th>Referenz</th>
                  <th>Name</th>
                  <th>Beitrag</th>
                  <th>Eingegangen</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {q.data.items.map((a) => (
                  <tr key={a.id}>
                    <td>
                      <Link to={`/mitglieder/antraege/${a.id}`}>{a.reference}</Link>
                    </td>
                    <td>
                      {a.name}
                      {a.kind === "organization" && <span className="muted small"> (Organisation)</span>}
                      {a.minor && <span className="badge">minderjährig</span>}
                    </td>
                    <td>{a.contribution}</td>
                    <td>{formatDateTime(a.confirmed_at)}</td>
                    <td>
                      <span className={statusBadge(a.status)}>{a.status_label}</span>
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

type Dlg = "question" | "accept" | "reject" | "withdrawn" | null;

export function ApplicationPage() {
  const { id = "" } = useParams();
  const q = useQuery({
    queryKey: ["application", id],
    queryFn: () => api.get<ApplicationDetail>(`${BASE}/${id}`),
  });
  const [dlg, setDlg] = useState<Dlg>(null);
  const review = useAction(
    (version: number) => api.post<ApplicationDetail>(`${BASE}/${id}/review`, { version }),
    INVALIDATE,
  );
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <ErrorAlert error={q.error} />;
  const a = q.data;
  const open = isOpen(a.status);
  const person = a.kind === "person";
  return (
    <div className="page">
      <p>
        <Link to="/mitglieder/antraege">← Alle Anträge</Link>
      </p>
      <div className="page-title">
        <h1>
          Antrag {a.reference} <span className={statusBadge(a.status)}>{a.status_label}</span>
        </h1>
        <HelpLink />
      </div>
      {a.status === "accepted" && a.contact_id && (
        <Alert kind="ok">
          Angenommen{a.decided_by ? ` von ${a.decided_by}` : ""} am {formatDateTime(a.decided_at)}. Mitglied{" "}
          <Link to={`/mitglieder/${a.contact_id}`}>{a.contact_number ?? "öffnen"}</Link>.
          {a.payment_method === "direct_debit" &&
            " Bitte das unterschriebene SEPA-Lastschriftmandat nach Eingang in der Mitgliedsmaske erfassen."}
        </Alert>
      )}
      {(a.status === "rejected" || a.status === "withdrawn") && (
        <Alert>
          {a.status_label} am {formatDateTime(a.decided_at)}
          {a.decided_by ? ` von ${a.decided_by}` : ""}
          {a.decision_note ? `: ${a.decision_note}` : "."}
        </Alert>
      )}
      {a.status === "question" && (
        <Alert kind="warn">
          Rückfrage gesendet – der Antrag wartet auf die Antwort (Link 14 Tage gültig).
        </Alert>
      )}
      {open && a.duplicates.length > 0 && (
        <Alert kind="warn">
          Mögliche Dubletten – bitte prüfen, bevor Sie annehmen. Bei Annahme wird immer ein neuer Kontakt
          angelegt.
          <ul>
            {a.duplicates.map((d) => (
              <li key={d.contact_id}>
                <Link to={`/mitglieder/${d.contact_id}`}>
                  {d.number ? `${d.number} ` : ""}
                  {d.name}
                </Link>{" "}
                ({d.reasons.join(", ")}
                {d.archived ? ", archiviert" : ""}
                {d.is_member ? "" : ", kein Mitglied"})
              </li>
            ))}
          </ul>
        </Alert>
      )}
      {open && (
        <div className="toolbar">
          {a.status === "received" && (
            <button
              type="button"
              className="btn"
              onClick={() => review.mutate(a.version)}
              disabled={review.isPending}
            >
              Prüfung beginnen
            </button>
          )}
          {a.status !== "question" && (
            <>
              <button type="button" className="btn primary" onClick={() => setDlg("accept")}>
                Annehmen …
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

      <section className="card" aria-labelledby="app-person">
        <h2 id="app-person">{person ? "Person" : "Organisation"}</h2>
        <dl className="facts">
          {person ? (
            <>
              <dt>Name</dt>
              <dd>{[a.salutation, a.title, a.first_name, a.last_name].filter(Boolean).join(" ")}</dd>
              <dt>Geburtsdatum</dt>
              <dd>{formatDate(a.birth_date)}</dd>
            </>
          ) : (
            <>
              <dt>Organisation</dt>
              <dd>{a.last_name}</dd>
              <dt>Ansprechperson</dt>
              <dd>{a.contact_person ?? "–"}</dd>
            </>
          )}
          <dt>Anschrift</dt>
          <dd>
            {a.street}, {a.postal_code} {a.city}
            {a.district ? ` (${a.district})` : ""}
          </dd>
          <dt>E-Mail</dt>
          <dd>{a.email}</dd>
          <dt>Telefon</dt>
          <dd>{a.phone ?? "–"}</dd>
          {a.guardian_name && (
            <>
              <dt>Gesetzliche Vertretung</dt>
              <dd>
                {a.guardian_name} ({a.guardian_email}) – hat per E-Mail zugestimmt
              </dd>
            </>
          )}
          <dt>Bemerkung</dt>
          <dd className="pre-line">{a.remark ?? "–"}</dd>
        </dl>
      </section>

      <section className="card" aria-labelledby="app-contrib">
        <h2 id="app-contrib">Beitrag und Zahlung</h2>
        <dl className="facts">
          <dt>Beitrag</dt>
          <dd>{a.contribution}</dd>
          <dt>Zusätzlicher Betrag</dt>
          <dd>{euro(a.additional_amount)}</dd>
          <dt>Zahlung</dt>
          <dd>
            {a.payment_method === "direct_debit"
              ? `Lastschrift, IBAN ${a.iban_masked}${a.account_holder ? `, Inhaber ${a.account_holder}` : ""} – Mandat folgt auf Papier`
              : "Überweisung"}
          </dd>
          <dt>Gewünschter Eintritt</dt>
          <dd>{formatDate(a.desired_entry)}</dd>
          <dt>Nachweis</dt>
          <dd>
            {a.proof_file_name ? (
              <button type="button" className="btn link" onClick={() => downloadUrl(`${BASE}/${a.id}/proof`)}>
                {a.proof_file_name} ({formatBytes(a.proof_size ?? 0)}) herunterladen
              </button>
            ) : (
              "–"
            )}
          </dd>
          <dt>Kenntnisnahme</dt>
          <dd>
            {a.acknowledgements.map((k) => `${k.label} (${k.version})`).join(", ")} am{" "}
            {formatDateTime(a.acknowledged_at)}
          </dd>
        </dl>
      </section>

      <section className="card" aria-labelledby="app-events">
        <h2 id="app-events">Verlauf</h2>
        <ol className="app-events">
          {a.events.map((e, i) => (
            <li key={i}>
              <strong>{e.label}</strong> <span className="muted small">{formatDateTime(e.created_at)}</span>
              {e.by && <span className="muted small"> – {e.by}</span>}
              {e.text && <div className="pre-line">{e.text}</div>}
            </li>
          ))}
        </ol>
      </section>

      {dlg === "question" && <QuestionDialog a={a} onClose={() => setDlg(null)} />}
      {dlg === "accept" && <AcceptDialog a={a} onClose={() => setDlg(null)} />}
      {(dlg === "reject" || dlg === "withdrawn") && (
        <DecisionDialog a={a} kind={dlg} onClose={() => setDlg(null)} />
      )}
    </div>
  );
}

function QuestionDialog({ a, onClose }: { a: ApplicationDetail; onClose: () => void }) {
  const [text, setText] = useState("");
  const ask = useAction(() => api.post(`${BASE}/${a.id}/question`, { version: a.version, text }), INVALIDATE);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (await ask.mutateAsync(undefined).catch(() => null)) onClose();
  };
  return (
    <Dialog
      open
      title={`Rückfrage zu ${a.reference}`}
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Abbrechen
          </button>
          <button type="submit" form="q-form" className="btn primary" disabled={ask.isPending}>
            Rückfrage senden
          </button>
        </>
      }
    >
      <p className="muted">
        Die Rückfrage geht per E-Mail an {a.email}, mit einem Link zur Antwort (14 Tage gültig). Bitte keine
        Bankdaten in die Nachricht schreiben.
      </p>
      <ErrorAlert error={ask.error} />
      <form id="q-form" onSubmit={submit} noValidate>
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

function AcceptDialog({ a, onClose }: { a: ApplicationDetail; onClose: () => void }) {
  const navigate = useNavigate();
  const types = useQuery({
    queryKey: ["contribution-types-active"],
    queryFn: () => api.get<ContributionType[]>("/contributions/types?include_inactive=false"),
    retry: false,
  });
  const terms = useQuery({
    queryKey: ["payment-terms"],
    queryFn: () => api.get<PaymentTerm[]>("/contributions/payment-terms"),
    retry: false,
  });
  const person = a.kind === "person";
  const [v, setV] = useState({
    salutation: a.salutation ?? "",
    title: a.title ?? "",
    first_name: a.first_name ?? "",
    last_name: a.last_name,
    contact_person: a.contact_person ?? "",
    birth_date: a.birth_date ?? "",
    street: a.street,
    postal_code: a.postal_code,
    city: a.city,
    district: a.district ?? "",
    email: a.email,
    phone: a.phone ?? "",
    number: "",
    entry_date: a.desired_entry,
    contribution_type_id: a.contribution_type_id,
    additional_amount: a.additional_amount,
    payment_term_id: "",
    create_bank_account: a.payment_method === "direct_debit",
  });
  const set = (k: keyof typeof v) => (e: { target: { value: string } }) =>
    setV({ ...v, [k]: e.target.value });
  const accept = useAction(
    () =>
      api.post<ApplicationDetail>(`${BASE}/${a.id}/accept`, {
        ...v,
        version: a.version,
        salutation: v.salutation || null,
        title: v.title || null,
        first_name: v.first_name || null,
        contact_person: v.contact_person || null,
        birth_date: person ? v.birth_date || null : null,
        district: v.district || null,
        phone: v.phone || null,
        number: v.number || null,
        payment_term_id: v.payment_term_id || null,
        additional_amount: v.additional_amount || "0",
      }),
    INVALIDATE,
  );
  const err = (k: string) => fieldError(accept.error, k);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const r = await accept.mutateAsync(undefined).catch(() => null);
    if (r) {
      onClose();
      if (r.contact_id) navigate(`/mitglieder/${r.contact_id}`);
    }
  };
  // Beitrag des Antrags auch dann anbieten, wenn die Beitragsliste ohne Beitragsrecht nicht lesbar ist
  const typeOptions = types.data
    ? types.data.filter((t) => t.kind === "contribution").map((t) => ({ value: t.id, label: t.name }))
    : [{ value: a.contribution_type_id, label: a.contribution }];
  return (
    <Dialog
      open
      title={`Antrag ${a.reference} annehmen`}
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Abbrechen
          </button>
          <button type="submit" form="accept-form" className="btn primary" disabled={accept.isPending}>
            Annehmen und Mitglied anlegen
          </button>
        </>
      }
    >
      <p className="muted">
        Legt ein neues Mitglied mit dem Beitrag ab dem Eintritt an
        {a.payment_method === "direct_debit"
          ? " und die Bankverbindung (ohne Mandat: das folgt auf Papier)"
          : ""}{" "}
        und informiert die antragstellende Person per E-Mail mit Mitgliedsnummer und Eintritt. Angaben können
        Sie hier korrigieren.
      </p>
      <ErrorAlert error={accept.error} />
      <form id="accept-form" onSubmit={submit} noValidate>
        {person ? (
          <>
            <Field label="Anrede" value={v.salutation} onChange={set("salutation")} maxLength={50} />
            <Field label="Titel" value={v.title} onChange={set("title")} maxLength={100} />
            <Field label="Vorname" value={v.first_name} onChange={set("first_name")} maxLength={200} />
            <Field
              label="Nachname"
              value={v.last_name}
              onChange={set("last_name")}
              error={err("last_name")}
              required
            />
            <Field
              label="Geburtsdatum"
              type="date"
              value={v.birth_date}
              onChange={set("birth_date")}
              error={err("birth_date")}
            />
          </>
        ) : (
          <>
            <Field
              label="Name der Organisation"
              value={v.last_name}
              onChange={set("last_name")}
              error={err("last_name")}
              required
            />
            <Field label="Ansprechperson" value={v.contact_person} onChange={set("contact_person")} />
          </>
        )}
        <Field label="Straße" value={v.street} onChange={set("street")} error={err("street")} />
        <Field label="PLZ" value={v.postal_code} onChange={set("postal_code")} error={err("postal_code")} />
        <Field label="Ort" value={v.city} onChange={set("city")} error={err("city")} />
        <Field label="Ortsteil" value={v.district} onChange={set("district")} />
        <Field label="E-Mail" type="email" value={v.email} onChange={set("email")} error={err("email")} />
        <Field label="Telefon" value={v.phone} onChange={set("phone")} />
        <Field
          label="Mitgliedsnummer"
          value={v.number}
          onChange={set("number")}
          placeholder={a.suggested_number ?? ""}
          hint={
            a.suggested_number
              ? `Leer lassen: nächste Nummer aus dem Nummernkreis (derzeit ${a.suggested_number}).`
              : "Die automatische Vergabe ist ausgeschaltet: bitte eine Nummer eingeben."
          }
          error={err("number")}
        />
        <Field
          label="Eintritt"
          type="date"
          value={v.entry_date}
          onChange={set("entry_date")}
          error={err("entry_date")}
          required
        />
        <SelectField
          label="Beitrag"
          value={v.contribution_type_id}
          onChange={(x) => setV({ ...v, contribution_type_id: x })}
          options={typeOptions}
          error={err("contribution_type_id")}
        />
        <Field
          label="Zusätzlicher Betrag (€)"
          value={v.additional_amount}
          onChange={set("additional_amount")}
          inputMode="decimal"
          error={err("additional_amount")}
        />
        {terms.data && (
          <SelectField
            label="Zahlungsart"
            value={v.payment_term_id}
            onChange={(x) => setV({ ...v, payment_term_id: x })}
            options={[
              { value: "", label: "Vorgabe des Beitrags" },
              ...terms.data.filter((t) => t.active).map((t) => ({ value: t.id, label: t.name })),
            ]}
            error={err("payment_term_id")}
          />
        )}
        {a.payment_method === "direct_debit" && (
          <label className="check">
            <input
              type="checkbox"
              checked={v.create_bank_account}
              onChange={(e) => setV({ ...v, create_bank_account: e.target.checked })}
            />
            <span>Bankverbindung aus dem Antrag anlegen (IBAN {a.iban_masked})</span>
          </label>
        )}
      </form>
    </Dialog>
  );
}

function DecisionDialog({
  a,
  kind,
  onClose,
}: {
  a: ApplicationDetail;
  kind: "reject" | "withdrawn";
  onClose: () => void;
}) {
  const [reason, setReason] = useState("");
  const [message, setMessage] = useState("");
  const reject = kind === "reject";
  const act = useAction(
    () =>
      reject
        ? api.post(`${BASE}/${a.id}/reject`, { version: a.version, reason, message: message || null })
        : api.post(`${BASE}/${a.id}/withdrawn`, { version: a.version, note: reason }),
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
        reject ? `Antrag ${a.reference} ablehnen` : `Antrag ${a.reference} als zurückgezogen kennzeichnen`
      }
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Abbrechen
          </button>
          <button type="submit" form="decision-form" className="btn primary" disabled={act.isPending}>
            {reject ? "Ablehnen" : "Kennzeichnen"}
          </button>
        </>
      }
    >
      <ErrorAlert error={act.error} />
      <form id="decision-form" onSubmit={submit} noValidate>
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
            label="Mitteilung an die antragstellende Person"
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
