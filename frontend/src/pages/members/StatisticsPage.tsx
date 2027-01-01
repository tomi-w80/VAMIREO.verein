import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../../api/client";
import {
  changeLabel,
  monthYear,
  statisticsParams,
  type CountRow,
  type MemberStatistics,
} from "../../api/statistics";
import { DownloadButtons } from "../../components/DownloadButtons";
import { formatDate } from "../../components/format";
import { Alert, ErrorAlert, Field, Loading } from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

function yearStart(): string {
  return `${new Date().getFullYear()}-01-01`;
}

function yearEnd(): string {
  return `${new Date().getFullYear()}-12-31`;
}

function CountTable({ title, rows, compare }: { title: string; rows: CountRow[]; compare: boolean }) {
  return (
    <section className="card">
      <h2>{title}</h2>
      <div className="table-wrap" role="region" aria-label={title} tabIndex={0}>
        <table>
          <thead>
            <tr>
              <th>Eintrag</th>
              <th className="num">Anzahl</th>
              {compare && <th className="num">Vorjahr</th>}
              {compare && <th className="num">Veränderung</th>}
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 && (
              <tr>
                <td colSpan={compare ? 4 : 2} className="muted">
                  Keine aktiven Mitglieder.
                </td>
              </tr>
            )}
            {rows.map((r) => (
              <tr key={r.key}>
                <td>{r.label}</td>
                <td className="num">{r.value}</td>
                {compare && <td className="num">{r.previous ?? ""}</td>}
                {compare && <td className="num">{changeLabel(r.value, r.previous)}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

/**
 * Mitglieder → Statistik (0.7.0, V-A-02): Bestand am Stichtag (Ende des Zeitraums), Eintritte und Austritte,
 * Aufteilung nach Personenart, Beitrag, Funktion und Altersgruppe, Verlauf je Monat, optional mit Vorjahr.
 */
export function StatisticsPage() {
  const [from, setFrom] = useState(yearStart());
  const [to, setTo] = useState(yearEnd());
  const [compare, setCompare] = useState(false);
  const valid = !!from && !!to && from <= to;
  const params = valid ? statisticsParams({ date_from: from, date_to: to, compare }) : null;
  const q = useQuery({
    queryKey: ["member-statistics", params?.toString()],
    queryFn: () => api.get<MemberStatistics>(`/statistics/members?${params}`),
    enabled: valid,
  });
  const st = q.data;
  const c = !!st?.compare;
  const overview: [string, number, number | null][] = st
    ? [
        [`Aktive Mitglieder am ${formatDate(st.date_to)}`, st.active, st.previous_active],
        ["Eintritte im Zeitraum", st.entries, st.previous_entries],
        ["Austritte im Zeitraum", st.exits, st.previous_exits],
      ]
    : [];
  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Mitgliederstatistik</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Stichtag ist das Ende des Zeitraums. Aktiv ist, wer am Stichtag eingetreten und noch nicht
            ausgetreten ist; archivierte Kontakte zählen nicht mit.
          </p>
        </div>
      </div>
      <section className="card" aria-labelledby="stat-filter">
        <h2 id="stat-filter">Zeitraum</h2>
        <div className="row">
          <Field label="Von" type="date" value={from} onChange={(e) => setFrom(e.target.value)} required />
          <Field
            label="Bis (Stichtag)"
            type="date"
            value={to}
            onChange={(e) => setTo(e.target.value)}
            required
          />
        </div>
        <label className="check">
          <input type="checkbox" checked={compare} onChange={(e) => setCompare(e.target.checked)} />
          <span>Mit dem Vorjahr vergleichen</span>
        </label>
        {!valid && <Alert kind="warn">Bitte einen gültigen Zeitraum wählen.</Alert>}
        <DownloadButtons
          base="/statistics/members/export"
          params={params}
          perm="members.export"
          permLabel="Mitglieder- und Kontaktlisten exportieren"
        />
      </section>
      <ErrorAlert error={q.error} />
      {valid && q.isLoading && <Loading />}
      {st && (
        <>
          <section className="card" aria-labelledby="stat-overview">
            <h2 id="stat-overview">Übersicht</h2>
            <p className="small muted">erstellt am {st.created}</p>
            <div className="table-wrap" role="region" aria-label="Übersicht" tabIndex={0}>
              <table>
                <thead>
                  <tr>
                    <th>Kennzahl</th>
                    <th className="num">Anzahl</th>
                    {c && <th className="num">Vorjahr</th>}
                    {c && <th className="num">Veränderung</th>}
                  </tr>
                </thead>
                <tbody>
                  {overview.map(([label, v, p]) => (
                    <tr key={label}>
                      <td>{label}</td>
                      <td className="num">{v}</td>
                      {c && <td className="num">{p ?? ""}</td>}
                      {c && <td className="num">{changeLabel(v, p)}</td>}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {(st.future > 0 || st.without_entry > 0) && (
              <p className="small muted">
                Nicht im Bestand: {st.future} mit Eintritt nach dem Stichtag, {st.without_entry} ohne
                Eintrittsdatum.
              </p>
            )}
          </section>
          <CountTable title="Nach Personenart" rows={st.by_kind} compare={c} />
          <CountTable title="Nach Beitrag" rows={st.by_contribution} compare={c} />
          <CountTable title="Nach Funktion" rows={st.by_function} compare={c} />
          <CountTable title="Nach Altersgruppe" rows={st.by_age} compare={c} />
          <section className="card" aria-labelledby="stat-months">
            <h2 id="stat-months">Verlauf je Monat</h2>
            <div className="table-wrap" role="region" aria-label="Verlauf je Monat" tabIndex={0}>
              <table>
                <thead>
                  <tr>
                    <th>Monat</th>
                    <th className="num">Bestand am Monatsende</th>
                    <th className="num">Eintritte</th>
                    <th className="num">Austritte</th>
                  </tr>
                </thead>
                <tbody>
                  {st.months.map((m) => (
                    <tr key={m.month}>
                      <td>{monthYear(m.month)}</td>
                      <td className="num">{m.active}</td>
                      <td className="num">{m.entries}</td>
                      <td className="num">{m.exits}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {st.notes.map((n) => (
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
