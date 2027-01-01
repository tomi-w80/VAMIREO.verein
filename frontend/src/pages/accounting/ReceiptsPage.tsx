import { useQuery } from "@tanstack/react-query";
import { useState, type DragEvent, type FormEvent } from "react";
import { centsToApi, toCents, type BookingList } from "../../api/accounting";
import { api } from "../../api/client";
import { formatEuro } from "../../api/contributions";
import type { FinanceAccount } from "../../api/finance";
import { useAction } from "../../api/hooks";
import {
  ACCEPT,
  DOC_TYPES,
  MAX_BYTES,
  PREFILL_LABEL,
  fileUrl,
  formatSize,
  uploadForm,
  type DocType,
  type ReceiptDocument,
  type ReceiptDocumentDetail,
  type ReceiptDocumentList,
} from "../../api/receipts";
import { useAuth } from "../../auth/AuthContext";
import { formatDate } from "../../components/format";
import { Alert, Dialog, ErrorAlert, Field, Loading, SelectField, fieldError } from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

export const RECEIPT_INVALIDATE = [["documents"], ["document"], ["bookings"], ["booking-receipts"]];

/** Betrag „45,10“ → „45.10“ für die Schnittstelle; ungültige Eingaben gehen unverändert an den Server. */
export function moneyForApi(v: string): string {
  if (!v.trim()) return "";
  const c = toCents(v);
  return c === null ? v.trim() : centsToApi(c);
}

const STATUS_FILTERS = [
  { value: "inbox", label: "Belegeingang (nicht verknüpft)" },
  { value: "linked", label: "verknüpft" },
  { value: "", label: "alle" },
];

interface UploadResult {
  name: string;
  ok: boolean;
  message: string;
  id?: string;
}

/**
 * Finanzen → Belege (0.5.2, V-D-01, V-D-02): Belege hochladen (auch mehrere, per Ziehen und Ablegen), Angaben
 * pflegen, mit Umsätzen verknüpfen, Kontoauszüge als PDF ablegen. Nicht verknüpfte Belege bilden den Belegeingang
 * (P-15): Eingangsrechnungen warten dort, bis die Zahlung gebucht ist.
 */
export function ReceiptsPage() {
  const { can } = useAuth();
  const canWrite = can("documents.write");
  const [status, setStatus] = useState("inbox");
  const [docType, setDocType] = useState("");
  const [q, setQ] = useState("");
  const [discarded, setDiscarded] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const [statement, setStatement] = useState(false);
  const params = new URLSearchParams();
  if (status) params.set("status", status);
  if (docType) params.set("doc_type", docType);
  if (q.trim()) params.set("q", q.trim());
  if (discarded) params.set("include_discarded", "true");
  const list = useQuery({
    queryKey: ["documents", params.toString()],
    queryFn: () => api.get<ReceiptDocumentList>(`/accounting/documents?${params.toString()}`),
  });
  const counts = list.data?.counts ?? {};

  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Belege</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Legen Sie Rechnungen, Quittungen und Kontoauszüge als Datei ab und verknüpfen Sie sie mit den
            Umsätzen. Jede Datei wird vor dem Speichern auf Viren geprüft und verschlüsselt abgelegt; sie
            lässt sich danach nicht mehr verändern. Erlaubt sind PDF, XML (E-Rechnung), JPEG, PNG, WebP sowie
            Word und Excel ohne Makros, je höchstens 20 MB.
          </p>
        </div>
        {canWrite && (
          <button className="btn" type="button" onClick={() => setStatement(true)}>
            Kontoauszug (PDF) ablegen
          </button>
        )}
      </div>
      {canWrite && <UploadCard onOpen={setOpen} />}
      <section className="card" aria-label="Filter">
        <div className="row">
          <SelectField
            label="Anzeige"
            value={status}
            onChange={setStatus}
            options={STATUS_FILTERS.map((s) => ({
              value: s.value,
              label: s.value === "inbox" ? `${s.label} (${counts.inbox ?? 0})` : s.label,
            }))}
          />
          <SelectField
            label="Belegart"
            value={docType}
            onChange={setDocType}
            options={[{ value: "", label: "alle Belegarten" }, ...DOC_TYPES]}
          />
          <Field
            label="Suche"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Nummer, Aussteller, Datei"
          />
          <label className="check">
            <input type="checkbox" checked={discarded} onChange={(e) => setDiscarded(e.target.checked)} />{" "}
            verworfene anzeigen
          </label>
        </div>
      </section>
      <section className="card" aria-labelledby="docs-head">
        <h2 id="docs-head">Belege{list.data ? ` (${list.data.total})` : ""}</h2>
        <ErrorAlert error={list.error} />
        {list.isLoading ? (
          <Loading />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Datum</th>
                  <th>Belegart</th>
                  <th>Nummer und Aussteller</th>
                  <th className="num">Betrag</th>
                  <th>Datei</th>
                  <th>Verknüpft</th>
                  <th>Aktionen</th>
                </tr>
              </thead>
              <tbody>
                {(list.data?.items ?? []).map((d) => (
                  <DocRow key={d.id} d={d} onOpen={() => setOpen(d.id)} />
                ))}
                {list.data?.items.length === 0 && (
                  <tr>
                    <td colSpan={7} className="muted">
                      {status === "inbox" ? "Der Belegeingang ist leer." : "Keine Belege für diese Auswahl."}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </section>
      {open && <DocumentDialog id={open} onClose={() => setOpen(null)} canWrite={canWrite} />}
      {statement && <StatementDialog onClose={() => setStatement(false)} onDone={setOpen} />}
    </>
  );
}

function DocRow({ d, onOpen }: { d: ReceiptDocument; onOpen: () => void }) {
  const day = d.doc_type === "bank_statement" ? d.period_to : d.doc_date;
  return (
    <tr>
      <td>
        {d.doc_type === "bank_statement" && d.period_from && d.period_to
          ? `${formatDate(d.period_from)} – ${formatDate(d.period_to)}`
          : day
            ? formatDate(day)
            : "–"}
      </td>
      <td>
        {d.type_label}
        {d.einvoice_syntax && <span className="badge ok"> E-Rechnung</span>}
        {d.discarded_at && <span className="badge"> verworfen</span>}
      </td>
      <td>
        <strong>{d.number ?? d.statement_number ?? "–"}</strong>
        {(d.issuer ?? d.account_name) && <div className="small muted">{d.issuer ?? d.account_name}</div>}
        {d.description && <div className="small">{d.description}</div>}
      </td>
      <td className="num">{d.amount ? formatEuro(d.amount) : "–"}</td>
      <td className="small">
        {d.file_name}
        <div className="muted">{formatSize(d.file_size)}</div>
      </td>
      <td>
        {d.link_count > 0 ? `${d.link_count} Umsatz/Umsätze` : <span className="badge warn">offen</span>}
      </td>
      <td className="actions">
        <button className="btn small" type="button" onClick={onOpen}>
          Öffnen
        </button>
      </td>
    </tr>
  );
}

/** Mehrere Dateien nacheinander hochladen; Ergebnis je Datei. */
function useUploads() {
  const [results, setResults] = useState<UploadResult[]>([]);
  const [busy, setBusy] = useState(false);
  const upload = useAction(
    (fd: FormData) => api.post<ReceiptDocumentDetail>("/accounting/documents", fd),
    RECEIPT_INVALIDATE,
  );
  async function run(files: File[], fields: Record<string, string>) {
    setBusy(true);
    const out: UploadResult[] = [];
    for (const f of files) {
      if (f.size > MAX_BYTES) {
        out.push({ name: f.name, ok: false, message: "größer als 20 MB" });
        continue;
      }
      try {
        const d = await upload.mutateAsync(uploadForm(f, fields));
        const pre = d.prefilled.map((k) => PREFILL_LABEL[k] ?? k).join(", ");
        out.push({
          name: f.name,
          ok: true,
          id: d.id,
          message: pre ? `abgelegt; aus der E-Rechnung übernommen: ${pre}` : "abgelegt",
        });
      } catch (e) {
        out.push({ name: f.name, ok: false, message: e instanceof Error ? e.message : "fehlgeschlagen" });
      }
    }
    setResults(out);
    setBusy(false);
    return out;
  }
  return { run, results, busy };
}

function UploadCard({ onOpen }: { onOpen: (id: string) => void }) {
  const [type, setType] = useState("");
  const [over, setOver] = useState(false);
  const { run, results, busy } = useUploads();
  async function take(files: FileList | null) {
    if (!files || files.length === 0) return;
    await run(Array.from(files), { doc_type: type });
  }
  function drop(e: DragEvent) {
    e.preventDefault();
    setOver(false);
    void take(e.dataTransfer.files);
  }
  return (
    <section className="card" aria-labelledby="upload-head">
      <h2 id="upload-head">Belege hochladen</h2>
      <div className="row">
        <SelectField
          label="Belegart"
          value={type}
          onChange={setType}
          options={[
            { value: "", label: "automatisch (E-Rechnung) bzw. Sonstiges" },
            ...DOC_TYPES.filter((t) => t.value !== "bank_statement"),
          ]}
        />
      </div>
      <div
        className={`dropzone${over ? " over" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={drop}
      >
        <label htmlFor="receipt-files">Dateien auswählen oder hierher ziehen</label>
        <input
          id="receipt-files"
          type="file"
          multiple
          accept={ACCEPT}
          disabled={busy}
          onChange={(e) => {
            void take(e.target.files);
            e.target.value = "";
          }}
        />
      </div>
      {busy && <p role="status">Dateien werden geprüft und abgelegt …</p>}
      {results.length > 0 && (
        <ul className="plain" aria-label="Ergebnis des Uploads">
          {results.map((r, i) => (
            <li key={i} className={r.ok ? "" : "error"}>
              {r.name}: {r.message}
              {r.id && (
                <>
                  {" "}
                  <button className="btn small" type="button" onClick={() => onOpen(r.id!)}>
                    Angaben ergänzen
                  </button>
                </>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/**
 * Geschwärzte Kopien (0.5.4, P-13): Die Kopie wird von Hand außerhalb der Anwendung geschwärzt und hier zum
 * Original abgelegt. Sie wird nie mit Umsätzen verknüpft und ersetzt das Original nur im Nachweispaket eines
 * Förderprojekts, wenn dort „geschwärzte Kopien verwenden“ gewählt ist. Das Original bleibt unverändert.
 */
function RedactedCopies({ d, canWrite }: { d: ReceiptDocumentDetail; canWrite: boolean }) {
  const [file, setFile] = useState<File | null>(null);
  const upload = useAction(
    (fd: FormData) => api.post<ReceiptDocumentDetail>("/accounting/documents", fd),
    [...RECEIPT_INVALIDATE, ["document", d.id]],
  );
  const copies = d.redacted_copies ?? [];
  return (
    <>
      <h3>Geschwärzte Kopien</h3>
      <p className="small muted">
        Für die Vorlage beim Fördergeber: Schwärzen Sie eine Kopie von Hand (z. B. Namen Dritter) und legen
        Sie sie hier ab. Das Original bleibt unverändert und intern; die Kopie wird nie mit Umsätzen
        verknüpft.
      </p>
      {copies.length === 0 ? (
        <p className="muted">Keine geschwärzte Kopie abgelegt.</p>
      ) : (
        <ul className="plain">
          {copies.map((c) => (
            <li key={c.id}>
              <a href={fileUrl(c.id)}>{c.file_name}</a> · {formatDate(c.created_at.slice(0, 10))}
              {c.created_by_name && ` · ${c.created_by_name}`}
            </li>
          ))}
        </ul>
      )}
      {canWrite && (
        <div className="row">
          <div className="field">
            <label htmlFor={`redacted-${d.id}`}>Geschwärzte Kopie (Datei)</label>
            <input
              id={`redacted-${d.id}`}
              type="file"
              accept={ACCEPT}
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
          </div>
          <button
            className="btn"
            type="button"
            disabled={!file || upload.isPending}
            onClick={async () => {
              if (!file) return;
              if (await upload.mutateAsync(uploadForm(file, { redacted_of: d.id })).catch(() => null)) {
                setFile(null);
              }
            }}
          >
            Geschwärzte Kopie ablegen
          </button>
        </div>
      )}
      <ErrorAlert error={upload.error} />
    </>
  );
}

function StatementDialog({ onClose, onDone }: { onClose: () => void; onDone: (id: string) => void }) {
  const accounts = useQuery({
    queryKey: ["finance-accounts"],
    queryFn: () => api.get<FinanceAccount[]>("/finance/accounts"),
  });
  const banks = (accounts.data ?? []).filter((a) => a.kind === "bank");
  const [account, setAccount] = useState("");
  const [number, setNumber] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [opening, setOpening] = useState("");
  const [closing, setClosing] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const upload = useAction(
    (fd: FormData) => api.post<ReceiptDocumentDetail>("/accounting/documents", fd),
    RECEIPT_INVALIDATE,
  );
  const err = (k: string) => fieldError(upload.error, k);
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    const fd = uploadForm(file, {
      doc_type: "bank_statement",
      account_id: account || banks[0]?.id,
      statement_number: number,
      period_from: from,
      period_to: to,
      opening_balance: moneyForApi(opening),
      closing_balance: moneyForApi(closing),
    });
    const d = await upload.mutateAsync(fd).catch(() => null);
    if (d) {
      onClose();
      onDone(d.id);
    }
  }
  return (
    <Dialog
      open
      title="Kontoauszug (PDF) ablegen"
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button
            className="btn primary"
            type="submit"
            form="statement-form"
            disabled={!file || upload.isPending}
          >
            Ablegen
          </button>
        </>
      }
    >
      <form id="statement-form" onSubmit={submit} noValidate>
        <p className="muted">
          Der Kontoauszug wird mit allen Umsätzen des Kontos im angegebenen Zeitraum verknüpft, auch mit
          Umsätzen, die erst später importiert werden. Als Beleg einer Buchung zählt er nur, wenn Sie ihn dort
          zusätzlich von Hand anhängen.
        </p>
        <ErrorAlert error={upload.error} />
        {accounts.data && banks.length === 0 && (
          <Alert kind="warn">Es ist noch kein Bankkonto angelegt.</Alert>
        )}
        <SelectField
          label="Bankkonto"
          value={account || banks[0]?.id || ""}
          onChange={setAccount}
          options={banks.map((a) => ({ value: a.id, label: a.name }))}
          error={err("account_id")}
        />
        <div className="row">
          <Field
            label="Auszugsnummer"
            value={number}
            onChange={(e) => setNumber(e.target.value)}
            maxLength={40}
          />
          <Field
            label="Zeitraum von"
            type="date"
            required
            value={from}
            onChange={(e) => setFrom(e.target.value)}
            error={err("period_from")}
          />
          <Field
            label="Zeitraum bis"
            type="date"
            required
            value={to}
            onChange={(e) => setTo(e.target.value)}
            error={err("period_to")}
          />
        </div>
        <div className="row">
          <Field
            label="Anfangssaldo (optional)"
            inputMode="decimal"
            value={opening}
            onChange={(e) => setOpening(e.target.value)}
            error={err("opening_balance")}
          />
          <Field
            label="Endsaldo (optional)"
            inputMode="decimal"
            value={closing}
            onChange={(e) => setClosing(e.target.value)}
            error={err("closing_balance")}
          />
        </div>
        <div className="field">
          <label htmlFor="statement-pdf">Datei</label>
          <input
            id="statement-pdf"
            type="file"
            accept=".pdf"
            required
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
        </div>
      </form>
    </Dialog>
  );
}

/** Beleg ansehen, Angaben pflegen, verknüpfen, lösen, verwerfen. */
export function DocumentDialog({
  id,
  onClose,
  canWrite,
}: {
  id: string;
  onClose: () => void;
  canWrite: boolean;
}) {
  const doc = useQuery({
    queryKey: ["document", id],
    queryFn: () => api.get<ReceiptDocumentDetail>(`/accounting/documents/${id}`),
  });
  const d = doc.data;
  return (
    <Dialog
      open
      title={d ? `${d.type_label} ${d.number ?? d.statement_number ?? ""}`.trim() : "Beleg"}
      onClose={onClose}
    >
      <ErrorAlert error={doc.error} />
      {!d ? <Loading /> : <DocumentEditor key={d.version} d={d} canWrite={canWrite} onClose={onClose} />}
    </Dialog>
  );
}

function DocumentEditor({
  d,
  canWrite,
  onClose,
}: {
  d: ReceiptDocumentDetail;
  canWrite: boolean;
  onClose: () => void;
}) {
  const editable = canWrite && !d.frozen && !d.discarded_at;
  const statement = d.doc_type === "bank_statement";
  const [type, setType] = useState<DocType>(d.doc_type);
  const [number, setNumber] = useState(d.number ?? "");
  const [date, setDate] = useState(d.doc_date ?? "");
  const [issuer, setIssuer] = useState(d.issuer ?? "");
  const [description, setDescription] = useState(d.description ?? "");
  const [amount, setAmount] = useState(d.amount ? d.amount.replace(".", ",") : "");
  const [stNumber, setStNumber] = useState(d.statement_number ?? "");
  const [from, setFrom] = useState(d.period_from ?? "");
  const [to, setTo] = useState(d.period_to ?? "");
  const [reason, setReason] = useState("");
  const [removing, setRemoving] = useState<string | null>(null);
  const [discarding, setDiscarding] = useState(false);
  const save = useAction(
    (body: unknown) => api.put(`/accounting/documents/${d.id}`, body),
    RECEIPT_INVALIDATE,
  );
  const unlink = useAction(
    (linkId: string) => api.post(`/accounting/documents/${d.id}/links/${linkId}/remove`, { reason }),
    RECEIPT_INVALIDATE,
  );
  const discard = useAction(
    () => api.post(`/accounting/documents/${d.id}/discard`, { reason, version: d.version }),
    RECEIPT_INVALIDATE,
  );
  const err = (k: string) => fieldError(save.error, k);
  async function submit(e: FormEvent) {
    e.preventDefault();
    const body = statement
      ? {
          doc_type: "bank_statement",
          account_id: d.account_id,
          statement_number: stNumber || null,
          period_from: from || null,
          period_to: to || null,
          opening_balance: d.opening_balance,
          closing_balance: d.closing_balance,
          description: description || null,
          version: d.version,
        }
      : {
          doc_type: type,
          number: number || null,
          doc_date: date || null,
          issuer: issuer || null,
          description: description || null,
          amount: moneyForApi(amount) || null,
          version: d.version,
        };
    await save.mutateAsync(body).catch(() => null);
  }
  return (
    <>
      <ErrorAlert error={save.error ?? unlink.error ?? discard.error} />
      {d.prefilled.length > 0 && (
        <Alert kind="info">
          Aus der E-Rechnung übernommen: {d.prefilled.map((k) => PREFILL_LABEL[k] ?? k).join(", ")}. Bitte
          prüfen.
        </Alert>
      )}
      {d.discarded_at && (
        <Alert kind="warn">
          Verworfen am {formatDate(d.discarded_at.slice(0, 10))}: {d.discard_reason}. Die Datei wurde
          entfernt.
        </Alert>
      )}
      {d.frozen && !d.discarded_at && (
        <Alert kind="info">
          Der Beleg gehört zu einer festgeschriebenen Buchung oder einem abgeschlossenen Zeitraum. Die Angaben
          sind fest; weitere Verknüpfungen sind möglich.
        </Alert>
      )}
      <dl className="facts">
        <dt>Datei</dt>
        <dd>
          {d.file_name} ({formatSize(d.file_size)}
          {d.einvoice_syntax && `, E-Rechnung ${d.einvoice_syntax.toUpperCase()}`})
          {!d.discarded_at && (
            <>
              {" "}
              {d.previewable && (
                <a href={fileUrl(d.id, true)} target="_blank" rel="noopener noreferrer">
                  Anzeigen
                </a>
              )}{" "}
              <a href={fileUrl(d.id)}>Herunterladen</a>
            </>
          )}
        </dd>
        <dt>Abgelegt</dt>
        <dd>
          {formatDate(d.created_at.slice(0, 10))}
          {d.created_by_name && ` von ${d.created_by_name}`}
        </dd>
        <dt>Aufbewahren bis</dt>
        <dd>{formatDate(d.retain_until)}</dd>
        {statement && (
          <>
            <dt>Konto</dt>
            <dd>{d.account_name}</dd>
          </>
        )}
      </dl>
      <form onSubmit={submit} noValidate>
        <fieldset className="plain" disabled={!editable}>
          <legend className="sr-only">Angaben zum Beleg</legend>
          {statement ? (
            <div className="row">
              <Field
                label="Auszugsnummer"
                value={stNumber}
                onChange={(e) => setStNumber(e.target.value)}
                maxLength={40}
              />
              <Field
                label="Zeitraum von"
                type="date"
                value={from}
                onChange={(e) => setFrom(e.target.value)}
                error={err("period_from")}
              />
              <Field
                label="Zeitraum bis"
                type="date"
                value={to}
                onChange={(e) => setTo(e.target.value)}
                error={err("period_to")}
              />
            </div>
          ) : (
            <>
              <div className="row">
                <SelectField
                  label="Belegart"
                  value={type}
                  onChange={(v) => setType(v as DocType)}
                  options={DOC_TYPES.filter((t) => t.value !== "bank_statement")}
                />
                <Field
                  label="Nummer"
                  value={number}
                  onChange={(e) => setNumber(e.target.value)}
                  maxLength={100}
                />
                <Field
                  label="Datum"
                  type="date"
                  value={date}
                  onChange={(e) => setDate(e.target.value)}
                  error={err("doc_date")}
                />
              </div>
              <div className="row">
                <Field
                  label="Aussteller"
                  value={issuer}
                  onChange={(e) => setIssuer(e.target.value)}
                  maxLength={200}
                />
                <Field
                  label="Betrag laut Beleg"
                  inputMode="decimal"
                  value={amount}
                  onChange={(e) => setAmount(e.target.value)}
                  error={err("amount")}
                />
              </div>
            </>
          )}
          <Field
            label="Beschreibung"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            maxLength={500}
          />
          {editable && (
            <button className="btn primary" type="submit" disabled={save.isPending}>
              Angaben speichern
            </button>
          )}
        </fieldset>
      </form>
      <h3>Verknüpfte Umsätze</h3>
      {d.links.length === 0 ? (
        <p className="muted">Noch nicht verknüpft (Belegeingang).</p>
      ) : (
        <ul className="plain">
          {d.links.map((l) => (
            <li key={l.id}>
              {formatDate(l.booking_date)} · {l.account_name} · {formatEuro(l.amount)} ·{" "}
              {l.counterparty_name ?? l.purpose ?? "–"}
              {l.split_position && ` · Teilposition ${l.split_position}`}
              {l.source === "statement" && " · über den Zeitraum des Kontoauszugs"}
              {l.receipt_number && ` · Beleg ${l.receipt_number}`}
              {canWrite && l.removable && removing !== l.id && (
                <>
                  {" "}
                  <button className="btn small" type="button" onClick={() => setRemoving(l.id)}>
                    Lösen
                  </button>
                </>
              )}
              {removing === l.id && (
                <div className="row">
                  <Field
                    label="Grund für das Lösen"
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                    maxLength={500}
                  />
                  <button
                    className="btn"
                    type="button"
                    disabled={!reason.trim() || unlink.isPending}
                    onClick={async () => {
                      if (await unlink.mutateAsync(l.id).catch(() => null)) {
                        setRemoving(null);
                        setReason("");
                      }
                    }}
                  >
                    Verknüpfung lösen
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      {canWrite && !d.discarded_at && <LinkPicker docId={d.id} />}
      {!d.discarded_at && <RedactedCopies d={d} canWrite={canWrite} />}
      {canWrite && d.discardable && (
        <>
          <h3>Verwerfen</h3>
          {!discarding ? (
            <button className="btn" type="button" onClick={() => setDiscarding(true)}>
              Beleg verwerfen …
            </button>
          ) : (
            <div className="row">
              <Field
                label="Grund (z. B. falsche Datei)"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                maxLength={500}
              />
              <button
                className="btn danger"
                type="button"
                disabled={!reason.trim() || discard.isPending}
                onClick={async () => {
                  if (await discard.mutateAsync(undefined).catch(() => null)) onClose();
                }}
              >
                Verwerfen
              </button>
            </div>
          )}
          <p className="small muted">
            Nur möglich, solange der Beleg nie mit einem Umsatz verknüpft war. Die Datei wird entfernt, der
            Eintrag bleibt mit Grund sichtbar.
          </p>
        </>
      )}
    </>
  );
}

/** Umsatz suchen und mit dem Beleg verknüpfen (zuerst Umsätze ohne Beleg). */
function LinkPicker({ docId }: { docId: string }) {
  const [q, setQ] = useState("");
  const [all, setAll] = useState(false);
  const [split, setSplit] = useState("");
  const params = new URLSearchParams({ limit: "20" });
  if (!all) params.set("receipt", "missing");
  if (q.trim()) params.set("q", q.trim());
  const rows = useQuery({
    queryKey: ["bookings", "link-picker", params.toString()],
    queryFn: () => api.get<BookingList>(`/accounting/bookings?${params.toString()}`),
  });
  const link = useAction(
    (txId: string) =>
      api.post(`/accounting/documents/${docId}/links`, {
        transaction_id: txId,
        split_position: split ? Number(split) : null,
      }),
    RECEIPT_INVALIDATE,
  );
  return (
    <section aria-labelledby={`link-${docId}`}>
      <h3 id={`link-${docId}`}>Mit Umsatz verknüpfen</h3>
      <ErrorAlert error={link.error ?? rows.error} />
      <div className="row">
        <Field
          label="Umsatz suchen"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Gegenpartei, Text"
        />
        <Field
          label="Teilposition (optional)"
          type="number"
          min={1}
          value={split}
          onChange={(e) => setSplit(e.target.value)}
        />
        <label className="check">
          <input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} /> auch Umsätze mit
          Beleg
        </label>
      </div>
      {rows.data && rows.data.items.length === 0 && <p className="muted">Kein passender Umsatz.</p>}
      <ul className="plain">
        {(rows.data?.items ?? []).map((r) => (
          <li key={r.transaction_id}>
            {formatDate(r.booking_date)} · {r.account_name} · {formatEuro(r.amount)} ·{" "}
            {r.counterparty_name ?? r.purpose ?? "–"}{" "}
            <button
              className="btn small"
              type="button"
              disabled={link.isPending}
              onClick={() => link.mutate(r.transaction_id)}
              aria-label={`Mit Umsatz vom ${formatDate(r.booking_date)} über ${formatEuro(r.amount)} verknüpfen`}
            >
              Verknüpfen
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
