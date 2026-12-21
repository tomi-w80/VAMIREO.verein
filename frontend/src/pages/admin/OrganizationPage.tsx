import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { api } from "../../api/client";
import { useAction } from "../../api/hooks";
import type { Organization, Representative } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Logo } from "../../components/Logo";
import {
  Alert,
  ErrorAlert,
  Field,
  Loading,
  SelectField,
  TextArea,
  fieldError,
  useConfirm,
} from "../../components/ui";

const MONTHS = [
  "Januar",
  "Februar",
  "März",
  "April",
  "Mai",
  "Juni",
  "Juli",
  "August",
  "September",
  "Oktober",
  "November",
  "Dezember",
];

/** sys → Organisation: Stammdaten des Vereins und Logo (TA-O01–O05, V-R-01). */
export function OrganizationPage() {
  const [saved, setSaved] = useState(false);
  const org = useQuery({
    queryKey: ["organization"],
    queryFn: () => api.get<Organization>("/admin/organization"),
  });
  if (org.isLoading) return <Loading />;
  if (!org.data) return <ErrorAlert error={org.error} />;
  return (
    <>
      <div className="page-head">
        <h1>Organisation</h1>
      </div>
      <OrganizationForm key={org.data.version} org={org.data} saved={saved} setSaved={setSaved} />
      <LogoCard custom={org.data.logo_custom} />
    </>
  );
}

type FormState = Omit<Organization, "version" | "logo_custom">;

function OrganizationForm({
  org,
  saved,
  setSaved,
}: {
  org: Organization;
  saved: boolean;
  setSaved: (v: boolean) => void;
}) {
  const { refresh } = useAuth();
  const { version, logo_custom: _logo, ...initial } = org;
  void _logo;
  const [f, setF] = useState<FormState>(initial);
  const save = useAction((body: object) => api.put("/admin/organization", body), [["organization"]]);
  const err = (k: string) => fieldError(save.error, k);
  const text = (k: keyof FormState) => ({
    value: (f[k] as string | null) ?? "",
    error: err(k),
    onChange: (e: React.ChangeEvent<HTMLInputElement>) => {
      setF({ ...f, [k]: e.target.value });
      setSaved(false);
    },
  });
  const setReps = (representatives: Representative[]) => {
    setF({ ...f, representatives });
    setSaved(false);
  };
  async function submit(e: FormEvent) {
    e.preventDefault();
    // Leere Felder werden als „nicht angegeben“ gespeichert
    const values = Object.fromEntries(
      Object.entries(f).map(([k, v]) => [k, typeof v === "string" && v.trim() === "" ? null : v]),
    );
    values.name = f.name;
    values.country = f.country;
    values.representatives = f.representatives.filter((r) => r.name.trim());
    if (
      await save.mutateAsync({ version, values }).then(
        () => true,
        () => false,
      )
    ) {
      setSaved(true);
      void refresh(); // Vereinsname in der Kopfzeile
    }
  }
  return (
    <form className="card" onSubmit={submit}>
      {saved && <Alert kind="ok">Gespeichert.</Alert>}
      <ErrorAlert error={save.error} />
      <fieldset>
        <legend>Verein</legend>
        <div className="grid grid-2">
          <Field label="Name" required maxLength={200} {...text("name")} hint="z. B. „Musterverein e. V.“" />
          <Field
            label="Kurzname"
            maxLength={60}
            {...text("short_name")}
            hint="Erscheint in der Kopfzeile, wenn angegeben"
          />
          <Field label="Straße und Hausnummer" maxLength={300} {...text("street")} />
          <Field label="PLZ" maxLength={20} inputMode="numeric" {...text("postal_code")} />
          <Field label="Ort" maxLength={200} {...text("city")} />
          <Field label="Telefon" type="tel" maxLength={50} {...text("phone")} />
          <Field
            label="E-Mail"
            type="email"
            {...text("email")}
            hint="Platzhalter {{verein}} nutzt den Namen"
          />
          <Field label="Website" maxLength={200} {...text("website")} />
          <SelectField
            label="Beginn des Geschäftsjahres"
            value={String(f.fiscal_year_start_month)}
            onChange={(v) => {
              setF({ ...f, fiscal_year_start_month: Number(v) });
              setSaved(false);
            }}
            error={err("fiscal_year_start_month")}
            options={MONTHS.map((m, i) => ({ value: String(i + 1), label: m }))}
          />
        </div>
      </fieldset>
      <fieldset>
        <legend>Vereinsregister und Vertretung</legend>
        <div className="grid grid-2">
          <Field label="Registergericht" maxLength={200} {...text("register_court")} />
          <Field label="Registernummer" maxLength={50} {...text("register_number")} hint="z. B. VR 1234" />
        </div>
        <h3 className="h4">Vertretungsberechtigte (Vorstand nach § 26 BGB)</h3>
        <ul className="plain">
          {f.representatives.map((r, i) => (
            <li key={i} className="row">
              <Field
                label="Name"
                value={r.name}
                maxLength={200}
                onChange={(e) =>
                  setReps(f.representatives.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))
                }
                error={err(`representatives.${i}.name`)}
              />
              <Field
                label="Funktion"
                value={r.function}
                maxLength={100}
                onChange={(e) =>
                  setReps(f.representatives.map((x, j) => (j === i ? { ...x, function: e.target.value } : x)))
                }
                error={err(`representatives.${i}.function`)}
                hint="z. B. 1. Vorsitz"
              />
              <button
                type="button"
                className="btn small danger"
                onClick={() => setReps(f.representatives.filter((_, j) => j !== i))}
              >
                Entfernen
              </button>
            </li>
          ))}
        </ul>
        {f.representatives.length < 20 && (
          <button
            type="button"
            className="btn small"
            onClick={() => setReps([...f.representatives, { name: "", function: "" }])}
          >
            Person hinzufügen
          </button>
        )}
      </fieldset>
      <fieldset>
        <legend>Steuerliche Angaben</legend>
        <p className="muted">
          Nur eintragen, was vorliegt. Die Anwendung erzeugt keine Steuernummern und prüft keine
          Gemeinnützigkeit. Änderungen erscheinen im Audit-Protokoll nur als „geändert“.
        </p>
        <div className="grid grid-2">
          <Field label="Finanzamt" maxLength={200} {...text("tax_office")} />
          <Field label="Steuernummer" maxLength={30} {...text("tax_number")} autoComplete="off" />
          <Field label="USt-IdNr." maxLength={20} {...text("vat_id")} autoComplete="off" />
          <Field
            label="Datum des Freistellungsbescheids"
            type="date"
            value={f.exemption_notice_date ?? ""}
            error={err("exemption_notice_date")}
            onChange={(e) => {
              setF({ ...f, exemption_notice_date: e.target.value || null });
              setSaved(false);
            }}
          />
        </div>
        <TextArea
          label="Hinweis zum Freistellungsbescheid"
          value={f.exemption_notice_note ?? ""}
          maxLength={1000}
          error={err("exemption_notice_note")}
          onChange={(v) => {
            setF({ ...f, exemption_notice_note: v });
            setSaved(false);
          }}
          hint="z. B. Veranlagungszeitraum und begünstigte Zwecke"
        />
      </fieldset>
      <fieldset>
        <legend>SEPA-Lastschrift</legend>
        <Field
          label="Gläubiger-Identifikationsnummer"
          maxLength={35}
          autoComplete="off"
          {...text("creditor_id")}
          hint="Wird mit Prüfziffer geprüft, z. B. DE98ZZZ09999999999 (Beispielwert der Bundesbank)"
        />
      </fieldset>
      <fieldset>
        <legend>Bankverbindung für Rechnungen</legend>
        <p className="small muted">
          Erscheint auf Rechnungen für Überweisungen, im Zahlungshinweis über den Platzhalter{" "}
          {"{vereins_iban}"} und ab Version 0.3.3 im GiroCode. Ohne IBAN lassen sich Rechnungen mit
          Zahlungsart Überweisung nicht festschreiben.
        </p>
        <Field
          label="Kontoinhaber"
          maxLength={70}
          {...text("bank_account_holder")}
          hint="Leer: Name des Vereins"
        />
        <Field
          label="IBAN"
          maxLength={42}
          autoComplete="off"
          {...text("iban")}
          hint="Wird mit Prüfziffer geprüft; Leerzeichen sind erlaubt"
        />
        <Field label="BIC" maxLength={11} autoComplete="off" {...text("bic")} hint="Optional" />
        <Field label="Kreditinstitut" maxLength={200} {...text("bank_name")} />
      </fieldset>
      <button className="btn primary" type="submit" disabled={save.isPending}>
        Speichern
      </button>
    </form>
  );
}

/** TA-O02: Logo mit Vorschau vor dem Speichern und Zurücksetzen auf das VAMIREO-Logo. */
function LogoCard({ custom }: { custom: boolean }) {
  const { refresh } = useAuth();
  const { confirm, element } = useConfirm();
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [localError, setLocalError] = useState<string | null>(null);
  const upload = useAction(
    (f: File) => {
      const fd = new FormData();
      fd.append("file", f);
      return api.put("/admin/organization/logo", fd);
    },
    [["organization"]],
  );
  const reset = useAction(() => api.del("/admin/organization/logo"), [["organization"]]);
  // Vorschau-Adresse beim Auswählen erzeugen und beim Verwerfen bzw. Verlassen freigeben
  const previewRef = useRef<string | null>(null);
  const choose = (f: File | null) => {
    if (previewRef.current) URL.revokeObjectURL(previewRef.current);
    previewRef.current = f ? URL.createObjectURL(f) : null;
    setFile(f);
    setPreview(previewRef.current);
  };
  useEffect(
    () => () => {
      if (previewRef.current) URL.revokeObjectURL(previewRef.current);
    },
    [],
  );
  const done = async (text: string) => {
    choose(null);
    setMsg(text);
    await refresh();
  };
  return (
    <section className="card" aria-labelledby="logo-titel">
      {element}
      <h2 id="logo-titel">Logo</h2>
      <p className="muted">
        Ohne eigenes Logo erscheint das VAMIREO.verein-Logo. Ein eigenes Logo (PNG, JPEG oder WEBP, höchstens
        1 MB; kein SVG) erscheint oben links in der Kopfzeile und auf der Anmeldeseite.
      </p>
      {msg && <Alert kind="ok">{msg}</Alert>}
      {localError && <Alert kind="error">{localError}</Alert>}
      <ErrorAlert error={upload.error ?? reset.error} />
      <div className="row">
        <div>
          <div className="small muted">Aktuell</div>
          <div className="logo-preview">
            <Logo />
          </div>
        </div>
        {preview && (
          <div>
            <div className="small muted">Vorschau (noch nicht gespeichert)</div>
            <div className="logo-preview">
              <span className="logo-frame custom">
                <img src={preview} alt="Vorschau des neuen Logos" />
              </span>
            </div>
          </div>
        )}
      </div>
      <div className="row">
        <input
          type="file"
          accept="image/png,image/jpeg,image/webp"
          className="sr-only"
          id="logo-file"
          onChange={(e) => {
            const chosen = e.target.files?.[0] ?? null;
            e.target.value = "";
            setMsg(null);
            setLocalError(null);
            if (chosen && chosen.size > 1_000_000) {
              setLocalError("Die Datei ist größer als 1 MB.");
              return;
            }
            choose(chosen);
          }}
        />
        <label htmlFor="logo-file" className="btn">
          Datei auswählen
        </label>
        {file && (
          <>
            <button
              className="btn primary"
              disabled={upload.isPending}
              onClick={async () => {
                if (
                  await upload.mutateAsync(file).then(
                    () => true,
                    () => false,
                  )
                )
                  await done("Logo übernommen.");
              }}
            >
              Logo übernehmen
            </button>
            <button className="btn" onClick={() => choose(null)}>
              Verwerfen
            </button>
          </>
        )}
        {custom && !file && (
          <button
            className="btn"
            onClick={async () => {
              if (await confirm("Eigenes Logo entfernen und das VAMIREO-Logo verwenden?"))
                if (
                  await reset.mutateAsync(undefined).then(
                    () => true,
                    () => false,
                  )
                )
                  await done("Das VAMIREO-Logo wird wieder verwendet.");
            }}
          >
            VAMIREO-Logo wiederherstellen
          </button>
        )}
      </div>
    </section>
  );
}
