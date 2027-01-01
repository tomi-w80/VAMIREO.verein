import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../../api/client";
import { euroInput, formatEuro, parseEuro } from "../../api/contributions";
import {
  ACCOUNT_KIND_LABELS,
  signedAmount,
  type AccountKind,
  type AccountTransaction,
  type FinanceAccount,
  type FinanceAccountIn,
  type TransactionPage,
  type TxBrief,
} from "../../api/finance";
import { useAction } from "../../api/hooks";
import { StatementImportList, StatementUploadDialog } from "./StatementImportPage";
import { useAuth } from "../../auth/AuthContext";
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
} from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

const INVALIDATE = [
  ["finance-accounts"],
  ["finance-transactions"],
  ["receivables"],
  ["open-incoming"],
  ["payment-suggestions"],
  ["transfer-suggestions"],
];
const today = () => new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Berlin" });

export const useFinanceAccounts = () =>
  useQuery({ queryKey: ["finance-accounts"], queryFn: () => api.get<FinanceAccount[]>("/finance/accounts") });

/** Vereinskonten und Kassen (0.4.0): Stammdaten und Kontostand aus Anfangssaldo und erfassten Buchungen. */
export function AccountsPage() {
  const { can } = useAuth();
  const editable = can("finance.accounts.manage");
  const accounts = useFinanceAccounts();
  const [editing, setEditing] = useState<FinanceAccount | "new" | null>(null);
  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Konten und Kassen</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Die Konten des Vereins mit Kontostand. Bei Kassen erfassen Sie Einnahmen und Ausgaben im
            Kassenbuch. Bankumsätze kommen per Import von Kontoauszügen (CAMT, MT940, CSV) aus Ihrem
            Onlinebanking. Es besteht keine Verbindung zu einer Bank.
          </p>
        </div>
        {editable && (
          <button className="btn primary" type="button" onClick={() => setEditing("new")}>
            Neues Konto
          </button>
        )}
      </div>
      <section className="card" aria-labelledby="accounts-title">
        <h2 id="accounts-title">Konten</h2>
        <ErrorAlert error={accounts.error} />
        {accounts.isLoading ? (
          <Loading />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Bezeichnung</th>
                  <th>Art</th>
                  <th>IBAN</th>
                  <th>Kontostand</th>
                  <th>Letzte Buchung</th>
                  <th>Status</th>
                  <th>Aktionen</th>
                </tr>
              </thead>
              <tbody>
                {(accounts.data ?? []).map((a) => (
                  <tr key={a.id}>
                    <td>
                      <Link to={`/finanzen/konten/${a.id}`}>
                        <strong>{a.name}</strong>
                      </Link>
                      {a.note && <div className="small muted">{a.note}</div>}
                    </td>
                    <td>{ACCOUNT_KIND_LABELS[a.kind]}</td>
                    <td>
                      {a.iban_formatted ?? "–"}
                      {a.bank_name && <div className="small muted">{a.bank_name}</div>}
                    </td>
                    <td>
                      {formatEuro(a.balance)}
                      <BankBalance account={a} />
                    </td>
                    <td>{formatDate(a.last_booking_date)}</td>
                    <td>
                      <span className={`badge ${a.active ? "ok" : ""}`}>
                        {a.active ? "aktiv" : "deaktiviert"}
                      </span>
                    </td>
                    <td className="actions">
                      <Link className="btn small" to={`/finanzen/konten/${a.id}`}>
                        {a.kind === "cash" ? "Kassenbuch" : "Buchungen"}
                      </Link>
                      {editable && (
                        <button className="btn small" type="button" onClick={() => setEditing(a)}>
                          Bearbeiten
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
                {accounts.data?.length === 0 && (
                  <tr>
                    <td colSpan={7} className="muted">
                      Noch keine Konten angelegt.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </section>
      {editing && (
        <AccountDialog account={editing === "new" ? null : editing} onClose={() => setEditing(null)} />
      )}
    </>
  );
}

function AccountDialog({ account, onClose }: { account: FinanceAccount | null; onClose: () => void }) {
  const [form, setForm] = useState({
    kind: (account?.kind ?? "") as AccountKind | "",
    name: account?.name ?? "",
    iban: account?.iban_formatted ?? "",
    bic: account?.bic ?? "",
    bank_name: account?.bank_name ?? "",
    holder: account?.holder ?? "",
    opening_balance: euroInput(account?.opening_balance ?? "0.00"),
    opening_date: account?.opening_date ?? today(),
    active: account?.active ?? true,
    note: account?.note ?? "",
    short_code: account?.short_code ?? "",
  });
  const [missingKind, setMissingKind] = useState(false);
  const set = (k: keyof typeof form) => (v: string | boolean) => setForm({ ...form, [k]: v });
  const save = useAction(
    (body: FinanceAccountIn) =>
      account
        ? api.put<FinanceAccount>(`/finance/accounts/${account.id}`, { ...body, version: account.version })
        : api.post<FinanceAccount>("/finance/accounts", body),
    INVALIDATE,
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!form.kind) {
      setMissingKind(true);
      return;
    }
    setMissingKind(false);
    const bank = form.kind === "bank";
    const body: FinanceAccountIn = {
      kind: form.kind,
      name: form.name,
      iban: bank ? form.iban || null : null,
      bic: bank ? form.bic || null : null,
      bank_name: bank ? form.bank_name || null : null,
      holder: bank ? form.holder || null : null,
      opening_balance: parseEuro(form.opening_balance || "0"),
      opening_date: form.opening_date,
      active: form.active,
      note: form.note || null,
      short_code: form.short_code.trim().toUpperCase() || null,
    };
    if (await save.mutateAsync(body).catch(() => null)) onClose();
  }
  const err = (k: string) => fieldError(save.error, k);
  const locked = account?.has_transactions ?? false;
  return (
    <Dialog
      open
      title={account ? `Konto „${account.name}“ bearbeiten` : "Neues Konto"}
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button className="btn primary" type="submit" form="account-form" disabled={save.isPending}>
            Speichern
          </button>
        </>
      }
    >
      <form id="account-form" onSubmit={submit} noValidate>
        <ErrorAlert error={save.error} />
        <SelectField
          label="Art"
          value={form.kind}
          onChange={set("kind")}
          disabled={locked}
          options={[
            { value: "", label: "Bitte wählen" },
            { value: "bank", label: ACCOUNT_KIND_LABELS.bank },
            { value: "cash", label: ACCOUNT_KIND_LABELS.cash },
          ]}
          hint={locked ? "Das Konto hat Buchungen; die Art lässt sich nicht mehr ändern." : undefined}
          error={missingKind ? "Bitte wählen Sie Bankkonto oder Kasse." : err("kind")}
          required
        />
        <Field
          label="Bezeichnung"
          hint="z. B. „Girokonto Volksbank“ oder „Barkasse Vereinsheim“"
          value={form.name}
          onChange={(e) => set("name")(e.target.value)}
          error={err("name")}
          required
          maxLength={120}
        />
        <Field
          label="Kürzel für Belegnummern"
          hint="z. B. GIRO oder KASSE; leer = aus der Kontoart vorbelegt. Nach dem ersten Beleg nicht mehr änderbar."
          value={form.short_code}
          onChange={(e) => set("short_code")(e.target.value)}
          error={err("short_code")}
          maxLength={12}
        />
        {form.kind === "bank" && (
          <>
            <Field
              label="IBAN"
              value={form.iban}
              onChange={(e) => set("iban")(e.target.value)}
              error={err("iban")}
              autoComplete="off"
              required
            />
            <div className="row">
              <Field
                label="BIC (optional)"
                value={form.bic}
                onChange={(e) => set("bic")(e.target.value)}
                error={err("bic")}
                autoComplete="off"
              />
              <Field
                label="Bank (optional)"
                value={form.bank_name}
                onChange={(e) => set("bank_name")(e.target.value)}
                error={err("bank_name")}
                maxLength={120}
              />
            </div>
            <Field
              label="Kontoinhaber (optional)"
              value={form.holder}
              onChange={(e) => set("holder")(e.target.value)}
              error={err("holder")}
              maxLength={120}
            />
          </>
        )}
        <div className="row">
          <Field
            label="Anfangssaldo in €"
            hint="Kontostand am Anfangsdatum; negativ mit Minus"
            value={form.opening_balance}
            onChange={(e) => set("opening_balance")(e.target.value)}
            error={err("opening_balance")}
            inputMode="decimal"
          />
          <Field
            label="Anfangsdatum"
            type="date"
            value={form.opening_date}
            onChange={(e) => set("opening_date")(e.target.value)}
            error={err("opening_date")}
            required
          />
        </div>
        <TextArea
          label="Notiz (optional)"
          value={form.note}
          onChange={set("note")}
          error={err("note")}
          maxLength={500}
        />
        <label className="check">
          <input type="checkbox" checked={form.active} onChange={(e) => set("active")(e.target.checked)} />
          <span>Aktiv</span>
        </label>
      </form>
    </Dialog>
  );
}

/** Buchungen eines Kontos; bei Kassen das Kassenbuch mit Erfassung und Storno (K-1, K-2). */
export function AccountTransactionsPage() {
  const { id = "" } = useParams();
  const { can } = useAuth();
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const params = new URLSearchParams();
  if (from) params.set("date_from", from);
  if (to) params.set("date_to", to);
  const page = useQuery({
    queryKey: ["finance-transactions", id, from, to],
    queryFn: () => api.get<TransactionPage>(`/finance/accounts/${id}/transactions?${params.toString()}`),
  });
  const [entering, setEntering] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [reversing, setReversing] = useState<AccountTransaction | null>(null);
  const [linking, setLinking] = useState<AccountTransaction | null>(null);
  const [releasing, setReleasing] = useState<AccountTransaction | null>(null);
  const account = page.data?.account;
  const cashWritable = account?.kind === "cash" && account.active && can("finance.cash.write");
  const importer = account?.kind === "bank" && can("finance.statements.import");
  const reversible = (t: AccountTransaction) =>
    t.source === "import" ? can("finance.statements.import") : cashWritable;
  const transferable = can("finance.transfers.manage");
  const showActions = cashWritable || importer || transferable;
  return (
    <>
      <p>
        <Link to="/finanzen/konten">← Konten und Kassen</Link>
      </p>
      <ErrorAlert error={page.error} />
      {page.isLoading || !account ? (
        <Loading />
      ) : (
        <>
          <div className="page-head">
            <div>
              <div className="page-title">
                <h1>
                  {account.kind === "cash" ? `Kassenbuch: ${account.name}` : `Buchungen: ${account.name}`}
                </h1>
                <HelpLink />
              </div>
              <p className="muted">
                Anfangssaldo {formatEuro(account.opening_balance)} am {formatDate(account.opening_date)} ·
                Kontostand <strong>{formatEuro(account.balance)}</strong>
                {account.iban_formatted && <> · IBAN {account.iban_formatted}</>}
              </p>
              <BankBalance account={account} />
            </div>
            {cashWritable && (
              <button className="btn primary" type="button" onClick={() => setEntering(true)}>
                Buchung erfassen
              </button>
            )}
            {importer && account.active && (
              <button className="btn primary" type="button" onClick={() => setUploading(true)}>
                Kontoauszug importieren
              </button>
            )}
          </div>
          {account.kind === "bank" && (
            <Alert>
              Bankumsätze werden nicht von Hand erfasst, sondern aus Kontoauszügen (CAMT, MT940 oder CSV aus
              dem Onlinebanking) importiert. Es besteht keine Verbindung zu einer Bank.
            </Alert>
          )}
          <section className="card" aria-labelledby="tx-title">
            <h2 id="tx-title">Buchungen</h2>
            <div className="row">
              <Field label="Von" type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
              <Field label="Bis" type="date" value={to} onChange={(e) => setTo(e.target.value)} />
            </div>
            <div className="table-wrap" role="region" aria-label="Buchungen" tabIndex={0}>
              <table>
                <thead>
                  <tr>
                    <th>Datum</th>
                    <th>Verwendungszweck / Gegenseite</th>
                    <th>Einnahme</th>
                    <th>Ausgabe</th>
                    <th>Kontostand</th>
                    <th>Zuordnung</th>
                    {showActions && <th>Aktionen</th>}
                  </tr>
                </thead>
                <tbody>
                  {page.data!.items.map((t) => {
                    const incoming = !t.amount.startsWith("-");
                    return (
                      <tr key={t.id}>
                        <td>{formatDate(t.booking_date)}</td>
                        <td>
                          {t.purpose}
                          {(t.counterparty_name || t.counterparty_iban) && (
                            <div className="small muted">
                              {[t.counterparty_name, t.counterparty_iban].filter(Boolean).join(" · ")}
                            </div>
                          )}
                          {t.booking_text && <div className="small muted">{t.booking_text}</div>}
                          {t.source === "import" && t.import_id && (
                            <div className="small">
                              <Link to={`/finanzen/importe/${t.import_id}`}>aus Kontoauszug</Link>
                            </div>
                          )}
                          {t.reverses_id && (
                            <div className="small">Storno-Buchung, Grund: {t.reversal_reason}</div>
                          )}
                          {t.reversed && <span className="badge">storniert</span>}
                        </td>
                        <td>{incoming ? formatEuro(t.amount) : ""}</td>
                        <td>{incoming ? "" : formatEuro(t.amount.replace("-", ""))}</td>
                        <td>{formatEuro(t.running_balance)}</td>
                        <td className="small">
                          {t.transfer ? (
                            <>
                              <span className="badge">Umbuchung</span> {incoming ? "von" : "an"}{" "}
                              <Link to={`/finanzen/konten/${t.transfer.counterpart_account_id}`}>
                                {t.transfer.counterpart_account_name}
                              </Link>
                            </>
                          ) : (
                            t.allocated !== "0.00" && <>zugeordnet {formatEuro(t.allocated)}</>
                          )}
                          {t.unallocated !== "0.00" && (
                            <div className="muted">nicht zugeordnet {formatEuro(t.unallocated)}</div>
                          )}
                        </td>
                        {showActions && (
                          <td className="actions">
                            {reversible(t) &&
                              !t.transfer &&
                              !t.reverses_id &&
                              !t.reversed &&
                              t.allocated === "0.00" && (
                                <button className="btn small" type="button" onClick={() => setReversing(t)}>
                                  Stornieren
                                </button>
                              )}
                            {transferable && t.transfer && (
                              <button className="btn small" type="button" onClick={() => setReleasing(t)}>
                                Umbuchung lösen
                              </button>
                            )}
                            {transferable &&
                              !t.transfer &&
                              !t.reverses_id &&
                              !t.reversed &&
                              t.allocated === "0.00" && (
                                <button className="btn small" type="button" onClick={() => setLinking(t)}>
                                  Als Umbuchung
                                </button>
                              )}
                          </td>
                        )}
                      </tr>
                    );
                  })}
                  {page.data!.items.length === 0 && (
                    <tr>
                      <td colSpan={showActions ? 7 : 6} className="muted">
                        Keine Buchungen im gewählten Zeitraum.
                      </td>
                    </tr>
                  )}
                </tbody>
                <tfoot>
                  <tr>
                    <td colSpan={2}>Summe im Zeitraum</td>
                    <td>{formatEuro(page.data!.sum_in)}</td>
                    <td>{formatEuro(page.data!.sum_out.replace("-", ""))}</td>
                    <td colSpan={showActions ? 3 : 2} />
                  </tr>
                  {(page.data!.transfer_in !== "0.00" || page.data!.transfer_out !== "0.00") && (
                    <tr>
                      <td colSpan={2}>Umbuchungen (nicht in der Summe)</td>
                      <td>{formatEuro(page.data!.transfer_in)}</td>
                      <td>{formatEuro(page.data!.transfer_out.replace("-", ""))}</td>
                      <td colSpan={showActions ? 3 : 2} />
                    </tr>
                  )}
                </tfoot>
              </table>
            </div>
          </section>
          {account.kind === "bank" && <StatementImportList accountId={account.id} />}
        </>
      )}
      {entering && account && <CashEntryDialog account={account} onClose={() => setEntering(false)} />}
      {uploading && account && (
        <StatementUploadDialog account={account} onClose={() => setUploading(false)} />
      )}
      {reversing && <ReverseDialog tx={reversing} onClose={() => setReversing(null)} />}
      {linking && account && (
        <TransferDialog
          tx={linking}
          account={account}
          canCash={can("finance.cash.write")}
          onClose={() => setLinking(null)}
        />
      )}
      {releasing && <ReleaseTransferDialog tx={releasing} onClose={() => setReleasing(null)} />}
    </>
  );
}

/** Umsatz als Umbuchung verknüpfen (0.4.3): Gegenbuchung auf einem anderen Vereinskonto wählen oder in der Kasse
 * erzeugen (nur mit dem Recht für Kassenbuchungen). */
function TransferDialog({
  tx,
  account,
  canCash,
  onClose,
}: {
  tx: AccountTransaction;
  account: FinanceAccount;
  canCash: boolean;
  onClose: () => void;
}) {
  const candidates = useQuery({
    queryKey: ["transfer-candidates", tx.id],
    queryFn: () => api.get<TxBrief[]>(`/finance/transactions/${tx.id}/transfer-candidates`),
  });
  const accounts = useFinanceAccounts();
  const cashAccounts = canCash
    ? (accounts.data ?? []).filter((a) => a.kind === "cash" && a.active && a.id !== account.id)
    : [];
  const [choice, setChoice] = useState("");
  const [cashId, setCashId] = useState("");
  const [note, setNote] = useState("");
  const outgoing = tx.amount.startsWith("-");
  const save = useAction(() => {
    if (choice === "cash") {
      return api.post("/finance/transfers/cash", {
        transaction_id: tx.id,
        cash_account_id: cashId,
        note: note || null,
      });
    }
    const [outId, inId] = outgoing ? [tx.id, choice] : [choice, tx.id];
    return api.post("/finance/transfers", {
      out_transaction_id: outId,
      in_transaction_id: inId,
      note: note || null,
    });
  }, INVALIDATE);
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (await save.mutateAsync(undefined).catch(() => null)) onClose();
  }
  const ready = choice === "cash" ? cashId !== "" : choice !== "";
  return (
    <Dialog
      open
      title="Als Umbuchung verknüpfen"
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button
            className="btn primary"
            type="submit"
            form="transfer-form"
            disabled={!ready || save.isPending}
          >
            Verknüpfen
          </button>
        </>
      }
    >
      <form id="transfer-form" onSubmit={submit} noValidate>
        <ErrorAlert error={save.error ?? candidates.error} />
        <p>
          {formatDate(tx.booking_date)} · {tx.purpose} · {formatEuro(tx.amount)}
        </p>
        <p className="small muted">
          Eine Umbuchung zählt nicht als Einnahme oder Ausgabe. Gezeigt werden Gegenbuchungen mit umgekehrtem
          Betrag auf anderen Vereinskonten, höchstens 14 Tage auseinander.
        </p>
        {candidates.isLoading ? (
          <Loading />
        ) : (
          <fieldset className="plain">
            <legend>Gegenbuchung</legend>
            {(candidates.data ?? []).map((c) => (
              <label className="check" key={c.id}>
                <input
                  type="radio"
                  name="counterpart"
                  checked={choice === c.id}
                  onChange={() => setChoice(c.id)}
                />
                <span>
                  {formatDate(c.booking_date)} · {c.account_name} · {formatEuro(c.amount)} · {c.purpose}
                </span>
              </label>
            ))}
            {cashAccounts.length > 0 && account.kind === "bank" && (
              <label className="check">
                <input
                  type="radio"
                  name="counterpart"
                  checked={choice === "cash"}
                  onChange={() => setChoice("cash")}
                />
                <span>Gegenbuchung im Kassenbuch erzeugen ({outgoing ? "Abhebung" : "Einzahlung"})</span>
              </label>
            )}
            {(candidates.data ?? []).length === 0 &&
              !(cashAccounts.length > 0 && account.kind === "bank") && (
                <p className="muted">Keine passende Gegenbuchung gefunden.</p>
              )}
          </fieldset>
        )}
        {choice === "cash" && (
          <SelectField
            label="Kasse"
            value={cashId}
            onChange={setCashId}
            options={[
              { value: "", label: "Bitte wählen" },
              ...cashAccounts.map((a) => ({ value: a.id, label: a.name })),
            ]}
            error={fieldError(save.error, "cash_account_id")}
            required
          />
        )}
        <Field
          label="Notiz (optional)"
          value={note}
          onChange={(e) => setNote(e.target.value)}
          maxLength={300}
        />
      </form>
    </Dialog>
  );
}

function ReleaseTransferDialog({ tx, onClose }: { tx: AccountTransaction; onClose: () => void }) {
  const [reason, setReason] = useState("");
  const save = useAction(
    () => api.post(`/finance/transfers/${tx.transfer!.id}/release`, { reason }),
    INVALIDATE,
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (await save.mutateAsync(undefined).catch(() => null)) onClose();
  }
  return (
    <Dialog
      open
      title="Umbuchung lösen"
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button className="btn danger" type="submit" form="release-transfer-form" disabled={save.isPending}>
            Lösen
          </button>
        </>
      }
    >
      <form id="release-transfer-form" onSubmit={submit} noValidate>
        <ErrorAlert error={save.error} />
        <p>
          {formatDate(tx.booking_date)} · {tx.purpose} · {formatEuro(tx.amount)} ↔{" "}
          {tx.transfer?.counterpart_account_name}
        </p>
        <p className="small muted">
          Beide Buchungen bleiben bestehen; sie zählen danach wieder als Einnahme bzw. Ausgabe. Eine im
          Kassenbuch erzeugte Gegenbuchung stornieren Sie bei Bedarf dort.
        </p>
        <TextArea
          label="Grund"
          value={reason}
          onChange={setReason}
          error={fieldError(save.error, "reason")}
          required
          maxLength={500}
        />
      </form>
    </Dialog>
  );
}

function CashEntryDialog({ account, onClose }: { account: FinanceAccount; onClose: () => void }) {
  const [form, setForm] = useState({
    direction: "in" as "in" | "out",
    booking_date: today(),
    amount: "",
    purpose: "",
    counterparty_name: "",
  });
  const set = (k: keyof typeof form) => (v: string) => setForm({ ...form, [k]: v });
  const save = useAction(
    () =>
      api.post(`/finance/accounts/${account.id}/cash-entries`, {
        booking_date: form.booking_date,
        amount: signedAmount(form.direction, parseEuro(form.amount)),
        purpose: form.purpose,
        counterparty_name: form.counterparty_name || null,
      }),
    INVALIDATE,
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (await save.mutateAsync(undefined).catch(() => null)) onClose();
  }
  const err = (k: string) => fieldError(save.error, k);
  return (
    <Dialog
      open
      title={`Buchung im Kassenbuch „${account.name}“`}
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button className="btn primary" type="submit" form="cash-entry-form" disabled={save.isPending}>
            Buchen
          </button>
        </>
      }
    >
      <form id="cash-entry-form" onSubmit={submit} noValidate>
        <ErrorAlert error={save.error} />
        <SelectField
          label="Art"
          value={form.direction}
          onChange={set("direction")}
          options={[
            { value: "in", label: "Einnahme" },
            { value: "out", label: "Ausgabe" },
          ]}
        />
        <div className="row">
          <Field
            label="Datum"
            type="date"
            value={form.booking_date}
            onChange={(e) => set("booking_date")(e.target.value)}
            error={err("booking_date")}
            required
          />
          <Field
            label="Betrag in €"
            value={form.amount}
            onChange={(e) => set("amount")(e.target.value)}
            error={err("amount")}
            inputMode="decimal"
            required
          />
        </div>
        <Field
          label="Verwendungszweck"
          hint="z. B. „Beitrag 2027 bar“ oder „Briefmarken“"
          value={form.purpose}
          onChange={(e) => set("purpose")(e.target.value)}
          error={err("purpose")}
          required
          maxLength={500}
        />
        <Field
          label="Von / an (optional)"
          value={form.counterparty_name}
          onChange={(e) => set("counterparty_name")(e.target.value)}
          error={err("counterparty_name")}
          maxLength={140}
        />
        <p className="small muted">
          Buchungen lassen sich nicht ändern oder löschen. Einen Fehler korrigieren Sie mit „Stornieren“;
          dabei entsteht eine Gegenbuchung.
        </p>
      </form>
    </Dialog>
  );
}

function ReverseDialog({ tx, onClose }: { tx: AccountTransaction; onClose: () => void }) {
  const [reason, setReason] = useState("");
  const save = useAction(() => api.post(`/finance/transactions/${tx.id}/reverse`, { reason }), INVALIDATE);
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (await save.mutateAsync(undefined).catch(() => null)) onClose();
  }
  return (
    <Dialog
      open
      title="Buchung stornieren"
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button className="btn danger" type="submit" form="reverse-form" disabled={save.isPending}>
            Stornieren
          </button>
        </>
      }
    >
      <form id="reverse-form" onSubmit={submit} noValidate>
        <ErrorAlert error={save.error} />
        <p>
          {formatDate(tx.booking_date)} · {tx.purpose} · {formatEuro(tx.amount)}
        </p>
        <p className="small muted">
          Es entsteht eine Gegenbuchung mit heutigem Datum; die Buchung selbst bleibt sichtbar.
        </p>
        <TextArea
          label="Grund"
          value={reason}
          onChange={setReason}
          error={fieldError(save.error, "reason")}
          required
          maxLength={500}
        />
      </form>
    </Dialog>
  );
}

/** Kontostand laut Bank beim letzten Abruf mit Abweichung zum Stand in VAMIREO.verein (0.9.1, FT-4). */
function BankBalance({ account: a }: { account: FinanceAccount }) {
  if (a.bank_balance === null) return null;
  const diff = a.bank_balance_difference;
  return (
    <div className="small muted">
      laut Bank {formatEuro(a.bank_balance)} am {formatDate(a.bank_balance_date)}
      {diff !== null && Number(diff) !== 0 && (
        <>
          {" "}
          · <span className="badge warn">Abweichung {formatEuro(diff)}</span>
        </>
      )}
    </div>
  );
}
