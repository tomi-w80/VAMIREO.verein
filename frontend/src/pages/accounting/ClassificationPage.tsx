import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import {
  DEFAULT_OBJECT_LABEL,
  DIRECTION_LABEL,
  type Category,
  type ClassDefaultRow,
  type ClassType,
  type Classification,
  type Direction,
  type Project,
  type Purpose,
} from "../../api/accounting";
import { api } from "../../api/client";
import { useAction } from "../../api/hooks";
import { useAuth } from "../../auth/AuthContext";
import { formatDate } from "../../components/format";
import {
  Alert,
  Dialog,
  ErrorAlert,
  Field,
  Loading,
  SelectField,
  fieldError,
  useConfirm,
} from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

type Kind = "category" | "type" | "purpose" | "project";
const ENDPOINT: Record<Kind, string> = {
  category: "categories",
  type: "types",
  purpose: "purposes",
  project: "projects",
};
const TITLE: Record<Kind, string> = {
  category: "Kategorie",
  type: "Kosten-/Erlösart",
  purpose: "Verwendung",
  project: "Projekt",
};
const INVALIDATE = [["classification"]];

type Editing =
  | { kind: "category"; value?: Category }
  | { kind: "type"; value?: ClassType; categoryId: string }
  | { kind: "purpose"; value?: Purpose; typeId: string }
  | { kind: "project"; value?: Project };

/**
 * Finanzen → Klassifikation (0.5.0, V-K-02): Kategorie → Kosten-/Erlösart → Verwendung und Projekte.
 * Verwendete Werte lassen sich nur deaktivieren; Umbenennungen bleiben nachvollziehbar.
 */
export function ClassificationPage() {
  const { can } = useAuth();
  const editable = can("accounting.master_data");
  const data = useQuery({
    queryKey: ["classification"],
    queryFn: () => api.get<Classification>("/accounting/classification"),
  });
  const [editing, setEditing] = useState<Editing | null>(null);
  const { confirm, element } = useConfirm();
  const seed = useAction(() => api.post<{ types: number }>("/accounting/classification/seed"), INVALIDATE);
  const remove = useAction(
    (a: { kind: Kind; id: string; version: number }) =>
      api.post<Classification>(`/accounting/${a.kind}/${a.id}/delete`, { version: a.version }),
    INVALIDATE,
  );
  const [showInactive, setShowInactive] = useState(false);

  async function del(kind: Kind, v: { id: string; code: string; name: string; version: number }) {
    if (await confirm(`${TITLE[kind]} „${v.code} ${v.name}“ löschen?`))
      remove.mutate({ kind, id: v.id, version: v.version });
  }
  const visible = <T extends { active: boolean }>(list: T[]) => list.filter((v) => showInactive || v.active);
  const c = data.data;

  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Klassifikation</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Jede Teilposition einer Buchung erhält Kategorie, Kosten- bzw. Erlösart und Verwendung, optional
            ein Projekt. Werte, die bereits verwendet sind oder untergeordnete Werte haben, lassen sich nur
            deaktivieren.
          </p>
        </div>
        {editable && (
          <div className="row">
            <button className="btn" type="button" onClick={() => setEditing({ kind: "project" })}>
              Projekt anlegen
            </button>
            <button className="btn primary" type="button" onClick={() => setEditing({ kind: "category" })}>
              Kategorie anlegen
            </button>
          </div>
        )}
      </div>
      {element}
      <ErrorAlert error={data.error ?? remove.error ?? seed.error} />
      {data.isLoading || !c ? (
        <Loading />
      ) : (
        <>
          {c.can_seed && (
            <section className="card" aria-labelledby="seed-head">
              <h2 id="seed-head">Noch keine Kategorien</h2>
              <p>
                Sie können mit einer Vorschlagsliste für gemeinnützige Vereine beginnen (14 Kategorien mit
                Kosten- und Erlösarten, je mit der Verwendung „Allgemein“) und sie danach frei ändern. Die
                Liste ist keine steuerliche Beratung; die steuerlichen Bereiche sind nur Vorgaben.
              </p>
              {editable ? (
                <button
                  className="btn primary"
                  type="button"
                  disabled={seed.isPending}
                  onClick={async () => {
                    if (await confirm("Vorschlagsliste jetzt einspielen?")) seed.mutate(undefined);
                  }}
                >
                  Vorschlagsliste einspielen
                </button>
              ) : (
                <p className="muted">Das Einspielen braucht das Recht zur Pflege der Klassifikation.</p>
              )}
            </section>
          )}
          <label className="check">
            <input
              type="checkbox"
              checked={showInactive}
              onChange={(e) => setShowInactive(e.target.checked)}
            />
            <span>Deaktivierte Werte anzeigen</span>
          </label>
          <section className="card" aria-labelledby="tree-head">
            <h2 id="tree-head">Kategorien, Kosten-/Erlösarten und Verwendungen</h2>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Code</th>
                    <th>Bezeichnung</th>
                    <th>Richtung</th>
                    <th>Steuerlicher Bereich</th>
                    <th>Status</th>
                    {editable && <th>Aktionen</th>}
                  </tr>
                </thead>
                <tbody>
                  {visible(c.categories).map((cat) => (
                    <CategoryRows
                      key={cat.id}
                      cat={cat}
                      c={c}
                      editable={editable}
                      visible={visible}
                      onEdit={setEditing}
                      onDelete={del}
                    />
                  ))}
                  {c.categories.length === 0 && (
                    <tr>
                      <td colSpan={editable ? 6 : 5} className="muted">
                        Noch keine Kategorien angelegt.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
          <section className="card" aria-labelledby="projects-head">
            <h2 id="projects-head">Projekte</h2>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Code</th>
                    <th>Bezeichnung</th>
                    <th>Laufzeit</th>
                    <th>Status</th>
                    {editable && <th>Aktionen</th>}
                  </tr>
                </thead>
                <tbody>
                  {visible(c.projects).map((p) => (
                    <tr key={p.id}>
                      <td>{p.code}</td>
                      <td>
                        <strong>{p.name}</strong>
                        {p.is_funding && <span className="badge"> Förderprojekt</span>}
                        {p.description && <div className="small muted">{p.description}</div>}
                      </td>
                      <td>
                        {p.starts_on || p.ends_on
                          ? `${p.starts_on ? formatDate(p.starts_on) : "…"} – ${p.ends_on ? formatDate(p.ends_on) : "…"}`
                          : "–"}
                      </td>
                      <td>
                        <StatusBadge active={p.active} used={p.used} />
                      </td>
                      {editable && (
                        <td className="actions">
                          <button
                            className="btn small"
                            type="button"
                            onClick={() => setEditing({ kind: "project", value: p })}
                          >
                            Bearbeiten
                          </button>
                          {!p.used && (
                            <button
                              className="btn small danger"
                              type="button"
                              onClick={() => del("project", p)}
                            >
                              Löschen
                            </button>
                          )}
                        </td>
                      )}
                    </tr>
                  ))}
                  {c.projects.length === 0 && (
                    <tr>
                      <td colSpan={editable ? 5 : 4} className="muted">
                        Noch keine Projekte angelegt.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
          <DefaultsSection c={c} editable={editable} />
          {editing && <Editor editing={editing} c={c} onClose={() => setEditing(null)} />}
        </>
      )}
    </>
  );
}

/** Vorgaben für Zahlungen auf Rechnungen (0.5.1, P-4): je Pooleintrag, zzgl. Betrag und Erlös. */
function DefaultsSection({ c, editable }: { c: Classification; editable: boolean }) {
  const rows = useQuery({
    queryKey: ["class-defaults"],
    queryFn: () => api.get<ClassDefaultRow[]>("/accounting/defaults"),
  });
  // Nur aktive Werte, die für Einnahmen taugen
  const options = c.categories
    .filter((cat) => cat.active && cat.direction !== "expense")
    .flatMap((cat) =>
      cat.types
        .filter((t) => t.active && t.direction !== "expense")
        .flatMap((t) =>
          t.purposes
            .filter((p) => p.active)
            .map((p) => ({
              category: cat.id,
              type: t.id,
              purpose: p.id,
              label: `${t.code} ${t.name} · ${p.name}`,
            })),
        ),
    );
  const save = useAction(
    (a: { row: ClassDefaultRow; purpose: string }) => {
      const url = `/accounting/defaults/${a.row.object_type}/${a.row.object_id}`;
      const choice = options.find((o) => o.purpose === a.purpose);
      return api.put<ClassDefaultRow[]>(
        url,
        choice
          ? { category_id: choice.category, type_id: choice.type, purpose_id: choice.purpose }
          : undefined,
      );
    },
    [["class-defaults"]],
  );
  const label = (r: ClassDefaultRow) => `${DEFAULT_OBJECT_LABEL[r.object_type]} „${r.name}“`;
  return (
    <section className="card" aria-labelledby="defaults-head">
      <h2 id="defaults-head">Vorgaben für Rechnungen</h2>
      <p className="muted">
        Wird ein Zahlungseingang einer Rechnung zugeordnet, entstehen daraus die Teilpositionen der Buchung:
        anteilig nach Beitrag und zzgl. Betrag bzw. nach den Positionen einer Rechnung über Erlöse. Ohne
        Vorgabe für den zzgl. Betrag gilt die des Beitrags. Ohne Vorgabe bleibt der Anteil offen.
      </p>
      <ErrorAlert error={rows.error ?? save.error} />
      {rows.isLoading ? (
        <Loading />
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Für</th>
                <th>Kosten-/Erlösart und Verwendung</th>
              </tr>
            </thead>
            <tbody>
              {(rows.data ?? []).map((r) => (
                <tr key={`${r.object_type}-${r.object_id}`}>
                  <td>
                    {label(r)}
                    {!r.active && <span className="badge"> inaktiv</span>}
                  </td>
                  <td>
                    <SelectField
                      label={`Vorgabe für ${label(r)}`}
                      value={r.purpose_id ?? ""}
                      onChange={(v) => save.mutate({ row: r, purpose: v })}
                      options={[
                        {
                          value: "",
                          label: r.object_type === "pool_extra" ? "wie der Beitrag" : "keine Vorgabe",
                        },
                        ...options.map((o) => ({ value: o.purpose, label: o.label })),
                      ]}
                      disabled={!editable || save.isPending}
                    />
                  </td>
                </tr>
              ))}
              {rows.data?.length === 0 && (
                <tr>
                  <td colSpan={2} className="muted">
                    Noch keine Pooleinträge oder Erlöse angelegt.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function StatusBadge({ active, used }: { active: boolean; used: boolean }) {
  return (
    <>
      <span className={`badge ${active ? "ok" : ""}`}>{active ? "aktiv" : "deaktiviert"}</span>
      {used && <div className="small muted">verwendet</div>}
    </>
  );
}

function CategoryRows({
  cat,
  c,
  editable,
  visible,
  onEdit,
  onDelete,
}: {
  cat: Category;
  c: Classification;
  editable: boolean;
  visible: <T extends { active: boolean }>(list: T[]) => T[];
  onEdit: (e: Editing) => void;
  onDelete: (kind: Kind, v: { id: string; code: string; name: string; version: number }) => void;
}) {
  const projectName = (id: string | null) => c.projects.find((p) => p.id === id)?.name;
  return (
    <>
      <tr className="group-row">
        <td>
          <strong>{cat.code}</strong>
        </td>
        <td>
          <strong>{cat.name}</strong>
        </td>
        <td>{DIRECTION_LABEL[cat.direction]}</td>
        <td />
        <td>
          <StatusBadge active={cat.active} used={cat.used} />
        </td>
        {editable && (
          <td className="actions">
            <button
              className="btn small"
              type="button"
              onClick={() => onEdit({ kind: "category", value: cat })}
            >
              Bearbeiten
            </button>
            <button
              className="btn small"
              type="button"
              onClick={() => onEdit({ kind: "type", categoryId: cat.id })}
              aria-label={`Art anlegen in ${cat.name}`}
            >
              Art anlegen
            </button>
            {!cat.used && (
              <button className="btn small danger" type="button" onClick={() => onDelete("category", cat)}>
                Löschen
              </button>
            )}
          </td>
        )}
      </tr>
      {visible(cat.types).map((t) => (
        <TypeRows
          key={t.id}
          t={t}
          c={c}
          editable={editable}
          visible={visible}
          onEdit={onEdit}
          onDelete={onDelete}
          projectName={projectName}
        />
      ))}
    </>
  );
}

function TypeRows({
  t,
  c,
  editable,
  visible,
  onEdit,
  onDelete,
  projectName,
}: {
  t: ClassType;
  c: Classification;
  editable: boolean;
  visible: <T extends { active: boolean }>(list: T[]) => T[];
  onEdit: (e: Editing) => void;
  onDelete: (kind: Kind, v: { id: string; code: string; name: string; version: number }) => void;
  projectName: (id: string | null) => string | undefined;
}) {
  return (
    <>
      <tr>
        <td className="indent-1">{t.code}</td>
        <td className="indent-1">{t.name}</td>
        <td>{DIRECTION_LABEL[t.direction]}</td>
        <td>{t.default_sphere ? c.spheres[t.default_sphere] : "–"}</td>
        <td>
          <StatusBadge active={t.active} used={t.used} />
        </td>
        {editable && (
          <td className="actions">
            <button
              className="btn small"
              type="button"
              onClick={() => onEdit({ kind: "type", value: t, categoryId: t.category_id })}
            >
              Bearbeiten
            </button>
            <button
              className="btn small"
              type="button"
              onClick={() => onEdit({ kind: "purpose", typeId: t.id })}
              aria-label={`Verwendung anlegen in ${t.name}`}
            >
              Verwendung anlegen
            </button>
            {!t.used && (
              <button className="btn small danger" type="button" onClick={() => onDelete("type", t)}>
                Löschen
              </button>
            )}
          </td>
        )}
      </tr>
      {visible(t.purposes).map((p) => (
        <tr key={p.id}>
          <td className="indent-2 small">{p.code}</td>
          <td className="indent-2">
            {p.name}
            {p.project_id && <span className="small muted"> · Projekt {projectName(p.project_id)}</span>}
          </td>
          <td />
          <td />
          <td>
            <StatusBadge active={p.active} used={p.used} />
          </td>
          {editable && (
            <td className="actions">
              <button
                className="btn small"
                type="button"
                onClick={() => onEdit({ kind: "purpose", value: p, typeId: p.type_id })}
              >
                Bearbeiten
              </button>
              {!p.used && (
                <button className="btn small danger" type="button" onClick={() => onDelete("purpose", p)}>
                  Löschen
                </button>
              )}
            </td>
          )}
        </tr>
      ))}
    </>
  );
}

interface Form {
  code: string;
  name: string;
  direction: string;
  default_sphere: string;
  category_id: string;
  type_id: string;
  project_id: string;
  is_funding: boolean;
  starts_on: string;
  ends_on: string;
  valid_from: string;
  valid_to: string;
  description: string;
  sort_order: string;
  active: boolean;
}

function initial(e: Editing, c: Classification): Form {
  const v = e.value as (Category & ClassType & Purpose & Project) | undefined;
  const parentCat = e.kind === "type" ? c.categories.find((x) => x.id === e.categoryId) : undefined;
  return {
    code: v?.code ?? "",
    name: v?.name ?? "",
    direction: v?.direction ?? (parentCat && parentCat.direction !== "both" ? parentCat.direction : ""),
    default_sphere: v?.default_sphere ?? "",
    category_id: e.kind === "type" ? e.categoryId : "",
    type_id: e.kind === "purpose" ? e.typeId : "",
    project_id: v?.project_id ?? "",
    is_funding: v?.is_funding ?? false,
    starts_on: v?.starts_on ?? "",
    ends_on: v?.ends_on ?? "",
    valid_from: v?.valid_from ?? "",
    valid_to: v?.valid_to ?? "",
    description: v?.description ?? "",
    sort_order: String(v?.sort_order ?? 0),
    active: v?.active ?? true,
  };
}

function Editor({ editing, c, onClose }: { editing: Editing; c: Classification; onClose: () => void }) {
  const [form, setForm] = useState<Form>(() => initial(editing, c));
  const set =
    <K extends keyof Form>(k: K) =>
    (v: Form[K]) =>
      setForm((f) => ({ ...f, [k]: v }));
  const kind = editing.kind;
  const value = editing.value;
  const save = useAction(
    (body: Record<string, unknown>) =>
      value
        ? api.put<Classification>(`/accounting/${ENDPOINT[kind]}/${value.id}`, {
            ...body,
            version: value.version,
          })
        : api.post<Classification>(`/accounting/${ENDPOINT[kind]}`, body),
    INVALIDATE,
  );
  const err = (k: string) => fieldError(save.error, k);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const base = {
      code: form.code,
      name: form.name,
      sort_order: Number(form.sort_order) || 0,
      active: form.active,
    };
    const validity = { valid_from: form.valid_from || null, valid_to: form.valid_to || null };
    let body: Record<string, unknown>;
    if (kind === "category") body = { ...base, ...validity, direction: form.direction };
    else if (kind === "type")
      body = {
        ...base,
        ...validity,
        category_id: form.category_id,
        direction: form.direction,
        default_sphere: form.default_sphere || null,
      };
    else if (kind === "purpose")
      body = { ...base, ...validity, type_id: form.type_id, project_id: form.project_id || null };
    else
      body = {
        ...base,
        is_funding: form.is_funding,
        starts_on: form.starts_on || null,
        ends_on: form.ends_on || null,
        description: form.description || null,
      };
    if (await save.mutateAsync(body).catch(() => null)) onClose();
  }

  const directions = (Object.keys(DIRECTION_LABEL) as Direction[]).map((d) => ({
    value: d,
    label: DIRECTION_LABEL[d],
  }));
  const used = value?.used ?? false;
  return (
    <Dialog
      open
      title={value ? `${TITLE[kind]} „${value.name}“ bearbeiten` : `${TITLE[kind]} anlegen`}
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button className="btn primary" type="submit" form="class-form" disabled={save.isPending}>
            Speichern
          </button>
        </>
      }
    >
      <form id="class-form" onSubmit={submit} noValidate>
        <ErrorAlert error={save.error} />
        {used && (
          <Alert kind="info">
            Der Wert ist bereits verwendet. Eine Änderung von Code oder Bezeichnung wird mit dem bisherigen
            Stand protokolliert.
          </Alert>
        )}
        <div className="row">
          <Field
            label="Code"
            value={form.code}
            onChange={(e) => set("code")(e.target.value)}
            error={err("code")}
            required
            maxLength={20}
          />
          <Field
            label="Sortierung"
            value={form.sort_order}
            onChange={(e) => set("sort_order")(e.target.value)}
            error={err("sort_order")}
            inputMode="numeric"
          />
        </div>
        <Field
          label="Bezeichnung"
          value={form.name}
          onChange={(e) => set("name")(e.target.value)}
          error={err("name")}
          required
          maxLength={120}
        />
        {kind === "type" && (
          <SelectField
            label="Kategorie"
            value={form.category_id}
            onChange={set("category_id")}
            options={c.categories.map((x) => ({ value: x.id, label: `${x.code} ${x.name}` }))}
            error={err("category_id")}
            disabled={used}
          />
        )}
        {kind === "purpose" && (
          <SelectField
            label="Projekt (optional)"
            value={form.project_id}
            onChange={set("project_id")}
            options={[
              { value: "", label: "kein Projekt" },
              ...c.projects
                .filter((p) => p.active || p.id === form.project_id)
                .map((p) => ({ value: p.id, label: `${p.code} ${p.name}` })),
            ]}
            error={err("project_id")}
            disabled={used}
            hint="Teilpositionen mit dieser Verwendung erhalten das Projekt automatisch."
          />
        )}
        {(kind === "category" || kind === "type") && (
          <SelectField
            label="Richtung"
            value={form.direction}
            onChange={set("direction")}
            options={[{ value: "", label: "Bitte wählen" }, ...directions]}
            error={err("direction")}
          />
        )}
        {kind === "type" && (
          <SelectField
            label="Steuerlicher Bereich (Vorgabe, optional)"
            value={form.default_sphere}
            onChange={set("default_sphere")}
            options={[
              { value: "", label: "keine Vorgabe" },
              ...Object.entries(c.spheres).map(([v, l]) => ({ value: v, label: l })),
            ]}
            hint="Wird bei neuen Teilpositionen vorgeschlagen und lässt sich dort ändern."
          />
        )}
        {kind === "project" ? (
          <>
            <div className="row">
              <Field
                label="Beginn (optional)"
                type="date"
                value={form.starts_on}
                onChange={(e) => set("starts_on")(e.target.value)}
              />
              <Field
                label="Ende (optional)"
                type="date"
                value={form.ends_on}
                onChange={(e) => set("ends_on")(e.target.value)}
                error={err("ends_on")}
              />
            </div>
            <Field
              label="Beschreibung (optional)"
              value={form.description}
              onChange={(e) => set("description")(e.target.value)}
              maxLength={500}
            />
            <label className="check">
              <input
                type="checkbox"
                checked={form.is_funding}
                onChange={(e) => set("is_funding")(e.target.checked)}
              />
              <span>Förderprojekt (Fördergeber, Budget und Nachweise unter Finanzen → Förderprojekte)</span>
            </label>
          </>
        ) : (
          <div className="row">
            <Field
              label="Gültig ab (optional)"
              type="date"
              value={form.valid_from}
              onChange={(e) => set("valid_from")(e.target.value)}
            />
            <Field
              label="Gültig bis (optional)"
              type="date"
              value={form.valid_to}
              onChange={(e) => set("valid_to")(e.target.value)}
              error={err("valid_to")}
            />
          </div>
        )}
        <label className="check">
          <input type="checkbox" checked={form.active} onChange={(e) => set("active")(e.target.checked)} />
          <span>Aktiv (für neue Teilpositionen auswählbar)</span>
        </label>
      </form>
    </Dialog>
  );
}
