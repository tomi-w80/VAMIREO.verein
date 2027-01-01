import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { API, api } from "../../api/client";
import {
  CONNECTION_STATUS,
  RUN_KIND,
  RUN_STATE,
  notAccepted,
  openRun,
  type BankConnection,
  type BankingOverview,
  type BankMessage,
  type BankRun,
} from "../../api/banking";
import type { FinanceAccount } from "../../api/finance";
import { useAction } from "../../api/hooks";
import { useAuth } from "../../auth/AuthContext";
import { formatDate, formatDateTime } from "../../components/format";
import {
  Alert,
  Dialog,
  ErrorAlert,
  Field,
  Loading,
  SelectField,
  TextArea,
  fieldError,
} from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

const KEYS = [["banking"], ["finance-accounts"], ["statement-imports"]];

function isoDaysAgo(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return d.toLocaleDateString("sv-SE", { timeZone: "Europe/Berlin" });
}

/**
 * Finanzen → Bankzugänge (0.4.4, V-F-02, V-F-04, V-F-08): eigene Bankzugänge synchronisieren und Umsätze abrufen.
 * Ein Abruf endet immer als Kontoauszug im Probelauf; übernommen wird erst nach Prüfung. Ab 0.9.1 auch über FinTS
 * (nur lesend), sobald sys → Bankanbindung eingerichtet ist; bis zur Abnahme AT-05 mit Hinweis (FT-6).
 */
export function BankingPage() {
  const { can } = useAuth();
  const data = useQuery({
    queryKey: ["banking"],
    queryFn: () => api.get<BankingOverview>("/finance/banking"),
  });
  const [creating, setCreating] = useState(false);
  if (data.isLoading) return <Loading />;
  if (data.error || !data.data) return <ErrorAlert error={data.error} />;
  const { adapters, banks, connections } = data.data;
  const simulation = adapters.some((a) => a.simulation) || connections.some((c) => c.simulation);

  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Bankzugänge</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Jede Person richtet ihre eigenen Zugänge ein; andere sehen sie nicht. Die PIN wird bei jedem
            Vorgang abgefragt und nicht gespeichert, ebenso wenig eine TAN. Abgerufene Umsätze kommen als
            Kontoauszug in den Probelauf und werden erst nach Ihrer Prüfung übernommen.
          </p>
        </div>
        {adapters.length > 0 && (
          <button className="btn primary" onClick={() => setCreating(true)}>
            Bankzugang einrichten
          </button>
        )}
      </div>
      {simulation && (
        <Alert kind="warn">
          <strong>Simulation:</strong> Diese Installation verbindet sich mit keiner Bank. Der
          Simulationsadapter liefert nur erfundene Konten und Umsätze zum Üben und Testen. Simulierte Umsätze
          nicht auf einem echten Vereinskonto übernehmen.
        </Alert>
      )}
      {adapters.length === 0 && (
        <Alert kind="info">
          Auf dieser Installation ist noch kein Bankabruf eingerichtet. Den Abruf über FinTS richtet die
          Administration unter sys → Bankanbindung ein. Bis dahin importieren Sie Kontoauszüge als Datei unter
          Finanzen → Konten und Kassen.
        </Alert>
      )}
      {!can("finance.statements.import") && (
        <Alert kind="info">
          Zum Abrufen von Umsätzen brauchen Sie zusätzlich das Recht „Kontoauszüge importieren“.
          Synchronisieren können Sie ohne dieses Recht.
        </Alert>
      )}
      {connections.length === 0 && adapters.length > 0 && (
        <p className="muted">Noch kein Bankzugang eingerichtet.</p>
      )}
      {connections.map((c) => (
        <ConnectionCard key={c.id} connection={c} canFetch={can("finance.statements.import")} />
      ))}
      {creating && <CreateDialog adapters={adapters} banks={banks} onClose={() => setCreating(false)} />}
    </>
  );
}

function CreateDialog({
  adapters,
  banks,
  onClose,
}: {
  adapters: BankingOverview["adapters"];
  banks: BankingOverview["banks"];
  onClose: () => void;
}) {
  const [label, setLabel] = useState("");
  const [adapter, setAdapter] = useState(adapters[0]?.code ?? "");
  const [bankId, setBankId] = useState(banks[0]?.id ?? "");
  const [login, setLogin] = useState("");
  const fints = adapter === "fints";
  const bank = banks.find((b) => b.id === bankId);
  const create = useAction(
    (body: { label: string; adapter: string; login: string; fints_bank_id: string | null }) =>
      api.post("/finance/banking/connections", body),
    KEYS,
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    const ok = await create
      .mutateAsync({ label, adapter, login, fints_bank_id: fints ? bankId : null })
      .catch(() => null);
    if (ok) onClose();
  }
  return (
    <Dialog
      open
      title="Bankzugang einrichten"
      onClose={onClose}
      footer={
        <>
          <button className="btn" onClick={onClose}>
            Abbrechen
          </button>
          <button className="btn primary" type="submit" form="bank-create" disabled={create.isPending}>
            Einrichten
          </button>
        </>
      }
    >
      <form id="bank-create" onSubmit={submit}>
        <ErrorAlert error={create.error} />
        <Field
          label="Bezeichnung"
          value={label}
          onChange={(e) => setLabel(e.target.value)}
          required
          maxLength={100}
          error={fieldError(create.error, "label")}
        />
        <SelectField
          label="Art"
          value={adapter}
          onChange={setAdapter}
          options={adapters.map((a) => ({ value: a.code, label: a.label }))}
        />
        {fints && (
          <SelectField
            label="Bank"
            value={bankId}
            onChange={setBankId}
            options={banks.map((b) => ({ value: b.id, label: `${b.name} (BLZ ${b.bank_code})` }))}
            error={fieldError(create.error, "fints_bank_id")}
          />
        )}
        {fints && notAccepted(bank) && <NotAcceptedHint />}
        <Field
          label="Anmeldename bei der Bank"
          value={login}
          onChange={(e) => setLogin(e.target.value)}
          required
          maxLength={100}
          autoComplete="off"
          hint="Wird verschlüsselt gespeichert und nur gekürzt angezeigt. Die PIN wird nicht gespeichert."
          error={fieldError(create.error, "login")}
        />
      </form>
    </Dialog>
  );
}

/** FT-6: bis zur Abnahme AT-05 mit dieser Bank ein Hinweis; Abrufe bleiben möglich (für den Test selbst). */
function NotAcceptedHint() {
  return (
    <Alert kind="warn">
      Mit dieser Bank noch nicht abgenommen – Ergebnis prüfen, im Zweifel Kontoauszug-Datei nutzen.
    </Alert>
  );
}

function Messages({ messages }: { messages: BankMessage[] }) {
  if (messages.length === 0) return null;
  return (
    <ul className="small muted">
      {messages.map((m) => (
        <li key={`${m.code}-${m.text}`}>
          {m.code} {m.text}
        </li>
      ))}
    </ul>
  );
}

type Flow = { kind: "sync" } | { kind: "statement" } | { kind: "approve"; run: BankRun };

function ConnectionCard({ connection: c, canFetch }: { connection: BankConnection; canFetch: boolean }) {
  const [flow, setFlow] = useState<Flow | null>(null);
  const [unlocking, setUnlocking] = useState(false);
  const pending = openRun(c);
  const [statusLabel, statusClass] = CONNECTION_STATUS[c.status];
  const update = useAction(
    (patch: { tan_method?: string; tan_medium?: string }) =>
      api.patch(`/finance/banking/connections/${c.id}`, { version: c.version, ...patch }),
    KEYS,
  );
  const remove = useAction(
    () => api.post(`/finance/banking/connections/${c.id}/delete`, { version: c.version }),
    KEYS,
  );
  const cancel = useAction((runId: string) => api.post(`/finance/banking/runs/${runId}/cancel`, {}), KEYS);
  const linked = c.accounts.filter((a) => a.finance_account_id);
  const blocked = !c.available || c.status === "locked" || !!pending;

  return (
    <section className="card" aria-labelledby={`bank-${c.id}`}>
      <div className="row space-between">
        <div>
          <h2 id={`bank-${c.id}`}>
            {c.label} {c.simulation && <span className="badge warn">Simulation</span>}
          </h2>
          <p className="muted small">
            {c.bank && (
              <>
                {c.bank.name} (BLZ {c.bank.bank_code}) ·{" "}
              </>
            )}
            Anmeldename {c.login_hint} · <span className={statusClass}>{statusLabel}</span>
            {c.last_synced_at && <> · zuletzt synchronisiert {formatDateTime(c.last_synced_at)}</>}
          </p>
        </div>
        <div className="row">
          <button className="btn small" disabled={blocked} onClick={() => setFlow({ kind: "sync" })}>
            Synchronisieren
          </button>
          {canFetch && (
            <button
              className="btn small primary"
              disabled={blocked || c.status !== "synchronized" || linked.length === 0}
              onClick={() => setFlow({ kind: "statement" })}
            >
              Umsätze abrufen
            </button>
          )}
        </div>
      </div>
      <ErrorAlert error={update.error || remove.error || cancel.error} />
      {!c.available && (
        <Alert kind="warn">Dieser Zugang ist auf dieser Installation nicht mehr verfügbar.</Alert>
      )}
      {c.available && notAccepted(c.bank) && <NotAcceptedHint />}
      {c.status === "locked" && (
        <Alert kind="error">
          Nach {c.failed_pin_count} falschen PINs gesperrt. Heben Sie die Sperre zuerst bei der Bank auf.{" "}
          <button className="btn small" onClick={() => setUnlocking(true)}>
            Sperre zurücksetzen
          </button>
        </Alert>
      )}
      {pending && (
        <Alert kind="warn">
          {RUN_KIND[pending.kind]} wartet auf Freigabe
          {pending.expires_at && <> bis {formatDateTime(pending.expires_at)}</>}.{" "}
          <button className="btn small primary" onClick={() => setFlow({ kind: "approve", run: pending })}>
            Freigeben
          </button>{" "}
          <button className="btn small" onClick={() => cancel.mutate(pending.id)}>
            Abbrechen
          </button>
        </Alert>
      )}
      {c.tan_methods.length > 0 && (
        <SelectField
          label="TAN-Verfahren"
          value={c.tan_method ?? ""}
          onChange={(v) => update.mutate({ tan_method: v })}
          options={c.tan_methods.map((m) => ({ value: m.code, label: m.name }))}
          disabled={!!pending}
        />
      )}
      {c.tan_media.length > 0 && (
        <SelectField
          label="TAN-Medium"
          value={c.tan_medium ?? ""}
          onChange={(v) => update.mutate({ tan_medium: v })}
          options={[
            ...(c.tan_medium ? [] : [{ value: "", label: "– bitte wählen –" }]),
            ...c.tan_media.map((m) => ({ value: m, label: m })),
          ]}
          hint="Das Gerät, auf dem Sie Freigaben erhalten (z. B. Smartphone oder TAN-Generator)."
          disabled={!!pending}
        />
      )}
      {c.accounts.length > 0 && <AccountsTable connection={c} />}
      {c.runs.length > 0 && <RunsTable runs={c.runs} />}
      <p>
        <button
          className="btn small"
          disabled={!!pending || remove.isPending}
          onClick={() => {
            if (window.confirm(`Bankzugang „${c.label}“ löschen? Abgerufene Kontoauszüge bleiben erhalten.`))
              remove.mutate(undefined);
          }}
        >
          Bankzugang löschen
        </button>
      </p>
      {flow && <FlowDialog connection={c} flow={flow} onClose={() => setFlow(null)} />}
      {unlocking && <UnlockDialog connection={c} onClose={() => setUnlocking(false)} />}
    </section>
  );
}

function AccountsTable({ connection: c }: { connection: BankConnection }) {
  const accounts = useQuery({
    queryKey: ["finance-accounts"],
    queryFn: () => api.get<FinanceAccount[]>("/finance/accounts"),
  });
  const link = useAction(
    (v: { id: string; finance_account_id: string | null }) =>
      api.put(`/finance/banking/connections/${c.id}/accounts/${v.id}`, {
        finance_account_id: v.finance_account_id,
      }),
    KEYS,
  );
  return (
    <div className="table-wrap" role="region" aria-label={`Konten bei ${c.label}`} tabIndex={0}>
      <ErrorAlert error={link.error} />
      <table>
        <thead>
          <tr>
            <th>Konto bei der Bank</th>
            <th>IBAN</th>
            <th>Vereinskonto</th>
          </tr>
        </thead>
        <tbody>
          {c.accounts.map((a) => {
            const match = (accounts.data ?? []).find(
              (f) => f.kind === "bank" && f.active && f.iban === a.iban,
            );
            return (
              <tr key={a.id}>
                <td>{a.name}</td>
                <td>{a.iban}</td>
                <td>
                  {a.finance_account_id ? (
                    <>
                      <Link to={`/finanzen/konten/${a.finance_account_id}`}>{a.finance_account_name}</Link>{" "}
                      <button
                        className="btn small"
                        onClick={() => link.mutate({ id: a.id, finance_account_id: null })}
                      >
                        Lösen
                      </button>
                    </>
                  ) : match ? (
                    <button
                      className="btn small"
                      onClick={() => link.mutate({ id: a.id, finance_account_id: match.id })}
                    >
                      Mit „{match.name}“ verknüpfen
                    </button>
                  ) : (
                    <span className="muted small">
                      Kein Vereinskonto mit dieser IBAN. Legen Sie es unter Konten und Kassen an.
                    </span>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function RunsTable({ runs }: { runs: BankRun[] }) {
  return (
    <details>
      <summary>Letzte Vorgänge</summary>
      <div className="table-wrap" role="region" aria-label="Letzte Vorgänge" tabIndex={0}>
        <table>
          <thead>
            <tr>
              <th>Zeitpunkt</th>
              <th>Vorgang</th>
              <th>Stand</th>
              <th>Ergebnis</th>
            </tr>
          </thead>
          <tbody>
            {runs.map((r) => {
              const [label, cls] = RUN_STATE[r.state];
              return (
                <tr key={r.id}>
                  <td>{formatDateTime(r.created_at)}</td>
                  <td>
                    {RUN_KIND[r.kind]}
                    {r.simulation && <span className="badge warn"> Simulation</span>}
                    {r.date_from && r.date_to && (
                      <div className="small muted">
                        {formatDate(r.date_from)} – {formatDate(r.date_to)}
                      </div>
                    )}
                  </td>
                  <td>
                    <span className={cls}>{label}</span>
                  </td>
                  <td>
                    {r.statement_import_id ? (
                      <Link to={`/finanzen/importe/${r.statement_import_id}`}>Kontoauszug prüfen</Link>
                    ) : (
                      <span className="small">{r.error ?? ""}</span>
                    )}
                    <Messages messages={r.bank_messages} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </details>
  );
}

function UnlockDialog({ connection: c, onClose }: { connection: BankConnection; onClose: () => void }) {
  const [reason, setReason] = useState("");
  const unlock = useAction(() => api.post(`/finance/banking/connections/${c.id}/unlock`, { reason }), KEYS);
  return (
    <Dialog
      open
      title="Sperre zurücksetzen"
      onClose={onClose}
      footer={
        <>
          <button className="btn" onClick={onClose}>
            Abbrechen
          </button>
          <button
            className="btn primary"
            disabled={reason.trim().length < 3 || unlock.isPending}
            onClick={async () => {
              const ok = await unlock.mutateAsync(undefined).catch(() => null);
              if (ok) onClose();
            }}
          >
            Zurücksetzen
          </button>
        </>
      }
    >
      <ErrorAlert error={unlock.error} />
      <p>Setzen Sie die Sperre erst zurück, wenn die Bank Ihren Zugang wieder freigegeben hat.</p>
      <TextArea label="Begründung" value={reason} onChange={setReason} required maxLength={500} />
    </Dialog>
  );
}

/** Synchronisieren, Umsätze abrufen und Freigeben. PIN und TAN bleiben nur in diesem Dialog. */
function FlowDialog({
  connection: c,
  flow,
  onClose,
}: {
  connection: BankConnection;
  flow: Flow;
  onClose: () => void;
}) {
  const navigate = useNavigate();
  const [run, setRun] = useState<BankRun | null>(flow.kind === "approve" ? flow.run : null);
  const [pin, setPin] = useState("");
  const [tan, setTan] = useState("");
  const linked = c.accounts.filter((a) => a.finance_account_id);
  const [account, setAccount] = useState(linked[0]?.finance_account_id ?? "");
  const [from, setFrom] = useState(isoDaysAgo(30));
  const [to, setTo] = useState(isoDaysAgo(0));
  const start = useAction((body: Record<string, string>) => {
    const path = flow.kind === "sync" ? "sync" : "statement";
    return api.post<BankRun>(`/finance/banking/connections/${c.id}/${path}`, body);
  }, KEYS);
  const approve = useAction(
    (r: BankRun) =>
      api.post<BankRun>(`/finance/banking/runs/${r.id}/approve`, r.decoupled ? { pin } : { pin, tan }),
    KEYS,
  );
  const error = start.error || approve.error;

  function finished(r: BankRun) {
    setPin("");
    setTan("");
    setRun(r);
    if (r.state === "completed" && r.statement_import_id)
      navigate(`/finanzen/importe/${r.statement_import_id}`);
  }
  async function submit(e: FormEvent) {
    e.preventDefault();
    const r =
      run && run.state === "tan_required"
        ? await approve.mutateAsync(run).catch(() => null)
        : await start
            .mutateAsync(
              flow.kind === "statement"
                ? { pin, finance_account_id: account, date_from: from, date_to: to }
                : { pin },
            )
            .catch(() => null);
    if (r) finished(r);
  }

  const waiting = run?.state === "tan_required";
  const done = run && !waiting;
  const title =
    flow.kind === "statement" || run?.kind === "statement"
      ? "Umsätze abrufen"
      : `Synchronisieren: ${c.label}`;
  return (
    <Dialog
      open
      title={title}
      onClose={onClose}
      footer={
        <>
          <button className="btn" onClick={onClose}>
            {done ? "Schließen" : "Abbrechen"}
          </button>
          {!done && (
            <button
              className="btn primary"
              type="submit"
              form="bank-flow"
              disabled={start.isPending || approve.isPending}
            >
              {waiting ? (run?.decoupled ? "Freigabe prüfen" : "TAN senden") : "Weiter"}
            </button>
          )}
        </>
      }
    >
      <form id="bank-flow" onSubmit={submit} autoComplete="off">
        {c.simulation && <Alert kind="warn">Simulation – es besteht keine Verbindung zu einer Bank.</Alert>}
        <ErrorAlert error={error} />
        {done && run.state === "completed" && <Alert kind="ok">Abgeschlossen.</Alert>}
        {done && run.state !== "completed" && (
          <Alert kind="error">{run.error ?? RUN_STATE[run.state][0]}</Alert>
        )}
        {waiting && run.error && <Alert kind="info">{run.error}</Alert>}
        {waiting && <p>{run.tan_challenge}</p>}
        {waiting && run.tan_image && (
          <img
            className="tan-image"
            src={`${API}/finance/banking/runs/${run.id}/tan-image`}
            alt="Grafik zur Freigabe – mit der App oder dem Lesegerät der Bank scannen"
          />
        )}
        {run && <Messages messages={run.bank_messages} />}
        {!done && !waiting && flow.kind === "statement" && (
          <>
            <SelectField
              label="Vereinskonto"
              value={account}
              onChange={setAccount}
              options={linked.map((a) => ({
                value: a.finance_account_id ?? "",
                label: `${a.finance_account_name} (${a.iban})`,
              }))}
            />
            <Field
              label="Von"
              type="date"
              value={from}
              onChange={(e) => setFrom(e.target.value)}
              required
              error={fieldError(error, "date_from")}
            />
            <Field
              label="Bis"
              type="date"
              value={to}
              onChange={(e) => setTo(e.target.value)}
              required
              error={fieldError(error, "date_to")}
            />
          </>
        )}
        {!done && (
          <Field
            label="PIN"
            type="password"
            value={pin}
            onChange={(e) => setPin(e.target.value)}
            required
            maxLength={64}
            autoComplete="off"
            hint={
              waiting
                ? "Die PIN wird nicht gespeichert und deshalb für die Freigabe erneut abgefragt."
                : "Wird nicht gespeichert."
            }
          />
        )}
        {waiting && !run.decoupled && (
          <Field
            label="TAN"
            value={tan}
            onChange={(e) => setTan(e.target.value)}
            required
            maxLength={20}
            inputMode="numeric"
            autoComplete="one-time-code"
            error={fieldError(error, "tan")}
          />
        )}
      </form>
    </Dialog>
  );
}
