import { useAuth } from "../../auth/AuthContext";
import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../../api/client";
import { useAction } from "../../api/hooks";
import type { UserDetail, UserListItem } from "../../api/types";
import { formatDateTime } from "../../components/format";
import { Dialog, ErrorAlert, Field, Loading, fieldError } from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

export function UsersPage() {
  const { can } = useAuth();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [createOpen, setCreateOpen] = useState(false);
  const params = new URLSearchParams();
  if (q) params.set("q", q);
  if (status) params.set("active", status);
  const users = useQuery({
    queryKey: ["users", q, status],
    queryFn: () => api.get<UserListItem[]>(`/admin/users?${params}`),
  });

  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Benutzer</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Unternehmenskonten entstehen bei der ersten Anmeldung – ohne Rechte. Rollen werden ausschließlich
            hier vergeben.
          </p>
        </div>
        {can("system.users.manage") && (
          <button className="btn primary" onClick={() => setCreateOpen(true)}>
            Lokales Konto anlegen
          </button>
        )}
      </div>
      <div className="card">
        <div className="row" style={{ marginBottom: 12 }}>
          <div style={{ flex: "1 1 260px" }}>
            <label className="sr-only" htmlFor="user-search">
              Suche
            </label>
            <input
              id="user-search"
              type="search"
              placeholder="Name, Benutzername oder E-Mail"
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
          </div>
          <label className="sr-only" htmlFor="user-status">
            Status
          </label>
          <select
            id="user-status"
            value={status}
            onChange={(e) => setStatus(e.target.value)}
            style={{ width: 180 }}
          >
            <option value="">Alle</option>
            <option value="true">Aktiv</option>
            <option value="false">Deaktiviert</option>
          </select>
        </div>
        <ErrorAlert error={users.error} />
        {users.isLoading ? (
          <Loading />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Benutzername</th>
                  <th>Kontotyp</th>
                  <th>Rollen</th>
                  <th>Status</th>
                  <th>Zwei-Faktor</th>
                  <th>Letzte Anmeldung</th>
                </tr>
              </thead>
              <tbody>
                {users.data?.map((u) => (
                  <tr key={u.id}>
                    <td>
                      <Link to={`/admin/benutzer/${u.id}`}>
                        {u.last_name}, {u.first_name}
                      </Link>
                    </td>
                    <td>{u.username}</td>
                    <td>{u.account_type === "ldap" ? "Verzeichnis" : "Lokal"}</td>
                    <td>
                      {u.role_names.length ? u.role_names.join(", ") : <span className="muted">keine</span>}
                    </td>
                    <td>
                      {u.is_active ? (
                        <span className="badge ok">Aktiv</span>
                      ) : (
                        <span className="badge err">Deaktiviert</span>
                      )}
                    </td>
                    <td>
                      {u.mfa_enabled ? (
                        <span className="badge ok">Aktiv</span>
                      ) : u.mfa_enforced ? (
                        <span className="badge warn">Verlangt, nicht eingerichtet</span>
                      ) : (
                        <span className="muted">–</span>
                      )}
                    </td>
                    <td>{formatDateTime(u.last_login_at)}</td>
                  </tr>
                ))}
                {users.data?.length === 0 && (
                  <tr>
                    <td colSpan={7} className="muted">
                      Keine Benutzer gefunden.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>
      <CreateUserDialog open={createOpen} onClose={() => setCreateOpen(false)} />
    </>
  );
}

function CreateUserDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const navigate = useNavigate();
  const [form, setForm] = useState({ username: "", first_name: "", last_name: "", email: "", password: "" });
  const create = useAction(
    (body: typeof form) => api.post<UserDetail>("/admin/users", { ...body, email: body.email || null }),
    [["users"]],
  );
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm({ ...form, [k]: e.target.value });
  async function submit(e: FormEvent) {
    e.preventDefault();
    const user = await create.mutateAsync(form).catch(() => null);
    if (user) {
      onClose();
      navigate(`/admin/benutzer/${user.id}`);
    }
  }
  return (
    <Dialog open={open} title="Lokales Konto anlegen" onClose={onClose}>
      <form onSubmit={submit} id="create-user">
        <p className="muted">
          Lokale Konten sind für Ausnahmen vorgesehen (z. B. Notfall-Administration). Das Konto erhält keine
          Rechte; das Passwort muss bei der ersten Anmeldung geändert werden.
        </p>
        <ErrorAlert error={create.error} />
        <Field
          label="Benutzername"
          value={form.username}
          onChange={set("username")}
          required
          error={fieldError(create.error, "username")}
        />
        <div className="grid grid-2">
          <Field label="Vorname" value={form.first_name} onChange={set("first_name")} required />
          <Field label="Nachname" value={form.last_name} onChange={set("last_name")} required />
        </div>
        <Field
          label="E-Mail (optional)"
          type="email"
          value={form.email}
          onChange={set("email")}
          error={fieldError(create.error, "email")}
        />
        <Field
          label="Startpasswort"
          type="password"
          autoComplete="new-password"
          value={form.password}
          onChange={set("password")}
          hint="Mindestens 12 Zeichen."
          required
          error={fieldError(create.error, "password")}
        />
        <div className="row end">
          <button type="button" className="btn" onClick={onClose}>
            Abbrechen
          </button>
          <button type="submit" className="btn primary" disabled={create.isPending}>
            Anlegen
          </button>
        </div>
      </form>
    </Dialog>
  );
}
