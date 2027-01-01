import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../../api/client";
import { useAction, useRoles } from "../../api/hooks";
import type { UserDetail } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { SCOPE_LABELS, formatDate, formatDateTime } from "../../components/format";
import {
  Alert,
  Dialog,
  ErrorAlert,
  Field,
  Loading,
  SelectField,
  fieldError,
  useConfirm,
  ReadOnlyScope,
} from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

export function UserDetailPage() {
  const { id } = useParams();
  const { me, can } = useAuth();
  const manage = can("system.users.manage");
  const key = ["user", id ?? ""];
  const user = useQuery({ queryKey: key, queryFn: () => api.get<UserDetail>(`/admin/users/${id}`) });
  const { confirm, element: confirmDialog } = useConfirm();
  const [message, setMessage] = useState<string | null>(null);
  const [roleOpen, setRoleOpen] = useState(false);
  const [pwOpen, setPwOpen] = useState(false);

  const patch = useAction((body: object) => api.patch(`/admin/users/${id}`, body), [key, ["users"]]);
  const revoke = useAction((aid: string) => api.del(`/admin/users/${id}/roles/${aid}`), [key, ["users"]]);
  const removeDeputy = useAction((did: string) => api.del(`/admin/users/${id}/deputies/${did}`), [key]);
  const mfaReset = useAction(() => api.post(`/admin/users/${id}/mfa-reset`), [key]);

  if (user.isLoading) return <Loading />;
  if (!user.data) return <ErrorAlert error={user.error} />;
  const u = user.data;
  const self = me?.user.id === u.id;
  const activeAssignments = u.assignments.filter((a) => !a.revoked_at);
  const err = patch.error ?? revoke.error ?? removeDeputy.error ?? mfaReset.error;

  async function toggleActive() {
    const text = u.is_active
      ? "Konto deaktivieren? Bestehende Sitzungen werden sofort beendet – auch bei Unternehmenskonten."
      : "Konto wieder aktivieren?";
    if (!(await confirm(text))) return;
    await patch.mutateAsync({ version: u.version, is_active: !u.is_active }).catch(() => null);
  }

  return (
    <>
      {confirmDialog}
      <p>
        <Link to="/admin/benutzer">← Benutzerliste</Link>
      </p>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>
              {u.first_name} {u.last_name}
            </h1>
            <HelpLink />
          </div>
          <p className="muted">
            {u.username} · {u.account_type === "ldap" ? "AD-Konto" : "Lokales Konto"} ·{" "}
            {u.is_active ? (
              <span className="badge ok">Aktiv</span>
            ) : (
              <span className="badge err">Deaktiviert</span>
            )}
          </p>
        </div>
        {manage && !self && (
          <button className={`btn ${u.is_active ? "danger" : ""}`} onClick={() => void toggleActive()}>
            {u.is_active ? "Deaktivieren" : "Aktivieren"}
          </button>
        )}
      </div>
      {message && <Alert kind="ok">{message}</Alert>}
      {!manage && <Alert>Nur Ansicht: Zum Ändern des Kontos fehlt Ihnen das Recht „Benutzer ändern“.</Alert>}
      <ErrorAlert error={err} />

      <div className="grid grid-2">
        <section className="card">
          <h2>Konto</h2>
          {u.account_type === "local" ? (
            <ReadOnlyScope editable={manage} note={false}>
              <ProfileForm user={u} onSaved={() => setMessage("Gespeichert.")} queryKey={key} />
            </ReadOnlyScope>
          ) : (
            <dl className="facts">
              <dt>E-Mail</dt>
              <dd>{u.email ?? "–"}</dd>
              <dt>Verzeichnis-DN</dt>
              <dd className="mono" style={{ wordBreak: "break-all" }}>
                {u.directory_dn ?? "–"}
              </dd>
              <dt>Letzter Abgleich</dt>
              <dd>{formatDateTime(u.ldap_last_sync_at)}</dd>
            </dl>
          )}
        </section>
        <section className="card">
          <h2>Sicherheit</h2>
          <dl className="facts">
            <dt>Angelegt</dt>
            <dd>{formatDateTime(u.created_at)}</dd>
            <dt>Letzte Anmeldung</dt>
            <dd>{formatDateTime(u.last_login_at)}</dd>
            <dt>Zwei-Faktor</dt>
            <dd>
              {u.mfa_enabled ? (
                <span className="badge ok">Aktiv</span>
              ) : (
                <span className="badge">Nicht eingerichtet</span>
              )}{" "}
              {u.mfa_enforced ? (
                <span className="muted">· verlangt durch die Administration</span>
              ) : u.mfa_mandatory ? (
                <span className="muted">· vorgeschrieben (Administrationsrechte)</span>
              ) : null}
            </dd>
            {u.locked_until && (
              <>
                <dt>Gesperrt bis</dt>
                <dd>{formatDateTime(u.locked_until)}</dd>
              </>
            )}
          </dl>
          <div className="row" style={{ marginTop: 16 }}>
            {manage && u.account_type === "local" && !self && (
              <button className="btn small" onClick={() => setPwOpen(true)}>
                Passwort zurücksetzen
              </button>
            )}
            {manage && !self && (
              <button
                className="btn small"
                onClick={async () => {
                  const text = u.mfa_enforced
                    ? "Zwei-Faktor-Anmeldung nicht mehr verlangen? Die Person kann sie dann selbst abschalten, sofern sie keine Administrationsrechte hat."
                    : u.mfa_enabled
                      ? "Zwei-Faktor-Anmeldung für dieses Konto verlangen? Die Person kann sie dann nicht mehr selbst abschalten."
                      : "Zwei-Faktor-Anmeldung für dieses Konto verlangen? Laufende Anmeldungen enden; bei der nächsten Anmeldung muss die Person sie einrichten.";
                  if (await confirm(text))
                    await patch.mutateAsync({ version: u.version, mfa_enforced: !u.mfa_enforced }).then(
                      () =>
                        setMessage(
                          u.mfa_enforced
                            ? "Zwei-Faktor-Anmeldung wird nicht mehr verlangt."
                            : "Zwei-Faktor-Anmeldung wird verlangt.",
                        ),
                      () => null,
                    );
                }}
              >
                {u.mfa_enforced ? "Zwei-Faktor nicht mehr verlangen" : "Zwei-Faktor verlangen"}
              </button>
            )}
            {manage && u.mfa_enabled && !self && (
              <button
                className="btn small"
                onClick={async () => {
                  if (
                    await confirm("Zwei-Faktor-Anmeldung zurücksetzen? Die Person muss sie neu einrichten.")
                  )
                    await mfaReset.mutateAsync(undefined).then(
                      () => setMessage("Zwei-Faktor-Anmeldung zurückgesetzt."),
                      () => null,
                    );
                }}
              >
                Zwei-Faktor zurücksetzen
              </button>
            )}
          </div>
        </section>
      </div>

      <section className="card">
        <div className="page-head">
          <h2>Rollen</h2>
          {can("system.roles.manage") && !self && (
            <button className="btn primary small" onClick={() => setRoleOpen(true)}>
              Rolle zuweisen
            </button>
          )}
        </div>
        {self && <p className="muted">Eigene Rollen können nicht selbst geändert werden.</p>}
        {activeAssignments.length === 0 ? (
          <p className="muted">Keine Rollen zugewiesen – das Konto hat keine Rechte.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Rolle</th>
                  <th>Geltungsbereich</th>
                  <th>Gültig bis</th>
                  <th>Begründung</th>
                  <th>Vergeben am</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {activeAssignments.map((a) => (
                  <tr key={a.id}>
                    <td>
                      {a.role_name}
                      {a.admin_rights_ineffective && (
                        <div className="muted">
                          Administrationsrechte wirken nicht: Domänenkonto. Bitte ein lokales Konto verwenden.
                        </div>
                      )}
                    </td>
                    <td>{SCOPE_LABELS[a.scope_type] ?? a.scope_type}</td>
                    <td>{a.valid_until ? formatDate(a.valid_until) : "unbefristet"}</td>
                    <td>{a.reason ?? "–"}</td>
                    <td>{formatDateTime(a.granted_at)}</td>
                    <td className="actions">
                      {can("system.roles.manage") && !self && (
                        <button
                          className="btn small danger"
                          onClick={async () => {
                            if (
                              await confirm(`Rolle „${a.role_name}“ entziehen? Die Rechte entfallen sofort.`)
                            )
                              await revoke.mutateAsync(a.id).catch(() => null);
                          }}
                        >
                          Entziehen
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <AssignRoleDialog open={roleOpen} onClose={() => setRoleOpen(false)} userId={u.id} queryKey={key} />
      <PasswordResetDialog
        open={pwOpen}
        onClose={() => setPwOpen(false)}
        userId={u.id}
        onDone={() =>
          setMessage("Passwort zurückgesetzt. Bei der nächsten Anmeldung muss es geändert werden.")
        }
      />
    </>
  );
}

function ProfileForm({
  user,
  onSaved,
  queryKey,
}: {
  user: UserDetail;
  onSaved: () => void;
  queryKey: string[];
}) {
  const [form, setForm] = useState({
    first_name: user.first_name,
    last_name: user.last_name,
    email: user.email ?? "",
  });
  const save = useAction((body: object) => api.patch(`/admin/users/${user.id}`, body), [queryKey, ["users"]]);
  async function submit(e: FormEvent) {
    e.preventDefault();
    await save
      .mutateAsync({ version: user.version, ...form, email: form.email || null })
      .then(onSaved, () => null);
  }
  return (
    <form onSubmit={submit}>
      <ErrorAlert error={save.error} />
      <div className="grid grid-2">
        <Field
          label="Vorname"
          value={form.first_name}
          onChange={(e) => setForm({ ...form, first_name: e.target.value })}
        />
        <Field
          label="Nachname"
          value={form.last_name}
          onChange={(e) => setForm({ ...form, last_name: e.target.value })}
        />
      </div>
      <Field
        label="E-Mail"
        type="email"
        value={form.email}
        onChange={(e) => setForm({ ...form, email: e.target.value })}
        error={fieldError(save.error, "email")}
      />
      <button className="btn primary" type="submit" disabled={save.isPending}>
        Speichern
      </button>
    </form>
  );
}

function AssignRoleDialog(props: { open: boolean; onClose: () => void; userId: string; queryKey: string[] }) {
  const roles = useRoles(props.open);
  const [form, setForm] = useState({ role_id: "", valid_until: "", reason: "" });
  const assign = useAction(
    (body: object) => api.post(`/admin/users/${props.userId}/roles`, body),
    [props.queryKey, ["users"], ["roles"]],
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    const ok = await assign
      .mutateAsync({
        role_id: form.role_id,
        valid_until: form.valid_until || null,
        reason: form.reason || null,
      })
      .then(
        () => true,
        () => false,
      );
    if (ok) {
      setForm({ role_id: "", valid_until: "", reason: "" });
      props.onClose();
    }
  }
  return (
    <Dialog open={props.open} title="Rolle zuweisen" onClose={props.onClose}>
      <form onSubmit={submit}>
        <ErrorAlert error={assign.error} />
        <SelectField
          label="Rolle"
          value={form.role_id}
          required
          error={fieldError(assign.error, "role_id")}
          onChange={(v) => setForm({ ...form, role_id: v })}
          options={[
            { value: "", label: "Bitte wählen" },
            ...(roles.data ?? []).map((r) => ({ value: r.id, label: r.name })),
          ]}
        />
        <p className="muted small">
          Geltungsbereich: {SCOPE_LABELS.global}. Systemrechte gelten nur für lokale Konten und umfassen keine
          fachlichen Rechte.
        </p>
        <Field
          label="Gültig bis (optional)"
          type="date"
          value={form.valid_until}
          onChange={(e) => setForm({ ...form, valid_until: e.target.value })}
          error={fieldError(assign.error, "valid_until")}
        />
        <Field
          label="Begründung"
          value={form.reason}
          onChange={(e) => setForm({ ...form, reason: e.target.value })}
          hint="Pflicht bei Rollen mit Zugriff auf personenbezogene Mitgliederdaten."
          error={fieldError(assign.error, "reason")}
        />
        <div className="row end">
          <button type="button" className="btn" onClick={props.onClose}>
            Abbrechen
          </button>
          <button type="submit" className="btn primary" disabled={!form.role_id || assign.isPending}>
            Zuweisen
          </button>
        </div>
      </form>
    </Dialog>
  );
}

function PasswordResetDialog(props: {
  open: boolean;
  onClose: () => void;
  userId: string;
  onDone: () => void;
}) {
  const [password, setPassword] = useState("");
  const reset = useAction(
    (pw: string) => api.post(`/admin/users/${props.userId}/password-reset`, { password: pw }),
    [],
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (
      await reset.mutateAsync(password).then(
        () => true,
        () => false,
      )
    ) {
      setPassword("");
      props.onDone();
      props.onClose();
    }
  }
  return (
    <Dialog open={props.open} title="Passwort zurücksetzen" onClose={props.onClose}>
      <form onSubmit={submit}>
        <p className="muted">
          Bestehende Sitzungen werden beendet. Das Passwort muss bei der nächsten Anmeldung geändert werden.
        </p>
        <ErrorAlert error={reset.error} />
        <Field
          label="Neues Startpasswort"
          type="password"
          autoComplete="new-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          hint="Mindestens 12 Zeichen."
          required
        />
        <div className="row end">
          <button type="button" className="btn" onClick={props.onClose}>
            Abbrechen
          </button>
          <button type="submit" className="btn primary" disabled={!password}>
            Zurücksetzen
          </button>
        </div>
      </form>
    </Dialog>
  );
}
