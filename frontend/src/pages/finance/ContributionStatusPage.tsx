import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../../api/client";
import { formatEuro } from "../../api/contributions";
import {
  statisticsParams,
  type Amounts,
  type ContributionStatus,
  type StatisticsType,
  type TargetRow,
} from "../../api/statistics";
import { DownloadButtons } from "../../components/DownloadButtons";
import { Alert, ErrorAlert, Field, Loading, SelectField } from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

const BASE = "/statistics";

function AmountCells({ a }: { a: Amounts }) {
  return (
    <>
      <td className="num">{a.count}</td>
      <td className="num">{formatEuro(a.base)}</td>
      <td className="num">{formatEuro(a.additional)}</td>
      <td className="num">{formatEuro(a.target)}</td>
      <td className="num">{formatEuro(a.paid)}</td>
      <td className="num">{formatEuro(a.waived)}</td>
      <td className="num">{formatEuro(a.written_off)}</td>
      <td className="num">{formatEuro(a.open)}</td>
    </>
  );
}

function AmountHeads() {
  return (
    <>
      <th className="num">Rechnungen</th>
      <th className="num">Grundbetrag</th>
      <th className="num">zzgl. Betrag</th>
      <th className="num">Soll</th>
      <th className="num">bezahlt</th>
      <th className="num">erlassen</th>
      <th className="num">ausgebucht</th>
      <th className="num">offen</th>
    </>
  );
}

function PreviousCells({ a }: { a: Amounts | null }) {
  return (
    <>
      <td className="num">{a ? formatEuro(a.target) : ""}</td>
      <td className="num">{a ? formatEuro(a.paid) : ""}</td>
      <td className="num">{a ? formatEuro(a.open) : ""}</td>
    </>
  );
}

function TypeRow({ r, compare }: { r: TargetRow; compare: boolean }) {
  return (
    <tr>
      <td>{r.label}</td>
      <AmountCells a={r.current} />
      {compare && <PreviousCells a={r.previous} />}
    </tr>
  );
}

/**
 * Finanzen → Beitrags-Soll/Ist (0.7.0, V-A-02): festgeschriebene Beitragsrechnungen nach Beginn ihres
 * Abrechnungszeitraums mit Soll, bezahlt, erlassen, ausgebucht und offen – je Beitrag und je Monat, optional mit
 * Vorjahr. Zahlungen nach heutigem Stand der offenen Posten.
 */
export function ContributionStatusPage() {
  const year = new Date().getFullYear();
  const [from, setFrom] = useState(`${year}-01-01`);
  const [to, setTo] = useState(`${year}-12-31`);
  const [type, setType] = useState("");
  const [compare, setCompare] = useState(false);
  const types = useQuery({
    queryKey: ["statistics-types"],
    queryFn: () => api.get<StatisticsType[]>(`${BASE}/contribution-types`),
  });
  const valid = !!from && !!to && from <= to;
  const params = valid
    ? statisticsParams({ date_from: from, date_to: to, compare, contribution_type_id: type })
    : null;
  const q = useQuery({
    queryKey: ["contribution-status", params?.toString()],
    queryFn: () => api.get<ContributionStatus>(`${BASE}/contributions?${params}`),
    enabled: valid,
  });
  const cs = q.data;
  const c = !!cs?.compare;
  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Beitrags-Soll/Ist</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Festgeschriebene Beitragsrechnungen, deren Abrechnungszeitraum im gewählten Zeitraum beginnt.
            Bezahlt, erlassen und ausgebucht nach heutigem Stand der offenen Posten; stornierte Rechnungen und
            Entwürfe zählen nicht zum Soll.
          </p>
        </div>
      </div>
      <section className="card" aria-labelledby="cs-filter">
        <h2 id="cs-filter">Filter</h2>
        <div className="row">
          <Field label="Von" type="date" value={from} onChange={(e) => setFrom(e.target.value)} required />
          <Field label="Bis" type="date" value={to} onChange={(e) => setTo(e.target.value)} required />
          <SelectField
            label="Beitrag"
            value={type}
            onChange={setType}
            options={[
              { value: "", label: "alle" },
              ...(types.data ?? []).map((t) => ({
                value: t.id,
                label: t.active ? t.name : `${t.name} (inaktiv)`,
              })),
            ]}
          />
        </div>
        <label className="check">
          <input type="checkbox" checked={compare} onChange={(e) => setCompare(e.target.checked)} />
          <span>Mit dem Vorjahr vergleichen</span>
        </label>
        {!valid && <Alert kind="warn">Bitte einen gültigen Zeitraum wählen.</Alert>}
        <DownloadButtons base={`${BASE}/contributions/export`} params={params} perm="accounting.export" />
      </section>
      <ErrorAlert error={q.error} />
      {valid && q.isLoading && <Loading />}
      {cs && (
        <>
          <section className="card" aria-labelledby="cs-types">
            <h2 id="cs-types">Nach Beitrag</h2>
            <p className="small muted">erstellt am {cs.created}</p>
            <div className="table-wrap" role="region" aria-label="Soll/Ist nach Beitrag" tabIndex={0}>
              <table>
                <thead>
                  <tr>
                    <th>Beitrag</th>
                    <AmountHeads />
                    {c && (
                      <>
                        <th className="num">Vorjahr Soll</th>
                        <th className="num">Vorjahr bezahlt</th>
                        <th className="num">Vorjahr offen</th>
                      </>
                    )}
                  </tr>
                </thead>
                <tbody>
                  {cs.by_type.length === 0 && (
                    <tr>
                      <td colSpan={c ? 12 : 9} className="muted">
                        Keine festgeschriebenen Beitragsrechnungen im Zeitraum.
                      </td>
                    </tr>
                  )}
                  {cs.by_type.map((r) => (
                    <TypeRow key={r.key} r={r} compare={c} />
                  ))}
                  <tr className="row-strong">
                    <td>Summe</td>
                    <AmountCells a={cs.total} />
                    {c && <PreviousCells a={cs.previous_total} />}
                  </tr>
                </tbody>
              </table>
            </div>
          </section>
          <section className="card" aria-labelledby="cs-months">
            <h2 id="cs-months">Nach Monat des Abrechnungsbeginns</h2>
            <div className="table-wrap" role="region" aria-label="Soll/Ist nach Monat" tabIndex={0}>
              <table>
                <thead>
                  <tr>
                    <th>Monat</th>
                    <AmountHeads />
                  </tr>
                </thead>
                <tbody>
                  {cs.by_month.map((r) => (
                    <tr key={r.key}>
                      <td>{r.label}</td>
                      <AmountCells a={r.current} />
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {cs.notes.map((n) => (
              <p key={n} className="small muted">
                {n}
              </p>
            ))}
          </section>
        </>
      )}
    </>
  );
}
