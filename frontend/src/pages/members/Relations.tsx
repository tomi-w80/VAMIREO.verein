// Gruppen, Haushalte, gesetzliche Vertretung, Ehrungen und Jubiläen (0.7.5, V-M-04, Entscheidungen I-1 bis I-8).
// Reiter in der Mitgliedsmaske und die Stammdatenseiten „Gruppen“ und „Ehrungen“.
import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api/client";
import { useAction } from "../../api/hooks";
import {
  fullName,
  HOUSEHOLD_ROLES,
  type ContactGroup,
  type Guardian,
  type Guardianship,
  type HonorType,
  type Honors,
  type Household,
  type HouseholdRole,
  type JubileeSettings,
  type MemberGroup,
  type MemberList,
  type MemberMeta,
} from "../../api/members";
import { formatDate } from "../../components/format";
import {
  Alert,
  Dialog,
  ErrorAlert,
  Field,
  Loading,
  SelectField,
  TextArea,
  fieldError,
  useConfirm,
} from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

const period = (from: string | null, to: string | null) =>
  !from && !to ? "unbefristet" : `${from ? formatDate(from) : "…"} bis ${to ? formatDate(to) : "…"}`;

const ROLE_OPTIONS = (Object.keys(HOUSEHOLD_ROLES) as HouseholdRole[]).map((r) => ({
  value: r,
  label: HOUSEHOLD_ROLES[r],
}));

export const useMemberGroups = () =>
  useQuery({ queryKey: ["member-groups"], queryFn: () => api.get<MemberGroup[]>("/member-groups") });

export const useHonorTypes = () =>
  useQuery({ queryKey: ["honor-types"], queryFn: () => api.get<HonorType[]>("/honor-types") });

/** Kontakt suchen (Name oder Nummer); ruft onPick mit Kennung und Anzeigename auf. */
export function ContactSearch({
  label,
  exclude = [],
  onPick,
  error,
}: {
  label: string;
  exclude?: string[];
  onPick: (id: string, label: string) => void;
  error?: string;
}) {
  const [q, setQ] = useState("");
  const search = useQuery({
    queryKey: ["contact-search", q],
    queryFn: () => api.get<MemberList>(`/members?scope=all&page_size=10&q=${encodeURIComponent(q.trim())}`),
    enabled: q.trim().length >= 2,
  });
  const options = (search.data?.items ?? []).filter((c) => !exclude.includes(c.id));
  return (
    <div>
      <Field label={label} value={q} onChange={(e) => setQ(e.target.value)} error={error} />
      {q.trim().length >= 2 && search.data && options.length === 0 && (
        <p className="muted small">Kein passender Kontakt gefunden.</p>
      )}
      {options.length > 0 && (
        <ul className="small">
          {options.map((c) => {
            const name = `${fullName(c)}${c.number ? ` (${c.number})` : ""}`;
            return (
              <li key={c.id}>
                <button
                  className="btn small link"
                  type="button"
                  onClick={() => {
                    onPick(c.id, name);
                    setQ("");
                  }}
                >
                  {name}
                  {c.city ? `, ${c.city}` : ""}
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------------- Gruppen am Kontakt

export function ContactGroups({
  contactId,
  meta,
  readOnly,
}: {
  contactId: string;
  meta?: MemberMeta;
  readOnly: boolean;
}) {
  const key = ["contact-groups", contactId];
  const items = useQuery({
    queryKey: key,
    queryFn: () => api.get<ContactGroup[]>(`/members/${contactId}/groups`),
  });
  const [editing, setEditing] = useState<ContactGroup | "new" | null>(null);
  const { confirm, element } = useConfirm();
  const invalidate = [key, ["members"], ["member-history", contactId], ["member-groups"]];
  const remove = useAction(
    (cg: ContactGroup) => api.del(`/members/${contactId}/groups/${cg.id}?version=${cg.version}`),
    invalidate,
  );
  const editable = !readOnly && !!meta?.can_write;
  return (
    <section className="card" aria-labelledby="cg-title">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <h2 id="cg-title" className="h4">
          Gruppen und Abteilungen
        </h2>
        {editable && (
          <button className="btn" type="button" onClick={() => setEditing("new")}>
            Gruppe zuordnen
          </button>
        )}
      </div>
      <p className="muted small">
        Mehrere Gruppen gleichzeitig sind möglich. Verlässt die Person eine Gruppe, tragen Sie „bis“ ein; der
        Eintrag bleibt als Verlauf sichtbar. „Entfernen“ ist nur für irrtümliche Einträge gedacht.
      </p>
      <ErrorAlert error={items.error ?? remove.error} />
      {items.isLoading ? (
        <Loading />
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Gruppe</th>
                <th>Zeitraum</th>
                <th>Stand</th>
                {editable && <th>Aktionen</th>}
              </tr>
            </thead>
            <tbody>
              {(items.data ?? []).map((cg) => (
                <tr key={cg.id}>
                  <td>{cg.path}</td>
                  <td>{period(cg.valid_from, cg.valid_to)}</td>
                  <td>
                    <span className={`badge ${cg.current ? "ok" : ""}`}>
                      {cg.current ? "aktuell" : "nicht aktuell"}
                    </span>
                  </td>
                  {editable && (
                    <td className="actions">
                      <button className="btn small" type="button" onClick={() => setEditing(cg)}>
                        Bearbeiten
                      </button>
                      <button
                        className="btn small danger"
                        type="button"
                        onClick={async () => {
                          if (
                            await confirm(
                              `Gruppe „${cg.name}“ entfernen? Der Eintrag bleibt in der Historie.`,
                            )
                          )
                            remove.mutate(cg);
                        }}
                      >
                        Entfernen
                      </button>
                    </td>
                  )}
                </tr>
              ))}
              {items.data?.length === 0 && (
                <tr>
                  <td colSpan={editable ? 4 : 3} className="muted">
                    Keiner Gruppe zugeordnet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
      {editing && (
        <ContactGroupDialog
          contactId={contactId}
          item={editing === "new" ? null : editing}
          invalidate={invalidate}
          onClose={() => setEditing(null)}
        />
      )}
      {element}
    </section>
  );
}

function ContactGroupDialog({
  contactId,
  item,
  invalidate,
  onClose,
}: {
  contactId: string;
  item: ContactGroup | null;
  invalidate: string[][];
  onClose: () => void;
}) {
  const groups = useMemberGroups();
  const [form, setForm] = useState({
    group_id: item?.group_id ?? "",
    valid_from: item?.valid_from ?? "",
    valid_to: item?.valid_to ?? "",
  });
  const save = useAction((body: Record<string, unknown>) => {
    const url = `/members/${contactId}/groups`;
    return item ? api.put(`${url}/${item.id}`, { ...body, version: item.version }) : api.post(url, body);
  }, invalidate);
  async function submit(e: FormEvent) {
    e.preventDefault();
    const body = {
      group_id: form.group_id || null,
      valid_from: form.valid_from || null,
      valid_to: form.valid_to || null,
    };
    if (await save.mutateAsync(body).catch(() => null)) onClose();
  }
  const err = (k: string) => fieldError(save.error, k);
  const options = (groups.data ?? []).filter((g) => g.active || g.id === item?.group_id);
  return (
    <Dialog
      open
      title={item ? `Gruppe „${item.name}“ bearbeiten` : "Gruppe zuordnen"}
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button className="btn primary" type="submit" form="cg-form" disabled={save.isPending}>
            Speichern
          </button>
        </>
      }
    >
      <form id="cg-form" onSubmit={submit} noValidate>
        <ErrorAlert error={save.error ?? groups.error} />
        {groups.data?.length === 0 && (
          <Alert kind="info">
            Es sind noch keine Gruppen angelegt. Die Liste pflegen Sie unter Mitglieder → Gruppen.
          </Alert>
        )}
        <SelectField
          label="Gruppe"
          value={form.group_id}
          onChange={(v) => setForm({ ...form, group_id: v })}
          error={err("group_id")}
          required
          options={[
            { value: "", label: "Bitte wählen" },
            ...options.map((g) => ({ value: g.id, label: g.active ? g.path : `${g.path} (deaktiviert)` })),
          ]}
        />
        <div className="row">
          <Field
            label="Von (optional)"
            type="date"
            value={form.valid_from}
            onChange={(e) => setForm({ ...form, valid_from: e.target.value })}
            error={err("valid_from")}
          />
          <Field
            label="Bis (optional)"
            type="date"
            hint="Einschließlich dieses Tages"
            value={form.valid_to}
            onChange={(e) => setForm({ ...form, valid_to: e.target.value })}
            error={err("valid_to")}
          />
        </div>
      </form>
    </Dialog>
  );
}

// ---------------------------------------------------------------------------------- Haushalt des Kontakts

export function ContactHousehold({
  contactId,
  contactLabel,
  meta,
  readOnly,
}: {
  contactId: string;
  contactLabel: string;
  meta?: MemberMeta;
  readOnly: boolean;
}) {
  const key = ["contact-household", contactId];
  const household = useQuery({
    queryKey: key,
    queryFn: () => api.get<Household | null>(`/members/${contactId}/household`),
  });
  const invalidate = [key, ["members"], ["member-history", contactId], ["households"]];
  const [dialog, setDialog] = useState<"create" | "join" | "rename" | "add" | null>(null);
  const { confirm, element } = useConfirm();
  const h = household.data ?? null;
  const editable = !readOnly && !!meta?.can_write;
  const changeRole = useAction(
    (a: { id: string; role: HouseholdRole }) =>
      api.put(`/households/${h?.id}/members/${a.id}`, { role: a.role, version: h?.version }),
    invalidate,
  );
  const removeMember = useAction(
    (id: string) => api.del(`/households/${h?.id}/members/${id}?version=${h?.version}`),
    invalidate,
  );
  return (
    <section className="card" aria-labelledby="hh-title">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <h2 id="hh-title" className="h4">
          Haushalt{h ? `: ${h.name}` : ""}
        </h2>
        {editable && !h && (
          <div className="row">
            <button className="btn" type="button" onClick={() => setDialog("create")}>
              Neuen Haushalt anlegen
            </button>
            <button className="btn" type="button" onClick={() => setDialog("join")}>
              Bestehendem Haushalt zuordnen
            </button>
          </div>
        )}
        {editable && h && (
          <div className="row">
            <button className="btn" type="button" onClick={() => setDialog("add")}>
              Person hinzufügen
            </button>
            <button className="btn" type="button" onClick={() => setDialog("rename")}>
              Umbenennen
            </button>
          </div>
        )}
      </div>
      <p className="muted small">
        Ein Haushalt fasst Personen ausdrücklich zusammen, z. B. eine Familie. Er wird nie aus Nachnamen oder
        Anschrift abgeleitet. Ein Kontakt gehört höchstens einem Haushalt an; Beiträge bleiben je Person.
        Rundschreiben können nur einen Brief je Haushalt erzeugen.
      </p>
      <ErrorAlert error={household.error ?? changeRole.error ?? removeMember.error} />
      {household.isLoading ? (
        <Loading />
      ) : !h ? (
        <p className="muted">Keinem Haushalt zugeordnet.</p>
      ) : (
        <>
          {h.note && <p className="small">{h.note}</p>}
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Person</th>
                  <th>Rolle</th>
                  {editable && <th>Aktionen</th>}
                </tr>
              </thead>
              <tbody>
                {h.members.map((m) => (
                  <tr key={m.id}>
                    <td>
                      {m.contact_id === contactId ? (
                        <strong>{m.label}</strong>
                      ) : (
                        <Link to={`/mitglieder/${m.contact_id}`}>{m.label}</Link>
                      )}
                      {!m.is_member && <span className="muted small"> (kein Mitglied)</span>}
                    </td>
                    <td>
                      {editable ? (
                        <select
                          aria-label={`Rolle von ${m.label}`}
                          value={m.role}
                          disabled={changeRole.isPending}
                          onChange={(e) =>
                            changeRole.mutate({ id: m.id, role: e.target.value as HouseholdRole })
                          }
                        >
                          {ROLE_OPTIONS.map((o) => (
                            <option key={o.value} value={o.value}>
                              {o.label}
                            </option>
                          ))}
                        </select>
                      ) : (
                        m.role_label
                      )}
                    </td>
                    {editable && (
                      <td className="actions">
                        <button
                          className="btn small danger"
                          type="button"
                          onClick={async () => {
                            const last = h.members.length === 1;
                            if (
                              await confirm(
                                last
                                  ? `${m.label} aus dem Haushalt entfernen? Der Haushalt hat dann keine Personen mehr und wird aufgelöst.`
                                  : `${m.label} aus dem Haushalt „${h.name}“ entfernen?`,
                              )
                            )
                              removeMember.mutate(m.id);
                          }}
                        >
                          Entfernen
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      {dialog === "create" && (
        <HouseholdCreateDialog
          contactId={contactId}
          contactLabel={contactLabel}
          invalidate={invalidate}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog === "join" && (
        <HouseholdJoinDialog contactId={contactId} invalidate={invalidate} onClose={() => setDialog(null)} />
      )}
      {dialog === "rename" && h && (
        <HouseholdRenameDialog household={h} invalidate={invalidate} onClose={() => setDialog(null)} />
      )}
      {dialog === "add" && h && (
        <HouseholdAddDialog household={h} invalidate={invalidate} onClose={() => setDialog(null)} />
      )}
      {element}
    </section>
  );
}

function DialogFooter({ form, pending, onClose }: { form: string; pending: boolean; onClose: () => void }) {
  return (
    <>
      <button className="btn" type="button" onClick={onClose}>
        Abbrechen
      </button>
      <button className="btn primary" type="submit" form={form} disabled={pending}>
        Speichern
      </button>
    </>
  );
}

function HouseholdCreateDialog({
  contactId,
  contactLabel,
  invalidate,
  onClose,
}: {
  contactId: string;
  contactLabel: string;
  invalidate: string[][];
  onClose: () => void;
}) {
  const [form, setForm] = useState({ name: "", note: "", role: "parent" as HouseholdRole });
  const save = useAction((body: Record<string, unknown>) => api.post("/households", body), invalidate);
  async function submit(e: FormEvent) {
    e.preventDefault();
    const body = {
      name: form.name,
      note: form.note || null,
      member: { contact_id: contactId, role: form.role },
    };
    if (await save.mutateAsync(body).catch(() => null)) onClose();
  }
  const err = (k: string) => fieldError(save.error, k);
  return (
    <Dialog
      open
      title="Neuen Haushalt anlegen"
      onClose={onClose}
      footer={<DialogFooter form="hh-create" pending={save.isPending} onClose={onClose} />}
    >
      <form id="hh-create" onSubmit={submit} noValidate>
        <ErrorAlert error={save.error} />
        <Field
          label="Bezeichnung"
          hint="z. B. Familie Beispiel"
          value={form.name}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
          error={err("name")}
          required
          maxLength={200}
        />
        <SelectField
          label={`Rolle von ${contactLabel}`}
          value={form.role}
          onChange={(v) => setForm({ ...form, role: v as HouseholdRole })}
          options={ROLE_OPTIONS}
        />
        <TextArea
          label="Bemerkung (optional)"
          value={form.note}
          onChange={(v) => setForm({ ...form, note: v })}
          error={err("note")}
          maxLength={500}
        />
      </form>
    </Dialog>
  );
}

function HouseholdJoinDialog({
  contactId,
  invalidate,
  onClose,
}: {
  contactId: string;
  invalidate: string[][];
  onClose: () => void;
}) {
  const [q, setQ] = useState("");
  const [picked, setPicked] = useState<Household | null>(null);
  const [role, setRole] = useState<HouseholdRole>("child");
  const found = useQuery({
    queryKey: ["households", q],
    queryFn: () => api.get<Household[]>(`/households?q=${encodeURIComponent(q.trim())}`),
    enabled: q.trim().length >= 2,
  });
  const save = useAction(
    (h: Household) =>
      api.post(`/households/${h.id}/members`, { contact_id: contactId, role, version: h.version }),
    invalidate,
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (picked && (await save.mutateAsync(picked).catch(() => null))) onClose();
  }
  return (
    <Dialog
      open
      title="Bestehendem Haushalt zuordnen"
      onClose={onClose}
      footer={<DialogFooter form="hh-join" pending={save.isPending || !picked} onClose={onClose} />}
    >
      <form id="hh-join" onSubmit={submit} noValidate>
        <ErrorAlert error={save.error ?? found.error} />
        {picked ? (
          <p>
            Haushalt: <strong>{picked.name}</strong> ({picked.members.map((m) => m.label).join(", ")}){" "}
            <button className="btn small link" type="button" onClick={() => setPicked(null)}>
              anderen wählen
            </button>
          </p>
        ) : (
          <>
            <Field
              label="Haushalt suchen (Bezeichnung oder Name einer Person)"
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
            {found.data && found.data.length === 0 && <p className="muted small">Kein Haushalt gefunden.</p>}
            <ul className="small">
              {(found.data ?? []).map((h) => (
                <li key={h.id}>
                  <button className="btn small link" type="button" onClick={() => setPicked(h)}>
                    {h.name}: {h.members.map((m) => m.label).join(", ")}
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}
        <SelectField
          label="Rolle im Haushalt"
          value={role}
          onChange={(v) => setRole(v as HouseholdRole)}
          options={ROLE_OPTIONS}
          error={fieldError(save.error, "contact_id")}
        />
      </form>
    </Dialog>
  );
}

function HouseholdRenameDialog({
  household,
  invalidate,
  onClose,
}: {
  household: Household;
  invalidate: string[][];
  onClose: () => void;
}) {
  const [form, setForm] = useState({ name: household.name, note: household.note ?? "" });
  const save = useAction(
    (body: Record<string, unknown>) => api.put(`/households/${household.id}`, body),
    invalidate,
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    const body = { name: form.name, note: form.note || null, version: household.version };
    if (await save.mutateAsync(body).catch(() => null)) onClose();
  }
  const err = (k: string) => fieldError(save.error, k);
  return (
    <Dialog
      open
      title={`Haushalt „${household.name}“ bearbeiten`}
      onClose={onClose}
      footer={<DialogFooter form="hh-rename" pending={save.isPending} onClose={onClose} />}
    >
      <form id="hh-rename" onSubmit={submit} noValidate>
        <ErrorAlert error={save.error} />
        <Field
          label="Bezeichnung"
          value={form.name}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
          error={err("name")}
          required
          maxLength={200}
        />
        <TextArea
          label="Bemerkung (optional)"
          value={form.note}
          onChange={(v) => setForm({ ...form, note: v })}
          error={err("note")}
          maxLength={500}
        />
      </form>
    </Dialog>
  );
}

function HouseholdAddDialog({
  household,
  invalidate,
  onClose,
}: {
  household: Household;
  invalidate: string[][];
  onClose: () => void;
}) {
  const [picked, setPicked] = useState<{ id: string; label: string } | null>(null);
  const [role, setRole] = useState<HouseholdRole>("child");
  const save = useAction(
    (id: string) =>
      api.post(`/households/${household.id}/members`, { contact_id: id, role, version: household.version }),
    [...invalidate, ["contact-household"]],
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (picked && (await save.mutateAsync(picked.id).catch(() => null))) onClose();
  }
  return (
    <Dialog
      open
      title={`Person zum Haushalt „${household.name}“ hinzufügen`}
      onClose={onClose}
      footer={<DialogFooter form="hh-add" pending={save.isPending || !picked} onClose={onClose} />}
    >
      <form id="hh-add" onSubmit={submit} noValidate>
        <ErrorAlert error={save.error} />
        {picked ? (
          <p>
            Person: <strong>{picked.label}</strong>{" "}
            <button className="btn small link" type="button" onClick={() => setPicked(null)}>
              andere wählen
            </button>
          </p>
        ) : (
          <ContactSearch
            label="Kontakt suchen (Name oder Nummer)"
            exclude={household.members.map((m) => m.contact_id)}
            onPick={(id, label) => setPicked({ id, label })}
            error={fieldError(save.error, "contact_id")}
          />
        )}
        <SelectField
          label="Rolle im Haushalt"
          value={role}
          onChange={(v) => setRole(v as HouseholdRole)}
          options={ROLE_OPTIONS}
        />
      </form>
    </Dialog>
  );
}

// ------------------------------------------------------------------------------- Gesetzliche Vertretung

/** Alter in vollen Jahren an einem Tag (ISO-Datumsangaben, Kalender wie in Berlin). */
export function ageOn(birth: string, day: string): number {
  const [by = 0, bm = 0, bd = 0] = birth.split("-").map(Number);
  const [y = 0, mo = 0, d = 0] = day.split("-").map(Number);
  return y - by - (mo < bm || (mo === bm && d < bd) ? 1 : 0);
}

const berlinToday = () => new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Berlin" }).format(new Date());

/** Hinweis in der Mitgliedsmaske: minderjährig ohne eingetragene gesetzliche Vertretung (I-4). */
export function MinorGuardianHint({
  contactId,
  kind,
  birthDate,
  onOpen,
}: {
  contactId: string;
  kind: string;
  birthDate: string | null;
  onOpen: () => void;
}) {
  const minor = kind === "person" && !!birthDate && ageOn(birthDate, berlinToday()) < 18;
  const data = useQuery({
    queryKey: ["contact-guardians", contactId],
    queryFn: () => api.get<Guardianship>(`/members/${contactId}/guardians`),
    enabled: minor,
  });
  if (!minor || !data.data?.missing) return null;
  return (
    <Alert kind="warn">
      Die Person ist minderjährig, aber es ist keine gesetzliche Vertretung eingetragen.{" "}
      <button className="btn small link" type="button" onClick={onOpen}>
        Familie &amp; Vertretung öffnen
      </button>
    </Alert>
  );
}

export function ContactGuardians({
  contactId,
  meta,
  readOnly,
}: {
  contactId: string;
  meta?: MemberMeta;
  readOnly: boolean;
}) {
  const key = ["contact-guardians", contactId];
  const data = useQuery({
    queryKey: key,
    queryFn: () => api.get<Guardianship>(`/members/${contactId}/guardians`),
  });
  const invalidate = [key, ["members"], ["member", contactId], ["member-history", contactId]];
  const [editing, setEditing] = useState<Guardian | "new" | null>(null);
  const { confirm, element } = useConfirm();
  const remove = useAction(
    (g: Guardian) => api.del(`/members/${contactId}/guardians/${g.id}?version=${g.version}`),
    invalidate,
  );
  const [consent, setConsent] = useState<string | null>(null);
  const saveConsent = useAction(
    (v: string) =>
      api.put(`/members/${contactId}/guardian-consent`, {
        consent_on: v || null,
        version: data.data?.contact_version,
      }),
    invalidate,
  );
  const editable = !readOnly && !!meta?.can_write;
  const g = data.data;
  const consentValue = consent ?? g?.consent_on ?? "";
  return (
    <section className="card" aria-labelledby="gd-title">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <h2 id="gd-title" className="h4">
          Gesetzliche Vertretung
        </h2>
        {editable && g && g.guardians.length < 2 && (
          <button className="btn" type="button" onClick={() => setEditing("new")}>
            Vertretung eintragen
          </button>
        )}
      </div>
      <p className="muted small">
        Für minderjährige Mitglieder bis zu zwei Vertretungen: ein vorhandener Kontakt oder frei erfasste
        Angaben. Bei Aufnahme über das Mitgliederportal wird die Vertretung aus dem Antrag übernommen.
      </p>
      <ErrorAlert error={data.error ?? remove.error ?? saveConsent.error} />
      {data.isLoading || !g ? (
        <Loading />
      ) : (
        <>
          {g.missing && (
            <Alert kind="warn">
              Die Person ist minderjährig, aber es ist keine gesetzliche Vertretung eingetragen.
            </Alert>
          )}
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Beziehung</th>
                  <th>Erreichbarkeit</th>
                  {editable && <th>Aktionen</th>}
                </tr>
              </thead>
              <tbody>
                {g.guardians.map((x) => (
                  <tr key={x.id}>
                    <td>
                      {x.guardian_contact_id ? (
                        <Link to={`/mitglieder/${x.guardian_contact_id}`}>{x.label}</Link>
                      ) : (
                        x.label
                      )}
                    </td>
                    <td>{x.relation ?? ""}</td>
                    <td className="small">
                      {x.guardian_contact_id
                        ? "Angaben des Kontakts"
                        : [x.street, [x.postal_code, x.city].filter(Boolean).join(" "), x.email, x.phone]
                            .filter(Boolean)
                            .join(", ")}
                    </td>
                    {editable && (
                      <td className="actions">
                        <button className="btn small" type="button" onClick={() => setEditing(x)}>
                          Bearbeiten
                        </button>
                        <button
                          className="btn small danger"
                          type="button"
                          onClick={async () => {
                            if (await confirm(`Vertretung „${x.label}“ entfernen?`)) remove.mutate(x);
                          }}
                        >
                          Entfernen
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
                {g.guardians.length === 0 && (
                  <tr>
                    <td colSpan={editable ? 4 : 3} className="muted">
                      Keine Vertretung eingetragen.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          {editable ? (
            <form
              className="row"
              onSubmit={(e) => {
                e.preventDefault();
                saveConsent.mutate(consentValue, { onSuccess: () => setConsent(null) });
              }}
            >
              <Field
                label="Zustimmung zur Mitgliedschaft erteilt am"
                type="date"
                value={consentValue}
                onChange={(e) => setConsent(e.target.value)}
                error={fieldError(saveConsent.error, "consent_on")}
              />
              <button
                className="btn"
                type="submit"
                disabled={saveConsent.isPending || consentValue === (g.consent_on ?? "")}
              >
                Zustimmung speichern
              </button>
            </form>
          ) : (
            <p className="small">
              Zustimmung zur Mitgliedschaft: {g.consent_on ? formatDate(g.consent_on) : "nicht eingetragen"}
            </p>
          )}
          {g.wards.length > 0 && (
            <p className="small">
              Gesetzliche Vertretung für:{" "}
              {g.wards.map((w, i) => (
                <span key={w.contact_id}>
                  {i > 0 && ", "}
                  <Link to={`/mitglieder/${w.contact_id}`}>{w.label}</Link>
                </span>
              ))}
            </p>
          )}
        </>
      )}
      {editing && (
        <GuardianDialog
          contactId={contactId}
          item={editing === "new" ? null : editing}
          invalidate={invalidate}
          onClose={() => setEditing(null)}
        />
      )}
      {element}
    </section>
  );
}

function GuardianDialog({
  contactId,
  item,
  invalidate,
  onClose,
}: {
  contactId: string;
  item: Guardian | null;
  invalidate: string[][];
  onClose: () => void;
}) {
  const [linked, setLinked] = useState<{ id: string; label: string } | null>(
    item?.guardian_contact_id ? { id: item.guardian_contact_id, label: item.label } : null,
  );
  const [mode, setMode] = useState<"linked" | "free">(item && !item.guardian_contact_id ? "free" : "linked");
  const [form, setForm] = useState({
    relation: item?.relation ?? "",
    name: item?.name ?? "",
    street: item?.street ?? "",
    postal_code: item?.postal_code ?? "",
    city: item?.city ?? "",
    email: item?.email ?? "",
    phone: item?.phone ?? "",
  });
  const save = useAction((body: Record<string, unknown>) => {
    const url = `/members/${contactId}/guardians`;
    return item ? api.put(`${url}/${item.id}`, { ...body, version: item.version }) : api.post(url, body);
  }, invalidate);
  async function submit(e: FormEvent) {
    e.preventDefault();
    const free = mode === "free";
    const body = {
      guardian_contact_id: free ? null : (linked?.id ?? null),
      relation: form.relation || null,
      name: free ? form.name || null : null,
      street: free ? form.street || null : null,
      postal_code: free ? form.postal_code || null : null,
      city: free ? form.city || null : null,
      email: free ? form.email || null : null,
      phone: free ? form.phone || null : null,
    };
    if (await save.mutateAsync(body).catch(() => null)) onClose();
  }
  const err = (k: string) => fieldError(save.error, k);
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm({ ...form, [k]: e.target.value });
  return (
    <Dialog
      open
      title={item ? "Vertretung bearbeiten" : "Vertretung eintragen"}
      onClose={onClose}
      footer={<DialogFooter form="gd-form" pending={save.isPending} onClose={onClose} />}
    >
      <form id="gd-form" onSubmit={submit} noValidate>
        <ErrorAlert error={save.error} />
        <fieldset className="field">
          <legend>Angaben</legend>
          <label className="check">
            <input type="radio" checked={mode === "linked"} onChange={() => setMode("linked")} />
            <span>Vorhandener Kontakt (z. B. ein Elternteil, das selbst Mitglied ist)</span>
          </label>
          <label className="check">
            <input type="radio" checked={mode === "free"} onChange={() => setMode("free")} />
            <span>Frei erfassen</span>
          </label>
        </fieldset>
        {mode === "linked" ? (
          linked ? (
            <p>
              Kontakt: <strong>{linked.label}</strong>{" "}
              <button className="btn small link" type="button" onClick={() => setLinked(null)}>
                anderen wählen
              </button>
            </p>
          ) : (
            <ContactSearch
              label="Kontakt suchen (Name oder Nummer)"
              exclude={[contactId]}
              onPick={(id, label) => setLinked({ id, label })}
              error={err("guardian_contact_id") ?? err("name")}
            />
          )
        ) : (
          <>
            <Field
              label="Name"
              value={form.name}
              onChange={set("name")}
              error={err("name")}
              required
              maxLength={300}
            />
            <Field
              label="Straße"
              value={form.street}
              onChange={set("street")}
              error={err("street")}
              maxLength={300}
            />
            <div className="row">
              <Field label="PLZ" value={form.postal_code} onChange={set("postal_code")} maxLength={20} />
              <Field label="Ort" value={form.city} onChange={set("city")} maxLength={200} />
            </div>
            <div className="row">
              <Field
                label="E-Mail"
                type="email"
                value={form.email}
                onChange={set("email")}
                error={err("email")}
              />
              <Field label="Telefon" value={form.phone} onChange={set("phone")} maxLength={100} />
            </div>
          </>
        )}
        <Field
          label="Beziehung (optional)"
          hint="z. B. Mutter, Vater, Vormund"
          value={form.relation}
          onChange={set("relation")}
          maxLength={50}
        />
      </form>
    </Dialog>
  );
}

// ---------------------------------------------------------------------------------- Ehrungen am Kontakt

export function ContactHonors({
  contactId,
  meta,
  readOnly,
}: {
  contactId: string;
  meta?: MemberMeta;
  readOnly: boolean;
}) {
  const key = ["contact-honors", contactId];
  const data = useQuery({ queryKey: key, queryFn: () => api.get<Honors>(`/members/${contactId}/honors`) });
  const invalidate = [
    key,
    ["members"],
    ["member", contactId],
    ["member-history", contactId],
    ["honor-types"],
  ];
  const [editing, setEditing] = useState<Honors["honors"][number] | "new" | null>(null);
  const { confirm, element } = useConfirm();
  const remove = useAction(
    (h: Honors["honors"][number]) => api.del(`/members/${contactId}/honors/${h.id}?version=${h.version}`),
    invalidate,
  );
  const [credited, setCredited] = useState<string | null>(null);
  const saveCredited = useAction(
    (v: string) =>
      api.put(`/members/${contactId}/credited-entry`, {
        credited_entry_date: v || null,
        version: data.data?.contact_version,
      }),
    invalidate,
  );
  const editable = !readOnly && !!meta?.can_write;
  const d = data.data;
  const creditedValue = credited ?? d?.credited_entry_date ?? "";
  return (
    <section className="card" aria-labelledby="hn-title">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <h2 id="hn-title" className="h4">
          Ehrungen
        </h2>
        {editable && (
          <button className="btn" type="button" onClick={() => setEditing("new")}>
            Ehrung eintragen
          </button>
        )}
      </div>
      <ErrorAlert error={data.error ?? remove.error ?? saveCredited.error} />
      {data.isLoading || !d ? (
        <Loading />
      ) : (
        <>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Ehrung</th>
                  <th>Verliehen am</th>
                  <th>Bemerkung</th>
                  {editable && <th>Aktionen</th>}
                </tr>
              </thead>
              <tbody>
                {d.honors.map((h) => (
                  <tr key={h.id}>
                    <td>{h.honor_type_name}</td>
                    <td>{formatDate(h.awarded_on)}</td>
                    <td>{h.note ?? ""}</td>
                    {editable && (
                      <td className="actions">
                        <button className="btn small" type="button" onClick={() => setEditing(h)}>
                          Bearbeiten
                        </button>
                        <button
                          className="btn small danger"
                          type="button"
                          onClick={async () => {
                            if (
                              await confirm(
                                `Ehrung „${h.honor_type_name}“ entfernen? Der Eintrag bleibt in der Historie.`,
                              )
                            )
                              remove.mutate(h);
                          }}
                        >
                          Entfernen
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
                {d.honors.length === 0 && (
                  <tr>
                    <td colSpan={editable ? 4 : 3} className="muted">
                      Keine Ehrungen eingetragen.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          <h3 className="h5">Mitgliedsjubiläum</h3>
          <p className="small">
            Eintritt: {d.entry_date ? formatDate(d.entry_date) : "nicht eingetragen"}. Grundlage für Jubiläen:{" "}
            {d.membership_start ? formatDate(d.membership_start) : "–"}
            {d.credited_entry_date ? " (anrechenbares Eintrittsdatum)" : ""}.
          </p>
          {editable && (
            <form
              className="row"
              onSubmit={(e) => {
                e.preventDefault();
                saveCredited.mutate(creditedValue, { onSuccess: () => setCredited(null) });
              }}
            >
              <Field
                label="Anrechenbares Eintrittsdatum (optional)"
                hint="z. B. bei Wiedereintritt: frühere Mitgliedszeit wird mitgezählt"
                type="date"
                value={creditedValue}
                onChange={(e) => setCredited(e.target.value)}
                error={fieldError(saveCredited.error, "credited_entry_date")}
              />
              <button
                className="btn"
                type="submit"
                disabled={saveCredited.isPending || creditedValue === (d.credited_entry_date ?? "")}
              >
                Datum speichern
              </button>
            </form>
          )}
        </>
      )}
      {editing && (
        <HonorDialog
          contactId={contactId}
          item={editing === "new" ? null : editing}
          invalidate={invalidate}
          onClose={() => setEditing(null)}
        />
      )}
      {element}
    </section>
  );
}

function HonorDialog({
  contactId,
  item,
  invalidate,
  onClose,
}: {
  contactId: string;
  item: Honors["honors"][number] | null;
  invalidate: string[][];
  onClose: () => void;
}) {
  const types = useHonorTypes();
  const [form, setForm] = useState({
    honor_type_id: item?.honor_type_id ?? "",
    awarded_on: item?.awarded_on ?? "",
    note: item?.note ?? "",
  });
  const save = useAction((body: Record<string, unknown>) => {
    const url = `/members/${contactId}/honors`;
    return item ? api.put(`${url}/${item.id}`, { ...body, version: item.version }) : api.post(url, body);
  }, invalidate);
  async function submit(e: FormEvent) {
    e.preventDefault();
    const body = {
      honor_type_id: form.honor_type_id || null,
      awarded_on: form.awarded_on || null,
      note: form.note || null,
    };
    if (await save.mutateAsync(body).catch(() => null)) onClose();
  }
  const err = (k: string) => fieldError(save.error, k);
  const options = (types.data ?? []).filter((t) => t.active || t.id === item?.honor_type_id);
  return (
    <Dialog
      open
      title={item ? `Ehrung „${item.honor_type_name}“ bearbeiten` : "Ehrung eintragen"}
      onClose={onClose}
      footer={<DialogFooter form="hn-form" pending={save.isPending} onClose={onClose} />}
    >
      <form id="hn-form" onSubmit={submit} noValidate>
        <ErrorAlert error={save.error ?? types.error} />
        {types.data?.length === 0 && (
          <Alert kind="info">
            Es sind noch keine Ehrungsarten angelegt. Die Liste pflegen Sie unter Mitglieder → Ehrungen.
          </Alert>
        )}
        <SelectField
          label="Ehrung"
          value={form.honor_type_id}
          onChange={(v) => setForm({ ...form, honor_type_id: v })}
          error={err("honor_type_id")}
          required
          options={[
            { value: "", label: "Bitte wählen" },
            ...options.map((t) => ({ value: t.id, label: t.active ? t.name : `${t.name} (deaktiviert)` })),
          ]}
        />
        <Field
          label="Verliehen am"
          type="date"
          value={form.awarded_on}
          onChange={(e) => setForm({ ...form, awarded_on: e.target.value })}
          error={err("awarded_on")}
          required
        />
        <Field
          label="Bemerkung (optional)"
          value={form.note}
          onChange={(e) => setForm({ ...form, note: e.target.value })}
          error={err("note")}
          maxLength={500}
        />
      </form>
    </Dialog>
  );
}

// ------------------------------------------------------------------------------- Stammdaten: Gruppen

const metaQuery = () => api.get<MemberMeta>("/members/meta");

export function MemberGroupsPage() {
  const meta = useQuery({ queryKey: ["member-meta"], queryFn: metaQuery });
  const items = useMemberGroups();
  const editable = !!meta.data?.can_manage_functions;
  const [editing, setEditing] = useState<MemberGroup | "new" | null>(null);
  const { confirm, element } = useConfirm();
  const remove = useAction(
    (g: MemberGroup) => api.del(`/member-groups/${g.id}?version=${g.version}`),
    [["member-groups"]],
  );
  const groups = [...(items.data ?? [])].sort((a, b) => a.path.localeCompare(b.path, "de"));
  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Gruppen</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Abteilungen, Gruppen, Mannschaften oder Kurse. Eine Gruppe kann einer übergeordneten Gruppe
            angehören (z. B. Abteilung Sport › Schwimmen). Sie ordnen Gruppen in der Mitgliedsmaske mit
            Zeitraum zu. Der Filter „Gruppe“ in der Mitgliederliste und in Rundschreiben schließt Untergruppen
            ein. Gruppen mit Zuordnungen oder Untergruppen lassen sich nicht löschen, nur deaktivieren.
          </p>
        </div>
        {editable && (
          <button className="btn primary" type="button" onClick={() => setEditing("new")}>
            Neue Gruppe
          </button>
        )}
      </div>
      <section className="card" aria-labelledby="grp-list-title">
        <h2 id="grp-list-title">Hinterlegte Gruppen</h2>
        <ErrorAlert error={items.error ?? remove.error} />
        {items.isLoading ? (
          <Loading />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Gruppe</th>
                  <th>Art</th>
                  <th>Leitung</th>
                  <th>Heute zugehörig</th>
                  <th>Status</th>
                  {editable && <th>Aktionen</th>}
                </tr>
              </thead>
              <tbody>
                {groups.map((g) => (
                  <tr key={g.id}>
                    <td>
                      <strong>{g.path}</strong>
                    </td>
                    <td>{g.kind ?? ""}</td>
                    <td>{g.leader ?? ""}</td>
                    <td>
                      <Link to={`/mitglieder?group_id=${g.id}`}>{g.current}</Link>
                    </td>
                    <td>
                      <span className={`badge ${g.active ? "ok" : ""}`}>
                        {g.active ? "aktiv" : "deaktiviert"}
                      </span>
                    </td>
                    {editable && (
                      <td className="actions">
                        <button className="btn small" type="button" onClick={() => setEditing(g)}>
                          Bearbeiten
                        </button>
                        {g.used === 0 && !groups.some((x) => x.parent_id === g.id) && (
                          <button
                            className="btn small danger"
                            type="button"
                            onClick={async () => {
                              if (await confirm(`Gruppe „${g.name}“ löschen?`)) remove.mutate(g);
                            }}
                          >
                            Löschen
                          </button>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
                {groups.length === 0 && (
                  <tr>
                    <td colSpan={editable ? 6 : 5} className="muted">
                      Noch keine Gruppen hinterlegt.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </section>
      {editing && (
        <GroupDialog
          item={editing === "new" ? null : editing}
          groups={groups}
          onClose={() => setEditing(null)}
        />
      )}
      {element}
    </>
  );
}

function GroupDialog({
  item,
  groups,
  onClose,
}: {
  item: MemberGroup | null;
  groups: MemberGroup[];
  onClose: () => void;
}) {
  const [form, setForm] = useState({
    name: item?.name ?? "",
    kind: item?.kind ?? "",
    parent_id: item?.parent_id ?? "",
    leader: item?.leader ?? "",
    sort_order: String(item?.sort_order ?? 0),
    active: item?.active ?? true,
  });
  const save = useAction(
    (body: Record<string, unknown>) =>
      item
        ? api.put(`/member-groups/${item.id}`, { ...body, version: item.version })
        : api.post("/member-groups", body),
    [["member-groups"], ["members"]],
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    const body = {
      name: form.name,
      kind: form.kind || null,
      parent_id: form.parent_id || null,
      leader: form.leader || null,
      sort_order: Number(form.sort_order) || 0,
      active: form.active,
    };
    if (await save.mutateAsync(body).catch(() => null)) onClose();
  }
  const err = (k: string) => fieldError(save.error, k);
  const kinds = [...new Set(groups.map((g) => g.kind).filter((k): k is string => !!k))].sort();
  return (
    <Dialog
      open
      title={item ? `Gruppe „${item.name}“ bearbeiten` : "Neue Gruppe"}
      onClose={onClose}
      footer={<DialogFooter form="grp-form" pending={save.isPending} onClose={onClose} />}
    >
      <form id="grp-form" onSubmit={submit} noValidate>
        <ErrorAlert error={save.error} />
        <Field
          label="Bezeichnung"
          value={form.name}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
          error={err("name")}
          required
          maxLength={100}
        />
        <Field
          label="Art (optional)"
          hint="z. B. Abteilung, Gruppe, Mannschaft, Kurs"
          list="group-kinds"
          value={form.kind}
          onChange={(e) => setForm({ ...form, kind: e.target.value })}
          error={err("kind")}
          maxLength={50}
        />
        <datalist id="group-kinds">
          {kinds.map((k) => (
            <option key={k} value={k} />
          ))}
        </datalist>
        <SelectField
          label="Gehört zu (optional)"
          value={form.parent_id}
          onChange={(v) => setForm({ ...form, parent_id: v })}
          error={err("parent_id")}
          options={[
            { value: "", label: "keiner übergeordneten Gruppe" },
            ...groups.filter((g) => g.id !== item?.id).map((g) => ({ value: g.id, label: g.path })),
          ]}
        />
        <Field
          label="Leitung (optional, nur als Hinweis)"
          value={form.leader}
          onChange={(e) => setForm({ ...form, leader: e.target.value })}
          error={err("leader")}
          maxLength={200}
        />
        <Field
          label="Reihenfolge"
          type="number"
          min={0}
          value={form.sort_order}
          onChange={(e) => setForm({ ...form, sort_order: e.target.value })}
          error={err("sort_order")}
        />
        <label className="check">
          <input
            type="checkbox"
            checked={form.active}
            onChange={(e) => setForm({ ...form, active: e.target.checked })}
          />
          <span>Aktiv (kann neu zugeordnet werden)</span>
        </label>
      </form>
    </Dialog>
  );
}

// ------------------------------------------------------------- Stammdaten: Ehrungsarten und Jubiläumsjahre

export function HonorsPage() {
  const meta = useQuery({ queryKey: ["member-meta"], queryFn: metaQuery });
  const items = useHonorTypes();
  const editable = !!meta.data?.can_manage_functions;
  const [editing, setEditing] = useState<HonorType | "new" | null>(null);
  const { confirm, element } = useConfirm();
  const remove = useAction(
    (t: HonorType) => api.del(`/honor-types/${t.id}?version=${t.version}`),
    [["honor-types"]],
  );
  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Ehrungen</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Ehrungsarten wie Ehrennadel, Urkunde oder Ehrenmitgliedschaft. Sie tragen Ehrungen in der
            Mitgliedsmaske mit Datum ein. „Ab Jahren“ ist ein Hinweis: Die Jubiläumsliste nennt die Ehrung als
            möglich, wenn die Mitgliedsdauer erreicht ist und die Person sie noch nicht hat. Verliehene Arten
            lassen sich nicht löschen, nur deaktivieren.
          </p>
        </div>
        {editable && (
          <button className="btn primary" type="button" onClick={() => setEditing("new")}>
            Neue Ehrungsart
          </button>
        )}
      </div>
      <section className="card" aria-labelledby="ht-list-title">
        <h2 id="ht-list-title">Ehrungsarten</h2>
        <ErrorAlert error={items.error ?? remove.error} />
        {items.isLoading ? (
          <Loading />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Bezeichnung</th>
                  <th>Ab Jahren</th>
                  <th>Verliehen</th>
                  <th>Status</th>
                  {editable && <th>Aktionen</th>}
                </tr>
              </thead>
              <tbody>
                {(items.data ?? []).map((t) => (
                  <tr key={t.id}>
                    <td>
                      <strong>{t.name}</strong>
                    </td>
                    <td>{t.min_years ?? ""}</td>
                    <td>
                      <Link to={`/mitglieder?honor_type_id=${t.id}&scope=all`}>{t.used}</Link>
                    </td>
                    <td>
                      <span className={`badge ${t.active ? "ok" : ""}`}>
                        {t.active ? "aktiv" : "deaktiviert"}
                      </span>
                    </td>
                    {editable && (
                      <td className="actions">
                        <button className="btn small" type="button" onClick={() => setEditing(t)}>
                          Bearbeiten
                        </button>
                        {t.used === 0 && (
                          <button
                            className="btn small danger"
                            type="button"
                            onClick={async () => {
                              if (await confirm(`Ehrungsart „${t.name}“ löschen?`)) remove.mutate(t);
                            }}
                          >
                            Löschen
                          </button>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
                {items.data?.length === 0 && (
                  <tr>
                    <td colSpan={editable ? 5 : 4} className="muted">
                      Noch keine Ehrungsarten hinterlegt.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <JubileeYears editable={editable} />
      {editing && (
        <HonorTypeDialog item={editing === "new" ? null : editing} onClose={() => setEditing(null)} />
      )}
      {element}
    </>
  );
}

/** Jubiläumsjahre als Text „10, 25, 40“ → Liste; ungültige Teile ergeben null. */
export function parseYears(text: string): number[] | null {
  const parts = text
    .split(/[,;\s]+/)
    .map((p) => p.trim())
    .filter(Boolean);
  if (parts.length === 0) return null;
  const years = parts.map((p) => (/^\d{1,3}$/.test(p) ? Number(p) : NaN));
  if (years.some((y) => !Number.isInteger(y) || y < 1 || y > 100)) return null;
  return [...new Set(years)].sort((a, b) => a - b);
}

function JubileeYears({ editable }: { editable: boolean }) {
  const settings = useQuery({
    queryKey: ["jubilee-settings"],
    queryFn: () => api.get<JubileeSettings>("/jubilee-settings"),
  });
  const [text, setText] = useState<string | null>(null);
  const save = useAction(
    (years: number[]) => api.put("/jubilee-settings", { years, version: settings.data?.version ?? 0 }),
    [["jubilee-settings"]],
  );
  const current = settings.data?.years.join(", ") ?? "";
  const value = text ?? current;
  const parsed = parseYears(value);
  return (
    <section className="card" aria-labelledby="jy-title">
      <h2 id="jy-title">Jubiläumsjahre</h2>
      <p className="muted small">
        Die Jubiläumsliste (Mitglieder → Listen) nennt Mitglieder, deren Mitgliedschaft im gewählten Zeitraum
        eine dieser Dauern erreicht. Grundlage ist das anrechenbare Eintrittsdatum, sonst das Eintrittsdatum.
      </p>
      <ErrorAlert error={settings.error ?? save.error} />
      {save.isSuccess && text === null && <Alert kind="ok">Gespeichert.</Alert>}
      {editable ? (
        <form
          className="row"
          onSubmit={(e) => {
            e.preventDefault();
            if (parsed) save.mutate(parsed, { onSuccess: () => setText(null) });
          }}
        >
          <Field
            label="Jahre (durch Komma getrennt)"
            value={value}
            onChange={(e) => setText(e.target.value)}
            error={value && !parsed ? "Bitte ganze Zahlen von 1 bis 100, durch Komma getrennt" : undefined}
          />
          <button className="btn" type="submit" disabled={!parsed || save.isPending || value === current}>
            Speichern
          </button>
        </form>
      ) : (
        <p>{current || "–"}</p>
      )}
    </section>
  );
}

function HonorTypeDialog({ item, onClose }: { item: HonorType | null; onClose: () => void }) {
  const [form, setForm] = useState({
    name: item?.name ?? "",
    min_years: item?.min_years ? String(item.min_years) : "",
    sort_order: String(item?.sort_order ?? 0),
    active: item?.active ?? true,
  });
  const save = useAction(
    (body: Record<string, unknown>) =>
      item
        ? api.put(`/honor-types/${item.id}`, { ...body, version: item.version })
        : api.post("/honor-types", body),
    [["honor-types"]],
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    const body = {
      name: form.name,
      min_years: form.min_years ? Number(form.min_years) : null,
      sort_order: Number(form.sort_order) || 0,
      active: form.active,
    };
    if (await save.mutateAsync(body).catch(() => null)) onClose();
  }
  const err = (k: string) => fieldError(save.error, k);
  return (
    <Dialog
      open
      title={item ? `Ehrungsart „${item.name}“ bearbeiten` : "Neue Ehrungsart"}
      onClose={onClose}
      footer={<DialogFooter form="ht-form" pending={save.isPending} onClose={onClose} />}
    >
      <form id="ht-form" onSubmit={submit} noValidate>
        <ErrorAlert error={save.error} />
        <Field
          label="Bezeichnung"
          value={form.name}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
          error={err("name")}
          required
          maxLength={200}
        />
        <Field
          label="Ab Jahren Mitgliedschaft (optional)"
          type="number"
          min={1}
          max={100}
          value={form.min_years}
          onChange={(e) => setForm({ ...form, min_years: e.target.value })}
          error={err("min_years")}
        />
        <Field
          label="Reihenfolge"
          type="number"
          min={0}
          value={form.sort_order}
          onChange={(e) => setForm({ ...form, sort_order: e.target.value })}
          error={err("sort_order")}
        />
        <label className="check">
          <input
            type="checkbox"
            checked={form.active}
            onChange={(e) => setForm({ ...form, active: e.target.checked })}
          />
          <span>Aktiv (kann neu verliehen werden)</span>
        </label>
      </form>
    </Dialog>
  );
}
