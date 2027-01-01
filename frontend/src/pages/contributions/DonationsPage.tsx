/**
 * Spenden und Zuwendungsbestätigungen (0.7.3, V-S-01, E-1 bis E-8): Zuwendungen je Jahr, Spende von Hand aus
 * einem Zahlungseingang, Einzel- und Sammelbestätigungen nach amtlichem Muster, Freigabe, Versand, Druckliste.
 */
import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../../api/client";
import { euroInput, formatEuro, parseEuro } from "../../api/contributions";
import {
  DONATIONS,
  DONATIONS_INVALIDATE,
  RECEIPT_BADGE,
  RECEIPT_KIND_LABELS,
  printPdfUrl,
  receiptPdfUrl,
  yearChoices,
  zuwendungState,
  type ContactChoice,
  type DonationSettings,
  type DonationsMeta,
  type Incoming,
  type PrintEntry,
  type Proposal,
  type ReceiptBrief,
  type ReceiptDetail,
  type Zuwendung,
  type ZuwendungState,
} from "../../api/donations";
import { useAction } from "../../api/hooks";
import { formatDate, formatDateTime } from "../../components/format";
import {
  Alert,
  Dialog,
  ErrorAlert,
  Field,
  Loading,
  ReadOnlyScope,
  SelectField,
  TextArea,
  fieldError,
  useConfirm,
} from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

type Tab = "zuwendungen" | "collective" | "draft" | "issued" | "print" | "settings";

export function DonationsPage() {
  const meta = useQuery({
    queryKey: ["donations", "meta"],
    queryFn: () => api.get<DonationsMeta>(`${DONATIONS}/meta`),
  });
  const m = meta.data;
  const [tab, setTab] = useState<Tab>("zuwendungen");
  const tabs: [Tab, string, boolean][] = m
    ? [
        ["zuwendungen", "Zuwendungen", true],
        ["collective", "Sammelbestätigungen", true],
        ["draft", `Entwürfe (${m.draft_count})`, true],
        ["issued", `Ausgestellt${m.unsent_count ? ` (${m.unsent_count} nicht versendet)` : ""}`, true],
        ["print", `Druckliste (${m.print_open_count})`, m.can_confirm],
        ["settings", "Einstellungen", true],
      ]
    : [];
  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Zuwendungsbestätigungen</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Bestätigungen über Geldzuwendungen nach amtlichem Muster: als Einzelbestätigung für eine Zuwendung
            oder als Sammelbestätigung je Spender und abgeschlossenem Kalenderjahr. Zuwendungen entstehen aus
            bezahlten Rechnungen über Spenden aus dem Beitrags-Pool oder werden von Hand aus einem
            Zahlungseingang erfasst. Jede Zuwendung wird nur einmal bestätigt.
          </p>
        </div>
      </div>
      <ErrorAlert error={meta.error} />
      {!m ? (
        <Loading />
      ) : (
        <>
          <ExemptionNote meta={m} />
          <p className="small muted">
            {m.members_deductible
              ? "Mitgliedsbeiträge sind abziehbar und werden zusammen mit Spenden bestätigt."
              : "Mitgliedsbeiträge sind nicht abziehbar; bestätigt werden nur Spenden."}{" "}
            {m.signature_mode === "machine"
              ? "Bestätigungen werden maschinell erstellt (ohne Unterschrift) und per E-Mail versendet, sonst über die Druckliste."
              : "Bestätigungen werden ausgedruckt, unterschrieben und per Post versendet (Druckliste)."}
          </p>
          <nav className="tabs" aria-label="Bereiche">
            {tabs
              .filter(([, , show]) => show)
              .map(([k, label]) => (
                <button
                  key={k}
                  type="button"
                  className={tab === k ? "active" : undefined}
                  aria-current={tab === k ? "page" : undefined}
                  onClick={() => setTab(k)}
                >
                  {label}
                </button>
              ))}
          </nav>
          {tab === "zuwendungen" && <ZuwendungenView meta={m} onDrafted={() => setTab("draft")} />}
          {tab === "collective" && <CollectiveView meta={m} onDrafted={() => setTab("draft")} />}
          {tab === "draft" && <ReceiptsView meta={m} draft />}
          {tab === "issued" && <ReceiptsView meta={m} draft={false} />}
          {tab === "print" && <PrintView />}
          {tab === "settings" && <SettingsView meta={m} />}
        </>
      )}
    </>
  );
}

function ExemptionNote({ meta }: { meta: DonationsMeta }) {
  const e = meta.exemption;
  if (e.problems.length === 0)
    return (
      <p className="small muted">
        Steuerbegünstigung: {e.kind_label} vom {formatDate(e.notice_date)}, für Bestätigungen verwendbar bis{" "}
        {formatDate(e.valid_until)}.
      </p>
    );
  return (
    <Alert kind="warn">
      Zuwendungsbestätigungen können derzeit nicht freigegeben werden:
      <ul className="plain">
        {e.problems.map((p) => (
          <li key={p}>{p}</li>
        ))}
      </ul>
      Die Angaben zur Steuerbegünstigung pflegt die Administration unter sys → Organisation.
    </Alert>
  );
}

// ------------------------------------------------------------------------------------------------ Zuwendungen

function ZuwendungenView({ meta, onDrafted }: { meta: DonationsMeta; onDrafted: () => void }) {
  const current = meta.default_year + 1;
  const [year, setYear] = useState(current);
  const [state, setState] = useState<ZuwendungState>("all");
  const [adding, setAdding] = useState(false);
  const [cancelling, setCancelling] = useState<Zuwendung | null>(null);
  const list = useQuery({
    queryKey: ["donations", "zuwendungen", year, state],
    queryFn: () =>
      api.get<Zuwendung[]>(`${DONATIONS}/zuwendungen?${new URLSearchParams({ year: String(year), state })}`),
  });
  const single = useAction(
    (z: Zuwendung) => api.post<ReceiptBrief>(`${DONATIONS}/receipts/single`, { source: z.source, id: z.id }),
    DONATIONS_INVALIDATE,
  );
  const items = list.data ?? [];
  const sum = items.reduce((s, z) => s + Number(z.amount), 0);
  return (
    <section className="card" aria-labelledby="zuw-title">
      <div className="row space-between">
        <h2 id="zuw-title">Zuwendungen {year}</h2>
        {meta.can_manage && (
          <button className="btn primary" type="button" onClick={() => setAdding(true)}>
            Spende erfassen
          </button>
        )}
      </div>
      <div className="grid-3">
        <SelectField
          label="Jahr"
          value={String(year)}
          onChange={(v) => setYear(Number(v))}
          options={yearChoices(current).map((y) => ({ value: String(y), label: String(y) }))}
        />
        <SelectField
          label="Zustand"
          value={state}
          onChange={(v) => setState(v as ZuwendungState)}
          options={[
            { value: "all", label: "alle" },
            { value: "open", label: "noch nicht bestätigt" },
            { value: "confirmed", label: "bestätigt oder im Entwurf" },
          ]}
        />
      </div>
      <ErrorAlert error={list.error ?? single.error} />
      {list.isLoading ? (
        <Loading />
      ) : (
        <div className="table-wrap" role="region" aria-label="Zuwendungen" tabIndex={0}>
          <table>
            <thead>
              <tr>
                <th>Tag</th>
                <th>Zuwendender</th>
                <th>Art</th>
                <th>Herkunft</th>
                <th className="num">Betrag</th>
                <th>Bestätigung</th>
                <th>Aktionen</th>
              </tr>
            </thead>
            <tbody>
              {items.map((z) => (
                <tr key={`${z.source}-${z.id}`}>
                  <td>{formatDate(z.donation_date)}</td>
                  <td>
                    {z.contact_name}
                    {z.contact_number && <div className="small muted">{z.contact_number}</div>}
                  </td>
                  <td>{z.kind_label}</td>
                  <td className="small">{z.label}</td>
                  <td className="num">{formatEuro(z.amount)}</td>
                  <td className="small">{zuwendungState(z)}</td>
                  <td className="actions">
                    {meta.can_manage && !z.receipt_status && (
                      <button
                        className="btn small"
                        type="button"
                        disabled={single.isPending}
                        onClick={async () => {
                          if (await single.mutateAsync(z).catch(() => null)) onDrafted();
                        }}
                      >
                        Einzelbestätigung
                      </button>
                    )}
                    {meta.can_manage && z.source === "donation" && !z.receipt_status && (
                      <button className="btn small" type="button" onClick={() => setCancelling(z)}>
                        Stornieren
                      </button>
                    )}
                  </td>
                </tr>
              ))}
              {items.length === 0 && (
                <tr>
                  <td colSpan={7} className="muted">
                    Keine Zuwendungen.
                  </td>
                </tr>
              )}
            </tbody>
            {items.length > 0 && (
              <tfoot>
                <tr>
                  <td colSpan={4}>Summe ({items.length})</td>
                  <td className="num">{formatEuro(sum.toFixed(2))}</td>
                  <td colSpan={2} />
                </tr>
              </tfoot>
            )}
          </table>
        </div>
      )}
      {adding && <AddDonationDialog onClose={() => setAdding(false)} />}
      {cancelling && <CancelDonationDialog z={cancelling} onClose={() => setCancelling(null)} />}
    </section>
  );
}

function AddDonationDialog({ onClose }: { onClose: () => void }) {
  const [search, setSearch] = useState("");
  const [tx, setTx] = useState<Incoming | null>(null);
  const [q, setQ] = useState("");
  const [contact, setContact] = useState<ContactChoice | null>(null);
  const [amount, setAmount] = useState("");
  const [purpose, setPurpose] = useState("");
  const [note, setNote] = useState("");
  const incoming = useQuery({
    queryKey: ["donations", "incoming", search],
    queryFn: () => api.get<Incoming[]>(`${DONATIONS}/incoming?${new URLSearchParams({ search })}`),
  });
  const contacts = useQuery({
    queryKey: ["donations", "contacts", q],
    queryFn: () => api.get<ContactChoice[]>(`${DONATIONS}/contacts?${new URLSearchParams({ q })}`),
    enabled: q.trim().length >= 2,
  });
  const create = useAction(
    () =>
      api.post(`${DONATIONS}/donations`, {
        transaction_id: tx?.id,
        contact_id: contact?.id,
        amount: parseEuro(amount || "0"),
        purpose: purpose || null,
        note: note || null,
      }),
    DONATIONS_INVALIDATE,
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (await create.mutateAsync(undefined).catch(() => null)) onClose();
  }
  return (
    <Dialog open title="Spende erfassen" onClose={onClose}>
      <form noValidate aria-label="Spende erfassen" onSubmit={submit}>
        <ErrorAlert error={create.error} />
        <p className="small muted">
          Eine Spende entsteht immer aus einem erfassten Zahlungseingang (Bankumsatz oder Kasseneinnahme). Tag
          der Zuwendung ist der Buchungstag; der Betrag darf den noch nicht zugeordneten Rest nicht
          übersteigen.
        </p>
        <h3>1. Zahlungseingang</h3>
        {tx ? (
          <p>
            {formatDate(tx.booking_date)} · {tx.account_name} · {formatEuro(tx.amount)}
            {tx.counterparty_name && ` · ${tx.counterparty_name}`}
            <br />
            <span className="small muted">{tx.purpose}</span>{" "}
            <button className="btn small" type="button" onClick={() => setTx(null)}>
              Ändern
            </button>
          </p>
        ) : (
          <>
            <Field
              label="Suche nach Verwendungszweck oder Name"
              value={search}
              maxLength={100}
              onChange={(e) => setSearch(e.target.value)}
            />
            <ErrorAlert error={incoming.error} />
            <ul className="plain pick-list">
              {(incoming.data ?? []).map((i) => (
                <li key={i.id}>
                  <button
                    className="btn small"
                    type="button"
                    onClick={() => {
                      setTx(i);
                      setAmount(euroInput(i.unallocated));
                    }}
                  >
                    Wählen
                  </button>{" "}
                  {formatDate(i.booking_date)} · {i.account_name} · {formatEuro(i.unallocated)} frei
                  {i.counterparty_name && ` · ${i.counterparty_name}`}
                  {i.purpose && <span className="small muted"> · {i.purpose}</span>}
                </li>
              ))}
              {incoming.data?.length === 0 && <li className="muted">Keine freien Zahlungseingänge.</li>}
            </ul>
          </>
        )}
        <h3>2. Zuwendender</h3>
        {contact ? (
          <p>
            {contact.name}
            {contact.number && ` (${contact.number})`}
            {contact.city && `, ${contact.city}`}{" "}
            <button className="btn small" type="button" onClick={() => setContact(null)}>
              Ändern
            </button>
            {!contact.address_complete && (
              <span className="small">
                <br />
                Die Anschrift ist unvollständig; vor einer Bestätigung bitte in den Stammdaten ergänzen.
              </span>
            )}
          </p>
        ) : (
          <>
            <Field
              label="Name oder Nummer (mindestens 2 Zeichen)"
              value={q}
              maxLength={100}
              onChange={(e) => setQ(e.target.value)}
              error={fieldError(create.error, "contact_id")}
            />
            <ul className="plain pick-list">
              {(contacts.data ?? []).map((c) => (
                <li key={c.id}>
                  <button className="btn small" type="button" onClick={() => setContact(c)}>
                    Wählen
                  </button>{" "}
                  {c.name}
                  {c.number && ` (${c.number})`}
                  {c.city && <span className="small muted"> · {c.city}</span>}
                </li>
              ))}
              {contacts.data?.length === 0 && <li className="muted">Kein Kontakt gefunden.</li>}
            </ul>
          </>
        )}
        <h3>3. Angaben</h3>
        <div className="grid-3">
          <Field
            label="Betrag (€)"
            inputMode="decimal"
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
            error={fieldError(create.error, "amount")}
            required
          />
          <Field
            label="Zweck (intern, optional)"
            value={purpose}
            maxLength={300}
            onChange={(e) => setPurpose(e.target.value)}
            error={fieldError(create.error, "purpose")}
            hint="Erscheint nicht in der Bestätigung."
          />
        </div>
        <TextArea label="Notiz (optional)" value={note} onChange={setNote} maxLength={1000} />
        <div className="row">
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button className="btn primary" type="submit" disabled={!tx || !contact || create.isPending}>
            Spende erfassen
          </button>
        </div>
      </form>
    </Dialog>
  );
}

function CancelDonationDialog({ z, onClose }: { z: Zuwendung; onClose: () => void }) {
  const [reason, setReason] = useState("");
  const cancel = useAction(
    () => api.post(`${DONATIONS}/donations/${z.id}/cancel`, { version: z.donation_version ?? 0, reason }),
    DONATIONS_INVALIDATE,
  );
  return (
    <Dialog open title="Spende stornieren" onClose={onClose}>
      <form
        noValidate
        aria-label="Spende stornieren"
        onSubmit={async (e: FormEvent) => {
          e.preventDefault();
          if (await cancel.mutateAsync(undefined).catch(() => null)) onClose();
        }}
      >
        <ErrorAlert error={cancel.error} />
        <p>
          {z.contact_name}, {formatEuro(z.amount)} vom {formatDate(z.donation_date)}. Der Zahlungseingang wird
          wieder frei.
        </p>
        <TextArea
          label="Grund"
          value={reason}
          onChange={setReason}
          required
          maxLength={500}
          error={fieldError(cancel.error, "reason")}
        />
        <div className="row">
          <button className="btn" type="button" onClick={onClose}>
            Zurück
          </button>
          <button className="btn danger" type="submit" disabled={cancel.isPending}>
            Stornieren
          </button>
        </div>
      </form>
    </Dialog>
  );
}

// ------------------------------------------------------------------------------------------------ Sammelbestätigungen

function CollectiveView({ meta, onDrafted }: { meta: DonationsMeta; onDrafted: () => void }) {
  const [year, setYear] = useState(meta.default_year);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const list = useQuery({
    queryKey: ["donations", "proposals", year],
    queryFn: () => api.get<Proposal[]>(`${DONATIONS}/proposals?year=${year}`),
  });
  const create = useAction(
    (ids: string[]) =>
      api.post<ReceiptBrief[]>(`${DONATIONS}/receipts/collective`, { year, contact_ids: ids }),
    DONATIONS_INVALIDATE,
  );
  const items = list.data ?? [];
  const ready = items.filter((p) => p.problems.length === 0);
  const chosen = ready.filter((p) => selected.has(p.contact_id)).map((p) => p.contact_id);
  return (
    <section className="card" aria-labelledby="coll-title">
      <h2 id="coll-title">Sammelbestätigungen {year}</h2>
      <p className="small muted">
        Je Zuwendendem eine Bestätigung über alle noch nicht bestätigten Zuwendungen des Kalenderjahres, mit
        Anlage der Einzelzuwendungen. Möglich erst nach Ablauf des Jahres.
      </p>
      <div className="grid-3">
        <SelectField
          label="Kalenderjahr"
          value={String(year)}
          onChange={(v) => {
            setYear(Number(v));
            setSelected(new Set());
          }}
          options={yearChoices(meta.default_year).map((y) => ({ value: String(y), label: String(y) }))}
        />
      </div>
      <ErrorAlert error={list.error ?? create.error} />
      {list.isLoading ? (
        <Loading />
      ) : (
        <div
          className="table-wrap"
          role="region"
          aria-label="Vorschläge für Sammelbestätigungen"
          tabIndex={0}
        >
          <table>
            <thead>
              <tr>
                <th>
                  {meta.can_manage && (
                    <input
                      type="checkbox"
                      aria-label="Alle auswählen"
                      checked={ready.length > 0 && chosen.length === ready.length}
                      disabled={ready.length === 0}
                      onChange={(e) =>
                        setSelected(e.target.checked ? new Set(ready.map((p) => p.contact_id)) : new Set())
                      }
                    />
                  )}
                </th>
                <th>Zuwendender</th>
                <th className="num">Zuwendungen</th>
                <th className="num">Summe</th>
                <th>Hinweis</th>
              </tr>
            </thead>
            <tbody>
              {items.map((p) => (
                <tr key={p.contact_id}>
                  <td>
                    {meta.can_manage && (
                      <input
                        type="checkbox"
                        aria-label={`${p.contact_name} auswählen`}
                        disabled={p.problems.length > 0}
                        checked={selected.has(p.contact_id)}
                        onChange={() => {
                          const next = new Set(selected);
                          if (next.has(p.contact_id)) next.delete(p.contact_id);
                          else next.add(p.contact_id);
                          setSelected(next);
                        }}
                      />
                    )}
                  </td>
                  <td>
                    {p.contact_name}
                    {p.contact_number && <div className="small muted">{p.contact_number}</div>}
                  </td>
                  <td className="num">{p.count}</td>
                  <td className="num">{formatEuro(p.total)}</td>
                  <td className="small">{p.problems.join(" ")}</td>
                </tr>
              ))}
              {items.length === 0 && (
                <tr>
                  <td colSpan={5} className="muted">
                    Keine offenen Zuwendungen in diesem Jahr.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
      {meta.can_manage && (
        <div className="row">
          <button
            className="btn primary"
            type="button"
            disabled={chosen.length === 0 || create.isPending}
            onClick={async () => {
              if (await create.mutateAsync(chosen).catch(() => null)) {
                setSelected(new Set());
                onDrafted();
              }
            }}
          >
            {chosen.length ? `Entwürfe erstellen (${chosen.length})` : "Entwürfe erstellen"}
          </button>
        </div>
      )}
    </section>
  );
}

// ------------------------------------------------------------------------------------------------ Bestätigungen

function ReceiptsView({ meta, draft }: { meta: DonationsMeta; draft: boolean }) {
  const [status, setStatus] = useState<"released" | "cancelled">("released");
  const [open, setOpen] = useState<string | null>(null);
  const shown = draft ? "draft" : status;
  const list = useQuery({
    queryKey: ["donations", "receipts", shown],
    queryFn: () => api.get<ReceiptBrief[]>(`${DONATIONS}/receipts?status=${shown}`),
  });
  const sendAll = useAction(
    () => api.post<{ email: number; print: number }>(`${DONATIONS}/send-unsent`, {}),
    DONATIONS_INVALIDATE,
  );
  const items = list.data ?? [];
  const title = draft
    ? "Entwürfe"
    : status === "released"
      ? "Ausgestellte Bestätigungen"
      : "Stornierte Bestätigungen";
  return (
    <section className="card" aria-labelledby="receipts-title">
      <div className="row space-between">
        <h2 id="receipts-title">{title}</h2>
        {!draft && status === "released" && meta.can_confirm && meta.unsent_count > 0 && (
          <button
            className="btn primary"
            type="button"
            disabled={sendAll.isPending}
            onClick={() => sendAll.mutate(undefined)}
          >
            Alle nicht versendeten versenden ({meta.unsent_count})
          </button>
        )}
      </div>
      {!draft && (
        <div className="grid-3">
          <SelectField
            label="Anzeigen"
            value={status}
            onChange={(v) => setStatus(v as "released" | "cancelled")}
            options={[
              { value: "released", label: "ausgestellt" },
              { value: "cancelled", label: "storniert" },
            ]}
          />
        </div>
      )}
      <ErrorAlert error={list.error ?? sendAll.error} />
      {sendAll.data && (
        <Alert kind="ok">
          {sendAll.data.email} per E-Mail versendet, {sendAll.data.print} auf die Druckliste gesetzt.
        </Alert>
      )}
      {list.isLoading ? (
        <Loading />
      ) : (
        <div className="table-wrap" role="region" aria-label={title} tabIndex={0}>
          <table>
            <thead>
              <tr>
                <th>Bestätigung</th>
                <th>Zuwendender</th>
                <th>Jahr</th>
                <th className="num">Betrag</th>
                <th>{draft ? "Erstellt" : "Ausgestellt"}</th>
                <th>Aktionen</th>
              </tr>
            </thead>
            <tbody>
              {items.map((r) => (
                <tr key={r.id}>
                  <td>
                    <strong>{r.number ?? RECEIPT_KIND_LABELS[r.kind]}</strong>
                    <div className="small">
                      {r.number && `${RECEIPT_KIND_LABELS[r.kind]} · `}
                      <span className={RECEIPT_BADGE[r.status]}>{r.status_label}</span>
                      {r.delivery_state && <span className="muted"> · {r.delivery_state}</span>}
                      {r.has_issues && <span className="badge warn"> Hinweis</span>}
                    </div>
                  </td>
                  <td>
                    {r.contact_name}
                    {r.contact_number && <div className="small muted">{r.contact_number}</div>}
                  </td>
                  <td>{r.year}</td>
                  <td className="num">
                    {formatEuro(r.total)}
                    <div className="small muted">{r.item_count} Zuwendung(en)</div>
                  </td>
                  <td className="small">
                    {draft
                      ? `${formatDateTime(r.created_at)}${r.created_by ? `, ${r.created_by}` : ""}`
                      : `${formatDate(r.receipt_date)}${r.released_by ? `, ${r.released_by}` : ""}`}
                  </td>
                  <td className="actions">
                    <button className="btn small" type="button" onClick={() => setOpen(r.id)}>
                      Öffnen
                    </button>
                  </td>
                </tr>
              ))}
              {items.length === 0 && (
                <tr>
                  <td colSpan={6} className="muted">
                    {draft ? "Keine Entwürfe." : "Keine Bestätigungen."}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
      {open && <ReceiptDialog id={open} meta={meta} onClose={() => setOpen(null)} />}
    </section>
  );
}

function ReceiptDialog({ id, meta, onClose }: { id: string; meta: DonationsMeta; onClose: () => void }) {
  const detail = useQuery({
    queryKey: ["donations", "receipt", id],
    queryFn: () => api.get<ReceiptDetail>(`${DONATIONS}/receipts/${id}`),
  });
  const [reasonFor, setReasonFor] = useState<"discard" | "cancel" | null>(null);
  const [reason, setReason] = useState("");
  const { confirm, element } = useConfirm();
  const release = useAction(
    (v: number) => api.post<ReceiptDetail>(`${DONATIONS}/receipts/${id}/release`, { version: v }),
    DONATIONS_INVALIDATE,
  );
  const withReason = useAction(
    (action: "discard" | "cancel") =>
      api.post<ReceiptDetail>(`${DONATIONS}/receipts/${id}/${action}`, {
        version: detail.data?.version ?? 0,
        reason,
      }),
    DONATIONS_INVALIDATE,
  );
  const send = useAction(
    (body: { channel: "email" | "print" | null; resend: boolean }) =>
      api.post<ReceiptDetail>(`${DONATIONS}/receipts/${id}/send`, body),
    DONATIONS_INVALIDATE,
  );
  const r = detail.data;
  const error = release.error ?? withReason.error ?? send.error;
  const sent = r ? r.deliveries.some((d) => d.status !== "withdrawn") : false;
  return (
    <Dialog
      open
      title={r ? `${RECEIPT_KIND_LABELS[r.kind]} ${r.number ?? "(Entwurf)"}` : "Zuwendungsbestätigung"}
      onClose={onClose}
      footer={
        <button className="btn" type="button" onClick={onClose}>
          Schließen
        </button>
      }
    >
      <ErrorAlert error={detail.error ?? error} />
      {!r ? (
        <Loading />
      ) : (
        <>
          <p>
            {r.contact_name} · <span className={RECEIPT_BADGE[r.status]}>{r.status_label}</span>
            {r.receipt_date && ` · vom ${formatDate(r.receipt_date)}`} ·{" "}
            {r.signature_mode === "machine" ? "maschinell erstellt" : "mit Unterschrift"}
          </p>
          {r.issues.length > 0 && (
            <Alert kind="warn">
              {r.issues.map((i) => (
                <div key={i}>{i}</div>
              ))}
            </Alert>
          )}
          {r.status === "draft" && r.release_problems.length > 0 && (
            <Alert kind="warn">
              Freigabe nicht möglich:
              <ul className="plain">
                {r.release_problems.map((p) => (
                  <li key={p}>{p}</li>
                ))}
              </ul>
            </Alert>
          )}
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Tag</th>
                  <th>Art</th>
                  <th>Herkunft</th>
                  <th className="num">Betrag</th>
                </tr>
              </thead>
              <tbody>
                {r.items.map((i) => (
                  <tr key={i.position}>
                    <td>{formatDate(i.donation_date)}</td>
                    <td>{i.kind_label}</td>
                    <td className="small">{i.label}</td>
                    <td className="num">{formatEuro(i.amount)}</td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr>
                  <td colSpan={3}>Gesamtbetrag</td>
                  <td className="num">{formatEuro(r.total)}</td>
                </tr>
              </tfoot>
            </table>
          </div>
          {r.cancel_reason && (
            <p className="small muted">
              Storniert am {formatDateTime(r.cancelled_at)}: {r.cancel_reason}
            </p>
          )}
          {r.discard_reason && <p className="small muted">Verworfen: {r.discard_reason}</p>}
          <div className="row">
            <a className="btn" href={receiptPdfUrl(r.id)} target="_blank" rel="noreferrer">
              {r.status === "draft" ? "Vorschau (PDF)" : "PDF"}
            </a>
            {r.status === "draft" && meta.can_confirm && (
              <button
                className="btn primary"
                type="button"
                disabled={release.isPending || r.release_problems.length > 0}
                onClick={async () => {
                  if (
                    await confirm(
                      "Bestätigung freigeben? Sie erhält eine Nummer, das PDF wird archiviert und lässt sich danach nur noch stornieren.",
                    )
                  )
                    release.mutate(r.version);
                }}
              >
                Freigeben
              </button>
            )}
            {r.status === "draft" && meta.can_manage && !reasonFor && (
              <button className="btn danger" type="button" onClick={() => setReasonFor("discard")}>
                Verwerfen
              </button>
            )}
            {r.status === "released" && meta.can_confirm && (
              <>
                <button
                  className="btn primary"
                  type="button"
                  disabled={send.isPending}
                  onClick={async () => {
                    if (
                      !sent ||
                      (await confirm("Die Bestätigung wurde bereits versendet. Noch einmal versenden?"))
                    )
                      send.mutate({ channel: null, resend: sent });
                  }}
                >
                  {sent ? "Erneut versenden" : "Versenden"}
                </button>
                {r.signature_mode === "machine" && (
                  <button
                    className="btn"
                    type="button"
                    disabled={send.isPending}
                    onClick={() => send.mutate({ channel: "print", resend: sent })}
                  >
                    Per Post (Druckliste)
                  </button>
                )}
                {!reasonFor && (
                  <button className="btn danger" type="button" onClick={() => setReasonFor("cancel")}>
                    Stornieren
                  </button>
                )}
              </>
            )}
          </div>
          {reasonFor && (
            <form
              noValidate
              aria-label={reasonFor === "discard" ? "Entwurf verwerfen" : "Bestätigung stornieren"}
              onSubmit={async (e: FormEvent) => {
                e.preventDefault();
                if (await withReason.mutateAsync(reasonFor).catch(() => null)) {
                  setReasonFor(null);
                  setReason("");
                }
              }}
            >
              {reasonFor === "cancel" && (
                <p className="small">
                  Das PDF bleibt archiviert und als storniert gekennzeichnet; die Zuwendungen sind danach
                  wieder offen und können neu bestätigt werden. Fordern Sie eine bereits versendete
                  Bestätigung beim Zuwendenden zurück.
                </p>
              )}
              <TextArea
                label="Grund"
                value={reason}
                onChange={setReason}
                error={fieldError(withReason.error, "reason")}
                required
                maxLength={500}
              />
              <div className="row">
                <button className="btn" type="button" onClick={() => setReasonFor(null)}>
                  Zurück
                </button>
                <button className="btn danger" type="submit" disabled={withReason.isPending}>
                  {reasonFor === "discard" ? "Entwurf verwerfen" : "Bestätigung stornieren"}
                </button>
              </div>
            </form>
          )}
          {r.deliveries.length > 0 && (
            <>
              <h3>Versand</h3>
              <ul className="plain">
                {r.deliveries.map((d) => (
                  <li key={d.id}>
                    {d.sequence}. {d.channel === "email" ? `E-Mail an ${d.to_address}` : "Druckliste"} ·{" "}
                    {d.status_label}
                    {d.message_status && ` (${d.message_status})`} · {formatDateTime(d.requested_at)}
                    {d.reason && <div className="small muted">{d.reason}</div>}
                  </li>
                ))}
              </ul>
            </>
          )}
        </>
      )}
      {element}
    </Dialog>
  );
}

// ------------------------------------------------------------------------------------------------ Druckliste

function PrintView() {
  const list = useQuery({
    queryKey: ["donations", "print-list"],
    queryFn: () => api.get<PrintEntry[]>(`${DONATIONS}/print-list`),
  });
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const { confirm, element } = useConfirm();
  const printed = useAction(
    (ids: string[]) => api.post<{ count: number }>(`${DONATIONS}/print-list/printed`, { ids }),
    DONATIONS_INVALIDATE,
  );
  const withdraw = useAction(
    (id: string) => api.post(`${DONATIONS}/deliveries/${id}/withdraw`, {}),
    DONATIONS_INVALIDATE,
  );
  const items = list.data ?? [];
  const chosen = items.filter((i) => selected.has(i.delivery_id)).map((i) => i.delivery_id);
  const target = chosen.length ? chosen : items.map((i) => i.delivery_id);
  return (
    <section className="card" aria-labelledby="don-print-title">
      <div className="row space-between">
        <h2 id="don-print-title">Druckliste Zuwendungsbestätigungen</h2>
        <div className="row">
          {items.length > 0 && (
            <a className="btn primary" href={printPdfUrl(chosen.length ? chosen : undefined)} download>
              {chosen.length ? `Sammel-PDF der Auswahl (${chosen.length})` : "Sammel-PDF aller Einträge"}
            </a>
          )}
          <button
            className="btn"
            type="button"
            disabled={items.length === 0 || printed.isPending}
            onClick={async () => {
              if (
                await confirm(`${target.length} Bestätigungen als unterschrieben und versendet markieren?`)
              ) {
                await printed.mutateAsync(target).catch(() => null);
                setSelected(new Set());
              }
            }}
          >
            {chosen.length
              ? `Auswahl als versendet markieren (${chosen.length})`
              : "Alle als versendet markieren"}
          </button>
        </div>
      </div>
      <p className="small muted">
        Ausdrucken, unterschreiben lassen und per Post versenden; danach als versendet markieren.
      </p>
      <ErrorAlert error={list.error ?? printed.error ?? withdraw.error} />
      {list.isLoading ? (
        <Loading />
      ) : (
        <div
          className="table-wrap"
          role="region"
          aria-label="Druckliste Zuwendungsbestätigungen"
          tabIndex={0}
        >
          <table>
            <thead>
              <tr>
                <th>
                  <input
                    type="checkbox"
                    aria-label="Alle Einträge auswählen"
                    checked={items.length > 0 && chosen.length === items.length}
                    disabled={items.length === 0}
                    onChange={(e) =>
                      setSelected(e.target.checked ? new Set(items.map((i) => i.delivery_id)) : new Set())
                    }
                  />
                </th>
                <th>Bestätigung</th>
                <th>Zuwendender</th>
                <th className="num">Betrag</th>
                <th>Grund</th>
                <th>Aktionen</th>
              </tr>
            </thead>
            <tbody>
              {items.map((i) => (
                <tr key={i.delivery_id}>
                  <td>
                    <input
                      type="checkbox"
                      aria-label={`${i.number} auswählen`}
                      checked={selected.has(i.delivery_id)}
                      onChange={() => {
                        const next = new Set(selected);
                        if (next.has(i.delivery_id)) next.delete(i.delivery_id);
                        else next.add(i.delivery_id);
                        setSelected(next);
                      }}
                    />
                  </td>
                  <td>
                    <strong>{i.number}</strong>
                    <div className="small muted">{RECEIPT_KIND_LABELS[i.kind]}</div>
                  </td>
                  <td>{i.contact_name}</td>
                  <td className="num">{formatEuro(i.total)}</td>
                  <td className="small">{i.reason}</td>
                  <td className="actions">
                    <button
                      className="btn small"
                      type="button"
                      onClick={async () => {
                        if (await confirm(`${i.number} von der Druckliste nehmen, ohne sie zu versenden?`))
                          withdraw.mutate(i.delivery_id);
                      }}
                    >
                      Herausnehmen
                    </button>
                  </td>
                </tr>
              ))}
              {items.length === 0 && (
                <tr>
                  <td colSpan={6} className="muted">
                    Die Druckliste ist leer.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
      {element}
    </section>
  );
}

// ------------------------------------------------------------------------------------------------ Einstellungen

function SettingsView({ meta }: { meta: DonationsMeta }) {
  // „Gespeichert.“ liegt hier, weil das Formular nach dem Speichern mit der neuen Version neu aufgebaut wird
  const [saved, setSaved] = useState(false);
  const cfg = useQuery({
    queryKey: ["donations", "settings"],
    queryFn: () => api.get<DonationSettings>(`${DONATIONS}/settings`),
  });
  return (
    <section className="card" aria-labelledby="don-settings-title">
      <h2 id="don-settings-title">Einstellungen</h2>
      <ErrorAlert error={cfg.error} />
      {!cfg.data ? (
        <Loading />
      ) : (
        <ReadOnlyScope editable={meta.can_confirm}>
          <SettingsForm key={cfg.data.version} cfg={cfg.data} saved={saved} setSaved={setSaved} />
        </ReadOnlyScope>
      )}
    </section>
  );
}

function SettingsForm({
  cfg,
  saved,
  setSaved,
}: {
  cfg: DonationSettings;
  saved: boolean;
  setSaved: (v: boolean) => void;
}) {
  const [deductible, setDeductible] = useState(cfg.members_deductible);
  const [mode, setMode] = useState(cfg.signature_mode);
  const [notified, setNotified] = useState(cfg.machine_notified);
  const [name, setName] = useState(cfg.signatory_name ?? "");
  const [fn, setFn] = useState(cfg.signatory_function ?? "");
  const [place, setPlace] = useState(cfg.place ?? "");
  const save = useAction(
    () =>
      api.put<DonationSettings>(`${DONATIONS}/settings`, {
        members_deductible: deductible,
        signature_mode: mode,
        machine_notified: notified,
        signatory_name: name || null,
        signatory_function: fn || null,
        place: place || null,
        version: cfg.version,
      }),
    DONATIONS_INVALIDATE,
  );
  const err = (k: string) => fieldError(save.error, k);
  return (
    <form
      noValidate
      aria-label="Einstellungen Zuwendungsbestätigungen"
      onSubmit={async (e: FormEvent) => {
        e.preventDefault();
        setSaved(false);
        if (await save.mutateAsync(undefined).catch(() => null)) setSaved(true);
      }}
    >
      <ErrorAlert error={save.error} />
      {saved && <Alert kind="ok">Gespeichert.</Alert>}
      <label className="check">
        <input type="checkbox" checked={deductible} onChange={(e) => setDeductible(e.target.checked)} />{" "}
        Mitgliedsbeiträge sind steuerlich abziehbar und werden mit bestätigt
      </label>
      <p className="small muted">
        Nur einschalten, wenn der Verein keine Zwecke nach § 10b Abs. 1 Satz 8 EStG fördert (z. B. Sport,
        Kultur, Heimatpflege, Freizeit); im Zweifel mit der Steuerberatung klären. Ausgeschaltet werden nur
        Spenden bestätigt, mit dem Satz, dass es sich nicht um einen Mitgliedsbeitrag handelt. Eine Änderung
        macht bestehende Entwürfe ungültig.
      </p>
      <SelectField
        label="Unterschrift"
        value={mode}
        onChange={(v) => setMode(v as DonationSettings["signature_mode"])}
        options={[
          { value: "signature", label: "mit Unterschrift (ausdrucken, unterschreiben, Post)" },
          { value: "machine", label: "maschinell erstellt, ohne Unterschrift (E-Mail)" },
        ]}
      />
      {mode === "machine" && (
        <>
          <label className="check">
            <input type="checkbox" checked={notified} onChange={(e) => setNotified(e.target.checked)} /> Der
            Verein hat dem Finanzamt angezeigt, dass er maschinell erstellte Zuwendungsbestätigungen verwendet
          </label>
          {!notified && (
            <p className="small">Ohne diese Anzeige sind Bestätigungen ohne Unterschrift nicht zulässig.</p>
          )}
          {err("_") && <Alert kind="error">{err("_")}</Alert>}
        </>
      )}
      <div className="grid-3">
        <Field
          label="Name der unterschreibenden Person"
          value={name}
          maxLength={200}
          onChange={(e) => setName(e.target.value)}
          error={err("signatory_name")}
        />
        <Field
          label="Funktion"
          value={fn}
          maxLength={100}
          onChange={(e) => setFn(e.target.value)}
          error={err("signatory_function")}
          hint="z. B. Schatzmeisterin, Vorstand"
        />
        <Field
          label="Ort (für „Ort, Datum“)"
          value={place}
          maxLength={100}
          onChange={(e) => setPlace(e.target.value)}
          error={err("place")}
          hint="Leer = Ort des Vereins"
        />
      </div>
      <div className="row">
        <button className="btn primary" type="submit" disabled={save.isPending}>
          Speichern
        </button>
      </div>
    </form>
  );
}
