import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import {
  fiscalYearRange,
  type AccountingSettings,
  type PeriodCheck,
  type PeriodList,
  type PeriodLock,
} from "../../api/accounting";
import { api } from "../../api/client";
import { formatEuro } from "../../api/contributions";
import { useAction } from "../../api/hooks";
import { useAuth } from "../../auth/AuthContext";
import { formatDate } from "../../components/format";
import { Alert, Dialog, ErrorAlert, Field, Loading, TextArea, fieldError } from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

const INVALIDATE = [["periods"], ["bookings"], ["booking"]];

/**
 * Finanzen → Periodenabschluss (0.5.1, P-7, V-K-04): frei wählbare Zeiträume abschließen, Jahresabschluss,
 * Wiederöffnen mit Begründung. Ein Zeitraum lässt sich nur abschließen, wenn er vergangen ist und alle Umsätze darin
 * festgeschrieben oder neutral sind. Außerdem der Schalter für das Vier-Augen-Prinzip beim Festschreiben (P-6).
 */
export function PeriodsPage() {
  const { can } = useAuth();
  const list = useQuery({ queryKey: ["periods"], queryFn: () => api.get<PeriodList>("/accounting/periods") });
  const [reopen, setReopen] = useState<PeriodLock | null>(null);
  const startMonth = list.data?.fiscal_year_start_month ?? 1;
  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Periodenabschluss</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Ein abgeschlossener Zeitraum ist gesperrt: Es lassen sich keine Kassenbuchungen, Kontoauszüge,
            Zuordnungen, Korrekturen oder Umbuchungen mit Buchungstag in diesem Zeitraum mehr erfassen. Vor
            dem Export für die Kassenprüfung ist das Geschäftsjahr abzuschließen.
          </p>
        </div>
      </div>
      {can("accounting.close") && <CloseSection startMonth={startMonth} />}
      <section className="card" aria-labelledby="locks-head">
        <h2 id="locks-head">Abgeschlossene Zeiträume</h2>
        <ErrorAlert error={list.error} />
        {list.isLoading ? (
          <Loading />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Zeitraum</th>
                  <th>Art</th>
                  <th>Salden bei Abschluss</th>
                  <th>Abgeschlossen</th>
                  <th>Status</th>
                  <th>Aktionen</th>
                </tr>
              </thead>
              <tbody>
                {(list.data?.items ?? []).map((p) => (
                  <tr key={p.id}>
                    <td>
                      {formatDate(p.date_from)} – {formatDate(p.date_to)}
                      {p.note && <div className="small muted">{p.note}</div>}
                    </td>
                    <td>{p.is_fiscal_year ? "Jahresabschluss" : "Zeitraum"}</td>
                    <td className="small">
                      {p.balances.map((b) => (
                        <div key={b.account_id}>
                          {b.name}: {formatEuro(b.balance)}
                        </div>
                      ))}
                    </td>
                    <td>{formatDate(p.closed_at.slice(0, 10))}</td>
                    <td>
                      {p.reopened_at ? (
                        <>
                          <span className="badge">wieder geöffnet</span>
                          <div className="small muted">
                            am {formatDate(p.reopened_at.slice(0, 10))}: {p.reopen_reason}
                          </div>
                        </>
                      ) : (
                        <span className="badge ok">gesperrt</span>
                      )}
                    </td>
                    <td className="actions">
                      {can("accounting.reopen") && !p.reopened_at && (
                        <button className="btn small" type="button" onClick={() => setReopen(p)}>
                          Wieder öffnen
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
                {list.data?.items.length === 0 && (
                  <tr>
                    <td colSpan={6} className="muted">
                      Noch kein Zeitraum abgeschlossen.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <SettingsSection editable={can("accounting.settings")} />
      {reopen && <ReopenDialog lock={reopen} onClose={() => setReopen(null)} />}
    </>
  );
}

function CloseSection({ startMonth }: { startMonth: number }) {
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [note, setNote] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [year, setYear] = useState("");
  const check = useAction(
    (body: { date_from: string; date_to: string }) =>
      api.post<PeriodCheck>("/accounting/periods/check", body),
    [],
  );
  const close = useAction((body: unknown) => api.post<PeriodLock>("/accounting/periods", body), INVALIDATE);
  const c = check.data;
  const current = c && c.date_from === from && c.date_to === to ? c : null;
  const ready = current && current.open_count === 0 && !current.overlap;

  function fiscal() {
    const y = Number(year);
    if (!Number.isInteger(y) || y < 2000 || y > 2100) return;
    const [f, t] = fiscalYearRange(y, startMonth);
    setFrom(f);
    setTo(t);
    setConfirmed(false);
    check.reset();
  }
  async function submit() {
    const r = await close
      .mutateAsync({ date_from: from, date_to: to, note: note.trim() || null, balances_confirmed: confirmed })
      .catch(() => null);
    if (r) {
      setNote("");
      setConfirmed(false);
      check.reset();
    }
  }

  return (
    <section className="card" aria-labelledby="close-head">
      <h2 id="close-head">Zeitraum abschließen</h2>
      <div className="row">
        <Field
          label="Von"
          type="date"
          value={from}
          onChange={(e) => {
            setFrom(e.target.value);
            setConfirmed(false);
          }}
        />
        <Field
          label="Bis"
          type="date"
          value={to}
          onChange={(e) => {
            setTo(e.target.value);
            setConfirmed(false);
          }}
        />
        <Field
          label="Geschäftsjahr"
          hint={startMonth === 1 ? "Kalenderjahr" : `Beginn im Monat ${startMonth}`}
          value={year}
          onChange={(e) => setYear(e.target.value)}
          inputMode="numeric"
          maxLength={4}
        />
        <button className="btn" type="button" onClick={fiscal} disabled={!/^\d{4}$/.test(year)}>
          Geschäftsjahr übernehmen
        </button>
      </div>
      <button
        className="btn"
        type="button"
        disabled={!from || !to || check.isPending}
        onClick={() => check.mutate({ date_from: from, date_to: to })}
      >
        Prüfen
      </button>
      <ErrorAlert error={check.error ?? close.error} />
      {current && (
        <>
          {current.overlap && (
            <Alert kind="warn">
              Der Zeitraum überschneidet sich mit dem abgeschlossenen Zeitraum{" "}
              {formatDate(current.overlap.date_from)} – {formatDate(current.overlap.date_to)}.
            </Alert>
          )}
          {current.open_count > 0 ? (
            <Alert kind="warn">
              {current.open_count} Umsatz{current.open_count === 1 ? " ist" : "e sind"} noch nicht
              festgeschrieben. Schreiben Sie sie unter Finanzen → Buchungen fest.
              <ul>
                {current.open_items.slice(0, 20).map((i) => (
                  <li key={i.transaction_id}>
                    {formatDate(i.booking_date)} · {i.account_name} · {i.counterparty_name ?? "–"} ·{" "}
                    {formatEuro(i.amount)}
                  </li>
                ))}
              </ul>
              {current.open_count > 20 && <p className="small">… und weitere.</p>}
            </Alert>
          ) : (
            !current.overlap && (
              <Alert kind="info">Alle Umsätze im Zeitraum sind festgeschrieben oder neutral.</Alert>
            )
          )}
          <h3>Salden zum {formatDate(current.date_to)}</h3>
          <ul>
            {current.balances.map((b) => (
              <li key={b.account_id}>
                {b.name} ({b.short_code}): <strong>{formatEuro(b.balance)}</strong>
              </li>
            ))}
          </ul>
          {ready && (
            <>
              <label className="check">
                <input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />
                <span>
                  Ich habe die Salden mit Kontoauszügen und Kassenzählung abgeglichen
                  {current.is_fiscal_year ? " (Jahresabschluss)" : ""}.
                </span>
              </label>
              {fieldError(close.error, "balances_confirmed") && (
                <p className="error">{fieldError(close.error, "balances_confirmed")}</p>
              )}
              <Field
                label="Bemerkung (optional)"
                value={note}
                onChange={(e) => setNote(e.target.value)}
                maxLength={500}
              />
              <button
                className="btn primary"
                type="button"
                disabled={!confirmed || close.isPending}
                onClick={submit}
              >
                {current.is_fiscal_year ? "Geschäftsjahr abschließen" : "Zeitraum abschließen"}
              </button>
            </>
          )}
        </>
      )}
    </section>
  );
}

function ReopenDialog({ lock, onClose }: { lock: PeriodLock; onClose: () => void }) {
  const [reason, setReason] = useState("");
  const reopen = useAction(
    () =>
      api.post<PeriodLock>(`/accounting/periods/${lock.id}/reopen`, {
        reason: reason.trim(),
        version: lock.version,
      }),
    INVALIDATE,
  );
  return (
    <Dialog
      open
      title={`Zeitraum ${formatDate(lock.date_from)} – ${formatDate(lock.date_to)} wieder öffnen`}
      onClose={onClose}
      footer={
        <>
          <button className="btn" type="button" onClick={onClose}>
            Abbrechen
          </button>
          <button
            className="btn primary"
            type="button"
            disabled={!reason.trim() || reopen.isPending}
            onClick={async () => {
              if (await reopen.mutateAsync(undefined).catch(() => null)) onClose();
            }}
          >
            Wieder öffnen
          </button>
        </>
      }
    >
      <ErrorAlert error={reopen.error} />
      <p>
        Danach lassen sich im Zeitraum wieder Buchungen erfassen und korrigieren. Festgeschriebene Buchungen
        bleiben festgeschrieben. Der Vorgang wird mit Begründung protokolliert.
      </p>
      <TextArea
        label="Begründung"
        value={reason}
        onChange={setReason}
        maxLength={500}
        required
        error={fieldError(reopen.error, "reason")}
      />
    </Dialog>
  );
}

function SettingsSection({ editable }: { editable: boolean }) {
  const settings = useQuery({
    queryKey: ["accounting-settings"],
    queryFn: () => api.get<AccountingSettings>("/accounting/settings"),
  });
  const save = useAction(
    (body: AccountingSettings) => api.put<AccountingSettings>("/accounting/settings", body),
    [["accounting-settings"], ["booking"]],
  );
  const s = settings.data;
  return (
    <section className="card" aria-labelledby="acc-settings-head">
      <h2 id="acc-settings-head">Einstellungen der Buchhaltung</h2>
      <ErrorAlert error={settings.error ?? save.error} />
      {!s ? (
        <Loading />
      ) : (
        <label className="check">
          <input
            type="checkbox"
            checked={s.four_eyes}
            disabled={!editable || save.isPending}
            onChange={(e) => save.mutate({ four_eyes: e.target.checked, version: s.version })}
          />
          <span>
            Vier-Augen-Prinzip beim Festschreiben: Wer eine Buchung zuletzt zugeordnet hat, schreibt sie nicht
            selbst fest.
            {!editable && " (Ändern nur mit dem Recht „Einstellungen der Buchhaltung“.)"}
          </span>
        </label>
      )}
    </section>
  );
}
