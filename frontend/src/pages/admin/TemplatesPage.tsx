import { useAuth } from "../../auth/AuthContext";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../../api/client";
import { useAction } from "../../api/hooks";
import { formatDateTime } from "../../components/format";
import { Alert, ErrorAlert, Field, Loading, fieldError, ReadOnlyScope } from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

interface Template {
  id: string;
  key: string;
  name: string;
  audience: string;
  subject: string;
  body_text: string;
  required_placeholders: string[];
  updated_at: string;
  version: number;
}

export function TemplatesPage() {
  const { can } = useAuth();
  const q = useQuery({
    queryKey: ["email-templates"],
    queryFn: () =>
      api.get<{ templates: Template[]; placeholders: Record<string, string> }>("/admin/email-templates"),
  });
  if (q.isLoading) return <Loading />;
  if (!q.data) return <ErrorAlert error={q.error} />;
  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>E-Mail-Vorlagen</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Platzhalter werden beim Versand ersetzt. Nur die unten aufgeführten Platzhalter sind zulässig.
          </p>
        </div>
      </div>
      <section className="card" aria-labelledby="platzhalter">
        <h2 id="platzhalter">Platzhalter</h2>
        <dl className="facts">
          {Object.entries(q.data.placeholders).map(([k, v]) => (
            <div key={k} style={{ display: "contents" }}>
              <dt>
                <code>{`{{${k}}}`}</code>
              </dt>
              <dd>{v}</dd>
            </div>
          ))}
        </dl>
      </section>
      <ReadOnlyScope editable={can("config.templates.manage")}>
        {q.data.templates.map((t) => (
          <TemplateForm key={`${t.id}-${t.version}`} t={t} />
        ))}
      </ReadOnlyScope>
    </>
  );
}

function TemplateForm({ t }: { t: Template }) {
  const [subject, setSubject] = useState(t.subject);
  const [body, setBody] = useState(t.body_text);
  const [saved, setSaved] = useState(false);
  const save = useAction((b: object) => api.put(`/admin/email-templates/${t.id}`, b), [["email-templates"]]);
  const preview = useAction(
    () =>
      api.post<{ subject: string; body: string }>(`/admin/email-templates/${t.id}/preview`, {
        subject,
        body_text: body,
      }),
    [],
  );
  return (
    <form
      className="card"
      onSubmit={async (e) => {
        e.preventDefault();
        if (
          await save.mutateAsync({ version: t.version, subject, body_text: body }).then(
            () => true,
            () => false,
          )
        )
          setSaved(true);
      }}
    >
      <h2>{t.name}</h2>
      <p className="muted">
        Empfänger: {t.audience === "extern" ? "Mitglied bzw. externe Person" : "intern"} · zuletzt geändert{" "}
        {formatDateTime(t.updated_at)}
        {t.required_placeholders.length > 0 && (
          <> · Pflichtplatzhalter: {t.required_placeholders.map((p) => `{{${p}}}`).join(", ")}</>
        )}
      </p>
      {saved && <Alert kind="ok">Gespeichert.</Alert>}
      <ErrorAlert error={save.error} />
      <Field
        label="Betreff"
        value={subject}
        onChange={(e) => {
          setSubject(e.target.value);
          setSaved(false);
        }}
        error={fieldError(save.error, "subject")}
      />
      <div className="field">
        <label htmlFor={`tpl-${t.id}`}>Text</label>
        <textarea
          id={`tpl-${t.id}`}
          rows={10}
          value={body}
          onChange={(e) => {
            setBody(e.target.value);
            setSaved(false);
          }}
        />
        {fieldError(save.error, "body_text") && (
          <span className="error">{fieldError(save.error, "body_text")}</span>
        )}
      </div>
      <div className="row">
        <button className="btn primary" type="submit" disabled={save.isPending}>
          Speichern
        </button>
        <button type="button" className="btn" onClick={() => preview.mutate()} disabled={preview.isPending}>
          Vorschau mit Beispieldaten
        </button>
      </div>
      <ErrorAlert error={preview.error} />
      {preview.data && !preview.error && (
        <div className="subform" aria-live="polite">
          <p className="muted">Vorschau mit fiktiven Beispieldaten (nicht gespeichert):</p>
          <p>
            <strong>{preview.data.subject}</strong>
          </p>
          <div className="pre-line">{preview.data.body}</div>
        </div>
      )}
    </form>
  );
}
