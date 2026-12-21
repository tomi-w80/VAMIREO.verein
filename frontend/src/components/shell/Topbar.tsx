import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../../api/client";
import { useAction } from "../../api/hooks";
import type { AppNotification } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { formatDateTime } from "../format";
import { Logo } from "../Logo";
import { Disclosure } from "./Disclosure";
import { useInstallPrompt } from "../../pwa";
import { Icon } from "./Icon";
import { useTheme } from "./theme";

export function Avatar({ size = 36 }: { size?: number }) {
  const { me } = useAuth();
  if (!me) return null;
  const url = me.workspace?.avatar_url;
  const dim = { width: size, height: size, fontSize: Math.round(size * 0.38) };
  if (url) return <img className="avatar" src={url} alt="" width={size} height={size} style={dim} />;
  const initials = `${me.user.first_name[0] ?? ""}${me.user.last_name[0] ?? ""}`.toUpperCase();
  return (
    <span className="avatar initials" aria-hidden="true" style={dim}>
      {initials || "?"}
    </span>
  );
}

function Notifications() {
  const notes = useQuery({
    queryKey: ["notifications"],
    queryFn: () => api.get<AppNotification[]>("/notifications"),
    refetchInterval: 60_000,
  });
  const readAll = useAction(() => api.post("/notifications/read", []), [["notifications"]]);
  const unread = notes.data?.filter((n) => !n.read_at).length ?? 0;
  return (
    <Disclosure
      buttonClass="icon-btn"
      buttonLabel={unread > 0 ? `Benachrichtigungen, ${unread} neu` : "Benachrichtigungen"}
      title="Benachrichtigungen"
      panelLabel="Benachrichtigungen"
      button={
        <>
          <Icon name="bell" size={22} />
          {unread > 0 && (
            <span className="count" aria-hidden="true">
              {unread > 9 ? "9+" : unread}
            </span>
          )}
        </>
      }
    >
      {(close) => (
        <>
          <div className="popover-head">
            <strong>Benachrichtigungen</strong>
            {unread > 0 && (
              <button className="link-btn" onClick={() => readAll.mutate(undefined)}>
                Alle als gelesen markieren
              </button>
            )}
          </div>
          {notes.data?.length ? (
            <ul className="plain popover-list">
              {notes.data.slice(0, 8).map((n) => (
                <li key={n.id} className={n.read_at ? "muted" : "unread"}>
                  {!n.read_at && <span className="sr-only">Neu: </span>}
                  {n.link ? (
                    <Link to={n.link} onClick={close}>
                      {n.text}
                    </Link>
                  ) : (
                    n.text
                  )}
                  <div className="small muted">{formatDateTime(n.created_at)}</div>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">Keine Benachrichtigungen.</p>
          )}
          <p className="popover-foot">
            <Link to="/benachrichtigungen" onClick={close}>
              Alle Benachrichtigungen
            </Link>
          </p>
        </>
      )}
    </Disclosure>
  );
}

function UserMenu() {
  const { me, logout } = useAuth();
  const navigate = useNavigate();
  const [theme, setTheme] = useTheme();
  const install = useInstallPrompt();
  if (!me) return null;
  return (
    <Disclosure
      buttonClass="user-btn"
      panelLabel="Benutzermenü"
      button={
        <>
          <Avatar />
          <span className="user-name">{me.user.display_name}</span>
          <span className="sr-only">: Benutzermenü</span>
        </>
      }
    >
      {(close) => (
        <>
          <div className="popover-head user">
            <Avatar size={44} />
            <div>
              <strong>{me.user.display_name}</strong>
              <div className="small muted">
                {me.user.username} · {me.user.account_type === "ldap" ? "AD-Konto" : "Lokales Konto"}
              </div>
            </div>
          </div>
          <ul className="plain popover-actions">
            <li>
              <button
                onClick={() => {
                  close();
                  navigate("/konto");
                }}
              >
                <Icon name="gear" size={18} /> Benutzereinstellungen
              </button>
            </li>
            <li>
              <button
                onClick={() => {
                  close();
                  navigate("/admin/software-info");
                }}
              >
                <Icon name="info" size={18} /> Info und Handbuch
              </button>
            </li>
            <li>
              <button onClick={() => setTheme(theme === "dark" ? "light" : "dark")}>
                <Icon name="theme" size={18} /> {theme === "dark" ? "Helles Design" : "Dunkles Design"}
              </button>
            </li>
            {install && (
              <li>
                <button
                  onClick={() => {
                    close();
                    void install();
                  }}
                >
                  <Icon name="install" size={18} /> Als App installieren
                </button>
              </li>
            )}
            <li>
              <button onClick={() => void logout()}>
                <Icon name="logout" size={18} /> Abmelden
              </button>
            </li>
          </ul>
        </>
      )}
    </Disclosure>
  );
}

export function Topbar({ navOpen, onToggleNav }: { navOpen: boolean; onToggleNav: () => void }) {
  const { me } = useAuth();
  return (
    <header className="topbar">
      <button
        className="icon-btn nav-toggle"
        aria-expanded={navOpen}
        aria-controls="seitennavigation"
        aria-label="Navigation"
        onClick={onToggleNav}
      >
        <Icon name="menu" size={22} />
      </button>
      <Link to="/" className="topbar-logo" aria-label="Zur Übersicht">
        <Logo />
      </Link>
      <div className="topbar-org">{me?.workspace?.organization_name}</div>
      <div className="topbar-actions">
        <Notifications />
        <Link
          to="/konto"
          className="icon-btn"
          aria-label="Benutzereinstellungen"
          title="Benutzereinstellungen"
        >
          <Icon name="gear" size={22} />
        </Link>
        <UserMenu />
      </div>
    </header>
  );
}
