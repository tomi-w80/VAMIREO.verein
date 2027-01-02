import { useEffect, useState } from "react";
import { formatDate } from "../components/format";
import { paragraphs, publicGet, type Imprint, type PortalInfo } from "../api/portal";
import { ApplicationPage, ConfirmPage, QuestionPage } from "./ApplicationPages";
import { ChangePage } from "./ChangePage";
import { TrainingBanner, trainingTitle } from "../components/shell/TrainingBanner";

const PAGES = ["start", "impressum", "antrag", "bestaetigen", "rueckfrage", "aenderung"] as const;
type Page = (typeof PAGES)[number];

function currentPage(): Page {
  const p = new URLSearchParams(window.location.search).get("seite");
  return (PAGES as readonly string[]).includes(p ?? "") ? (p as Page) : "start";
}

/**
 * Öffentliches Mitgliederportal: Begrüßung, Rechtstexte, Impressum (0.6.0), Aufnahmeantrag mit Bestätigung per
 * E-Mail und Antwort auf Rückfragen (0.6.1), Beitragsänderung für Mitglieder (0.6.2).
 */
export function PortalApp() {
  const [info, setInfo] = useState<PortalInfo | null>(null);
  const [error, setError] = useState<string | null>(null);
  const page = currentPage();
  useEffect(() => {
    publicGet<PortalInfo>("/info").then(setInfo, (e: Error) => setError(e.message));
  }, []);
  useEffect(() => {
    if (info) document.title = trainingTitle(`Mitgliederportal – ${info.name}`, info.training);
  }, [info]);
  const privacy = info?.documents.find((d) => d.kind === "datenschutz");
  return (
    <div className="portal">
      <TrainingBanner training={info?.training} />
      <header className="portal-head">
        {info?.logo_url && <img className="portal-logo" src={info.logo_url} alt="" />}
        <div>
          <p className="portal-name">{info?.name ?? "Mitgliederportal"}</p>
          <p className="portal-sub">Mitgliederportal</p>
        </div>
      </header>
      <main className="portal-main" id="inhalt">
        {error && (
          <div className="alert error" role="alert">
            {error}
          </div>
        )}
        {!info && !error && <p className="muted">Wird geladen …</p>}
        {info && !info.enabled && (
          <>
            <h1>Mitgliederportal</h1>
            <div className="alert info" role="status">
              {info.message}
            </div>
          </>
        )}
        {info?.enabled && page === "start" && <Start info={info} />}
        {info?.enabled && page === "impressum" && <ImprintPage />}
        {info?.enabled && page === "antrag" && <ApplicationPage />}
        {info?.enabled && page === "bestaetigen" && <ConfirmPage />}
        {info?.enabled && page === "rueckfrage" && <QuestionPage />}
        {info?.enabled && page === "aenderung" && <ChangePage />}
      </main>
      {info?.enabled && (
        <footer className="portal-foot">
          <nav aria-label="Rechtliches">
            <a href="?seite=start">Startseite</a>
            <a href="?seite=antrag">Aufnahmeantrag</a>
            <a href="?seite=aenderung">Beitrag ändern</a>
            <a href="?seite=impressum">Impressum</a>
            {privacy && (
              <a href={privacy.url} target="_blank" rel="noopener">
                Datenschutzhinweise (PDF)
              </a>
            )}
          </nav>
        </footer>
      )}
    </div>
  );
}

function Start({ info }: { info: PortalInfo }) {
  return (
    <>
      <h1>Willkommen</h1>
      {paragraphs(info.intro_text).map((p, i) => (
        <p key={i} className="pre-line">
          {p}
        </p>
      ))}
      <section aria-labelledby="apply-head">
        <h2 id="apply-head">Mitglied werden</h2>
        <p>Sie möchten Mitglied werden? Stellen Sie Ihren Aufnahmeantrag online.</p>
        <p>
          <a className="btn primary" href="?seite=antrag">
            Aufnahmeantrag stellen
          </a>
        </p>
      </section>
      <section aria-labelledby="change-head">
        <h2 id="change-head">Beitrag ändern</h2>
        <p>
          Sie sind bereits Mitglied und möchten einen anderen Beitrag oder einen anderen freiwilligen Betrag
          zahlen?
        </p>
        <p>
          <a className="btn" href="?seite=aenderung">
            Beitragsänderung beantragen
          </a>
        </p>
      </section>
      <section aria-labelledby="docs-head">
        <h2 id="docs-head">Satzung und Ordnungen</h2>
        <ul className="portal-docs">
          {info.documents.map((d) => (
            <li key={d.kind}>
              <a href={d.url} target="_blank" rel="noopener">
                {d.label} (PDF)
              </a>
              <span className="muted small">
                {" "}
                {d.version_label}, gültig ab {formatDate(d.valid_from)}
              </span>
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}

function ImprintPage() {
  const [data, setData] = useState<Imprint | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    publicGet<Imprint>("/imprint").then(setData, (e: Error) => setError(e.message));
  }, []);
  if (error)
    return (
      <div className="alert error" role="alert">
        {error}
      </div>
    );
  if (!data) return <p className="muted">Wird geladen …</p>;
  return (
    <>
      <h1>Impressum</h1>
      <address className="portal-address">
        <strong>{data.name}</strong>
        {data.street && <span>{data.street}</span>}
        {(data.postal_code || data.city) && (
          <span>{[data.postal_code, data.city].filter(Boolean).join(" ")}</span>
        )}
        {data.phone && <span>Telefon: {data.phone}</span>}
        {data.email && (
          <span>
            E-Mail: <a href={`mailto:${data.email}`}>{data.email}</a>
          </span>
        )}
        {data.website && <span>Internet: {data.website}</span>}
      </address>
      {data.representatives.length > 0 && (
        <>
          <h2>Vertreten durch</h2>
          <ul>
            {data.representatives.map((r) => (
              <li key={`${r.function}-${r.name}`}>
                {r.name} ({r.function})
              </li>
            ))}
          </ul>
        </>
      )}
      {(data.register_court || data.register_number) && (
        <>
          <h2>Vereinsregister</h2>
          <p>{[data.register_court, data.register_number].filter(Boolean).join(", ")}</p>
        </>
      )}
      {data.vat_id && (
        <>
          <h2>Umsatzsteuer-Identifikationsnummer</h2>
          <p>{data.vat_id}</p>
        </>
      )}
      {paragraphs(data.extra).map((p, i) => (
        <p key={i} className="pre-line">
          {p}
        </p>
      ))}
    </>
  );
}
