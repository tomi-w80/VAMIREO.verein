import { useQuery } from "@tanstack/react-query";
import { Link, Navigate, useLocation } from "react-router-dom";
import { api } from "../api/client";
import { DASHBOARD_PERMS, metricText, type Dashboard, type DashboardMetric } from "../api/dashboard";
import { useAuth } from "../auth/AuthContext";
import { formatDate } from "../components/format";
import { ADMIN_NAV } from "../components/shell/nav";
import { Alert, ErrorAlert, Loading } from "../components/ui";
import { HelpLink } from "../components/help/HelpLink";

function Metric({ m }: { m: DashboardMetric }) {
  const { value, extra } = metricText(m);
  const body = (
    <>
      <span className="stat-value">{value}</span>
      <span className="stat-label">{m.label}</span>
      {extra && <span className="stat-extra">{extra}</span>}
      {m.note && <small className="muted">{m.note}</small>}
    </>
  );
  const cls = `stat${m.attention ? " warn" : ""}`;
  return m.link ? (
    <Link className={cls} to={m.link}>
      {body}
    </Link>
  ) : (
    <div className={cls}>{body}</div>
  );
}

/** Übersicht (0.7.2, V-UI-03): Kennzahlen je Recht; jede Kennzahl führt zur gefilterten Liste. */
function DashboardTiles() {
  const q = useQuery({ queryKey: ["dashboard"], queryFn: () => api.get<Dashboard>("/dashboard") });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorAlert error={q.error} />;
  if (!q.data || q.data.tiles.length === 0) return null;
  return (
    <section aria-labelledby="dash-title">
      <h2 id="dash-title">Übersicht zum {formatDate(q.data.today)}</h2>
      <div className="dash-grid">
        {q.data.tiles.map((t) => (
          <section key={t.key} className="card" aria-labelledby={`dash-${t.key}`}>
            <h3 id={`dash-${t.key}`}>{t.title}</h3>
            <div className="stat-grid">
              {t.metrics.map((m) => (
                <Metric key={m.label} m={m} />
              ))}
            </div>
            {t.note && <p className="muted">{t.note}</p>}
          </section>
        ))}
      </div>
    </section>
  );
}

export function HomePage() {
  const { me, can } = useAuth();
  const { state } = useLocation() as { state: { chosen?: boolean } | null };
  if (!me) return null;
  const adminItems = ADMIN_NAV.filter((i) => !i.perm || can(i.perm));
  // TA-N03: Wer nur Verwaltungsrechte hat, landet nach der Anmeldung direkt im Systembereich. Wählt die Person
  // den Reiter „verein“ ausdrücklich, bleibt sie auf der Übersicht.
  if (!me.has_business_role && adminItems.length > 0 && !state?.chosen) {
    return <Navigate to={adminItems[0]!.to} replace />;
  }
  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Willkommen, {me.user.first_name}</h1>
            <HelpLink />
          </div>
          <p className="muted">Vereinsverwaltung</p>
        </div>
      </div>

      {can(DASHBOARD_PERMS) && <DashboardTiles />}

      {me.grants.length === 0 && (
        <Alert kind="info">
          Ihrem Konto sind noch keine Rollen zugewiesen. Die Zuweisung erfolgt durch die Benutzerverwaltung
          von VAMIREO.verein. Bis dahin stehen Ihnen keine fachlichen Funktionen zur Verfügung.
        </Alert>
      )}

      <div className="grid grid-2">
        <section className="card" aria-labelledby="rollen">
          <h2 id="rollen">Ihre Rollen</h2>
          {me.grants.length === 0 ? (
            <p className="muted">Keine Rollen zugewiesen.</p>
          ) : (
            <ul>
              {me.grants.map((g) => (
                <li key={g.role_key}>
                  <strong>{g.role_name}</strong>
                </li>
              ))}
            </ul>
          )}
        </section>

        {adminItems.length > 0 && (
          <section className="card" aria-labelledby="admin">
            <h2 id="admin">Administration</h2>
            <ul>
              {adminItems.map((i) => (
                <li key={i.to}>
                  <Link to={i.to}>{i.label}</Link>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </>
  );
}
