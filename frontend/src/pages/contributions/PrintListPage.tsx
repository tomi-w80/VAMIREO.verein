/** Druckliste (0.3.4, Festlegung B-13): Rechnungen und Stornos ohne gültige E-Mail-Adresse für den Postversand. */
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { printListPdfUrl, type PrintList } from "../../api/billing";
import { api } from "../../api/client";
import { formatEuro } from "../../api/contributions";
import { useAction } from "../../api/hooks";
import { formatDate } from "../../components/format";
import { Alert, ErrorAlert, Loading, useConfirm } from "../../components/ui";
import { DELIVERY_INVALIDATE, PENDING_POLL_MS } from "./Delivery";
import { HelpLink } from "../../components/help/HelpLink";

export function PrintListPage() {
  const list = useQuery({
    queryKey: ["billing-print-list"],
    queryFn: () => api.get<PrintList>("/billing/print-list"),
    refetchInterval: (q) => (q.state.data?.pending ? PENDING_POLL_MS : false),
  });
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [notice, setNotice] = useState<string | null>(null);
  const { confirm, element } = useConfirm();
  const printed = useAction(
    (ids: string[]) => api.post<{ printed: number; skipped: number }>("/billing/print-list/printed", { ids }),
    DELIVERY_INVALIDATE,
  );
  const withdraw = useAction(
    (id: string) => api.post<void>(`/billing/print-list/${id}/withdraw`, {}),
    DELIVERY_INVALIDATE,
  );
  const items = list.data?.items ?? [];
  const chosen = items.filter((i) => selected.has(i.delivery_id)).map((i) => i.delivery_id);
  const target = chosen.length ? chosen : items.map((i) => i.delivery_id);

  function toggle(id: string) {
    const next = new Set(selected);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setSelected(next);
  }

  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-title">
            <h1>Druckliste</h1>
            <HelpLink />
          </div>
          <p className="muted">
            Hier stehen Rechnungen und Stornos für den Postversand: Empfänger ohne gültige E-Mail-Adresse und
            Dokumente, für die „per Post“ gewählt wurde. Laden Sie das Sammel-PDF herunter, drucken Sie es aus
            (die Anschrift steht im Feld für Fensterumschläge) und markieren Sie die Einträge nach dem
            Absenden als versendet.
          </p>
        </div>
      </div>
      <section className="card" aria-labelledby="print-title">
        <div className="row space-between">
          <h2 id="print-title">Offene Einträge</h2>
          <div className="row">
            {items.length > 0 ? (
              <a className="btn primary" href={printListPdfUrl(chosen.length ? chosen : undefined)} download>
                {chosen.length ? `Sammel-PDF der Auswahl (${chosen.length})` : "Sammel-PDF aller Einträge"}
              </a>
            ) : (
              <button className="btn" type="button" disabled>
                Sammel-PDF
              </button>
            )}
            <button
              className="btn"
              type="button"
              disabled={items.length === 0 || printed.isPending}
              onClick={async () => {
                const n = target.length;
                if (
                  !(await confirm(
                    `${n === 1 ? "1 Eintrag" : `${n} Einträge`} als gedruckt und versendet markieren?`,
                  ))
                )
                  return;
                const r = await printed.mutateAsync(target).catch(() => null);
                if (r) {
                  setSelected(new Set());
                  setNotice(
                    `${r.printed === 1 ? "1 Eintrag" : `${r.printed} Einträge`} als versendet markiert` +
                      (r.skipped ? `, ${r.skipped} übersprungen` : "") +
                      ".",
                  );
                }
              }}
            >
              {chosen.length
                ? `Auswahl als versendet markieren (${chosen.length})`
                : "Alle als versendet markieren"}
            </button>
          </div>
        </div>
        <ErrorAlert error={list.error ?? printed.error ?? withdraw.error} />
        {notice && <Alert kind="ok">{notice}</Alert>}
        {list.data && list.data.pending > 0 && (
          <p className="small muted">
            {list.data.pending === 1
              ? "1 Versand wird noch vorbereitet und erscheint ggf. gleich hier."
              : `${list.data.pending} Versände werden noch vorbereitet und erscheinen ggf. gleich hier.`}
          </p>
        )}
        {list.isLoading ? (
          <Loading />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>
                    <input
                      type="checkbox"
                      aria-label="Alle Einträge auswählen"
                      checked={items.length > 0 && chosen.length === items.length}
                      disabled={items.length === 0}
                      onChange={(e) =>
                        setSelected(e.target.checked ? new Set(items.map((i) => i.delivery_id)) : new Set())
                      }
                    />
                  </th>
                  <th>Dokument</th>
                  <th>Anschrift</th>
                  <th>Betrag</th>
                  <th>Grund</th>
                  <th>Aktionen</th>
                </tr>
              </thead>
              <tbody>
                {items.map((i) => (
                  <tr key={i.delivery_id}>
                    <td>
                      <input
                        type="checkbox"
                        aria-label={`${i.number} auswählen`}
                        checked={selected.has(i.delivery_id)}
                        onChange={() => toggle(i.delivery_id)}
                      />
                    </td>
                    <td>
                      <strong>{i.number}</strong>
                      <div className="small muted">
                        {i.kind === "cancellation" ? `Storno zu ${i.invoice_number}` : "Rechnung"}, angestoßen
                        am {formatDate(i.requested_at)}
                      </div>
                    </td>
                    <td>
                      {i.address.map((line, n) => (
                        <div key={n} className={n === 0 ? undefined : "small"}>
                          {line}
                        </div>
                      ))}
                    </td>
                    <td>{formatEuro(i.total)}</td>
                    <td className="small">{i.reason}</td>
                    <td className="actions">
                      <button
                        className="btn small"
                        type="button"
                        onClick={async () => {
                          if (
                            await confirm(
                              `${i.number} von der Druckliste nehmen, ohne es zu versenden? Das Dokument gilt dann wieder als „noch nicht versendet“.`,
                            )
                          )
                            withdraw.mutate(i.delivery_id);
                        }}
                      >
                        Herausnehmen
                      </button>
                    </td>
                  </tr>
                ))}
                {items.length === 0 && (
                  <tr>
                    <td colSpan={6} className="muted">
                      Die Druckliste ist leer.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
        {element}
      </section>
    </>
  );
}
