import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../../api/client";
import { useAction } from "../../api/hooks";
import { Alert, ErrorAlert, Field, Loading, fieldError } from "../../components/ui";

interface KerberosStatus {
  enabled: boolean;
  realm: string;
  auto_login: boolean;
  version: number;
  active: boolean;
  keytab_present: boolean;
  keytab_entries: { principal: string; kvno: number; enctype: string; strong: boolean }[];
  problems: string[];
  service_principal: string;
}

/** Windows-Anmeldung (Kerberos) für Terminalserver und Domänen-PCs – Teil der LDAP-Seite. */
export function WindowsLoginSection({ ldapEnabled }: { ldapEnabled: boolean }) {
  const q = useQuery({ queryKey: ["kerberos"], queryFn: () => api.get<KerberosStatus>("/admin/kerberos") });
  // Außerhalb des Formulars: das Formular wird nach dem Speichern mit der neuen Version neu aufgebaut.
  const [saved, setSaved] = useState(false);
  if (q.isLoading) return <Loading />;
  if (!q.data) return <ErrorAlert error={q.error} />;
  return (
    <WindowsLoginForm
      key={q.data.version}
      s={q.data}
      ldapEnabled={ldapEnabled}
      saved={saved}
      setSaved={setSaved}
    />
  );
}

function WindowsLoginForm({
  s,
  ldapEnabled,
  saved,
  setSaved,
}: {
  s: KerberosStatus;
  ldapEnabled: boolean;
  saved: boolean;
  setSaved: (v: boolean) => void;
}) {
  const [f, setF] = useState({ enabled: s.enabled, realm: s.realm, auto_login: s.auto_login });
  const save = useAction((body: object) => api.put<KerberosStatus>("/admin/kerberos", body), [["kerberos"]]);
  const set = <K extends keyof typeof f>(k: K, v: (typeof f)[K]) => {
    setF({ ...f, [k]: v });
    setSaved(false);
  };
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (
      await save.mutateAsync({ ...f, version: s.version }).then(
        () => true,
        () => false,
      )
    )
      setSaved(true);
  }
  const principals = [...new Set(s.keytab_entries.map((e) => e.principal))];
  return (
    <form className="card" onSubmit={submit} aria-labelledby="windows-login-h">
      <h2 id="windows-login-h">Windows-Anmeldung (Single Sign-on)</h2>
      <p className="muted">
        Auf Terminalservern und PCs der Domäne meldet der Browser die Benutzerin bzw. den Benutzer per
        Kerberos an – ohne erneute Passworteingabe. Zugangsgruppe, Kontosperre und Rechte werden genauso
        geprüft wie bei der Anmeldung mit Passwort. Administrationskonten melden sich immer lokal an.
      </p>
      {saved && <Alert kind="ok">Gespeichert. Die Änderungen gelten ab sofort.</Alert>}
      <ErrorAlert error={save.error} />
      {s.enabled && s.active && <Alert kind="ok">Die Windows-Anmeldung ist aktiv.</Alert>}
      {s.problems.length > 0 && (
        <Alert kind="warn">
          <strong>Noch nicht nutzbar:</strong>
          <ul>
            {s.problems.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        </Alert>
      )}
      {!ldapEnabled && (
        <Alert kind="warn">
          Die Windows-Anmeldung setzt die LDAP-Anbindung voraus (Prüfung von Zugangsgruppe und Konto).
        </Alert>
      )}
      <label className="check">
        <input type="checkbox" checked={f.enabled} onChange={(e) => set("enabled", e.target.checked)} />
        Windows-Anmeldung einschalten
      </label>
      <Field
        label="Kerberos-Realm der Domäne"
        value={f.realm}
        onChange={(e) => set("realm", e.target.value)}
        hint="In Großbuchstaben, z. B. FIRMA.LOCAL. Nur Konten aus diesem Realm werden angenommen."
        error={fieldError(save.error, "realm")}
      />
      <label className="check">
        <input type="checkbox" checked={f.auto_login} onChange={(e) => set("auto_login", e.target.checked)} />
        Auf der Anmeldeseite automatisch anmelden (sonst über die Schaltfläche „Mit Windows-Anmeldung
        anmelden“)
      </label>
      <h3>Keytab des Dienstkontos</h3>
      {s.keytab_present ? (
        <dl className="facts">
          <dt>Prinzipale</dt>
          <dd className="mono">{principals.join(", ") || "–"}</dd>
          <dt>Verschlüsselung</dt>
          <dd>
            {[...new Set(s.keytab_entries.map((e) => e.enctype + (e.strong ? "" : " (unsicher)")))].join(
              ", ",
            )}
          </dd>
          {s.service_principal && (
            <>
              <dt>Fest eingestellt</dt>
              <dd className="mono">{s.service_principal}</dd>
            </>
          )}
        </dl>
      ) : (
        <p className="muted">
          Keine Keytab hinterlegt. Die IT erzeugt sie für das Dienstkonto und legt sie als{" "}
          <code>secrets/kerberos.keytab</code> auf dem Server ab (siehe Administrationshandbuch).
        </p>
      )}
      <button className="btn primary" type="submit" disabled={save.isPending}>
        Speichern
      </button>
    </form>
  );
}
