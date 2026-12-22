// Funktionen und Bankverbindungen eines Kontakts sowie die Liste der Funktionen im Verein (0.3.7).
import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../../api/client";
import { useAction } from "../../api/hooks";
import type { BankAccount, ContactFunction, MemberFunction, MemberMeta } from "../../api/members";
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

export const useMemberFunctions = (includeInactive = true) =>
  useQuery({
    queryKey: ["member-functions", includeInactive],
    queryFn: () => api.get<MemberFunction[]>(`/member-functions?include_inactive=${includeInactive}`),
  });

const period = (from: string | null, to: string | null) =>
  !from && !to ? "unbefristet" : `${from ? formatDate(from) : "…"} bis ${to ? formatDate(to) : "…"}`;

// ------------------------------------------------------------------------------ Funktionen des Kontakts

export function ContactFunctions({
  contactId,
  meta,
  readOnly,
}: {
  contactId: string;
  meta?: MemberMeta;
  readOnly: boolean;
}) {
  const key = ["contact-functions", contactId];
  const items = useQuery({
    queryKey: key,
    queryFn: () => api.get<ContactFunction[]>(`/members/${contactId}/functions`),
  });
  const [editing, setEditing] = useState<ContactFunction | "new" | null>(null);
  const { confirm, element } = useConfirm();
  const invalidate = [key, ["members"], ["member-history", contactId], ["member-functions"]];
  const remove = useAction(
    (cf: ContactFunction) => api.del(`/members/${contactId}/functions/${cf.id}?version=${cf.version}`),
    invalidate,
  );
  const editable = !readOnly && !!meta?.can_write;
  return (
    <section className="card" aria-labelledby="cf-title">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <h2 id="cf-title" className="h4">
          Funktionen im Verein
        </h2>
        {editable && (
          <button className="btn" type="button" onClick={() => setEditing("new")}>
            Funktion zuordnen
          </button>
        )}
      </div>
      <p className="muted small">
        Mehrere Funktionen gleichzeitig sind möglich. Endet eine Funktion, tragen Sie „bis“ ein; sie bleibt
        dann als Verlauf sichtbar. „Entfernen“ ist nur für irrtümliche Einträge gedacht.
      </p>
      <ErrorAlert error={items.error ?? remove.error} />
      {items.isLoading ? (
        <Loading />
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Funktion</th>
                <th>Zeitraum</th>
                <th>Stand</th>
                {editable && <th>Aktionen</th>}
              </tr>
            </thead>
            <tbody>
              {(items.data ?? []).map((cf) => (
                <tr key={cf.id}>
                  <td>{cf.name}</td>
                  <td>{period(cf.valid_from, cf.valid_to)}</td>
                  <td>
                    <span className={`badge ${cf.current ? "ok" : ""}`}>
                      {cf.current ? "aktuell" : "nicht aktuell"}
                    </span>
                  </td>
                  {editable && (
                    <td className="actions">
                      <button className="btn small" type="button" onClick={() => setEditing(cf)}>
                        Bearbeiten
                      </button>
                      <button
                        className="btn small danger"
                        type="button"
                        onClick={async () => {
                          if (
                            await confirm(
                              `Funktion „${cf.name}“ entfernen? Der Eintrag bleibt in der Historie.`,
                            )
                          )
                            remove.mutate(cf);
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
                    Keine Funktionen zugeordnet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
      {editing && (
        <ContactFunctionDialog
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

function ContactFunctionDialog({
  contactId,
  item,
  invalidate,
  onClose,
}: {
  contactId: string;
  item: ContactFunction | null;
  invalidate: string[][];
  onClose: () => void;
}) {
  const functions = useMemberFunctions();
  const [form, setForm] = useState({
    function_id: item?.function_id ?? "",
    valid_from: item?.valid_from ?? "",
    valid_to: item?.valid_to ?? "",
  });
  const save = useAction((body: Record<string, unknown>) => {
    const url = `/members/${contactId}/functions`;
    return item ? api.put(`${url}/${item.id}`, { ...body, version: item.version }) : api.post(url, body);
  }, invalidate);
  async function submit(e: FormEvent) {
    e.preventDefault();
    const body = {
      function_id: form.function_id || null,
      valid_from: form.valid_from || null,
      valid_to: form.valid_to || null,
    };
    if (await save.mutateAsync(body).catch(() => null)) onClose();
  }
  const err = (k: string) => fieldError(save.error, k);
  const options = (functions.data ?? []).filter((f) => f.active || f.id === item?.function_id);
  return (
    <Dialog
      open
      title={item ? `Funktion „${item.name}“ bearbeiten` : "Funktion zuordnen"}
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button className="btn primary" type="submit" form="cf-form" disabled={save.isPending}>
            Speichern
          </button>
        </>
      }
    >
      <form id="cf-form" onSubmit={submit} noValidate>
        <ErrorAlert error={save.error ?? functions.error} />
        {functions.data?.length === 0 && (
          <Alert kind="info">
            Es sind noch keine Funktionen angelegt. Die Liste pflegen Sie unter Mitglieder → Funktionen.
          </Alert>
        )}
        <SelectField
          label="Funktion"
          value={form.function_id}
          onChange={(v) => setForm({ ...form, function_id: v })}
          error={err("function_id")}
          required
          options={[
            { value: "", label: "Bitte wählen" },
            ...options.map((f) => ({ value: f.id, label: f.active ? f.name : `${f.name} (deaktiviert)` })),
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

// ------------------------------------------------------------------------------------ Bankverbindungen

export function BankAccounts({
  contactId,
  meta,
  readOnly,
}: {
  contactId: string;
  meta?: MemberMeta;
  readOnly: boolean;
}) {
  const key = ["bank-accounts", contactId];
  const items = useQuery({
    queryKey: key,
    queryFn: () => api.get<BankAccount[]>(`/members/${contactId}/bank-accounts`),
  });
  const [editing, setEditing] = useState<BankAccount | "new" | null>(null);
  const [revealed, setRevealed] = useState<Record<string, string>>({});
  const { confirm, element } = useConfirm();
  const remove = useAction(
    (a: BankAccount) => api.del(`/members/${contactId}/bank-accounts/${a.id}?version=${a.version}`),
    [key],
  );
  const reveal = useAction(
    (a: BankAccount) =>
      api
        .post<{ iban: string }>(`/members/${contactId}/bank-accounts/${a.id}/reveal`, {})
        .then((r) => setRevealed((s) => ({ ...s, [a.id]: r.iban }))),
    [],
  );
  const editable = !readOnly && !!meta?.can_write_bank;
  return (
    <section className="card" aria-labelledby="bank-title">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <h2 id="bank-title" className="h4">
          Bankverbindungen
        </h2>
        {editable && (
          <button className="btn" type="button" onClick={() => setEditing("new")}>
            Bankverbindung anlegen
          </button>
        )}
      </div>
      <p className="muted small">
        Die IBAN wird verschlüsselt gespeichert und nur gekürzt angezeigt. Die vollständige IBAN sehen
        Personen mit dem Recht „Bankverbindungen ansehen“; jede Anzeige steht im Audit-Protokoll. SEPA-Mandate
        folgen mit der Lastschrift (Phase 0.4).
      </p>
      <ErrorAlert error={items.error ?? remove.error ?? reveal.error} />
      {items.isLoading ? (
        <Loading />
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>IBAN</th>
                <th>BIC</th>
                <th>Kontoinhaber</th>
                <th>Zeitraum</th>
                <th>Aktionen</th>
              </tr>
            </thead>
            <tbody>
              {(items.data ?? []).map((a) => (
                <tr key={a.id}>
                  <td>
                    <span className="mono">{revealed[a.id] ?? a.iban_masked}</span>
                    {a.bank_name && <div className="small muted">{a.bank_name}</div>}
                  </td>
                  <td>{a.bic ?? "–"}</td>
                  <td>{a.account_holder ?? "–"}</td>
                  <td>
                    {period(a.valid_from, a.valid_to)}
                    {!a.current && <div className="small muted">nicht aktuell</div>}
                  </td>
                  <td className="actions">
                    {meta?.can_read_bank && !revealed[a.id] && (
                      <button className="btn small" type="button" onClick={() => reveal.mutate(a)}>
                        IBAN anzeigen
                      </button>
                    )}
                    {editable && (
                      <>
                        <button className="btn small" type="button" onClick={() => setEditing(a)}>
                          Bearbeiten
                        </button>
                        <button
                          className="btn small danger"
                          type="button"
                          onClick={async () => {
                            if (await confirm(`Bankverbindung ${a.iban_masked} löschen?`)) remove.mutate(a);
                          }}
                        >
                          Löschen
                        </button>
                      </>
                    )}
                  </td>
                </tr>
              ))}
              {items.data?.length === 0 && (
                <tr>
                  <td colSpan={5} className="muted">
                    Keine Bankverbindung hinterlegt.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
      {editing && (
        <BankAccountDialog
          contactId={contactId}
          item={editing === "new" ? null : editing}
          invalidate={[key]}
          onClose={() => {
            setEditing(null);
            setRevealed({});
          }}
        />
      )}
      {element}
    </section>
  );
}

function BankAccountDialog({
  contactId,
  item,
  invalidate,
  onClose,
}: {
  contactId: string;
  item: BankAccount | null;
  invalidate: string[][];
  onClose: () => void;
}) {
  const [form, setForm] = useState({
    iban: "",
    bic: item?.bic ?? "",
    account_holder: item?.account_holder ?? "",
    bank_name: item?.bank_name ?? "",
    valid_from: item?.valid_from ?? "",
    valid_to: item?.valid_to ?? "",
  });
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm({ ...form, [k]: e.target.value });
  const save = useAction((body: Record<string, unknown>) => {
    const url = `/members/${contactId}/bank-accounts`;
    return item ? api.put(`${url}/${item.id}`, { ...body, version: item.version }) : api.post(url, body);
  }, invalidate);
  async function submit(e: FormEvent) {
    e.preventDefault();
    const body = Object.fromEntries(Object.entries(form).map(([k, v]) => [k, v.trim() || null]));
    if (await save.mutateAsync(body).catch(() => null)) onClose();
  }
  const err = (k: string) => fieldError(save.error, k);
  return (
    <Dialog
      open
      title={item ? `Bankverbindung ${item.iban_masked} bearbeiten` : "Bankverbindung anlegen"}
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button className="btn primary" type="submit" form="bank-form" disabled={save.isPending}>
            Speichern
          </button>
        </>
      }
    >
      <form id="bank-form" onSubmit={submit} noValidate autoComplete="off">
        <ErrorAlert error={save.error} />
        <Field
          label={item ? "Neue IBAN (leer lassen, um die gespeicherte zu behalten)" : "IBAN"}
          value={form.iban}
          onChange={set("iban")}
          error={err("iban")}
          required={!item}
          maxLength={50}
          spellCheck={false}
        />
        <div className="row">
          <Field
            label="BIC (optional)"
            value={form.bic}
            onChange={set("bic")}
            error={err("bic")}
            maxLength={20}
          />
          <Field
            label="Bank (optional)"
            value={form.bank_name}
            onChange={set("bank_name")}
            error={err("bank_name")}
            maxLength={200}
          />
        </div>
        <Field
          label="Kontoinhaber (optional, wenn abweichend)"
          value={form.account_holder}
          onChange={set("account_holder")}
          error={err("account_holder")}
          maxLength={200}
        />
        <div className="row">
          <Field
            label="Gültig von (optional)"
            type="date"
            value={form.valid_from}
            onChange={set("valid_from")}
          />
          <Field
            label="Gültig bis (optional)"
            type="date"
            value={form.valid_to}
            onChange={set("valid_to")}
            error={err("valid_to")}
          />
        </div>
      </form>
    </Dialog>
  );
}

// -------------------------------------------------------------------- Liste der Funktionen im Verein

export function MemberFunctionsPage() {
  const meta = useQuery({ queryKey: ["member-meta"], queryFn: () => api.get<MemberMeta>("/members/meta") });
  const items = useMemberFunctions();
  const editable = !!meta.data?.can_manage_functions;
  const [editing, setEditing] = useState<MemberFunction | "new" | null>(null);
  const { confirm, element } = useConfirm();
  const remove = useAction(
    (f: MemberFunction) => api.del(`/member-functions/${f.id}?version=${f.version}`),
    [["member-functions"]],
  );
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Funktionen</h1>
          <p className="muted">
            Funktionen im Verein, z. B. Vorstand, Kassenwart, Ehrenmitglied oder Mitglied. Sie ordnen sie in
            der Mitgliedsmaske mit Zeitraum zu und können die Mitgliederliste danach filtern. Zugeordnete
            Funktionen lassen sich nicht löschen, nur deaktivieren.
          </p>
        </div>
        {editable && (
          <button className="btn primary" type="button" onClick={() => setEditing("new")}>
            Neue Funktion
          </button>
        )}
      </div>
      <section className="card" aria-labelledby="fn-list-title">
        <h2 id="fn-list-title">Hinterlegte Funktionen</h2>
        <ErrorAlert error={items.error ?? remove.error} />
        {items.isLoading ? (
          <Loading />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Bezeichnung</th>
                  <th>Reihenfolge</th>
                  <th>Zuordnungen</th>
                  <th>Status</th>
                  {editable && <th>Aktionen</th>}
                </tr>
              </thead>
              <tbody>
                {(items.data ?? []).map((f) => (
                  <tr key={f.id}>
                    <td>
                      <strong>{f.name}</strong>
                    </td>
                    <td>{f.sort_order}</td>
                    <td>{f.used}</td>
                    <td>
                      <span className={`badge ${f.active ? "ok" : ""}`}>
                        {f.active ? "aktiv" : "deaktiviert"}
                      </span>
                    </td>
                    {editable && (
                      <td className="actions">
                        <button className="btn small" type="button" onClick={() => setEditing(f)}>
                          Bearbeiten
                        </button>
                        {f.used === 0 && (
                          <button
                            className="btn small danger"
                            type="button"
                            onClick={async () => {
                              if (await confirm(`Funktion „${f.name}“ löschen?`)) remove.mutate(f);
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
                      Noch keine Funktionen hinterlegt.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </section>
      {editing && (
        <FunctionDialog item={editing === "new" ? null : editing} onClose={() => setEditing(null)} />
      )}
      {element}
    </>
  );
}

function FunctionDialog({ item, onClose }: { item: MemberFunction | null; onClose: () => void }) {
  const [form, setForm] = useState({
    name: item?.name ?? "",
    sort_order: String(item?.sort_order ?? 0),
    active: item?.active ?? true,
  });
  const save = useAction(
    (body: Record<string, unknown>) =>
      item
        ? api.put(`/member-functions/${item.id}`, { ...body, version: item.version })
        : api.post("/member-functions", body),
    [["member-functions"], ["members"]],
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    const body = { name: form.name, sort_order: Number(form.sort_order) || 0, active: form.active };
    if (await save.mutateAsync(body).catch(() => null)) onClose();
  }
  const err = (k: string) => fieldError(save.error, k);
  return (
    <Dialog
      open
      title={item ? `Funktion „${item.name}“ bearbeiten` : "Neue Funktion"}
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button className="btn primary" type="submit" form="fn-form" disabled={save.isPending}>
            Speichern
          </button>
        </>
      }
    >
      <form id="fn-form" onSubmit={submit} noValidate>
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
          label="Reihenfolge"
          hint="Kleinere Zahlen stehen weiter oben."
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
