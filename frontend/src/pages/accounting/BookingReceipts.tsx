import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../../api/client";
import { formatEuro } from "../../api/contributions";
import { useAction } from "../../api/hooks";
import {
  ACCEPT,
  DOC_TYPES,
  MAX_BYTES,
  RECEIPT_STATUS,
  docLabel,
  fileUrl,
  uploadForm,
  type ReceiptDocumentDetail,
  type ReceiptDocumentList,
  type TransactionReceipts,
} from "../../api/receipts";
import { useAuth } from "../../auth/AuthContext";
import { formatDate } from "../../components/format";
import { Alert, ErrorAlert, Field, SelectField } from "../../components/ui";
import { RECEIPT_INVALIDATE } from "./ReceiptsPage";

/**
 * Belege einer Buchung im Buchungsdialog (0.5.2, V-D-02): ansehen, neue Datei anhängen, Beleg aus dem
 * Belegeingang verknüpfen, „Beleg nicht nötig“ mit Grund. Verknüpfungen lösen erfolgt unter Finanzen → Belege.
 */
export function BookingReceipts({ txId, amount }: { txId: string; amount: string }) {
  const { can } = useAuth();
  const canWrite = can("documents.write");
  const data = useQuery({
    queryKey: ["booking-receipts", txId],
    queryFn: () => api.get<TransactionReceipts>(`/accounting/bookings/${txId}/receipts`),
  });
  const r = data.data;
  const [label, cls] = r ? RECEIPT_STATUS[r.receipt_status] : ["", ""];
  return (
    <section aria-labelledby={`receipts-${txId}`}>
      <h3 id={`receipts-${txId}`}>Belege {r && <span className={cls}>{label}</span>}</h3>
      <ErrorAlert error={data.error} />
      {r && (
        <>
          {r.documents.length === 0 ? (
            <p className="muted">Kein Beleg verknüpft.</p>
          ) : (
            <ul className="plain">
              {r.documents.map((d) => (
                <li key={d.link_id}>
                  <a href={fileUrl(d.document_id, d.previewable)} target="_blank" rel="noopener noreferrer">
                    {docLabel(d)}
                  </a>
                  {d.issuer && ` · ${d.issuer}`}
                  {d.doc_date && ` · ${formatDate(d.doc_date)}`}
                  {d.split_position && ` · Teilposition ${d.split_position}`}
                  {d.source === "statement" &&
                    " · über den Zeitraum des Kontoauszugs (zählt nicht als Beleg)"}
                </li>
              ))}
            </ul>
          )}
          {r.exemption_reason && <p>Beleg nicht nötig: {r.exemption_reason}</p>}
          {canWrite && <Attach txId={txId} amount={amount} />}
          {canWrite && <Exemption r={r} />}
        </>
      )}
    </section>
  );
}

function Attach({ txId, amount }: { txId: string; amount: string }) {
  const [type, setType] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [inboxId, setInboxId] = useState("");
  const inbox = useQuery({
    queryKey: ["documents", "status=inbox"],
    queryFn: () => api.get<ReceiptDocumentList>("/accounting/documents?status=inbox"),
  });
  const upload = useAction(
    (fd: FormData) => api.post<ReceiptDocumentDetail>("/accounting/documents", fd),
    RECEIPT_INVALIDATE,
  );
  const link = useAction(
    (docId: string) => api.post(`/accounting/documents/${docId}/links`, { transaction_id: txId }),
    RECEIPT_INVALIDATE,
  );
  const tooBig = file !== null && file.size > MAX_BYTES;
  const items = inbox.data?.items ?? [];
  return (
    <div>
      <ErrorAlert error={upload.error ?? link.error} />
      {tooBig && <Alert kind="warn">Die Datei ist größer als 20 MB.</Alert>}
      <div className="row">
        <SelectField
          label="Belegart"
          value={type}
          onChange={setType}
          options={[
            { value: "", label: "automatisch bzw. Sonstiges" },
            ...DOC_TYPES.filter((t) => t.value !== "bank_statement"),
          ]}
        />
        <div className="field">
          <label htmlFor={`attach-${txId}`}>Neuen Beleg anhängen</label>
          <input
            id={`attach-${txId}`}
            type="file"
            accept={ACCEPT}
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
        </div>
        <button
          className="btn"
          type="button"
          disabled={!file || tooBig || upload.isPending}
          onClick={async () => {
            if (!file) return;
            const ok = await upload
              .mutateAsync(uploadForm(file, { doc_type: type, transaction_id: txId }))
              .catch(() => null);
            if (ok) setFile(null);
          }}
        >
          Hochladen und anhängen
        </button>
      </div>
      {items.length > 0 && (
        <div className="row">
          <SelectField
            label={`Aus dem Belegeingang (${items.length})`}
            value={inboxId}
            onChange={setInboxId}
            options={[
              { value: "", label: "Beleg wählen …" },
              ...items.map((d) => ({
                value: d.id,
                label: `${docLabel(d)}${d.amount ? ` · ${formatEuro(d.amount)}` : ""}${
                  d.amount && d.amount === amount.replace("-", "") ? " (Betrag passt)" : ""
                }`,
              })),
            ]}
          />
          <button
            className="btn"
            type="button"
            disabled={!inboxId || link.isPending}
            onClick={async () => {
              if (await link.mutateAsync(inboxId).catch(() => null)) setInboxId("");
            }}
          >
            Verknüpfen
          </button>
        </div>
      )}
    </div>
  );
}

function Exemption({ r }: { r: TransactionReceipts }) {
  const [reason, setReason] = useState("");
  const set = useAction(
    () => api.put(`/accounting/bookings/${r.transaction_id}/receipt-exemption`, { reason }),
    RECEIPT_INVALIDATE,
  );
  const remove = useAction(
    () => api.del(`/accounting/bookings/${r.transaction_id}/receipt-exemption`),
    RECEIPT_INVALIDATE,
  );
  if (!r.editable) return null;
  if (r.exemption_reason)
    return (
      <>
        <ErrorAlert error={remove.error} />
        <button
          className="btn small"
          type="button"
          disabled={remove.isPending}
          onClick={() => remove.mutate(undefined)}
        >
          „Beleg nicht nötig“ zurücknehmen
        </button>
      </>
    );
  if (r.receipt_status !== "missing") return null;
  return (
    <div className="row">
      <ErrorAlert error={set.error} />
      <Field
        label="Beleg nicht nötig, weil …"
        value={reason}
        onChange={(e) => setReason(e.target.value)}
        maxLength={300}
        placeholder="z. B. Kontoführungsgebühr laut Auszug"
      />
      <button
        className="btn"
        type="button"
        disabled={!reason.trim() || set.isPending}
        onClick={async () => {
          if (await set.mutateAsync(undefined).catch(() => null)) setReason("");
        }}
      >
        Als „nicht nötig“ kennzeichnen
      </button>
    </div>
  );
}
