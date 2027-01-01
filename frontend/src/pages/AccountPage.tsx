import { useQuery } from "@tanstack/react-query";
import { useRef, useState, type FormEvent } from "react";
import { api } from "../api/client";
import { useAction } from "../api/hooks";
import { useAuth } from "../auth/AuthContext";
import { Avatar } from "../components/shell/Topbar";
import { useTheme } from "../components/shell/theme";
import { Alert, ErrorAlert, Field } from "../components/ui";
import { MfaSetup, PasswordForm } from "./LoginPage";
import { HelpLink } from "../components/help/HelpLink";

export function AccountPage() {
  const { me, refresh } = useAuth();
  const [setupOpen, setSetupOpen] = useState(false);
  const [code, setCode] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [done, setDone] = useState<string | null>(null);
  if (!me) return null;
  const u = me.user;

  async function disable(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await api.post("/auth/mfa/disable", { code });
      setDone("Die Zwei-Faktor-Anmeldung wurde deaktiviert.");
      setCode("");
      await refresh();
    } catch (err) {
      setError(err);
    }
  }

  return (
    <>
      <div className="page-head">
        <div className="page-title">
          <h1>Benutzereinstellungen</h1>
          <HelpLink />
        </div>
      </div>
      <section className="card">
        <h2>Profil</h2>
        <dl className="facts">
          <dt>Name</dt>
          <dd>{u.display_name}</dd>
          <dt>Benutzername</dt>
          <dd>{u.username}</dd>
          <dt>E-Mail</dt>
          <dd>{u.email ?? "–"}</dd>
          <dt>Kontotyp</dt>
          <dd>{u.account_type === "ldap" ? "AD-Konto (Active Directory)" : "Lokales Konto"}</dd>
        </dl>
        {u.account_type === "ldap" && (
          <p className="muted" style={{ marginTop: 12 }}>
            Name und E-Mail-Adresse werden aus dem Verzeichnisdienst übernommen.
          </p>
        )}
      </section>

      <div className="grid grid-2">
        <AvatarCard />
        <ThemeCard />
      </div>

      <NotificationMailCard />

      {u.account_type === "local" && (
        <section className="card">
          <h2>Passwort ändern</h2>
          <PasswordForm onDone={() => undefined} />
        </section>
      )}

      <section className="card">
        <h2>Zwei-Faktor-Anmeldung</h2>
        {done && <Alert kind="ok">{done}</Alert>}
        {u.mfa_enabled ? (
          <>
            <p>
              <span className="badge ok">Aktiv</span>
            </p>
            {u.mfa_mandatory ? (
              <p className="muted">
                Für Ihr Konto ist die Zwei-Faktor-Anmeldung vorgeschrieben; Sie können sie nicht selbst
                abschalten.
              </p>
            ) : (
              <>
                <ErrorAlert error={error} />
                <form onSubmit={disable}>
                  <Field
                    label="Code zum Deaktivieren"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    value={code}
                    onChange={(e) => setCode(e.target.value)}
                  />
                  <button className="btn danger" type="submit" disabled={code.length < 6}>
                    Deaktivieren
                  </button>
                </form>
              </>
            )}
          </>
        ) : setupOpen ? (
          <MfaSetup
            embedded
            onDone={() => {
              setSetupOpen(false);
              void refresh();
            }}
          />
        ) : (
          <>
            <p className="muted">
              Nicht eingerichtet. Wir empfehlen die Zwei-Faktor-Anmeldung für alle Konten.
            </p>
            <button className="btn primary" onClick={() => setSetupOpen(true)}>
              Einrichten
            </button>
          </>
        )}
      </section>
    </>
  );
}

function AvatarCard() {
  const { me, refresh } = useAuth();
  const input = useRef<HTMLInputElement>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const upload = useAction(async (file: File) => {
    const body = new FormData();
    body.append("file", file);
    return api.put("/auth/me/avatar", body);
  }, []);
  const remove = useAction(() => api.del("/auth/me/avatar"), []);
  const hasAvatar = Boolean(me?.workspace?.avatar_url);
  return (
    <section className="card" aria-labelledby="profilbild">
      <h2 id="profilbild">Profilbild</h2>
      <p className="muted">
        Freiwillig. Das Bild erscheint in Ihrer Kopfzeile. PNG, JPG oder WEBP, höchstens 1 MB.
      </p>
      {msg && <Alert kind="ok">{msg}</Alert>}
      <ErrorAlert error={upload.error ?? remove.error} />
      <div className="row avatar-row">
        <Avatar size={72} />
        <input
          ref={input}
          id="avatar-file"
          type="file"
          className="sr-only"
          accept="image/png,image/jpeg,image/webp"
          tabIndex={-1}
          aria-labelledby="profilbild"
          onChange={async (e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            if (
              file &&
              (await upload.mutateAsync(file).then(
                () => true,
                () => false,
              ))
            ) {
              setMsg("Das Profilbild wurde gespeichert.");
              await refresh();
            }
          }}
        />
        <button
          className="btn"
          type="button"
          onClick={() => input.current?.click()}
          disabled={upload.isPending}
        >
          {hasAvatar ? "Anderes Bild wählen" : "Bild hochladen"}
        </button>
        {hasAvatar && (
          <button
            className="btn"
            type="button"
            disabled={remove.isPending}
            onClick={async () => {
              if (
                await remove.mutateAsync(undefined).then(
                  () => true,
                  () => false,
                )
              ) {
                setMsg("Das Profilbild wurde entfernt.");
                await refresh();
              }
            }}
          >
            Bild entfernen
          </button>
        )}
      </div>
    </section>
  );
}

function ThemeCard() {
  const [theme, setTheme] = useTheme();
  return (
    <section className="card" aria-labelledby="darstellung">
      <h2 id="darstellung">Darstellung</h2>
      <fieldset className="choice">
        <legend className="sr-only">Farbschema</legend>
        <label>
          <input type="radio" name="theme" checked={theme === "light"} onChange={() => setTheme("light")} />{" "}
          Hell
        </label>
        <label>
          <input type="radio" name="theme" checked={theme === "dark"} onChange={() => setTheme("dark")} />{" "}
          Dunkel
        </label>
      </fieldset>
      <p className="muted">Kopfzeile und Seitennavigation bleiben im VAMIREO-Design.</p>
    </section>
  );
}

interface NotificationKind {
  key: string;
  label: string;
  email: boolean;
}

interface NotificationSettings {
  email_address: string | null;
  kinds: NotificationKind[];
}

/** E-Mail je Benachrichtigungsart (TA-M08, TA-K04, NB-1, NB-2): Voreinstellung aus. */
function NotificationMailCard() {
  const q = useQuery({
    queryKey: ["notification-settings"],
    queryFn: () => api.get<NotificationSettings>("/notifications/settings"),
  });
  if (!q.data) return null;
  const saved = q.data.kinds.filter((k) => k.email).map((k) => k.key);
  return <NotificationMailForm key={saved.join(",")} settings={q.data} saved={saved} />;
}

function NotificationMailForm({ settings, saved }: { settings: NotificationSettings; saved: string[] }) {
  const [chosen, setChosen] = useState<string[]>(saved);
  const save = useAction(
    (email_kinds: string[]) => api.put<NotificationSettings>("/notifications/settings", { email_kinds }),
    [["notification-settings"]],
  );
  const changed = saved.length !== chosen.length || saved.some((k) => !chosen.includes(k));
  const toggle = (key: string) =>
    setChosen((c) => (c.includes(key) ? c.filter((x) => x !== key) : [...c, key]));
  return (
    <section className="card" aria-labelledby="benachrichtigungen-mail">
      <h2 id="benachrichtigungen-mail">Benachrichtigungen per E-Mail</h2>
      {settings.kinds.length === 0 ? (
        <p className="muted">
          Mit Ihren Rechten erhalten Sie derzeit keine Benachrichtigungen, die per E-Mail wählbar sind.
        </p>
      ) : (
        <>
          <p className="muted">
            Hinweise erscheinen immer in der Glocke. Für die gewählten Arten kommt zusätzlich eine E-Mail mit
            dem Hinweistext und einem Link – ohne Namen von Mitgliedern, Beträge oder Bankdaten.
          </p>
          {!settings.email_address && (
            <Alert kind="warn">
              Ihr Benutzerkonto hat keine E-Mail-Adresse; Hinweise erscheinen nur in der Glocke.
            </Alert>
          )}
          <fieldset className="choice vertical">
            <legend className="sr-only">Auch per E-Mail</legend>
            {settings.kinds.map((k) => (
              <label key={k.key}>
                <input type="checkbox" checked={chosen.includes(k.key)} onChange={() => toggle(k.key)} />{" "}
                {k.label}
              </label>
            ))}
          </fieldset>
          {save.error && <ErrorAlert error={save.error} />}
          <div className="row">
            <button
              className="btn primary"
              type="button"
              disabled={!changed || save.isPending}
              onClick={() => save.mutate(chosen)}
            >
              Speichern
            </button>
          </div>
        </>
      )}
    </section>
  );
}
