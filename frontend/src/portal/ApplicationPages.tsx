import { useEffect, useRef, useState, type FormEvent } from "react";
import { ApiError } from "../api/client";
import { ageOn, euro, publicGet, publicSend, tokenFromHash, type ApplicationForm } from "../api/portal";
import { formatDate } from "../components/format";
import { Alert, Field, SelectField, TextArea } from "../components/ui";

type Values = Record<string, string>;

const EMPTY: Values = {
  kind: "person",
  salutation: "",
  title: "",
  first_name: "",
  last_name: "",
  contact_person: "",
  birth_date: "",
  street: "",
  postal_code: "",
  city: "",
  district: "",
  email: "",
  phone: "",
  remark: "",
  guardian_name: "",
  guardian_email: "",
  contribution_type_id: "",
  additional_amount: "0",
  payment_method: "transfer",
  iban: "",
  account_holder: "",
  desired_entry: "",
  website: "",
};

function today(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/** Aufnahmeantrag (0.6.1, V-P-02, W-2 bis W-8). Erst nach Bestätigung per E-Mail geht der Antrag ein. */
export function ApplicationPage() {
  const [form, setForm] = useState<ApplicationForm | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [v, setV] = useState<Values>(EMPTY);
  const [accepted, setAccepted] = useState<Record<string, boolean>>({});
  const [proof, setProof] = useState<File | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [sending, setSending] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const top = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    publicGet<ApplicationForm>("/application/form").then(
      (f) => {
        setForm(f);
        setV((old) => ({
          ...old,
          desired_entry: old.desired_entry || f.entry.default,
          contribution_type_id:
            old.contribution_type_id || (f.offers.length === 1 ? (f.offers[0]?.id ?? "") : ""),
        }));
      },
      (e: Error) => setLoadError(e.message),
    );
  }, []);

  if (loadError) return <Alert kind="error">{loadError}</Alert>;
  if (!form)
    return (
      <p className="muted" role="status">
        Wird geladen …
      </p>
    );
  if (done)
    return (
      <>
        <h1 tabIndex={-1} ref={top}>
          Fast geschafft
        </h1>
        <Alert kind="ok">{done}</Alert>
        <p>
          <a href="?seite=start">Zur Startseite</a>
        </p>
      </>
    );
  if (form.offers.length === 0)
    return (
      <>
        <h1>Aufnahmeantrag</h1>
        <Alert>
          Derzeit können keine Anträge gestellt werden. Bitte wenden Sie sich direkt an den Verein.
        </Alert>
      </>
    );

  const set = (k: string) => (val: string) => setV((old) => ({ ...old, [k]: val }));
  const input = (k: string) => ({
    value: v[k] ?? "",
    onChange: (e: { target: { value: string } }) => set(k)(e.target.value),
  });
  const err = (k: string) => error?.fieldErrors[k];
  const person = v.kind === "person";
  const age = person && v.birth_date ? ageOn(v.birth_date, today()) : null;
  const minor = age !== null && age >= 0 && age < form.adult_age;
  const offer = form.offers.find((o) => o.id === v.contribution_type_id);
  const debit = v.payment_method === "direct_debit";

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSending(true);
    const body = {
      ...v,
      additional_amount: Number(v.additional_amount || "0"),
      birth_date: person ? v.birth_date || null : null,
      desired_entry: v.desired_entry || null,
      contribution_type_id: v.contribution_type_id || null,
      accepted_documents: form.documents.filter((d) => accepted[d.kind]).map((d) => d.id),
      form_token: form.form_token,
      guardian_name: minor ? v.guardian_name : "",
      guardian_email: minor ? v.guardian_email : "",
      iban: debit ? v.iban : "",
      account_holder: debit ? v.account_holder : "",
    };
    const data = new FormData();
    data.append("data", JSON.stringify(body));
    if (proof && offer?.proof) data.append("proof", proof);
    try {
      const r = await publicSend<{ message: string }>("/application", data);
      setDone(r.message);
      window.scrollTo(0, 0);
    } catch (x) {
      setError(
        x instanceof ApiError ? x : new ApiError(0, "error", "Der Antrag konnte nicht gesendet werden."),
      );
      window.scrollTo(0, 0);
    } finally {
      setSending(false);
    }
  };

  return (
    <>
      <h1>Aufnahmeantrag</h1>
      <p>
        Mit diesem Formular beantragen Sie die Mitgliedschaft. Pflichtfelder sind mit * gekennzeichnet. Nach
        dem Absenden erhalten Sie eine E-Mail mit einem Bestätigungslink; erst danach bearbeiten wir den
        Antrag.
      </p>
      {error && (
        <Alert kind="error">
          {error.message}
          {Object.keys(error.fieldErrors).length > 0 && " Die betroffenen Felder sind unten markiert."}
        </Alert>
      )}
      <form className="portal-form" onSubmit={submit} noValidate>
        <fieldset>
          <legend>Antrag für</legend>
          <label className="check">
            <input type="radio" name="kind" checked={person} onChange={() => set("kind")("person")} /> eine
            Person
          </label>
          <label className="check">
            <input type="radio" name="kind" checked={!person} onChange={() => set("kind")("organization")} />{" "}
            eine Organisation (Firma, Verein, Einrichtung)
          </label>
        </fieldset>

        <fieldset>
          <legend>{person ? "Angaben zur Person" : "Angaben zur Organisation"}</legend>
          {person ? (
            <>
              <SelectField
                label="Anrede *"
                value={v.salutation ?? ""}
                onChange={set("salutation")}
                error={err("salutation")}
                options={[
                  { value: "", label: "Bitte wählen" },
                  { value: "Frau", label: "Frau" },
                  { value: "Herr", label: "Herr" },
                  { value: "Divers", label: "Divers" },
                  { value: "Keine Angabe", label: "Keine Angabe" },
                ]}
              />
              <Field label="Titel" autoComplete="honorific-prefix" maxLength={100} {...input("title")} />
              <Field
                label="Vorname *"
                autoComplete="given-name"
                maxLength={200}
                error={err("first_name")}
                {...input("first_name")}
              />
              <Field
                label="Nachname *"
                autoComplete="family-name"
                maxLength={300}
                error={err("last_name")}
                {...input("last_name")}
              />
              <Field
                label="Geburtsdatum *"
                type="date"
                autoComplete="bday"
                max={today()}
                error={err("birth_date")}
                {...input("birth_date")}
              />
            </>
          ) : (
            <>
              <Field
                label="Name der Organisation *"
                autoComplete="organization"
                maxLength={300}
                error={err("last_name")}
                {...input("last_name")}
              />
              <Field
                label="Ansprechperson *"
                autoComplete="name"
                maxLength={300}
                error={err("contact_person")}
                {...input("contact_person")}
              />
            </>
          )}
          <Field
            label="Straße und Hausnummer *"
            autoComplete="street-address"
            maxLength={300}
            error={err("street")}
            {...input("street")}
          />
          <div className="portal-row">
            <Field
              label="PLZ *"
              autoComplete="postal-code"
              inputMode="numeric"
              maxLength={20}
              error={err("postal_code")}
              {...input("postal_code")}
            />
            <Field
              label="Ort *"
              autoComplete="address-level2"
              maxLength={200}
              error={err("city")}
              {...input("city")}
            />
          </div>
          <Field label="Ortsteil" maxLength={200} {...input("district")} />
          <Field
            label="E-Mail-Adresse *"
            type="email"
            autoComplete="email"
            maxLength={320}
            error={err("email")}
            {...input("email")}
          />
          <Field label="Telefon" type="tel" autoComplete="tel" maxLength={100} {...input("phone")} />
        </fieldset>

        {minor && (
          <fieldset>
            <legend>Gesetzliche Vertretung</legend>
            <p className="hint">
              Für Personen unter {form.adult_age} Jahren stellt die gesetzliche Vertretung den Antrag. Die
              E-Mail mit dem Bestätigungslink geht an diese Adresse; mit der Bestätigung stimmt sie dem Antrag
              zu.
            </p>
            <Field
              label="Name der gesetzlichen Vertretung *"
              maxLength={300}
              error={err("guardian_name")}
              {...input("guardian_name")}
            />
            <Field
              label="E-Mail-Adresse der gesetzlichen Vertretung *"
              type="email"
              maxLength={320}
              error={err("guardian_email")}
              {...input("guardian_email")}
            />
          </fieldset>
        )}

        <fieldset>
          <legend>Beitrag</legend>
          {err("contribution_type_id") && <span className="error">{err("contribution_type_id")}</span>}
          {form.offers.map((o) => (
            <label className="check portal-offer" key={o.id}>
              <input
                type="radio"
                name="contribution_type_id"
                checked={v.contribution_type_id === o.id}
                onChange={() => set("contribution_type_id")(o.id)}
              />{" "}
              <span>
                <strong>{o.name}</strong>: {euro(o.amount)} {o.interval_label}
                {o.description && <span className="muted small pre-line"> – {o.description}</span>}
                {o.proof && <span className="muted small"> (Nachweis erforderlich)</span>}
              </span>
            </label>
          ))}
          {offer?.proof && (
            <div className="field">
              <label htmlFor="proof">Nachweis für die Ermäßigung</label>
              <input
                id="proof"
                type="file"
                accept="application/pdf,image/jpeg,image/png"
                aria-invalid={err("proof") ? true : undefined}
                onChange={(e) => setProof(e.target.files?.[0] ?? null)}
              />
              <span className="hint">
                PDF, JPEG oder PNG, höchstens {form.max_proof_mb} MB. Sie können den Nachweis auch später
                nachreichen; dann fragen wir nach.
              </span>
              {err("proof") && <span className="error">{err("proof")}</span>}
            </div>
          )}
          <Field
            label="Freiwilliger zusätzlicher Betrag (Euro je Beitragszeitraum)"
            type="number"
            min={0}
            step={1}
            inputMode="numeric"
            hint="Optional, in ganzen Euro, zusätzlich zum Beitrag."
            error={err("additional_amount")}
            {...input("additional_amount")}
          />
        </fieldset>

        <fieldset>
          <legend>Zahlung</legend>
          <label className="check">
            <input
              type="radio"
              name="payment_method"
              checked={!debit}
              onChange={() => set("payment_method")("transfer")}
            />{" "}
            Überweisung nach Rechnung
          </label>
          <label className="check">
            <input
              type="radio"
              name="payment_method"
              checked={debit}
              onChange={() => set("payment_method")("direct_debit")}
            />{" "}
            Lastschrift
          </label>
          {debit && (
            <>
              <p className="hint">
                Das SEPA-Lastschriftmandat senden wir Ihnen nach der Aufnahme zur Unterschrift zu. Bis es
                unterschrieben vorliegt, ziehen wir nichts ein.
              </p>
              <Field
                label="IBAN *"
                autoComplete="off"
                maxLength={50}
                error={err("iban")}
                {...input("iban")}
              />
              <Field label="Kontoinhaber (falls abweichend)" maxLength={200} {...input("account_holder")} />
            </>
          )}
        </fieldset>

        <fieldset>
          <legend>Beginn und Bemerkung</legend>
          <Field
            label="Gewünschter Eintritt *"
            type="date"
            min={form.entry.earliest}
            max={form.entry.latest}
            hint={`Zwischen ${formatDate(form.entry.earliest)} und ${formatDate(form.entry.latest)}. Über den Eintritt entscheidet der Verein.`}
            error={err("desired_entry")}
            {...input("desired_entry")}
          />
          <TextArea label="Bemerkung" value={v.remark ?? ""} onChange={set("remark")} maxLength={2000} />
        </fieldset>

        <fieldset>
          <legend>Kenntnisnahme *</legend>
          {form.documents.map((d) => (
            <label className="check" key={d.kind}>
              <input
                type="checkbox"
                checked={!!accepted[d.kind]}
                onChange={(e) => setAccepted((a) => ({ ...a, [d.kind]: e.target.checked }))}
              />
              <span>
                Ich habe die{" "}
                <a href={d.url} target="_blank" rel="noopener">
                  {d.label} (PDF, {d.version_label})
                </a>{" "}
                zur Kenntnis genommen.
              </span>
            </label>
          ))}
          {err("accepted_documents") && <span className="error">{err("accepted_documents")}</span>}
        </fieldset>

        {/* Verstecktes Feld gegen automatisierte Einsendungen; Menschen sehen und füllen es nicht. */}
        <div className="hp" aria-hidden="true">
          <label htmlFor="website">Webseite</label>
          <input id="website" tabIndex={-1} autoComplete="off" {...input("website")} />
        </div>

        <button className="btn primary" type="submit" disabled={sending}>
          {sending ? "Wird gesendet …" : "Antrag absenden"}
        </button>
      </form>
    </>
  );
}

/** Bestätigungslink aus der E-Mail (Double-Opt-in). Bestätigt erst per Klick, nie beim bloßen Aufruf. */
export function ConfirmPage() {
  const token = tokenFromHash(window.location.hash);
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const confirm = async () => {
    if (!token) return;
    setBusy(true);
    try {
      const r = await publicSend<{ message: string }>("/application/confirm", { token });
      setResult({ ok: true, text: r.message });
      history.replaceState(null, "", window.location.pathname + window.location.search);
    } catch (x) {
      setResult({ ok: false, text: x instanceof Error ? x.message : "Die Bestätigung ist fehlgeschlagen." });
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <h1>Antrag bestätigen</h1>
      {!token && (
        <Alert kind="error">Der Link ist unvollständig. Bitte öffnen Sie ihn direkt aus der E-Mail.</Alert>
      )}
      {result && <Alert kind={result.ok ? "ok" : "error"}>{result.text}</Alert>}
      {token && !result?.ok && (
        <>
          <p>Bitte bestätigen Sie, dass Sie den Aufnahmeantrag gestellt haben bzw. ihm zustimmen.</p>
          <button className="btn primary" type="button" onClick={confirm} disabled={busy}>
            Antrag bestätigen
          </button>
        </>
      )}
    </>
  );
}

/** Antwort auf eine Rückfrage des Vereins oder Rückzug des Antrags (Link aus der E-Mail, einmal nutzbar). */
export function QuestionPage() {
  const token = tokenFromHash(window.location.hash);
  const [q, setQ] = useState<{ reference: string; question: string } | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [error, setError] = useState<ApiError | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!token) return;
    publicSend<{ reference: string; question: string }>("/application/question", { token }).then(
      setQ,
      (e: Error) => setLoadError(e.message),
    );
  }, [token]);
  const send = async (withdraw: boolean) => {
    if (!token) return;
    setBusy(true);
    setError(null);
    try {
      const r = await publicSend<{ message: string }>("/application/answer", { token, text, withdraw });
      setDone(r.message);
      history.replaceState(null, "", window.location.pathname + window.location.search);
    } catch (x) {
      setError(
        x instanceof ApiError ? x : new ApiError(0, "error", "Die Antwort konnte nicht gesendet werden."),
      );
    } finally {
      setBusy(false);
    }
  };
  if (!token)
    return (
      <Alert kind="error">Der Link ist unvollständig. Bitte öffnen Sie ihn direkt aus der E-Mail.</Alert>
    );
  if (done)
    return (
      <>
        <h1>Rückfrage zum Antrag</h1>
        <Alert kind="ok">{done}</Alert>
      </>
    );
  if (loadError)
    return (
      <>
        <h1>Rückfrage zum Antrag</h1>
        <Alert kind="error">{loadError}</Alert>
      </>
    );
  if (!q)
    return (
      <p className="muted" role="status">
        Wird geladen …
      </p>
    );
  return (
    <>
      <h1>Rückfrage zum Antrag {q.reference}</h1>
      <blockquote className="portal-question pre-line">{q.question}</blockquote>
      {error && <Alert kind="error">{error.message}</Alert>}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void send(false);
        }}
        noValidate
      >
        <TextArea
          label="Ihre Antwort"
          value={text}
          onChange={setText}
          rows={6}
          maxLength={4000}
          error={error?.fieldErrors.text}
        />
        <div className="portal-actions">
          <button className="btn primary" type="submit" disabled={busy}>
            Antwort senden
          </button>
          <button
            className="btn"
            type="button"
            disabled={busy}
            onClick={() => {
              if (window.confirm("Möchten Sie den Antrag wirklich zurückziehen?")) void send(true);
            }}
          >
            Antrag zurückziehen
          </button>
        </div>
      </form>
    </>
  );
}
