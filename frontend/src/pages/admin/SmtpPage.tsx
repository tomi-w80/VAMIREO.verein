import { useAuth } from "../../auth/AuthContext";
import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../../api/client";
import { useAction } from "../../api/hooks";
import {
  Alert,
  ErrorAlert,
  Field,
  Loading,
  SelectField,
  fieldError,
  ReadOnlyScope,
} from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

interface Smtp {
  enabled: boolean;
  host: string;
  port: number;
  security: "starttls" | "tls" | "none_internal_relay";
  username: string | null;
  password_set: boolean;
  from_address: string;
  from_name: string;
  reply_to: string | null;
  ca_certificates_pem: string;
  timeout_seconds: number;
  max_attempts: number;
  version: number;
}

export function SmtpPage() {
  const { can } = useAuth();
  const q = useQuery({ queryKey: ["smtp"], queryFn: () => api.get<Smtp>("/admin/smtp") });
  // Außerhalb des Formulars: das Formular wird nach dem Speichern mit der neuen Version neu aufgebaut.
  const [saved, setSaved] = useState(false);
  if (q.isLoading) return <Loading />;
  if (!q.data) return <ErrorAlert error={q.error} />;
  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>E-Mail-Versand</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Ausgehende E-Mails werden in einer Warteschlange gespeichert und mit Wiederholungen an den
            Mailserver übergeben.
          </p>
        </div>
      </div>
      <ReadOnlyScope editable={can("system.smtp.manage")}>
        <SmtpForm key={q.data.version} s={q.data} saved={saved} setSaved={setSaved} />
        <TestCard />
      </ReadOnlyScope>
    </>
  );
}

function SmtpForm({ s, saved, setSaved }: { s: Smtp; saved: boolean; setSaved: (v: boolean) => void }) {
  const [f, setF] = useState({ ...s, username: s.username ?? "", reply_to: s.reply_to ?? "" });
  const [password, setPassword] = useState("");
  const [removePassword, setRemovePassword] = useState(false);
  const [confirmUnencrypted, setConfirmUnencrypted] = useState(s.security === "none_internal_relay");
  const save = useAction((body: object) => api.put<Smtp>("/admin/smtp", body), [["smtp"]]);
  const err = (k: string) => fieldError(save.error, k);
  const upd = (patch: Partial<typeof f>) => {
    setF({ ...f, ...patch });
    setSaved(false);
  };
  async function submit(e: FormEvent) {
    e.preventDefault();
    const { password_set: _p, ...rest } = f;
    void _p;
    const body = {
      ...rest,
      reply_to: f.reply_to.trim() || null,
      username: f.username.trim() || null,
      password: removePassword ? "" : password ? password : null,
      confirm_unencrypted: confirmUnencrypted,
    };
    if (
      await save.mutateAsync(body).then(
        () => true,
        () => false,
      )
    )
      setSaved(true);
  }
  const relay = f.security === "none_internal_relay";
  return (
    <form className="card" onSubmit={submit}>
      {saved && <Alert kind="ok">Gespeichert.</Alert>}
      {!s.enabled && (
        <Alert kind="warn">
          Der Versand ist ausgeschaltet. E-Mails werden gespeichert und erst nach dem Einschalten zugestellt.
        </Alert>
      )}
      <ErrorAlert error={save.error} />
      <label className="check">
        <input type="checkbox" checked={f.enabled} onChange={(e) => upd({ enabled: e.target.checked })} />
        <span>E-Mail-Versand eingeschaltet</span>
      </label>
      <fieldset>
        <legend>Mailserver</legend>
        <div className="grid grid-2">
          <Field
            label="Server"
            value={f.host}
            onChange={(e) => upd({ host: e.target.value })}
            error={err("host")}
          />
          <Field
            label="Port"
            type="number"
            value={f.port}
            onChange={(e) => upd({ port: Number(e.target.value) })}
            error={err("port")}
          />
          <SelectField
            label="Verbindungssicherheit"
            value={f.security}
            onChange={(v) => upd({ security: v as Smtp["security"] })}
            error={err("security")}
            options={[
              { value: "starttls", label: "STARTTLS (empfohlen, Port 587)" },
              { value: "tls", label: "TLS ab Verbindungsbeginn (Port 465)" },
              { value: "none_internal_relay", label: "Unverschlüsselt – nur internes Relay ohne Anmeldung" },
            ]}
          />
          <Field
            label="Zeitlimit (Sekunden)"
            type="number"
            value={f.timeout_seconds}
            onChange={(e) => upd({ timeout_seconds: Number(e.target.value) })}
            error={err("timeout_seconds")}
          />
        </div>
        {relay && (
          <label className="check">
            <input
              type="checkbox"
              checked={confirmUnencrypted}
              onChange={(e) => setConfirmUnencrypted(e.target.checked)}
            />
            <span>
              Ich bestätige, dass der Mailserver ausschließlich im internen Netz erreichbar ist und
              unverschlüsselte Übertragung zulässig ist.
            </span>
          </label>
        )}
        <div className="field">
          <label htmlFor="smtp-ca">Eigene Zertifizierungsstelle (PEM, optional)</label>
          <textarea
            id="smtp-ca"
            rows={4}
            className="mono"
            value={f.ca_certificates_pem}
            onChange={(e) => upd({ ca_certificates_pem: e.target.value })}
            aria-describedby="smtp-ca-hint"
          />
          <span id="smtp-ca-hint" className="hint">
            Nur nötig, wenn das Serverzertifikat von einer internen Zertifizierungsstelle stammt. Zertifikat
            und Hostname werden immer geprüft.
          </span>
          {err("ca_certificates_pem") && <span className="error">{err("ca_certificates_pem")}</span>}
        </div>
      </fieldset>
      {!relay && (
        <fieldset>
          <legend>Anmeldung</legend>
          <div className="grid grid-2">
            <Field
              label="Benutzername"
              value={f.username}
              onChange={(e) => upd({ username: e.target.value })}
              error={err("username")}
              autoComplete="off"
            />
            <Field
              label="Passwort"
              type="password"
              value={password}
              onChange={(e) => {
                setPassword(e.target.value);
                setRemovePassword(false);
              }}
              error={err("password")}
              autoComplete="new-password"
              hint={
                s.password_set
                  ? "Ein Passwort ist gespeichert. Leer lassen, um es beizubehalten."
                  : "Kein Passwort gespeichert."
              }
            />
          </div>
          {s.password_set && (
            <label className="check">
              <input
                type="checkbox"
                checked={removePassword}
                onChange={(e) => setRemovePassword(e.target.checked)}
              />
              <span>Gespeichertes Passwort löschen</span>
            </label>
          )}
        </fieldset>
      )}
      <fieldset>
        <legend>Absender</legend>
        <div className="grid grid-2">
          <Field
            label="Absenderadresse"
            type="email"
            value={f.from_address}
            onChange={(e) => upd({ from_address: e.target.value })}
            error={err("from_address")}
          />
          <Field
            label="Absendername"
            value={f.from_name}
            onChange={(e) => upd({ from_name: e.target.value })}
            error={err("from_name")}
          />
          <Field
            label="Antwortadresse (Reply-To)"
            type="email"
            value={f.reply_to}
            onChange={(e) => upd({ reply_to: e.target.value })}
            error={err("reply_to")}
            hint="optional"
          />
          <Field
            label="Zustellversuche"
            type="number"
            value={f.max_attempts}
            onChange={(e) => upd({ max_attempts: Number(e.target.value) })}
            error={err("max_attempts")}
            hint="1 bis 10; danach gilt die Nachricht als fehlgeschlagen und die Administration erhält eine Benachrichtigung"
          />
        </div>
      </fieldset>
      <button className="btn primary" type="submit" disabled={save.isPending}>
        Speichern
      </button>
    </form>
  );
}

function TestCard() {
  const [to, setTo] = useState("");
  const test = useAction(
    (addr: string) => api.post<{ ok: boolean; message: string }>("/admin/smtp/test", { to: addr }),
    [],
  );
  return (
    <section className="card" aria-labelledby="smtp-test">
      <h2 id="smtp-test">Testversand</h2>
      <p className="muted">
        Sendet eine Testnachricht mit der gespeicherten Konfiguration (auch wenn der Versand ausgeschaltet
        ist).
      </p>
      <ErrorAlert error={test.error} />
      {test.data && <Alert kind={test.data.ok ? "ok" : "error"}>{test.data.message}</Alert>}
      <form
        className="row"
        onSubmit={(e) => {
          e.preventDefault();
          test.mutate(to);
        }}
      >
        <Field label="Empfänger" type="email" value={to} onChange={(e) => setTo(e.target.value)} />
        <button className="btn" type="submit" disabled={!to || test.isPending}>
          Testnachricht senden
        </button>
      </form>
    </section>
  );
}
