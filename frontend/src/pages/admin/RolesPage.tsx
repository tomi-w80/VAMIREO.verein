import { useMemo, useState, type FormEvent } from "react";
import { api } from "../../api/client";
import { useAction, usePermissions, useRoles } from "../../api/hooks";
import type { Permission, Role } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import {
  Alert,
  ErrorAlert,
  Field,
  Loading,
  fieldError,
  useConfirm,
  ReadOnlyScope,
} from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

export function RolesPage() {
  const roles = useRoles();
  const perms = usePermissions();
  const { me, can } = useAuth();
  const editable = can("system.roles.manage");
  const [selected, setSelected] = useState<string | "new" | null>(null);
  const role = roles.data?.find((r) => r.id === selected);
  const heldKeys = new Set(me?.grants.map((g) => g.role_key));

  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Rollen und Rechte</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Rechte werden ausschließlich intern vergeben. Die Administratorrolle enthält keine fachlichen
            Rechte (Mitglieder, Beiträge, Finanzen).
          </p>
        </div>
        {editable && (
          <button className="btn primary" onClick={() => setSelected("new")}>
            Neue Rolle
          </button>
        )}
      </div>
      <ErrorAlert error={roles.error ?? perms.error} />
      <div className="grid" style={{ gridTemplateColumns: "minmax(240px, 320px) 1fr", alignItems: "start" }}>
        <div className="card" style={{ padding: 8 }}>
          {roles.isLoading && <Loading />}
          <ul className="tree" aria-label="Rollen">
            {roles.data?.map((r) => (
              <li key={r.id}>
                <div
                  className={`tree-item ${selected === r.id ? "selected" : ""}`}
                  role="button"
                  tabIndex={0}
                  onClick={() => setSelected(r.id)}
                  onKeyDown={(e) => e.key === "Enter" && setSelected(r.id)}
                >
                  <span style={{ flex: 1 }}>{r.name}</span>
                  {r.is_system && <span className="badge">Standard</span>}
                  <span className="badge" title="Aktive Zuweisungen">
                    {r.active_assignments}
                  </span>
                </div>
              </li>
            ))}
          </ul>
        </div>
        <ReadOnlyScope editable={editable}>
          {selected === "new" && perms.data && (
            <RoleEditor key="new" permissions={perms.data} onDone={(id) => setSelected(id)} />
          )}
          {role && perms.data && (
            <RoleEditor
              key={role.id + role.version}
              role={role}
              permissions={perms.data}
              locked={heldKeys.has(role.key)}
              onDone={(id) => setSelected(id)}
            />
          )}
          {!selected && <p className="muted">Wählen Sie eine Rolle aus.</p>}
        </ReadOnlyScope>
      </div>
    </>
  );
}

function RoleEditor({
  role,
  permissions,
  locked = false,
  onDone,
}: {
  role?: Role;
  permissions: Permission[];
  locked?: boolean;
  onDone: (id: string | null) => void;
}) {
  const [name, setName] = useState(role?.name ?? "");
  const [description, setDescription] = useState(role?.description ?? "");
  const [chosen, setChosen] = useState<Set<string>>(new Set(role?.permissions ?? []));
  const [saved, setSaved] = useState(false);
  const { confirm, element } = useConfirm();

  const groups = useMemo(() => {
    const m = new Map<string, Permission[]>();
    permissions.forEach((p) => m.set(p.category, [...(m.get(p.category) ?? []), p]));
    return [...m.entries()];
  }, [permissions]);

  const save = useAction(
    (body: object) =>
      role ? api.patch<Role>(`/admin/roles/${role.id}`, body) : api.post<Role>("/admin/roles", body),
    [["roles"]],
  );
  const remove = useAction(() => api.del(`/admin/roles/${role?.id}`), [["roles"]]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const body = { name, description, permissions: [...chosen] };
    const result = await save.mutateAsync(role ? { ...body, version: role.version } : body).catch(() => null);
    if (result) {
      setSaved(true);
      onDone(result.id);
    }
  }
  const toggle = (key: string) => {
    const next = new Set(chosen);
    if (next.has(key)) next.delete(key);
    else next.add(key);
    setChosen(next);
    setSaved(false);
  };
  const hasObject = permissions.some((p) => p.kind === "object" && chosen.has(p.key));
  const hasSystem = [...chosen].some((k) => k.startsWith("system."));

  return (
    <form className="card" onSubmit={submit}>
      {element}
      <h2>{role ? role.name : "Neue Rolle"}</h2>
      {locked && (
        <Alert kind="warn">
          Sie haben diese Rolle selbst inne und können ihre Rechte daher nicht ändern.
        </Alert>
      )}
      {saved && <Alert kind="ok">Gespeichert.</Alert>}
      <ErrorAlert error={save.error ?? remove.error} />
      {hasObject && hasSystem && (
        <Alert kind="warn">
          Diese Rolle verbindet Administrationsrechte mit fachlichen Rechten. Prüfen Sie, ob das beabsichtigt
          ist.
        </Alert>
      )}
      <fieldset className="plain" disabled={locked}>
        <Field
          label="Name"
          value={name}
          onChange={(e) => {
            setName(e.target.value);
            setSaved(false);
          }}
          required
          error={fieldError(save.error, "name")}
        />
        <Field
          label="Beschreibung"
          value={description}
          onChange={(e) => {
            setDescription(e.target.value);
            setSaved(false);
          }}
        />
        {groups.map(([category, items]) => (
          <fieldset key={category}>
            <legend>{category}</legend>
            {items.map((p) => (
              <label key={p.key} className="check">
                <input type="checkbox" checked={chosen.has(p.key)} onChange={() => toggle(p.key)} />
                <span>
                  {p.description} <span className="muted mono">{p.key}</span>
                </span>
              </label>
            ))}
          </fieldset>
        ))}
        <div className="row">
          <button className="btn primary" type="submit" disabled={save.isPending || name.length < 2}>
            Speichern
          </button>
          {role && !role.is_system && (
            <button
              type="button"
              className="btn danger"
              onClick={async () => {
                if (await confirm(`Rolle „${role.name}“ löschen?`))
                  await remove.mutateAsync(undefined).then(
                    () => onDone(null),
                    () => null,
                  );
              }}
            >
              Löschen
            </button>
          )}
        </div>
      </fieldset>
    </form>
  );
}
