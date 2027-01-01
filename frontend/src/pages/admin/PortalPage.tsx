import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../../api/client";
import { useAction } from "../../api/hooks";
import { downloadUrl } from "../../api/members";
import { stateBadge, type LegalDocument, type PortalAdmin, type PortalSettings } from "../../api/portal";
import { useAuth } from "../../auth/AuthContext";
import { formatBytes, formatDate, formatDateTime } from "../../components/format";
import {
  Alert,
  Dialog,
  ErrorAlert,
  Field,
  Loading,
  ReadOnlyScope,
  SelectField,
  TextArea,
  fieldError,
} from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

/** sys → Vereinseinstellungen → Portal (0.6.0, OE-07). */
export function PortalPage() {
  const { can } = useAuth();
  const [saved, setSaved] = useState<string | null>(null);
  const q = useQuery({ queryKey: ["admin-portal"], queryFn: () => api.get<PortalAdmin>("/admin/portal") });
  if (q.isLoading) return <Loading />;
  if (!q.data) return <ErrorAlert error={q.error} />;
  const editable = can("system.portal.manage");
  return (
    <>
      <div className="page-head">
        <div className="page-title">
          <h1>Mitgliederportal</h1>
          <HelpLink />
        </div>
      </div>
      <p className="muted">
        Das Portal liegt unter <code>{q.data.public_path}</code> auf der Adresse dieser Anwendung. Es bietet
        Aufnahmeantrag, Beitragsänderung, Rechtstexte und Impressum.
      </p>
      <ConnectionCheck />
      <ReadOnlyScope editable={editable}>
        <SettingsForm key={q.data.version} data={q.data} saved={saved} setSaved={setSaved} />
      </ReadOnlyScope>
      <Documents data={q.data} editable={editable} />
    </>
  );
}

function SettingsForm({
  data,
  saved,
  setSaved,
}: {
  data: PortalAdmin;
  saved: string | null;
  setSaved: (v: string | null) => void;
}) {
  const [f, setF] = useState<PortalSettings>(data.settings);
  const save = useAction((body: object) => api.put("/admin/portal", body), [["admin-portal"]]);
  const set = <K extends keyof PortalSettings>(k: K, v: PortalSettings[K]) => {
    setF({ ...f, [k]: v });
    setSaved(null);
  };
  const err = (k: string) => fieldError(save.error, k);
  async function submit(e: { preventDefault: () => void }, override?: Partial<PortalSettings>) {
    e.preventDefault();
    const values = { ...f, ...override, notification_address: f.notification_address?.trim() || null };
    if (
      await save.mutateAsync({ ...values, version: data.version }).then(
        () => true,
        () => false,
      )
    ) {
      setSaved(
        override?.enabled === true
          ? "Das Portal ist eingeschaltet."
          : override?.enabled === false
            ? "Das Portal ist ausgeschaltet."
            : "Gespeichert.",
      );
    }
  }
  const enabled = data.settings.enabled;
  return (
    <>
      <section className="card">
        <h2>Status</h2>
        {saved && <Alert kind="ok">{saved}</Alert>}
        <ErrorAlert error={save.error} />
        {enabled ? (
          <Alert kind="ok">
            Das Portal ist <strong>eingeschaltet</strong> und ohne Anmeldung unter{" "}
            <code>{data.public_path}</code> erreichbar.
          </Alert>
        ) : (
          <Alert kind="info">
            Das Portal ist <strong>ausgeschaltet</strong>. Besucher sehen nur „Das Portal ist derzeit nicht
            verfügbar.“
          </Alert>
        )}
        {data.missing.length > 0 && (
          <Alert kind="warn">
            <p>Zum Einschalten fehlt noch:</p>
            <ul>
              {data.missing.map((m) => (
                <li key={m}>{m}</li>
              ))}
            </ul>
          </Alert>
        )}
        <div className="row">
          {enabled ? (
            <button
              className="btn"
              disabled={save.isPending}
              onClick={(e) => void submit(e, { enabled: false })}
            >
              Portal ausschalten
            </button>
          ) : (
            <button
              className="btn primary"
              disabled={save.isPending || data.missing.length > 0}
              onClick={(e) => void submit(e, { enabled: true })}
            >
              Portal einschalten
            </button>
          )}
        </div>
      </section>
      <form className="card" onSubmit={(e) => void submit(e)}>
        <h2>Texte und Grenzwerte</h2>
        <TextArea
          label="Begrüßung auf der Startseite"
          rows={5}
          maxLength={4000}
          value={f.intro_text}
          onChange={(v) => set("intro_text", v)}
          hint="Absätze durch eine Leerzeile trennen."
          error={err("intro_text")}
        />
        <TextArea
          label="Ergänzung zum Impressum"
          rows={4}
          maxLength={10000}
          value={f.imprint_extra}
          onChange={(v) => set("imprint_extra", v)}
          hint="Name, Anschrift, Kontakt, Vereinsregister und Vertretung kommen aus sys → Organisation. Hier z. B. die inhaltlich verantwortliche Person."
          error={err("imprint_extra")}
        />
        <Field
          label="Sammelpostfach für Hinweise auf neue Anträge"
          type="email"
          value={f.notification_address ?? ""}
          onChange={(e) => set("notification_address", e.target.value)}
          hint="Erhält nur Referenz und Link, keine Antragsinhalte (W-12). Wird ab den Aufnahmeanträgen genutzt."
          error={err("notification_address")}
        />
        <fieldset>
          <legend>Schutz gegen Missbrauch</legend>
          <div className="grid grid-3">
            <Field
              label="Mindestausfüllzeit (Sekunden)"
              type="number"
              min={2}
              max={120}
              value={f.min_fill_seconds}
              onChange={(e) => set("min_fill_seconds", Number(e.target.value))}
              error={err("min_fill_seconds")}
            />
            <Field
              label="Anträge je IP-Adresse und Stunde"
              type="number"
              min={1}
              max={100}
              value={f.submissions_per_hour_per_ip}
              onChange={(e) => set("submissions_per_hour_per_ip", Number(e.target.value))}
              error={err("submissions_per_hour_per_ip")}
            />
            <Field
              label="Bestätigungsmails je Adresse und Tag"
              type="number"
              min={1}
              max={20}
              value={f.mails_per_day_per_address}
              onChange={(e) => set("mails_per_day_per_address", Number(e.target.value))}
              error={err("mails_per_day_per_address")}
            />
          </div>
        </fieldset>
        <div className="row">
          <button className="btn primary" type="submit" disabled={save.isPending}>
            Speichern
          </button>
        </div>
      </form>
    </>
  );
}

function Documents({ data, editable }: { data: PortalAdmin; editable: boolean }) {
  const [adding, setAdding] = useState(false);
  const [withdrawing, setWithdrawing] = useState<LegalDocument | null>(null);
  return (
    <section className="card">
      <div className="row space-between">
        <h2>Rechtstexte</h2>
        {editable && (
          <button className="btn" onClick={() => setAdding(true)}>
            Neue Fassung hochladen
          </button>
        )}
      </div>
      <p className="muted">
        Satzung, Beitragsordnung und Datenschutzhinweise als PDF. Eine Fassung ist nach dem Hochladen
        unveränderlich. Es gilt jeweils die Fassung mit dem spätesten „gültig ab“ bis heute. Eine noch nicht
        gültige Fassung kann mit Grund zurückgezogen werden.
      </p>
      {data.documents.length === 0 ? (
        <p>Noch keine Rechtstexte hinterlegt.</p>
      ) : (
        <table className="table compact">
          <thead>
            <tr>
              <th>Art</th>
              <th>Fassung</th>
              <th>Gültig ab</th>
              <th>Datei</th>
              <th>Zustand</th>
              <th>
                <span className="sr-only">Aktionen</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {data.documents.map((d) => (
              <tr key={d.id}>
                <td>{d.kind_label}</td>
                <td>{d.version_label}</td>
                <td>{formatDate(d.valid_from)}</td>
                <td>
                  {d.filename} <span className="muted small">({formatBytes(d.size_bytes)})</span>
                </td>
                <td>
                  <span className={stateBadge(d.state)}>{d.state}</span>
                  {d.withdrawn_at && (
                    <div className="small muted">
                      {formatDateTime(d.withdrawn_at)}: {d.withdrawn_reason}
                    </div>
                  )}
                </td>
                <td className="actions">
                  <button
                    className="btn small"
                    onClick={() => downloadUrl(`/admin/portal/documents/${d.id}/file`)}
                  >
                    Herunterladen
                  </button>
                  {editable && d.state === "gilt künftig" && (
                    <button className="btn small" onClick={() => setWithdrawing(d)}>
                      Zurückziehen
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {adding && <AddDialog kinds={data.kinds} onClose={() => setAdding(false)} />}
      {withdrawing && <WithdrawDialog doc={withdrawing} onClose={() => setWithdrawing(null)} />}
    </section>
  );
}

function AddDialog({ kinds, onClose }: { kinds: Record<string, string>; onClose: () => void }) {
  const [kind, setKind] = useState(Object.keys(kinds)[0] ?? "satzung");
  const [label, setLabel] = useState("");
  const [validFrom, setValidFrom] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [localError, setLocalError] = useState<string | null>(null);
  const upload = useAction((fd: FormData) => api.post("/admin/portal/documents", fd), [["admin-portal"]]);
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!file) {
      setLocalError("Bitte eine PDF-Datei auswählen.");
      return;
    }
    const fd = new FormData();
    fd.append("kind", kind);
    fd.append("version_label", label);
    fd.append("valid_from", validFrom);
    fd.append("file", file);
    if (
      await upload.mutateAsync(fd).then(
        () => true,
        () => false,
      )
    )
      onClose();
  }
  return (
    <Dialog
      open
      title="Neue Fassung eines Rechtstexts"
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button className="btn primary" type="submit" form="legal-form" disabled={upload.isPending}>
            Hochladen
          </button>
        </>
      }
    >
      <form id="legal-form" onSubmit={submit}>
        <ErrorAlert error={upload.error} />
        {localError && <Alert kind="error">{localError}</Alert>}
        <SelectField
          label="Art"
          value={kind}
          onChange={setKind}
          options={Object.entries(kinds).map(([value, l]) => ({ value, label: l }))}
        />
        <Field
          label="Bezeichnung der Fassung"
          required
          maxLength={100}
          placeholder="z. B. Fassung vom 12.03.2027"
          value={label}
          onChange={(e) => setLabel(e.target.value)}
        />
        <Field
          label="Gültig ab"
          type="date"
          required
          value={validFrom}
          onChange={(e) => setValidFrom(e.target.value)}
          hint="Muss nach dem „gültig ab“ der letzten Fassung dieser Art liegen."
        />
        <div className="field">
          <label htmlFor="legal-file">PDF-Datei (höchstens 10 MB)</label>
          <input
            id="legal-file"
            type="file"
            accept="application/pdf,.pdf"
            onChange={(e) => {
              const chosen = e.target.files?.[0] ?? null;
              setLocalError(chosen && chosen.size > 10_000_000 ? "Die Datei ist größer als 10 MB." : null);
              setFile(chosen && chosen.size <= 10_000_000 ? chosen : null);
            }}
          />
        </div>
      </form>
    </Dialog>
  );
}

function WithdrawDialog({ doc, onClose }: { doc: LegalDocument; onClose: () => void }) {
  const [reason, setReason] = useState("");
  const withdraw = useAction(
    (body: object) => api.post(`/admin/portal/documents/${doc.id}/withdraw`, body),
    [["admin-portal"]],
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (
      await withdraw.mutateAsync({ reason }).then(
        () => true,
        () => false,
      )
    )
      onClose();
  }
  return (
    <Dialog
      open
      title={`${doc.kind_label}: Fassung zurückziehen`}
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button className="btn danger" type="submit" form="withdraw-form" disabled={withdraw.isPending}>
            Zurückziehen
          </button>
        </>
      }
    >
      <form id="withdraw-form" onSubmit={submit}>
        <p>
          „{doc.version_label}“ (gültig ab {formatDate(doc.valid_from)}) wird nicht gültig. Die Datei bleibt
          zur Nachvollziehbarkeit gespeichert.
        </p>
        <ErrorAlert error={withdraw.error} />
        <TextArea label="Grund" required maxLength={500} value={reason} onChange={setReason} />
      </form>
    </Dialog>
  );
}

type Connection = { address: string | null; scope: "public" | "internal" | "unknown" };

/** Prüfhilfe (0.6.3): Welche Adresse sieht die Anwendung? Grundlage der Grenzwerte gegen Missbrauch. */
function ConnectionCheck() {
  const q = useQuery({
    queryKey: ["admin-portal-connection"],
    queryFn: () => api.get<Connection>("/admin/portal/connection"),
  });
  if (!q.data) return null;
  const { address, scope } = q.data;
  if (scope === "public") {
    return (
      <Alert kind="info">
        Die Anwendung erkennt Ihre Adresse als <code>{address}</code>. Die Grenzwerte gegen Missbrauch gelten
        je Besucher.
      </Alert>
    );
  }
  return (
    <Alert kind="info">
      Die Anwendung erkennt Ihre Adresse als <code>{address ?? "unbekannt"}</code> (internes Netz). Rufen Sie
      diese Seite aus dem Internet auf und erscheint trotzdem eine interne Adresse, ist{" "}
      <code>VEREIN_TRUSTED_PROXIES</code> nicht passend eingestellt. Dann teilen sich alle Besucher die
      Grenzwerte gegen Missbrauch (Administrationshandbuch, Abschnitt „Portal hinter dem Reverse-Proxy“).
    </Alert>
  );
}
