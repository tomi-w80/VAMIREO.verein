import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import type { BillingSettings } from "../../api/billing";
import { api } from "../../api/client";
import { useAction } from "../../api/hooks";
import { formatDate } from "../../components/format";
import { Alert, ErrorAlert, Field, Loading, SelectField, fieldError } from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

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
  const [billingStart, setBillingStart] = useState(settings.billing_start ?? "");
  const [einvoiceDefault, setEinvoiceDefault] = useState(settings.einvoice_default_format ?? "");
  const [debitFourEyes, setDebitFourEyes] = useState(settings.debit_four_eyes);
  const [prenotification, setPrenotification] = useState(String(settings.prenotification_days));
  const save = useAction(
    () =>
      api.put<BillingSettings>("/billing/settings", {
        four_eyes: fourEyes,
        billing_start: billingStart || null,
        einvoice_default_format: einvoiceDefault || null,
        debit_four_eyes: debitFourEyes,
        prenotification_days: Number(prenotification),
        version: settings.version,
      }),
    [["billing-settings"], ["billing-meta"], ["billing-invoices"], ["member-invoices"], ["debit-meta"]],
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
          <div className="page-title">
            <h1>Abrechnungseinstellungen</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Abrechnungsbeginn, Regeln für die Freigabe von Rechnungsentwürfen und Lastschriften,
            Standardformat der E-Rechnung.
          </p>
        </div>
      </div>
      <form className="card" onSubmit={submit}>
        <ErrorAlert error={save.error} />
        {saved && !save.isPending && <Alert kind="ok">Gespeichert.</Alert>}
        <h2 className="h4">Abrechnungsbeginn (Übergang aus WISO)</h2>
        <p>
          VAMIREO rechnet erst ab diesem Stichtag ab. Zeiträume, die davor beginnen, gehören zum Altbestand:
          Sie wurden in WISO abgerechnet, offene Posten werden dort zu Ende geführt. Für sie entsteht keine
          Rechnung; „Nächste Rechnung“ rückt über sie hinweg. Ein vor dem Stichtag begonnenes Geschäftsjahr
          gehört ganz zum Altbestand.
        </p>
        <Alert kind="info">
          Bitte vor dem ersten echten Lauf festlegen, z. B. den Beginn des Geschäftsjahres nach der
          Umstellung. Übersprungene Zeiträume werden nach einer späteren Änderung des Stichtags nicht
          nachgeholt.
        </Alert>
        <Field
          label="Abrechnungsbeginn (Stichtag)"
          type="date"
          value={billingStart}
          disabled={!settings.can_manage}
          hint={
            settings.billing_start
              ? `Gespeichert: ${formatDate(settings.billing_start)}. Leer = kein Stichtag.`
              : "Leer = kein Stichtag, alle fälligen Zeiträume werden abgerechnet."
          }
          error={fieldError(save.error, "billing_start")}
          onChange={(e) => {
            setBillingStart(e.target.value);
            setSaved(false);
          }}
        />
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
        <h2 className="h4">E-Rechnung</h2>
        <p>
          Format der E-Rechnung für Rechnungen über Erlöse an Kontakte, bei denen „Vorgabe des Vereins“
          eingestellt ist (neue Kontakte). Kontakte mit eigener Angabe behalten diese; Beitragsrechnungen
          erhalten nie eine E-Rechnung. Eine Änderung wirkt auf neue Rechnungsentwürfe.
        </p>
        <SelectField
          label="Standardformat E-Rechnung"
          value={einvoiceDefault}
          disabled={!settings.can_manage}
          error={fieldError(save.error, "einvoice_default_format")}
          onChange={(v) => {
            setEinvoiceDefault(v);
            setSaved(false);
          }}
          options={[
            { value: "zugferd", label: "ZUGFeRD (XML im PDF)" },
            { value: "xrechnung", label: "XRechnung (XML-Datei)" },
            { value: "", label: "Keine E-Rechnung" },
          ]}
        />
        <h2 className="h4">SEPA-Lastschrift</h2>
        <p>
          Die Beitragsrechnung gilt als Vorabinformation (Pre-Notification). Eingezogen wird am
          Fälligkeitstag, frühestens aber nach Ablauf der Frist ab dem Versand. Die verkürzte Frist von 5
          Tagen gilt nur, wenn sie im Mandatstext oder in der Satzung vereinbart ist; sonst gelten 14 Tage.
        </p>
        <Field
          label="Frist der Vorabinformation (Tage)"
          type="number"
          min={1}
          max={30}
          value={prenotification}
          disabled={!settings.can_manage}
          error={fieldError(save.error, "prenotification_days")}
          onChange={(e) => {
            setPrenotification(e.target.value);
            setSaved(false);
          }}
        />
        <label className="check">
          <input
            type="checkbox"
            checked={debitFourEyes}
            disabled={!settings.can_manage}
            onChange={(e) => {
              setDebitFourEyes(e.target.checked);
              setSaved(false);
            }}
          />
          <span>Vier-Augen-Prinzip bei Lastschriftstapeln (wer vorbereitet, gibt nicht frei)</span>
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
