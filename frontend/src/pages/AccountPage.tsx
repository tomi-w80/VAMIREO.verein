import { useRef, useState, type FormEvent } from "react";
import { api } from "../api/client";
import { useAction } from "../api/hooks";
import { useAuth } from "../auth/AuthContext";
import { Avatar } from "../components/shell/Topbar";
import { useTheme } from "../components/shell/theme";
import { Alert, ErrorAlert, Field } from "../components/ui";
import { MfaSetup, PasswordForm } from "./LoginPage";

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
        <h1>Benutzereinstellungen</h1>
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
