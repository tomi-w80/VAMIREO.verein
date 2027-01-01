import { Link } from "react-router-dom";
import { APP_VERSION, projectStatus, releases } from "./docs";
import { Markdown } from "./Markdown";
import { HelpLink } from "../../components/help/HelpLink";

/** Entwicklungsstand für alle Mitarbeitenden: Version, Projektstatus und Änderungen je Version (CHANGELOG.md). */
export default function SoftwareInfoPage() {
  const list = releases();
  const status = projectStatus();
  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Software-Info</h1>
            <HelpLink />
          </div>
          <p className="muted">Entwicklungsstand von VAMIREO.verein und Änderungen je Version.</p>
        </div>
      </div>
      <section className="card" aria-labelledby="si-stand">
        <h2 id="si-stand">Aktueller Stand</h2>
        <dl className="facts">
          <dt>Version</dt>
          <dd>
            <strong>{APP_VERSION}</strong>
          </dd>
          {status && (
            <>
              <dt>Projektstatus</dt>
              <dd className="markdown-inline">
                <Markdown source={status} />
              </dd>
            </>
          )}
          <dt>Bedienung</dt>
          <dd>
            <Link to="/admin/handbuch">Handbuch öffnen</Link>
          </dd>
        </dl>
      </section>
      <section aria-labelledby="si-versionen">
        <h2 id="si-versionen">Versionen</h2>
        {list.map((r, i) => (
          <details key={r.version} className="card release" open={i === 0}>
            <summary>
              <span className="release-version">Version {r.version}</span>
              {r.date && <span className="muted"> – {r.date}</span>}
            </summary>
            <Markdown source={r.body} />
          </details>
        ))}
      </section>
    </>
  );
}
