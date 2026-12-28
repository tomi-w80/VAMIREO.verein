import { useEffect, useState, type FormEvent } from "react";
import { ApiError } from "../api/client";
import { euro, publicGet, publicSend, type ChangeForm } from "../api/portal";
import { formatDate } from "../components/format";
import { Alert, Field, TextArea } from "../components/ui";
import { useHashToken } from "./useHashToken";

/**
 * Beitragsänderung (0.6.2, V-P-03). Ohne Link: Mitgliedsnummer und E-Mail-Adresse eingeben, ein Einmallink geht an
 * die hinterlegte Adresse (W-9). Mit Link (#t=…): neuen Beitrag oder zusätzlichen Betrag und Termin wählen (W-10).
 */
export function ChangePage() {
  const token = useHashToken();
  return token ? <ChangeFormPage key={token} token={token} /> : <RequestLink />;
}

function RequestLink() {
  const [formToken, setFormToken] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [number, setNumber] = useState("");
  const [email, setEmail] = useState("");
  const [website, setWebsite] = useState("");
  const [error, setError] = useState<ApiError | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    publicGet<{ form_token: string }>("/change/start").then(
      (r) => setFormToken(r.form_token),
      (e: Error) => setLoadError(e.message),
    );
  }, []);
  if (loadError) return <Alert kind="error">{loadError}</Alert>;
  if (!formToken)
    return (
      <p className="muted" role="status">
        Wird geladen …
      </p>
    );
  if (done)
    return (
      <>
        <h1>Beitrag ändern</h1>
        <Alert kind="ok">{done}</Alert>
      </>
    );
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    const fields: Record<string, string> = {};
    if (!number.trim()) fields.member_number = "Pflichtfeld";
    if (!email.trim()) fields.email = "Pflichtfeld";
    if (Object.keys(fields).length) {
      setError(new ApiError(400, "validation", "Bitte füllen Sie beide Felder aus.", fields));
      return;
    }
    setBusy(true);
    try {
      const r = await publicSend<{ message: string }>("/change/link", {
        member_number: number,
        email,
        form_token: formToken,
        website,
      });
      setDone(r.message);
    } catch (x) {
      setError(
        x instanceof ApiError ? x : new ApiError(0, "error", "Die Anfrage konnte nicht gesendet werden."),
      );
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <h1>Beitrag ändern</h1>
      <p>
        Als Mitglied können Sie hier einen anderen Beitrag oder einen anderen freiwilligen zusätzlichen Betrag
        beantragen. Geben Sie Ihre Mitgliedsnummer und die E-Mail-Adresse ein, die beim Verein hinterlegt ist.
        Wir senden Ihnen dorthin einen Link zum Antrag; er ist 30 Minuten gültig.
      </p>
      {error && <Alert kind="error">{error.message}</Alert>}
      <form className="portal-form" onSubmit={submit} noValidate>
        <Field
          label="Mitgliedsnummer *"
          value={number}
          onChange={(e) => setNumber(e.target.value)}
          maxLength={50}
          autoComplete="off"
          error={error?.fieldErrors.member_number}
        />
        <Field
          label="E-Mail-Adresse *"
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          maxLength={320}
          autoComplete="email"
          error={error?.fieldErrors.email}
        />
        {/* Verstecktes Feld gegen automatisierte Einsendungen; Menschen sehen und füllen es nicht. */}
        <div className="hp" aria-hidden="true">
          <label htmlFor="website">Webseite</label>
          <input
            id="website"
            tabIndex={-1}
            autoComplete="off"
            value={website}
            onChange={(e) => setWebsite(e.target.value)}
          />
        </div>
        <button className="btn primary" type="submit" disabled={busy}>
          {busy ? "Wird gesendet …" : "Link anfordern"}
        </button>
      </form>
    </>
  );
}

function ChangeFormPage({ token }: { token: string }) {
  const [form, setForm] = useState<ChangeForm | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [typeId, setTypeId] = useState("");
  const [additional, setAdditional] = useState("0");
  const [from, setFrom] = useState("");
  const [remark, setRemark] = useState("");
  const [error, setError] = useState<ApiError | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    publicSend<ChangeForm>("/change/form", { token }).then(
      (f) => {
        setForm(f);
        setTypeId(f.current_type_id ?? "");
        setAdditional(String(Math.round(Number(f.current.additional_amount))));
        setFrom(f.earliest);
      },
      (e: Error) => setLoadError(e.message),
    );
  }, [token]);
  if (done)
    return (
      <>
        <h1>Beitrag ändern</h1>
        <Alert kind="ok">{done}</Alert>
        <p>
          <a href="?seite=start">Zur Startseite</a>
        </p>
      </>
    );
  if (loadError)
    return (
      <>
        <h1>Beitrag ändern</h1>
        <Alert kind="error">{loadError}</Alert>
        <p>
          <a href="?seite=aenderung">Neuen Link anfordern</a>
        </p>
      </>
    );
  if (!form)
    return (
      <p className="muted" role="status">
        Wird geladen …
      </p>
    );
  if (form.open_reference)
    return (
      <>
        <h1>Beitrag ändern</h1>
        <Alert>
          Zu Ihrer Mitgliedschaft liegt bereits ein offener Antrag vor (Referenz {form.open_reference}). Bitte
          warten Sie, bis wir ihn bearbeitet haben.
        </Alert>
      </>
    );
  const cur = form.current;
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const r = await publicSend<{ message: string }>("/change", {
        token,
        contribution_type_id: typeId || null,
        additional_amount: Number(additional || "0"),
        desired_from: from || null,
        remark,
      });
      setDone(r.message);
      history.replaceState(null, "", window.location.pathname + window.location.search);
      window.scrollTo(0, 0);
    } catch (x) {
      setError(
        x instanceof ApiError ? x : new ApiError(0, "error", "Der Antrag konnte nicht gesendet werden."),
      );
      window.scrollTo(0, 0);
    } finally {
      setBusy(false);
    }
  };
  const err = (k: string) => error?.fieldErrors[k];
  return (
    <>
      <h1>Beitrag ändern</h1>
      <p>
        Mitglied: <strong>{form.member_name}</strong>
        {form.member_number && <> (Mitgliedsnummer {form.member_number})</>}
      </p>
      <p>
        Bisheriger Beitrag:{" "}
        {cur.name ? (
          <>
            <strong>{cur.name}</strong>
            {cur.amount && (
              <>
                {" "}
                – {euro(cur.amount)} {cur.interval_label}
              </>
            )}
            {Number(cur.additional_amount) > 0 && <> zuzüglich {euro(cur.additional_amount)}</>}
          </>
        ) : (
          "kein Beitrag hinterlegt"
        )}
      </p>
      {error && <Alert kind="error">{error.message}</Alert>}
      <form className="portal-form" onSubmit={submit} noValidate>
        <fieldset>
          <legend>Neuer Beitrag</legend>
          {err("contribution_type_id") && <span className="error">{err("contribution_type_id")}</span>}
          {form.offers.map((o) => (
            <label className="check portal-offer" key={o.id}>
              <input
                type="radio"
                name="contribution_type_id"
                checked={typeId === o.id}
                onChange={() => setTypeId(o.id)}
              />{" "}
              <span>
                <strong>{o.name}</strong>: {euro(o.amount)} {o.interval_label}
                {o.id === form.current_type_id && <span className="muted small"> (bisher)</span>}
                {o.description && <span className="muted small pre-line"> – {o.description}</span>}
              </span>
            </label>
          ))}
          <Field
            label="Freiwilliger zusätzlicher Betrag (Euro je Beitragszeitraum)"
            type="number"
            min={0}
            step={1}
            inputMode="numeric"
            hint="In ganzen Euro, zusätzlich zum Beitrag; 0 für keinen."
            error={err("additional_amount")}
            value={additional}
            onChange={(e) => setAdditional(e.target.value)}
          />
        </fieldset>
        <Field
          label="Gewünscht ab *"
          type="date"
          min={form.earliest}
          max={form.latest}
          hint={`Frühestens ab ${formatDate(form.earliest)} (Beginn des nächsten Abrechnungszeitraums). Bereits ausgestellte Rechnungen bleiben unverändert.`}
          error={err("desired_from")}
          value={from}
          onChange={(e) => setFrom(e.target.value)}
        />
        <TextArea
          label="Bemerkung"
          value={remark}
          onChange={setRemark}
          rows={4}
          maxLength={2000}
          hint="Optional, z. B. der Grund für einen ermäßigten Beitrag. Einen Nachweis fordern wir bei Bedarf an."
          error={err("remark")}
        />
        <button className="btn primary" type="submit" disabled={busy}>
          {busy ? "Wird gesendet …" : "Antrag absenden"}
        </button>
      </form>
    </>
  );
}
