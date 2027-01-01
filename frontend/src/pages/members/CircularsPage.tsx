import { useQuery } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api } from "../../api/client";
import {
  CHANNEL_LABELS,
  CIRCULARS,
  CIRCULARS_INVALIDATE,
  filterFromSearch,
  filterSummary,
  filterToSearch,
  KIND_LABELS,
  reachedCount,
  STATUS_LABELS,
  statusBadge,
  type Circular,
  type CircularInput,
  type CircularKind,
  type CircularListItem,
  type DistributionList,
  type Filter,
  type Preview,
  type Recipient,
} from "../../api/circulars";
import { useAction } from "../../api/hooks";
import type { MemberList, MemberMeta } from "../../api/members";
import { formatBytes, formatDateTime } from "../../components/format";
import {
  Alert,
  Dialog,
  ErrorAlert,
  Field,
  fieldError,
  Loading,
  SelectField,
  TextArea,
} from "../../components/ui";
import { useMemberFunctions } from "./MemberDetails";
import { useHonorTypes, useMemberGroups } from "./Relations";
import { HelpLink } from "../../components/help/HelpLink";

const LIST_FILTERS = [
  { value: "", label: "Alle" },
  { value: "draft", label: "Entwürfe" },
  { value: "sent", label: "Versendet" },
  { value: "discarded", label: "Verworfen" },
];

const DEFAULT_BODY = "{briefanrede},\n\n\n\nMit freundlichen Grüßen\n{vereinsname}";

function useSummary() {
  const meta = useQuery({ queryKey: ["member-meta"], queryFn: () => api.get<MemberMeta>("/members/meta") });
  const functions = useMemberFunctions();
  const groups = useMemberGroups();
  const honorTypes = useHonorTypes();
  return (f: Filter) =>
    filterSummary(
      f,
      (meta.data?.statuses ?? {}) as Record<string, string>,
      (id) => functions.data?.find((fn) => fn.id === id)?.name ?? "unbekannt",
      {
        group: (id) => groups.data?.find((g) => g.id === id)?.path ?? "unbekannt",
        honor: (id) => honorTypes.data?.find((t) => t.id === id)?.name ?? "unbekannt",
      },
    );
}

/** Neuen Entwurf anlegen und öffnen: aus der Mitgliederliste (Filter) oder für einen Verteiler. */
function useCreate() {
  const navigate = useNavigate();
  const create = useAction(
    (body: CircularInput) => api.post<Circular>(CIRCULARS, body),
    CIRCULARS_INVALIDATE,
  );
  return {
    create,
    start: (source: { filter?: Filter; distribution_list_id?: string | null }) =>
      create.mutate(
        {
          kind: "notice",
          subject: "",
          body: DEFAULT_BODY,
          greeting: "formal",
          one_letter_per_household: false,
          filter: source.filter ?? { scope: ["members"] },
          distribution_list_id: source.distribution_list_id ?? null,
          added_ids: [],
          removed_ids: [],
        } as CircularInput,
        { onSuccess: (c) => navigate(`/mitglieder/rundschreiben/${c.id}`) },
      ),
  };
}

/** Mitglieder → Rundschreiben (0.7.4, V-M-05): Vereinsmitteilungen und Newsletter, Verteiler. */
export function CircularsPage() {
  const [sp] = useSearchParams();
  const [filter, setFilter] = useState("");
  const q = useQuery({
    queryKey: ["circulars", filter],
    queryFn: () => api.get<CircularListItem[]>(`${CIRCULARS}${filter ? `?status=${filter}` : ""}`),
  });
  const { create, start } = useCreate();
  const fromList = sp.get("neu") === "1";
  return (
    <div className="page">
      <div className="page-title">
        <h1>Rundschreiben</h1>
        <HelpLink />
      </div>
      <p className="muted">
        Ein Rundschreiben geht per E-Mail an alle Empfänger mit gültiger Adresse; wer keine hat oder Post
        wünscht, erhält einen Brief auf Ihrem Briefpapier (Serienbrief). Eine Vereinsmitteilung geht nur an
        Mitglieder, ein Newsletter nur an Kontakte mit eingetragener Einwilligung. Wer widersprochen hat,
        erhält keine Rundschreiben.
      </p>
      {fromList && (
        <Alert>
          Neues Rundschreiben an die Auswahl der Mitgliederliste:{" "}
          <button
            className="btn primary"
            type="button"
            disabled={create.isPending}
            onClick={() => start({ filter: filterFromSearch(sp) })}
          >
            Entwurf anlegen
          </button>
        </Alert>
      )}
      <div className="toolbar">
        <SelectField label="Anzeigen" value={filter} onChange={setFilter} options={LIST_FILTERS} />
        <button className="btn primary" type="button" disabled={create.isPending} onClick={() => start({})}>
          Neues Rundschreiben
        </button>
      </div>
      <ErrorAlert error={create.error} />
      {q.isLoading && <Loading />}
      {q.error && <ErrorAlert error={q.error} />}
      {q.data && (
        <section className="card" aria-labelledby="circ-head">
          <h2 id="circ-head">{q.data.length === 1 ? "1 Rundschreiben" : `${q.data.length} Rundschreiben`}</h2>
          {q.data.length === 0 ? (
            <p className="muted">Keine Rundschreiben.</p>
          ) : (
            <table className="table compact" aria-labelledby="circ-head">
              <thead>
                <tr>
                  <th>Nummer</th>
                  <th>Betreff</th>
                  <th>Art</th>
                  <th>Stand</th>
                  <th className="num">E-Mail</th>
                  <th className="num">Brief</th>
                  <th>Versendet</th>
                </tr>
              </thead>
              <tbody>
                {q.data.map((c) => (
                  <tr key={c.id}>
                    <td>
                      <Link to={`/mitglieder/rundschreiben/${c.id}`}>{c.number ?? "Entwurf"}</Link>
                    </td>
                    <td>{c.subject || <span className="muted">(ohne Betreff)</span>}</td>
                    <td>{KIND_LABELS[c.kind]}</td>
                    <td>
                      <span className={statusBadge(c.status)}>{STATUS_LABELS[c.status]}</span>
                      {c.purged_at && <span className="muted small"> gelöscht</span>}
                    </td>
                    <td className="num">{c.status === "sent" ? c.email_count : ""}</td>
                    <td className="num">{c.status === "sent" ? c.post_count : ""}</td>
                    <td>
                      {formatDateTime(c.sent_at)}
                      {c.sent_by_name && <span className="muted small"> ({c.sent_by_name})</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      )}
      <DistributionLists onStart={(id) => start({ distribution_list_id: id })} />
    </div>
  );
}

function DistributionLists({ onStart }: { onStart: (id: string) => void }) {
  const q = useQuery({
    queryKey: ["distribution-lists"],
    queryFn: () => api.get<DistributionList[]>(`${CIRCULARS}/lists`),
  });
  const summary = useSummary();
  const [edit, setEdit] = useState<DistributionList | null>(null);
  const [del, setDel] = useState<DistributionList | null>(null);
  const remove = useAction((id: string) => api.del(`${CIRCULARS}/lists/${id}`), CIRCULARS_INVALIDATE);
  return (
    <section className="card" aria-labelledby="dl-head">
      <h2 id="dl-head">Verteiler</h2>
      <p className="muted small">
        Ein Verteiler speichert einen Filter der Mitgliederliste (z. B. „Vorstand“ über die Funktion) und wird
        bei jedem Rundschreiben neu ausgewertet. Neue Verteiler legen Sie in der Mitgliederliste über „Als
        Verteiler speichern“ an.
      </p>
      {q.error && <ErrorAlert error={q.error} />}
      {q.data && q.data.length === 0 && <p className="muted">Noch keine Verteiler.</p>}
      {q.data && q.data.length > 0 && (
        <table className="table compact" aria-labelledby="dl-head">
          <thead>
            <tr>
              <th>Name</th>
              <th>Auswahl</th>
              <th className="num">Kontakte</th>
              <th>Aktionen</th>
            </tr>
          </thead>
          <tbody>
            {q.data.map((d) => (
              <tr key={d.id}>
                <td>
                  <strong>{d.name}</strong>
                  {d.description && <div className="muted small">{d.description}</div>}
                </td>
                <td>
                  <Link to={`/mitglieder?${filterToSearch(d.filter)}`}>{summary(d.filter)}</Link>
                </td>
                <td className="num">{d.count ?? ""}</td>
                <td>
                  <div className="row">
                    <button className="btn" type="button" onClick={() => onStart(d.id)}>
                      Rundschreiben
                    </button>
                    <button className="btn" type="button" onClick={() => setEdit(d)}>
                      Bearbeiten
                    </button>
                    <button className="btn danger" type="button" onClick={() => setDel(d)}>
                      Löschen
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {edit && <ListDialog list={edit} filter={edit.filter} onClose={() => setEdit(null)} />}
      <Dialog
        open={del !== null}
        title="Verteiler löschen"
        onClose={() => setDel(null)}
        footer={
          <>
            <button className="btn" type="button" onClick={() => setDel(null)}>
              Abbrechen
            </button>
            <button
              className="btn danger"
              type="button"
              disabled={remove.isPending}
              onClick={() => del && remove.mutate(del.id, { onSuccess: () => setDel(null) })}
            >
              Löschen
            </button>
          </>
        }
      >
        <p>
          Verteiler „{del?.name}“ löschen? Versendete Rundschreiben behalten den Namen; offene Entwürfe
          übernehmen den Filter des Verteilers.
        </p>
        <ErrorAlert error={remove.error} />
      </Dialog>
    </section>
  );
}

/** Verteiler anlegen (aus der Mitgliederliste) oder Name und Beschreibung ändern. */
export function ListDialog({
  list,
  filter,
  onClose,
}: {
  list: DistributionList | null;
  filter: Filter;
  onClose: () => void;
}) {
  const [name, setName] = useState(list?.name ?? "");
  const [description, setDescription] = useState(list?.description ?? "");
  const summary = useSummary();
  const save = useAction(
    () =>
      list
        ? api.put<DistributionList>(`${CIRCULARS}/lists/${list.id}`, {
            name,
            description,
            filter,
            version: list.version,
          })
        : api.post<DistributionList>(`${CIRCULARS}/lists`, { name, description, filter }),
    CIRCULARS_INVALIDATE,
  );
  const [saved, setSaved] = useState<DistributionList | null>(null);
  function submit(e: FormEvent) {
    e.preventDefault();
    save.mutate(undefined, { onSuccess: (d) => (list ? onClose() : setSaved(d)) });
  }
  return (
    <Dialog
      open
      title={list ? "Verteiler bearbeiten" : "Als Verteiler speichern"}
      onClose={onClose}
      footer={
        saved ? (
          <button className="btn primary" type="button" onClick={onClose}>
            Schließen
          </button>
        ) : (
          <>
            <button className="btn" type="button" onClick={onClose}>
              Abbrechen
            </button>
            <button className="btn primary" type="submit" form="dl-form" disabled={save.isPending}>
              Speichern
            </button>
          </>
        )
      }
    >
      {saved ? (
        <Alert kind="ok">
          Verteiler „{saved.name}“ gespeichert ({saved.count ?? 0} Kontakte). Sie finden ihn unter{" "}
          <Link to="/mitglieder/rundschreiben">Mitglieder → Rundschreiben</Link>.
        </Alert>
      ) : (
        <form id="dl-form" onSubmit={submit}>
          <p className="muted small">Auswahl: {summary(filter)}</p>
          <Field
            label="Name"
            value={name}
            required
            maxLength={200}
            onChange={(e) => setName(e.target.value)}
            error={fieldError(save.error, "name")}
          />
          <Field
            label="Beschreibung (optional)"
            value={description}
            maxLength={500}
            onChange={(e) => setDescription(e.target.value)}
          />
          <ErrorAlert error={save.error} />
        </form>
      )}
    </Dialog>
  );
}

function toInput(c: Circular): CircularInput {
  return {
    kind: c.kind,
    subject: c.subject,
    body: c.body,
    greeting: c.greeting,
    one_letter_per_household: c.one_letter_per_household,
    distribution_list_id: c.distribution_list_id,
    filter: c.filter,
    added_ids: c.added.map((a) => a.id),
    removed_ids: c.removed.map((a) => a.id),
    version: c.version,
  };
}

export function CircularPage() {
  const { id = "" } = useParams();
  const q = useQuery({ queryKey: ["circular", id], queryFn: () => api.get<Circular>(`${CIRCULARS}/${id}`) });
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <ErrorAlert error={q.error} />;
  const c = q.data;
  return <CircularView c={c} />;
}

function CircularView({ c }: { c: Circular }) {
  // Meldungen hier halten: der Entwurf wird nach jeder Änderung mit key={version} neu aufgebaut
  const [notice, setNotice] = useState<string | null>(null);
  return (
    <div className="page">
      <p>
        <Link to="/mitglieder/rundschreiben">← Alle Rundschreiben</Link>
      </p>
      <div className="page-title">
        <h1>
          {c.number ? `Rundschreiben ${c.number}` : "Rundschreiben (Entwurf)"}{" "}
          <span className={statusBadge(c.status)}>{STATUS_LABELS[c.status]}</span>
        </h1>
        <HelpLink />
      </div>
      {notice && <Alert kind="ok">{notice}</Alert>}
      {c.status === "draft" ? <DraftView key={c.version} c={c} onNotice={setNotice} /> : <SentView c={c} />}
    </div>
  );
}

function DraftView({ c, onNotice }: { c: Circular; onNotice: (n: string | null) => void }) {
  const navigate = useNavigate();
  const [form, setForm] = useState<CircularInput>(() => toInput(c));
  const [dirty, setDirty] = useState(false);
  const [dlg, setDlg] = useState<"send" | "discard" | null>(null);
  const [reason, setReason] = useState("");
  const [checked, setChecked] = useState(false);
  const summary = useSummary();
  const lists = useQuery({
    queryKey: ["distribution-lists"],
    queryFn: () => api.get<DistributionList[]>(`${CIRCULARS}/lists`),
  });
  const preview = useQuery({
    queryKey: ["circular-preview", c.id, c.version],
    queryFn: () => api.get<Preview>(`${CIRCULARS}/${c.id}/preview`),
  });
  const save = useAction(
    (body: CircularInput) => api.put<Circular>(`${CIRCULARS}/${c.id}`, body),
    CIRCULARS_INVALIDATE,
  );
  const upload = useAction(
    (fd: FormData) => api.post<Circular>(`${CIRCULARS}/${c.id}/attachments`, fd),
    CIRCULARS_INVALIDATE,
  );
  const removeAtt = useAction(
    (attId: string) => api.del<Circular>(`${CIRCULARS}/${c.id}/attachments/${attId}`),
    CIRCULARS_INVALIDATE,
  );
  const test = useAction(
    () => api.post<{ to_address: string }>(`${CIRCULARS}/${c.id}/test`),
    CIRCULARS_INVALIDATE,
  );
  const send = useAction(
    (count: number) =>
      api.post<Circular>(`${CIRCULARS}/${c.id}/send`, { version: c.version, confirm_count: count }),
    [...CIRCULARS_INVALIDATE, ["members"], ["member"]],
  );
  const discard = useAction(
    () => api.post<Circular>(`${CIRCULARS}/${c.id}/discard`, { version: c.version, reason }),
    CIRCULARS_INVALIDATE,
  );

  function set<K extends keyof CircularInput>(k: K, v: CircularInput[K]) {
    setForm((f) => ({ ...f, [k]: v }));
    setDirty(true);
  }
  function submit(e?: FormEvent, override?: Partial<CircularInput>) {
    e?.preventDefault();
    onNotice(null);
    save.mutate({ ...form, ...override, version: c.version });
  }
  const pv = preview.data;
  const reached = pv ? reachedCount(pv) : 0;
  const sendable = !dirty && pv && pv.problems.length === 0 && reached > 0 && form.subject.trim() !== "";
  const removed = new Set(form.removed_ids);

  return (
    <>
      <form className="card" onSubmit={submit} aria-labelledby="ed-head">
        <h2 id="ed-head">Inhalt</h2>
        <div className="grid grid-2">
          <SelectField
            label="Art"
            value={form.kind}
            onChange={(v) => set("kind", v as CircularKind)}
            options={[
              { value: "notice", label: "Vereinsmitteilung (nur an Mitglieder)" },
              { value: "newsletter", label: "Newsletter/Werbung (nur mit Einwilligung)" },
            ]}
          />
          <SelectField
            label="Anrede"
            value={form.greeting}
            onChange={(v) => set("greeting", v as "formal" | "personal")}
            options={[
              { value: "formal", label: "förmlich (Sehr geehrte Frau …)" },
              { value: "personal", label: "persönlich (Liebe Frau …)" },
            ]}
          />
        </div>
        <label className="check">
          <input
            type="checkbox"
            checked={form.one_letter_per_household}
            onChange={(e) => set("one_letter_per_household", e.target.checked)}
          />
          <span>
            Nur ein Brief je Haushalt (an Elternteil bzw. Partner/in; E-Mails gehen weiter an jede Person)
          </span>
        </label>
        <Field
          label="Betreff"
          value={form.subject}
          required
          maxLength={200}
          onChange={(e) => set("subject", e.target.value)}
          error={fieldError(save.error, "subject")}
        />
        <TextArea
          label="Text"
          value={form.body}
          rows={12}
          maxLength={20000}
          onChange={(v) => set("body", v)}
        />
        <details>
          <summary>Platzhalter</summary>
          <ul className="small">
            {Object.entries(c.placeholders).map(([k, v]) => (
              <li key={k}>
                <code>{`{${k}}`}</code> – {v}
              </li>
            ))}
          </ul>
          <p className="muted small">Bankdaten stehen nie in Rundschreiben.</p>
        </details>
        <h3>Empfänger</h3>
        <SelectField
          label="Auswahl"
          value={form.distribution_list_id ?? ""}
          onChange={(v) => set("distribution_list_id", v || null)}
          options={[
            { value: "", label: "Filter der Mitgliederliste" },
            ...(lists.data ?? []).map((d) => ({ value: d.id, label: `Verteiler: ${d.name}` })),
          ]}
        />
        {!form.distribution_list_id && (
          <p className="small">
            {summary(form.filter)} –{" "}
            <Link to={`/mitglieder?${filterToSearch(form.filter)}`}>in der Mitgliederliste ansehen</Link>.
            Eine andere Auswahl übernehmen Sie in der Mitgliederliste mit „Rundschreiben“.
          </p>
        )}
        <AddContact
          onAdd={(id) => !form.added_ids.includes(id) && set("added_ids", [...form.added_ids, id])}
        />
        {c.added.length > 0 && (
          <p className="small">Einzeln hinzugefügt: {c.added.map((a) => a.name).join(", ")}</p>
        )}
        <ErrorAlert error={save.error} />
        <div className="row">
          <button className="btn primary" type="submit" disabled={save.isPending || !dirty}>
            Speichern
          </button>
          {dirty && (
            <span className="muted small">
              Ungespeicherte Änderungen – Vorschau und Versand erst nach dem Speichern.
            </span>
          )}
        </div>
      </form>

      <section className="card" aria-labelledby="att-head">
        <h2 id="att-head">Anhänge</h2>
        <p className="muted small">
          Bis zu 5 PDF-Dateien, zusammen höchstens 10 MB. Im Serienbrief folgen sie jedem Brief.
        </p>
        {c.attachments.length > 0 && (
          <ul>
            {c.attachments.map((a) => (
              <li key={a.id}>
                <a
                  href={`/api/internal/v1${CIRCULARS}/${c.id}/attachments/${a.id}`}
                  target="_blank"
                  rel="noreferrer"
                >
                  {a.filename}
                </a>{" "}
                <span className="muted small">({formatBytes(a.size)})</span>{" "}
                <button className="btn small" type="button" onClick={() => removeAtt.mutate(a.id)}>
                  Entfernen
                </button>
              </li>
            ))}
          </ul>
        )}
        {c.attachments.length < 5 && (
          <label className="btn">
            PDF hinzufügen
            <input
              type="file"
              accept="application/pdf,.pdf"
              hidden
              onChange={(e) => {
                const file = e.target.files?.[0];
                e.target.value = "";
                if (!file) return;
                const fd = new FormData();
                fd.append("file", file);
                upload.mutate(fd);
              }}
            />
          </label>
        )}
        <ErrorAlert error={upload.error ?? removeAtt.error} />
      </section>

      <section className="card" aria-labelledby="pv-head">
        <h2 id="pv-head">Vorschau und Versand</h2>
        {preview.isLoading && <Loading />}
        <ErrorAlert error={preview.error} />
        {pv && (
          <>
            <p role="status">
              <strong>{reached}</strong> Empfänger: {pv.email_count} per E-Mail, {pv.post_count} per Brief
              {pv.skipped_count > 0 && `, ${pv.skipped_count} nicht erreicht`}.
            </p>
            {pv.problems.length > 0 && (
              <Alert kind="warn">
                {pv.problems.map((p) => (
                  <div key={p}>{p}</div>
                ))}
              </Alert>
            )}
            <div>
              <p className="muted small">
                {pv.sample_name ? `Text für ${pv.sample_name}` : "Text mit Beispielwerten"} (E-Mail):
              </p>
              <p>
                <strong>{pv.subject}</strong>
              </p>
              <pre className="mail-body">{pv.body}</pre>
            </div>
            <ErrorAlert error={test.error ?? send.error} />
            <div className="row">
              <button
                className="btn"
                type="button"
                disabled={test.isPending || dirty || pv.problems.length > 0}
                onClick={() =>
                  test.mutate(undefined, {
                    onSuccess: (r) => onNotice(`Testmail an ${r.to_address} in den Versand gestellt.`),
                  })
                }
              >
                Testmail an mich
              </button>
              <button
                className="btn primary"
                type="button"
                disabled={!sendable}
                onClick={() => {
                  setChecked(false);
                  setDlg("send");
                }}
              >
                Versenden …
              </button>
              <button className="btn danger" type="button" onClick={() => setDlg("discard")}>
                Verwerfen …
              </button>
            </div>
            {c.test_sent_at && (
              <p className="muted small">Letzte Testmail: {formatDateTime(c.test_sent_at)}</p>
            )}
            <details open={pv.recipients.length <= 50}>
              <summary>Empfängerliste ({pv.recipients.length})</summary>
              <table className="table compact">
                <thead>
                  <tr>
                    <th>Name</th>
                    <th>Nr.</th>
                    <th>Weg</th>
                    <th>Aktion</th>
                  </tr>
                </thead>
                <tbody>
                  {pv.recipients.map((p) => (
                    <tr key={p.contact_id}>
                      <td>
                        <Link to={`/mitglieder/${p.contact_id}`}>{p.name}</Link>
                      </td>
                      <td>{p.number ?? ""}</td>
                      <td>
                        {CHANNEL_LABELS[p.channel]}
                        {p.email && <span className="muted small"> {p.email}</span>}
                        {p.reason && <span className="muted small"> – {p.reason}</span>}
                      </td>
                      <td>
                        <button
                          className="btn small"
                          type="button"
                          disabled={save.isPending || dirty}
                          onClick={() =>
                            submit(undefined, {
                              removed_ids: [...form.removed_ids, p.contact_id],
                              added_ids: form.added_ids.filter((a) => a !== p.contact_id),
                            })
                          }
                        >
                          Entfernen
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </details>
            {c.removed.length > 0 && (
              <p className="small">
                Entfernt:{" "}
                {c.removed.map((r, i) => (
                  <span key={r.id}>
                    {i > 0 && ", "}
                    {r.name}{" "}
                    <button
                      className="btn small"
                      type="button"
                      disabled={save.isPending || dirty || !removed.has(r.id)}
                      onClick={() =>
                        submit(undefined, { removed_ids: form.removed_ids.filter((x) => x !== r.id) })
                      }
                    >
                      wieder aufnehmen
                    </button>
                  </span>
                ))}
              </p>
            )}
          </>
        )}
      </section>

      <Dialog
        open={dlg === "send"}
        title="Rundschreiben versenden"
        onClose={() => setDlg(null)}
        footer={
          <>
            <button className="btn" type="button" onClick={() => setDlg(null)}>
              Abbrechen
            </button>
            <button
              className="btn primary"
              type="button"
              disabled={!checked || send.isPending}
              onClick={() =>
                send.mutate(reached, {
                  onSuccess: (r) => {
                    setDlg(null);
                    onNotice(
                      `Versendet als ${r.number}: ${r.email_count} E-Mails in den Versand gestellt, ${r.post_count} Briefe zum Drucken.`,
                    );
                  },
                })
              }
            >
              An {reached} Empfänger versenden
            </button>
          </>
        }
      >
        <p>
          „{form.subject}“ geht an <strong>{reached}</strong> Empfänger: {pv?.email_count ?? 0} per E-Mail,{" "}
          {pv?.post_count ?? 0} per Brief (Serienbrief zum Ausdrucken). Der Versand lässt sich nicht
          zurücknehmen.
        </p>
        {!c.test_sent_at && (
          <Alert kind="warn">Sie haben noch keine Testmail an sich selbst geschickt.</Alert>
        )}
        <label className="check">
          <input type="checkbox" checked={checked} onChange={(e) => setChecked(e.target.checked)} /> Ich habe
          Text, Anhänge und Empfänger geprüft.
        </label>
        <ErrorAlert error={send.error} />
      </Dialog>
      <Dialog
        open={dlg === "discard"}
        title="Entwurf verwerfen"
        onClose={() => setDlg(null)}
        footer={
          <>
            <button className="btn" type="button" onClick={() => setDlg(null)}>
              Abbrechen
            </button>
            <button
              className="btn danger"
              type="button"
              disabled={!reason.trim() || discard.isPending}
              onClick={() =>
                discard.mutate(undefined, { onSuccess: () => navigate("/mitglieder/rundschreiben") })
              }
            >
              Verwerfen
            </button>
          </>
        }
      >
        <TextArea label="Grund" value={reason} onChange={setReason} maxLength={500} required />
        <ErrorAlert error={discard.error} />
      </Dialog>
    </>
  );
}

/** Einzelnen Kontakt suchen und zur Auswahl hinzufügen (auch Kontakte außerhalb des Filters). */
function AddContact({ onAdd }: { onAdd: (id: string) => void }) {
  const [term, setTerm] = useState("");
  const [debounced, setDebounced] = useState("");
  useEffect(() => {
    const t = setTimeout(() => setDebounced(term.trim()), 300);
    return () => clearTimeout(t);
  }, [term]);
  const q = useQuery({
    queryKey: ["members", "circular-search", debounced],
    queryFn: () => api.get<MemberList>(`/members?scope=all&page_size=8&q=${encodeURIComponent(debounced)}`),
    enabled: debounced.length >= 2,
  });
  return (
    <div className="field">
      <Field
        label="Einzeln hinzufügen (Suche nach Name oder Nummer)"
        value={term}
        onChange={(e) => setTerm(e.target.value)}
      />
      {q.data && q.data.items.length > 0 && (
        <ul className="small">
          {q.data.items.map((m) => (
            <li key={m.id}>
              {[m.last_name, m.first_name].filter(Boolean).join(", ")} {m.number && `(${m.number})`}{" "}
              <button
                className="btn small"
                type="button"
                onClick={() => {
                  onAdd(m.id);
                  setTerm("");
                }}
              >
                hinzufügen
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function SentView({ c }: { c: Circular }) {
  const recipients = useQuery({
    queryKey: ["circular", c.id, "recipients"],
    queryFn: () => api.get<Recipient[]>(`${CIRCULARS}/${c.id}/recipients`),
    enabled: c.status === "sent",
  });
  const printed = useAction(() => api.post<Circular>(`${CIRCULARS}/${c.id}/printed`), CIRCULARS_INVALIDATE);
  if (c.status === "discarded")
    return (
      <Alert>
        Verworfen am {formatDateTime(c.discarded_at)}: {c.discard_reason}
      </Alert>
    );
  return (
    <>
      <section className="card">
        <p>
          {KIND_LABELS[c.kind]} „{c.subject}“, versendet am {formatDateTime(c.sent_at)}
          {c.sent_by_name ? ` von ${c.sent_by_name}` : ""}: {c.email_count} per E-Mail, {c.post_count} per
          Brief
          {c.skipped_count > 0 && `, ${c.skipped_count} nicht erreicht`}.
          {c.distribution_list_name && ` Verteiler: ${c.distribution_list_name}.`}
        </p>
        {c.purged_at ? (
          <Alert>
            Text, Anhänge und Empfänger wurden am {formatDateTime(c.purged_at)} nach dem Löschkonzept
            gelöscht.
          </Alert>
        ) : (
          <>
            <pre className="mail-body">{c.body}</pre>
            {c.attachments.length > 0 && (
              <p>
                Anhänge:{" "}
                {c.attachments.map((a, i) => (
                  <span key={a.id}>
                    {i > 0 && ", "}
                    <a
                      href={`/api/internal/v1${CIRCULARS}/${c.id}/attachments/${a.id}`}
                      target="_blank"
                      rel="noreferrer"
                    >
                      {a.filename}
                    </a>
                  </span>
                ))}
              </p>
            )}
            {c.post_count > 0 && (
              <div className="row">
                <a className="btn primary" href={`/api/internal/v1${CIRCULARS}/${c.id}/letters.pdf`}>
                  Serienbrief (PDF) herunterladen
                </a>
                {c.printed_at ? (
                  <span className="muted small">Als gedruckt vermerkt am {formatDateTime(c.printed_at)}</span>
                ) : (
                  <button
                    className="btn"
                    type="button"
                    disabled={printed.isPending}
                    onClick={() => printed.mutate(undefined)}
                  >
                    Briefe gedruckt
                  </button>
                )}
              </div>
            )}
            <ErrorAlert error={printed.error} />
          </>
        )}
      </section>
      {recipients.data && recipients.data.length > 0 && (
        <section className="card" aria-labelledby="rec-head">
          <h2 id="rec-head">Empfänger ({recipients.data.length})</h2>
          <table className="table compact" aria-labelledby="rec-head">
            <thead>
              <tr>
                <th>Name</th>
                <th>Nr.</th>
                <th>Weg</th>
                <th>Stand</th>
              </tr>
            </thead>
            <tbody>
              {recipients.data.map((r, i) => (
                <tr key={r.contact_id ?? `anon-${i}`}>
                  <td>{r.contact_id ? <Link to={`/mitglieder/${r.contact_id}`}>{r.name}</Link> : r.name}</td>
                  <td>{r.number ?? ""}</td>
                  <td>
                    {CHANNEL_LABELS[r.channel]}
                    {r.to_address && <span className="muted small"> {r.to_address}</span>}
                  </td>
                  <td>{r.state}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </>
  );
}
