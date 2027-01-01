import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../../api/client";
import { useAction } from "../../api/hooks";
import { useAuth } from "../../auth/AuthContext";
import {
  HISTORY_FIELDS,
  KIND_LABELS,
  STATUS_BADGE,
  downloadUrl,
  fullName,
  type ContactPerson,
  type CustomFieldMeta,
  type HistoryEntry,
  type Kind,
  type MemberDetail,
  type MemberMeta,
} from "../../api/members";
import { formatDate, formatDateTime } from "../../components/format";
import {
  Alert,
  Dialog,
  ErrorAlert,
  Field,
  Loading,
  SelectField,
  TextArea,
  fieldError,
} from "../../components/ui";
import { MemberContributions, MemberInvoices } from "../contributions/MemberContributions";
import { Communication } from "./Communication";
import { BankAccounts, ContactFunctions, Mandates } from "./MemberDetails";
import {
  ContactGroups,
  ContactGuardians,
  ContactHonors,
  ContactHousehold,
  MinorGuardianHint,
} from "./Relations";
import { HelpLink } from "../../components/help/HelpLink";

const TEXT_FIELDS = [
  "number",
  "debtor_number",
  "salutation",
  "title",
  "last_name",
  "first_name",
  "name_addition",
  "street",
  "country",
  "postal_code",
  "city",
  "district",
  "phone1",
  "phone2",
  "fax",
  "mobile",
  "email",
  "website",
  "marital_status",
  "birth_date",
  "entry_date",
  "exit_date",
  "active_from",
  "active_to",
  "notes",
  "einvoice_format",
  "einvoice_buyer_reference",
  "einvoice_email",
] as const;
type TextKey = (typeof TEXT_FIELDS)[number];
const PERSON_FIELDS = [
  ["salutation", "Anrede"],
  ["title", "Titel"],
  ["first_name", "Vorname"],
  ["last_name", "Nachname"],
  ["function", "Position/Funktion"],
  ["phone1", "Telefon 1"],
  ["phone2", "Telefon 2"],
  ["fax", "Fax"],
  ["mobile", "Mobiltelefon"],
  ["email", "E-Mail"],
] as const;
type PersonForm = { is_primary: boolean } & Record<(typeof PERSON_FIELDS)[number][0], string>;

interface Form extends Record<TextKey, string> {
  kind: Kind;
  is_member: boolean;
  assign_number: boolean;
  custom_values: Record<string, string>;
  contact_persons: PersonForm[];
}

const TABS = [
  ["stamm", "Stammdaten"],
  ["mitgliedschaft", "Mitgliedschaft"],
  ["ansprechpartner", "Ansprechpartner"],
  ["funktionen", "Funktionen"],
  ["gruppen", "Gruppen"],
  ["familie", "Familie & Vertretung"],
  ["ehrungen", "Ehrungen"],
  ["bank", "Bankverbindung"],
  ["zusatz", "Zusatzfelder"],
  ["beitraege", "Beiträge & Spenden"],
  ["kommunikation", "Kommunikation"],
  ["historie", "Historie"],
] as const;
type Tab = (typeof TABS)[number][0];

const emptyPerson = (): PersonForm => ({
  is_primary: false,
  ...(Object.fromEntries(PERSON_FIELDS.map(([k]) => [k, ""])) as Omit<PersonForm, "is_primary">),
});

function toForm(m?: MemberDetail): Form {
  const base = Object.fromEntries(TEXT_FIELDS.map((k) => [k, (m?.[k] as string | null) ?? ""])) as Record<
    TextKey,
    string
  >;
  return {
    ...base,
    // Neue Kontakte: Vorgabe des Vereins (OE-22); bestehende behalten ihre Angabe
    einvoice_format: m ? (m.einvoice_format ?? "") : "default",
    kind: m?.kind ?? "person",
    is_member: m?.is_member ?? true,
    assign_number: false,
    custom_values: { ...(m?.custom_values ?? {}) },
    contact_persons: (m?.contact_persons ?? []).map((p: ContactPerson) => ({
      is_primary: p.is_primary,
      ...(Object.fromEntries(PERSON_FIELDS.map(([k]) => [k, p[k] ?? ""])) as Omit<PersonForm, "is_primary">),
    })),
  };
}

function toBody(f: Form) {
  const body: Record<string, unknown> = {
    kind: f.kind,
    is_member: f.is_member,
    assign_number: f.assign_number,
    custom_values: Object.fromEntries(Object.entries(f.custom_values).filter(([, v]) => v !== "")),
    contact_persons: f.contact_persons.map((p) =>
      Object.fromEntries(Object.entries(p).map(([k, v]) => [k, v === "" ? null : v])),
    ),
  };
  for (const k of TEXT_FIELDS) body[k] = f[k] === "" ? null : f[k];
  body.last_name = f.last_name;
  if (f.assign_number) body.number = null;
  return body;
}

/** Neu bei jedem Wechsel des Eintrags, damit keine Eingaben eines anderen Eintrags stehen bleiben. */
export function MemberPage() {
  const { id } = useParams();
  return <MemberView key={id ?? "neu"} id={id} />;
}

function MemberView({ id }: { id?: string }) {
  const isNew = !id || id === "neu";
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { can } = useAuth();
  const [tab, setTab] = useState<Tab>("stamm");
  // Ungespeicherte Eingaben; null = Stand des Servers
  const [draft, setForm] = useState<Form | null>(null);
  const [archiveOpen, setArchiveOpen] = useState(false);

  const meta = useQuery({ queryKey: ["member-meta"], queryFn: () => api.get<MemberMeta>("/members/meta") });
  const member = useQuery({
    queryKey: ["member", id],
    queryFn: () => api.get<MemberDetail>(`/members/${id}`),
    enabled: !isNew,
  });

  const save = useAction(
    (body: Record<string, unknown>) =>
      isNew
        ? api.post<MemberDetail>("/members", body)
        : api.put<MemberDetail>(`/members/${id}`, { ...body, version: member.data?.version }),
    [["members"]],
  );

  const m = member.data;
  const form = draft ?? toForm(m);
  const readOnly = !meta.data?.can_write || !!m?.archived_at;
  const set = (k: TextKey) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm({ ...form, [k]: e.target.value });
  const err = (name: string) => fieldError(save.error, name);
  const input = (
    k: TextKey,
    label: string,
    props: Partial<React.InputHTMLAttributes<HTMLInputElement>> & { hint?: string } = {},
  ) => (
    <Field label={label} value={form[k]} onChange={set(k)} error={err(k)} readOnly={readOnly} {...props} />
  );

  async function submit(e: FormEvent) {
    e.preventDefault();
    const saved = await save.mutateAsync(toBody(form)).catch(() => null);
    if (!saved) return;
    qc.setQueryData(["member", saved.id], saved);
    qc.invalidateQueries({ queryKey: ["member-history", saved.id] });
    setForm(null);
    if (isNew) navigate(`/mitglieder/${saved.id}`, { replace: true });
  }

  if (!isNew && member.isLoading) return <Loading />;
  if (!isNew && member.error) return <ErrorAlert error={member.error} />;

  const title = isNew ? "Neuer Eintrag" : fullName(m!);
  return (
    <>
      <div className="page-head">
        <div>
          <p className="small">
            <Link to="/mitglieder">Mitglieder und Kontakte</Link>
          </p>
          <div className="page-title">
            <h1>{title}</h1>
            <HelpLink />
          </div>
          {m && (
            <p className="row">
              <span className={`badge ${STATUS_BADGE[m.status]}`}>
                {meta.data?.statuses[m.status] ?? m.status}
              </span>
              <span className="muted">
                {KIND_LABELS[m.kind]}
                {m.number ? ` · Nr. ${m.number}` : ""}
                {m.external_ids.map((e) => ` · ${e.source.toUpperCase()} ${e.external_id}`).join("")}
              </span>
            </p>
          )}
        </div>
        <div className="row">
          {m && can("privacy.disclosure") && (
            <button
              className="btn"
              type="button"
              onClick={() => downloadUrl(`/privacy/disclosure/${m.id}`)}
              title="Auskunft nach Art. 15 DSGVO als PDF; der Abruf wird protokolliert"
            >
              Auskunft (PDF)
            </button>
          )}
          {m && meta.data?.can_archive && !m.anonymized_at && (
            <button className="btn" type="button" onClick={() => setArchiveOpen(true)}>
              {m.archived_at ? "Wiederherstellen" : "Archivieren"}
            </button>
          )}
        </div>
      </div>
      {m?.anonymized_at && (
        <Alert kind="info">
          Anonymisiert am {formatDateTime(m.anonymized_at)} nach dem Löschkonzept: Name, Anschrift, Kontakt-
          und Bankdaten sind entfernt. Nummer, Mitgliedszeitraum und Funktionen bleiben ohne Personenbezug.
          Der Eintrag lässt sich nicht wiederherstellen.
        </Alert>
      )}
      {m?.archived_at && !m.anonymized_at && (
        <Alert kind="warn">
          Archiviert am {formatDateTime(m.archived_at)}: {m.archive_reason}. Archivierte Einträge sind
          schreibgeschützt.
        </Alert>
      )}

      {m && !m.anonymized_at && (
        <MinorGuardianHint
          contactId={m.id}
          kind={m.kind}
          birthDate={m.birth_date}
          onOpen={() => setTab("familie")}
        />
      )}

      <nav className="tabs" aria-label="Bereiche">
        {TABS.filter(
          ([k]) =>
            !(
              isNew &&
              (k === "historie" ||
                k === "beitraege" ||
                k === "funktionen" ||
                k === "gruppen" ||
                k === "familie" ||
                k === "ehrungen" ||
                k === "bank" ||
                k === "kommunikation")
            ) && !(k === "beitraege" && !can("contributions.read")),
        ).map(([k, label]) => (
          <button
            key={k}
            type="button"
            className={tab === k ? "active" : undefined}
            aria-current={tab === k ? "page" : undefined}
            onClick={() => setTab(k)}
          >
            {label}
          </button>
        ))}
      </nav>

      {tab === "historie" && m ? (
        <History id={m.id} />
      ) : tab === "funktionen" && m ? (
        <ContactFunctions contactId={m.id} meta={meta.data} readOnly={!!m.archived_at} />
      ) : tab === "gruppen" && m ? (
        <ContactGroups contactId={m.id} meta={meta.data} readOnly={!!m.archived_at} />
      ) : tab === "familie" && m ? (
        <>
          <ContactHousehold
            contactId={m.id}
            contactLabel={fullName(m)}
            meta={meta.data}
            readOnly={!!m.archived_at}
          />
          <ContactGuardians contactId={m.id} meta={meta.data} readOnly={!!m.archived_at} />
        </>
      ) : tab === "ehrungen" && m ? (
        <ContactHonors contactId={m.id} meta={meta.data} readOnly={!!m.archived_at} />
      ) : tab === "bank" && m ? (
        <>
          <BankAccounts contactId={m.id} meta={meta.data} readOnly={!!m.archived_at} />
          <Mandates contactId={m.id} meta={meta.data} readOnly={!!m.archived_at} />
        </>
      ) : tab === "kommunikation" && m ? (
        <Communication contactId={m.id} readOnly={!!m.archived_at} />
      ) : tab === "beitraege" && m ? (
        <>
          <MemberContributions contactId={m.id} archived={!!m.archived_at} />
          <MemberInvoices contactId={m.id} />
        </>
      ) : (
        <form className="card" onSubmit={submit} noValidate>
          <ErrorAlert error={save.error} />
          {save.isSuccess && !save.isPending && <Alert kind="ok">Gespeichert.</Alert>}

          <div hidden={tab !== "stamm"}>
            <div className="grid-3">
              <SelectField
                label="Art"
                disabled={readOnly}
                value={form.kind}
                onChange={(v) => setForm({ ...form, kind: v as Kind })}
                options={[
                  { value: "person", label: "Person" },
                  { value: "organization", label: "Organisation/Firma" },
                ]}
              />
              <SelectField
                label="Mitgliedschaft"
                disabled={readOnly}
                value={form.is_member ? "1" : "0"}
                onChange={(v) => setForm({ ...form, is_member: v === "1" })}
                options={[
                  { value: "1", label: "Mitglied" },
                  { value: "0", label: "Kontakt ohne Mitgliedschaft" },
                ]}
              />
              {input("number", "Nummer", {
                disabled: form.assign_number,
                hint: "Eindeutig; einmal vergebene Nummern werden nicht wiederverwendet.",
              })}
            </div>
            {meta.data?.number_auto && !readOnly && !form.number && (
              <label className="check">
                <input
                  type="checkbox"
                  checked={form.assign_number}
                  onChange={(e) => setForm({ ...form, assign_number: e.target.checked })}
                />
                <span>Nummer automatisch aus dem Nummernkreis vergeben</span>
              </label>
            )}
            <div className="grid-3">
              {input("salutation", "Anrede")}
              {input("title", "Titel")}
              {input("first_name", "Vorname")}
              {input("last_name", form.kind === "organization" ? "Name der Organisation" : "Nachname", {
                required: true,
              })}
              {input("name_addition", "Zusatz")}
              {input("debtor_number", "Debitorennummer")}
            </div>
            <h2 className="h4">Anschrift</h2>
            <div className="grid-3">
              {input("street", "Straße und Hausnummer")}
              {input("postal_code", "PLZ", { inputMode: "numeric" })}
              {input("city", "Ort")}
              {input("district", "Ortsteil", { hint: "z. B. „OT Neudorf“; erscheint hinter dem Ort." })}
              {input("country", "Land")}
            </div>
            <h2 className="h4">Kommunikation</h2>
            <div className="grid-3">
              {input("phone1", "Telefon 1", { type: "tel" })}
              {input("phone2", "Telefon 2", { type: "tel" })}
              {input("mobile", "Mobiltelefon", { type: "tel" })}
              {input("fax", "Fax", { type: "tel" })}
              {input("email", "E-Mail", { type: "email" })}
              {input("website", "Webseite")}
            </div>
            <h2 className="h4">E-Rechnung</h2>
            <p className="muted small">
              Vorgabe für Rechnungen über Erlöse an diesen Kontakt, z. B. an Unternehmen oder Behörden.
              „Vorgabe des Vereins“ übernimmt das Standardformat aus den Abrechnungseinstellungen
              (voreingestellt ZUGFeRD); für Privatpersonen „Keine E-Rechnung“ wählen. Beitragsrechnungen
              erhalten nie eine E-Rechnung.
            </p>
            <div className="grid-3">
              <SelectField
                label="Format"
                disabled={readOnly}
                value={form.einvoice_format}
                error={err("einvoice_format")}
                onChange={(v) => setForm({ ...form, einvoice_format: v })}
                options={[
                  { value: "default", label: "Vorgabe des Vereins" },
                  { value: "", label: "Keine E-Rechnung" },
                  { value: "xrechnung", label: "XRechnung (XML-Datei)" },
                  { value: "zugferd", label: "ZUGFeRD (XML im PDF)" },
                ]}
              />
              {input("einvoice_buyer_reference", "Käuferreferenz / Leitweg-ID", {
                hint: "Bei XRechnung Pflicht; bei Behörden die Leitweg-ID.",
              })}
              {input("einvoice_email", "E-Mail für E-Rechnungen", {
                type: "email",
                hint: "Leer = allgemeine E-Mail-Adresse.",
              })}
            </div>
            <div className="grid-3">
              {input("birth_date", "Geburtsdatum", { type: "date" })}
              <SelectField
                label="Familienstatus"
                disabled={readOnly}
                value={form.marital_status}
                error={err("marital_status")}
                onChange={(v) => setForm({ ...form, marital_status: v })}
                options={[
                  { value: "", label: "–" },
                  ...Object.entries(meta.data?.marital_statuses ?? {}).map(([value, label]) => ({
                    value,
                    label: `${label} (${value})`,
                  })),
                  // Importierter Wert ohne bekannte Bedeutung bleibt sichtbar und erhalten
                  ...(form.marital_status && !(form.marital_status in (meta.data?.marital_statuses ?? {}))
                    ? [{ value: form.marital_status, label: `Unbekannter Wert „${form.marital_status}“` }]
                    : []),
                ]}
              />
            </div>
            {m?.art_raw && <p className="muted small">ART aus WISO (Originalwert): {m.art_raw}</p>}
          </div>

          <div hidden={tab !== "mitgliedschaft"}>
            <div className="grid-3">
              {input("entry_date", "Eintritt", { type: "date" })}
              {input("exit_date", "Austritt", {
                type: "date",
                hint: "Mitglied bis einschließlich dieses Tages.",
              })}
            </div>
            <div className="grid-3">
              {input("active_from", "Aktiv von (WISO AKTIVVON)", { type: "date" })}
              {input("active_to", "Aktiv bis (WISO AKTIVBIS)", { type: "date" })}
            </div>
            <p className="muted small">
              Der Status ergibt sich aus Eintritt, Austritt und Archivierung. „Aktiv von/bis“ wird als Datum
              mit Historie geführt und lässt sich in der Mitgliederliste filtern und exportieren; auf den
              Status wirkt es nicht.
            </p>
            <TextArea
              label="Notizen"
              value={form.notes}
              onChange={(v) => setForm({ ...form, notes: v })}
              rows={4}
              maxLength={20000}
              error={err("notes")}
            />
          </div>

          <div hidden={tab !== "ansprechpartner"}>
            <ContactPersons
              persons={form.contact_persons}
              readOnly={readOnly}
              error={err("contact_persons")}
              fieldErr={err}
              onChange={(contact_persons) => setForm({ ...form, contact_persons })}
            />
          </div>

          <div hidden={tab !== "zusatz"}>
            <CustomFields
              defs={meta.data?.custom_fields ?? []}
              values={form.custom_values}
              readOnly={readOnly}
              fieldErr={err}
              onChange={(custom_values) => setForm({ ...form, custom_values })}
            />
          </div>

          {!readOnly && (
            <div className="row" style={{ marginTop: 16 }}>
              <button className="btn primary" type="submit" disabled={save.isPending}>
                {isNew ? "Anlegen" : "Speichern"}
              </button>
              <Link className="btn" to="/mitglieder">
                Abbrechen
              </Link>
            </div>
          )}
        </form>
      )}
      {m && <ArchiveDialog member={m} open={archiveOpen} onClose={() => setArchiveOpen(false)} />}
    </>
  );
}

function ContactPersons({
  persons,
  readOnly,
  error,
  fieldErr,
  onChange,
}: {
  persons: PersonForm[];
  readOnly: boolean;
  error?: string;
  fieldErr: (n: string) => string | undefined;
  onChange: (p: PersonForm[]) => void;
}) {
  const update = (i: number, patch: Partial<PersonForm>) =>
    onChange(
      persons.map((p, j) =>
        j === i ? { ...p, ...patch } : patch.is_primary ? { ...p, is_primary: false } : p,
      ),
    );
  return (
    <>
      {error && <Alert kind="error">{error}</Alert>}
      {persons.length === 0 && <p className="muted">Keine Ansprechpartner erfasst.</p>}
      {persons.map((p, i) => (
        <fieldset key={i} className="subform">
          <legend>
            Ansprechpartner {i + 1}
            {p.is_primary ? " (primär)" : ""}
          </legend>
          <div className="grid-3">
            {PERSON_FIELDS.map(([k, label]) => (
              <Field
                key={k}
                label={label}
                value={p[k]}
                readOnly={readOnly}
                type={
                  k === "email"
                    ? "email"
                    : k.startsWith("phone") || k === "mobile" || k === "fax"
                      ? "tel"
                      : "text"
                }
                error={fieldErr(`contact_persons.${i}.${k}`)}
                onChange={(e) => update(i, { [k]: e.target.value })}
              />
            ))}
          </div>
          {!readOnly && (
            <div className="row">
              <label className="check">
                <input
                  type="radio"
                  name="primary-person"
                  checked={p.is_primary}
                  onChange={() => update(i, { is_primary: true })}
                />
                <span>Primärer Ansprechpartner</span>
              </label>
              <button
                className="btn"
                type="button"
                onClick={() => onChange(persons.filter((_, j) => j !== i))}
              >
                Entfernen
              </button>
            </div>
          )}
        </fieldset>
      ))}
      {!readOnly && (
        <button className="btn" type="button" onClick={() => onChange([...persons, emptyPerson()])}>
          Ansprechpartner hinzufügen
        </button>
      )}
    </>
  );
}

function CustomFields({
  defs,
  values,
  readOnly,
  fieldErr,
  onChange,
}: {
  defs: CustomFieldMeta[];
  values: Record<string, string>;
  readOnly: boolean;
  fieldErr: (n: string) => string | undefined;
  onChange: (v: Record<string, string>) => void;
}) {
  // Angezeigt werden festgelegte Felder und Felder mit Wert (z. B. aus dem Import ohne Festlegung)
  const shown = defs.filter((d) => d.active || (values[String(d.slot)] ?? "") !== "");
  if (shown.length === 0)
    return (
      <p className="muted">
        Es sind keine Zusatzfelder festgelegt. Die Systemadministration legt sie unter sys →
        Vereinseinstellungen fest.
      </p>
    );
  const set = (slot: number, v: string) => onChange({ ...values, [String(slot)]: v });
  return (
    <div className="grid-2">
      {shown.map((d) => {
        const v = values[String(d.slot)] ?? "";
        const label = `${d.label}${d.required ? " *" : ""}`;
        const error = fieldErr(`custom_values.${d.slot}`);
        const hint = !d.active
          ? `INDIVIDUELL${d.slot} – nicht festgelegt, Originalwert`
          : `INDIVIDUELL${d.slot}`;
        if (d.active && d.field_type === "choice")
          return (
            <SelectField
              key={d.slot}
              label={label}
              value={v}
              disabled={readOnly}
              hint={
                d.choices.includes(v) || v === "" ? hint : `${hint}; bisheriger Wert „${v}“ ist keine Auswahl`
              }
              error={error}
              onChange={(x) => set(d.slot, x)}
              options={[
                { value: "", label: "–" },
                ...[...new Set([...d.choices, ...(v ? [v] : [])])].map((c) => ({ value: c, label: c })),
              ]}
            />
          );
        if (d.active && d.field_type === "bool")
          return (
            <SelectField
              key={d.slot}
              label={label}
              value={v}
              disabled={readOnly}
              hint={hint}
              error={error}
              onChange={(x) => set(d.slot, x)}
              options={[
                { value: "", label: "–" },
                { value: "Ja", label: "Ja" },
                { value: "Nein", label: "Nein" },
                ...(v && v !== "Ja" && v !== "Nein" ? [{ value: v, label: v }] : []),
              ]}
            />
          );
        return (
          <Field
            key={d.slot}
            label={label}
            value={v}
            readOnly={readOnly}
            hint={
              d.active && d.field_type === "date"
                ? `${hint}; Format TT.MM.JJJJ`
                : d.active && d.field_type === "number"
                  ? `${hint}; Zahl mit Dezimalkomma`
                  : hint
            }
            error={error}
            onChange={(e) => set(d.slot, e.target.value)}
          />
        );
      })}
    </div>
  );
}

function History({ id }: { id: string }) {
  const q = useQuery({
    queryKey: ["member-history", id],
    queryFn: () => api.get<HistoryEntry[]>(`/members/${id}/history`),
  });
  const show = (field: string, v: string | null) => {
    if (v === null) return "–";
    if (/^\d{4}-\d{2}-\d{2}$/.test(v)) return formatDate(v);
    if (field === "kind") return KIND_LABELS[v as Kind] ?? v;
    return v;
  };
  return (
    <div className="card">
      <p className="muted">
        Änderungen an Mitgliedschaft, Nummer und Archivierung. Weitere Änderungen stehen im Audit-Protokoll.
      </p>
      <ErrorAlert error={q.error} />
      {q.isLoading ? (
        <Loading />
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Zeitpunkt</th>
                <th>Angabe</th>
                <th>Vorher</th>
                <th>Nachher</th>
                <th>Durch</th>
                <th>Begründung</th>
              </tr>
            </thead>
            <tbody>
              {q.data?.map((h, i) => (
                <tr key={i}>
                  <td>{formatDateTime(h.changed_at)}</td>
                  <td>{HISTORY_FIELDS[h.field] ?? h.field}</td>
                  <td>{show(h.field, h.old_value)}</td>
                  <td>{show(h.field, h.new_value)}</td>
                  <td>{h.from_import ? "Import" : (h.changed_by ?? "–")}</td>
                  <td>{h.reason ?? ""}</td>
                </tr>
              ))}
              {q.data?.length === 0 && (
                <tr>
                  <td colSpan={6} className="muted">
                    Keine Einträge.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function ArchiveDialog({
  member,
  open,
  onClose,
}: {
  member: MemberDetail;
  open: boolean;
  onClose: () => void;
}) {
  const qc = useQueryClient();
  const [reason, setReason] = useState("");
  const restoring = !!member.archived_at;
  const action = useAction(
    () =>
      api.post<MemberDetail>(`/members/${member.id}/${restoring ? "restore" : "archive"}`, {
        version: member.version,
        reason,
      }),
    [["members"]],
  );
  async function submit(e: FormEvent) {
    e.preventDefault();
    const saved = await action.mutateAsync(undefined).catch(() => null);
    if (saved) {
      qc.setQueryData(["member", member.id], saved);
      qc.invalidateQueries({ queryKey: ["member-history", member.id] });
      setReason("");
      onClose();
    }
  }
  return (
    <Dialog
      open={open}
      title={restoring ? "Wiederherstellen" : "Archivieren"}
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button
            className="btn primary"
            type="submit"
            form="archive-form"
            disabled={reason.trim().length < 3}
          >
            {restoring ? "Wiederherstellen" : "Archivieren"}
          </button>
        </>
      }
    >
      <form id="archive-form" onSubmit={submit}>
        <p className="muted">
          {restoring
            ? "Der Eintrag wird wieder bearbeitbar."
            : "Archivierte Einträge bleiben erhalten, erscheinen nicht mehr in der Standardliste und sind schreibgeschützt. Es wird nichts gelöscht."}
        </p>
        <ErrorAlert error={action.error} />
        <TextArea label="Begründung" value={reason} onChange={setReason} required maxLength={500} />
      </form>
    </Dialog>
  );
}
