import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  CHANNEL_LABELS,
  KIND_LABELS,
  PREFERENCE_LABELS,
  type Communication as Comm,
  type Preference,
} from "../../api/circulars";
import { api } from "../../api/client";
import { useAction } from "../../api/hooks";
import { useAuth } from "../../auth/AuthContext";
import { formatDate, formatDateTime } from "../../components/format";
import { Alert, ErrorAlert, Field, fieldError, Loading, SelectField } from "../../components/ui";

interface Form {
  circular_preference: Preference;
  newsletter_consent_on: string;
  newsletter_consent_source: string;
  newsletter_withdrawn_on: string;
}

const toForm = (c: Comm): Form => ({
  circular_preference: c.circular_preference,
  newsletter_consent_on: c.newsletter_consent_on ?? "",
  newsletter_consent_source: c.newsletter_consent_source ?? "",
  newsletter_withdrawn_on: c.newsletter_withdrawn_on ?? "",
});

/** Reiter „Kommunikation“ (0.7.4, G-1, G-2): Weg für Rundschreiben, Einwilligung in Newsletter, erhaltene
 * Rundschreiben. Ändern mit members.write. */
export function Communication({ contactId, readOnly }: { contactId: string; readOnly: boolean }) {
  const q = useQuery({
    queryKey: ["member", contactId, "communication"],
    queryFn: () => api.get<Comm>(`/members/${contactId}/communication`),
  });
  const [saved, setSaved] = useState(false);
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <ErrorAlert error={q.error} />;
  return (
    <>
      <CommunicationForm
        key={q.data.version}
        contactId={contactId}
        data={q.data}
        readOnly={readOnly}
        saved={saved}
        onSaved={setSaved}
      />
      <section className="card" aria-labelledby="comm-circ">
        <h2 id="comm-circ">Erhaltene Rundschreiben</h2>
        {q.data.circulars.length === 0 ? (
          <p className="muted">Keine (oder keine Berechtigung für Rundschreiben).</p>
        ) : (
          <table className="table compact" aria-labelledby="comm-circ">
            <thead>
              <tr>
                <th>Versendet</th>
                <th>Nummer</th>
                <th>Betreff</th>
                <th>Art</th>
                <th>Weg</th>
              </tr>
            </thead>
            <tbody>
              {q.data.circulars.map((c) => (
                <tr key={c.circular_id}>
                  <td>{formatDateTime(c.sent_at)}</td>
                  <td>
                    <Link to={`/mitglieder/rundschreiben/${c.circular_id}`}>{c.number}</Link>
                  </td>
                  <td>{c.subject}</td>
                  <td>{KIND_LABELS[c.kind]}</td>
                  <td>{c.channel === "skipped" ? c.state : CHANNEL_LABELS[c.channel]}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </>
  );
}

function CommunicationForm({
  contactId,
  data,
  readOnly,
  saved,
  onSaved,
}: {
  contactId: string;
  data: Comm;
  readOnly: boolean;
  saved: boolean;
  onSaved: (v: boolean) => void;
}) {
  const { can } = useAuth();
  const [form, setForm] = useState<Form>(() => toForm(data));
  const save = useAction(
    (f: Form) =>
      api.put<Comm>(`/members/${contactId}/communication`, {
        version: data.version,
        circular_preference: f.circular_preference,
        newsletter_consent_on: f.newsletter_consent_on || null,
        newsletter_consent_source: f.newsletter_consent_source || null,
        newsletter_withdrawn_on: f.newsletter_withdrawn_on || null,
      }),
    [
      ["member", contactId, "communication"],
      ["member", contactId],
      ["member-history", contactId],
    ],
  );
  const disabled = readOnly || !can("members.write");
  function submit(e: FormEvent) {
    e.preventDefault();
    onSaved(false);
    save.mutate(form, { onSuccess: () => onSaved(true) });
  }
  const set = (k: keyof Form, v: string) => {
    onSaved(false);
    setForm((f) => ({ ...f, [k]: v }));
  };
  return (
    <form className="card" onSubmit={submit} aria-labelledby="comm-head" noValidate>
      <h2 id="comm-head">Rundschreiben und Newsletter</h2>
      {saved && <Alert kind="ok">Gespeichert.</Alert>}
      <ErrorAlert error={save.error} />
      <SelectField
        label="Rundschreiben"
        value={form.circular_preference}
        disabled={disabled}
        onChange={(v) => set("circular_preference", v)}
        options={(Object.keys(PREFERENCE_LABELS) as Preference[]).map((k) => ({
          value: k,
          label: PREFERENCE_LABELS[k],
        }))}
        hint="„E-Mail, sonst Brief“: per E-Mail an eine gültige Adresse, sonst per Brief an die Anschrift. Ein Widerspruch gilt für Vereinsmitteilungen und Newsletter."
      />
      <h3>Einwilligung in Newsletter und Werbung</h3>
      <p className="muted small">
        Newsletter gehen nur an Kontakte mit eingetragener Einwilligung, auch an Mitglieder. Bitte festhalten,
        wann und wie sie erteilt wurde (z. B. „Anmeldebogen“, „E-Mail vom …“).{" "}
        {data.newsletter_consent_valid ? (
          <strong>Einwilligung gültig.</strong>
        ) : data.newsletter_withdrawn_on ? (
          <strong>Widerrufen am {formatDate(data.newsletter_withdrawn_on)}.</strong>
        ) : (
          <strong>Keine Einwilligung.</strong>
        )}
      </p>
      <div className="grid grid-2">
        <Field
          label="Erteilt am"
          type="date"
          disabled={disabled}
          value={form.newsletter_consent_on}
          onChange={(e) => set("newsletter_consent_on", e.target.value)}
          error={fieldError(save.error, "newsletter_consent_on")}
        />
        <Field
          label="Herkunft der Einwilligung"
          maxLength={300}
          disabled={disabled}
          value={form.newsletter_consent_source}
          onChange={(e) => set("newsletter_consent_source", e.target.value)}
          error={fieldError(save.error, "newsletter_consent_source")}
        />
        <Field
          label="Widerrufen am"
          type="date"
          disabled={disabled}
          value={form.newsletter_withdrawn_on}
          onChange={(e) => set("newsletter_withdrawn_on", e.target.value)}
          error={fieldError(save.error, "newsletter_withdrawn_on")}
        />
      </div>
      {!disabled && (
        <button className="btn primary" type="submit" disabled={save.isPending}>
          Speichern
        </button>
      )}
    </form>
  );
}
