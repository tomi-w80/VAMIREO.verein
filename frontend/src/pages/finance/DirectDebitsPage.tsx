import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../../api/client";
import { formatEuro } from "../../api/contributions";
import {
  BATCH_BADGE,
  ITEM_BADGE,
  sumAmounts,
  type BatchBrief,
  type BatchDetail,
  type DebitCandidate,
  type DebitItem,
  type DebitMeta,
  type OpenCredit,
  type ReturnDebit,
} from "../../api/directDebits";
import { useAction } from "../../api/hooks";
import { downloadUrl } from "../../api/members";
import { formatDate, formatDateTime } from "../../components/format";
import { Alert, Dialog, ErrorAlert, Field, Loading, SelectField, useConfirm } from "../../components/ui";
import { useFinanceAccounts } from "./AccountsPage";
import { HelpLink } from "../../components/help/HelpLink";

const BASE = "/finance/direct-debits";
const INVALIDATE = [
  ["debit-batches"],
  ["debit-batch"],
  ["debit-candidates"],
  ["receivables"],
  ["open-incoming"],
];

const useDebitMeta = () =>
  useQuery({ queryKey: ["debit-meta"], queryFn: () => api.get<DebitMeta>(`${BASE}/meta`) });

/**
 * Finanzen → Lastschriften (0.4.2): Stapel vorbereiten, freigeben, als Datei pain.008.001.08 exportieren und im
 * Onlinebanking selbst hochladen. Keine Verbindung zur Bank.
 */
export function DirectDebitsPage() {
  const meta = useDebitMeta();
  const batches = useQuery({
    queryKey: ["debit-batches"],
    queryFn: () => api.get<BatchBrief[]>(`${BASE}/batches`),
  });
  const [creating, setCreating] = useState(false);
  if (meta.isLoading) return <Loading />;
  if (meta.error) return <ErrorAlert error={meta.error} />;
  const m = meta.data!;
  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Lastschriften</h1>
            <HelpLink />
          </div>
          <p className="muted">
            SEPA-Basislastschrift für Rechnungen mit Zahlungsart Lastschrift: Stapel je Einzugstag
            vorbereiten, freigeben und als Datei (pain.008.001.08) exportieren. Die Datei laden Sie selbst im
            Onlinebanking hoch; die Anwendung verbindet sich nicht mit der Bank.
          </p>
        </div>
        {m.can_prepare && (
          <button className="btn primary" type="button" onClick={() => setCreating(true)}>
            Stapel vorbereiten
          </button>
        )}
      </div>
      {m.creditor_id_missing && (
        <Alert kind="warn">
          Die Gläubiger-Identifikationsnummer des Vereins fehlt (sys → Organisation). Ohne sie lassen sich
          keine Mandate erfassen und keine Lastschriften erzeugen.
        </Alert>
      )}
      <section className="card">
        <ErrorAlert error={batches.error} />
        {batches.isLoading ? (
          <Loading />
        ) : (
          <div className="table-wrap" role="region" aria-label="Lastschriftstapel" tabIndex={0}>
            <table>
              <thead>
                <tr>
                  <th>Einzugstag</th>
                  <th>Konto</th>
                  <th>Positionen</th>
                  <th className="num">Summe</th>
                  <th>Status</th>
                  <th>Angelegt</th>
                </tr>
              </thead>
              <tbody>
                {(batches.data ?? []).map((b) => (
                  <tr key={b.id}>
                    <td>
                      <Link to={`/finanzen/lastschriften/${b.id}`}>{formatDate(b.collection_date)}</Link>
                    </td>
                    <td>{b.account_name}</td>
                    <td>{b.count}</td>
                    <td className="num">{formatEuro(b.total)}</td>
                    <td>
                      <span className={BATCH_BADGE[b.status]}>{m.batch_statuses[b.status]}</span>
                    </td>
                    <td>
                      {formatDateTime(b.created_at)}
                      {b.created_by && <div className="small muted">{b.created_by}</div>}
                    </td>
                  </tr>
                ))}
                {batches.data?.length === 0 && (
                  <tr>
                    <td colSpan={6} className="muted">
                      Noch kein Lastschriftstapel.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </section>
      {creating && <CreateBatchDialog meta={m} onClose={() => setCreating(false)} />}
    </>
  );
}

function CreateBatchDialog({ meta, onClose }: { meta: DebitMeta; onClose: () => void }) {
  const navigate = useNavigate();
  const accounts = useFinanceAccounts();
  const banks = (accounts.data ?? []).filter((a) => a.kind === "bank" && a.active);
  const [date, setDate] = useState(meta.suggested_date);
  const [accountId, setAccountId] = useState("");
  const [selected, setSelected] = useState<Set<string> | null>(null);
  const [note, setNote] = useState("");
  const candidates = useQuery({
    queryKey: ["debit-candidates", date],
    queryFn: () => api.get<DebitCandidate[]>(`${BASE}/candidates?collection_date=${date}`),
    enabled: !!date,
  });
  const possible = (candidates.data ?? []).filter((c) => !c.problem);
  const chosen = selected ?? new Set(possible.map((c) => c.invoice_id));
  const account = accountId || banks[0]?.id || "";
  const create = useAction(
    () =>
      api.post<BatchDetail>(`${BASE}/batches`, {
        creditor_account_id: account,
        collection_date: date,
        invoice_ids: [...chosen],
        note: note.trim() || null,
      }),
    INVALIDATE,
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    const b = await create.mutateAsync(undefined).catch(() => null);
    if (b) navigate(`/finanzen/lastschriften/${b.id}`);
  }
  const toggle = (id: string) => {
    const next = new Set(chosen);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setSelected(next);
  };
  const total = sumAmounts(possible.filter((c) => chosen.has(c.invoice_id)).map((c) => c.amount));
  return (
    <Dialog
      open
      title="Lastschriftstapel vorbereiten"
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button
            className="btn primary"
            type="submit"
            form="batch-form"
            disabled={create.isPending || chosen.size === 0 || !account}
          >
            Stapel anlegen ({chosen.size}, {formatEuro(total)})
          </button>
        </>
      }
    >
      <form id="batch-form" onSubmit={submit} noValidate>
        <ErrorAlert error={create.error ?? candidates.error ?? accounts.error} />
        <p className="small muted">
          Eingezogen werden festgeschriebene Rechnungen mit Zahlungsart Lastschrift, die am Einzugstag fällig
          sind, deren Vorabinformation ({meta.prenotification_days} Tage ab Versand) abgelaufen ist und für
          die ein gültiges Mandat vorliegt. Der Einzugstag muss ein Bankarbeitstag sein.
        </p>
        <div className="row">
          <Field
            label="Einzugstag"
            type="date"
            required
            value={date}
            onChange={(e) => {
              setDate(e.target.value);
              setSelected(null);
            }}
          />
          <SelectField
            label="Konto des Vereins"
            value={account}
            onChange={setAccountId}
            options={banks.map((a) => ({ value: a.id, label: `${a.name} (${a.iban_formatted ?? ""})` }))}
          />
        </div>
        {banks.length === 0 && !accounts.isLoading && (
          <Alert kind="warn">Bitte zuerst unter „Konten und Kassen“ ein Bankkonto anlegen.</Alert>
        )}
        {candidates.isLoading ? (
          <Loading />
        ) : (
          <div className="table-wrap" role="region" aria-label="Rechnungen zum Einzug" tabIndex={0}>
            <table>
              <thead>
                <tr>
                  <th>
                    <span className="sr-only">Auswahl</span>
                  </th>
                  <th>Rechnung</th>
                  <th>Zahler</th>
                  <th>Mandat</th>
                  <th>Fällig</th>
                  <th className="num">Betrag</th>
                  <th>Hinweis</th>
                </tr>
              </thead>
              <tbody>
                {(candidates.data ?? []).map((c) => (
                  <tr key={c.invoice_id} className={c.problem ? "muted" : undefined}>
                    <td>
                      <input
                        type="checkbox"
                        aria-label={`Rechnung ${c.number ?? ""} einziehen`}
                        disabled={!!c.problem}
                        checked={!c.problem && chosen.has(c.invoice_id)}
                        onChange={() => toggle(c.invoice_id)}
                      />
                    </td>
                    <td>{c.number}</td>
                    <td>
                      {c.name}
                      {c.member_number && <div className="small muted">{c.member_number}</div>}
                    </td>
                    <td className="mono">{c.mandate_reference ?? "–"}</td>
                    <td>{formatDate(c.due_date)}</td>
                    <td className="num">{formatEuro(c.amount)}</td>
                    <td className="small">{c.problem ?? "möglich"}</td>
                  </tr>
                ))}
                {candidates.data?.length === 0 && (
                  <tr>
                    <td colSpan={7} className="muted">
                      Keine offene Rechnung mit Zahlungsart Lastschrift.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
        <Field
          label="Notiz (optional)"
          value={note}
          maxLength={500}
          onChange={(e) => setNote(e.target.value)}
        />
      </form>
    </Dialog>
  );
}

// ------------------------------------------------------------------------------------------- Stapel

export function DirectDebitBatchPage() {
  const { id } = useParams();
  const meta = useDebitMeta();
  const q = useQuery({
    queryKey: ["debit-batch", id],
    queryFn: () => api.get<BatchDetail>(`${BASE}/batches/${id}`),
  });
  const [cancelling, setCancelling] = useState(false);
  const [booking, setBooking] = useState(false);
  const [returning, setReturning] = useState<DebitItem | null>(null);
  const [matched, setMatched] = useState<number | null>(null);
  const { confirm, element } = useConfirm();
  const post = (path: string, body: Record<string, unknown> = {}) =>
    api.post<BatchDetail>(`${BASE}/batches/${id}/${path}`, { version: q.data!.version, ...body });
  const approve = useAction(() => post("approve"), INVALIDATE);
  const exportFile = useAction(() => post("export"), INVALIDATE);
  const match = useAction(
    () => post("match").then((r) => setMatched((r as BatchDetail & { matched: number }).matched)),
    INVALIDATE,
  );
  const removeItem = useAction((item: DebitItem) => post(`items/${item.id}/remove`), INVALIDATE);
  if (q.isLoading || meta.isLoading) return <Loading />;
  if (q.error || meta.error) return <ErrorAlert error={q.error ?? meta.error} />;
  const b = q.data!;
  const m = meta.data!;
  const error = approve.error ?? exportFile.error ?? match.error ?? removeItem.error;
  return (
    <>
      <div className="page-head">
        <div>
          <p className="small">
            <Link to="/finanzen/lastschriften">← Lastschriften</Link>
          </p>
          <div className="page-title">
            <h1>Lastschrift zum {formatDate(b.collection_date)}</h1>
            <HelpLink />
          </div>
          <p className="muted">
            {b.account_name} · {b.count} Positionen · {formatEuro(b.total)} ·{" "}
            <span className={BATCH_BADGE[b.status]}>{m.batch_statuses[b.status]}</span>
          </p>
        </div>
        <div className="actions">
          {b.status === "prepared" && m.can_approve && (
            <button
              className="btn primary"
              type="button"
              disabled={approve.isPending || b.approval_blocked}
              title={b.approval_blocked ? "Vier-Augen-Prinzip: Freigabe durch eine zweite Person" : undefined}
              onClick={() => approve.mutate(undefined)}
            >
              Freigeben
            </button>
          )}
          {b.status === "approved" && m.can_prepare && (
            <button
              className="btn primary"
              type="button"
              disabled={exportFile.isPending}
              onClick={async () => {
                if (
                  await confirm(
                    "Datei erzeugen? Danach gilt der Stapel als exportiert, die Mandate als genutzt, und der Stapel lässt sich nicht mehr verwerfen.",
                  )
                )
                  exportFile.mutate(undefined);
              }}
            >
              Datei erzeugen
            </button>
          )}
          {b.file_name && m.can_prepare && (
            <button className="btn" type="button" onClick={() => downloadUrl(`${BASE}/batches/${b.id}/file`)}>
              Datei herunterladen
            </button>
          )}
          {b.status === "exported" && m.can_prepare && (
            <>
              <button className="btn" type="button" onClick={() => setBooking(true)}>
                Sammelgutschrift zuordnen
              </button>
              <button
                className="btn"
                type="button"
                disabled={match.isPending}
                onClick={() => match.mutate(undefined)}
              >
                Einzelgutschriften suchen
              </button>
            </>
          )}
          {(b.status === "prepared" || b.status === "approved") && m.can_prepare && (
            <button className="btn danger" type="button" onClick={() => setCancelling(true)}>
              Verwerfen
            </button>
          )}
        </div>
      </div>
      <ErrorAlert error={error} />
      {b.approval_blocked && b.status === "prepared" && (
        <Alert kind="info">
          Vier-Augen-Prinzip: Sie haben diesen Stapel vorbereitet. Die Freigabe übernimmt eine zweite Person.
        </Alert>
      )}
      {b.status === "exported" && (
        <Alert kind="info">
          Laden Sie die Datei im Onlinebanking hoch (Sammellastschrift/SEPA-Datei). Sobald die Gutschrift im
          Kontoauszug steht, ordnen Sie sie hier zu; zurückgegebene Lastschriften erfassen Sie je Position.
        </Alert>
      )}
      {matched !== null && (
        <Alert kind={matched ? "ok" : "info"}>
          {matched
            ? `${matched} Position(en) über die Ende-zu-Ende-Referenz zugeordnet.`
            : "Keine passende Einzelgutschrift gefunden."}
        </Alert>
      )}
      <section className="card">
        <dl className="facts">
          <dt>Nachrichten-ID</dt>
          <dd className="mono">{b.message_id ?? "–"}</dd>
          <dt>Datei</dt>
          <dd>
            {b.file_name ?? "noch nicht erzeugt"}
            {b.file_sha256 && <div className="small muted mono">SHA-256 {b.file_sha256}</div>}
          </dd>
          <dt>Vorbereitet</dt>
          <dd>
            {formatDateTime(b.created_at)} {b.created_by && `· ${b.created_by}`}
          </dd>
          {b.approved_at && (
            <>
              <dt>Freigegeben</dt>
              <dd>
                {formatDateTime(b.approved_at)} {b.approved_by && `· ${b.approved_by}`}
              </dd>
            </>
          )}
          {b.exported_at && (
            <>
              <dt>Exportiert</dt>
              <dd>
                {formatDateTime(b.exported_at)} {b.exported_by && `· ${b.exported_by}`}
              </dd>
            </>
          )}
          {b.cancelled_at && (
            <>
              <dt>Verworfen</dt>
              <dd>
                {formatDateTime(b.cancelled_at)} · {b.cancel_reason}
              </dd>
            </>
          )}
          {b.note && (
            <>
              <dt>Notiz</dt>
              <dd>{b.note}</dd>
            </>
          )}
        </dl>
      </section>
      <section className="card">
        <h2 className="h4">Positionen</h2>
        <div className="table-wrap" role="region" aria-label="Positionen des Stapels" tabIndex={0}>
          <table>
            <thead>
              <tr>
                <th>Rechnung</th>
                <th>Zahler</th>
                <th>Konto</th>
                <th>Mandat</th>
                <th>Referenz</th>
                <th className="num">Betrag</th>
                <th>Status</th>
                <th>Aktionen</th>
              </tr>
            </thead>
            <tbody>
              {b.items.map((i) => (
                <tr key={i.id}>
                  <td>
                    <Link to={`/mitglieder/${i.contact_id}`}>{i.invoice_number}</Link>
                  </td>
                  <td>{i.debtor_name}</td>
                  <td className="mono">{i.iban_masked}</td>
                  <td className="mono">{i.mandate_reference}</td>
                  <td className="mono small">{i.end_to_end_id}</td>
                  <td className="num">{formatEuro(i.amount)}</td>
                  <td>
                    <span className={ITEM_BADGE[i.status]}>{m.item_statuses[i.status]}</span>
                    {i.status === "returned" && (
                      <div className="small muted">
                        {[
                          i.return_reason_code &&
                            (m.return_reasons[i.return_reason_code] ?? i.return_reason_code),
                          i.return_note,
                        ]
                          .filter(Boolean)
                          .join(" · ")}
                      </div>
                    )}
                  </td>
                  <td className="actions">
                    {b.status === "prepared" && i.status === "pending" && m.can_prepare && (
                      <button
                        className="btn small"
                        type="button"
                        onClick={async () => {
                          if (await confirm(`Rechnung ${i.invoice_number} aus dem Stapel entfernen?`))
                            removeItem.mutate(i);
                        }}
                      >
                        Entfernen
                      </button>
                    )}
                    {(b.status === "exported" || b.status === "booked") &&
                      (i.status === "pending" || i.status === "paid") &&
                      m.can_prepare && (
                        <button className="btn small" type="button" onClick={() => setReturning(i)}>
                          Rücklastschrift
                        </button>
                      )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      {cancelling && <CancelDialog batch={b} onClose={() => setCancelling(false)} />}
      {booking && <BookDialog batch={b} onClose={() => setBooking(false)} />}
      {returning && <ReturnDialog batch={b} item={returning} meta={m} onClose={() => setReturning(null)} />}
      {element}
    </>
  );
}

function CancelDialog({ batch, onClose }: { batch: BatchDetail; onClose: () => void }) {
  const [reason, setReason] = useState("");
  const save = useAction(
    () => api.post(`${BASE}/batches/${batch.id}/cancel`, { version: batch.version, reason }),
    INVALIDATE,
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (await save.mutateAsync(undefined).catch(() => null)) onClose();
  }
  return (
    <Dialog
      open
      title="Stapel verwerfen"
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button className="btn primary danger" type="submit" form="cancel-form" disabled={save.isPending}>
            Verwerfen
          </button>
        </>
      }
    >
      <form id="cancel-form" onSubmit={submit} noValidate>
        <ErrorAlert error={save.error} />
        <p>Die Rechnungen werden wieder frei und können in einen neuen Stapel übernommen werden.</p>
        <Field
          label="Grund"
          required
          value={reason}
          maxLength={500}
          onChange={(e) => setReason(e.target.value)}
        />
      </form>
    </Dialog>
  );
}

function BookDialog({ batch, onClose }: { batch: BatchDetail; onClose: () => void }) {
  const credits = useQuery({
    queryKey: ["debit-credits", batch.id],
    queryFn: () => api.get<OpenCredit[]>(`${BASE}/batches/${batch.id}/credits`),
  });
  const [txId, setTxId] = useState("");
  const pending = sumAmounts(batch.items.filter((i) => i.status === "pending").map((i) => i.amount));
  const save = useAction(
    () =>
      api.post(`${BASE}/batches/${batch.id}/book`, {
        version: batch.version,
        transaction_id: txId || credits.data?.[0]?.id,
      }),
    INVALIDATE,
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (await save.mutateAsync(undefined).catch(() => null)) onClose();
  }
  return (
    <Dialog
      open
      title="Sammelgutschrift zuordnen"
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button
            className="btn primary"
            type="submit"
            form="book-form"
            disabled={save.isPending || !credits.data?.length}
          >
            Zuordnen
          </button>
        </>
      }
    >
      <form id="book-form" onSubmit={submit} noValidate>
        <ErrorAlert error={save.error ?? credits.error} />
        <p>
          Offene Positionen: {formatEuro(pending)}. Wählen Sie die Gutschrift aus dem importierten
          Kontoauszug; jede offene Position wird ihrer Rechnung zugeordnet.
        </p>
        {credits.isLoading ? (
          <Loading />
        ) : credits.data?.length ? (
          <SelectField
            label="Gutschrift"
            value={txId || credits.data[0]?.id || ""}
            onChange={setTxId}
            options={credits.data.map((c) => ({
              value: c.id,
              label: `${formatDate(c.booking_date)} · ${formatEuro(c.amount)} (Rest ${formatEuro(c.rest)}) · ${c.purpose ?? c.counterparty_name ?? ""}`,
            }))}
          />
        ) : (
          <Alert kind="info">
            Kein passender Zahlungseingang auf dem Konto. Bitte zuerst den Kontoauszug importieren.
          </Alert>
        )}
      </form>
    </Dialog>
  );
}

function ReturnDialog({
  batch,
  item,
  meta,
  onClose,
}: {
  batch: BatchDetail;
  item: DebitItem;
  meta: DebitMeta;
  onClose: () => void;
}) {
  const debits = useQuery({
    queryKey: ["debit-returns", batch.id],
    queryFn: () => api.get<ReturnDebit[]>(`${BASE}/batches/${batch.id}/return-debits`),
    enabled: item.status === "paid",
  });
  const [code, setCode] = useState("MD06");
  const [note, setNote] = useState("");
  const [txId, setTxId] = useState("");
  const save = useAction(
    () =>
      api.post(`${BASE}/batches/${batch.id}/items/${item.id}/return`, {
        version: batch.version,
        reason_code: code || null,
        note: note.trim() || null,
        return_transaction_id: txId || null,
      }),
    INVALIDATE,
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (await save.mutateAsync(undefined).catch(() => null)) onClose();
  }
  return (
    <Dialog
      open
      title={`Rücklastschrift ${item.invoice_number ?? ""}`}
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button className="btn primary" type="submit" form="return-form" disabled={save.isPending}>
            Erfassen
          </button>
        </>
      }
    >
      <form id="return-form" onSubmit={submit} noValidate>
        <ErrorAlert error={save.error ?? debits.error} />
        <p>
          Die Rechnung über {formatEuro(item.amount)} ist danach wieder offen. Gebühren der Bank werden dem
          Mitglied nicht berechnet.
        </p>
        <SelectField
          label="Rückgabegrund"
          value={code}
          onChange={setCode}
          options={[
            ...Object.entries(meta.return_reasons).map(([k, v]) => ({ value: k, label: `${k} – ${v}` })),
            { value: "", label: "anderer Grund (Notiz)" },
          ]}
        />
        <Field
          label="Notiz (optional)"
          value={note}
          maxLength={500}
          onChange={(e) => setNote(e.target.value)}
        />
        {item.status === "paid" && (
          <SelectField
            label="Rückbuchung im Kontoauszug (optional)"
            value={txId}
            onChange={setTxId}
            hint="Die Rückbuchung wird mit der Gutschrift verrechnet, damit der Betrag nicht erneut zugeordnet wird."
            options={[
              { value: "", label: "noch nicht im Kontoauszug" },
              ...(debits.data ?? []).map((d) => ({
                value: d.id,
                label: `${formatDate(d.booking_date)} · ${formatEuro(d.amount)} · ${d.purpose ?? ""}`,
              })),
            ]}
          />
        )}
      </form>
    </Dialog>
  );
}
