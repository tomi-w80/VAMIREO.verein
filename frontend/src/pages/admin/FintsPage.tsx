import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../../api/client";
import { useAction } from "../../api/hooks";
import { useAuth } from "../../auth/AuthContext";
import {
  Alert,
  ErrorAlert,
  Field,
  Loading,
  ReadOnlyScope,
  fieldError,
  useConfirm,
} from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

/** Sys → Bankanbindung (0.9.1, FT-1, FT-2, FT-6, FT-8): Banken für den FinTS-Abruf und Produkt-ID. */

interface FintsBank {
  id: string;
  name: string;
  bank_code: string;
  url: string;
  host: string;
  host_allowed: boolean;
  active: boolean;
  accepted_on: string | null;
  note: string | null;
  version: number;
}

interface FintsAdmin {
  switched_on: boolean;
  product_id_set: boolean;
  product_id_hint: string | null;
  settings_version: number;
  allowed_hosts: string[];
  available: boolean;
  banks: FintsBank[];
}

const KEY = ["admin-fints"];

function dateDe(iso: string | null): string {
  if (!iso) return "–";
  const [y, m, d] = iso.split("-");
  return `${d}.${m}.${y}`;
}

export function FintsPage() {
  const { can } = useAuth();
  const q = useQuery({ queryKey: KEY, queryFn: () => api.get<FintsAdmin>("/admin/fints") });
  const [edit, setEdit] = useState<FintsBank | "new" | null>(null);
  if (q.isLoading) return <Loading />;
  if (!q.data) return <ErrorAlert error={q.error} />;
  const d = q.data;
  const manage = can("system.settings.manage");
  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Bankanbindung</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Banken und Produkt-ID für den Abruf von Kontostand und Umsätzen über FinTS (nur lesend, keine
            Zahlungen). Bankzugänge richtet jede Person selbst unter Finanzen → Bankzugänge ein.
          </p>
        </div>
      </div>
      <div className="card">
        <h2>Stand</h2>
        {d.available ? (
          <Alert kind="ok">
            FinTS ist verfügbar. Bankzugänge können mit den aktiven Banken eingerichtet werden.
          </Alert>
        ) : (
          <Alert kind="warn">
            FinTS ist nicht verfügbar. Nötig sind: Schalter in der Installationsdatei, Produkt-ID und
            mindestens eine aktive Bank, deren Server in der Positivliste steht.
          </Alert>
        )}
        <dl className="facts">
          <dt>Schalter VEREIN_BANKING_FINTS</dt>
          <dd>{d.switched_on ? "eingeschaltet" : "ausgeschaltet (Installationsdatei .env)"}</dd>
          <dt>Positivliste VEREIN_FINTS_ALLOWED_HOSTS</dt>
          <dd>{d.allowed_hosts.length ? d.allowed_hosts.join(", ") : "leer"}</dd>
          <dt>Produkt-ID</dt>
          <dd>{d.product_id_set ? `hinterlegt (${d.product_id_hint})` : "nicht hinterlegt"}</dd>
        </dl>
      </div>
      <ReadOnlyScope editable={manage}>
        <ProductIdCard key={d.settings_version} d={d} />
        <div className="card">
          <div className="row space-between">
            <h2>Banken</h2>
            {manage && (
              <button type="button" className="btn" onClick={() => setEdit("new")}>
                Bank hinzufügen
              </button>
            )}
          </div>
          {d.banks.length === 0 ? (
            <p className="muted">Noch keine Bank eingetragen.</p>
          ) : (
            <table className="table compact">
              <thead>
                <tr>
                  <th>Bank</th>
                  <th>BLZ</th>
                  <th>FinTS-Adresse</th>
                  <th>Abnahme AT-05</th>
                  <th>Stand</th>
                  {manage && <th />}
                </tr>
              </thead>
              <tbody>
                {d.banks.map((b) => (
                  <tr key={b.id}>
                    <td>{b.name}</td>
                    <td>{b.bank_code}</td>
                    <td>
                      {b.url}
                      {!b.host_allowed && (
                        <div className="error">Server nicht in der Positivliste – Abruf nicht möglich</div>
                      )}
                    </td>
                    <td>
                      {b.accepted_on ? `bestanden am ${dateDe(b.accepted_on)}` : "noch nicht abgenommen"}
                    </td>
                    <td>
                      <span className={b.active ? "badge ok" : "badge"}>
                        {b.active ? "aktiv" : "deaktiviert"}
                      </span>
                    </td>
                    {manage && (
                      <td>
                        <button type="button" className="btn small" onClick={() => setEdit(b)}>
                          Bearbeiten
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {edit && (
            <BankForm key={edit === "new" ? "new" : edit.id} bank={edit} onDone={() => setEdit(null)} />
          )}
        </div>
      </ReadOnlyScope>
    </>
  );
}

function ProductIdCard({ d }: { d: FintsAdmin }) {
  const [value, setValue] = useState("");
  const save = useAction(
    (product_id: string) =>
      api.put<FintsAdmin>("/admin/fints/product-id", { settings_version: d.settings_version, product_id }),
    [KEY],
  );
  function submit(e: FormEvent) {
    e.preventDefault();
    save.mutate(value.trim());
  }
  return (
    <form className="card" onSubmit={submit}>
      <h2>Produkt-ID</h2>
      <p className="muted">
        Die Produkt-ID erhält der Verein mit der Registrierung bei der Deutschen Kreditwirtschaft. Sie wird
        nur gekürzt angezeigt.
      </p>
      <ErrorAlert error={save.error} />
      <Field
        label={d.product_id_set ? "Neue Produkt-ID" : "Produkt-ID"}
        value={value}
        autoComplete="off"
        maxLength={30}
        onChange={(e) => setValue(e.target.value)}
        error={fieldError(save.error, "product_id")}
      />
      <div className="actions">
        <button type="submit" className="btn primary" disabled={!value.trim() || save.isPending}>
          Speichern
        </button>
        {d.product_id_set && (
          <button type="button" className="btn" disabled={save.isPending} onClick={() => save.mutate("")}>
            Produkt-ID entfernen
          </button>
        )}
      </div>
    </form>
  );
}

function BankForm({ bank, onDone }: { bank: FintsBank | "new"; onDone: () => void }) {
  const isNew = bank === "new";
  const [f, setF] = useState({
    name: isNew ? "" : bank.name,
    bank_code: isNew ? "" : bank.bank_code,
    url: isNew ? "https://" : bank.url,
    active: isNew ? true : bank.active,
    accepted_on: isNew ? "" : (bank.accepted_on ?? ""),
    note: isNew ? "" : (bank.note ?? ""),
  });
  const { confirm, element: confirmDialog } = useConfirm();
  const save = useAction(
    (body: object) =>
      isNew ? api.post("/admin/fints/banks", body) : api.put(`/admin/fints/banks/${bank.id}`, body),
    [KEY],
  );
  const remove = useAction(
    () =>
      api.post(`/admin/fints/banks/${(bank as FintsBank).id}/delete`, {
        version: (bank as FintsBank).version,
      }),
    [KEY],
  );
  const err = (k: string) => fieldError(save.error, k);
  async function submit(e: FormEvent) {
    e.preventDefault();
    const body = {
      ...f,
      accepted_on: f.accepted_on || null,
      note: f.note.trim() || null,
      ...(isNew ? {} : { version: bank.version }),
    };
    if (
      await save.mutateAsync(body).then(
        () => true,
        () => false,
      )
    )
      onDone();
  }
  return (
    <form className="card" onSubmit={submit}>
      <h3>{isNew ? "Bank hinzufügen" : `Bank bearbeiten: ${bank.name}`}</h3>
      <ErrorAlert error={save.error ?? remove.error} />
      <div className="grid grid-2">
        <Field
          label="Name"
          value={f.name}
          onChange={(e) => setF({ ...f, name: e.target.value })}
          error={err("name")}
        />
        <Field
          label="Bankleitzahl"
          value={f.bank_code}
          inputMode="numeric"
          maxLength={8}
          onChange={(e) => setF({ ...f, bank_code: e.target.value })}
          error={err("bank_code")}
        />
        <Field
          label="FinTS-Adresse"
          hint="Adresse laut Bank, beginnt mit https://; der Server muss in der Positivliste stehen"
          value={f.url}
          onChange={(e) => setF({ ...f, url: e.target.value })}
          error={err("url")}
        />
        <Field
          label="Abnahme AT-05 bestanden am"
          type="date"
          hint="Bis dahin zeigen die Bankzugänge einen Hinweis"
          value={f.accepted_on}
          onChange={(e) => setF({ ...f, accepted_on: e.target.value })}
          error={err("accepted_on")}
        />
        <Field
          label="Notiz"
          value={f.note}
          maxLength={500}
          onChange={(e) => setF({ ...f, note: e.target.value })}
        />
      </div>
      <label className="check">
        <input
          type="checkbox"
          checked={f.active}
          onChange={(e) => setF({ ...f, active: e.target.checked })}
        />
        <span>aktiv (für Bankzugänge nutzbar)</span>
      </label>
      <div className="actions">
        <button type="submit" className="btn primary" disabled={save.isPending}>
          Speichern
        </button>
        <button type="button" className="btn" onClick={onDone}>
          Abbrechen
        </button>
        {!isNew && (
          <button
            type="button"
            className="btn danger"
            disabled={remove.isPending}
            onClick={async () => {
              if (await confirm(`Bank „${bank.name}“ löschen?`))
                await remove.mutateAsync(undefined).then(onDone, () => undefined);
            }}
          >
            Löschen
          </button>
        )}
      </div>
      {confirmDialog}
    </form>
  );
}
