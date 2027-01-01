import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { mappingChanges, validTaxAccount, type TaxMapping, type TaxStatus } from "../../api/budgets";
import { api } from "../../api/client";
import { formatEuro } from "../../api/contributions";
import { useAction } from "../../api/hooks";
import { useAuth } from "../../auth/AuthContext";
import { DownloadButtons } from "../../components/DownloadButtons";
import { Alert, ErrorAlert, Field, Loading } from "../../components/ui";
import { HelpLink } from "../../components/help/HelpLink";

const BASE = "/accounting/tax-export";

function yearStart(): string {
  return `${new Date().getFullYear()}-01-01`;
}

function today(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/**
 * Finanzen → Steuerberatung (0.7.6, V-A-03, BU-6 bis BU-8): Kontonummern je Kosten-/Erlösart und Vereinskonto
 * (ohne Kontenrahmen-Vorbelegung) und Export der festgeschriebenen Teilpositionen als CSV oder Excel. Kein DATEV.
 */
export function TaxExportPage() {
  const { can } = useAuth();
  const master = can("accounting.master_data");
  const [from, setFrom] = useState(yearStart());
  const [to, setTo] = useState(today());
  const valid = from !== "" && to !== "" && from <= to;
  const params = valid ? new URLSearchParams({ date_from: from, date_to: to }) : null;
  const status = useQuery({
    queryKey: ["tax-status", from, to],
    queryFn: () => api.get<TaxStatus>(`${BASE}/status?${params}`),
    enabled: valid,
  });
  const st = status.data;
  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Export für die Steuerberatung</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Enthält nur festgeschriebene Teilpositionen im Zeitraum (Buchungstag) mit der Kontonummer der
            Kosten-/Erlösart und dem Gegenkonto des Vereinskontos, dazu Umbuchungen als Geldtransit. Die
            Kontonummern stimmen Sie mit Ihrer Steuerberatung ab; es gibt keinen vorgegebenen Kontenrahmen und
            kein DATEV-Format.
          </p>
        </div>
      </div>
      <section className="card">
        <div className="row">
          <Field label="Von" type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
          <Field label="Bis" type="date" value={to} onChange={(e) => setTo(e.target.value)} />
        </div>
        <DownloadButtons
          base={`${BASE}/export`}
          params={params}
          formats={["csv", "xlsx"]}
          perm="accounting.export"
        />
        <ErrorAlert error={status.error} />
        {valid && status.isLoading && <Loading />}
        {st && (
          <>
            {st.provisional ? (
              <Alert kind="warn">
                Vorläufig:{" "}
                {[
                  !st.closed && "der Zeitraum ist nicht abgeschlossen",
                  st.open_count > 0 &&
                    `${st.open_count} Umsätze sind nicht festgeschrieben und fehlen im Export`,
                ]
                  .filter(Boolean)
                  .join("; ")}
                .
              </Alert>
            ) : (
              <Alert kind="ok">Zeitraum abgeschlossen, alle Umsätze festgeschrieben.</Alert>
            )}
            <p>
              {st.split_count} Teilpositionen (Einnahmen {formatEuro(st.income)}, Ausgaben{" "}
              {formatEuro(st.expense)}), {st.transfer_count} Umbuchungen (Geldtransit{" "}
              {formatEuro(st.transfer)}).
            </p>
            {(st.missing_types.length > 0 || st.missing_accounts.length > 0) && (
              <Alert kind="warn">
                Ohne Kontonummer: {[...st.missing_types, ...st.missing_accounts].join(", ")}. Die Zeilen
                werden trotzdem exportiert, die Spalte bleibt leer.
              </Alert>
            )}
          </>
        )}
      </section>
      <MappingSection master={master} />
    </>
  );
}

function MappingSection({ master }: { master: boolean }) {
  const q = useQuery({ queryKey: ["tax-mapping"], queryFn: () => api.get<TaxMapping>(`${BASE}/mapping`) });
  const [edits, setEdits] = useState<Record<string, string>>({});
  const save = useAction(
    (mapping: TaxMapping) =>
      api.put<TaxMapping>(`${BASE}/mapping`, { changes: mappingChanges(mapping, edits) }),
    [["tax-mapping"], ["tax-status"]],
  );
  if (!q.data) return q.isLoading ? <Loading /> : <ErrorAlert error={q.error} />;
  const mapping = q.data;
  const value = (key: string, current: string | null): string => edits[key] ?? current ?? "";
  const invalid = Object.values(edits).some((v) => !validTaxAccount(v));
  const changes = mappingChanges(mapping, edits);
  const input = (key: string, current: string | null, label: string) => (
    <input
      aria-label={`Kontonummer ${label}`}
      inputMode="numeric"
      maxLength={8}
      size={9}
      disabled={!master}
      aria-invalid={!validTaxAccount(value(key, current)) || undefined}
      value={value(key, current)}
      onChange={(e) => setEdits({ ...edits, [key]: e.target.value })}
    />
  );
  return (
    <section className="card">
      <h2>Kontonummern</h2>
      <p className="small muted">
        Nur Ziffern, 1 bis 8 Stellen; leer lassen, wenn noch keine Nummer feststeht.
      </p>
      <ErrorAlert error={save.error} />
      {save.isSuccess && changes.length === 0 && <Alert kind="ok">Kontonummern gespeichert.</Alert>}
      <div className="table-wrap">
        <table>
          <caption>Vereinskonten und Kassen (Gegenkonto)</caption>
          <thead>
            <tr>
              <th scope="col">Konto</th>
              <th scope="col">Kontonummer</th>
            </tr>
          </thead>
          <tbody>
            {mapping.accounts.map((a) => (
              <tr key={a.id}>
                <td>
                  {a.short_code} {a.name}
                  {!a.active && <span className="badge"> inaktiv</span>}
                </td>
                <td>{input(`account:${a.id}`, a.tax_account, `${a.short_code} ${a.name}`)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="table-wrap">
        <table>
          <caption>Kosten-/Erlösarten (Konto)</caption>
          <thead>
            <tr>
              <th scope="col">Kategorie</th>
              <th scope="col">Kosten-/Erlösart</th>
              <th scope="col">Kontonummer</th>
            </tr>
          </thead>
          <tbody>
            {mapping.types.map((t) => (
              <tr key={t.id}>
                <td className="small">{t.category}</td>
                <td>
                  {t.code} {t.name}
                  {!t.active && <span className="badge"> inaktiv</span>}
                </td>
                <td>{input(`type:${t.id}`, t.tax_account, `${t.code} ${t.name}`)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {master && (
        <div className="row">
          <button
            type="button"
            className="btn primary"
            disabled={invalid || changes.length === 0 || save.isPending}
            onClick={() => save.mutate(mapping, { onSuccess: () => setEdits({}) })}
          >
            Kontonummern speichern
          </button>
          {invalid && <span className="error">Bitte nur Ziffern, höchstens 8 Stellen.</span>}
        </div>
      )}
    </section>
  );
}
