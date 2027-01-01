import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import type { Classification } from "../../api/accounting";
import { api } from "../../api/client";
import { formatEuro } from "../../api/contributions";
import {
  budgetUsedPercent,
  exportParams,
  proofState,
  repeatable,
  type FundingOverview,
  type FundingProject,
  type FundingSummary,
} from "../../api/funding";
import { useAction } from "../../api/hooks";
import { downloadUrl } from "../../api/members";
import {
  ACCEPT,
  fileUrl,
  uploadForm,
  type ReceiptDocumentDetail,
  type ReceiptDocumentList,
} from "../../api/receipts";
import { useAuth } from "../../auth/AuthContext";
import { formatDate } from "../../components/format";
import { Alert, ErrorAlert, Field, fieldError, Loading } from "../../components/ui";
import { moneyForApi } from "./ReceiptsPage";
import { HelpLink } from "../../components/help/HelpLink";

const BASE = "/accounting/funding";
const INVALIDATE = [["funding-projects"], ["funding-project"], ["funding-overview"], ["documents"]];

function money(v: string | null | undefined): string {
  return v ? v.replace(".", ",") : "";
}

/**
 * Finanzen → Förderprojekte (0.5.4, V-D-03, V-D-04, AT-10, P-13): Förderangaben, förderfähige Kosten-/Erlösarten
 * als Prüfhilfe, Übersicht der Teilpositionen mit fehlenden Nachweisen und Nachweispaket (PDF-Übersicht, ZIP mit
 * Originalen bzw. geschwärzten Kopien, Belegliste und Manifest mit SHA-256).
 */
export function FundingPage() {
  const [selected, setSelected] = useState<string | null>(null);
  const list = useQuery({
    queryKey: ["funding-projects"],
    queryFn: () => api.get<FundingSummary[]>(`${BASE}/projects`),
  });
  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Förderprojekte</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Ein Projekt wird unter Finanzen → Klassifikation angelegt und dort als Förderprojekt
            gekennzeichnet. Hier pflegen Sie Fördergeber, Budget und förderfähige Kosten, sehen die
            zugeordneten Teilpositionen mit fehlenden Nachweisen und laden das Nachweispaket herunter.
          </p>
        </div>
      </div>
      <ErrorAlert error={list.error} />
      {!list.data ? (
        <Loading />
      ) : list.data.length === 0 ? (
        <Alert>
          Noch kein Förderprojekt. Kennzeichnen Sie unter Finanzen → Klassifikation ein Projekt als
          „Förderprojekt“.
        </Alert>
      ) : (
        <div className="table-wrap">
          <table>
            <caption className="sr-only">Förderprojekte</caption>
            <thead>
              <tr>
                <th scope="col">Projekt</th>
                <th scope="col">Fördergeber</th>
                <th scope="col">Zeitraum</th>
                <th scope="col" className="num">
                  Budget
                </th>
                <th scope="col" className="num">
                  Einnahmen
                </th>
                <th scope="col" className="num">
                  Ausgaben
                </th>
                <th scope="col" className="num">
                  Restbudget
                </th>
                <th scope="col">Nachweise</th>
              </tr>
            </thead>
            <tbody>
              {list.data.map((p) => {
                const used = budgetUsedPercent(p.budget, p.expense);
                return (
                  <tr key={p.id} className={selected === p.id ? "row-strong" : undefined}>
                    <td>
                      <button type="button" className="btn link" onClick={() => setSelected(p.id)}>
                        {p.code} {p.name}
                      </button>
                      {!p.active && <span className="badge"> inaktiv</span>}
                    </td>
                    <td>{p.funder ?? <span className="muted">fehlt</span>}</td>
                    <td>
                      {formatDate(p.date_from)} – {formatDate(p.date_to)}
                    </td>
                    <td className="num">{p.budget ? formatEuro(p.budget) : "–"}</td>
                    <td className="num">{formatEuro(p.income)}</td>
                    <td className="num">
                      {formatEuro(p.expense)}
                      {used !== null && <span className="small muted"> ({used} %)</span>}
                    </td>
                    <td className="num">{p.budget_remaining ? formatEuro(p.budget_remaining) : "–"}</td>
                    <td>
                      {p.positions === 0 ? (
                        <span className="muted">keine Positionen</span>
                      ) : p.missing === 0 ? (
                        <span className="badge ok">vollständig</span>
                      ) : (
                        <span className="badge warn">{p.missing} fehlen</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {selected && <ProjectDetail key={selected} id={selected} />}
    </>
  );
}

function ProjectDetail({ id }: { id: string }) {
  const prj = useQuery({
    queryKey: ["funding-project", id],
    queryFn: () => api.get<FundingProject>(`${BASE}/projects/${id}`),
  });
  const p = prj.data;
  if (!p) return prj.error ? <ErrorAlert error={prj.error} /> : <Loading />;
  return (
    <>
      <h2>
        {p.code} {p.name}
      </h2>
      <MasterData key={p.version} p={p} />
      <ProjectDocuments p={p} />
      <Overview p={p} />
    </>
  );
}

// --------------------------------------------------------------------------------------- Förderangaben

function MasterData({ p }: { p: FundingProject }) {
  const { can } = useAuth();
  const editable = can("accounting.master_data");
  const cls = useQuery({
    queryKey: ["classification"],
    queryFn: () => api.get<Classification>("/accounting/classification"),
  });
  const [funder, setFunder] = useState(p.funder ?? "");
  const [reference, setReference] = useState(p.file_reference ?? "");
  const [budget, setBudget] = useState(money(p.budget));
  const [ownShare, setOwnShare] = useState(money(p.own_share));
  const [reportDate, setReportDate] = useState(p.report_date ?? "");
  const [retainUntil, setRetainUntil] = useState(p.retain_until ?? "");
  const [note, setNote] = useState(p.funding_note ?? "");
  const [types, setTypes] = useState<string[]>(p.eligible_type_ids);
  const [purposes, setPurposes] = useState<string[]>(p.eligible_purpose_ids);
  const save = useAction((body: unknown) => api.put(`${BASE}/projects/${p.id}`, body), INVALIDATE);
  const err = (k: string) => fieldError(save.error, k);
  const expenseCats = (cls.data?.categories ?? []).filter((c) => c.direction !== "income");
  function toggle(list: string[], set: (v: string[]) => void, value: string) {
    set(list.includes(value) ? list.filter((x) => x !== value) : [...list, value]);
  }
  async function submit(e: FormEvent) {
    e.preventDefault();
    await save
      .mutateAsync({
        funder: funder || null,
        file_reference: reference || null,
        budget: moneyForApi(budget) || null,
        own_share: moneyForApi(ownShare) || null,
        report_date: reportDate || null,
        retain_until: retainUntil || null,
        funding_note: note || null,
        eligible_type_ids: types,
        eligible_purpose_ids: purposes,
        version: p.version,
      })
      .catch(() => null);
  }
  return (
    <section className="card" aria-labelledby="funding-master">
      <h3 id="funding-master">Förderangaben</h3>
      <form onSubmit={submit} noValidate>
        <ErrorAlert error={save.error} />
        <fieldset disabled={!editable}>
          <legend className="sr-only">Förderangaben</legend>
          <div className="row">
            <Field
              label="Fördergeber"
              value={funder}
              onChange={(e) => setFunder(e.target.value)}
              maxLength={200}
              required
              error={err("funder")}
            />
            <Field
              label="Aktenzeichen / Bescheid"
              value={reference}
              onChange={(e) => setReference(e.target.value)}
              maxLength={100}
              error={err("file_reference")}
            />
          </div>
          <div className="row">
            <Field
              label="Bewilligtes Budget (€)"
              inputMode="decimal"
              value={budget}
              onChange={(e) => setBudget(e.target.value)}
              required
              error={err("budget")}
            />
            <Field
              label="Eigenanteil (€)"
              inputMode="decimal"
              value={ownShare}
              onChange={(e) => setOwnShare(e.target.value)}
              error={err("own_share")}
            />
            <Field
              label="Stichtag des Verwendungsnachweises"
              type="date"
              value={reportDate}
              onChange={(e) => setReportDate(e.target.value)}
              error={err("report_date")}
            />
            <Field
              label="Aufbewahren bis"
              type="date"
              value={retainUntil}
              onChange={(e) => setRetainUntil(e.target.value)}
              hint="Vorgabe des Fördergebers, falls länger als 8 Jahre"
              error={err("retain_until")}
            />
          </div>
          <div className="field">
            <label htmlFor={`funding-note-${p.id}`}>Hinweise zur Förderung</label>
            <textarea
              id={`funding-note-${p.id}`}
              value={note}
              maxLength={1000}
              onChange={(e) => setNote(e.target.value)}
            />
          </div>
          <h4>Förderfähige Kosten (Prüfhilfe)</h4>
          <p className="small muted">
            Ausgaben anderer Kosten-/Erlösarten oder Verwendungen werden in der Übersicht als „nicht
            förderfähig?“ markiert. Das ist nur ein Hinweis; maßgeblich ist der Förderbescheid. Ohne Auswahl
            gibt es keine Markierung.
          </p>
          {!cls.data ? (
            <Loading />
          ) : (
            expenseCats.map((c) => (
              <fieldset key={c.id} className="card nested">
                <legend>
                  {c.code} {c.name}
                </legend>
                {c.types.map((t) => (
                  <div key={t.id}>
                    <label className="check">
                      <input
                        type="checkbox"
                        checked={types.includes(t.id)}
                        onChange={() => toggle(types, setTypes, t.id)}
                      />
                      <span>
                        {t.code} {t.name} (alle Verwendungen)
                      </span>
                    </label>
                    {!types.includes(t.id) &&
                      t.purposes.length > 1 &&
                      t.purposes.map((pu) => (
                        <label key={pu.id} className="check indent-1">
                          <input
                            type="checkbox"
                            checked={purposes.includes(pu.id)}
                            onChange={() => toggle(purposes, setPurposes, pu.id)}
                          />
                          <span>
                            {pu.code} {pu.name}
                          </span>
                        </label>
                      ))}
                  </div>
                ))}
              </fieldset>
            ))
          )}
          {err("eligible_type_ids") && <p className="error">{err("eligible_type_ids")}</p>}
          {editable && (
            <button className="btn primary" type="submit" disabled={save.isPending}>
              Förderangaben speichern
            </button>
          )}
        </fieldset>
        {!editable && <p className="small muted">Zum Ändern fehlt das Recht „Klassifikation pflegen“.</p>}
      </form>
    </section>
  );
}

// ------------------------------------------------------------------------------------ Projektunterlagen

function ProjectDocuments({ p }: { p: FundingProject }) {
  const { can } = useAuth();
  const canWrite = can("documents.write");
  const [file, setFile] = useState<File | null>(null);
  const [choice, setChoice] = useState("");
  const [removing, setRemoving] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const notices = useQuery({
    queryKey: ["documents", "funding_notice"],
    queryFn: () => api.get<ReceiptDocumentList>("/accounting/documents?doc_type=funding_notice"),
    enabled: canWrite,
  });
  const add = useAction(
    (documentId: string) => api.post(`${BASE}/projects/${p.id}/documents`, { document_id: documentId }),
    INVALIDATE,
  );
  const upload = useAction(
    (fd: FormData) => api.post<ReceiptDocumentDetail>("/accounting/documents", fd),
    INVALIDATE,
  );
  const remove = useAction(
    (linkId: string) => api.post(`${BASE}/projects/${p.id}/documents/${linkId}/remove`, { reason }),
    INVALIDATE,
  );
  const attached = new Set(p.documents.map((d) => d.document_id));
  const options = (notices.data?.items ?? []).filter((d) => !attached.has(d.id));
  return (
    <section className="card" aria-labelledby="funding-docs">
      <h3 id="funding-docs">Projektunterlagen</h3>
      <p className="small muted">
        Förderbescheid, Antrag oder Schriftwechsel. Sie liegen im Nachweispaket im Ordner „Projektunterlagen“.
      </p>
      {p.documents.length === 0 ? (
        <p className="muted">Keine Unterlagen abgelegt.</p>
      ) : (
        <ul className="plain">
          {p.documents.map((d) => (
            <li key={d.id}>
              <a href={fileUrl(d.document_id)}>{d.label}</a> · {d.file_name}
              {canWrite && removing !== d.id && (
                <>
                  {" "}
                  <button className="btn small" type="button" onClick={() => setRemoving(d.id)}>
                    Entfernen
                  </button>
                </>
              )}
              {removing === d.id && (
                <div className="row">
                  <Field
                    label="Grund für das Entfernen"
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                    maxLength={300}
                  />
                  <button
                    className="btn"
                    type="button"
                    disabled={reason.trim().length < 3 || remove.isPending}
                    onClick={async () => {
                      if (await remove.mutateAsync(d.id).catch(() => null)) {
                        setRemoving(null);
                        setReason("");
                      }
                    }}
                  >
                    Unterlage entfernen
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      {canWrite && (
        <>
          <div className="row">
            <div className="field">
              <label htmlFor={`funding-upload-${p.id}`}>Förderbescheid hochladen</label>
              <input
                id={`funding-upload-${p.id}`}
                type="file"
                accept={ACCEPT}
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              />
            </div>
            <button
              className="btn"
              type="button"
              disabled={!file || upload.isPending || add.isPending}
              onClick={async () => {
                if (!file) return;
                const fd = uploadForm(file, { doc_type: "funding_notice", number: p.file_reference });
                const d = await upload.mutateAsync(fd).catch(() => null);
                if (d && (await add.mutateAsync(d.id).catch(() => null))) setFile(null);
              }}
            >
              Hochladen und ablegen
            </button>
          </div>
          {options.length > 0 && (
            <div className="row">
              <div className="field">
                <label htmlFor={`funding-pick-${p.id}`}>Vorhandenen Förderbescheid ablegen</label>
                <select
                  id={`funding-pick-${p.id}`}
                  value={choice}
                  onChange={(e) => setChoice(e.target.value)}
                >
                  <option value="">– auswählen –</option>
                  {options.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.type_label} {d.number ?? ""} · {d.file_name}
                    </option>
                  ))}
                </select>
              </div>
              <button
                className="btn"
                type="button"
                disabled={!choice || add.isPending}
                onClick={async () => {
                  if (await add.mutateAsync(choice).catch(() => null)) setChoice("");
                }}
              >
                Ablegen
              </button>
            </div>
          )}
        </>
      )}
      <ErrorAlert error={upload.error ?? add.error ?? remove.error} />
    </section>
  );
}

// ---------------------------------------------------------------------------------------- Übersicht

function Overview({ p }: { p: FundingProject }) {
  const { can } = useAuth();
  const [from, setFrom] = useState(p.default_from);
  const [to, setTo] = useState(p.default_to);
  const [redacted, setRedacted] = useState(false);
  const valid = Boolean(from && to && from <= to);
  const ov = useQuery({
    queryKey: ["funding-overview", p.id, from, to],
    queryFn: () =>
      api.get<FundingOverview>(
        `${BASE}/projects/${p.id}/overview?${new URLSearchParams({ date_from: from, date_to: to })}`,
      ),
    enabled: valid,
  });
  const o = ov.data;
  const download = (format: "zip" | "pdf" | "csv" | "xlsx") =>
    downloadUrl(`${BASE}/projects/${p.id}/export`, exportParams(from, to, format, redacted));
  return (
    <section className="card" aria-labelledby="funding-overview">
      <h3 id="funding-overview">Übersicht und Nachweispaket</h3>
      <div className="row">
        <Field label="Von" type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
        <Field label="Bis" type="date" value={to} onChange={(e) => setTo(e.target.value)} />
      </div>
      {!valid && <Alert kind="warn">Bitte einen gültigen Zeitraum wählen.</Alert>}
      <ErrorAlert error={ov.error} />
      {valid && !o && !ov.error && <Loading />}
      {o && <OverviewBody o={o} />}
      {o &&
        (can("accounting.export") ? (
          <>
            <label className="check">
              <input type="checkbox" checked={redacted} onChange={(e) => setRedacted(e.target.checked)} />
              <span>Im Paket geschwärzte Kopien verwenden, wo vorhanden (Originale bleiben intern)</span>
            </label>
            <div className="row">
              <button type="button" className="btn primary" onClick={() => download("zip")}>
                Nachweispaket (ZIP) herunterladen
              </button>
              <button type="button" className="btn" onClick={() => download("pdf")}>
                PDF-Übersicht
              </button>
              <button type="button" className="btn" onClick={() => download("csv")}>
                Belegliste (CSV)
              </button>
              <button type="button" className="btn" onClick={() => download("xlsx")}>
                Belegliste (Excel)
              </button>
            </div>
          </>
        ) : (
          <p className="small muted">Zum Herunterladen fehlt das Recht „Auswertungen herunterladen“.</p>
        ))}
    </section>
  );
}

function OverviewBody({ o }: { o: FundingOverview }) {
  const [state, kind] = proofState(o);
  return (
    <>
      <dl className="facts">
        <dt>Einnahmen</dt>
        <dd>{formatEuro(o.income)}</dd>
        <dt>Ausgaben</dt>
        <dd>{formatEuro(o.expense)}</dd>
        <dt>Restmittel (Einnahmen − Ausgaben)</dt>
        <dd>{formatEuro(o.balance)}</dd>
        {o.budget && (
          <>
            <dt>Restbudget (Budget − Ausgaben)</dt>
            <dd>{formatEuro(o.budget_remaining)}</dd>
          </>
        )}
        <dt>Nachweise</dt>
        <dd>
          <span className={`badge ${kind}`}>{state}</span>
        </dd>
      </dl>
      {!o.complete && o.rows.length > 0 && (
        <Alert kind="warn">
          Nachweise unvollständig: Das Paket wird als „UNVOLLSTÄNDIG“ gekennzeichnet; fehlende Nachweise
          stehen in der Übersicht und im Manifest.
        </Alert>
      )}
      {o.rows.length > 0 && !repeatable(o) && (
        <Alert>
          {o.not_finalized > 0 && `${o.not_finalized} Position(en) sind noch nicht festgeschrieben. `}
          {!o.period_closed && "Der Zeitraum ist nicht abgeschlossen. "}
          Ein später erzeugtes Paket kann deshalb abweichen.
        </Alert>
      )}
      {o.rows.length === 0 ? (
        <p className="muted">Im Zeitraum sind diesem Projekt keine Teilpositionen zugeordnet.</p>
      ) : (
        <div className="table-wrap">
          <table className="compact">
            <caption className="sr-only">Teilpositionen des Projekts</caption>
            <thead>
              <tr>
                <th scope="col">Nr.</th>
                <th scope="col">Datum</th>
                <th scope="col">Konto</th>
                <th scope="col">Gegenseite / Zweck</th>
                <th scope="col">Zuordnung</th>
                <th scope="col" className="num">
                  Betrag
                </th>
                <th scope="col">Beleg-Nr.</th>
                <th scope="col">Nachweise</th>
              </tr>
            </thead>
            <tbody>
              {o.rows.map((r) => (
                <tr key={r.split_id}>
                  <td>{r.number}</td>
                  <td>{formatDate(r.booking_date)}</td>
                  <td>{r.account_name}</td>
                  <td>
                    {r.counterparty ?? "–"}
                    {r.purpose_text && <div className="small muted">{r.purpose_text}</div>}
                  </td>
                  <td>
                    {r.type}
                    <div className="small muted">{r.purpose}</div>
                    {r.eligible === false && <span className="badge warn">nicht förderfähig?</span>}
                  </td>
                  <td className="num">
                    {formatEuro(r.amount)}
                    {r.amount !== r.tx_amount && (
                      <div className="small muted">von {formatEuro(r.tx_amount)}</div>
                    )}
                  </td>
                  <td>{r.receipt_number ?? <span className="muted">nicht festgeschrieben</span>}</td>
                  <td>
                    {r.receipts.map((d) => (
                      <div key={d.id}>
                        <a href={fileUrl(d.id)}>{d.label}</a>
                      </div>
                    ))}
                    {r.receipt_not_needed && <div className="small muted">Beleg nicht nötig</div>}
                    {r.statements.map((d) => (
                      <div key={d.id}>
                        <a href={fileUrl(d.id)}>{d.label}</a>
                      </div>
                    ))}
                    {r.account_kind === "cash" && <div className="small muted">Kassenbuch</div>}
                    {r.missing.map((m) => (
                      <div key={m}>
                        <span className="badge err">{m}</span>
                      </div>
                    ))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {o.eligible_labels.length > 0 && (
        <p className="small muted">Förderfähig laut Prüfhilfe: {o.eligible_labels.join(", ")}</p>
      )}
    </>
  );
}
