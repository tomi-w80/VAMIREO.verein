/** Mahnwesen (0.7.1, V-B-07, C-1 bis C-8): Vorschläge, Entwürfe, Freigabe, Versand, Druckliste, Einstellungen. */
import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { ApiError, api } from "../../api/client";
import { euroInput, formatEuro, parseEuro } from "../../api/contributions";
import {
  DUNNING,
  DUNNING_INVALIDATE,
  LETTER_BADGE,
  LEVEL_NAMES,
  WAIT_LABELS,
  printPdfUrl,
  renderSample,
  unknownPlaceholders,
  type Assessment,
  type DunningMeta,
  type DunningSettingsView,
  type LetterBrief,
  type LetterDetail,
  type LetterStatus,
  type PrintEntry,
  type Proposal,
  type Proposals,
} from "../../api/dunning";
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

type Tab = "proposals" | "draft" | "released" | "print" | "settings";

export function DunningPage() {
  const meta = useQuery({
    queryKey: ["dunning", "meta"],
    queryFn: () => api.get<DunningMeta>(`${DUNNING}/meta`),
  });
  const m = meta.data;
  const [tab, setTab] = useState<Tab | null>(null);
  const work = !!m && (m.can_prepare || m.can_approve);
  const current: Tab = tab ?? (work ? "proposals" : m?.can_send ? "released" : "settings");
  const tabs: [Tab, string, boolean][] = m
    ? [
        ["proposals", "Vorschläge", work],
        ["draft", `Entwürfe (${m.draft_count})`, true],
        ["released", `Freigegeben${m.unsent_count ? ` (${m.unsent_count} offen)` : ""}`, true],
        ["print", `Druckliste (${m.print_open_count})`, m.can_send],
        ["settings", "Einstellungen", true],
      ]
    : [];
  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Mahnungen</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Zahlungserinnerung, 1. und 2. Mahnung für überfällige, festgeschriebene Rechnungen – ein Schreiben
            je Zahler mit allen mahnfähigen Rechnungen. Vorschläge werden bei jedem Aufruf neu berechnet; ein
            Entwurf wird erst mit der Freigabe zum Schreiben mit Nummer und PDF auf Ihrem Briefpapier.
            Gestundete Rechnungen, Lastschriften ohne Rückbuchung und Rechnungen mit möglichem Zahlungseingang
            werden nicht vorgeschlagen.
          </p>
        </div>
      </div>
      <ErrorAlert error={meta.error} />
      {!m ? (
        <Loading />
      ) : (
        <>
          {m.four_eyes && (
            <Alert>
              Vier-Augen-Prinzip: Wer einen Entwurf erstellt hat, kann ihn nicht selbst freigeben.
            </Alert>
          )}
          <nav className="tabs" aria-label="Bereiche">
            {tabs
              .filter(([, , show]) => show)
              .map(([k, label]) => (
                <button
                  key={k}
                  type="button"
                  className={current === k ? "active" : undefined}
                  aria-current={current === k ? "page" : undefined}
                  onClick={() => setTab(k)}
                >
                  {label}
                </button>
              ))}
          </nav>
          {current === "proposals" && <ProposalsView meta={m} onDrafted={() => setTab("draft")} />}
          {(current === "draft" || current === "released") && <LettersView meta={m} status={current} />}
          {current === "print" && <PrintView />}
          {current === "settings" && <SettingsView meta={m} />}
        </>
      )}
    </>
  );
}

// ------------------------------------------------------------------------------------------------ Vorschläge

function FreshnessNote({ f }: { f: Proposals["freshness"] }) {
  if (!f.stale) return null;
  return (
    <Alert kind="warn">
      {f.last_at
        ? `Der letzte Kontoauszug-Import oder Bankabruf war am ${formatDateTime(f.last_at)}, also vor mehr als ${f.stale_days} Tagen.`
        : "Für die Bankkonten wurde noch kein Kontoauszug importiert oder abgerufen."}{" "}
      Zahlungen der letzten Tage sind möglicherweise noch nicht erfasst. Importieren Sie zuerst die aktuellen
      Umsätze oder bestätigen Sie beim Erstellen der Entwürfe, dass Sie trotzdem mahnen möchten.
    </Alert>
  );
}

function ProposalsView({ meta, onDrafted }: { meta: DunningMeta; onDrafted: () => void }) {
  const list = useQuery({
    queryKey: ["dunning", "proposals"],
    queryFn: () => api.get<Proposals>(`${DUNNING}/proposals`),
  });
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [confirmStale, setConfirmStale] = useState(false);
  const [showHeld, setShowHeld] = useState(false);
  const create = useAction(
    (ids: string[]) =>
      api.post<LetterBrief[]>(`${DUNNING}/drafts`, { payer_ids: ids, confirm_stale: confirmStale }),
    DUNNING_INVALIDATE,
  );
  const p = list.data;
  const ready = p?.ready ?? [];
  const chosen = ready.filter((x) => selected.has(x.payer_id)).map((x) => x.payer_id);
  const needConfirm = !!p?.freshness.stale;

  function toggle(id: string) {
    const next = new Set(selected);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setSelected(next);
  }

  return (
    <section className="card" aria-labelledby="proposals-title">
      <h2 id="proposals-title">Vorschläge</h2>
      <ErrorAlert error={list.error ?? create.error} />
      {!p ? (
        <Loading />
      ) : (
        <>
          <FreshnessNote f={p.freshness} />
          <p className="small muted">
            Gemahnt wird erst ab einem offenen Betrag von {formatEuro(p.min_amount)} je Zahler.
          </p>
          <ProposalTable
            proposals={ready}
            selectable={meta.can_prepare}
            selected={selected}
            onToggle={toggle}
            onAll={(on) => setSelected(on ? new Set(ready.map((x) => x.payer_id)) : new Set())}
            label="Mahnfähige Zahler"
          />
          {meta.can_prepare && (
            <div className="row">
              {needConfirm && (
                <label className="check">
                  <input
                    type="checkbox"
                    checked={confirmStale}
                    onChange={(e) => setConfirmStale(e.target.checked)}
                  />{" "}
                  Ich habe die Kontoumsätze geprüft und möchte trotzdem mahnen.
                </label>
              )}
              <button
                className="btn primary"
                type="button"
                disabled={chosen.length === 0 || create.isPending || (needConfirm && !confirmStale)}
                onClick={async () => {
                  const r = await create.mutateAsync(chosen).catch(() => null);
                  if (r) {
                    setSelected(new Set());
                    onDrafted();
                  }
                }}
              >
                {chosen.length ? `Entwürfe erstellen (${chosen.length})` : "Entwürfe erstellen"}
              </button>
            </div>
          )}
          {p.small.length > 0 && (
            <>
              <h3>Unter dem Mindestbetrag</h3>
              <ProposalTable proposals={p.small} label="Zahler unter dem Mindestbetrag" />
            </>
          )}
          <h3>Überfällig, aber nicht vorgeschlagen ({p.held.length})</h3>
          {p.held.length > 0 && (
            <button className="btn small" type="button" onClick={() => setShowHeld(!showHeld)}>
              {showHeld ? "Ausblenden" : "Anzeigen"}
            </button>
          )}
          {showHeld && <HeldTable rows={p.held} />}
        </>
      )}
    </section>
  );
}

function ProposalTable({
  proposals,
  selectable = false,
  selected,
  onToggle,
  onAll,
  label,
}: {
  proposals: Proposal[];
  selectable?: boolean;
  selected?: Set<string>;
  onToggle?: (id: string) => void;
  onAll?: (on: boolean) => void;
  label: string;
}) {
  return (
    <div className="table-wrap" role="region" aria-label={label} tabIndex={0}>
      <table>
        <thead>
          <tr>
            {selectable && (
              <th>
                <input
                  type="checkbox"
                  aria-label="Alle Zahler auswählen"
                  checked={proposals.length > 0 && proposals.every((x) => selected?.has(x.payer_id))}
                  disabled={proposals.length === 0}
                  onChange={(e) => onAll?.(e.target.checked)}
                />
              </th>
            )}
            <th>Zahler</th>
            <th>Stufe</th>
            <th>Rechnungen</th>
            <th>Offen</th>
            <th>Versand</th>
          </tr>
        </thead>
        <tbody>
          {proposals.map((x) => (
            <tr key={x.payer_id}>
              {selectable && (
                <td>
                  <input
                    type="checkbox"
                    aria-label={`${x.payer_name} auswählen`}
                    checked={selected?.has(x.payer_id) ?? false}
                    onChange={() => onToggle?.(x.payer_id)}
                  />
                </td>
              )}
              <td>
                <Link to={`/mitglieder/${x.payer_id}`}>{x.payer_name}</Link>
                {x.member_number && <div className="small muted">{x.member_number}</div>}
              </td>
              <td>
                {x.level_label}
                {x.fee !== "0.00" && <div className="small muted">Gebühr {formatEuro(x.fee)}</div>}
              </td>
              <td className="small">
                {x.invoices.map((a) => (
                  <div key={a.invoice_id}>
                    {a.number}: {formatEuro(a.open_amount)}, fällig {formatDate(a.due_date)}
                    {a.level_label && ` · bisher ${a.level_label}`}
                  </div>
                ))}
                {x.held.map((a) => (
                  <div key={a.invoice_id} className="muted">
                    {a.number}: {a.blocked}
                  </div>
                ))}
              </td>
              <td>{formatEuro(x.total)}</td>
              <td className="small">{x.email ? "E-Mail" : "Druckliste"}</td>
            </tr>
          ))}
          {proposals.length === 0 && (
            <tr>
              <td colSpan={selectable ? 6 : 5} className="muted">
                Keine.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}

function HeldTable({ rows }: { rows: Assessment[] }) {
  return (
    <div className="table-wrap" role="region" aria-label="Nicht vorgeschlagene Rechnungen" tabIndex={0}>
      <table>
        <thead>
          <tr>
            <th>Rechnung</th>
            <th>Zahler</th>
            <th>Offen</th>
            <th>Fällig</th>
            <th>Grund</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((a) => (
            <tr key={a.invoice_id}>
              <td>{a.number}</td>
              <td>{a.payer_name}</td>
              <td>{formatEuro(a.open_amount)}</td>
              <td>{formatDate(a.due_date)}</td>
              <td className="small">{a.blocked}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// ------------------------------------------------------------------------------------------------ Schreiben

function LettersView({ meta, status }: { meta: DunningMeta; status: LetterStatus }) {
  const list = useQuery({
    queryKey: ["dunning", "letters", status],
    queryFn: () => api.get<LetterBrief[]>(`${DUNNING}/letters?status=${status}`),
  });
  const [open, setOpen] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const { confirm, element } = useConfirm();
  const sendAll = useAction(
    () => api.post<{ email: number; print: number }>(`${DUNNING}/send-unsent`, {}),
    DUNNING_INVALIDATE,
  );
  const items = list.data ?? [];
  const title = status === "draft" ? "Entwürfe" : "Freigegebene Schreiben";
  return (
    <section className="card" aria-labelledby="letters-title">
      <div className="row space-between">
        <h2 id="letters-title">{title}</h2>
        {status === "released" && meta.can_send && meta.unsent_count > 0 && (
          <button
            className="btn primary"
            type="button"
            disabled={sendAll.isPending}
            onClick={async () => {
              if (
                !(await confirm(
                  `${meta.unsent_count} noch nicht versendete Schreiben versenden? Mit gültiger E-Mail-Adresse per E-Mail mit PDF, sonst auf die Druckliste.`,
                ))
              )
                return;
              const r = await sendAll.mutateAsync(undefined).catch(() => null);
              if (r) setNotice(`${r.email} per E-Mail, ${r.print} auf die Druckliste.`);
            }}
          >
            Alle noch nicht versendeten versenden ({meta.unsent_count})
          </button>
        )}
      </div>
      <ErrorAlert error={list.error ?? sendAll.error} />
      {notice && <Alert kind="ok">{notice}</Alert>}
      {list.isLoading ? (
        <Loading />
      ) : (
        <div className="table-wrap" role="region" aria-label={title} tabIndex={0}>
          <table>
            <thead>
              <tr>
                <th>Schreiben</th>
                <th>Zahler</th>
                <th>Rechnungen</th>
                <th>Offen</th>
                <th>{status === "draft" ? "Erstellt" : "Frist"}</th>
                <th>Aktionen</th>
              </tr>
            </thead>
            <tbody>
              {items.map((l) => (
                <tr key={l.id}>
                  <td>
                    <strong>{l.number ?? l.level_label}</strong>
                    <div className="small">
                      {l.number && `${l.level_label} · `}
                      <span className={LETTER_BADGE[l.status]}>{l.status_label}</span>
                      {l.delivery_state && <span className="muted"> · {l.delivery_state}</span>}
                    </div>
                  </td>
                  <td>
                    {l.contact_name}
                    {l.member_number && <div className="small muted">{l.member_number}</div>}
                  </td>
                  <td>{l.invoice_count}</td>
                  <td>
                    {formatEuro(l.total)}
                    {l.fee !== "0.00" && <div className="small muted">+ Gebühr {formatEuro(l.fee)}</div>}
                  </td>
                  <td className="small">
                    {status === "draft"
                      ? `${formatDateTime(l.created_at)}${l.created_by ? `, ${l.created_by}` : ""}`
                      : `${formatDate(l.letter_date)} bis ${formatDate(l.deadline)}`}
                  </td>
                  <td className="actions">
                    <button className="btn small" type="button" onClick={() => setOpen(l.id)}>
                      Öffnen
                    </button>
                  </td>
                </tr>
              ))}
              {items.length === 0 && (
                <tr>
                  <td colSpan={6} className="muted">
                    {status === "draft" ? "Keine Entwürfe." : "Keine freigegebenen Schreiben."}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
      {open && <LetterDialog id={open} meta={meta} onClose={() => setOpen(null)} />}
      {element}
    </section>
  );
}

function errorText(e: unknown): string | null {
  if (!(e instanceof ApiError)) return null;
  if (e.code === "changed")
    return `${e.message} Verwerfen Sie den Entwurf und erstellen Sie aus den aktuellen Vorschlägen einen neuen.`;
  return null;
}

function LetterDialog({ id, meta, onClose }: { id: string; meta: DunningMeta; onClose: () => void }) {
  const detail = useQuery({
    queryKey: ["dunning", "letter", id],
    queryFn: () => api.get<LetterDetail>(`${DUNNING}/letters/${id}`),
  });
  const [discarding, setDiscarding] = useState(false);
  const [reason, setReason] = useState("");
  const { confirm, element } = useConfirm();
  const release = useAction(
    (v: number) => api.post<LetterDetail>(`${DUNNING}/letters/${id}/release`, { version: v }),
    DUNNING_INVALIDATE,
  );
  const discard = useAction(
    (v: number) => api.post<LetterDetail>(`${DUNNING}/letters/${id}/discard`, { version: v, reason }),
    DUNNING_INVALIDATE,
  );
  const send = useAction(
    (body: { channel: "email" | "print" | null; resend: boolean }) =>
      api.post<LetterDetail>(`${DUNNING}/letters/${id}/send`, body),
    DUNNING_INVALIDATE,
  );
  const l = detail.data;
  const error = release.error ?? discard.error ?? send.error;
  const sent = l ? l.deliveries.some((d) => d.status !== "withdrawn") : false;
  return (
    <Dialog
      open
      title={l ? `${l.level_label} ${l.number ?? "(Entwurf)"}` : "Schreiben"}
      onClose={onClose}
      footer={
        <button className="btn" type="button" onClick={onClose}>
          Schließen
        </button>
      }
    >
      <ErrorAlert error={detail.error ?? error} />
      {errorText(error) && <Alert kind="warn">{errorText(error)}</Alert>}
      {!l ? (
        <Loading />
      ) : (
        <>
          <p>
            {l.contact_name} · <span className={LETTER_BADGE[l.status]}>{l.status_label}</span>
            {l.letter_date && ` · vom ${formatDate(l.letter_date)}, Zahlungsfrist ${formatDate(l.deadline)}`}
          </p>
          {l.subject && <p className="small">Betreff: {l.subject}</p>}
          <ul className="plain">
            {l.items.map((i) => (
              <li key={i.invoice_id}>
                {i.invoice_number} vom {formatDate(i.invoice_date)}, fällig {formatDate(i.due_date)}:{" "}
                {formatEuro(i.open_amount)} offen von {formatEuro(i.total)} ({i.level_label})
              </li>
            ))}
          </ul>
          <p>
            Offen insgesamt: <strong>{formatEuro(l.total)}</strong>
            {l.fee !== "0.00" && ` · Mahngebühr ${formatEuro(l.fee)} (eigene Rechnung)`}
          </p>
          {l.stale_confirmed && (
            <p className="small muted">Trotz veralteter Kontoumsätze erstellt (bestätigt).</p>
          )}
          {l.fee_invoice_id && (
            <p className="small">
              Die Mahngebühr liegt als Rechnungsentwurf unter <Link to="/abrechnung">Rechnungen</Link> zur
              Freigabe bereit.
            </p>
          )}
          {l.discard_reason && <p className="small muted">Verworfen: {l.discard_reason}</p>}
          <div className="row">
            <a
              className="btn"
              href={`/api/internal/v1${DUNNING}/letters/${l.id}/pdf`}
              target="_blank"
              rel="noreferrer"
            >
              {l.status === "draft" ? "Vorschau (PDF)" : "PDF"}
            </a>
            {l.status === "draft" && meta.can_approve && (
              <button
                className="btn primary"
                type="button"
                disabled={release.isPending || l.approval_blocked}
                title={
                  l.approval_blocked ? "Vier-Augen-Prinzip: Freigabe durch eine zweite Person" : undefined
                }
                onClick={async () => {
                  if (
                    await confirm(
                      "Schreiben freigeben? Es erhält eine Nummer, das PDF wird archiviert und lässt sich danach nicht mehr ändern.",
                    )
                  )
                    release.mutate(l.version);
                }}
              >
                Freigeben
              </button>
            )}
            {l.status === "draft" && meta.can_prepare && !discarding && (
              <button className="btn danger" type="button" onClick={() => setDiscarding(true)}>
                Verwerfen
              </button>
            )}
            {l.status === "released" && meta.can_send && (
              <>
                <button
                  className="btn primary"
                  type="button"
                  disabled={send.isPending}
                  onClick={async () => {
                    if (
                      !sent ||
                      (await confirm("Das Schreiben wurde bereits versendet. Noch einmal versenden?"))
                    )
                      send.mutate({ channel: null, resend: sent });
                  }}
                >
                  {sent ? "Erneut versenden" : "Versenden"}
                </button>
                <button
                  className="btn"
                  type="button"
                  disabled={send.isPending}
                  onClick={() => send.mutate({ channel: "print", resend: sent })}
                >
                  Per Post (Druckliste)
                </button>
              </>
            )}
          </div>
          {l.approval_blocked && l.status === "draft" && (
            <p className="small muted">Sie haben den Entwurf erstellt; freigeben muss eine zweite Person.</p>
          )}
          {discarding && (
            <form
              noValidate
              aria-label="Entwurf verwerfen"
              onSubmit={async (e: FormEvent) => {
                e.preventDefault();
                if (await discard.mutateAsync(l.version).catch(() => null)) setDiscarding(false);
              }}
            >
              <TextArea
                label="Grund für das Verwerfen"
                value={reason}
                onChange={setReason}
                error={fieldError(discard.error, "reason")}
                required
                maxLength={500}
              />
              <div className="row">
                <button className="btn" type="button" onClick={() => setDiscarding(false)}>
                  Zurück
                </button>
                <button className="btn danger" type="submit" disabled={discard.isPending}>
                  Entwurf verwerfen
                </button>
              </div>
            </form>
          )}
          {l.deliveries.length > 0 && (
            <>
              <h3>Versand</h3>
              <ul className="plain">
                {l.deliveries.map((d) => (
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
    queryKey: ["dunning", "print-list"],
    queryFn: () => api.get<PrintEntry[]>(`${DUNNING}/print-list`),
  });
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const { confirm, element } = useConfirm();
  const printed = useAction(
    (ids: string[]) => api.post<{ count: number }>(`${DUNNING}/print-list/printed`, { ids }),
    DUNNING_INVALIDATE,
  );
  const withdraw = useAction(
    (id: string) => api.post(`${DUNNING}/deliveries/${id}/withdraw`, {}),
    DUNNING_INVALIDATE,
  );
  const items = list.data ?? [];
  const chosen = items.filter((i) => selected.has(i.delivery_id)).map((i) => i.delivery_id);
  const target = chosen.length ? chosen : items.map((i) => i.delivery_id);
  return (
    <section className="card" aria-labelledby="dunning-print-title">
      <div className="row space-between">
        <h2 id="dunning-print-title">Druckliste Mahnungen</h2>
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
              if (await confirm(`${target.length} Einträge als gedruckt und versendet markieren?`)) {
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
      <ErrorAlert error={list.error ?? printed.error ?? withdraw.error} />
      {list.isLoading ? (
        <Loading />
      ) : (
        <div className="table-wrap" role="region" aria-label="Druckliste Mahnungen" tabIndex={0}>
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
                <th>Schreiben</th>
                <th>Zahler</th>
                <th>Offen</th>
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
                    <div className="small muted">{i.level_label}</div>
                  </td>
                  <td>{i.contact_name}</td>
                  <td>{formatEuro(i.total)}</td>
                  <td className="small">{i.reason}</td>
                  <td className="actions">
                    <button
                      className="btn small"
                      type="button"
                      onClick={async () => {
                        if (await confirm(`${i.number} von der Druckliste nehmen, ohne es zu versenden?`))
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

function SettingsView({ meta }: { meta: DunningMeta }) {
  // „Gespeichert.“ liegt hier, weil das Formular nach dem Speichern mit der neuen Version neu aufgebaut wird
  const [saved, setSaved] = useState(false);
  const cfg = useQuery({
    queryKey: ["dunning", "settings"],
    queryFn: () => api.get<DunningSettingsView>(`${DUNNING}/settings`),
  });
  return (
    <section className="card" aria-labelledby="dunning-settings-title">
      <h2 id="dunning-settings-title">Einstellungen</h2>
      <ErrorAlert error={cfg.error} />
      {!cfg.data ? (
        <Loading />
      ) : (
        <ReadOnlyScope editable={meta.can_settings}>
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
  cfg: DunningSettingsView;
  saved: boolean;
  setSaved: (v: boolean) => void;
}) {
  const [waits, setWaits] = useState(cfg.waits.map(String));
  const [deadline, setDeadline] = useState(String(cfg.deadline_days));
  const [minAmount, setMinAmount] = useState(euroInput(cfg.min_amount));
  const [fees, setFees] = useState(cfg.fees.map(euroInput));
  const [revenue, setRevenue] = useState(cfg.fee_revenue_item_id ?? "");
  const [texts, setTexts] = useState(cfg.texts);
  const [closing, setClosing] = useState(cfg.closing);
  const [preview, setPreview] = useState<number | null>(null);
  const save = useAction(
    () =>
      api.put<DunningSettingsView>(`${DUNNING}/settings`, {
        waits: waits.map((w) => Number(w)),
        deadline_days: Number(deadline),
        min_amount: parseEuro(minAmount || "0"),
        fees: fees.map((f) => parseEuro(f || "0")),
        fee_revenue_item_id: revenue || null,
        texts,
        closing,
        version: cfg.version,
      }),
    DUNNING_INVALIDATE,
  );
  const err = (k: string) => fieldError(save.error, k);
  const textHint = (t: string) => {
    const bad = unknownPlaceholders(t, cfg.placeholders);
    return bad.length ? `Unbekannt: ${bad.map((b) => `{${b}}`).join(", ")}` : undefined;
  };
  async function submit(e: FormEvent) {
    e.preventDefault();
    setSaved(false);
    if (await save.mutateAsync(undefined).catch(() => null)) setSaved(true);
  }
  return (
    <form onSubmit={submit} noValidate aria-label="Einstellungen Mahnwesen">
      <ErrorAlert error={save.error} />
      {saved && <Alert kind="ok">Gespeichert.</Alert>}
      <h3>Stufen und Fristen</h3>
      <div className="grid-3">
        {WAIT_LABELS.map((label, i) => (
          <Field
            key={label}
            label={label}
            type="number"
            min={0}
            max={365}
            value={waits[i]}
            onChange={(e) => setWaits(waits.map((w, n) => (n === i ? e.target.value : w)))}
            error={err(`waits.${i}`) ?? (i === 0 ? err("waits") : undefined)}
          />
        ))}
      </div>
      <div className="grid-3">
        <Field
          label="Neue Zahlungsfrist je Schreiben (Tage)"
          type="number"
          min={1}
          max={90}
          value={deadline}
          onChange={(e) => setDeadline(e.target.value)}
          error={err("deadline_days")}
        />
        <Field
          label="Mindestbetrag je Zahler (€)"
          inputMode="decimal"
          value={minAmount}
          onChange={(e) => setMinAmount(e.target.value)}
          error={err("min_amount")}
          hint="Darunter wird nicht gemahnt."
        />
      </div>
      <h3>Mahngebühr</h3>
      <p className="small muted">
        0 = keine Gebühr. Ist eine Gebühr hinterlegt, entsteht bei der Freigabe ein Rechnungsentwurf über den
        gewählten Erlös (mit dessen Steuersatz, z. B. 0 %), den Sie wie jede Rechnung freigeben.
      </p>
      <div className="grid-3">
        {LEVEL_NAMES.map((name, i) => (
          <Field
            key={name}
            label={`${name} (€)`}
            inputMode="decimal"
            value={fees[i]}
            onChange={(e) => setFees(fees.map((f, n) => (n === i ? e.target.value : f)))}
            error={err(`fees.${i}`) ?? (i === 0 ? err("fees") : undefined)}
          />
        ))}
      </div>
      <SelectField
        label="Erlös für die Mahngebühr"
        value={revenue}
        onChange={setRevenue}
        error={err("fee_revenue_item_id")}
        options={[
          { value: "", label: "– keiner –" },
          ...cfg.revenue_items
            .filter((r) => r.active || r.id === cfg.fee_revenue_item_id)
            .map((r) => ({ value: r.id, label: r.active ? r.name : `${r.name} (deaktiviert)` })),
        ]}
      />
      <h3>Texte</h3>
      <p className="small muted">
        Platzhalter:{" "}
        {Object.entries(cfg.placeholders)
          .map(([k, v]) => `{${k}} ${v}`)
          .join(" · ")}
      </p>
      {texts.map((text, i) => {
        const name = LEVEL_NAMES[i] ?? "";
        return (
          <fieldset key={name} className="plain">
            <legend>{name}</legend>
            <Field
              label={`Betreff ${name}`}
              value={text.subject}
              maxLength={200}
              onChange={(e) =>
                setTexts(texts.map((t, n) => (n === i ? { ...t, subject: e.target.value } : t)))
              }
              error={err(`texts.${i}.subject`) ?? textHint(text.subject)}
            />
            <TextArea
              label={`Text ${name}`}
              rows={6}
              value={text.body}
              maxLength={5000}
              onChange={(v) => setTexts(texts.map((t, n) => (n === i ? { ...t, body: v } : t)))}
              error={err(`texts.${i}.body`) ?? textHint(text.body)}
            />
            <button className="btn small" type="button" onClick={() => setPreview(preview === i ? null : i)}>
              {preview === i ? "Vorschau schließen" : "Vorschau mit Beispielwerten"}
            </button>
            {preview === i && (
              <div className="sample-preview">
                <p>
                  <strong>{renderSample(text.subject, cfg.sample_values)}</strong>
                </p>
                <p className="pre-line">{renderSample(text.body, cfg.sample_values)}</p>
                <p className="pre-line">{renderSample(closing, cfg.sample_values)}</p>
              </div>
            )}
          </fieldset>
        );
      })}
      <TextArea
        label="Grußformel (alle Stufen)"
        value={closing}
        onChange={setClosing}
        maxLength={2000}
        error={err("closing") ?? textHint(closing)}
      />
      <div className="row">
        <button className="btn primary" type="submit" disabled={save.isPending}>
          Speichern
        </button>
      </div>
    </form>
  );
}
