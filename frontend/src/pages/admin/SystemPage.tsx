import { useQuery } from "@tanstack/react-query";
import { api } from "../../api/client";
import type { SystemInfo } from "../../api/types";
import { ErrorAlert, Loading } from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

const ENV: Record<string, string> = { production: "Produktion", development: "Entwicklung", test: "Test" };

export function SystemPage() {
  const info = useQuery({ queryKey: ["system"], queryFn: () => api.get<SystemInfo>("/admin/system") });
  if (info.isLoading) return <Loading />;
  if (!info.data) return <ErrorAlert error={info.error} />;
  const i = info.data;
  return (
    <>
      <div className="page-head">
        <div className="page-title">
          <h1>Systeminformationen</h1>
          <HelpLink />
        </div>
      </div>
      <section className="card">
        <dl className="facts">
          <dt>Produkt</dt>
          <dd>{i.product}</dd>
          <dt>Version</dt>
          <dd>{i.version}</dd>
          <dt>Umgebung</dt>
          <dd>{ENV[i.environment] ?? i.environment}</dd>
          <dt>PostgreSQL</dt>
          <dd>{i.database.server_version}</dd>
          <dt>Datenbankstand</dt>
          <dd className="mono">{i.database.migration}</dd>
          <dt>Warteschlange (Redis)</dt>
          <dd>
            {i.redis.reachable ? (
              <span className="badge ok">Erreichbar</span>
            ) : (
              <span className="badge err">Nicht erreichbar</span>
            )}
          </dd>
        </dl>
      </section>
    </>
  );
}
