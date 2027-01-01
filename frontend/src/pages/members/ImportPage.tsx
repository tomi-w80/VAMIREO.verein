import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../../api/client";
import { useAction } from "../../api/hooks";
import {
  ACTION_BADGE,
  ACTION_LABELS,
  BATCH_STATUS,
  PROFILE_LIST,
  PROFILE_WISO,
  downloadUrl,
  type ArtTarget,
  type CategoryTarget,
  type ListImportOptions,
  type ImportBatch,
  type ImportBatchListItem,
  type ImportRow,
  type RowAction,
} from "../../api/members";
import { useAuth } from "../../auth/AuthContext";
import { useContributionTypes } from "../contributions/ContributionsPage";
import { formatBytes, formatDate, formatDateTime } from "../../components/format";
import { Alert, ErrorAlert, Field, Loading, SelectField, useConfirm } from "../../components/ui";
import { useMemberFunctions } from "./MemberDetails";
import { HelpLink } from "../../components/help/HelpLink";

const PROFILES = [
  { value: PROFILE_WISO, label: "WISO MeinVerein Desktop – Mitgliederstammdaten" },
  { value: PROFILE_LIST, label: "Mitgliederliste (CSV mit Kopfzeile)" },
];
const LIST_HEADER =
  "Mitgliedsnummer;Anrede;Name;Vorname;Straße;PLZ;Ort;Ortsteil;Telefon;E-Mail;Geb.Datum;Kategorie;" +
  "Beginn der Mitgliedschaft;Ende der Mitgliedschaft;IBAN;Spende";

const ENCODINGS = [
  { value: "cp1252", label: "Windows-1252 (WISO MeinVerein)" },
  { value: "utf-8", label: "UTF-8 (auch mit BOM)" },
  { value: "iso-8859-1", label: "ISO-8859-1" },
];
const DATE_PROFILES = [
  { value: "de", label: "TT.MM.JJJJ" },
  { value: "iso", label: "JJJJ-MM-TT" },
];
const MODES = [
  { value: "review", label: "zur Prüfung vormerken (nichts ändern)" },
  { value: "skip", label: "überspringen" },
  { value: "update", label: "mit Werten der Datei aktualisieren" },
];
const TARGETS = [
  { value: "", label: "– bitte zuordnen –" },
  { value: "member:person", label: "Mitglied, Person" },
  { value: "member:organization", label: "Mitglied, Organisation" },
  { value: "contact:person", label: "Kontakt ohne Mitgliedschaft, Person" },
  { value: "contact:organization", label: "Kontakt ohne Mitgliedschaft, Organisation" },
];
const COUNT_ORDER: RowAction[] = ["create", "update", "unchanged", "skip", "review", "error"];

const targetValue = (t?: ArtTarget) => (t ? `${t.is_member ? "member" : "contact"}:${t.kind}` : "");
const parseTarget = (v: string): ArtTarget | undefined => {
  const [m, kind] = v.split(":");
  return m && kind ? { is_member: m === "member", kind: kind as ArtTarget["kind"] } : undefined;
};

/** Übersicht: bisherige Importe und Hochladen einer neuen Datei. */
export function ImportListPage() {
  const navigate = useNavigate();
  const [file, setFile] = useState<File | null>(null);
  const [profile, setProfile] = useState(PROFILE_WISO);
  const [encoding, setEncoding] = useState("cp1252");
  const [dateProfile, setDateProfile] = useState("de");
  const batches = useQuery({
    queryKey: ["member-imports"],
    queryFn: () => api.get<ImportBatchListItem[]>("/member-imports"),
  });
  const upload = useAction(() => {
    const fd = new FormData();
    fd.append("file", file!);
    fd.append("encoding", encoding);
    fd.append("date_profile", dateProfile);
    fd.append("profile", profile);
    return api.post<ImportBatch>("/member-imports", fd);
  }, [["member-imports"]]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const batch = await upload.mutateAsync(undefined).catch(() => null);
    if (batch) navigate(`/mitglieder/import/${batch.id}`);
  }

  return (
    <>
      <div className="page-head">
        <div>
          <p className="small">
            <Link to="/mitglieder">Mitglieder und Kontakte</Link>
          </p>
          <div className="page-title">
            <h1>Import</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Mitglieder aus WISO MeinVerein oder aus einer Mitgliederliste (CSV) übernehmen. Nach dem Hochladen
            erstellt die Anwendung einen rein lesenden Probelauf; übernommen wird erst nach Ihrer Bestätigung.
          </p>
        </div>
      </div>
      <form className="card" onSubmit={submit}>
        <h2 className="h4">Datei hochladen</h2>
        <Alert kind="info">
          Vor einem produktiven Import bitte eine Datensicherung erstellen lassen (Administration, Skript
          „backup.sh“). Für Tests nur künstliche Dateien verwenden.
        </Alert>
        <ErrorAlert error={upload.error} />
        <SelectField
          label="Importformat"
          value={profile}
          onChange={(v) => {
            setProfile(v);
            setEncoding(v === PROFILE_LIST ? "utf-8" : "cp1252");
          }}
          options={PROFILES}
        />
        {profile === PROFILE_LIST && (
          <p className="muted small">
            Erwartet wird eine Kopfzeile mit Semikolon (Reihenfolge beliebig, nur „Name“ ist Pflicht):{" "}
            <span className="mono">{LIST_HEADER}</span>. Datum als TT.MM.JJJJ, Spende z. B. „12,50“. Die IBAN
            wird geprüft und nur verschlüsselt gespeichert.
          </p>
        )}
        <div className="grid-3">
          <div className="field">
            <label htmlFor="import-file">CSV-Datei</label>
            <input
              id="import-file"
              type="file"
              accept=".csv,text/csv"
              required
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
          </div>
          <SelectField
            label="Zeichenkodierung"
            value={encoding}
            onChange={setEncoding}
            options={ENCODINGS}
            hint={
              profile === PROFILE_LIST
                ? "Excel „CSV UTF-8“ wird automatisch erkannt; für „CSV (Trennzeichen-getrennt)“ Windows-1252 wählen."
                : "WISO MeinVerein exportiert in Windows-1252. Bei falscher Wahl bricht das Lesen mit Zeilenangabe ab."
            }
          />
          {profile === PROFILE_WISO && (
            <SelectField
              label="Datumsformat"
              value={dateProfile}
              onChange={setDateProfile}
              options={DATE_PROFILES}
            />
          )}
        </div>
        <button className="btn primary" type="submit" disabled={!file || upload.isPending}>
          {upload.isPending ? "Wird geprüft …" : "Hochladen und prüfen"}
        </button>
      </form>

      <div className="card">
        <h2 className="h4">Bisherige Importe</h2>
        <ErrorAlert error={batches.error} />
        {batches.isLoading ? (
          <Loading />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Datei</th>
                  <th>Format</th>
                  <th>Hochgeladen</th>
                  <th>Status</th>
                  <th>Ergebnis</th>
                </tr>
              </thead>
              <tbody>
                {batches.data?.map((b) => (
                  <tr key={b.id}>
                    <td>
                      <Link to={`/mitglieder/import/${b.id}`}>{b.file_name}</Link>
                    </td>
                    <td className="small">{b.profile_name}</td>
                    <td>
                      {formatDateTime(b.created_at)}
                      {b.created_by ? ` · ${b.created_by}` : ""}
                    </td>
                    <td>
                      <span className={`badge ${BATCH_STATUS[b.status].kind}`}>
                        {BATCH_STATUS[b.status].label}
                      </span>
                    </td>
                    <td className="small">
                      <Counts counts={b.counts} />
                    </td>
                  </tr>
                ))}
                {batches.data?.length === 0 && (
                  <tr>
                    <td colSpan={5} className="muted">
                      Noch keine Importe.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  );
}

function Counts({ counts }: { counts: ImportBatch["counts"] }) {
  return (
    <>
      {COUNT_ORDER.filter((a) => counts[a])
        .map((a) => `${counts[a]} ${ACTION_LABELS[a]}`)
        .join(" · ") || "–"}
    </>
  );
}

interface Settings {
  mode: string;
  confirmNumbers: boolean;
  mapping: Record<string, ArtTarget>;
  options: ListImportOptions;
}

const listOptions = (o: Partial<ListImportOptions>): ListImportOptions => ({
  category_mapping: o.category_mapping ?? {},
  contribution_type_id: o.contribution_type_id ?? null,
  next_invoice_date: o.next_invoice_date ?? null,
});

/** Assistent für einen Import: Einstellungen, Probelauf, Übernahme, Bericht. */
export function ImportBatchPage() {
  const { id } = useParams();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const { confirm, element: confirmDialog } = useConfirm();
  const [filter, setFilter] = useState<RowAction | "">("");
  const [page, setPage] = useState(1);
  const batch = useQuery({
    queryKey: ["member-import", id],
    queryFn: () => api.get<ImportBatch>(`/member-imports/${id}`),
  });
  const rowParams = new URLSearchParams({ page: String(page), page_size: "50" });
  if (filter) rowParams.set("action", filter);
  const rows = useQuery({
    queryKey: ["member-import-rows", id, batch.data?.analysis_hash, rowParams.toString()],
    queryFn: () => api.get<{ total: number; items: ImportRow[] }>(`/member-imports/${id}/rows?${rowParams}`),
    enabled: !!batch.data && batch.data.status !== "discarded",
    placeholderData: keepPreviousData,
  });

  // Ungespeicherte Einstellungen; null = Stand des letzten Probelaufs
  const [draft, setDraft] = useState<Settings | null>(null);

  const onBatch = (b: ImportBatch) => {
    qc.setQueryData(["member-import", id], b);
    qc.invalidateQueries({ queryKey: ["member-import-rows", id] });
  };
  const analyze = useAction(
    (s: Settings) =>
      api.post<ImportBatch>(`/member-imports/${id}/analyze`, {
        version: batch.data!.version,
        mode: s.mode,
        confirm_number_matches: s.confirmNumbers,
        art_mapping: s.mapping,
        options: s.options,
      }),
    [["member-imports"]],
  );
  const apply = useAction(
    () =>
      api.post<ImportBatch>(`/member-imports/${id}/apply`, {
        version: batch.data!.version,
        analysis_hash: batch.data!.analysis_hash,
      }),
    [["member-imports"], ["members"]],
  );
  const discard = useAction(
    () => api.post<ImportBatch>(`/member-imports/${id}/discard`, { version: batch.data!.version }),
    [["member-imports"]],
  );
  const deleteSource = useAction(
    () => api.post<ImportBatch>(`/member-imports/${id}/delete-source`, { version: batch.data!.version }),
    [["member-imports"]],
  );

  if (batch.isLoading) return <Loading />;
  if (batch.error || !batch.data) return <ErrorAlert error={batch.error} />;
  const b = batch.data;
  const open = b.status === "analyzed";
  const isList = b.profile === PROFILE_LIST;
  const saved: Settings = {
    mode: b.mode,
    confirmNumbers: b.confirm_number_matches,
    mapping: b.art_mapping,
    options: listOptions(b.options),
  };
  const settings = draft ?? saved;
  const { mode, confirmNumbers, mapping } = settings;
  const setOptions = (v: ListImportOptions) => setDraft({ ...settings, options: v });
  const setMode = (v: string) => setDraft({ ...settings, mode: v });
  const setConfirmNumbers = (v: boolean) => setDraft({ ...settings, confirmNumbers: v });
  const setMapping = (v: Record<string, ArtTarget>) => setDraft({ ...settings, mapping: v });
  const dirty = open && draft !== null && JSON.stringify(draft) !== JSON.stringify(saved);
  const changing = (b.counts.create ?? 0) + (b.counts.update ?? 0);

  async function runApply() {
    const ok = await confirm(
      `${b.counts.create ?? 0} Einträge werden neu angelegt und ${b.counts.update ?? 0} aktualisiert. ` +
        "Zeilen „zu prüfen“ und „fehlerhaft“ werden nicht übernommen. Fortfahren?",
    );
    if (!ok) return;
    const result = await apply.mutateAsync(undefined).catch(() => {
      void qc.invalidateQueries({ queryKey: ["member-import", id] });
      return null;
    });
    if (result) onBatch(result);
  }

  return (
    <>
      {confirmDialog}
      <div className="page-head">
        <div>
          <p className="small">
            <Link to="/mitglieder/import">Import</Link>
          </p>
          <div className="page-title">
            <h1>{b.file_name}</h1>
            <HelpLink />
          </div>
          <p className="muted small">
            {b.profile_name} · {formatBytes(b.file_size)} ·{" "}
            {ENCODINGS.find((e) => e.value === b.encoding)?.label}
            {b.had_bom ? " mit BOM" : ""} · Zeilenende {b.line_ending}
            {isList ? "" : ` · Datum ${DATE_PROFILES.find((d) => d.value === b.date_profile)?.label}`} ·
            SHA-256 <span className="mono">{b.file_sha256.slice(0, 16)}…</span>
          </p>
        </div>
        <span className={`badge ${BATCH_STATUS[b.status].kind}`}>{BATCH_STATUS[b.status].label}</span>
      </div>

      {b.status === "applied" && (
        <Alert kind="ok">
          Übernommen am {formatDateTime(b.applied_at)}
          {b.applied_by ? ` durch ${b.applied_by}` : ""}.
        </Alert>
      )}
      {b.file_issues.length > 0 && (
        <Alert kind="warn">
          <strong>Hinweise zur Datei:</strong>
          <ul>
            {b.file_issues.map((i, n) => (
              <li key={n}>
                {i.column ? `${i.column}: ` : ""}
                {i.message}
              </li>
            ))}
          </ul>
        </Alert>
      )}

      <div className="stat-grid">
        {COUNT_ORDER.map((a) => (
          <button
            key={a}
            type="button"
            className={`stat${a === "error" || a === "review" ? (b.counts[a] ? " warn" : "") : ""}`}
            aria-pressed={filter === a}
            onClick={() => {
              setFilter(filter === a ? "" : a);
              setPage(1);
            }}
          >
            <span className="stat-value">{b.counts[a] ?? 0}</span>
            <span className="stat-label">{ACTION_LABELS[a]}</span>
          </button>
        ))}
      </div>

      {open && (
        <div className="card">
          <h2 className="h4">Einstellungen für den Probelauf</h2>
          <ErrorAlert error={analyze.error} />
          {isList ? (
            <ListSettings categories={b.art_values} options={settings.options} onChange={setOptions} />
          ) : (
            <>
              <h3 className="h4">Zuordnung der ART-Werte</h3>
              <p className="muted small">
                Die Bedeutung von ART ist je Verein unterschiedlich. Jeder vorkommende Wert muss einmal
                zugeordnet werden; der Originalwert bleibt am Eintrag erhalten.
              </p>
              <div className="grid-2">
                {Object.entries(b.art_values).map(([art, n]) => (
                  <SelectField
                    key={art}
                    label={`ART „${art || "(leer)"}“ – ${n} ${n === 1 ? "Zeile" : "Zeilen"}`}
                    value={targetValue(mapping[art])}
                    options={TARGETS}
                    onChange={(v) => {
                      const next = { ...mapping };
                      const t = parseTarget(v);
                      if (t) next[art] = t;
                      else delete next[art];
                      setMapping(next);
                    }}
                  />
                ))}
              </div>
            </>
          )}
          <div className="grid-2">
            <SelectField
              label="Bereits vorhandene Einträge mit Abweichungen"
              value={mode}
              onChange={setMode}
              options={MODES}
              hint={
                isList
                  ? "Vorhanden heißt: bei einem früheren Import dieser Liste mit derselben Mitgliedsnummer angelegt, oder bestätigte gleiche Nummer."
                  : "Vorhanden heißt: gleiche Quelle und gleicher DBINDEX, oder bestätigte gleiche Nummer."
              }
            />
          </div>
          <label className="check">
            <input
              type="checkbox"
              checked={confirmNumbers}
              onChange={(e) => setConfirmNumbers(e.target.checked)}
            />
            <span>
              {isList
                ? "Zeilen über eine bereits vergebene Mitgliedsnummer einem vorhandenen Eintrag zuordnen (z. B. aus dem WISO-Import; nur nach Prüfung der betroffenen Zeilen)"
                : "Zeilen ohne DBINDEX-Treffer über eine bereits vergebene Nummer zuordnen (nur nach Prüfung der betroffenen Zeilen)"}
            </span>
          </label>
          <p className="muted small">
            Gleiche E-Mail-Adresse oder gleicher Name mit Geburtstag werden nur als Hinweis gezeigt und nie
            automatisch zusammengeführt.
          </p>
          <div className="row">
            <button
              className={`btn${dirty ? " primary" : ""}`}
              type="button"
              disabled={analyze.isPending}
              onClick={() =>
                analyze.mutateAsync(settings).then(
                  (r) => {
                    onBatch(r);
                    setDraft(null);
                  },
                  () => null,
                )
              }
            >
              Probelauf aktualisieren
            </button>
          </div>
        </div>
      )}

      {open && (
        <div className="card">
          <h2 className="h4">Übernahme</h2>
          <ErrorAlert error={apply.error ?? discard.error} />
          {dirty && (
            <Alert kind="warn">
              Die Einstellungen wurden geändert. Bitte zuerst den Probelauf aktualisieren.
            </Alert>
          )}
          {b.missing_permissions.length > 0 && (
            <Alert kind="warn">
              Für die Übernahme fehlt Ihnen das Recht {b.missing_permissions.join(", ")}. Bitten Sie eine
              berechtigte Person um die Übernahme oder passen Sie die Einstellungen an.
            </Alert>
          )}
          <p className="muted">
            Die Übernahme erfolgt in einem Schritt: entweder alle neuen und zu aktualisierenden Zeilen oder
            keine. Hat sich der Datenbestand seit dem Probelauf geändert, wird sie abgelehnt und der Probelauf
            aktualisiert.
          </p>
          <div className="row">
            <button
              className="btn primary"
              type="button"
              disabled={dirty || changing === 0 || apply.isPending || b.missing_permissions.length > 0}
              onClick={runApply}
            >
              {changing} Einträge übernehmen
            </button>
            <button
              className="btn"
              type="button"
              disabled={discard.isPending}
              onClick={async () => {
                if (
                  !(await confirm(
                    "Import verwerfen? Die hochgeladene Datei und der Probelauf werden gelöscht.",
                  ))
                )
                  return;
                const r = await discard.mutateAsync(undefined).catch(() => null);
                if (r) navigate("/mitglieder/import");
              }}
            >
              Verwerfen
            </button>
          </div>
        </div>
      )}

      {b.status !== "discarded" && (
        <div className="card">
          <div className="row" style={{ justifyContent: "space-between" }}>
            <h2 className="h4">Zeilen{filter ? ` – ${ACTION_LABELS[filter]}` : ""}</h2>
            <div className="row">
              <button
                className="btn"
                type="button"
                onClick={() => downloadUrl(`/member-imports/${id}/report.csv`)}
              >
                Ergebnisbericht (CSV)
              </button>
              <button
                className="btn"
                type="button"
                onClick={() =>
                  downloadUrl(
                    `/member-imports/${id}/report.csv`,
                    new URLSearchParams({ problems_only: "true" }),
                  )
                }
              >
                Fehlerbericht (CSV)
              </button>
            </div>
          </div>
          <ErrorAlert error={rows.error} />
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Zeile</th>
                  {!isList && <th>DBINDEX</th>}
                  <th>Nummer</th>
                  <th>Name</th>
                  <th>Ergebnis</th>
                  <th>Meldungen und Abweichungen</th>
                </tr>
              </thead>
              <tbody>
                {rows.data?.items.map((r) => (
                  <tr key={r.line}>
                    <td className="num">{r.line}</td>
                    {!isList && <td>{r.external_id ?? ""}</td>}
                    <td>{(isList ? r.values.Mitgliedsnummer : r.values.NUMMER) ?? ""}</td>
                    <td>
                      {r.contact_id && b.status === "applied" ? (
                        <Link to={`/mitglieder/${r.contact_id}`}>{rowName(r, isList)}</Link>
                      ) : (
                        rowName(r, isList)
                      )}
                    </td>
                    <td>
                      <span className={`badge ${ACTION_BADGE[r.action]}`}>{ACTION_LABELS[r.action]}</span>
                    </td>
                    <td className="small">
                      {r.messages.map((m, i) => (
                        <div key={i} className={m.severity === "error" ? "error" : undefined}>
                          {m.column ? `${m.column}: ` : ""}
                          {m.message}
                        </div>
                      ))}
                      {r.changes.length > 0 && (
                        <div className="muted">Abweichend: {r.changes.join(", ")}</div>
                      )}
                    </td>
                  </tr>
                ))}
                {rows.data?.items.length === 0 && (
                  <tr>
                    <td colSpan={isList ? 5 : 6} className="muted">
                      Keine Zeilen.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          {(rows.data?.total ?? 0) > 50 && (
            <nav className="row" aria-label="Seiten" style={{ marginTop: 12 }}>
              <button className="btn" type="button" disabled={page <= 1} onClick={() => setPage(page - 1)}>
                Zurück
              </button>
              <span>
                Seite {page} von {Math.ceil((rows.data?.total ?? 0) / 50)}
              </span>
              <button
                className="btn"
                type="button"
                disabled={page * 50 >= (rows.data?.total ?? 0)}
                onClick={() => setPage(page + 1)}
              >
                Weiter
              </button>
            </nav>
          )}
        </div>
      )}

      {b.status === "applied" && b.source_available && (
        <div className="card">
          <h2 className="h4">Originaldatei</h2>
          <p className="muted">
            Die hochgeladene Datei wird geschützt aufbewahrt und am {formatDate(b.source_expires_at)}{" "}
            automatisch gelöscht (90 Tage nach dem Hochladen). Nach der Abstimmung des Imports können Sie sie
            schon vorher löschen; der Ergebnisbericht bleibt erhalten.
          </p>
          <ErrorAlert error={deleteSource.error} />
          <button
            className="btn"
            type="button"
            onClick={async () => {
              if (!(await confirm("Originaldatei dieses Imports endgültig löschen?"))) return;
              const r = await deleteSource.mutateAsync(undefined).catch(() => null);
              if (r) onBatch(r);
            }}
          >
            Originaldatei löschen
          </button>
        </div>
      )}
    </>
  );
}

const rowName = (r: ImportRow, isList: boolean) =>
  (isList ? [r.values.Name, r.values.Vorname] : [r.values.NACHNAMEFIRMA, r.values.VORNAME])
    .filter(Boolean)
    .join(", ");

const categoryValue = (t?: CategoryTarget) =>
  !t ? "" : t.action === "function" ? `function:${t.function_id}` : t.action;
const parseCategory = (v: string): CategoryTarget | undefined =>
  v.startsWith("function:")
    ? { action: "function", function_id: v.slice("function:".length) }
    : v === "create" || v === "ignore"
      ? { action: v }
      : undefined;

/** Einstellungen für die Mitgliederliste: Kategorien → Funktionen, Tarif und erste Rechnung (0.3.7). */
function ListSettings({
  categories,
  options,
  onChange,
}: {
  categories: Record<string, number>;
  options: ListImportOptions;
  onChange: (o: ListImportOptions) => void;
}) {
  const { can } = useAuth();
  const functions = useMemberFunctions(false);
  const canPool = can("contributions.read");
  const types = useContributionTypes(canPool);
  const names = Object.keys(categories);
  return (
    <>
      <h3 className="h4">Kategorie → Funktion im Verein</h3>
      {names.length === 0 ? (
        <p className="muted small">Die Datei enthält keine Kategorien.</p>
      ) : (
        <>
          <p className="muted small">
            Jeder Wert der Spalte „Kategorie“ wird einer Funktion zugeordnet, neu als Funktion angelegt oder
            ignoriert. Mehrere Funktionen in einer Zelle trennen Sie durch Komma. Vorhandene Funktionen eines
            Mitglieds bleiben unberührt.
          </p>
          <div className="grid-2">
            {names.map((name) => (
              <SelectField
                key={name}
                label={`Kategorie „${name}“ – ${categories[name]} ${categories[name] === 1 ? "Zeile" : "Zeilen"}`}
                value={categoryValue(options.category_mapping[name])}
                onChange={(v) => {
                  const next = { ...options.category_mapping };
                  const t = parseCategory(v);
                  if (t) next[name] = t;
                  else delete next[name];
                  onChange({ ...options, category_mapping: next });
                }}
                options={[
                  { value: "", label: "– bitte zuordnen –" },
                  { value: "create", label: `Neue Funktion „${name}“ anlegen` },
                  ...(functions.data ?? []).map((f) => ({ value: `function:${f.id}`, label: f.name })),
                  { value: "ignore", label: "Nicht übernehmen" },
                ]}
              />
            ))}
          </div>
        </>
      )}
      <h3 className="h4">Beitrag und Spende</h3>
      <p className="muted small">
        Neue Mitglieder ohne Beitragszuordnung erhalten den gewählten Eintrag aus dem Pool; die Spalte
        „Spende“ wird zum zzgl. Betrag. Bestehende Zuordnungen werden nicht geändert, beendete
        Mitgliedschaften erhalten keine Zuordnung. Ohne Auswahl entsteht keine Zuordnung.
      </p>
      {!canPool ? (
        <Alert kind="info">Für die Wahl des Tarifs ist das Recht „Beiträge ansehen“ nötig.</Alert>
      ) : (
        <div className="grid-2">
          <SelectField
            label="Eintrag aus dem Pool (Tarif)"
            value={options.contribution_type_id ?? ""}
            onChange={(v) => onChange({ ...options, contribution_type_id: v || null })}
            options={[
              { value: "", label: "– keine Beitragszuordnung –" },
              ...(types.data ?? []).filter((t) => t.active).map((t) => ({ value: t.id, label: t.name })),
            ]}
          />
          <Field
            label="Datum der ersten Rechnung"
            type="date"
            hint="Leer: ab Beginn der Mitgliedschaft. Ein Stichtag in den Abrechnungseinstellungen gilt zusätzlich."
            value={options.next_invoice_date ?? ""}
            onChange={(e) => onChange({ ...options, next_invoice_date: e.target.value || null })}
          />
        </div>
      )}
    </>
  );
}
