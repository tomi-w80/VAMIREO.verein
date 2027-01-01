import { useAuth } from "../../auth/AuthContext";
import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../../api/client";
import { useAction } from "../../api/hooks";
import type { LdapConfig, LdapTestResult } from "../../api/types";
import { formatDateTime } from "../../components/format";
import {
  Alert,
  ErrorAlert,
  Field,
  Loading,
  SelectField,
  fieldError,
  ReadOnlyScope,
} from "../../components/ui";
import { WindowsLoginSection } from "./WindowsLoginSection";
import { HelpLink } from "../../components/help/HelpLink";

export function LdapPage() {
  const { can } = useAuth();
  const cfg = useQuery({ queryKey: ["ldap"], queryFn: () => api.get<LdapConfig>("/admin/ldap") });
  if (cfg.isLoading) return <Loading />;
  if (!cfg.data) return <ErrorAlert error={cfg.error} />;
  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>LDAP / Active Directory</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Anmeldung mit Unternehmenskonten. Zugelassen ist genau eine Zugangsgruppe; fachliche Rechte werden
            nicht aus dem Verzeichnis übernommen. Änderungen wirken sofort, ohne Neustart.
          </p>
        </div>
      </div>
      <ReadOnlyScope editable={can("system.ldap.manage")}>
        <LdapForm key={cfg.data.version} cfg={cfg.data} />
        <LdapTests saved={cfg.data} />
        <WindowsLoginSection ldapEnabled={cfg.data.enabled} />
      </ReadOnlyScope>
    </>
  );
}

function LdapForm({ cfg }: { cfg: LdapConfig }) {
  const [f, setF] = useState({
    ...cfg,
    server_hosts_text: cfg.server_hosts.join("\n"),
    active_filter: cfg.active_filter ?? "",
  });
  const [bindPassword, setBindPassword] = useState("");
  const [clearPassword, setClearPassword] = useState(false);
  const [saved, setSaved] = useState(false);
  const save = useAction((body: object) => api.put<LdapConfig>("/admin/ldap", body), [["ldap"]]);
  const set = <K extends keyof typeof f>(k: K, v: (typeof f)[K]) => {
    setF({ ...f, [k]: v });
    setSaved(false);
  };
  const err = (k: string) => fieldError(save.error, k);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const { server_hosts_text, bind_password_set: _a, ca_certificates: _b, updated_at: _c, ...rest } = f;
    void _a;
    void _b;
    void _c;
    const body = {
      ...rest,
      server_hosts: server_hosts_text.split(/\s+/).filter(Boolean),
      active_filter: f.active_filter || null,
      bind_password: clearPassword ? "" : bindPassword || null,
    };
    if (
      await save.mutateAsync(body).then(
        () => true,
        () => false,
      )
    ) {
      setSaved(true);
      setBindPassword("");
    }
  }

  return (
    <form className="card" onSubmit={submit}>
      <h2>Konfiguration</h2>
      {saved && <Alert kind="ok">Gespeichert. Die Änderungen gelten ab sofort.</Alert>}
      <ErrorAlert error={save.error} />
      <label className="check">
        <input type="checkbox" checked={f.enabled} onChange={(e) => set("enabled", e.target.checked)} />
        <span>
          <strong>Anmeldung mit Unternehmenskonten aktivieren</strong>
        </span>
      </label>

      <fieldset>
        <legend>Server</legend>
        <div className="grid grid-2">
          <SelectField
            label="Verzeichnistyp"
            value={f.mode}
            onChange={(v) => set("mode", v as LdapConfig["mode"])}
            options={[
              { value: "active_directory", label: "Microsoft Active Directory" },
              { value: "generic", label: "Allgemeines LDAP" },
            ]}
          />
          <SelectField
            label="Verschlüsselung"
            value={f.security}
            onChange={(v) => {
              setF({ ...f, security: v as LdapConfig["security"], port: v === "ldaps" ? 636 : 389 });
            }}
            hint="Unverschlüsselte Verbindungen sind nicht möglich; das Zertifikat wird immer geprüft."
            options={[
              { value: "ldaps", label: "LDAPS (TLS, Port 636)" },
              { value: "starttls", label: "STARTTLS (Port 389)" },
            ]}
          />
        </div>
        <div className="field">
          <label htmlFor="hosts">Server (Hostnamen, einer pro Zeile)</label>
          <textarea
            id="hosts"
            style={{ minHeight: 70 }}
            value={f.server_hosts_text}
            onChange={(e) => set("server_hosts_text", e.target.value)}
            aria-invalid={err("server_hosts") ? true : undefined}
          />
          <span className="hint">
            Der Hostname muss zum Serverzertifikat passen. Weitere Server dienen als Ausweichserver.
          </span>
        </div>
        <div className="grid grid-2">
          <Field
            label="Port"
            type="number"
            value={f.port}
            onChange={(e) => set("port", Number(e.target.value))}
            error={err("port")}
          />
          <Field
            label="Zeitlimit (Sekunden)"
            type="number"
            value={f.timeout_seconds}
            onChange={(e) => set("timeout_seconds", Number(e.target.value))}
            error={err("timeout_seconds")}
          />
        </div>
      </fieldset>

      <fieldset>
        <legend>Dienstkonto und Suche</legend>
        <Field
          label="Base-DN"
          value={f.base_dn}
          onChange={(e) => set("base_dn", e.target.value)}
          placeholder="DC=example,DC=local"
        />
        <Field
          label="Bind-DN des Dienstkontos"
          value={f.bind_dn}
          onChange={(e) => set("bind_dn", e.target.value)}
          hint="DN oder bei Active Directory auch benutzer@domäne."
        />
        <Field
          label="Bind-Passwort"
          type="password"
          autoComplete="new-password"
          value={bindPassword}
          onChange={(e) => setBindPassword(e.target.value)}
          disabled={clearPassword}
          hint={
            f.bind_password_set
              ? "Ein Passwort ist hinterlegt. Leer lassen, um es beizubehalten."
              : "Kein Passwort hinterlegt."
          }
        />
        {f.bind_password_set && (
          <label className="check">
            <input
              type="checkbox"
              checked={clearPassword}
              onChange={(e) => setClearPassword(e.target.checked)}
            />
            <span>Hinterlegtes Passwort entfernen</span>
          </label>
        )}
        <Field
          label="Benutzerfilter"
          value={f.user_filter}
          onChange={(e) => set("user_filter", e.target.value)}
        />
        <Field
          label="Filter für aktive Konten (optional)"
          value={f.active_filter}
          onChange={(e) => set("active_filter", e.target.value)}
          hint="Bei Active Directory wird der Kontostatus zusätzlich immer geprüft."
        />
      </fieldset>

      <fieldset>
        <legend>Zugangsgruppe</legend>
        <Field
          label="DN der Zugangsgruppe"
          value={f.access_group_dn}
          onChange={(e) => set("access_group_dn", e.target.value)}
          hint="Nur Mitglieder dieser einen Gruppe können sich anmelden. Rechte werden nicht aus Gruppen abgeleitet."
        />
        <label className="check">
          <input
            type="checkbox"
            checked={f.nested_groups}
            onChange={(e) => set("nested_groups", e.target.checked)}
          />
          <span>Verschachtelte Gruppenmitgliedschaften berücksichtigen (nur Active Directory)</span>
        </label>
      </fieldset>

      <fieldset>
        <legend>Attribute</legend>
        <div className="grid grid-2">
          <Field
            label="Benutzername"
            value={f.attr_username}
            onChange={(e) => set("attr_username", e.target.value)}
          />
          <Field
            label="Stabile Verzeichnis-ID"
            value={f.attr_directory_id}
            onChange={(e) => set("attr_directory_id", e.target.value)}
          />
          <Field
            label="Vorname"
            value={f.attr_first_name}
            onChange={(e) => set("attr_first_name", e.target.value)}
          />
          <Field
            label="Nachname"
            value={f.attr_last_name}
            onChange={(e) => set("attr_last_name", e.target.value)}
          />
          <Field label="E-Mail" value={f.attr_email} onChange={(e) => set("attr_email", e.target.value)} />
          <Field
            label="Prüfintervall laufender Sitzungen (Sekunden)"
            type="number"
            value={f.revalidate_interval_seconds}
            onChange={(e) => set("revalidate_interval_seconds", Number(e.target.value))}
            error={err("revalidate_interval_seconds")}
            hint="Spätestens nach diesem Intervall wirken Gruppenentzug oder Deaktivierung im Verzeichnis."
          />
        </div>
      </fieldset>

      <fieldset>
        <legend>Vertrauenswürdige CA-Zertifikate</legend>
        <div className="field">
          <label htmlFor="ca">CA-Zertifikate (PEM)</label>
          <textarea
            id="ca"
            value={f.ca_certificates_pem}
            onChange={(e) => set("ca_certificates_pem", e.target.value)}
            aria-invalid={err("ca_certificates_pem") ? true : undefined}
            placeholder="-----BEGIN CERTIFICATE-----"
          />
          {err("ca_certificates_pem") && <span className="error">{err("ca_certificates_pem")}</span>}
          <span className="hint">Leer lassen, um nur den Zertifikatsspeicher des Systems zu verwenden.</span>
        </div>
        {cfg.ca_certificates.length > 0 && (
          <ul>
            {cfg.ca_certificates.map((c, i) => (
              <li key={i}>
                <span className="mono">{c.subject}</span> – gültig bis {formatDateTime(c.not_after)}
              </li>
            ))}
          </ul>
        )}
      </fieldset>
      <div className="row">
        <button className="btn primary" type="submit" disabled={save.isPending}>
          Speichern
        </button>
        {cfg.updated_at && <span className="muted">Zuletzt geändert: {formatDateTime(cfg.updated_at)}</span>}
      </div>
    </form>
  );
}

function Result({ r }: { r: LdapTestResult | null }) {
  if (!r) return null;
  return <Alert kind={r.success ? "ok" : "error"}>{r.message}</Alert>;
}

function LdapTests({ saved }: { saved: LdapConfig }) {
  const [conn, setConn] = useState<LdapTestResult | null>(null);
  const [user, setUser] = useState<LdapTestResult | null>(null);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  async function run<T>(fn: () => Promise<T>, done: (v: T) => void) {
    setBusy(true);
    setError(null);
    try {
      done(await fn());
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="card">
      <h2>Verbindung testen</h2>
      <p className="muted">
        Die Tests verwenden die gespeicherte Konfiguration
        {saved.enabled ? "" : " (auch wenn die Anmeldung noch deaktiviert ist)"}.
      </p>
      <ErrorAlert error={error} />
      <div className="stack">
        <div>
          <button
            className="btn"
            disabled={busy}
            onClick={() => void run(() => api.post<LdapTestResult>("/admin/ldap/test-connection"), setConn)}
          >
            Verbindung und Dienstkonto prüfen
          </button>
        </div>
        <Result r={conn} />
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void run(
              () =>
                api.post<LdapTestResult>("/admin/ldap/test-user", { username, password: password || null }),
              setUser,
            );
            setPassword("");
          }}
        >
          <h3>Benutzer prüfen</h3>
          <div className="grid grid-2">
            <Field
              label="Benutzername"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              required
            />
            <Field
              label="Passwort (optional)"
              type="password"
              autoComplete="off"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              hint="Mit Passwort wird eine vollständige Anmeldung getestet."
            />
          </div>
          <button className="btn" type="submit" disabled={busy || !username}>
            Benutzer prüfen
          </button>
        </form>
        <Result r={user} />
        {user?.details && "dn" in user.details && (
          <dl className="facts">
            <dt>DN</dt>
            <dd className="mono">{String(user.details.dn)}</dd>
            <dt>Name</dt>
            <dd>
              {String(user.details.first_name ?? "")} {String(user.details.last_name ?? "")}
            </dd>
            <dt>E-Mail</dt>
            <dd>{String(user.details.email ?? "–")}</dd>
            {"in_access_group" in user.details && (
              <>
                <dt>In Zugangsgruppe</dt>
                <dd>{user.details.in_access_group ? "Ja" : "Nein"}</dd>
              </>
            )}
          </dl>
        )}
      </div>
    </section>
  );
}
