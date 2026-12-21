import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import type { BillingSettings } from "../../api/billing";
import { api } from "../../api/client";
import { useAction } from "../../api/hooks";
import { Alert, ErrorAlert, Loading } from "../../components/ui";

/**
 * verein → Beiträge → Abrechnungseinstellungen (B-11).
 * Eigenes fachliches Recht billing.settings; die Administration erhält es nicht automatisch.
 */
export function BillingSettingsPage() {
  const q = useQuery({
    queryKey: ["billing-settings"],
    queryFn: () => api.get<BillingSettings>("/billing/settings"),
  });
  // Liegt außerhalb des Formulars: Nach dem Speichern lädt eine neue Version, die das Formular neu aufbaut
  const [saved, setSaved] = useState(false);
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorAlert error={q.error} />;
  // Neu aufbauen, sobald eine neue Version geladen ist (Formular startet mit dem gespeicherten Stand)
  return <SettingsForm key={q.data!.version} settings={q.data!} saved={saved} onSaved={setSaved} />;
}

function SettingsForm({
  settings,
  saved,
  onSaved: setSaved,
}: {
  settings: BillingSettings;
  saved: boolean;
  onSaved: (saved: boolean) => void;
}) {
  const [fourEyes, setFourEyes] = useState(settings.four_eyes);
  const save = useAction(
    () => api.put<BillingSettings>("/billing/settings", { four_eyes: fourEyes, version: settings.version }),
    [["billing-settings"], ["billing-meta"], ["billing-invoices"], ["member-invoices"]],
  );

  async function submit(e: FormEvent) {
    e.preventDefault();
    setSaved(false);
    if (await save.mutateAsync(undefined).catch(() => null)) setSaved(true);
  }
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Abrechnungseinstellungen</h1>
          <p className="muted">Regeln für die Freigabe von Rechnungsentwürfen.</p>
        </div>
      </div>
      <form className="card" onSubmit={submit}>
        <h2 className="h4">Vier-Augen-Prinzip</h2>
        <p>
          Ist das Vier-Augen-Prinzip eingeschaltet, kann niemand einen Entwurf freigeben, den er selbst
          vorbereitet hat. Als vorbereitet gilt ein Entwurf für die Person, die
        </p>
        <ul>
          <li>die Erzeugung von Hand gestartet hat („Fällige jetzt erzeugen“),</li>
          <li>den Entwurf neu berechnet hat oder</li>
          <li>die zugrunde liegende Beitragszuordnung zuletzt geändert hat (z. B. den zzgl. Betrag).</li>
        </ul>
        <p>
          Entwürfe aus dem täglichen automatischen Lauf, die niemand bearbeitet hat, darf jede Person mit
          Freigaberecht freigeben. Schalten Sie die Regel erst ein, wenn mindestens zwei Personen
          Rechnungsentwürfe freigeben dürfen.
        </p>
        <ErrorAlert error={save.error} />
        {saved && !save.isPending && <Alert kind="ok">Gespeichert.</Alert>}
        <label className="check">
          <input
            type="checkbox"
            checked={fourEyes}
            disabled={!settings.can_manage}
            onChange={(e) => {
              setFourEyes(e.target.checked);
              setSaved(false);
            }}
          />
          <span>Vier-Augen-Prinzip bei der Freigabe</span>
        </label>
        {settings.can_manage && (
          <button className="btn primary" type="submit" disabled={save.isPending}>
            Speichern
          </button>
        )}
      </form>
    </>
  );
}
