"""PDF der Auswertungen (Phase 0.5.3): Kopf mit Vereinsname, Titel, Filtern und Erstellungszeitpunkt, Seitenzahlen.

Gesetzt lokal mit WeasyPrint (ADR 0003) ohne Datei- oder Netzzugriffe. Die interne Umsatzübersicht trägt auf jeder
Seite den Vermerk „Interne Umsatzübersicht – kein Bank-Original“ (V-D-02).
"""

from __future__ import annotations

import base64
import html
from collections.abc import Sequence
from dataclasses import dataclass, field

from sqlalchemy.orm import Session
from weasyprint import HTML
from weasyprint.urls import URLFetcher

from app.models import BrandingAsset
from app.services import budgets as bu
from app.services import funding as fd
from app.services import organization
from app.services import reports as rp
from app.services import statistics as st_


class OrgName(str):
    """Vereinsname für den Kopf der PDF-Auswertungen; trägt das hochgeladene Vereinslogo als Daten-URL mit (Z-4).
    Ohne eigenes Logo steht nur der Name – das Produktlogo erscheint nicht auf Auswertungen des Vereins."""

    logo: str | None = None


def org_header(db: Session) -> OrgName:
    out = OrgName(organization.get_organization(db).name)
    asset = db.get(BrandingAsset, "logo")
    if asset is not None:
        out.logo = f"data:{asset.content_type};base64,{base64.b64encode(asset.data).decode('ascii')}"
    return out


#: Ausrichtung je Spalte: l (links) oder r (rechts)
Align = str


@dataclass
class Table:
    headers: Sequence[str]
    rows: Sequence[Sequence[str]]
    align: str = ""
    #: Zeilen (Index) fett, z. B. Summen
    strong: set[int] = field(default_factory=set)
    #: Zeilen (Index) als Gruppenüberschrift
    group: set[int] = field(default_factory=set)
    widths: Sequence[str] = ()


@dataclass
class Section:
    heading: str | None = None
    paragraphs: Sequence[str] = ()
    table: Table | None = None
    notes: Sequence[str] = ()
    signatures: Sequence[str] = ()


def _e(v: object) -> str:
    return html.escape("" if v is None else str(v))


def _table(t: Table) -> str:
    cols = len(t.headers)
    align = (t.align or "l" * cols).ljust(cols, "l")
    colgroup = "".join(f'<col style="width:{w}">' for w in t.widths) if t.widths else ""
    head = "".join(f'<th class="{align[i]}">{_e(h)}</th>' for i, h in enumerate(t.headers))
    body = []
    for idx, row in enumerate(t.rows):
        cls = "strong" if idx in t.strong else "group" if idx in t.group else ""
        if idx in t.group:
            body.append(f'<tr class="group"><td colspan="{cols}">{_e(row[0] if row else "")}</td></tr>')
            continue
        cells = "".join(f'<td class="{align[i]}">{_e(v)}</td>' for i, v in enumerate(row))
        body.append(f'<tr class="{cls}">{cells}</tr>')
    return f"<table><colgroup>{colgroup}</colgroup><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table>"


def build_html(
    *,
    org_name: str,
    title: str,
    subtitle_lines: Sequence[str],
    created: str,
    sections: Sequence[Section],
    landscape: bool = False,
    marker: str | None = None,
) -> str:
    size = "A4 landscape" if landscape else "A4"
    top = f'"{_e(marker)}"' if marker else '""'
    parts = []
    for s in sections:
        chunk = []
        if s.heading:
            chunk.append(f"<h2>{_e(s.heading)}</h2>")
        chunk += [f"<p>{_e(p)}</p>" for p in s.paragraphs]
        if s.table:
            chunk.append(_table(s.table))
        chunk += [f'<p class="note">{_e(n)}</p>' for n in s.notes]
        if s.signatures:
            sig = "".join(
                f'<div class="sig"><div class="line"></div><div>{_e(x)}</div>'
                '<div class="small">Datum, Unterschrift</div></div>'
                for x in s.signatures
            )
            chunk.append(f'<div class="sigs">{sig}</div>')
        parts.append("<section>" + "".join(chunk) + "</section>")
    subtitle = "".join(f"<div>{_e(x)}</div>" for x in subtitle_lines)
    logo = getattr(org_name, "logo", None)
    logo_html = f'<img class="logo" src="{_e(logo)}" alt="">' if logo else ""
    return f"""<!DOCTYPE html><html lang="de"><head><meta charset="utf-8"><title>{_e(title)}</title><style>
@page {{ size: {size}; margin: 18mm 14mm 16mm 14mm;
  @top-left {{ content: "{_e(org_name)}"; font-size: 8pt; color: #555; }}
  @top-right {{ content: {top}; font-size: 8pt; font-weight: bold; color: #8a1c1c; }}
  @bottom-left {{ content: "Erstellt am {_e(created)}"; font-size: 8pt; color: #555; }}
  @bottom-right {{ content: "Seite " counter(page) " von " counter(pages); font-size: 8pt; color: #555; }} }}
body {{ font-family: "DejaVu Sans", sans-serif; font-size: 8.5pt; color: #111; }}
h1 {{ font-size: 14pt; margin: 0 0 2mm 0; }}
h2 {{ font-size: 10.5pt; margin: 5mm 0 2mm 0; }}
.sub {{ color: #333; margin-bottom: 4mm; }}
.marker {{ border: 1.5pt solid #8a1c1c; color: #8a1c1c; font-weight: bold; padding: 1.5mm 3mm; margin: 0 0 4mm 0; }}
table {{ width: 100%; border-collapse: collapse; }}
th {{ text-align: left; border-bottom: 1pt solid #333; padding: 1.2mm 1.5mm; font-weight: bold; }}
td {{ border-bottom: 0.3pt solid #ccc; padding: 1mm 1.5mm; vertical-align: top; }}
thead {{ display: table-header-group; }}
tr {{ page-break-inside: avoid; }}
.r {{ text-align: right; white-space: nowrap; }}
tr.strong td {{ font-weight: bold; border-top: 0.8pt solid #333; }}
tr.group td {{ font-weight: bold; background: #eee; }}
.note {{ color: #333; font-size: 8pt; }}
.sigs {{ display: flex; gap: 12mm; margin-top: 18mm; }}
.sig {{ flex: 1; }}
.sig .line {{ border-bottom: 0.8pt solid #111; height: 10mm; margin-bottom: 1mm; }}
.small {{ font-size: 7.5pt; color: #555; }}
img.logo {{ float: right; max-height: 16mm; max-width: 45mm; margin: 0 0 2mm 4mm; }}
</style></head><body>
{f'<div class="marker">{_e(marker)}</div>' if marker else ""}
{logo_html}<h1>{_e(title)}</h1><div class="sub">{subtitle}</div>
{"".join(parts)}
</body></html>"""


def render(**kwargs: object) -> bytes:
    fetcher = URLFetcher(allowed_protocols=["data"], fail_on_errors=True)
    return bytes(HTML(string=build_html(**kwargs), url_fetcher=fetcher).write_pdf())  # type: ignore[arg-type]


# ------------------------------------------------------------------------------------------------- Berichte

m = rp.fmt_money
d = rp.fmt_date


def evaluation_pdf(ev: rp.Evaluation, org_name: str) -> bytes:
    rows: list[list[str]] = []
    strong: set[int] = set()
    group: set[int] = set()
    for cn in ev.nodes:
        group.add(len(rows))
        rows.append([f"{cn.code} {cn.name}"])
        for tn in cn.children:
            for pn in tn.children:
                rows.append(
                    [
                        f"{tn.code} {tn.name}",
                        f"{pn.code} {pn.name}",
                        str(pn.sums.count),
                        m(pn.sums.income),
                        m(pn.sums.expense),
                        m(pn.sums.balance),
                    ]
                )
        strong.add(len(rows))
        rows.append(
            [f"Summe {cn.code}", "", str(cn.sums.count), m(cn.sums.income), m(cn.sums.expense), m(cn.sums.balance)]
        )
    strong.add(len(rows))
    rows.append(
        [
            "Summe zugeordnet",
            "",
            str(ev.classified.count),
            m(ev.classified.income),
            m(ev.classified.expense),
            m(ev.classified.balance),
        ]
    )
    if ev.unassigned_shown:
        rows.append(
            [
                "nicht zugeordnet",
                "",
                str(ev.unassigned.count),
                m(ev.unassigned.income),
                m(ev.unassigned.expense),
                m(ev.unassigned.balance),
            ]
        )
        strong.add(len(rows))
        rows.append(["Gesamt", "", str(ev.total.count), m(ev.total.income), m(ev.total.expense), m(ev.total.balance)])
    table = Table(
        ["Kosten-/Erlösart", "Verwendung", "Anzahl", "Einnahmen", "Ausgaben", "Saldo"], rows, "llrrrr", strong, group
    )
    notes = [
        f"Umbuchungen und Stornos im Zeitraum (neutral, nicht enthalten): {ev.neutral_count}",
        f"Offene Forderungen, heutiger Stand (nicht in den Summen): {m(ev.open_receivables)} €",
        f"Berichtsgrundlage: {rp.REPORT_BASIS}.",
        f"Datumsfeld: {rp.DATE_BASIS}. Beträge in Euro.",
    ]
    return render(
        org_name=org_name,
        title="Auswertung",
        subtitle_lines=ev.filter_lines,
        created=ev.created,
        sections=[Section(table=table, notes=notes)],
        landscape=True,
    )


def year_pdf(yo: rp.YearOverview, org_name: str) -> bytes:
    headers = ["", *[x.strftime("%m/%y") for x in yo.months], "Summe"]
    rows: list[list[str]] = []
    strong: set[int] = set()
    group: set[int] = set()
    for title, lines, totals in (("Einnahmen", yo.income, yo.income_total), ("Ausgaben", yo.expense, yo.expense_total)):
        group.add(len(rows))
        rows.append([title])
        rows += [[x.label, *map(m, x.months), m(x.total)] for x in lines]
        strong.add(len(rows))
        rows.append([f"Summe {title}", *map(m, totals), m(sum(totals, rp.ZERO))])
    strong.add(len(rows))
    rows.append(["Saldo", *map(m, yo.balance), m(sum(yo.balance, rp.ZERO))])
    table = Table(headers, rows, "l" + "r" * 13, strong, group, ["16%", *["6.4%"] * 12, "7.2%"])
    sub = [f"Geschäftsjahr {yo.year}: {d(yo.date_from)} bis {d(yo.date_to)}", *yo.filter_lines[1:]]
    notes = [f"Berichtsgrundlage: {rp.REPORT_BASIS}.", f"Datumsfeld: {rp.DATE_BASIS}. Beträge in Euro."]
    return render(
        org_name=org_name,
        title="Jahresübersicht",
        subtitle_lines=sub,
        created=yo.created,
        sections=[Section(table=table, notes=notes)],
        landscape=True,
    )


def missing_pdf(rows: list[rp.MissingRow], lines: list[str], org_name: str) -> bytes:
    body = [
        [d(r.booking_date), r.account_name, r.text, m(r.amount), rp.STATUS_LABELS.get(r.status, r.status)] for r in rows
    ]
    table = Table(
        ["Buchungstag", "Konto", "Text", "Betrag", "Status"], body, "lllrl", widths=["12%", "16%", "50%", "11%", "11%"]
    )
    return render(
        org_name=org_name,
        title="Fehlende Belege",
        subtitle_lines=[*lines, f"Anzahl: {len(rows)}"],
        created=rp.created_label(),
        sections=[Section(table=table)],
    )


def _overview_sections(ov: rp.AccountOverview, cash: bool) -> list[Section]:
    rows: list[list[str]] = [["", "", f"Anfangssaldo {d(ov.effective_from)}", "", "", m(ov.opening)]]
    strong = {0}
    if cash:
        for r in ov.rows:
            rows.append(
                [
                    d(r.booking_date),
                    r.receipt_number or "",
                    r.text,
                    m(r.amount) if r.amount > 0 else "",
                    m(-r.amount) if r.amount < 0 else "",
                    m(r.balance),
                ]
            )
        headers = ["Datum", "Belegnummer", "Text", "Einnahme", "Ausgabe", "Bestand"]
        rows.append(["", "", "Summen", m(ov.income), m(ov.expense), ""])
        strong.add(len(rows) - 1)
        widths = ["10%", "17%", "43%", "10%", "10%", "10%"]
        align = "lllrrr"
    else:
        for r in ov.rows:
            rows.append(
                [
                    d(r.booking_date),
                    d(r.value_date),
                    r.text,
                    r.reference or r.receipt_number or "",
                    m(r.amount),
                    m(r.balance),
                ]
            )
        headers = ["Buchungstag", "Wertstellung", "Text", "Referenz", "Betrag", "Saldo"]
        rows.append(["", "", f"Einnahmen {m(ov.income)} €, Ausgaben {m(ov.expense)} €", "", "", ""])
        widths = ["10%", "10%", "46%", "14%", "10%", "10%"]
        align = "llllrr"
    rows.append(["", "", f"Endsaldo {d(ov.date_to)}", "", "", m(ov.closing)])
    strong.add(len(rows) - 1)
    notes = [f"Hinweis: {w}" for w in ov.warnings] + list(ov.confirmed)
    if not ov.rows:
        notes.append("Im Zeitraum gibt es keine Umsätze.")
    return [Section(table=Table(headers, rows, align, strong, widths=widths), notes=notes)]


def overview_pdf(ov: rp.AccountOverview, org_name: str) -> bytes:
    acc = ov.account
    sub = [
        f"Konto: {acc.name}"
        + (f" · IBAN {acc.iban}" if acc.iban else "")
        + (f" · {acc.bank_name}" if acc.bank_name else ""),
        f"Zeitraum: {d(ov.date_from)} bis {d(ov.date_to)} (jeweils einschließlich)",
        "Grundlage: in der Anwendung erfasste und importierte Umsätze; Salden berechnet aus dem Anfangssaldo "
        "des Kontos.",
    ]
    marker = "Interne Umsatzübersicht – kein Bank-Original"
    return render(
        org_name=org_name,
        title="Interne Umsatzübersicht",
        subtitle_lines=sub,
        created=ov.created,
        sections=_overview_sections(ov, cash=False),
        marker=marker,
    )


def cash_pdf(ov: rp.AccountOverview, org_name: str) -> bytes:
    sub = [f"Kasse: {ov.account.name}", f"Zeitraum: {d(ov.date_from)} bis {d(ov.date_to)} (jeweils einschließlich)"]
    sections = _overview_sections(ov, cash=True)
    sections.append(
        Section(
            paragraphs=[
                "Der Kassenbestand wurde gezählt und stimmt mit dem Endbestand überein: ☐ ja  ☐ nein, "
                "Differenz: ________ €"
            ],
            signatures=["Kassenwart/in", "Kassenprüfer/in"],
        )
    )
    return render(org_name=org_name, title="Kassenbericht", subtitle_lines=sub, created=ov.created, sections=sections)


def audit_pdf(ex: rp.AuditExport, org_name: str) -> bytes:
    acc_rows = [[a.name, m(a.opening), m(a.income), m(a.expense), m(a.closing)] for a in ex.accounts]
    cat_rows = [[k, m(i), m(e), m(i - e)] for k, i, e in ex.categories]
    lines = []
    for ln in ex.lines:
        lines.append(
            [
                ln.account,
                d(ln.booking_date),
                ln.receipt_number or "",
                " – ".join(x for x in (ln.counterparty, ln.purpose) if x),
                m(ln.tx_amount),
                str(ln.position or ""),
                m(ln.amount),
                ln.category or ln.status,
                ln.type or "",
                ln.purpose_class or "",
                ln.documents,
            ]
        )
    sections = [
        Section(
            "Konten", table=Table(["Konto", "Anfangsbestand", "Einnahmen", "Ausgaben", "Endbestand"], acc_rows, "lrrrr")
        ),
        Section(
            "Kategorien (Teilpositionen)",
            table=Table(["Kategorie", "Einnahmen", "Ausgaben", "Saldo"], cat_rows, "lrrr"),
        ),
        Section(
            "Buchungen mit Teilpositionen",
            table=Table(
                [
                    "Konto",
                    "Datum",
                    "Belegnr.",
                    "Text",
                    "Umsatz",
                    "Pos.",
                    "Betrag",
                    "Kategorie / Status",
                    "Art",
                    "Verwendung",
                    "Belege",
                ],
                lines,
                "lllllrrllll",
                widths=["6%", "7%", "10%", "19%", "7%", "4%", "7%", "12%", "10%", "10%", "8%"],
            ),
            notes=["Umsatz-ID und Buchungs-ID je Zeile enthält der CSV-Export (unveränderliche Buchungsreferenzen)."],
        ),
    ]
    sub = [
        f"Geschäftsjahr {ex.year}: {d(ex.date_from)} bis {d(ex.date_to)}",
        f"Abgeschlossen (zuletzt) am {rp.created_label(ex.lock.closed_at)}",
    ]
    return render(
        org_name=org_name,
        title="Export für die Kassenprüfung",
        subtitle_lines=sub,
        created=ex.created,
        sections=sections,
        landscape=True,
    )


def funding_pdf(ov: fd.FundingOverview, org_name: str) -> bytes:
    """Übersicht des Nachweispakets eines Förderprojekts (V-D-04)."""
    p = ov.project
    marker = None if ov.complete else f"Nachweise unvollständig: {ov.missing_count} Positionen ohne Beleg oder Auszug"
    master = [["Fördergeber", p.funder or ""], ["Aktenzeichen/Bescheid", p.file_reference or ""]]
    if p.starts_on or p.ends_on:
        master.append(["Laufzeit", f"{d(p.starts_on) or 'offen'} bis {d(p.ends_on) or 'offen'}"])
    if p.report_date:
        master.append(["Berichtsstichtag laut Bescheid", d(p.report_date)])
    master.append(["Förderfähige Arten/Verwendungen", ", ".join(ov.eligible_labels) or "nicht hinterlegt"])
    if ov.documents:
        master.append(["Projektunterlagen", ", ".join(fd._doc_label(doc) for _l, doc in ov.documents)])
    rows = []
    for r in ov.rows:
        proofs = ", ".join(x.label for x in r.receipts) or ("nicht nötig" if r.receipt_not_needed else "FEHLT")
        stm = ", ".join(x.label for x in r.statements) or ("Kassenbuch" if r.account_kind == "cash" else "FEHLT")
        rows.append(
            [
                str(r.number),
                d(r.booking_date),
                r.receipt_number or ("nicht festgeschrieben" if not r.finalized else ""),
                " – ".join(x for x in (r.counterparty, r.purpose_text) if x),
                m(r.tx_amount),
                m(r.amount),
                f"{r.type} / {r.purpose}" + (" (nicht als förderfähig hinterlegt)" if r.eligible is False else ""),
                proofs,
                stm,
                f"{r.account_name}, {str(r.transaction_id)[:8]}"
                + (f", {r.bank_reference}" if r.bank_reference else ""),
            ]
        )
    missing = [
        f"Nr. {r.number} ({d(r.booking_date)}, {m(r.amount)}): {', '.join(r.missing)}" for r in ov.rows if r.missing
    ]
    sections = [
        Section("Projekt", table=Table(["Angabe", "Wert"], master, widths=("30%", "70%"))),
        Section(
            "Summen", table=Table(["", "Betrag"], [list(x) for x in fd.summary_rows(ov)], "lr", widths=("70%", "30%"))
        ),
        Section(
            "Belegliste",
            table=Table(
                [
                    "Nr.",
                    "Buchungstag",
                    "Belegnr.",
                    "Empfänger/Zweck",
                    "Gesamt",
                    "Projektanteil",
                    "Art / Verwendung",
                    "Beleg",
                    "Auszug",
                    "Konto, Umsatz-ID",
                ],
                rows,
                "lllrrrllll",
            ),  # fmt: skip
            notes=["Keine Positionen im Zeitraum."] if not rows else [],
        ),
    ]
    if missing:
        sections.append(Section("Fehlende Nachweise", paragraphs=missing))
    sections.append(
        Section(
            notes=[
                "Grundlage sind die Teilpositionen mit diesem Projekt; jeder Betrag ist genau einmal enthalten.",
                "Die Anwendung prüft die Förderfähigkeit nicht verbindlich; maßgeblich ist der Förderbescheid.",
                "Die Belege liegen im Paket im Original bei; geschwärzte Kopien sind im Dateinamen und im Manifest "
                "gekennzeichnet, die Originale bleiben im Verein.",
                f"Zeitraum abgeschlossen: {'ja' if ov.period_closed else 'nein'}; festgeschrieben: "
                f"{len(ov.rows) - ov.not_finalized} von {len(ov.rows)} Positionen. Nur ein abgeschlossener Zeitraum "
                "mit festgeschriebenen Positionen lässt sich unverändert wiederholen.",
            ]
        )
    )
    return render(
        org_name=org_name,
        title=f"Verwendungsnachweis – {p.code} {p.name}",
        subtitle_lines=fd.master_lines(ov)[1:],
        created=ov.created,
        sections=sections,
        landscape=True,
        marker=marker,
    )


# -------------------------------------------------------------------------------- Mitgliederstatistik (0.7.0)


def member_statistics_pdf(st: st_.MemberStatistics, org_name: str) -> bytes:
    c = st.compare
    count_headers = ["Eintrag", "Anzahl", *(["Vorjahr"] if c else [])]
    align = "lr" + ("r" if c else "")

    def cnt(v: int | None) -> str:
        return "" if v is None else str(v)

    overview = [
        ["Aktive Mitglieder am Stichtag", str(st.active), *([cnt(st.previous_active)] if c else [])],
        ["Eintritte im Zeitraum", str(st.entries), *([cnt(st.previous_entries)] if c else [])],
        ["Austritte im Zeitraum", str(st.exits), *([cnt(st.previous_exits)] if c else [])],
        ["Eintritt nach dem Stichtag", str(st.future), *([""] if c else [])],
        ["ohne Eintrittsdatum", str(st.without_entry), *([""] if c else [])],
    ]
    sections = [Section("Übersicht", table=Table(count_headers, overview, align, strong={0}))]
    for heading, items in (
        ("Nach Personenart", st.by_kind),
        ("Nach Beitrag", st.by_contribution),
        ("Nach Funktion", st.by_function),
        ("Nach Altersgruppe", st.by_age),
    ):
        rows = [[x.label, str(x.value), *([cnt(x.previous)] if c else [])] for x in items]
        sections.append(Section(heading, table=Table(count_headers, rows, align)))
    month_rows = [[x.month.strftime("%m/%Y"), str(x.active), str(x.entries), str(x.exits)] for x in st.months]
    sections.append(
        Section(
            "Verlauf je Monat",
            table=Table(["Monat", "Bestand am Monatsende", "Eintritte", "Austritte"], month_rows, "lrrr"),
            notes=st.notes,
        )
    )
    return render(
        org_name=org_name,
        title="Mitgliederstatistik",
        subtitle_lines=st.filter_lines,
        created=st.created,
        sections=sections,
    )


def contribution_status_pdf(cs: st_.ContributionStatus, org_name: str) -> bytes:
    c = cs.compare
    headers = ["Eintrag", *st_.AMOUNT_HEADERS, *(st_.PREVIOUS_HEADERS if c else [])]
    align = "l" + "r" * (len(headers) - 1)

    def cells(a: st_.Amounts) -> list[str]:
        return [str(x) for x in st_.amount_cells(a)]

    def prev(a: st_.Amounts | None) -> list[str]:
        return [str(x) for x in st_.previous_cells(a)] if c else []

    rows = [[r.label, *cells(r.current), *prev(r.previous)] for r in cs.by_type]
    strong = {len(rows)}
    rows.append(["Summe", *cells(cs.total), *prev(cs.previous_total)])
    month_headers = ["Monat", *st_.AMOUNT_HEADERS]
    month_rows = [[r.label, *cells(r.current)] for r in cs.by_month]
    return render(
        org_name=org_name,
        title="Beitrags-Soll/Ist",
        subtitle_lines=cs.filter_lines,
        created=cs.created,
        sections=[
            Section("Nach Beitrag", table=Table(headers, rows, align, strong=strong)),
            Section("Nach Monat des Abrechnungsbeginns", table=Table(month_headers, month_rows, "l" + "r" * 8)),
            Section(notes=cs.notes),
        ],
        landscape=True,
    )


def _budget_rows(pa: bu.PlanActual, direction: str) -> tuple[list[list[str]], set[int], set[int]]:
    """Zeilen je Kategorie mit Gruppenüberschrift und – ab zwei Budgets – Kategoriesumme (BU-1)."""
    rows: list[list[str]] = []
    group: set[int] = set()
    strong: set[int] = set()
    sums = {cs.category: cs for cs in bu.category_sums(pa) if cs.direction == direction}
    current: str | None = None
    for r in [x for x in pa.rows if x.budget.direction == direction] + [None]:
        cat = None if r is None else (r.category or bu.NO_CATEGORY)
        if cat != current:
            cs = sums.get(current) if current else None
            if cs is not None and cs.count > 1:
                strong.add(len(rows))
                rows.append(
                    [f"Summe {current}", m(cs.plan), m(cs.actual), m(cs.finalized), m(cs.plan - cs.actual), "", ""]
                )
            if cat is not None:
                group.add(len(rows))
                rows.append([cat])
            current = cat
        if r is None:
            break
        label = r.label
        if r.funding_budget is not None:
            label += f" (Förderbudget gesamt {m(r.funding_budget)}, ausgegeben {m(r.funding_spent)})"
        rows.append(
            [
                label,
                m(r.plan),
                m(r.actual),
                m(r.finalized),
                m(r.rest),
                "" if r.percent is None else f"{r.percent} %",
                bu.STATUS_LABELS[r.status] if direction == "expense" else "",
            ]
        )
    return rows, group, strong


def plan_actual_pdf(pa: bu.PlanActual, org_name: str) -> bytes:
    """Plan-Ist je Budget (0.7.6, BU-1 bis BU-5)."""
    headers = ["Budget", "Plan", "Ist", "davon festgeschr.", "Rest", "%", "Stand"]
    sections: list[Section] = []
    for direction, title in (("income", "Einnahmen"), ("expense", "Ausgaben")):
        rows, group, strong = _budget_rows(pa, direction)
        if rows:
            sections.append(
                Section(
                    heading=title,
                    table=Table(
                        headers, rows, "lrrrrrl", strong, group, ["38%", "10%", "10%", "11%", "10%", "6%", "15%"]
                    ),
                )
            )
    t = pa.totals
    total = Table(
        ["", "Plan", "Ist"],
        [
            ["Einnahmen", m(t.plan_income), m(t.actual_income)],
            ["Ausgaben", m(t.plan_expense), m(t.actual_expense)],
            ["Ergebnis", m(t.plan_result), m(t.actual_result)],
        ],
        "lrr",
        {2},
    )
    notes = [
        "Ist: zugeordnete Teilpositionen im Geschäftsjahr nach Buchungstag, ohne Umbuchungen und Stornos. "
        f"Warnschwelle {pa.warn_percent} %; gewarnt wird nur bei Ausgaben.",
        f"Tatsächlich im Geschäftsjahr insgesamt: Einnahmen {m(pa.year_income)}, Ausgaben {m(pa.year_expense)}.",
    ]
    if pa.overlaps:
        notes.append("Budgets überschneiden sich; dieselbe Teilposition zählt dann in mehreren Zeilen und Summen.")
    if not pa.closed:
        notes.append("Das Geschäftsjahr ist noch nicht abgeschlossen; die Zahlen können sich ändern.")
    sections.append(Section(heading="Summen der Budgets", table=total, notes=notes))
    return render(
        org_name=org_name,
        title=f"Plan-Ist {pa.year}",
        subtitle_lines=[f"Geschäftsjahr {pa.year}: {d(pa.date_from)} bis {d(pa.date_to)}"],
        created=pa.created,
        sections=sections,
    )
