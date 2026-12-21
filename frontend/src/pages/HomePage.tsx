import { Link, Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { ADMIN_NAV } from "../components/shell/nav";
import { Alert } from "../components/ui";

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
          <h1>Willkommen, {me.user.first_name}</h1>
          <p className="muted">Vereinsverwaltung</p>
        </div>
      </div>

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
