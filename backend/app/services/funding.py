"""Förderprojekte (0.5.4, V-D-03, V-D-04, AT-10, P-13).

Ein Förderprojekt ist ein Projekt mit Förderangaben (Fördergeber, Aktenzeichen, Laufzeit, Budget, Eigenanteil,
förderfähige Kosten-/Erlösarten bzw. Verwendungen, Berichtsstichtag, Aufbewahren bis). Grundlage aller Beträge sind
die Teilpositionen mit diesem Projekt; jeder Betrag zählt genau einmal (mehrere Finanzierungsquellen entstehen durch
Aufteilung). Je Position wird geprüft, ob ein Beleg und – bei Bankkonten – ein Kontoauszug als Zahlungsnachweis
vorliegt. Das Nachweispaket (ZIP) enthält eine PDF-Übersicht, die Belegliste als CSV, die Originale bzw. gekennzeichnete
geschwärzte Kopien und ein Manifest mit Prüfsummen. Die Förderfähigkeit prüft die Anwendung nicht verbindlich.
"""

from __future__ import annotations

import hashlib
import io
import re
import uuid
import zipfile
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import and_, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.core.errors import bad_request, conflict
from app.core.time import berlin_today, utcnow
from app.models import (
    AccountTransaction,
    Booking,
    BookingSplit,
    ClassCategory,
    ClassPurpose,
    ClassType,
    Document,
    DocumentLink,
    FinanceAccount,
    PeriodLock,
    Project,
    ProjectDocument,
    ProjectEligibility,
    ReceiptExemption,
)
from app.services import accounting, audit, receipts
from app.services import reports as rp
from app.services.audit import Actor

ZERO = Decimal("0.00")


def _clean(v: str | None) -> str | None:
    if v is None:
        return None
    v = " ".join(v.split())
    return v or None


# ------------------------------------------------------------------------------------------- Stammdaten


class FundingIn(BaseModel):
    funder: str | None = Field(default=None, max_length=200)
    file_reference: str | None = Field(default=None, max_length=100)
    budget: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    own_share: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    report_date: date | None = None
    retain_until: date | None = None
    funding_note: str | None = Field(default=None, max_length=1000)
    eligible_type_ids: list[uuid.UUID] = Field(default_factory=list, max_length=200)
    eligible_purpose_ids: list[uuid.UUID] = Field(default_factory=list, max_length=500)

    @field_validator("funder", "file_reference", "funding_note")
    @classmethod
    def _c(cls, v: str | None) -> str | None:
        return _clean(v)


def eligibility(db: Session, project_id: uuid.UUID) -> tuple[set[uuid.UUID], set[uuid.UUID]]:
    rows = db.scalars(select(ProjectEligibility).where(ProjectEligibility.project_id == project_id)).all()
    return {r.type_id for r in rows if r.type_id}, {r.purpose_id for r in rows if r.purpose_id}


def save_funding(db: Session, prj: Project, version: int, body: FundingIn, actor: Actor) -> Project:
    if not prj.is_funding:
        raise bad_request("Förderangaben gibt es nur für Förderprojekte (unter Klassifikation kennzeichnen).")
    if version != prj.version:
        raise conflict()
    errors: dict[str, str] = {}
    if not body.funder:
        errors["funder"] = "Bitte den Fördergeber angeben"
    if body.budget is None:
        errors["budget"] = "Bitte das bewilligte Budget angeben"
    types = set(body.eligible_type_ids)
    purposes = set(body.eligible_purpose_ids)
    if types and len(db.scalars(select(ClassType.id).where(ClassType.id.in_(types))).all()) != len(types):
        errors["eligible_type_ids"] = "Unbekannte Kosten-/Erlösart"
    if purposes and len(db.scalars(select(ClassPurpose.id).where(ClassPurpose.id.in_(purposes))).all()) != len(
        purposes
    ):
        errors["eligible_purpose_ids"] = "Unbekannte Verwendung"
    if errors:
        raise bad_request("Bitte die markierten Angaben prüfen.", errors)
    prj.funder, prj.file_reference, prj.budget, prj.own_share = (
        body.funder,
        body.file_reference,
        body.budget,
        body.own_share,
    )
    prj.report_date, prj.retain_until, prj.funding_note = body.report_date, body.retain_until, body.funding_note
    old_types, old_purposes = eligibility(db, prj.id)
    if (old_types, old_purposes) != (types, purposes):
        for row in db.scalars(select(ProjectEligibility).where(ProjectEligibility.project_id == prj.id)):
            db.delete(row)
        db.flush()
        for t in sorted(types):
            db.add(ProjectEligibility(project_id=prj.id, type_id=t))
        for p in sorted(purposes):
            db.add(ProjectEligibility(project_id=prj.id, purpose_id=p))
    flag_modified(prj, "funding_note")  # Version auch bei reiner Änderung der förderfähigen Arten erhöhen
    db.flush()
    audit.record(
        db,
        "accounting.project.funding_saved",
        actor,
        object_type="project",
        object_id=prj.id,
        details={
            "code": prj.code,
            "funder": prj.funder,
            "budget": str(prj.budget) if prj.budget is not None else None,
            "eligible_types": len(types),
            "eligible_purposes": len(purposes),
        },
    )
    return prj


def project_documents(db: Session, project_id: uuid.UUID) -> list[tuple[ProjectDocument, Document]]:
    return list(
        db.execute(
            select(ProjectDocument, Document)
            .join(Document, Document.id == ProjectDocument.document_id)
            .where(ProjectDocument.project_id == project_id)
            .order_by(Document.doc_date, Document.created_at)
        )
        .tuples()
        .all()
    )


def add_document(db: Session, prj: Project, doc: Document, actor: Actor) -> ProjectDocument:
    if not prj.is_funding:
        raise bad_request("Unterlagen gibt es nur für Förderprojekte.")
    if doc.discarded_at is not None:
        raise bad_request("Der Beleg wurde verworfen.")
    if doc.redacted_of_id is not None:
        raise bad_request("Eine geschwärzte Kopie lässt sich nicht als Projektunterlage ablegen.")
    exists = db.scalar(
        select(ProjectDocument).where(ProjectDocument.project_id == prj.id, ProjectDocument.document_id == doc.id)
    )
    if exists is not None:
        raise bad_request("Das Dokument ist bereits beim Projekt abgelegt.")
    link = ProjectDocument(project_id=prj.id, document_id=doc.id, created_by=actor.user_id)
    db.add(link)
    if doc.first_linked_at is None:
        doc.first_linked_at = utcnow()  # abgelegt ist verwendet: nicht mehr verwerfbar (M-7)
    db.flush()
    audit.record(
        db, "accounting.project.document_added", actor, object_type="project", object_id=prj.id,
        details={"document_id": str(doc.id), "type": doc.doc_type},
    )  # fmt: skip
    return link


def remove_document(db: Session, link: ProjectDocument, reason: str, actor: Actor) -> None:
    reason = _clean(reason) or ""
    if len(reason) < 3:
        raise bad_request("Bitte einen Grund angeben.", {"reason": "Pflichtangabe"})
    db.delete(link)
    db.flush()
    audit.record(
        db, "accounting.project.document_removed", actor, object_type="project", object_id=link.project_id,
        details={"document_id": str(link.document_id), "reason": reason},
    )  # fmt: skip


# ------------------------------------------------------------------------------------------- Übersicht


@dataclass
class FundingRow:
    number: int
    transaction_id: uuid.UUID
    split_id: uuid.UUID
    position: int
    booking_date: date
    value_date: date | None
    account_name: str
    account_kind: str
    counterparty: str | None
    purpose_text: str | None
    bank_reference: str | None
    receipt_number: str | None
    finalized: bool
    tx_amount: Decimal
    amount: Decimal
    category: str
    type: str
    purpose: str
    comment: str | None
    receipts: list[rp.DocRef] = field(default_factory=list)
    statements: list[rp.DocRef] = field(default_factory=list)
    receipt_not_needed: bool = False
    #: None = keine förderfähigen Arten hinterlegt oder Einnahme
    eligible: bool | None = None

    @property
    def receipt_ok(self) -> bool:
        return bool(self.receipts) or self.receipt_not_needed

    @property
    def payment_ok(self) -> bool:
        return self.account_kind == "cash" or bool(self.statements)

    @property
    def missing(self) -> list[str]:
        out = []
        if not self.receipt_ok:
            out.append("Beleg fehlt")
        if not self.payment_ok:
            out.append("Kontoauszug fehlt")
        return out


@dataclass
class FundingOverview:
    project: Project
    date_from: date
    date_to: date
    rows: list[FundingRow]
    income: Decimal
    expense: Decimal
    eligible_labels: list[str]
    documents: list[tuple[ProjectDocument, Document]]
    period_closed: bool
    created: str

    @property
    def balance(self) -> Decimal:
        """Restmittel: zweckgebundene Einnahmen minus Ausgaben."""
        return self.income - self.expense

    @property
    def budget_remaining(self) -> Decimal | None:
        return None if self.project.budget is None else self.project.budget - self.expense

    @property
    def missing_count(self) -> int:
        return sum(1 for r in self.rows if r.missing)

    @property
    def not_finalized(self) -> int:
        return sum(1 for r in self.rows if not r.finalized)

    @property
    def not_eligible(self) -> int:
        return sum(1 for r in self.rows if r.eligible is False)

    @property
    def complete(self) -> bool:
        """Vollständig nur, wenn keine Position ohne Beleg oder Zahlungsnachweis ist (V-D-04)."""
        return self.missing_count == 0


def default_range(prj: Project) -> tuple[date, date]:
    today = berlin_today()
    end = prj.report_date or prj.ends_on or today
    start = prj.starts_on or date(end.year, 1, 1)
    return start, end


def _closed(db: Session, date_from: date, date_to: date) -> bool:
    locks = db.scalars(select(PeriodLock).where(PeriodLock.reopened_at.is_(None))).all()
    return not rp._gaps([(lk.date_from, lk.date_to) for lk in locks], date_from, date_to)


def overview(db: Session, prj: Project, date_from: date, date_to: date) -> FundingOverview:
    if date_to < date_from:
        raise bad_request("Das Ende liegt vor dem Beginn.", {"date_to": "Vor dem Beginn"})
    rows_db = db.execute(
        select(BookingSplit, Booking, AccountTransaction, FinanceAccount, ClassCategory, ClassType, ClassPurpose)
        .join(Booking, and_(Booking.id == BookingSplit.booking_id, Booking.superseded_at.is_(None)))
        .join(AccountTransaction, AccountTransaction.id == Booking.transaction_id)
        .join(FinanceAccount, FinanceAccount.id == AccountTransaction.account_id)
        .join(ClassCategory, ClassCategory.id == BookingSplit.category_id)
        .join(ClassType, ClassType.id == BookingSplit.type_id)
        .join(ClassPurpose, ClassPurpose.id == BookingSplit.purpose_id)
        .where(
            BookingSplit.project_id == prj.id,
            ~accounting.neutral_expr(),
            AccountTransaction.booking_date >= date_from,
            AccountTransaction.booking_date <= date_to,
        )
        .order_by(AccountTransaction.booking_date, AccountTransaction.created_at, BookingSplit.position)
    ).all()
    tx_ids = list({r[2].id for r in rows_db})
    docs: dict[uuid.UUID, list[tuple[Document, str]]] = {}
    if tx_ids:
        for tx_id, doc, source in db.execute(
            select(DocumentLink.transaction_id, Document, DocumentLink.source)
            .join(Document, Document.id == DocumentLink.document_id)
            .where(DocumentLink.transaction_id.in_(tx_ids), Document.discarded_at.is_(None))
            .order_by(Document.doc_date, Document.created_at)
        ).all():
            docs.setdefault(tx_id, []).append((doc, source))
    exempt = (
        set(db.scalars(select(ReceiptExemption.transaction_id).where(ReceiptExemption.transaction_id.in_(tx_ids))))
        if tx_ids
        else set()
    )
    el_types, el_purposes = eligibility(db, prj.id)
    has_rules = bool(el_types or el_purposes)
    out: list[FundingRow] = []
    income = expense = ZERO
    for n, (sp, bk, tx, acc, cat, typ, pur) in enumerate(rows_db, start=1):
        rec: list[rp.DocRef] = []
        stm: list[rp.DocRef] = []
        for doc, _source in docs.get(tx.id, []):
            ref = rp.DocRef(doc.id, _doc_label(doc), doc.doc_type)
            (stm if doc.doc_type == "bank_statement" else rec).append(ref)
        amount = rp.money(sp.amount)
        if amount > 0:
            income += amount
        else:
            expense -= amount
        eligible = None
        if has_rules and amount < 0:
            eligible = typ.id in el_types or pur.id in el_purposes
        out.append(
            FundingRow(
                number=n,
                transaction_id=tx.id,
                split_id=sp.id,
                position=sp.position,
                booking_date=tx.booking_date,
                value_date=tx.value_date,
                account_name=acc.name,
                account_kind=acc.kind,
                counterparty=tx.counterparty_name,
                purpose_text=tx.purpose or tx.booking_text,
                bank_reference=tx.bank_reference or tx.end_to_end_id,
                receipt_number=bk.receipt_number,
                finalized=bk.status == "finalized",
                tx_amount=rp.money(tx.amount),
                amount=amount,
                category=f"{cat.code} {cat.name}",
                type=f"{typ.code} {typ.name}",
                purpose=f"{pur.code} {pur.name}",
                comment=sp.comment,
                receipts=rec,
                statements=stm,
                receipt_not_needed=tx.id in exempt,
                eligible=eligible,
            )
        )
    labels = [f"{t.code} {t.name}" for t in db.scalars(select(ClassType).where(ClassType.id.in_(el_types)))] + [
        f"{p.code} {p.name}" for p in db.scalars(select(ClassPurpose).where(ClassPurpose.id.in_(el_purposes)))
    ]
    return FundingOverview(
        project=prj,
        date_from=date_from,
        date_to=date_to,
        rows=out,
        income=income,
        expense=expense,
        eligible_labels=sorted(labels),
        documents=project_documents(db, prj.id),
        period_closed=_closed(db, date_from, date_to),
        created=rp.created_label(),
    )


def _doc_label(doc: Document) -> str:
    label = receipts.TYPE_LABELS.get(doc.doc_type, doc.doc_type)
    if doc.number:
        label += f" {doc.number}"
    elif doc.statement_number:
        label += f" Nr. {doc.statement_number}"
    if doc.doc_type == "bank_statement" and doc.period_from and doc.period_to:
        label += f" ({rp.fmt_date(doc.period_from)}–{rp.fmt_date(doc.period_to)})"
    return label


def funding_projects(db: Session) -> list[Project]:
    return list(
        db.scalars(select(Project).where(Project.is_funding.is_(True)).order_by(Project.sort_order, Project.code))
    )


# ------------------------------------------------------------------------------------------- Ausgaben


def master_lines(ov: FundingOverview) -> list[str]:
    p = ov.project
    out = [f"Projekt: {p.code} {p.name}"]
    if p.funder:
        out.append(f"Fördergeber: {p.funder}")
    if p.file_reference:
        out.append(f"Aktenzeichen/Bescheid: {p.file_reference}")
    if p.starts_on or p.ends_on:
        out.append(f"Laufzeit: {rp.fmt_date(p.starts_on) or 'offen'} bis {rp.fmt_date(p.ends_on) or 'offen'}")
    out.append(f"Berichtszeitraum: {rp.fmt_date(ov.date_from)} bis {rp.fmt_date(ov.date_to)} (Stichtag)")
    return out


def rows_csv(ov: FundingOverview, fmt: str = "csv") -> bytes:
    headers = [
        "Nr.",
        "Buchungstag",
        "Wertstellung",
        "Konto",
        "Belegnummer",
        "Empfänger/Zahler",
        "Zweck",
        "Gesamtbetrag",
        "Projektanteil",
        "Kategorie",
        "Kosten-/Erlösart",
        "Verwendung",
        "Belege",
        "Kontoauszug",
        "Fehlende Nachweise",
        "Förderfähig hinterlegt",
        "Festgeschrieben",
        "Umsatz-ID",
        "Bankreferenz",
        "Kommentar",
    ]
    rows = [
        [
            r.number,
            rp.fmt_date(r.booking_date),
            rp.fmt_date(r.value_date),
            r.account_name,
            r.receipt_number or "",
            r.counterparty or "",
            r.purpose_text or "",
            rp.fmt_money(r.tx_amount),
            rp.fmt_money(r.amount),
            r.category,
            r.type,
            r.purpose,
            ", ".join(d.label for d in r.receipts) or ("nicht nötig" if r.receipt_not_needed else ""),
            ", ".join(d.label for d in r.statements) or ("Kassenbuch" if r.account_kind == "cash" else ""),
            ", ".join(r.missing),
            "" if r.eligible is None else ("ja" if r.eligible else "nein"),
            "ja" if r.finalized else "nein",
            str(r.transaction_id),
            r.bank_reference or "",
            r.comment or "",
        ]
        for r in ov.rows
    ]
    status = "vollständig" if ov.complete else f"UNVOLLSTÄNDIG ({ov.missing_count} Positionen ohne Nachweis)"
    pre = [
        ["Förderprojekt – Belegliste"],
        *[[x] for x in master_lines(ov)],
        [f"Nachweise: {status}"],
        [f"Erstellt am {ov.created}"],
        [],
    ]
    return rp.table_file(fmt, headers, rows, pre, sheet="Belegliste")


def summary_rows(ov: FundingOverview) -> list[tuple[str, str]]:
    p = ov.project
    rows = [
        ("Zweckgebundene Einnahmen", rp.fmt_money(ov.income)),
        ("Ausgaben", rp.fmt_money(ov.expense)),
        ("Restmittel (Einnahmen minus Ausgaben)", rp.fmt_money(ov.balance)),
    ]
    if p.budget is not None:
        rows += [
            ("Bewilligtes Budget", rp.fmt_money(p.budget)),
            ("Budget noch verfügbar (Budget minus Ausgaben)", rp.fmt_money(ov.budget_remaining)),
        ]
    if p.own_share is not None:
        rows.append(("Eigenanteil laut Bescheid", rp.fmt_money(p.own_share)))
    rows += [
        ("Positionen", str(len(ov.rows))),
        ("Positionen ohne Beleg oder Zahlungsnachweis", str(ov.missing_count)),
        ("Positionen nicht festgeschrieben", str(ov.not_finalized)),
    ]
    if ov.eligible_labels:
        rows.append(("Ausgaben außerhalb der hinterlegten förderfähigen Arten", str(ov.not_eligible)))
    return rows


_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


def _safe(name: str) -> str:
    base = _SAFE.sub("_", name).strip("._") or "datei"
    return base[:80]


@dataclass
class _Entry:
    path: str
    data: bytes
    kind: str
    document_id: uuid.UUID | None = None
    positions: list[int] = field(default_factory=list)
    transactions: list[uuid.UUID] = field(default_factory=list)
    redacted: bool = False


def redacted_copy(db: Session, doc_id: uuid.UUID) -> Document | None:
    return db.scalar(
        select(Document)
        .where(Document.redacted_of_id == doc_id, Document.discarded_at.is_(None))
        .order_by(Document.created_at.desc())
        .limit(1)
    )


def package(db: Session, ov: FundingOverview, overview_pdf: bytes, *, redacted: bool = False) -> tuple[bytes, int]:
    """Nachweispaket als ZIP; zweiter Wert: Zahl der Dateien ohne Manifest."""
    entries: list[_Entry] = [
        _Entry("00_Uebersicht.pdf", overview_pdf, "Übersicht"),
        _Entry("01_Belegliste.csv", rows_csv(ov), "Belegliste"),
    ]
    by_doc: dict[uuid.UUID, _Entry] = {}
    for r in ov.rows:
        for ref, folder in [(d, "Belege") for d in r.receipts] + [(d, "Kontoauszuege") for d in r.statements]:
            ent = by_doc.get(ref.id)
            if ent is None:
                doc = db.get(Document, ref.id)
                assert doc is not None
                src, is_copy = doc, False
                if redacted:
                    copy = redacted_copy(db, doc.id)
                    if copy is not None:
                        src, is_copy = copy, True
                prefix = "GESCHWAERZT_" if is_copy else ""
                name = f"{folder}/{r.number:03d}_{prefix}{_safe(src.file_name)}"
                ent = _Entry(name, receipts.read_file(src), ref.label, doc.id, redacted=is_copy)
                by_doc[ref.id] = ent
                entries.append(ent)
            if r.number not in ent.positions:
                ent.positions.append(r.number)
            if r.transaction_id not in ent.transactions:
                ent.transactions.append(r.transaction_id)
    for _link, doc in ov.documents:
        if doc.discarded_at is not None:
            continue
        entries.append(
            _Entry(f"Projektunterlagen/{_safe(doc.file_name)}", receipts.read_file(doc), _doc_label(doc), doc.id)
        )
    seen: set[str] = set()
    for e in entries:
        base, n = e.path, 2
        while e.path in seen:
            stem, dot, ext = base.rpartition(".")
            e.path = f"{stem}_{n}.{ext}" if dot else f"{base}_{n}"
            n += 1
        seen.add(e.path)
    manifest = rp.to_csv(
        ["Datei", "Art", "Beleg-ID", "Positionen", "Umsatz-IDs", "SHA-256", "Größe (Byte)", "Hinweis"],
        [
            [
                e.path,
                e.kind,
                str(e.document_id or ""),
                ", ".join(str(p) for p in e.positions),
                ", ".join(str(t) for t in e.transactions),
                hashlib.sha256(e.data).hexdigest(),
                str(len(e.data)),
                "geschwärzte Kopie, Original intern" if e.redacted else ("Original" if e.document_id else ""),
            ]
            for e in entries
        ],
        preamble=[
            ["Manifest des Nachweispakets"],
            *[[x] for x in master_lines(ov)],
            [
                "Nachweise: "
                + ("vollständig" if ov.complete else f"UNVOLLSTÄNDIG ({ov.missing_count} Positionen ohne Nachweis)")
            ],
            [f"Zeitraum abgeschlossen: {'ja' if ov.period_closed else 'nein'}"],
            [f"Positionen festgeschrieben: {len(ov.rows) - ov.not_finalized} von {len(ov.rows)}"],
            [f"Erstellt am {ov.created}"],
            [],
        ],
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for e in entries:
            zf.writestr(e.path, e.data)
        zf.writestr("MANIFEST.csv", manifest)
    return buf.getvalue(), len(entries)
