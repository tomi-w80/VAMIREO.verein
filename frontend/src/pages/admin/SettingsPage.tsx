import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../../api/client";
import { useAction } from "../../api/hooks";
import type { AppLinkSetting, SystemSettings } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { formatDateTime } from "../../components/format";
import { Alert, ErrorAlert, Field, Loading, fieldError, ReadOnlyScope } from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

export function SettingsPage() {
  const { can } = useAuth();
  // Der Speicherhinweis liegt hier, nicht im Formular: Nach dem Speichern wird das Formular mit der
  // neuen Version neu aufgebaut (key), und sein eigener Zustand ginge dabei verloren.
  const [saved, setSaved] = useState(false);
  const s = useQuery({ queryKey: ["settings"], queryFn: () => api.get<SystemSettings>("/admin/settings") });
  if (s.isLoading) return <Loading />;
  if (!s.data) return <ErrorAlert error={s.error} />;
  return (
    <>
      <div className="page-head">
        <div className="page-title">
          <h1>Einstellungen</h1>
          <HelpLink />
        </div>
      </div>
      <ReadOnlyScope editable={can("system.settings.manage")}>
        <SettingsForm key={s.data.version} s={s.data} saved={saved} setSaved={setSaved} />
      </ReadOnlyScope>
      <p className="muted">
        Name, Anschrift und Logo des Vereins pflegen Sie unter <strong>sys → Organisation</strong>.
      </p>
    </>
  );
}

function SettingsForm({
  s,
  saved,
  setSaved,
}: {
  s: SystemSettings;
  saved: boolean;
  setSaved: (v: boolean) => void;
}) {
  const { refresh } = useAuth();
  const [f, setF] = useState(s);
  const save = useAction((body: object) => api.put("/admin/settings", body), [["settings"]]);
  const num = (k: keyof SystemSettings) => (e: React.ChangeEvent<HTMLInputElement>) => {
    setF({ ...f, [k]: Number(e.target.value) });
    setSaved(false);
  };
  const text = (k: keyof SystemSettings) => (e: React.ChangeEvent<HTMLInputElement>) => {
    setF({ ...f, [k]: e.target.value });
    setSaved(false);
  };
  const err = (k: string) => fieldError(save.error, k);
  async function submit(e: FormEvent) {
    e.preventDefault();
    const { release_notification: _r, version, ...values } = f;
    void _r;
    const app_links = values.app_links.map((l) => ({ name: l.name.trim(), url: l.url.trim() }));
    if (
      await save.mutateAsync({ version, values: { ...values, app_links } }).then(
        () => true,
        () => false,
      )
    ) {
      setSaved(true);
      void refresh(); // Links zu den VAMIREO-Anwendungen in der Navigation aktualisieren
    }
  }
  return (
    <form className="card" onSubmit={submit}>
      {saved && <Alert kind="ok">Gespeichert. Die Einstellungen gelten ab sofort.</Alert>}
      <ErrorAlert error={save.error} />
      {err("") && <Alert kind="error">{err("")}</Alert>}
      <fieldset>
        <legend>Sitzungen</legend>
        <div className="grid grid-2">
          <Field
            label="Abmeldung nach Inaktivität (Minuten)"
            type="number"
            value={f.session_idle_minutes}
            onChange={num("session_idle_minutes")}
            error={err("session_idle_minutes")}
            hint="5 bis 480"
          />
          <Field
            label="Maximale Sitzungsdauer (Stunden)"
            type="number"
            value={f.session_absolute_hours}
            onChange={num("session_absolute_hours")}
            error={err("session_absolute_hours")}
            hint="1 bis 24"
          />
        </div>
      </fieldset>
      <fieldset>
        <legend>Anmeldeschutz</legend>
        <p className="muted">
          Konten mit Administrationsrechten sind immer lokale Konten und melden sich immer mit
          Zwei-Faktor-Anmeldung an. Das lässt sich nicht abschalten.
        </p>
        <div className="grid grid-2">
          <Field
            label="Sperre lokaler Konten nach Fehlversuchen"
            type="number"
            value={f.local_lockout_threshold}
            onChange={num("local_lockout_threshold")}
            error={err("local_lockout_threshold")}
          />
          <Field
            label="Sperrdauer (Minuten)"
            type="number"
            value={f.local_lockout_minutes}
            onChange={num("local_lockout_minutes")}
            error={err("local_lockout_minutes")}
          />
          <Field
            label="Anmeldeversuche je IP-Adresse (15 Minuten)"
            type="number"
            value={f.login_rate_limit_per_ip}
            onChange={num("login_rate_limit_per_ip")}
            error={err("login_rate_limit_per_ip")}
          />
        </div>
      </fieldset>
      <fieldset>
        <legend>Anwendung</legend>
        <Field
          label="Öffentliche Adresse der Anwendung"
          type="url"
          value={f.app_base_url}
          onChange={text("app_base_url")}
          error={err("app_base_url")}
          hint="z. B. https://verein.example.org – für Links in E-Mails"
        />
        {!f.app_base_url.trim() && (
          <Alert kind="warn">
            Ohne öffentliche Adresse werden E-Mails mit Link nicht versendet; es erscheint dann nur die
            Benachrichtigung in der Anwendung.
          </Alert>
        )}
      </fieldset>
      <AppLinksFieldset
        links={f.app_links}
        error={save.error}
        onChange={(app_links) => {
          setF({ ...f, app_links });
          setSaved(false);
        }}
      />
      <fieldset>
        <legend>Aufbewahrung</legend>
        <div className="grid grid-2">
          <Field
            label="Aufbewahrung des Audit-Protokolls (Monate)"
            type="number"
            min={6}
            max={120}
            value={f.audit_retention_months}
            onChange={num("audit_retention_months")}
            error={err("audit_retention_months")}
            hint="Ältere Einträge entfernt das Betriebskommando purge-audit-log (siehe Administrationshandbuch)."
          />
          <Field
            label="Gelesene Benachrichtigungen löschen nach (Tagen)"
            type="number"
            min={7}
            max={730}
            value={f.notification_retention_days}
            onChange={num("notification_retention_days")}
            error={err("notification_retention_days")}
            hint="7 bis 730; ungelesene Benachrichtigungen bleiben erhalten."
          />
        </div>
      </fieldset>
      <fieldset>
        <legend>Update-Mitteilungen</legend>
        <label className="check">
          <input
            type="checkbox"
            checked={f.release_mail_enabled}
            aria-describedby="release-mail-hint"
            onChange={(e) => {
              setF({ ...f, release_mail_enabled: e.target.checked });
              setSaved(false);
            }}
          />
          <span>Alle Mitarbeitenden bei einer neuen Version per E-Mail informieren</span>
        </label>
        <p className="hint" id="release-mail-hint">
          Einmal je Version an alle aktiven Benutzerkonten mit E-Mail-Adresse, Inhalt wie unter Software-Info.
          Versendet wird erst, wenn der E-Mail-Versand eingerichtet und aktiv ist.
        </p>
        <p>
          {f.release_notification
            ? `Zuletzt gemeldet: Version ${f.release_notification.version} am ${formatDateTime(f.release_notification.notified_at)} an ${f.release_notification.recipients} ${f.release_notification.recipients === 1 ? "Person" : "Personen"}.`
            : "Bisher wurde keine Version gemeldet."}
        </p>
      </fieldset>
      <button className="btn primary" type="submit" disabled={save.isPending}>
        Speichern
      </button>
    </form>
  );
}

/** TA-Q02: frei gepflegte Liste der VAMIREO-Anwendungen mit Name, Adresse und Reihenfolge. */
function AppLinksFieldset({
  links,
  error,
  onChange,
}: {
  links: AppLinkSetting[];
  error: unknown;
  onChange: (links: AppLinkSetting[]) => void;
}) {
  const set = (i: number, patch: Partial<AppLinkSetting>) =>
    onChange(links.map((l, j) => (j === i ? { ...l, ...patch } : l)));
  const move = (i: number, by: number) => {
    const next = [...links];
    const [item] = next.splice(i, 1);
    next.splice(i + by, 0, item!);
    onChange(next);
  };
  return (
    <fieldset>
      <legend>VAMIREO-Anwendungen</legend>
      <p className="muted">
        Links unten in der Seitennavigation. Ein Link erscheint nur mit Adresse; erlaubt sind nur
        https-Adressen (im Testbetrieb auch http://localhost). Es werden keine Anmeldedaten übergeben.
      </p>
      <ul className="plain">
        {links.map((l, i) => (
          <li key={i} className="row wrap" aria-label={`Anwendung ${i + 1}`}>
            <Field
              label="Name"
              value={l.name}
              maxLength={60}
              required
              onChange={(e) => set(i, { name: e.target.value })}
              error={fieldError(error, `app_links.${i}.name`)}
            />
            <Field
              label="Adresse"
              type="url"
              value={l.url}
              onChange={(e) => set(i, { url: e.target.value })}
              error={fieldError(error, `app_links.${i}.url`)}
            />
            <div className="row" role="group" aria-label={`Reihenfolge und Entfernen: ${l.name || i + 1}`}>
              <button type="button" className="btn small" disabled={i === 0} onClick={() => move(i, -1)}>
                Nach oben
              </button>
              <button
                type="button"
                className="btn small"
                disabled={i === links.length - 1}
                onClick={() => move(i, 1)}
              >
                Nach unten
              </button>
              <button
                type="button"
                className="btn small danger"
                onClick={() => onChange(links.filter((_, j) => j !== i))}
              >
                Entfernen
              </button>
            </div>
          </li>
        ))}
      </ul>
      {links.length < 20 && (
        <button
          type="button"
          className="btn small"
          onClick={() => onChange([...links, { name: "", url: "" }])}
        >
          Anwendung hinzufügen
        </button>
      )}
    </fieldset>
  );
}
