import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { API, api } from "../../api/client";
import { useAction } from "../../api/hooks";
import {
  FREE_GROUP,
  ROW_STATUS,
  STATUS_LABELS,
  formatValue,
  fromApi,
  groupRows,
  inputValue,
  isFiscalYearStart,
  parseValue,
  reasonMissing,
  rowState,
  toApi,
  type MigrationOverview,
  type ReconciliationDetail,
  type ReconciliationRow,
  type ReconciliationSummary,
  type Unit,
} from "../../api/migration";
import { formatDate, formatDateTime } from "../../components/format";
import {
  Alert,
  Dialog,
  ErrorAlert,
  Field,
  fieldError,
  Loading,
  TextArea,
  useConfirm,
} from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

const BASE = "/migration";
const INVALIDATE = [["migration"], ["reconciliation"]];

/**
 * Datenübernahme (0.9.0, V-I-06, AT-15): Stichtag der Übernahme und Abstimmungsprotokolle. Die Anwendung stellt
 * ihre Werte zum Stichtag neben die Werte aus WISO; Abweichungen brauchen eine Begründung, zwei Personen
 * bestätigen (M-1 bis M-8).
 */
export function MigrationPage() {
  const q = useQuery({ queryKey: ["migration"], queryFn: () => api.get<MigrationOverview>(BASE) });
  const [creating, setCreating] = useState(false);
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <ErrorAlert error={q.error} />;
  const ov = q.data;
  return (
    <div className="page">
      <div className="page-title">
        <h1>Datenübernahme</h1>
        <HelpLink />
      </div>
      <p className="muted">
        Abgleich der aus WISO übernommenen Daten zum Stichtag: Die Anwendung berechnet ihre Werte, Sie tragen
        die Werte aus WISO ein. Jede Abweichung und jeder nicht verglichene Wert braucht eine Begründung. Ein
        vorgelegtes Protokoll bestätigen zwei verschiedene Personen; danach ist es unveränderlich und als PDF
        abrufbar. Der monatliche Vergleich nach dem Umstieg läuft außerhalb der Anwendung (Betriebshandbuch
        „Datenübernahme“).
      </p>
      <CutoffCard ov={ov} />
      <section className="card" aria-labelledby="rec-list">
        <div className="toolbar">
          <h2 id="rec-list">Abstimmungsprotokolle ({ov.items.length})</h2>
          <button
            type="button"
            className="btn primary"
            disabled={!ov.cutoff_date}
            title={ov.cutoff_date ? undefined : "Zuerst den Stichtag festlegen."}
            onClick={() => setCreating(true)}
          >
            Neues Protokoll
          </button>
        </div>
        {ov.items.length === 0 ? (
          <p className="muted">Noch keine Abstimmungsprotokolle.</p>
        ) : (
          <SummaryTable items={ov.items} />
        )}
      </section>
      {creating && <CreateDialog onClose={() => setCreating(false)} />}
    </div>
  );
}

function CutoffCard({ ov }: { ov: MigrationOverview }) {
  const [cutoff, setCutoff] = useState(ov.cutoff_date ?? "");
  const [seen, setSeen] = useState(ov.settings_version);
  if (seen !== ov.settings_version) {
    setSeen(ov.settings_version);
    setCutoff(ov.cutoff_date ?? "");
  }
  const save = useAction((body: unknown) => api.put(`${BASE}/settings`, body), INVALIDATE);
  const notStart = cutoff !== "" && !isFiscalYearStart(cutoff, ov.fiscal_year_start_month);
  async function submit(e: FormEvent) {
    e.preventDefault();
    await save.mutateAsync({ cutoff_date: cutoff || null, version: ov.settings_version }).catch(() => null);
  }
  return (
    <section className="card" aria-labelledby="cutoff-h">
      <h2 id="cutoff-h">Stichtag der Übernahme</h2>
      <form className="toolbar" onSubmit={submit} noValidate>
        <Field
          label="Stichtag"
          type="date"
          value={cutoff}
          onChange={(e) => setCutoff(e.target.value)}
          hint={`Erster Tag eines Geschäftsjahres (Beginn im Monat ${ov.fiscal_year_start_month}).`}
          error={
            fieldError(save.error, "cutoff_date") ??
            (notStart ? "Der Stichtag muss ein Geschäftsjahresbeginn sein." : undefined)
          }
        />
        <button
          type="submit"
          className="btn"
          disabled={save.isPending || notStart || cutoff === (ov.cutoff_date ?? "")}
        >
          Speichern
        </button>
      </form>
      <ErrorAlert error={save.error} />
      <p className="muted small">
        Abrechnungsbeginn (Beiträge → Einstellungen):{" "}
        {ov.billing_start ? formatDate(ov.billing_start) : "nicht gesetzt"}. Vorhandene Protokolle behalten
        ihren Stichtag.
      </p>
      {ov.hints.map((h) => (
        <Alert key={h} kind="warn">
          {h}
        </Alert>
      ))}
    </section>
  );
}

function ResultBadges({ r }: { r: Pick<ReconciliationSummary, "match" | "deviation" | "missing"> }) {
  if (r.match === null) return <>–</>;
  return (
    <>
      <span className="badge ok">{r.match} gleich</span>{" "}
      {!!r.deviation && <span className="badge err">{r.deviation} abweichend</span>}{" "}
      {!!r.missing && <span className="badge warn">{r.missing} nicht verglichen</span>}
    </>
  );
}

function StatusBadge({ status }: { status: ReconciliationSummary["status"] }) {
  const cls = status === "confirmed" ? "badge ok" : status === "submitted" ? "badge warn" : "badge";
  return <span className={cls}>{STATUS_LABELS[status]}</span>;
}

function SummaryTable({ items }: { items: ReconciliationSummary[] }) {
  return (
    <table className="table compact" aria-labelledby="rec-list">
      <thead>
        <tr>
          <th>Protokoll</th>
          <th>Stichtag</th>
          <th>Stand</th>
          <th>Ergebnis</th>
          <th>Bestätigt</th>
        </tr>
      </thead>
      <tbody>
        {items.map((r) => (
          <tr key={r.id}>
            <td>
              <Link to={`/datenuebernahme/${r.id}`}>{r.title}</Link>
              <div className="muted small">
                angelegt {formatDateTime(r.created_at)}
                {r.created_by ? ` von ${r.created_by}` : ""}
              </div>
            </td>
            <td>{formatDate(r.cutoff_date)}</td>
            <td>
              <StatusBadge status={r.status} />
            </td>
            <td>
              <ResultBadges r={r} />
            </td>
            <td>
              {r.confirmed_at ? (
                <>
                  {formatDateTime(r.confirmed_at)}
                  <div className="muted small">{r.confirmed_by.join(", ")}</div>
                </>
              ) : (
                "–"
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function CreateDialog({ onClose }: { onClose: () => void }) {
  const [title, setTitle] = useState("Übernahme aus WISO");
  const navigate = useNavigate();
  const create = useAction(
    (body: unknown) => api.post<{ id: string }>(`${BASE}/reconciliations`, body),
    INVALIDATE,
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    const r = await create.mutateAsync({ title }).catch(() => null);
    if (r) navigate(`/datenuebernahme/${r.id}`);
  }
  return (
    <Dialog
      open
      title="Neues Abstimmungsprotokoll"
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Abbrechen
          </button>
          <button type="submit" form="rec-create" className="btn primary" disabled={create.isPending}>
            Anlegen
          </button>
        </>
      }
    >
      <form id="rec-create" onSubmit={submit} noValidate>
        <ErrorAlert error={create.error} />
        <Field
          label="Bezeichnung"
          value={title}
          maxLength={120}
          required
          onChange={(e) => setTitle(e.target.value)}
          hint="z. B. „Testmigration“ oder „Übernahme zum Stichtag“"
          error={fieldError(create.error, "title")}
        />
        <p className="muted small">Das Protokoll übernimmt den aktuellen Stichtag.</p>
      </form>
    </Dialog>
  );
}

/** Eingaben eines Entwurfs: WISO-Wert und Begründung je Zeile, freie Zeilen vollständig. */
interface Draft {
  title: string;
  values: Record<string, { wiso: string; reason: string }>;
  free: { label: string; unit: Unit; wiso: string; app: string; reason: string }[];
}

function toDraft(d: ReconciliationDetail): Draft {
  const values: Draft["values"] = {};
  const free: Draft["free"] = [];
  for (const r of d.rows) {
    if (r.free)
      free.push({
        label: r.label,
        unit: r.unit,
        wiso: inputValue(r.wiso, r.unit),
        app: inputValue(r.app, r.unit),
        reason: r.reason ?? "",
      });
    else values[r.key] = { wiso: inputValue(r.wiso, r.unit), reason: r.reason ?? "" };
  }
  return { title: d.title, values, free };
}

/** Eingaben in den Aufruf für das Speichern; ungültige Eingaben werden gemeldet statt still verworfen. */
function toBody(d: ReconciliationDetail, draft: Draft): { body?: unknown; errors: Record<string, string> } {
  const errors: Record<string, string> = {};
  const conv = (raw: string, unit: Unit, key: string) => {
    const n = parseValue(raw, unit);
    if (n === undefined) {
      errors[key] = unit === "amount" ? "Betrag wie 1.234,56 eingeben." : "Ganze Zahl eingeben.";
      return null;
    }
    return n === null ? null : toApi(n, unit);
  };
  const entries: Record<string, { wiso: string | null; reason: string | null }> = {};
  for (const r of d.rows.filter((x) => !x.free)) {
    const v = draft.values[r.key] ?? { wiso: "", reason: "" };
    const wiso = conv(v.wiso, r.unit, `entries.${r.key}.wiso`);
    if (wiso !== null || v.reason.trim()) entries[r.key] = { wiso, reason: v.reason.trim() || null };
  }
  const free_rows = draft.free.map((f, i) => {
    if (!f.label.trim()) errors[`free_rows.${i}.label`] = "Bezeichnung angeben";
    return {
      label: f.label.trim(),
      unit: f.unit,
      wiso: conv(f.wiso, f.unit, `free_rows.${i}.wiso`),
      app: conv(f.app, f.unit, `free_rows.${i}.app`),
      reason: f.reason.trim() || null,
    };
  });
  if (Object.keys(errors).length) return { errors };
  return { body: { title: draft.title.trim(), entries, free_rows, version: d.version }, errors };
}

export function ReconciliationPage() {
  const { id } = useParams();
  const q = useQuery({
    queryKey: ["reconciliation", id],
    queryFn: () => api.get<ReconciliationDetail>(`${BASE}/reconciliations/${id}`),
  });
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <ErrorAlert error={q.error} />;
  return <ReconciliationView key={q.data.id} d={q.data} />;
}

function ReconciliationView({ d }: { d: ReconciliationDetail }) {
  const navigate = useNavigate();
  const { confirm, element: confirmDialog } = useConfirm();
  const [draft, setDraft] = useState<Draft>(() => toDraft(d));
  // Nach dem Speichern (neue Version vom Server) gelten die gespeicherten Werte.
  const [seenVersion, setSeenVersion] = useState(d.version);
  if (seenVersion !== d.version) {
    setSeenVersion(d.version);
    setDraft(toDraft(d));
  }
  const [localErrors, setLocalErrors] = useState<Record<string, string>>({});
  const [rejecting, setRejecting] = useState(false);
  const url = `${BASE}/reconciliations/${d.id}`;
  const save = useAction((body: unknown) => api.put<ReconciliationDetail>(url, body), INVALIDATE);
  const submitAction = useAction((version: number) => api.post(`${url}/submit`, { version }), INVALIDATE);
  const confirmAction = useAction((version: number) => api.post(`${url}/confirm`, { version }), INVALIDATE);
  const remove = useAction((version: number) => api.del(`${url}?version=${version}`), INVALIDATE);
  const editable = d.status === "draft";
  const error = save.error ?? submitAction.error ?? confirmAction.error ?? remove.error;
  const fieldErr = (k: string) => localErrors[k] ?? fieldError(error, k);

  async function persist(): Promise<ReconciliationDetail | null> {
    const { body, errors } = toBody(d, draft);
    setLocalErrors(errors);
    if (!body) return null;
    return save.mutateAsync(body).catch(() => null);
  }
  async function onSave(e: FormEvent) {
    e.preventDefault();
    await persist();
  }
  async function onSubmit() {
    const ok = await confirm(
      "Protokoll speichern und vorlegen? Die Werte der Anwendung werden jetzt festgehalten; danach bestätigen zwei " +
        "Personen oder weisen es mit Begründung zurück.",
    );
    if (!ok) return;
    const saved = await persist();
    if (saved) await submitAction.mutateAsync(saved.version).catch(() => null);
  }
  async function onConfirm() {
    const ok = await confirm(
      d.confirmations.length === 0
        ? "Protokoll als erste Person bestätigen?"
        : "Protokoll als zweite Person bestätigen? Danach ist es unveränderlich und das PDF wird erstellt.",
    );
    if (ok) await confirmAction.mutateAsync(d.version).catch(() => null);
  }
  async function onDelete() {
    if (!(await confirm("Diesen Entwurf löschen?"))) return;
    const done = await remove
      .mutateAsync(d.version)
      .then(() => true)
      .catch(() => false);
    if (done) navigate("/datenuebernahme");
  }

  const rows: (ReconciliationRow & { index?: number })[] = editable
    ? [
        ...d.rows.filter((r) => !r.free),
        ...draft.free.map((f, i) => ({
          key: `free:${i}`,
          group: FREE_GROUP,
          label: f.label,
          unit: f.unit,
          app: null,
          wiso: null,
          difference: null,
          status: "missing" as const,
          reason: null,
          needs_reason: false,
          free: true,
          index: i,
        })),
      ]
    : d.rows;

  return (
    <div className="page">
      <p>
        <Link to="/datenuebernahme">← Datenübernahme</Link>
      </p>
      <div className="page-title">
        <h1>
          {d.title} <StatusBadge status={d.status} />
        </h1>
        <HelpLink />
      </div>
      <p className="muted">
        Stichtag {formatDate(d.cutoff_date)}
        {d.submitted_at && ` · vorgelegt ${formatDateTime(d.submitted_at)} von ${d.submitted_by ?? "–"}`}
        {d.confirmations.map((c) => ` · bestätigt von ${c.name} (${formatDateTime(c.at)})`).join("")}
      </p>
      {d.hints.map((h) => (
        <Alert key={h} kind="warn">
          {h}
        </Alert>
      ))}
      {d.rejected_at && editable && (
        <Alert kind="warn">
          Zurückgewiesen am {formatDateTime(d.rejected_at)} von {d.rejected_by ?? "–"}: {d.reject_reason}
        </Alert>
      )}
      {d.status === "submitted" && (
        <Alert kind="info">
          {d.confirmations.length === 0
            ? "Vorgelegt – es fehlen zwei Bestätigungen."
            : d.first_confirmed_by_me
              ? "Sie haben bestätigt. Die zweite Bestätigung erteilt eine andere Person."
              : "Eine Bestätigung liegt vor; es fehlt die zweite."}
        </Alert>
      )}
      <ErrorAlert error={error} />
      <form onSubmit={onSave} noValidate>
        {editable && (
          <Field
            label="Bezeichnung"
            value={draft.title}
            maxLength={120}
            onChange={(e) => setDraft({ ...draft, title: e.target.value })}
            error={fieldErr("title")}
          />
        )}
        {groupRows(rows).map(([group, items]) => (
          <section className="card" key={group} aria-label={group}>
            <h2>{group}</h2>
            <table className="table compact">
              <thead>
                <tr>
                  <th>Bezeichnung</th>
                  <th className="num">WISO</th>
                  <th className="num">VAMIREO.verein</th>
                  <th className="num">Abweichung</th>
                  <th>Ergebnis</th>
                  <th>Begründung</th>
                  {editable && group === FREE_GROUP && (
                    <th>
                      <span className="sr-only">Aktionen</span>
                    </th>
                  )}
                </tr>
              </thead>
              <tbody>
                {items.map((r) =>
                  editable ? (
                    <EditRow
                      key={r.key}
                      r={r}
                      draft={draft}
                      setDraft={setDraft}
                      minReason={d.min_reason}
                      fieldErr={fieldErr}
                    />
                  ) : (
                    <ViewRow key={r.key} r={r} />
                  ),
                )}
              </tbody>
            </table>
          </section>
        ))}
        {editable && !rows.some((r) => r.group === FREE_GROUP) && (
          <p className="muted">
            Keine weiteren Vergleiche. Freie Zeilen nehmen Werte auf, die die Anwendung nicht kennt.
          </p>
        )}
        <div className="toolbar">
          {editable && (
            <>
              <button
                type="button"
                className="btn"
                disabled={draft.free.length >= 50}
                onClick={() =>
                  setDraft({
                    ...draft,
                    free: [...draft.free, { label: "", unit: "count", wiso: "", app: "", reason: "" }],
                  })
                }
              >
                Freie Zeile hinzufügen
              </button>
              <button type="submit" className="btn" disabled={save.isPending}>
                Speichern
              </button>
              <button type="button" className="btn primary" disabled={save.isPending} onClick={onSubmit}>
                Vorlegen
              </button>
              <button type="button" className="btn danger" onClick={onDelete}>
                Entwurf löschen
              </button>
            </>
          )}
          {d.status === "submitted" && (
            <>
              <button
                type="button"
                className="btn primary"
                disabled={d.first_confirmed_by_me || confirmAction.isPending}
                title={
                  d.first_confirmed_by_me ? "Die zweite Bestätigung erteilt eine andere Person." : undefined
                }
                onClick={onConfirm}
              >
                Bestätigen
              </button>
              <button type="button" className="btn" onClick={() => setRejecting(true)}>
                Zurückweisen
              </button>
            </>
          )}
          {d.status === "confirmed" && (
            <a className="btn primary" href={`${API}${url}/pdf`} target="_blank" rel="noopener noreferrer">
              Protokoll als PDF
            </a>
          )}
        </div>
      </form>
      {rejecting && <RejectDialog d={d} url={url} onClose={() => setRejecting(false)} />}
      {confirmDialog}
    </div>
  );
}

function ViewRow({ r }: { r: ReconciliationRow }) {
  const st = ROW_STATUS[r.status];
  return (
    <tr>
      <td>{r.label}</td>
      <td className="num">{formatValue(fromApi(r.wiso, r.unit), r.unit)}</td>
      <td className="num">{formatValue(fromApi(r.app, r.unit), r.unit)}</td>
      <td className="num">{formatValue(fromApi(r.difference, r.unit), r.unit, true)}</td>
      <td>
        <span className={st.badge}>{st.label}</span>
      </td>
      <td>{r.reason ?? "–"}</td>
    </tr>
  );
}

function EditRow({
  r,
  draft,
  setDraft,
  minReason,
  fieldErr,
}: {
  r: ReconciliationRow & { index?: number };
  draft: Draft;
  setDraft: (d: Draft) => void;
  minReason: number;
  fieldErr: (k: string) => string | undefined;
}) {
  const i = r.index;
  const free = i !== undefined ? draft.free[i] : undefined;
  const v = free ?? draft.values[r.key] ?? { wiso: "", reason: "" };
  const appN = free ? (parseValue(free.app, free.unit) ?? null) : fromApi(r.app, r.unit);
  const wisoN = parseValue(v.wiso, r.unit) ?? null;
  const st = rowState(appN, wisoN);
  const missing = reasonMissing(st.status, v.reason, minReason);
  const prefix = free ? `free_rows.${i}` : `entries.${r.key}`;
  const label = free ? free.label || `Freie Zeile ${i! + 1}` : r.label;
  const set = (patch: Partial<{ wiso: string; reason: string; app: string; label: string; unit: Unit }>) => {
    if (free) {
      const next = [...draft.free];
      next[i!] = { ...free, ...patch };
      setDraft({ ...draft, free: next });
    } else setDraft({ ...draft, values: { ...draft.values, [r.key]: { ...v, ...patch } } });
  };
  const errText = (k: string) => {
    const e = fieldErr(`${prefix}.${k}`);
    return e ? <span className="error">{e}</span> : null;
  };
  return (
    <tr>
      <td>
        {free ? (
          <>
            <input
              aria-label={`Bezeichnung der freien Zeile ${i! + 1}`}
              value={free.label}
              maxLength={120}
              onChange={(e) => set({ label: e.target.value })}
            />
            <select
              aria-label={`Art des Werts in Zeile ${i! + 1}`}
              value={free.unit}
              onChange={(e) => set({ unit: e.target.value as Unit })}
            >
              <option value="count">Anzahl</option>
              <option value="amount">Betrag</option>
            </select>
            {errText("label")}
          </>
        ) : (
          r.label
        )}
      </td>
      <td className="num">
        <input
          className="num"
          inputMode={r.unit === "amount" ? "decimal" : "numeric"}
          aria-label={`WISO-Wert: ${label}`}
          value={v.wiso}
          onChange={(e) => set({ wiso: e.target.value })}
        />
        {errText("wiso")}
      </td>
      <td className="num">
        {free ? (
          <>
            <input
              className="num"
              inputMode={free.unit === "amount" ? "decimal" : "numeric"}
              aria-label={`Wert in VAMIREO.verein: ${label}`}
              value={free.app}
              onChange={(e) => set({ app: e.target.value })}
            />
            {errText("app")}
          </>
        ) : (
          formatValue(appN, r.unit)
        )}
      </td>
      <td className="num">{formatValue(st.difference, r.unit, true)}</td>
      <td>
        <span className={ROW_STATUS[st.status].badge}>{ROW_STATUS[st.status].label}</span>
      </td>
      <td>
        <input
          aria-label={`Begründung: ${label}`}
          value={v.reason}
          maxLength={500}
          aria-invalid={missing ? true : undefined}
          onChange={(e) => set({ reason: e.target.value })}
        />
        {missing && <span className="hint">mindestens {minReason} Zeichen</span>}
        {errText("reason")}
      </td>
      {free && (
        <td className="actions">
          <button
            type="button"
            className="btn"
            onClick={() => setDraft({ ...draft, free: draft.free.filter((_, k) => k !== i) })}
          >
            Entfernen
          </button>
        </td>
      )}
    </tr>
  );
}

function RejectDialog({ d, url, onClose }: { d: ReconciliationDetail; url: string; onClose: () => void }) {
  const [reason, setReason] = useState("");
  const reject = useAction((body: unknown) => api.post(`${url}/reject`, body), INVALIDATE);
  async function submit(e: FormEvent) {
    e.preventDefault();
    await reject
      .mutateAsync({ reason, version: d.version })
      .then(onClose)
      .catch(() => null);
  }
  return (
    <Dialog
      open
      title="Protokoll zurückweisen"
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Abbrechen
          </button>
          <button
            type="submit"
            form="rec-reject"
            className="btn danger"
            disabled={reject.isPending || reason.trim().length < d.min_reason}
          >
            Zurückweisen
          </button>
        </>
      }
    >
      <form id="rec-reject" onSubmit={submit} noValidate>
        <ErrorAlert error={reject.error} />
        <p>Das Protokoll wird wieder ein Entwurf; vorhandene Bestätigungen entfallen.</p>
        <TextArea
          label="Grund"
          value={reason}
          onChange={setReason}
          maxLength={500}
          required
          hint={`mindestens ${d.min_reason} Zeichen`}
          error={fieldError(reject.error, "reason")}
        />
      </form>
    </Dialog>
  );
}
