import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { filterFromSearch } from "../../api/circulars";
import { api } from "../../api/client";
import {
  DEFAULT_SCREEN_COLUMNS,
  KIND_LABELS,
  LIST_COLUMNS,
  MISSING_LABELS,
  SCREEN_COLUMNS,
  STATUS_BADGE,
  downloadUrl,
  type MemberList,
  type MemberListItem,
  type MemberMeta,
  type MemberStatus,
  type ScreenColumn,
} from "../../api/members";
import { formatDate } from "../../components/format";
import { Dialog, ErrorAlert, Loading, SelectField } from "../../components/ui";
import { useAuth } from "../../auth/AuthContext";
import { ListDialog } from "./CircularsPage";
import { ListsDialog } from "./ListsDialog";
import { useMemberFunctions } from "./MemberDetails";
import { useHonorTypes, useMemberGroups } from "./Relations";
import { HelpLink } from "../../components/help/HelpLink";

const COLUMNS_KEY = "vamireo.verein.memberColumns";
const SORTABLE: Partial<Record<ScreenColumn, string>> = {
  number: "number",
  last_name: "name",
  postal_code: "postal_code",
  city: "city",
  birth_date: "birth_date",
  entry_date: "entry_date",
};
const MONTHS = [
  "Januar",
  "Februar",
  "März",
  "April",
  "Mai",
  "Juni",
  "Juli",
  "August",
  "September",
  "Oktober",
  "November",
  "Dezember",
];
const PAGE_SIZE = 50;

function loadColumns(): ScreenColumn[] {
  try {
    const saved = JSON.parse(localStorage.getItem(COLUMNS_KEY) ?? "null") as string[] | null;
    const valid = saved?.filter((c): c is ScreenColumn => (SCREEN_COLUMNS as readonly string[]).includes(c));
    return valid?.length ? valid : DEFAULT_SCREEN_COLUMNS;
  } catch {
    return DEFAULT_SCREEN_COLUMNS;
  }
}

/** Filter der Liste liegen in der Adresszeile: Ansichten lassen sich als Lesezeichen speichern. */
function filterParams(sp: URLSearchParams): URLSearchParams {
  const p = new URLSearchParams();
  for (const key of [
    "q",
    "scope",
    "status",
    "missing",
    "birthday_month",
    "entry_from",
    "entry_to",
    "exit_from",
    "exit_to",
    "active_on",
    "active_dates",
    "function_id",
    "group_id",
    "household",
    "minor_without_guardian",
    "honor_type_id",
  ])
    for (const v of sp.getAll(key)) if (v) p.append(key, v);
  return p;
}

export function MembersPage() {
  const [sp, setSp] = useSearchParams();
  const [columns, setColumns] = useState<ScreenColumn[]>(loadColumns);
  const [columnsOpen, setColumnsOpen] = useState(false);
  const [wisoOpen, setWisoOpen] = useState(false);
  const [listsOpen, setListsOpen] = useState(false);
  const [saveListOpen, setSaveListOpen] = useState(false);
  const { can } = useAuth();
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const sort = sp.get("sort") ?? "name";
  const desc = sp.get("desc") === "1";
  const page = Number(sp.get("page") ?? "1") || 1;
  const filters = filterParams(sp);
  const listParams = new URLSearchParams(filters);
  listParams.set("sort", sort);
  if (desc) listParams.set("desc", "true");
  listParams.set("page", String(page));
  listParams.set("page_size", String(PAGE_SIZE));

  const meta = useQuery({ queryKey: ["member-meta"], queryFn: () => api.get<MemberMeta>("/members/meta") });
  const functions = useMemberFunctions();
  const groups = useMemberGroups();
  const honorTypes = useHonorTypes();
  const list = useQuery({
    queryKey: ["members", listParams.toString()],
    queryFn: () => api.get<MemberList>(`/members?${listParams}`),
    placeholderData: keepPreviousData,
  });

  const update = (changes: Record<string, string | string[] | null>) => {
    const next = new URLSearchParams(sp);
    for (const [k, v] of Object.entries(changes)) {
      next.delete(k);
      if (Array.isArray(v)) v.forEach((x) => next.append(k, x));
      else if (v) next.set(k, v);
    }
    if (!("page" in changes)) next.delete("page");
    setSp(next, { replace: true });
    setSelected(new Set());
  };
  const toggleSort = (key: string) =>
    update({ sort: key, desc: sort === key && !desc ? "1" : null, page: String(page) });

  const statuses = sp.getAll("status");
  const missing = sp.getAll("missing");
  const scope = sp.get("scope") ?? "members";
  const total = list.data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const items = list.data?.items ?? [];
  const allOnPage = items.length > 0 && items.every((i) => selected.has(i.id));

  /** CSV oder PDF (NB-3) mit den eingestellten Spalten, Filter und Sortierung der Liste. */
  function exportList(format: "csv" | "pdf", onlySelected: boolean) {
    const p = onlySelected
      ? new URLSearchParams({ scope: "all", include_archived: "true" })
      : new URLSearchParams(filters);
    if (onlySelected) selected.forEach((id) => p.append("ids", id));
    p.set("sort", sort);
    if (format === "pdf" && desc) p.set("desc", "true");
    columns.forEach((c) => p.append("columns", c));
    downloadUrl(`/members/export.${format}`, p);
  }

  function exportWiso(opts: WisoOptions) {
    const p = opts.onlySelected
      ? new URLSearchParams({ scope: "all", include_archived: "true" })
      : new URLSearchParams(filters);
    if (opts.onlySelected) selected.forEach((id) => p.append("ids", id));
    p.set("mode", opts.mode);
    p.set("encoding", opts.encoding);
    p.set("date_profile", opts.dateProfile);
    downloadUrl("/members/export/wiso", p);
    setWisoOpen(false);
  }

  const statusOptions = useMemo(
    () => Object.entries(meta.data?.statuses ?? {}) as [MemberStatus, string][],
    [meta.data],
  );

  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Mitglieder und Kontakte</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Mitglieder sowie Kontakte ohne Mitgliedschaft (z. B. Spender, Lieferanten). Archivieren statt
            löschen.
          </p>
        </div>
        <div className="row">
          {meta.data?.can_import && (
            <Link className="btn" to="/mitglieder/import">
              Import
            </Link>
          )}
          {meta.data?.can_write && (
            <Link className="btn primary" to="/mitglieder/neu">
              Neu anlegen
            </Link>
          )}
        </div>
      </div>

      <div className="card">
        <div
          className="segmented"
          role="group"
          aria-label="Auswahl"
          style={{ maxWidth: 520, marginBottom: 12 }}
        >
          {(
            [
              ["members", "Mitglieder"],
              ["contacts", "Kontakte"],
              ["all", "Alle"],
            ] as const
          ).map(([v, label]) => (
            <button key={v} type="button" aria-pressed={scope === v} onClick={() => update({ scope: v })}>
              {label}
            </button>
          ))}
        </div>
        <div className="filter-bar">
          <div className="field">
            <label htmlFor="m-q">Suche</label>
            <input
              id="m-q"
              type="search"
              placeholder="Name, Nummer, E-Mail, Ort"
              defaultValue={sp.get("q") ?? ""}
              onChange={(e) => update({ q: e.target.value })}
            />
          </div>
          <div className="field">
            <label htmlFor="m-status">Status</label>
            <select
              id="m-status"
              value={statuses[0] ?? ""}
              onChange={(e) => update({ status: e.target.value ? [e.target.value] : null })}
            >
              <option value="">Alle außer archiviert</option>
              {statusOptions.map(([k, label]) => (
                <option key={k} value={k}>
                  {label}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="m-missing">Fehlende Angaben</label>
            <select
              id="m-missing"
              value={missing[0] ?? ""}
              onChange={(e) => update({ missing: e.target.value ? [e.target.value] : null })}
            >
              <option value="">–</option>
              {Object.entries(MISSING_LABELS).map(([k, label]) => (
                <option key={k} value={k}>
                  ohne {label}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="m-birthday">Geburtstag im Monat</label>
            <select
              id="m-birthday"
              value={sp.get("birthday_month") ?? ""}
              onChange={(e) => update({ birthday_month: e.target.value })}
            >
              <option value="">–</option>
              {MONTHS.map((m, i) => (
                <option key={m} value={i + 1}>
                  {m}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="m-entry-from">Eintritt ab</label>
            <input
              id="m-entry-from"
              type="date"
              value={sp.get("entry_from") ?? ""}
              onChange={(e) => update({ entry_from: e.target.value })}
            />
          </div>
          <div className="field">
            <label htmlFor="m-entry-to">Eintritt bis</label>
            <input
              id="m-entry-to"
              type="date"
              value={sp.get("entry_to") ?? ""}
              onChange={(e) => update({ entry_to: e.target.value })}
            />
          </div>
          <div className="field">
            <label htmlFor="m-exit-from">Austritt ab</label>
            <input
              id="m-exit-from"
              type="date"
              value={sp.get("exit_from") ?? ""}
              onChange={(e) => update({ exit_from: e.target.value })}
            />
          </div>
          <div className="field">
            <label htmlFor="m-exit-to">Austritt bis</label>
            <input
              id="m-exit-to"
              type="date"
              value={sp.get("exit_to") ?? ""}
              onChange={(e) => update({ exit_to: e.target.value })}
            />
          </div>
          <div className="field">
            <label htmlFor="m-function">Funktion (heute)</label>
            <select
              id="m-function"
              value={sp.get("function_id") ?? ""}
              onChange={(e) => update({ function_id: e.target.value })}
            >
              <option value="">–</option>
              {(functions.data ?? []).map((f) => (
                <option key={f.id} value={f.id}>
                  {f.active ? f.name : `${f.name} (deaktiviert)`}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="m-group">Gruppe (heute, mit Untergruppen)</label>
            <select
              id="m-group"
              value={sp.get("group_id") ?? ""}
              onChange={(e) => update({ group_id: e.target.value })}
            >
              <option value="">–</option>
              {[...(groups.data ?? [])]
                .sort((a, b) => a.path.localeCompare(b.path, "de"))
                .map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.active ? g.path : `${g.path} (deaktiviert)`}
                  </option>
                ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="m-household">Haushalt</label>
            <select
              id="m-household"
              value={sp.get("household") ?? ""}
              onChange={(e) => update({ household: e.target.value })}
            >
              <option value="">–</option>
              <option value="any">gehört einem Haushalt an</option>
              <option value="none">ohne Haushalt</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="m-honor">Ehrung erhalten</label>
            <select
              id="m-honor"
              value={sp.get("honor_type_id") ?? ""}
              onChange={(e) => update({ honor_type_id: e.target.value })}
            >
              <option value="">–</option>
              {(honorTypes.data ?? []).map((t) => (
                <option key={t.id} value={t.id}>
                  {t.active ? t.name : `${t.name} (deaktiviert)`}
                </option>
              ))}
            </select>
          </div>
          <label className="check" style={{ alignSelf: "end" }}>
            <input
              type="checkbox"
              checked={sp.get("minor_without_guardian") === "true"}
              onChange={(e) => update({ minor_without_guardian: e.target.checked ? "true" : null })}
            />
            <span>Minderjährig ohne gesetzliche Vertretung</span>
          </label>
          <div className="field">
            <label htmlFor="m-active-dates">Aktiv von/bis (WISO)</label>
            <select
              id="m-active-dates"
              value={sp.get("active_dates") ?? ""}
              onChange={(e) => update({ active_dates: e.target.value })}
            >
              <option value="">–</option>
              <option value="any">angegeben</option>
              <option value="none">nicht angegeben</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="m-active-on">Aktiv laut „Aktiv von/bis“ am</label>
            <input
              id="m-active-on"
              type="date"
              value={sp.get("active_on") ?? ""}
              onChange={(e) => update({ active_on: e.target.value })}
            />
          </div>
        </div>

        <div className="row" style={{ margin: "12px 0", justifyContent: "space-between" }}>
          <span className="muted" role="status">
            {total} {total === 1 ? "Eintrag" : "Einträge"}
            {selected.size > 0 && ` · ${selected.size} ausgewählt`}
          </span>
          <div className="row">
            <button className="btn" type="button" onClick={() => setColumnsOpen(true)}>
              Spalten
            </button>
            {meta.data?.can_export && (
              <>
                {selected.size > 0 && (
                  <>
                    <button className="btn" type="button" onClick={() => exportList("csv", true)}>
                      Auswahl als CSV
                    </button>
                    <button className="btn" type="button" onClick={() => exportList("pdf", true)}>
                      Auswahl als PDF
                    </button>
                  </>
                )}
                <button className="btn" type="button" onClick={() => exportList("csv", false)}>
                  Liste als CSV
                </button>
                <button className="btn" type="button" onClick={() => exportList("pdf", false)}>
                  Liste als PDF
                </button>
                <button className="btn" type="button" onClick={() => setWisoOpen(true)}>
                  WISO-Export
                </button>
                <button className="btn" type="button" onClick={() => setListsOpen(true)}>
                  Listen
                </button>
              </>
            )}
            {can("members.communicate") && (
              <>
                <Link className="btn" to={`/mitglieder/rundschreiben?neu=1&${filters.toString()}`}>
                  Rundschreiben
                </Link>
                <button className="btn" type="button" onClick={() => setSaveListOpen(true)}>
                  Als Verteiler speichern
                </button>
              </>
            )}
          </div>
        </div>

        <ErrorAlert error={list.error ?? meta.error} />
        {list.isLoading ? (
          <Loading />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th style={{ width: 36 }}>
                    <input
                      type="checkbox"
                      aria-label="Alle Einträge dieser Seite auswählen"
                      checked={allOnPage}
                      onChange={() => {
                        const next = new Set(selected);
                        items.forEach((i) => (allOnPage ? next.delete(i.id) : next.add(i.id)));
                        setSelected(next);
                      }}
                    />
                  </th>
                  {columns.map((c) => {
                    const key = SORTABLE[c];
                    const active = key && sort === key;
                    return (
                      <th key={c} aria-sort={active ? (desc ? "descending" : "ascending") : undefined}>
                        {key ? (
                          <button type="button" className="link-btn" onClick={() => toggleSort(key)}>
                            {LIST_COLUMNS[c]}
                            {active ? (desc ? " ▼" : " ▲") : ""}
                          </button>
                        ) : (
                          LIST_COLUMNS[c]
                        )}
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody>
                {items.map((m) => (
                  <tr key={m.id}>
                    <td>
                      <input
                        type="checkbox"
                        aria-label={`${m.last_name} auswählen`}
                        checked={selected.has(m.id)}
                        onChange={() => {
                          const next = new Set(selected);
                          if (next.has(m.id)) next.delete(m.id);
                          else next.add(m.id);
                          setSelected(next);
                        }}
                      />
                    </td>
                    {columns.map((c) => (
                      <td key={c}>
                        <Cell m={m} column={c} statusLabel={meta.data?.statuses[m.status] ?? m.status} />
                      </td>
                    ))}
                  </tr>
                ))}
                {items.length === 0 && (
                  <tr>
                    <td colSpan={columns.length + 1} className="muted">
                      Keine Einträge gefunden.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
        {pages > 1 && (
          <nav className="row" aria-label="Seiten" style={{ marginTop: 12 }}>
            <button
              className="btn"
              type="button"
              disabled={page <= 1}
              onClick={() => update({ page: String(page - 1) })}
            >
              Zurück
            </button>
            <span>
              Seite {page} von {pages}
            </span>
            <button
              className="btn"
              type="button"
              disabled={page >= pages}
              onClick={() => update({ page: String(page + 1) })}
            >
              Weiter
            </button>
          </nav>
        )}
      </div>
      <ColumnsDialog
        open={columnsOpen}
        columns={columns}
        onClose={() => setColumnsOpen(false)}
        onSave={(c) => {
          setColumns(c);
          localStorage.setItem(COLUMNS_KEY, JSON.stringify(c));
          setColumnsOpen(false);
        }}
      />
      {wisoOpen && (
        <WisoExportDialog
          selectedCount={selected.size}
          canRaw={meta.data?.can_import ?? false}
          onClose={() => setWisoOpen(false)}
          onExport={exportWiso}
        />
      )}
      {saveListOpen && (
        <ListDialog list={null} filter={filterFromSearch(filters)} onClose={() => setSaveListOpen(false)} />
      )}
      {listsOpen && (
        <ListsDialog
          total={total}
          selected={selected}
          filters={filters}
          onClose={() => setListsOpen(false)}
        />
      )}
    </>
  );
}

interface WisoOptions {
  mode: "safe" | "raw";
  encoding: string;
  dateProfile: string;
  onlySelected: boolean;
}

/** WISO-kompatibler Rückexport (V-I-06). Der Rohdatenexport verlangt zusätzlich das Importrecht. */
function WisoExportDialog({
  selectedCount,
  canRaw,
  onClose,
  onExport,
}: {
  selectedCount: number;
  canRaw: boolean;
  onClose: () => void;
  onExport: (o: WisoOptions) => void;
}) {
  const [o, setO] = useState<WisoOptions>({
    mode: "safe",
    encoding: "utf-8",
    dateProfile: "de",
    onlySelected: selectedCount > 0,
  });
  const modes = [
    { value: "safe", label: "Mit Formelschutz (zum Weiterbearbeiten in Tabellenprogrammen)" },
    ...(canRaw ? [{ value: "raw", label: "Rohdaten, verlustfrei (zum Einlesen in WISO)" }] : []),
  ];
  return (
    <Dialog
      open
      title="WISO-Export"
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button className="btn primary" type="button" onClick={() => onExport(o)}>
            Exportieren
          </button>
        </>
      }
    >
      <p className="muted">
        Datei im Spaltenaufbau des WISO-Mitgliederexports. Unveränderte Werte werden so ausgegeben, wie sie
        importiert wurden. {selectedCount > 0 ? "" : "Exportiert wird die gefilterte Liste."}
      </p>
      {selectedCount > 0 && (
        <SelectField
          label="Umfang"
          value={o.onlySelected ? "selected" : "list"}
          onChange={(v) => setO({ ...o, onlySelected: v === "selected" })}
          options={[
            { value: "selected", label: `Auswahl (${selectedCount})` },
            { value: "list", label: "Gefilterte Liste" },
          ]}
        />
      )}
      <SelectField
        label="Format"
        value={o.mode}
        onChange={(v) =>
          setO({ ...o, mode: v as WisoOptions["mode"], encoding: v === "raw" ? "cp1252" : "utf-8" })
        }
        options={modes}
        hint={
          o.mode === "raw"
            ? "Ohne Schutz vor Formeln: Datei nicht in einem Tabellenprogramm öffnen."
            : "Zellen, die mit =, +, - oder @ beginnen, erhalten ein vorangestelltes Hochkomma."
        }
      />
      <SelectField
        label="Zeichenkodierung"
        value={o.encoding}
        onChange={(v) => setO({ ...o, encoding: v })}
        hint={o.mode === "raw" ? "WISO MeinVerein liest Windows-1252." : undefined}
        options={[
          { value: "utf-8", label: "UTF-8" },
          { value: "cp1252", label: "Windows-1252 (WISO MeinVerein)" },
          { value: "iso-8859-1", label: "ISO-8859-1" },
        ]}
      />
      <SelectField
        label="Datumsformat"
        value={o.dateProfile}
        onChange={(v) => setO({ ...o, dateProfile: v })}
        options={[
          { value: "de", label: "TT.MM.JJJJ" },
          { value: "iso", label: "JJJJ-MM-TT" },
        ]}
      />
    </Dialog>
  );
}

function Cell({ m, column, statusLabel }: { m: MemberListItem; column: ScreenColumn; statusLabel: string }) {
  switch (column) {
    case "last_name":
      return <Link to={`/mitglieder/${m.id}`}>{m.last_name}</Link>;
    case "status":
      return <span className={`badge ${STATUS_BADGE[m.status]}`}>{statusLabel}</span>;
    case "kind":
      return <>{KIND_LABELS[m.kind]}</>;
    case "birth_date":
    case "entry_date":
    case "exit_date":
      return <>{m[column] ? formatDate(m[column]) : ""}</>;
    case "number":
      return m.number ? <Link to={`/mitglieder/${m.id}`}>{m.number}</Link> : null;
    default:
      return <>{m[column] ?? ""}</>;
  }
}

function ColumnsDialog({
  open,
  columns,
  onClose,
  onSave,
}: {
  open: boolean;
  columns: ScreenColumn[];
  onClose: () => void;
  onSave: (c: ScreenColumn[]) => void;
}) {
  const [draft, setDraft] = useState<ScreenColumn[]>(columns);
  return (
    <Dialog
      open={open}
      title="Spalten auswählen"
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={() => setDraft(DEFAULT_SCREEN_COLUMNS)}>
            Standard
          </button>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button
            className="btn primary"
            type="button"
            disabled={!draft.includes("last_name")}
            onClick={() => onSave(SCREEN_COLUMNS.filter((c) => draft.includes(c)))}
          >
            Übernehmen
          </button>
        </>
      }
    >
      <p className="muted">
        Die Auswahl gilt für die Liste und den CSV-Export und wird in diesem Browser gespeichert.
      </p>
      {SCREEN_COLUMNS.map((c) => (
        <label key={c} className="check">
          <input
            type="checkbox"
            checked={draft.includes(c)}
            disabled={c === "last_name"}
            onChange={(e) => setDraft(e.target.checked ? [...draft, c] : draft.filter((x) => x !== c))}
          />
          <span>{LIST_COLUMNS[c]}</span>
        </label>
      ))}
    </Dialog>
  );
}
