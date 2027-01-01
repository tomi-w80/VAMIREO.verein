import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import type { Classification } from "../../api/accounting";
import {
  NO_CATEGORY,
  STATUS_LABELS,
  budgetYears,
  type CategorySum,
  type BudgetDirection,
  type BudgetRow,
  type PlanActual,
} from "../../api/budgets";
import { api } from "../../api/client";
import { formatEuro } from "../../api/contributions";
import { useAction } from "../../api/hooks";
import { useAuth } from "../../auth/AuthContext";
import { formatDate } from "../../components/format";
import { DownloadButtons } from "../../components/DownloadButtons";
import {
  Alert,
  Dialog,
  ErrorAlert,
  Field,
  fieldError,
  Loading,
  SelectField,
  useConfirm,
} from "../../components/ui";
import { moneyForApi } from "./ReceiptsPage";
import { HelpLink } from "../../components/help/HelpLink";

const BASE = "/accounting/budgets";
const INVALIDATE = [["budgets"], ["dashboard"]];

function StatusBadge({ r }: { r: BudgetRow }) {
  if (r.direction === "income") return <span className="small muted">–</span>;
  const kind = r.status === "over" ? "err" : r.status === "warn" ? "warn" : "ok";
  return <span className={`badge ${kind}`}>{STATUS_LABELS[r.status]}</span>;
}

/**
 * Finanzen → Budgets (0.7.6, V-A-03, BU-1 bis BU-5): Jahresbudgets je Kosten-/Erlösart, Verwendung oder Projekt,
 * Plan-Ist mit festgeschriebenem Anteil, Warnung ab der Schwelle und über Plan (nur Ausgaben, nie eine Sperre),
 * Förderbudget daneben, Vorjahr übernehmen und Download als PDF, CSV oder Excel.
 */
export function BudgetsPage() {
  const { can } = useAuth();
  const master = can("accounting.master_data");
  const [sp, setSp] = useSearchParams();
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<BudgetRow | null>(null);
  const { confirm, element: confirmElement } = useConfirm();
  const yearParam = Number(sp.get("year")) || null;
  const q = useQuery({
    queryKey: ["budgets", yearParam],
    queryFn: () => api.get<PlanActual>(`${BASE}${yearParam ? `?year=${yearParam}` : ""}`),
  });
  const pa = q.data;
  const year = pa?.year ?? yearParam;
  const copy = useAction(
    () =>
      api.post<PlanActual & { copied: number }>(`${BASE}/copy`, {
        source_year: (year ?? 0) - 1,
        target_year: year,
      }),
    INVALIDATE,
  );
  const remove = useAction(
    (r: BudgetRow) => api.del<PlanActual>(`${BASE}/${r.id}?version=${r.version}`),
    INVALIDATE,
  );
  const settings = useAction(
    (warn: number) =>
      api.put<PlanActual>(`${BASE}/settings?year=${year}`, {
        warn_percent: warn,
        version: pa?.settings_version,
      }),
    INVALIDATE,
  );
  const [warn, setWarn] = useState<string>("");
  const params = year ? new URLSearchParams({ year: String(year) }) : null;
  const income = pa?.rows.filter((r) => r.direction === "income") ?? [];
  const expense = pa?.rows.filter((r) => r.direction === "expense") ?? [];

  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Budgets</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Planbeträge je Geschäftsjahr für Kosten-/Erlösarten, Verwendungen oder Projekte, auch kombiniert.
            Das Ist sind die zugeordneten Teilpositionen nach Buchungstag (ohne Umbuchungen und Stornos).
            Gewarnt wird nur bei Ausgaben; gesperrt wird nie.
          </p>
        </div>
        {master && pa && (
          <div className="row">
            <button type="button" className="btn primary" onClick={() => setCreating(true)}>
              Budget anlegen
            </button>
          </div>
        )}
      </div>
      {confirmElement}
      <ErrorAlert error={q.error ?? copy.error ?? remove.error ?? settings.error} />
      {!pa ? (
        q.isLoading && <Loading />
      ) : (
        <>
          <section className="card">
            <div className="row">
              <SelectField
                label="Geschäftsjahr"
                value={String(pa.year)}
                onChange={(v) => setSp({ year: v })}
                options={budgetYears(pa.current_year).map((y) => ({ value: String(y), label: String(y) }))}
              />
              <p className="small muted">
                {formatDate(pa.date_from)} bis {formatDate(pa.date_to)}
                {pa.closed ? " – abgeschlossen" : ""}
              </p>
            </div>
            <DownloadButtons base={`${BASE}/export`} params={params} perm="accounting.export" />
            {master && (
              <div className="row">
                <button
                  type="button"
                  className="btn"
                  disabled={copy.isPending}
                  onClick={async () => {
                    if (
                      await confirm(
                        `Budgets aus ${pa.year - 1} nach ${pa.year} übernehmen? Übernommen werden nur Kombinationen, die es in ${pa.year} noch nicht gibt.`,
                      )
                    )
                      copy.mutate(undefined);
                  }}
                >
                  Vorjahr übernehmen
                </button>
                <form
                  className="row"
                  onSubmit={(e) => {
                    e.preventDefault();
                    settings.mutate(Number(warn || pa.warn_percent));
                  }}
                >
                  <Field
                    label="Warnschwelle in %"
                    type="number"
                    min={50}
                    max={100}
                    value={warn || String(pa.warn_percent)}
                    onChange={(e) => setWarn(e.target.value)}
                    hint="50 bis 100; gilt für alle Geschäftsjahre"
                  />
                  <button type="submit" className="btn" disabled={settings.isPending}>
                    Speichern
                  </button>
                </form>
              </div>
            )}
            {copy.data && (
              <Alert kind="ok">
                {copy.data.copied === 0
                  ? "Keine fehlenden Budgets im Vorjahr."
                  : `${copy.data.copied} Budgets aus dem Vorjahr übernommen.`}
              </Alert>
            )}
          </section>
          {pa.overlaps && (
            <Alert kind="warn">
              Einige Budgets überschneiden sich (z. B. eine Art und dieselbe Art in einem Projekt). Eine
              Teilposition zählt dann in mehreren Budgets; die Summen unten zählen sie mehrfach.
            </Alert>
          )}
          {pa.over_count + pa.warn_count > 0 && (
            <Alert kind={pa.over_count ? "error" : "warn"}>
              {pa.over_count > 0 && `${pa.over_count} Ausgabenbudgets überschritten. `}
              {pa.warn_count > 0 && `${pa.warn_count} ab ${pa.warn_percent} % ausgeschöpft.`}
            </Alert>
          )}
          {pa.rows.length === 0 ? (
            <Alert>Für {pa.year} sind noch keine Budgets geplant.</Alert>
          ) : (
            <>
              <BudgetTable
                title="Einnahmen"
                rows={income}
                sums={pa.categories.filter((c) => c.direction === "income")}
                master={master}
                onEdit={setEditing}
                onDelete={async (r) => {
                  if (await confirm(`Budget „${r.label}“ löschen?`)) remove.mutate(r);
                }}
              />
              <BudgetTable
                title="Ausgaben"
                rows={expense}
                sums={pa.categories.filter((c) => c.direction === "expense")}
                master={master}
                onEdit={setEditing}
                onDelete={async (r) => {
                  if (await confirm(`Budget „${r.label}“ löschen?`)) remove.mutate(r);
                }}
              />
              <div className="table-wrap">
                <table>
                  <caption>Summen über alle Budgets</caption>
                  <thead>
                    <tr>
                      <th scope="col"> </th>
                      <th scope="col" className="num">
                        Plan
                      </th>
                      <th scope="col" className="num">
                        Ist
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <th scope="row">Einnahmen</th>
                      <td className="num">{formatEuro(pa.totals.plan_income)}</td>
                      <td className="num">{formatEuro(pa.totals.actual_income)}</td>
                    </tr>
                    <tr>
                      <th scope="row">Ausgaben</th>
                      <td className="num">{formatEuro(pa.totals.plan_expense)}</td>
                      <td className="num">{formatEuro(pa.totals.actual_expense)}</td>
                    </tr>
                    <tr>
                      <th scope="row">Ergebnis</th>
                      <td className="num">{formatEuro(pa.totals.plan_result)}</td>
                      <td className="num">{formatEuro(pa.totals.actual_result)}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </>
          )}
          <p className="small muted">
            Ist im Geschäftsjahr insgesamt, auch ohne Budget: Einnahmen {formatEuro(pa.year_income)}, Ausgaben{" "}
            {formatEuro(pa.year_expense)}.
          </p>
          {creating && <BudgetDialog year={pa.year} onClose={() => setCreating(false)} />}
          {editing && <EditDialog row={editing} onClose={() => setEditing(null)} />}
        </>
      )}
    </>
  );
}

function BudgetTable({
  title,
  rows,
  sums,
  master,
  onEdit,
  onDelete,
}: {
  title: string;
  rows: BudgetRow[];
  sums: CategorySum[];
  master: boolean;
  onEdit: (r: BudgetRow) => void;
  onDelete: (r: BudgetRow) => void;
}) {
  if (rows.length === 0) return null;
  return (
    <div className="table-wrap">
      <table>
        <caption>{title}</caption>
        <thead>
          <tr>
            <th scope="col">Budget</th>
            <th scope="col" className="num">
              Plan
            </th>
            <th scope="col" className="num">
              Ist
            </th>
            <th scope="col" className="num">
              davon festgeschrieben
            </th>
            <th scope="col" className="num">
              Rest
            </th>
            <th scope="col" className="num">
              %
            </th>
            <th scope="col">Stand</th>
            {master && <th scope="col">Aktionen</th>}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => {
            const cat = r.category ?? NO_CATEGORY;
            const next = rows[i + 1];
            const last = !next || (next.category ?? NO_CATEGORY) !== cat;
            const sum = last ? sums.find((c) => c.category === cat && c.count > 1) : undefined;
            return [
              <tr key={r.id}>
                <td>
                  {r.label}
                  {r.category && <div className="small muted">{r.category}</div>}
                  {r.funding_budget !== null && (
                    <div className="small muted">
                      Förderbudget gesamt {formatEuro(r.funding_budget)}, davon ausgegeben{" "}
                      {formatEuro(r.funding_spent)}
                    </div>
                  )}
                  {r.note && <div className="small muted">{r.note}</div>}
                </td>
                <td className="num">{formatEuro(r.plan)}</td>
                <td className="num">{formatEuro(r.actual)}</td>
                <td className="num">{formatEuro(r.finalized)}</td>
                <td className="num">{formatEuro(r.rest)}</td>
                <td className="num">{r.percent === null ? "–" : `${r.percent} %`}</td>
                <td>
                  <StatusBadge r={r} />
                </td>
                {master && (
                  <td>
                    <div className="row">
                      <button type="button" className="btn small" onClick={() => onEdit(r)}>
                        Ändern
                      </button>
                      <button type="button" className="btn small" onClick={() => onDelete(r)}>
                        Löschen
                      </button>
                    </div>
                  </td>
                )}
              </tr>,
              sum && (
                <tr key={`${r.id}-sum`} className="sum">
                  <th scope="row">Summe {sum.category}</th>
                  <td className="num">{formatEuro(sum.plan)}</td>
                  <td className="num">{formatEuro(sum.actual)}</td>
                  <td className="num">{formatEuro(sum.finalized)}</td>
                  <td colSpan={master ? 4 : 3}></td>
                </tr>
              ),
            ];
          })}
        </tbody>
      </table>
    </div>
  );
}

function BudgetDialog({ year, onClose }: { year: number; onClose: () => void }) {
  const tree = useQuery({
    queryKey: ["classification"],
    queryFn: () => api.get<Classification>("/accounting/classification"),
  });
  const [direction, setDirection] = useState<BudgetDirection>("expense");
  const [typeId, setTypeId] = useState("");
  const [purposeId, setPurposeId] = useState("");
  const [projectId, setProjectId] = useState("");
  const [amount, setAmount] = useState("");
  const [note, setNote] = useState("");
  const save = useAction(
    () =>
      api.post<PlanActual>(BASE, {
        fiscal_year: year,
        direction,
        type_id: typeId || null,
        purpose_id: purposeId || null,
        project_id: projectId || null,
        amount: moneyForApi(amount),
        note: note.trim() || null,
      }),
    INVALIDATE,
  );
  const types = (tree.data?.categories ?? []).flatMap((c) =>
    c.types
      .filter((t) => t.active && (t.direction === direction || t.direction === "both"))
      .map((t) => ({ ...t, category: c })),
  );
  const type = types.find((t) => t.id === typeId);
  const err = (k: string) => fieldError(save.error, k);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate(undefined, { onSuccess: onClose });
  };
  return (
    <Dialog
      open
      title={`Budget anlegen (${year})`}
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Abbrechen
          </button>
          <button type="submit" form="budget-form" className="btn primary" disabled={save.isPending}>
            Anlegen
          </button>
        </>
      }
    >
      <form id="budget-form" onSubmit={submit}>
        <ErrorAlert error={save.error} />
        <SelectField
          label="Richtung"
          value={direction}
          onChange={(v) => {
            setDirection(v as BudgetDirection);
            setTypeId("");
            setPurposeId("");
          }}
          options={[
            { value: "expense", label: "Ausgaben" },
            { value: "income", label: "Einnahmen" },
          ]}
          error={err("direction")}
        />
        <SelectField
          label="Kosten-/Erlösart"
          value={typeId}
          onChange={(v) => {
            setTypeId(v);
            setPurposeId("");
          }}
          options={[
            { value: "", label: "– keine (nur Projekt) –" },
            ...types.map((t) => ({ value: t.id, label: `${t.category.code} › ${t.code} ${t.name}` })),
          ]}
          error={err("type_id")}
        />
        {type && (
          <SelectField
            label="Verwendung"
            value={purposeId}
            onChange={setPurposeId}
            options={[
              { value: "", label: "– alle Verwendungen der Art –" },
              ...type.purposes
                .filter((p) => p.active)
                .map((p) => ({ value: p.id, label: `${p.code} ${p.name}` })),
            ]}
            error={err("purpose_id")}
          />
        )}
        <SelectField
          label="Projekt"
          value={projectId}
          onChange={setProjectId}
          options={[
            { value: "", label: "– ohne Projekt –" },
            ...(tree.data?.projects ?? [])
              .filter((p) => p.active)
              .map((p) => ({
                value: p.id,
                label: `${p.code} ${p.name}${p.is_funding ? " (Förderprojekt)" : ""}`,
              })),
          ]}
          error={err("project_id")}
          hint="Art, Projekt oder beides; mit beidem zählt nur die Art im Projekt."
        />
        <Field
          label="Planbetrag (€)"
          inputMode="decimal"
          required
          value={amount}
          onChange={(e) => setAmount(e.target.value)}
          error={err("amount")}
        />
        <Field label="Notiz" maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />
      </form>
    </Dialog>
  );
}

function EditDialog({ row, onClose }: { row: BudgetRow; onClose: () => void }) {
  const [amount, setAmount] = useState(row.plan.replace(".", ","));
  const [note, setNote] = useState(row.note ?? "");
  const save = useAction(
    () =>
      api.put<PlanActual>(`${BASE}/${row.id}`, {
        amount: moneyForApi(amount),
        note: note.trim() || null,
        version: row.version,
      }),
    INVALIDATE,
  );
  return (
    <Dialog
      open
      title={`Budget ändern: ${row.label}`}
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Abbrechen
          </button>
          <button type="submit" form="budget-edit" className="btn primary" disabled={save.isPending}>
            Speichern
          </button>
        </>
      }
    >
      <form
        id="budget-edit"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate(undefined, { onSuccess: onClose });
        }}
      >
        <ErrorAlert error={save.error} />
        <Field
          label="Planbetrag (€)"
          inputMode="decimal"
          required
          value={amount}
          onChange={(e) => setAmount(e.target.value)}
          error={fieldError(save.error, "amount")}
        />
        <Field label="Notiz" maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />
      </form>
    </Dialog>
  );
}
