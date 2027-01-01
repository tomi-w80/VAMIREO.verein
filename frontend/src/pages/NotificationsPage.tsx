import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { useAction } from "../api/hooks";
import type { AppNotification } from "../api/types";
import { formatDateTime } from "../components/format";
import { ErrorAlert, Loading } from "../components/ui";
import { HelpLink } from "../components/help/HelpLink";

/** Alle eigenen Benachrichtigungen (TA-K03, TA-BN01). Gelesene werden nach der eingestellten Frist gelöscht. */
export function NotificationsPage() {
  const notes = useQuery({
    queryKey: ["notifications"],
    queryFn: () => api.get<AppNotification[]>("/notifications"),
  });
  const mark = useAction((ids: string[]) => api.post("/notifications/read", ids), [["notifications"]]);
  const unread = notes.data?.filter((n) => !n.read_at) ?? [];
  return (
    <>
      <div className="page-head">
        <div className="page-title">
          <h1>Benachrichtigungen</h1>
          <HelpLink />
        </div>
        {unread.length > 0 && (
          <button className="btn" onClick={() => void mark.mutateAsync([]).catch(() => null)}>
            Alle als gelesen markieren
          </button>
        )}
      </div>
      <ErrorAlert error={notes.error ?? mark.error} />
      <div className="card">
        {notes.isLoading ? (
          <Loading />
        ) : !notes.data?.length ? (
          <p className="muted">Keine Benachrichtigungen.</p>
        ) : (
          <ul className="plain popover-list">
            {notes.data.map((n) => (
              <li key={n.id} className={n.read_at ? "muted" : "unread"}>
                {!n.read_at && <span className="sr-only">Neu: </span>}
                {n.link ? (
                  <Link to={n.link} onClick={() => !n.read_at && mark.mutate([n.id])}>
                    {n.text}
                  </Link>
                ) : (
                  n.text
                )}
                <div className="small muted">{formatDateTime(n.created_at)}</div>
                {!n.read_at && !n.link && (
                  <button className="btn link small" onClick={() => mark.mutate([n.id])}>
                    Als gelesen markieren
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
    </>
  );
}
