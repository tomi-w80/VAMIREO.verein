import { useQuery } from "@tanstack/react-query";
import { Fragment, useEffect, useState } from "react";
import type { Classification } from "../../api/accounting";
import { api } from "../../api/client";
import { formatEuro } from "../../api/contributions";
import { downloadUrl } from "../../api/members";
import { fileUrl } from "../../api/receipts";
import {
  REPORT_STATUS_LABEL,
  isEmptySums,
  monthLabel,
  periodRange,
  reportParams,
  type AccountOverview,
  type AuditStatus,
  type DrillRow,
  type Evaluation,
  type FiscalYear,
  type MissingRow,
  type PeriodMode,
  type ReportAccount,
  type ReportNode,
  type Sums,
  type YearOverview,
} from "../../api/reports";
import { useAuth } from "../../auth/AuthContext";
import { formatDate } from "../../components/format";
import { Alert, ErrorAlert, Field, Loading, SelectField } from "../../components/ui";

const BASE = "/accounting/reports";

type Tab = "auswertung" | "jahr" | "umsatz" | "kasse" | "belege" | "pruefung";
const TABS: [Tab, string][] = [
  ["auswertung", "Auswertung"],
  ["jahr", "Jahresübersicht"],
  ["umsatz", "Umsatzübersicht"],
  ["kasse", "Kassenbericht"],
  ["belege", "Fehlende Belege"],
  ["pruefung", "Kassenprüfung"],
];

function todayIso(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function yearStartIso(): string {
  return `${new Date().getFullYear()}-01-01`;
}

function useAccounts() {
  return useQuery({
    queryKey: ["report-accounts"],
    queryFn: () => api.get<ReportAccount[]>(`${BASE}/accounts`),
  });
}

function useFiscalYears() {
  return useQuery({
    queryKey: ["fiscal-years"],
    queryFn: () => api.get<FiscalYear[]>(`${BASE}/fiscal-years`),
  });
}

function ExportButtons({
  path,
  params,
  formats = ["pdf", "csv"],
  disabled,
}: {
  path: string;
  params: URLSearchParams | null;
  formats?: ("pdf" | "csv")[];
  disabled?: boolean;
}) {
  const { can } = useAuth();
  if (!can("accounting.export")) {
    return <p className="small muted">Zum Herunterladen fehlt das Recht „Auswertungen herunterladen“.</p>;
  }
  return (
    <div className="row">
      {formats.map((f) => (
        <button
          key={f}
          type="button"
          className="btn"
          disabled={disabled || !params}
          onClick={() => {
            if (!params) return;
            const p = new URLSearchParams(params);
            if (formats.length > 1 || f === "csv") p.set("format", f);
            downloadUrl(`${BASE}/${path}/export`, p);
          }}
        >
          {f === "pdf" ? "PDF herunterladen" : "CSV herunterladen"}
        </button>
      ))}
    </div>
  );
}

function Money({ v }: { v: string | null | undefined }) {
  return <>{formatEuro(v)}</>;
}

function SumCells({ s }: { s: Sums }) {
  return (
    <>
      <td className="num">{s.count}</td>
      <td className="num">
        <Money v={s.income} />
      </td>
      <td className="num">
        <Money v={s.expense} />
      </td>
      <td className="num">
        <Money v={s.balance} />
      </td>
    </>
  );
}

/**
 * Finanzen → Auswertungen (0.5.3, V-A-01, V-A-02, V-D-02, V-K-05): frei filterbare Auswertung bis zur
 * Teilposition, Jahresübersicht, interne Umsatzübersicht je Konto, Kassenbericht, fehlende Belege und Export für
 * die Kassenprüfung. Grundlage sind die Teilpositionen; Umbuchungen und Stornos sind neutral.
 */
export function ReportsPage() {
  const [tab, setTab] = useState<Tab>("auswertung");
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Auswertungen</h1>
          <p className="muted">
            Alle Summen beruhen auf den Teilpositionen der Buchungen; nicht zugeordnete Beträge stehen
            getrennt, Umbuchungen und Stornos zählen nicht mit. Maßgeblich ist der Buchungstag des Umsatzes.
          </p>
        </div>
      </div>
      <nav className="tabs" aria-label="Auswertungen">
        {TABS.map(([k, label]) => (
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
      {tab === "auswertung" && <EvaluationTab />}
      {tab === "jahr" && <YearTab />}
      {tab === "umsatz" && <OverviewTab />}
      {tab === "kasse" && <CashTab />}
      {tab === "belege" && <MissingTab />}
      {tab === "pruefung" && <AuditTab />}
    </>
  );
}

// ------------------------------------------------------------------------------------------- Auswertung

function EvaluationTab() {
  const accounts = useAccounts();
  const cls = useQuery({
    queryKey: ["classification"],
    queryFn: () => api.get<Classification>("/accounting/classification"),
  });
  const [from, setFrom] = useState(yearStartIso());
  const [to, setTo] = useState(todayIso());
  const [account, setAccount] = useState("");
  const [direction, setDirection] = useState("");
  const [category, setCategory] = useState("");
  const [type, setType] = useState("");
  const [purpose, setPurpose] = useState("");
  const [project, setProject] = useState("");
  const [sphere, setSphere] = useState("");
  const [status, setStatus] = useState("");
  const [receipt, setReceipt] = useState("");
  const valid = !!from && !!to && from <= to;
  const params = valid
    ? reportParams({
        date_from: from,
        date_to: to,
        account_id: account,
        direction,
        category_id: category,
        type_id: type,
        purpose_id: purpose,
        project_id: project,
        sphere,
        status,
        receipt,
      })
    : null;
  const ev = useQuery({
    queryKey: ["report-evaluation", params?.toString()],
    queryFn: () => api.get<Evaluation>(`${BASE}/evaluation?${params}`),
    enabled: valid,
  });
  const cats = cls.data?.categories ?? [];
  const types = cats.find((c) => c.id === category)?.types ?? [];
  const purposes = types.find((t) => t.id === type)?.purposes ?? [];
  return (
    <>
      <section className="card" aria-labelledby="ev-filter">
        <h2 id="ev-filter">Filter</h2>
        <div className="row">
          <Field label="Von" type="date" value={from} onChange={(e) => setFrom(e.target.value)} required />
          <Field label="Bis" type="date" value={to} onChange={(e) => setTo(e.target.value)} required />
          <SelectField
            label="Konto"
            value={account}
            onChange={setAccount}
            options={[
              { value: "", label: "alle" },
              ...(accounts.data ?? []).map((a) => ({ value: a.id, label: a.name })),
            ]}
          />
          <SelectField
            label="Einnahmen/Ausgaben"
            value={direction}
            onChange={setDirection}
            options={[
              { value: "", label: "beide" },
              { value: "income", label: "nur Einnahmen" },
              { value: "expense", label: "nur Ausgaben" },
            ]}
          />
          <SelectField
            label="Kategorie"
            value={category}
            onChange={(v) => {
              setCategory(v);
              setType("");
              setPurpose("");
            }}
            options={[
              { value: "", label: "alle" },
              ...cats.map((c) => ({ value: c.id, label: `${c.code} ${c.name}` })),
            ]}
          />
          <SelectField
            label="Kosten-/Erlösart"
            value={type}
            disabled={!category}
            onChange={(v) => {
              setType(v);
              setPurpose("");
            }}
            options={[
              { value: "", label: "alle" },
              ...types.map((t) => ({ value: t.id, label: `${t.code} ${t.name}` })),
            ]}
          />
          <SelectField
            label="Verwendung"
            value={purpose}
            disabled={!type}
            onChange={setPurpose}
            options={[
              { value: "", label: "alle" },
              ...purposes.map((p) => ({ value: p.id, label: `${p.code} ${p.name}` })),
            ]}
          />
          <SelectField
            label="Projekt"
            value={project}
            onChange={setProject}
            options={[
              { value: "", label: "alle" },
              ...(cls.data?.projects ?? []).map((p) => ({ value: p.id, label: `${p.code} ${p.name}` })),
            ]}
          />
          <SelectField
            label="Steuerlicher Bereich"
            value={sphere}
            onChange={setSphere}
            options={[
              { value: "", label: "alle" },
              ...Object.entries(cls.data?.spheres ?? {}).map(([k, v]) => ({ value: k, label: v })),
            ]}
          />
          <SelectField
            label="Buchungsstatus"
            value={status}
            onChange={setStatus}
            options={[
              { value: "", label: "alle" },
              { value: "open", label: "offen" },
              { value: "partial", label: "teilweise zugeordnet" },
              { value: "complete", label: "vollständig zugeordnet" },
              { value: "finalized", label: "festgeschrieben" },
            ]}
          />
          <SelectField
            label="Belegstatus"
            value={receipt}
            onChange={setReceipt}
            options={[
              { value: "", label: "alle" },
              { value: "present", label: "vorhanden" },
              { value: "missing", label: "fehlt" },
              { value: "not_needed", label: "nicht nötig" },
            ]}
          />
        </div>
        {!valid && <Alert kind="warn">Bitte einen gültigen Zeitraum wählen (Bis nicht vor Von).</Alert>}
        <ExportButtons path="evaluation" params={params} />
      </section>
      <ErrorAlert error={ev.error} />
      {ev.isLoading && <Loading />}
      {ev.data && params && <EvaluationTable ev={ev.data} params={params} />}
    </>
  );
}

function EvaluationTable({ ev, params }: { ev: Evaluation; params: URLSearchParams }) {
  const [openCats, setOpenCats] = useState<Set<string>>(new Set());
  const [drill, setDrill] = useState<{ key: string; label: string; extra: Record<string, string> } | null>(
    null,
  );
  function toggle(id: string) {
    setOpenCats((s) => {
      const n = new Set(s);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });
  }
  return (
    <section className="card" aria-labelledby="ev-result">
      <h2 id="ev-result">Ergebnis</h2>
      <p className="small muted">
        {ev.filter_lines.join(" · ")} · erstellt am {ev.created}
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Kategorie / Kosten-/Erlösart / Verwendung</th>
              <th className="num">Anzahl</th>
              <th className="num">Einnahmen</th>
              <th className="num">Ausgaben</th>
              <th className="num">Saldo</th>
              <th>Teilpositionen</th>
            </tr>
          </thead>
          <tbody>
            {ev.nodes.length === 0 && (
              <tr>
                <td colSpan={6} className="muted">
                  Keine zugeordneten Teilpositionen im Zeitraum.
                </td>
              </tr>
            )}
            {ev.nodes.map((c) => (
              <Fragment key={c.id}>
                <tr className="row-strong">
                  <td>
                    <button
                      type="button"
                      className="btn link"
                      aria-expanded={openCats.has(c.id)}
                      onClick={() => toggle(c.id)}
                    >
                      <span aria-hidden="true">{openCats.has(c.id) ? "▾" : "▸"}</span> {c.code} {c.name}
                    </button>
                  </td>
                  <SumCells s={c.sums} />
                  <td>
                    <DrillButton
                      node={c}
                      onOpen={() =>
                        setDrill({ key: c.id, label: `${c.code} ${c.name}`, extra: { category_id: c.id } })
                      }
                    />
                  </td>
                </tr>
                {openCats.has(c.id) &&
                  c.children.map((t) => (
                    <Fragment key={t.id}>
                      <tr>
                        <td className="indent-1">
                          {t.code} {t.name}
                        </td>
                        <SumCells s={t.sums} />
                        <td>
                          <DrillButton
                            node={t}
                            onOpen={() =>
                              setDrill({ key: t.id, label: `${t.code} ${t.name}`, extra: { type_id: t.id } })
                            }
                          />
                        </td>
                      </tr>
                      {t.children.map((p) => (
                        <tr key={p.id}>
                          <td className="indent-2 small">
                            {p.code} {p.name}
                          </td>
                          <SumCells s={p.sums} />
                          <td>
                            <DrillButton
                              node={p}
                              onOpen={() =>
                                setDrill({
                                  key: p.id,
                                  label: `${p.code} ${p.name}`,
                                  extra: { purpose_id: p.id },
                                })
                              }
                            />
                          </td>
                        </tr>
                      ))}
                    </Fragment>
                  ))}
              </Fragment>
            ))}
            <tr className="row-strong">
              <td>Summe zugeordnet</td>
              <SumCells s={ev.classified} />
              <td />
            </tr>
            {ev.unassigned && (
              <tr>
                <td>nicht zugeordnet</td>
                <SumCells s={ev.unassigned} />
                <td>
                  {!isEmptySums(ev.unassigned) && (
                    <button
                      type="button"
                      className="btn link"
                      onClick={() =>
                        setDrill({
                          key: "unassigned",
                          label: "nicht zugeordnet",
                          extra: { unassigned: "true" },
                        })
                      }
                    >
                      anzeigen
                    </button>
                  )}
                </td>
              </tr>
            )}
            {ev.unassigned && (
              <tr className="row-strong">
                <td>Gesamt</td>
                <SumCells s={ev.total} />
                <td />
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <ul className="small muted plain">
        <li>Umbuchungen und Stornos im Zeitraum (neutral, nicht enthalten): {ev.neutral_count}</li>
        <li>Offene Forderungen, heutiger Stand (nicht in den Summen): {formatEuro(ev.open_receivables)}</li>
        <li>Berichtsgrundlage: {ev.report_basis}</li>
        <li>Datumsfeld: {ev.date_basis}</li>
      </ul>
      {drill && (
        <DrillTable
          key={drill.key}
          label={drill.label}
          params={params}
          extra={drill.extra}
          onClose={() => setDrill(null)}
        />
      )}
    </section>
  );
}

function DrillButton({ node, onOpen }: { node: ReportNode; onOpen: () => void }) {
  return (
    <button
      type="button"
      className="btn link"
      onClick={onOpen}
      aria-label={`Teilpositionen zu ${node.code} ${node.name} anzeigen`}
    >
      anzeigen
    </button>
  );
}

function DrillTable({
  label,
  params,
  extra,
  onClose,
}: {
  label: string;
  params: URLSearchParams;
  extra: Record<string, string>;
  onClose: () => void;
}) {
  const p = new URLSearchParams(params);
  for (const [k, v] of Object.entries(extra)) p.set(k, v);
  const rows = useQuery({
    queryKey: ["report-drill", p.toString()],
    queryFn: () => api.get<{ rows: DrillRow[]; truncated: boolean }>(`${BASE}/evaluation/rows?${p}`),
  });
  const unassigned = extra.unassigned === "true";
  return (
    <div className="card nested" aria-labelledby="drill-head">
      <div className="page-head">
        <h3 id="drill-head">{unassigned ? "Nicht zugeordnete Beträge" : `Teilpositionen: ${label}`}</h3>
        <button type="button" className="btn" onClick={onClose}>
          Schließen
        </button>
      </div>
      <ErrorAlert error={rows.error} />
      {rows.isLoading && <Loading />}
      {rows.data?.truncated && (
        <Alert kind="warn">Es werden nur die ersten 500 Zeilen angezeigt. Bitte den Filter eingrenzen.</Alert>
      )}
      {rows.data && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Buchungstag</th>
                <th>Konto</th>
                <th>Text</th>
                {!unassigned && <th>Pos.</th>}
                {!unassigned && <th>Klassifikation</th>}
                <th className="num">Betrag</th>
                <th>Belegnr. / Status</th>
                <th>Belege</th>
              </tr>
            </thead>
            <tbody>
              {rows.data.rows.map((r) => (
                <tr key={`${r.transaction_id}-${r.split_id ?? "rest"}`}>
                  <td>{formatDate(r.booking_date)}</td>
                  <td>{r.account_name}</td>
                  <td>
                    {r.text}
                    {r.comment && <div className="small muted">{r.comment}</div>}
                  </td>
                  {!unassigned && <td>{r.position}</td>}
                  {!unassigned && (
                    <td className="small">
                      {r.type} / {r.purpose}
                      {r.project && <div className="muted">Projekt {r.project}</div>}
                    </td>
                  )}
                  <td className="num">{formatEuro(r.amount)}</td>
                  <td className="small">{r.receipt_number ?? REPORT_STATUS_LABEL[r.status] ?? r.status}</td>
                  <td className="small">
                    {r.documents.length === 0 && <span className="muted">–</span>}
                    {r.documents.map((d) => (
                      <div key={d.id}>
                        <a href={fileUrl(d.id)}>{d.label}</a>
                      </div>
                    ))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

// ------------------------------------------------------------------------------------------ Jahresübersicht

function FiscalYearSelect({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const years = useFiscalYears();
  const opts = (years.data ?? []).map((y) => ({
    value: String(y.year),
    label: `${y.year} (${formatDate(y.date_from)} – ${formatDate(y.date_to)})${y.closed ? ", abgeschlossen" : ""}`,
  }));
  const first = opts[0]?.value ?? "";
  useEffect(() => {
    if (!value && first) onChange(first);
  }, [value, first, onChange]);
  return <SelectField label="Geschäftsjahr" value={value} onChange={onChange} options={opts} />;
}

function YearTab() {
  const accounts = useAccounts();
  const [year, setYear] = useState("");
  const [account, setAccount] = useState("");
  const params = year ? reportParams({ year, account_id: account }) : null;
  const yo = useQuery({
    queryKey: ["report-year", params?.toString()],
    queryFn: () => api.get<YearOverview>(`${BASE}/year?${params}`),
    enabled: !!params,
  });
  const d = yo.data;
  return (
    <>
      <section className="card" aria-labelledby="year-filter">
        <h2 id="year-filter">Jahresübersicht nach Monat und Kategorie</h2>
        <div className="row">
          <FiscalYearSelect value={year} onChange={setYear} />
          <SelectField
            label="Konto"
            value={account}
            onChange={setAccount}
            options={[
              { value: "", label: "alle" },
              ...(accounts.data ?? []).map((a) => ({ value: a.id, label: a.name })),
            ]}
          />
        </div>
        <ExportButtons path="year" params={params} />
      </section>
      <ErrorAlert error={yo.error} />
      {yo.isLoading && <Loading />}
      {d && (
        <section className="card" aria-labelledby="year-result">
          <h2 id="year-result">
            Geschäftsjahr {d.year}: {formatDate(d.date_from)} – {formatDate(d.date_to)}
          </h2>
          <p className="small muted">
            Erstellt am {d.created}. Beträge in Euro, Ausgaben als positive Werte.
          </p>
          <div className="table-wrap">
            <table className="compact">
              <thead>
                <tr>
                  <th />
                  {d.months.map((m) => (
                    <th key={m} className="num">
                      {monthLabel(m)}
                    </th>
                  ))}
                  <th className="num">Summe</th>
                </tr>
              </thead>
              <tbody>
                <YearBlock title="Einnahmen" lines={d.income} totals={d.income_total} />
                <YearBlock title="Ausgaben" lines={d.expense} totals={d.expense_total} />
                <tr className="row-strong">
                  <td>Saldo</td>
                  {d.balance.map((v, i) => (
                    <td key={i} className="num">
                      {formatEuro(v).replace(" €", "")}
                    </td>
                  ))}
                  <td className="num">{formatEuro(sumStrings(d.balance)).replace(" €", "")}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      )}
    </>
  );
}

function sumStrings(values: string[]): string {
  // Summe über Cent-Beträge ohne Gleitkommarundung
  let cents = 0;
  for (const v of values) {
    const neg = v.startsWith("-");
    const [i = "0", f = ""] = (neg ? v.slice(1) : v).split(".");
    const c = Number(i) * 100 + Number((f + "00").slice(0, 2));
    cents += neg ? -c : c;
  }
  const neg = cents < 0;
  const abs = Math.abs(cents);
  return `${neg ? "-" : ""}${Math.floor(abs / 100)}.${String(abs % 100).padStart(2, "0")}`;
}

function YearBlock({
  title,
  lines,
  totals,
}: {
  title: string;
  lines: YearOverview["income"];
  totals: string[];
}) {
  return (
    <>
      <tr className="row-group">
        <td colSpan={14}>{title}</td>
      </tr>
      {lines.length === 0 && (
        <tr>
          <td colSpan={14} className="muted small">
            keine
          </td>
        </tr>
      )}
      {lines.map((l) => (
        <tr key={l.key}>
          <td>{l.label}</td>
          {l.months.map((v, i) => (
            <td key={i} className="num">
              {formatEuro(v).replace(" €", "")}
            </td>
          ))}
          <td className="num">{formatEuro(l.total).replace(" €", "")}</td>
        </tr>
      ))}
      <tr className="row-strong">
        <td>Summe {title}</td>
        {totals.map((v, i) => (
          <td key={i} className="num">
            {formatEuro(v).replace(" €", "")}
          </td>
        ))}
        <td className="num">{formatEuro(sumStrings(totals)).replace(" €", "")}</td>
      </tr>
    </>
  );
}

// ---------------------------------------------------------------------------------------- Umsatzübersicht

function PeriodPicker({
  mode,
  setMode,
  day,
  setDay,
  month,
  setMonth,
  from,
  setFrom,
  to,
  setTo,
}: {
  mode: PeriodMode;
  setMode: (m: PeriodMode) => void;
  day: string;
  setDay: (v: string) => void;
  month: string;
  setMonth: (v: string) => void;
  from: string;
  setFrom: (v: string) => void;
  to: string;
  setTo: (v: string) => void;
}) {
  return (
    <>
      <SelectField
        label="Zeitraum"
        value={mode}
        onChange={(v) => setMode(v as PeriodMode)}
        options={[
          { value: "day", label: "Tag" },
          { value: "month", label: "Kalendermonat" },
          { value: "range", label: "frei (von – bis)" },
        ]}
      />
      {mode === "day" && (
        <Field label="Tag" type="date" value={day} onChange={(e) => setDay(e.target.value)} />
      )}
      {mode === "month" && (
        <Field
          label="Monat"
          type="month"
          value={month}
          onChange={(e) => setMonth(e.target.value)}
          hint="JJJJ-MM"
        />
      )}
      {mode === "range" && (
        <>
          <Field label="Von" type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
          <Field label="Bis" type="date" value={to} onChange={(e) => setTo(e.target.value)} />
        </>
      )}
    </>
  );
}

function usePeriod() {
  const [mode, setMode] = useState<PeriodMode>("month");
  const [day, setDay] = useState(todayIso());
  const [month, setMonth] = useState(todayIso().slice(0, 7));
  const [from, setFrom] = useState(yearStartIso());
  const [to, setTo] = useState(todayIso());
  const range = periodRange(mode, day, month, from, to);
  return { mode, setMode, day, setDay, month, setMonth, from, setFrom, to, setTo, range };
}

function OverviewTab() {
  const accounts = useAccounts();
  const [account, setAccount] = useState("");
  const period = usePeriod();
  const acc = account || accounts.data?.[0]?.id || "";
  const params =
    acc && period.range
      ? reportParams({ account_id: acc, date_from: period.range[0], date_to: period.range[1] })
      : null;
  const ov = useQuery({
    queryKey: ["report-overview", params?.toString()],
    queryFn: () => api.get<AccountOverview>(`${BASE}/account-overview?${params}`),
    enabled: !!params,
  });
  return (
    <>
      <section className="card" aria-labelledby="ov-filter">
        <h2 id="ov-filter">Interne Umsatzübersicht</h2>
        <p className="muted small">
          Druckbare Übersicht aller Umsätze eines Kontos mit Anfangs- und Endsaldo. Sie ist kein Bank-Original
          und ersetzt den Kontoauszug der Bank nicht.
        </p>
        <div className="row">
          <SelectField
            label="Konto"
            value={acc}
            onChange={setAccount}
            options={(accounts.data ?? []).map((a) => ({ value: a.id, label: a.name }))}
          />
          <PeriodPicker {...period} />
        </div>
        {!period.range && <Alert kind="warn">Bitte einen gültigen Zeitraum wählen.</Alert>}
        {accounts.data?.length === 0 && <Alert kind="info">Es ist noch kein Konto angelegt.</Alert>}
        <ExportButtons path="account-overview" params={params} />
      </section>
      <ErrorAlert error={ov.error} />
      {ov.isLoading && <Loading />}
      {ov.data && <OverviewResult ov={ov.data} cash={false} />}
    </>
  );
}

function OverviewResult({ ov, cash }: { ov: AccountOverview; cash: boolean }) {
  return (
    <section className="card" aria-labelledby="ov-result">
      {!cash && <Alert kind="warn">Interne Umsatzübersicht – kein Bank-Original</Alert>}
      <h2 id="ov-result">
        {ov.account_name}
        {ov.iban ? ` · IBAN ${ov.iban}` : ""}
      </h2>
      <p className="small muted">
        Zeitraum {formatDate(ov.date_from)} – {formatDate(ov.date_to)} (jeweils einschließlich) · erstellt am{" "}
        {ov.created}
      </p>
      {ov.warnings.map((w) => (
        <Alert key={w} kind="warn">
          {w}
        </Alert>
      ))}
      {ov.confirmed.map((c) => (
        <Alert key={c} kind="ok">
          {c}
        </Alert>
      ))}
      {ov.opening !== null && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Buchungstag</th>
                {!cash && <th>Wertstellung</th>}
                <th>Text</th>
                <th>{cash ? "Belegnummer" : "Referenz"}</th>
                <th className="num">Betrag</th>
                <th className="num">{cash ? "Bestand" : "Saldo"}</th>
              </tr>
            </thead>
            <tbody>
              <tr className="row-strong">
                <td colSpan={cash ? 4 : 5}>Anfangssaldo {formatDate(ov.effective_from)}</td>
                <td className="num">{formatEuro(ov.opening)}</td>
              </tr>
              {ov.rows.map((r) => (
                <tr key={r.transaction_id}>
                  <td>{formatDate(r.booking_date)}</td>
                  {!cash && <td>{formatDate(r.value_date)}</td>}
                  <td>
                    {r.text}
                    {r.neutral && <span className="badge">neutral</span>}
                  </td>
                  <td className="small">
                    {cash ? (r.receipt_number ?? "–") : (r.reference ?? r.receipt_number ?? "")}
                  </td>
                  <td className="num">{formatEuro(r.amount)}</td>
                  <td className="num">{formatEuro(r.balance)}</td>
                </tr>
              ))}
              <tr>
                <td colSpan={cash ? 4 : 5}>
                  Einnahmen {formatEuro(ov.income)} · Ausgaben {formatEuro(ov.expense)}
                </td>
                <td />
              </tr>
              <tr className="row-strong">
                <td colSpan={cash ? 4 : 5}>Endsaldo {formatDate(ov.date_to)}</td>
                <td className="num">{formatEuro(ov.closing)}</td>
              </tr>
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

// ------------------------------------------------------------------------------------------- Kassenbericht

function CashTab() {
  const accounts = useAccounts();
  const cash = (accounts.data ?? []).filter((a) => a.kind === "cash");
  const [account, setAccount] = useState("");
  const [from, setFrom] = useState(yearStartIso());
  const [to, setTo] = useState(todayIso());
  const acc = account || cash[0]?.id || "";
  const valid = !!acc && !!from && !!to && from <= to;
  const params = valid ? reportParams({ account_id: acc, date_from: from, date_to: to }) : null;
  const rep = useQuery({
    queryKey: ["report-cash", params?.toString()],
    queryFn: () => api.get<AccountOverview>(`${BASE}/cash-report?${params}`),
    enabled: valid,
  });
  return (
    <>
      <section className="card" aria-labelledby="cash-filter">
        <h2 id="cash-filter">Kassenbericht</h2>
        <p className="muted small">
          Anfangs- und Endbestand der Barkasse, alle Kassenbuchungen mit Belegnummer und Unterschriftszeilen
          für Kassenwart/in und Kassenprüfer/in (PDF).
        </p>
        {accounts.data && cash.length === 0 && <Alert kind="info">Es ist keine Barkasse angelegt.</Alert>}
        <div className="row">
          <SelectField
            label="Kasse"
            value={acc}
            onChange={setAccount}
            options={cash.map((a) => ({ value: a.id, label: a.name }))}
          />
          <Field label="Von" type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
          <Field label="Bis" type="date" value={to} onChange={(e) => setTo(e.target.value)} />
        </div>
        <ExportButtons path="cash-report" params={params} formats={["pdf"]} />
      </section>
      <ErrorAlert error={rep.error} />
      {rep.isLoading && <Loading />}
      {rep.data && <OverviewResult ov={rep.data} cash />}
    </>
  );
}

// ----------------------------------------------------------------------------------------- fehlende Belege

function MissingTab() {
  const accounts = useAccounts();
  const [from, setFrom] = useState(yearStartIso());
  const [to, setTo] = useState(todayIso());
  const [account, setAccount] = useState("");
  const valid = !!from && !!to && from <= to;
  const params = valid ? reportParams({ date_from: from, date_to: to, account_id: account }) : null;
  const rows = useQuery({
    queryKey: ["report-missing", params?.toString()],
    queryFn: () => api.get<MissingRow[]>(`${BASE}/missing-receipts?${params}`),
    enabled: valid,
  });
  return (
    <>
      <section className="card" aria-labelledby="missing-filter">
        <h2 id="missing-filter">Fehlende Belege</h2>
        <p className="muted small">
          Umsätze ohne Beleg, bei denen auch nicht „Beleg nicht nötig“ vermerkt ist. Belege hängen Sie unter
          Finanzen → Buchungen oder Finanzen → Belege an.
        </p>
        <div className="row">
          <Field label="Von" type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
          <Field label="Bis" type="date" value={to} onChange={(e) => setTo(e.target.value)} />
          <SelectField
            label="Konto"
            value={account}
            onChange={setAccount}
            options={[
              { value: "", label: "alle" },
              ...(accounts.data ?? []).map((a) => ({ value: a.id, label: a.name })),
            ]}
          />
        </div>
        <ExportButtons path="missing-receipts" params={params} />
      </section>
      <ErrorAlert error={rows.error} />
      {rows.isLoading && <Loading />}
      {rows.data && (
        <section className="card" aria-labelledby="missing-result">
          <h2 id="missing-result">{rows.data.length} Umsätze ohne Beleg</h2>
          {rows.data.length > 0 && (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Buchungstag</th>
                    <th>Konto</th>
                    <th>Text</th>
                    <th className="num">Betrag</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.data.map((r) => (
                    <tr key={r.transaction_id}>
                      <td>{formatDate(r.booking_date)}</td>
                      <td>{r.account_name}</td>
                      <td>{r.text}</td>
                      <td className="num">{formatEuro(r.amount)}</td>
                      <td>{REPORT_STATUS_LABEL[r.status] ?? r.status}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </>
  );
}

// ------------------------------------------------------------------------------------------- Kassenprüfung

function AuditTab() {
  const [year, setYear] = useState("");
  const status = useQuery({
    queryKey: ["report-audit", year],
    queryFn: () => api.get<AuditStatus>(`${BASE}/audit-export?year=${year}`),
    enabled: !!year,
  });
  const params = year ? reportParams({ year }) : null;
  return (
    <section className="card" aria-labelledby="audit-head">
      <h2 id="audit-head">Export für die Kassenprüfung</h2>
      <p className="muted small">
        Alle Umsätze des Geschäftsjahres mit Teilpositionen, Klassifikation, Belegnummern, Belegen und den
        unveränderlichen Buchungsreferenzen; dazu Bestände je Konto und Summen je Kategorie. Der Export setzt
        den Abschluss des Geschäftsjahres voraus (Finanzen → Periodenabschluss).
      </p>
      <div className="row">
        <FiscalYearSelect value={year} onChange={setYear} />
      </div>
      <ErrorAlert error={status.error} />
      {status.data &&
        (status.data.closed ? (
          <Alert kind="ok">
            Das Geschäftsjahr {status.data.year} ist abgeschlossen (zuletzt am {status.data.closed_at}).
          </Alert>
        ) : (
          <Alert kind="warn">
            Das Geschäftsjahr {status.data.year} ist noch nicht vollständig abgeschlossen. Bitte zuerst unter
            Finanzen → Periodenabschluss abschließen.
          </Alert>
        ))}
      <ExportButtons path="audit-export" params={params} disabled={!status.data?.closed} />
    </section>
  );
}
