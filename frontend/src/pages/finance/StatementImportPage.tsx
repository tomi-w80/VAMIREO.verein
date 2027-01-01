import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../../api/client";
import { formatEuro } from "../../api/contributions";
import {
  IMPORT_ACTION_LABELS,
  IMPORT_STATUS_LABELS,
  importActionBadge,
  type CsvMapping,
  type FinanceAccount,
  type ImportAction,
  type StatementImportBrief,
  type StatementImportDetail,
  type StatementImportRowPage,
} from "../../api/finance";
import { useAction } from "../../api/hooks";
import { downloadUrl } from "../../api/members";
import { formatDate, formatDateTime } from "../../components/format";
import { Alert, Dialog, ErrorAlert, Field, Loading, SelectField, useConfirm } from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

const INVALIDATE = [["finance-accounts"], ["finance-transactions"], ["statement-imports"], ["open-incoming"]];
const PAGE_SIZE = 100;
const DATE_FORMAT_LABELS: Record<string, string> = {
  auto: "automatisch erkennen",
  "%d.%m.%Y": "TT.MM.JJJJ",
  "%d.%m.%y": "TT.MM.JJ",
  "%Y-%m-%d": "JJJJ-MM-TT",
  "%d/%m/%Y": "TT/MM/JJJJ",
};

/** Hochladen eines Kontoauszugs für ein Bankkonto; danach weiter zur Vorschau. */
export function StatementUploadDialog({
  account,
  onClose,
}: {
  account: FinanceAccount;
  onClose: () => void;
}) {
  const navigate = useNavigate();
  const [file, setFile] = useState<File | null>(null);
  const upload = useAction(() => {
    const fd = new FormData();
    fd.append("file", file!);
    return api.post<StatementImportDetail>(`/finance/accounts/${account.id}/statement-imports`, fd);
  }, [["statement-imports"]]);
  async function submit(e: FormEvent) {
    e.preventDefault();
    const imp = await upload.mutateAsync(undefined).catch(() => null);
    if (imp) navigate(`/finanzen/importe/${imp.id}`);
  }
  return (
    <Dialog
      open
      title={`Kontoauszug importieren: ${account.name}`}
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button
            className="btn primary"
            type="submit"
            form="statement-upload"
            disabled={!file || upload.isPending}
          >
            {upload.isPending ? "Wird geprüft …" : "Hochladen und prüfen"}
          </button>
        </>
      }
    >
      <form id="statement-upload" onSubmit={submit} noValidate>
        <ErrorAlert error={upload.error} />
        <p className="small muted">
          Unterstützt werden CAMT.053 (auch CAMT.052/054 und ZIP mit mehreren CAMT-Dateien), MT940 und CSV aus
          dem Onlinebanking. Die Datei wird auf Viren geprüft; danach erscheint eine Vorschau. Gebucht wird
          erst, wenn Sie „Übernehmen“ wählen.
        </p>
        <div className="field">
          <label htmlFor="statement-file">Datei</label>
          <input
            id="statement-file"
            type="file"
            accept=".xml,.zip,.sta,.mt940,.txt,.csv"
            required
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
        </div>
      </form>
    </Dialog>
  );
}

/** Liste der Importe eines Bankkontos. */
export function StatementImportList({ accountId }: { accountId: string }) {
  const imports = useQuery({
    queryKey: ["statement-imports", accountId],
    queryFn: () => api.get<StatementImportBrief[]>(`/finance/accounts/${accountId}/statement-imports`),
  });
  return (
    <section className="card" aria-labelledby="imports-title">
      <h2 id="imports-title">Importierte Kontoauszüge</h2>
      <ErrorAlert error={imports.error} />
      {imports.isLoading ? (
        <Loading />
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Hochgeladen</th>
                <th>Datei</th>
                <th>Zeitraum</th>
                <th>Status</th>
                <th>Umsätze</th>
              </tr>
            </thead>
            <tbody>
              {(imports.data ?? []).map((i) => (
                <tr key={i.id}>
                  <td>
                    {formatDateTime(i.created_at)}
                    {i.created_by && <div className="small muted">{i.created_by}</div>}
                  </td>
                  <td>
                    <Link to={`/finanzen/importe/${i.id}`}>{i.file_name}</Link>
                    <div className="small muted">
                      {i.format_label}
                      {i.origin === "simulation" && " · Simulation"}
                      {i.origin === "bank" && " · Bankabruf"}
                    </div>
                  </td>
                  <td>{i.period ? `${formatDate(i.period[0])} – ${formatDate(i.period[1])}` : "–"}</td>
                  <td>{IMPORT_STATUS_LABELS[i.status] ?? i.status}</td>
                  <td>
                    {i.status === "applied"
                      ? `${i.imported ?? 0} übernommen`
                      : i.status === "analyzed"
                        ? `${i.counts.to_import ?? 0} zur Übernahme`
                        : "–"}
                  </td>
                </tr>
              ))}
              {imports.data?.length === 0 && (
                <tr>
                  <td colSpan={5} className="muted">
                    Noch keine Kontoauszüge importiert.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

/** Vorschau eines Imports: Prüfung, CSV-Zuordnung, Freigabe vermutlicher Dubletten, Übernahme (V-F-05). */
export function StatementImportPage() {
  const { id = "" } = useParams();
  const qc = useQueryClient();
  const { confirm, element: confirmDialog } = useConfirm();
  const [filter, setFilter] = useState<ImportAction | "">("");
  const [page, setPage] = useState(1);
  const detail = useQuery({
    queryKey: ["statement-imports", "detail", id],
    queryFn: () => api.get<StatementImportDetail>(`/finance/statement-imports/${id}`),
  });
  const params = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) });
  if (filter) params.set("action", filter);
  const rows = useQuery({
    queryKey: ["statement-imports", "rows", id, filter, page],
    queryFn: () => api.get<StatementImportRowPage>(`/finance/statement-imports/${id}/rows?${params}`),
  });
  const imp = detail.data;
  const refresh = () => qc.invalidateQueries({ queryKey: ["statement-imports"] });
  const apply = useAction(
    () =>
      api.post<StatementImportDetail>(`/finance/statement-imports/${id}/apply`, { version: imp!.version }),
    INVALIDATE,
  );
  const discard = useAction(
    () =>
      api.post<StatementImportDetail>(`/finance/statement-imports/${id}/discard`, { version: imp!.version }),
    INVALIDATE,
  );
  const include = useAction(
    ({ rowId, value }: { rowId: string; value: boolean }) =>
      api.put<StatementImportDetail>(`/finance/statement-imports/${id}/rows/${rowId}`, {
        version: imp!.version,
        include: value,
      }),
    [["statement-imports"]],
  );
  if (detail.isLoading) return <Loading />;
  if (!imp) return <ErrorAlert error={detail.error} />;
  const editable = imp.status === "analyzed" && imp.can_import;
  const c = imp.counts;
  const blocked = imp.errors.length > 0 || imp.needs_mapping;

  async function runApply() {
    const ok = await confirm(
      `${c.to_import ?? 0} Umsätze werden als unveränderliche Buchungen übernommen (Eingänge ${formatEuro(
        c.sum_in,
      )}, Ausgänge ${formatEuro((c.sum_out ?? "0").replace("-", ""))}). Dubletten, Vormerkungen und fehlerhafte ` +
        "Zeilen werden nicht übernommen. Fortfahren?",
    );
    if (!ok) return;
    await apply.mutateAsync(undefined).catch(() => refresh());
  }

  async function runDiscard() {
    if (
      !(await confirm(
        "Probelauf verwerfen? Vorschau und Originaldatei werden gelöscht; gebucht wurde nichts.",
      ))
    )
      return;
    await discard.mutateAsync(undefined).catch(() => null);
  }

  return (
    <>
      {confirmDialog}
      <p>
        <Link to={`/finanzen/konten/${imp.account_id}`}>← Buchungen: {imp.account_name}</Link>
      </p>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>
              Kontoauszug: {imp.file_name}
              {imp.origin === "simulation" && <span className="badge warn"> Simulation</span>}
            </h1>
            <HelpLink />
          </div>
          <p className="muted">
            {imp.format_label} · {IMPORT_STATUS_LABELS[imp.status] ?? imp.status} ·{" "}
            {imp.origin === "file" ? "hochgeladen" : "von der Bank abgerufen"}{" "}
            {formatDateTime(imp.created_at)}
            {imp.created_by && <> von {imp.created_by}</>}
            {imp.period && (
              <>
                {" "}
                · Zeitraum {formatDate(imp.period[0])} – {formatDate(imp.period[1])}
              </>
            )}
          </p>
        </div>
        <div className="actions">
          {imp.has_source && (
            <button
              className="btn"
              type="button"
              onClick={() => downloadUrl(`/finance/statement-imports/${imp.id}/source`)}
            >
              Originaldatei
            </button>
          )}
          {editable && (
            <>
              <button className="btn" type="button" onClick={runDiscard} disabled={discard.isPending}>
                Verwerfen
              </button>
              <button
                className="btn primary"
                type="button"
                onClick={runApply}
                disabled={blocked || apply.isPending || (c.to_import ?? 0) === 0}
              >
                Übernehmen
              </button>
            </>
          )}
        </div>
      </div>
      <ErrorAlert error={apply.error ?? discard.error ?? include.error} />
      {imp.status === "applied" && (
        <Alert kind="info">
          Übernommen am {formatDateTime(imp.applied_at!)}: {imp.imported ?? 0} Umsätze. Die Buchungen sind
          unveränderlich; Korrekturen nur per Storno in der Buchungsliste.
        </Alert>
      )}
      {imp.status === "discarded" && (
        <Alert kind="info">Der Probelauf wurde verworfen; gebucht wurde nichts.</Alert>
      )}
      {imp.origin === "simulation" && (
        <Alert kind="warn">
          Simulation: Diese Umsätze sind erfunden und stammen nicht von einer Bank. Nur auf Test- oder
          Schulungskonten übernehmen.
        </Alert>
      )}
      {imp.errors.map((e) => (
        <Alert key={e} kind="error">
          {e}
        </Alert>
      ))}
      {imp.warnings.map((w) => (
        <Alert key={w} kind="warn">
          {w}
        </Alert>
      ))}

      <section className="card" aria-labelledby="import-summary">
        <h2 id="import-summary">Prüfung</h2>
        <div className="table-wrap">
          <table>
            <tbody>
              {(Object.keys(IMPORT_ACTION_LABELS) as ImportAction[]).map((a) => (
                <tr key={a}>
                  <th scope="row">
                    <span className={importActionBadge(a)}>{IMPORT_ACTION_LABELS[a]}</span>
                  </th>
                  <td>{c[a] ?? 0}</td>
                </tr>
              ))}
              <tr>
                <th scope="row">Zur Übernahme</th>
                <td>
                  <strong>{c.to_import ?? 0}</strong>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        {imp.status === "analyzed" && (
          <p>
            Kontostand jetzt {formatEuro(imp.balance_now)} · nach Übernahme{" "}
            <strong>{formatEuro(imp.balance_after)}</strong>
          </p>
        )}
        {imp.statements.some((s) => s.closing_balance !== null) && (
          <div className="table-wrap">
            <table>
              <caption className="small muted">Salden laut Datei</caption>
              <thead>
                <tr>
                  <th>Auszug</th>
                  <th>Anfangssaldo</th>
                  <th>Umsätze</th>
                  <th>Endsaldo</th>
                  <th>Prüfung</th>
                </tr>
              </thead>
              <tbody>
                {imp.statements.map((s, i) => (
                  <tr key={`${s.statement_id ?? ""}-${i}`}>
                    <td>{s.statement_id ?? i + 1}</td>
                    <td>
                      {formatEuro(s.opening_balance)}
                      {s.opening_date && <div className="small muted">{formatDate(s.opening_date)}</div>}
                    </td>
                    <td>{formatEuro(s.entry_sum)}</td>
                    <td>
                      {formatEuro(s.closing_balance)}
                      {s.closing_date && <div className="small muted">{formatDate(s.closing_date)}</div>}
                    </td>
                    <td>
                      {s.balance_ok === null ? (
                        "–"
                      ) : s.balance_ok ? (
                        <span className="badge ok">stimmt</span>
                      ) : (
                        <span className="badge err">stimmt nicht</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {imp.format === "csv" && imp.csv_mapping && (
        <CsvMappingForm imp={imp} editable={editable} onSaved={() => setPage(1)} />
      )}

      <section className="card" aria-labelledby="import-rows">
        <h2 id="import-rows">Umsätze</h2>
        <div className="row">
          <SelectField
            label="Ergebnis"
            value={filter}
            onChange={(v) => {
              setFilter(v as ImportAction | "");
              setPage(1);
            }}
            options={[
              { value: "", label: "alle" },
              ...(Object.keys(IMPORT_ACTION_LABELS) as ImportAction[]).map((a) => ({
                value: a,
                label: IMPORT_ACTION_LABELS[a],
              })),
            ]}
          />
        </div>
        <ErrorAlert error={rows.error} />
        {rows.isLoading ? (
          <Loading />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Nr.</th>
                  <th>Buchungstag</th>
                  <th>Verwendungszweck / Gegenseite</th>
                  <th>Betrag</th>
                  <th>Ergebnis</th>
                </tr>
              </thead>
              <tbody>
                {(rows.data?.items ?? []).map((r) => (
                  <tr key={r.id}>
                    <td>{r.position}</td>
                    <td>{r.values.booking_date ? formatDate(r.values.booking_date) : "–"}</td>
                    <td>
                      {r.values.purpose}
                      {(r.values.counterparty_name || r.values.counterparty_iban) && (
                        <div className="small muted">
                          {[r.values.counterparty_name, r.values.counterparty_iban]
                            .filter(Boolean)
                            .join(" · ")}
                        </div>
                      )}
                      {r.values.bank_reference && (
                        <div className="small muted">Bankreferenz {r.values.bank_reference}</div>
                      )}
                    </td>
                    <td className="num">{r.values.amount !== null ? formatEuro(r.values.amount) : "–"}</td>
                    <td>
                      <span className={importActionBadge(r.action)}>{r.action_label}</span>
                      {r.messages.map((m) => (
                        <div key={m} className="small">
                          {m}
                        </div>
                      ))}
                      {r.action === "possible_duplicate" && editable && (
                        <label className="check small">
                          <input
                            type="checkbox"
                            checked={r.include}
                            disabled={include.isPending}
                            onChange={(e) =>
                              void include
                                .mutateAsync({ rowId: r.id, value: e.target.checked })
                                .catch(() => null)
                            }
                          />{" "}
                          trotzdem übernehmen
                        </label>
                      )}
                      {r.action === "possible_duplicate" && !editable && r.include && (
                        <div className="small">übernommen auf Entscheidung</div>
                      )}
                    </td>
                  </tr>
                ))}
                {rows.data?.items.length === 0 && (
                  <tr>
                    <td colSpan={5} className="muted">
                      Keine Umsätze für diese Auswahl.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
        {rows.data && rows.data.total > PAGE_SIZE && (
          <div className="row">
            <button
              className="btn small"
              type="button"
              disabled={page <= 1}
              onClick={() => setPage(page - 1)}
            >
              Zurück
            </button>
            <span className="small muted">
              Seite {page} von {Math.ceil(rows.data.total / PAGE_SIZE)}
            </span>
            <button
              className="btn small"
              type="button"
              disabled={page * PAGE_SIZE >= rows.data.total}
              onClick={() => setPage(page + 1)}
            >
              Weiter
            </button>
          </div>
        )}
      </section>
    </>
  );
}

/** Spaltenzuordnung für CSV-Dateien (Vorschlag anhand der Spaltennamen; wird je Konto gemerkt). */
function CsvMappingForm({
  imp,
  editable,
  onSaved,
}: {
  imp: StatementImportDetail;
  editable: boolean;
  onSaved: () => void;
}) {
  const initial = imp.csv_mapping as CsvMapping;
  const [draft, setDraft] = useState<CsvMapping>(initial);
  const [pending, setPending] = useState(initial.pending_values.join(", "));
  const save = useAction(
    () =>
      api.put<StatementImportDetail>(`/finance/statement-imports/${imp.id}/mapping`, {
        version: imp.version,
        mapping: {
          ...draft,
          pending_values: pending
            .split(",")
            .map((v) => v.trim())
            .filter(Boolean),
        },
      }),
    [["statement-imports"]],
  );
  const columnOptions = [
    { value: "", label: "– nicht verwendet –" },
    ...imp.headers.filter(Boolean).map((h) => ({ value: h, label: h })),
  ];
  const setColumn = (field: string, value: string) => {
    const columns = { ...draft.columns };
    if (value) columns[field] = value;
    else delete columns[field];
    setDraft({ ...draft, columns });
  };
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (await save.mutateAsync(undefined).catch(() => null)) onSaved();
  }
  return (
    <form className="card" onSubmit={submit} aria-labelledby="csv-mapping-title">
      <h2 id="csv-mapping-title">Spaltenzuordnung (CSV)</h2>
      <p className="small muted">
        Vorschlag anhand der Spaltennamen bzw. der zuletzt für dieses Konto verwendeten Zuordnung. Bitte
        prüfen: Pflicht sind Buchungstag und Betrag (oder Soll und Haben). Die Zuordnung wird mit der
        Übernahme für dieses Konto gemerkt.
      </p>
      <ErrorAlert error={save.error} />
      <div className="grid-3">
        <Field
          label="Kopfzeile (Zeilennummer)"
          type="number"
          min={1}
          value={draft.header_row ?? 1}
          disabled={!editable}
          onChange={(e) => setDraft({ ...draft, header_row: Number(e.target.value) || 1 })}
        />
        <SelectField
          label="Trennzeichen"
          value={draft.delimiter ?? ";"}
          disabled={!editable}
          onChange={(v) => setDraft({ ...draft, delimiter: v })}
          options={[
            { value: ";", label: "Semikolon (;)" },
            { value: ",", label: "Komma (,)" },
            { value: "\t", label: "Tabulator" },
          ]}
        />
        <SelectField
          label="Datumsformat"
          value={draft.date_format}
          disabled={!editable}
          onChange={(v) => setDraft({ ...draft, date_format: v })}
          options={imp.date_formats.map((f) => ({ value: f, label: DATE_FORMAT_LABELS[f] ?? f }))}
        />
        <SelectField
          label="Dezimalzeichen"
          value={draft.decimal}
          disabled={!editable}
          onChange={(v) => setDraft({ ...draft, decimal: v })}
          options={[
            { value: ",", label: "Komma (1.234,56)" },
            { value: ".", label: "Punkt (1,234.56)" },
          ]}
        />
        <Field
          label="Kennzeichen für Vormerkungen"
          hint="In der Statusspalte, durch Komma getrennt"
          value={pending}
          disabled={!editable}
          onChange={(e) => setPending(e.target.value)}
        />
      </div>
      <div className="grid-3">
        {Object.entries(imp.csv_fields).map(([field, label]) => (
          <SelectField
            key={field}
            label={label}
            value={draft.columns[field] ?? ""}
            disabled={!editable}
            onChange={(v) => setColumn(field, v)}
            options={columnOptions}
          />
        ))}
      </div>
      {editable && (
        <button className="btn primary" type="submit" disabled={save.isPending}>
          Zuordnung anwenden
        </button>
      )}
    </form>
  );
}
