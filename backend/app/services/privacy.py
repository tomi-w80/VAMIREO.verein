"""Löschliste nach dem Löschkonzept (Phase 0.5.5, OE-15, docs/DATENSCHUTZ.md §4, Festlegungen Q-1 bis Q-10).

Die Anwendung löscht nichts selbst. Sie berechnet, welche Personen und Bankverbindungen fällig sind, und zeigt sie in
der Liste „Zur Löschung fällig“. Eine Person mit ``privacy.deletions`` schlägt vor, eine zweite gibt frei; erst dann
wird anonymisiert bzw. werden die Bankdaten gelöscht (Vier-Augen-Prinzip, immer).

Fristen (OE-15):

- Personen: 3 Jahre nach Ende des Bezugsjahres, also ab dem 1. Januar des vierten Folgejahres. Bezugsjahr ist das
  späteste Jahr aus Austritt, letzter Rechnung und letzter Zahlung, bei Kontakten ohne Mitgliedschaft und ohne Vorgang
  das Jahr der Anlage (Q-2). Mitglieder ohne Austrittsdatum sind nie fällig.
- Bankverbindungen und Mandate: 14 Monate nach dem letzten Einzug bzw. nach dem Ende der Nutzung (Gültig bis,
  Austritt, Ende aller Mandate durch Widerruf, Verfall oder Nutzung eines Einmalmandats) (Q-3).

Eine fällige Person oder Bankverbindung ist gesperrt, solange offene Posten, Rechnungsentwürfe, laufende Lastschriften
oder Beitragszuordnungen bestehen, die sie für andere Mitglieder bezahlt (Q-4). Die Sperre wird bei der Freigabe erneut
geprüft.

Ab 0.6.2 (W-13): abgelehnte und zurückgezogene Anträge aus dem Mitgliederportal (Aufnahmeanträge und Anträge auf
Beitragsänderung) 6 Monate nach der Entscheidung. Ausgeführt wird der Antrag mit Verlauf (und Nachweis) gelöscht.
Angenommene Aufnahmeanträge und alle Anträge auf Beitragsänderung eines Mitglieds werden mit der Anonymisierung der
Person gelöscht.

Ab 0.9.3 (LB-1 bis LB-4): Buchhaltungsunterlagen als ein Eintrag je Kalenderjahr, siehe
``app.services.records_retention``.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.core.errors import bad_request, conflict, not_found
from app.core.ids import uuid7
from app.core.time import berlin_today, to_berlin, utcnow
from app.models import (
    AccountTransaction,
    Circular,
    Contact,
    ContactPerson,
    ContributionChangeRequest,
    DeletionRequest,
    DirectDebitBatch,
    DirectDebitItem,
    ExternalIdentity,
    ImportRow,
    Invoice,
    MemberBankAccount,
    MemberContribution,
    MembershipApplication,
    PaymentAllocation,
    SepaMandate,
)
from app.services import audit, notifications
from app.services import finance as fin
from app.services import mandates as mandsvc
from app.services import records_retention as rec_svc
from app.services.audit import Actor

CONTACT_YEARS = 3
BANK_MONTHS = 14
#: Abgelehnte und zurückgezogene Anträge aus dem Portal (W-13)
APPLICATION_MONTHS = 6
#: Bezeichnung eines anonymisierten Kontakts (Nachname ist Pflicht)
ANONYMIZED_NAME = "Anonymisiert"
ARCHIVE_REASON = "Anonymisiert nach dem Löschkonzept"
REVOKE_REASON = "Bankdaten nach dem Löschkonzept gelöscht"
#: Höchstens so lange lässt sich ein Fall zurückstellen
MAX_DEFER_YEARS = 5

KIND_LABELS = {
    "contact": "Person anonymisieren",
    "bank_account": "Bankverbindung und Mandate löschen",
    "application": "Aufnahmeantrag löschen",
    "change_request": "Antrag auf Beitragsänderung löschen",
    "circular": "Rundschreiben löschen (Text, Anhänge, Empfänger)",
    "records": "Buchhaltungsunterlagen bereinigen (Dateien und Personenbezug)",
}

#: Felder eines Kontakts mit Personenbezug, die beim Anonymisieren geleert werden (Q-5)
CLEARED_CONTACT_FIELDS = (
    "salutation",
    "title",
    "first_name",
    "name_addition",
    "street",
    "country",
    "postal_code",
    "city",
    "district",
    "einvoice_buyer_reference",
    "einvoice_email",
    "phone1",
    "phone2",
    "fax",
    "mobile",
    "email",
    "website",
    "birth_date",
    "marital_status",
    "notes",
    "newsletter_consent_on",
    "newsletter_consent_source",
    "newsletter_withdrawn_on",
    "guardian_consent_on",
)


def _fmt(d: date) -> str:
    return d.strftime("%d.%m.%Y")


def due_after_years(year: int) -> date:
    """Fälligkeit „3 Jahre nach Ende des Jahres“: 1. Januar des vierten Folgejahres."""
    return date(year + CONTACT_YEARS + 1, 1, 1)


# ------------------------------------------------------------------------------------------------- Fälligkeit


@dataclass
class Candidate:
    kind: str
    #: Leer nur bei Aufnahmeanträgen
    contact: Contact | None
    due_on: date
    basis: str
    account: MemberBankAccount | None = None
    blockers: list[str] = field(default_factory=list)
    #: Zurückgestellt bis (nur in der Übersicht der zurückgestellten Fälle)
    deferred: DeletionRequest | None = None
    application: MembershipApplication | None = None
    change_request: ContributionChangeRequest | None = None
    circular: Circular | None = None
    #: Buchhaltungsunterlagen eines Kalenderjahres (ab 0.9.3)
    records: rec_svc.YearRecords | None = None

    @property
    def object_id(self) -> uuid.UUID:
        if self.records is not None:
            return rec_svc.year_key(self.records.year)
        for obj in (self.application, self.change_request, self.circular, self.account, self.contact):
            if obj is not None:
                return obj.id
        raise AssertionError("Candidate ohne Gegenstand")  # pragma: no cover

    @property
    def key(self) -> tuple[str, uuid.UUID]:
        return (self.kind, self.object_id)

    @property
    def reference(self) -> str | None:
        if self.records is not None:
            return str(self.records.year)
        if self.circular is not None:
            return self.circular.number
        obj = self.application or self.change_request
        return obj.reference if obj else None

    @property
    def sort_name(self) -> str:
        if self.records is not None:
            return str(self.records.year)
        if self.circular is not None:
            return self.circular.subject
        if self.application is not None:
            return self.application.last_name
        return self.contact.last_name if self.contact else ""


def request_key(r: DeletionRequest) -> tuple[str, uuid.UUID]:
    if r.records_year is not None:
        return (r.kind, rec_svc.year_key(r.records_year))
    obj = r.application_id or r.change_request_id or r.circular_id or r.bank_account_id or r.contact_id
    assert obj is not None
    return (r.kind, obj)


def _activity_years(db: Session, contact_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    """Spätestes Jahr einer Rechnung oder Zahlung je Kontakt (als Mitglied oder Empfänger)."""
    out: dict[uuid.UUID, int] = {}
    if not contact_ids:
        return out

    def bump(cid: uuid.UUID | None, d: date | None) -> None:
        if cid is not None and d is not None and d.year > out.get(cid, 0):
            out[cid] = d.year

    for col in (Invoice.contact_id, Invoice.recipient_contact_id):
        rows = db.execute(
            select(col, func.max(Invoice.invoice_date))
            .where(col.in_(contact_ids), Invoice.status != "discarded")
            .group_by(col)
        )
        for cid, d in rows:
            bump(cid, d)
        pay = db.execute(
            select(col, func.max(AccountTransaction.booking_date))
            .select_from(PaymentAllocation)
            .join(Invoice, Invoice.id == PaymentAllocation.invoice_id)
            .join(AccountTransaction, AccountTransaction.id == PaymentAllocation.transaction_id)
            .where(col.in_(contact_ids), PaymentAllocation.released_at.is_(None))
            .group_by(col)
        )
        for cid, d in pay:
            bump(cid, d)
    return out


def _contact_blockers(db: Session, contact_ids: list[uuid.UUID], today: date) -> dict[uuid.UUID, list[str]]:
    out: dict[uuid.UUID, list[str]] = {c: [] for c in contact_ids}
    if not contact_ids:
        return out
    involved = or_(Invoice.contact_id.in_(contact_ids), Invoice.recipient_contact_id.in_(contact_ids))
    open_amount, _paid = fin._open_amount_sql()
    seen_open: set[uuid.UUID] = set()
    seen_draft: set[uuid.UUID] = set()
    for inv_contact, recipient, status, amount in db.execute(
        select(Invoice.contact_id, Invoice.recipient_contact_id, Invoice.status, open_amount).where(
            involved, Invoice.status.in_(("draft", "approved", "finalized"))
        )
    ):
        for cid in {inv_contact, recipient} & set(contact_ids):
            if status == "finalized" and amount != 0 and cid not in seen_open:
                seen_open.add(cid)
                out[cid].append("Offene Posten (Forderung oder Guthaben)")
            elif status in ("draft", "approved") and cid not in seen_draft:
                seen_draft.add(cid)
                out[cid].append("Rechnungsentwurf vorhanden")
    pending = db.execute(
        select(SepaMandate.contact_id)
        .join(DirectDebitItem, DirectDebitItem.mandate_id == SepaMandate.id)
        .join(DirectDebitBatch, DirectDebitBatch.id == DirectDebitItem.batch_id)
        .where(
            SepaMandate.contact_id.in_(contact_ids),
            DirectDebitItem.status == "pending",
            DirectDebitBatch.status != "cancelled",
        )
        .distinct()
    )
    for (cid,) in pending:
        out[cid].append("Lastschrift läuft")
    payer = db.execute(
        select(MemberContribution.payer_contact_id)
        .where(
            MemberContribution.payer_contact_id.in_(contact_ids),
            MemberContribution.contact_id != MemberContribution.payer_contact_id,
            or_(MemberContribution.valid_to.is_(None), MemberContribution.valid_to >= today),
        )
        .distinct()
    )
    for (cid,) in payer:
        if cid is not None:
            out[cid].append("Zahlt Beiträge für ein anderes Mitglied")
    return out


def contact_candidates(db: Session, today: date, *, contact_id: uuid.UUID | None = None) -> list[Candidate]:
    """Personen, deren Frist abgelaufen ist (mit Sperrgründen)."""
    stmt = select(Contact).where(
        Contact.anonymized_at.is_(None),
        or_(Contact.is_member.is_(False), Contact.exit_date.is_not(None)),
    )
    if contact_id is not None:
        stmt = stmt.where(Contact.id == contact_id)
    contacts = list(db.scalars(stmt))
    activity = _activity_years(db, [c.id for c in contacts])
    due: list[Candidate] = []
    for c in contacts:
        if c.is_member and (c.exit_date is None or c.exit_date > today):
            continue
        options: list[tuple[int, str]] = []
        if c.exit_date is not None:
            options.append((c.exit_date.year, f"Austritt {_fmt(c.exit_date)}"))
        if c.id in activity:
            options.append((activity[c.id], f"Letzte Rechnung oder Zahlung {activity[c.id]}"))
        if not c.is_member:
            created = to_berlin(c.created_at).year
            options.append((created, f"Angelegt {created}"))
        year, basis = max(options, key=lambda o: o[0])
        due_on = due_after_years(year)
        if due_on <= today:
            due.append(Candidate("contact", c, due_on, basis))
    blockers = _contact_blockers(db, [c.contact.id for c in due if c.contact is not None], today)
    for cand in due:
        assert cand.contact is not None
        cand.blockers = blockers[cand.contact.id]
    return due


def _mandate_end(m: SepaMandate, today: date) -> date | None:
    """Ende eines Mandats (Widerruf, Verfall, genutztes Einmalmandat); None = noch nutzbar."""
    st = mandsvc.status(m, today)
    if st == "revoked":
        return m.revoked_on
    if st == "used":
        return m.last_used_on
    if st == "expired":
        return mandsvc.expires_on(m)
    return None


def bank_candidates(db: Session, today: date, *, account_id: uuid.UUID | None = None) -> list[Candidate]:
    """Bankverbindungen, deren Frist von 14 Monaten abgelaufen ist (mit Sperrgründen)."""
    stmt = (
        select(MemberBankAccount, Contact)
        .join(Contact, Contact.id == MemberBankAccount.contact_id)
        .where(MemberBankAccount.erased_at.is_(None), Contact.anonymized_at.is_(None))
    )
    if account_id is not None:
        stmt = stmt.where(MemberBankAccount.id == account_id)
    rows = list(db.execute(stmt).tuples())
    by_account: dict[uuid.UUID, list[SepaMandate]] = {}
    if rows:
        for m in db.scalars(select(SepaMandate).where(SepaMandate.bank_account_id.in_([a.id for a, _c in rows]))):
            by_account.setdefault(m.bank_account_id, []).append(m)
    due: list[Candidate] = []
    for acc, c in rows:
        mandates = by_account.get(acc.id, [])
        ends: list[tuple[date, str]] = []
        if acc.valid_to is not None and acc.valid_to <= today:
            ends.append((acc.valid_to, f"Gültig bis {_fmt(acc.valid_to)}"))
        if c.exit_date is not None and c.exit_date <= today:
            ends.append((c.exit_date, f"Austritt {_fmt(c.exit_date)}"))
        mandate_ends = [_mandate_end(m, today) for m in mandates]
        if mandates and all(e is not None for e in mandate_ends):
            last = max(e for e in mandate_ends if e is not None)
            ends.append((last, f"Mandat beendet {_fmt(last)}"))
        if not ends:
            continue
        ref, basis = min(ends, key=lambda e: e[0])
        for m in mandates:
            for d, label in ((m.last_used_on, "Letzter Einzug"), (m.revoked_on, "Mandat widerrufen")):
                if d is not None and d > ref:
                    ref, basis = d, f"{label} {_fmt(d)}"
        due_on = mandsvc.add_months(ref, BANK_MONTHS)
        if due_on <= today:
            due.append(Candidate("bank_account", c, due_on, basis, account=acc))
    if due:
        pending = set(
            db.scalars(
                select(SepaMandate.bank_account_id)
                .join(DirectDebitItem, DirectDebitItem.mandate_id == SepaMandate.id)
                .join(DirectDebitBatch, DirectDebitBatch.id == DirectDebitItem.batch_id)
                .where(
                    SepaMandate.bank_account_id.in_([d.account.id for d in due if d.account]),
                    DirectDebitItem.status == "pending",
                    DirectDebitBatch.status != "cancelled",
                )
            )
        )
        for cand in due:
            if cand.account and cand.account.id in pending:
                cand.blockers.append("Lastschrift läuft")
    return due


def _decided_label(status: str, decided: date) -> str:
    return ("Abgelehnt " if status == "rejected" else "Zurückgezogen ") + _fmt(decided)


def _application_due(decided_at: datetime) -> date:
    return mandsvc.add_months(to_berlin(decided_at).date(), APPLICATION_MONTHS)


def application_candidates(db: Session, today: date, *, application_id: uuid.UUID | None = None) -> list[Candidate]:
    """Abgelehnte und zurückgezogene Aufnahmeanträge 6 Monate nach der Entscheidung (W-13)."""
    stmt = select(MembershipApplication).where(
        MembershipApplication.status.in_(("rejected", "withdrawn")), MembershipApplication.decided_at.is_not(None)
    )
    if application_id is not None:
        stmt = stmt.where(MembershipApplication.id == application_id)
    out: list[Candidate] = []
    for app in db.scalars(stmt):
        assert app.decided_at is not None
        due_on = _application_due(app.decided_at)
        if due_on <= today:
            basis = _decided_label(app.status, to_berlin(app.decided_at).date())
            out.append(Candidate("application", None, due_on, basis, application=app))
    return out


def change_candidates(db: Session, today: date, *, change_request_id: uuid.UUID | None = None) -> list[Candidate]:
    """Abgelehnte und zurückgezogene Anträge auf Beitragsänderung 6 Monate nach der Entscheidung (W-13)."""
    stmt = select(ContributionChangeRequest).where(
        ContributionChangeRequest.status.in_(("rejected", "withdrawn")),
        ContributionChangeRequest.decided_at.is_not(None),
    )
    if change_request_id is not None:
        stmt = stmt.where(ContributionChangeRequest.id == change_request_id)
    out: list[Candidate] = []
    for req in db.scalars(stmt):
        assert req.decided_at is not None
        due_on = _application_due(req.decided_at)
        if due_on <= today:
            contact = db.get(Contact, req.contact_id)
            basis = _decided_label(req.status, to_berlin(req.decided_at).date())
            out.append(Candidate("change_request", contact, due_on, basis, change_request=req))
    return out


def circular_candidates(db: Session, today: date, *, circular_id: uuid.UUID | None = None) -> list[Candidate]:
    """Versendete Rundschreiben 3 Jahre nach Ende des Versandjahres (G-8)."""
    from app.services import circulars

    stmt = select(Circular).where(Circular.status == "sent", Circular.purged_at.is_(None))
    if circular_id is not None:
        stmt = stmt.where(Circular.id == circular_id)
    out: list[Candidate] = []
    for c in db.scalars(stmt):
        due_on = circulars.due_on(c)
        if due_on <= today:
            assert c.sent_at is not None
            basis = f"Versendet {_fmt(to_berlin(c.sent_at).date())}"
            out.append(Candidate("circular", None, due_on, basis, circular=c))
    return out


def records_candidates(db: Session, today: date, *, year: int | None = None) -> list[Candidate]:
    """Buchhaltungsunterlagen je Kalenderjahr nach Ablauf der Aufbewahrungsfrist (0.9.3, LB-1)."""
    return [
        Candidate("records", None, y.due_on, y.basis, blockers=y.blockers, records=y)
        for y in rec_svc.candidates(db, today, year=year)
    ]


def _deferrals(db: Session, today: date) -> dict[tuple[str, uuid.UUID], DeletionRequest]:
    """Zurückgestellte Fälle, deren Datum noch nicht erreicht ist (neuester je Fall)."""
    out: dict[tuple[str, uuid.UUID], DeletionRequest] = {}
    for r in db.scalars(
        select(DeletionRequest)
        .where(DeletionRequest.status == "deferred", DeletionRequest.deferred_until > today)
        .order_by(DeletionRequest.decided_at)
    ):
        out[request_key(r)] = r
    return out


def _open_requests(db: Session) -> list[DeletionRequest]:
    return list(
        db.scalars(
            select(DeletionRequest).where(DeletionRequest.status == "proposed").order_by(DeletionRequest.proposed_at)
        )
    )


@dataclass
class Overview:
    candidates: list[Candidate]
    deferred: list[Candidate]
    proposals: list[tuple[DeletionRequest, Candidate | None]]
    history: list[DeletionRequest]


def overview(db: Session, today: date | None = None) -> Overview:
    today = today or berlin_today()
    all_due = (
        contact_candidates(db, today)
        + bank_candidates(db, today)
        + application_candidates(db, today)
        + change_candidates(db, today)
        + circular_candidates(db, today)
        + records_candidates(db, today)
    )
    deferrals = _deferrals(db, today)
    requests = _open_requests(db)
    proposed = {request_key(r) for r in requests}
    by_key = {c.key: c for c in all_due}
    candidates, deferred = [], []
    for c in sorted(all_due, key=lambda c: (c.due_on, c.sort_name)):
        if c.key in proposed:
            continue
        if c.key in deferrals:
            c.deferred = deferrals[c.key]
            deferred.append(c)
        else:
            candidates.append(c)
    history = list(
        db.scalars(
            select(DeletionRequest)
            .where(DeletionRequest.status.in_(("executed", "deferred")))
            .order_by(func.coalesce(DeletionRequest.executed_at, DeletionRequest.decided_at).desc())
            .limit(50)
        )
    )
    proposals = [(r, by_key.get(request_key(r))) for r in requests]
    return Overview(candidates, deferred, proposals, history)


def notify_due(db: Session, today: date | None = None) -> int:
    """Hinweis „Löschliste: fällige Einträge“ an alle mit ``privacy.deletions``, höchstens einmal je Monat (NB-1)."""
    today = today or berlin_today()
    count = len(overview(db, today).candidates)
    if count:
        users = [u.id for u in notifications.users_with_permission(db, "privacy.deletions")]
        notifications.notify(
            db,
            users,
            type="privacy.due",
            text=f"{count} Einträge in der Löschliste sind fällig und warten auf einen Löschvorschlag.",
            dedup_key=f"privacy.due:{today:%Y-%m}",
            link="/datenschutz/loeschliste",
        )
    return count


def _candidate(
    db: Session,
    kind: str,
    contact_id: uuid.UUID | None,
    account_id: uuid.UUID | None,
    today: date,
    *,
    application_id: uuid.UUID | None = None,
    change_request_id: uuid.UUID | None = None,
    circular_id: uuid.UUID | None = None,
    records_year: int | None = None,
) -> Candidate:
    found: list[Candidate]
    if kind == "contact" and contact_id is not None:
        found = contact_candidates(db, today, contact_id=contact_id)
    elif kind == "bank_account" and account_id is not None and contact_id is not None:
        found = [
            c
            for c in bank_candidates(db, today, account_id=account_id)
            if c.contact is not None and c.contact.id == contact_id
        ]
    elif kind == "application" and application_id is not None:
        found = application_candidates(db, today, application_id=application_id)
    elif kind == "change_request" and change_request_id is not None:
        found = change_candidates(db, today, change_request_id=change_request_id)
    elif kind == "circular" and circular_id is not None:
        found = circular_candidates(db, today, circular_id=circular_id)
    elif kind == "records" and records_year is not None:
        found = records_candidates(db, today, year=records_year)
    else:
        raise bad_request("Unzulässige Art des Löschvorgangs.")
    if not found:
        raise bad_request(
            "Dieser Fall ist nicht (mehr) zur Löschung fällig, zum Beispiel wegen eines neuen Vorgangs oder weil er "
            "bereits erledigt ist."
        )
    return found[0]


# ------------------------------------------------------------------------------------------------- Vorgänge


class ProposeIn(BaseModel):
    kind: str
    contact_id: uuid.UUID | None = None
    bank_account_id: uuid.UUID | None = None
    application_id: uuid.UUID | None = None
    change_request_id: uuid.UUID | None = None
    circular_id: uuid.UUID | None = None
    records_year: int | None = None
    note: str | None = Field(default=None, max_length=500)


class DeferIn(BaseModel):
    reason: str = Field(max_length=500)
    until: date


class DeferCandidateIn(DeferIn):
    kind: str
    contact_id: uuid.UUID | None = None
    bank_account_id: uuid.UUID | None = None
    application_id: uuid.UUID | None = None
    change_request_id: uuid.UUID | None = None
    circular_id: uuid.UUID | None = None
    records_year: int | None = None


def _note(v: str | None) -> str | None:
    v = (v or "").strip()
    return v or None


def _details(req: DeletionRequest) -> dict[str, str]:
    d = {"request_id": str(req.id), "kind": req.kind}
    if req.bank_account_id:
        d["bank_account_id"] = str(req.bank_account_id)
    if req.object_reference:
        d["reference"] = req.object_reference
    if req.records_year is not None:
        d["year"] = str(req.records_year)
    return d


def _target(req: DeletionRequest) -> tuple[str, uuid.UUID | None]:
    """Gegenstand im Audit-Protokoll: der Kontakt, bei Aufnahmeanträgen ohne Kontakt der Antrag."""
    if req.contact_id is not None:
        return "contact", req.contact_id
    if req.kind == "circular":
        return "circular", req.circular_id
    if req.kind == "records":
        return "accounting_records", None
    return "membership_application", req.application_id


def _audit(
    db: Session,
    action: str,
    actor: Actor,
    req: DeletionRequest,
    target: tuple[str, uuid.UUID | None] | None = None,
    **extra: Any,
) -> None:
    """Protokoll ohne Namen."""
    object_type, object_id = target or _target(req)
    audit.record(db, action, actor, object_type=object_type, object_id=object_id, details=_details(req) | extra)


def _new_request(cand: Candidate, kind: str, **values: Any) -> DeletionRequest:
    return DeletionRequest(
        id=uuid7(),
        kind=kind,
        contact_id=cand.contact.id if cand.contact else None,
        bank_account_id=cand.account.id if cand.account else None,
        application_id=cand.application.id if cand.application else None,
        change_request_id=cand.change_request.id if cand.change_request else None,
        circular_id=cand.circular.id if cand.circular else None,
        records_year=cand.records.year if cand.records else None,
        object_reference=cand.reference,
        due_on=cand.due_on,
        **values,
    )


def _resolve(db: Session, kind: str, body: ProposeIn | DeferCandidateIn, today: date) -> Candidate:
    return _candidate(
        db,
        kind,
        body.contact_id,
        body.bank_account_id,
        today,
        application_id=body.application_id,
        change_request_id=body.change_request_id,
        circular_id=body.circular_id,
        records_year=body.records_year,
    )


def propose(db: Session, body: ProposeIn, actor: Actor, today: date | None = None) -> DeletionRequest:
    today = today or berlin_today()
    cand = _resolve(db, body.kind, body, today)
    if cand.blockers:
        raise bad_request("Dieser Fall ist gesperrt: " + "; ".join(cand.blockers) + ".")
    if any(request_key(r) == cand.key for r in _open_requests(db)):
        raise bad_request("Für diesen Fall gibt es bereits einen offenen Vorschlag.")
    req = _new_request(cand, body.kind, status="proposed", proposed_by=actor.user_id, proposal_note=_note(body.note))
    db.add(req)
    db.flush()
    _audit(db, "privacy.deletion.proposed", actor, req)
    return req


def get_request(db: Session, request_id: uuid.UUID, *, for_update: bool = False) -> DeletionRequest:
    stmt = select(DeletionRequest).where(DeletionRequest.id == request_id)
    if for_update:
        stmt = stmt.with_for_update()
    req = db.scalar(stmt)
    if req is None:
        raise not_found()
    return req


def _check_defer(body: DeferIn, today: date) -> str:
    errors: dict[str, str] = {}
    reason = body.reason.strip()
    if len(reason) < 3:
        errors["reason"] = "Bitte einen Grund angeben (mindestens 3 Zeichen)"
    if body.until <= today:
        errors["until"] = "Das Datum muss in der Zukunft liegen"
    elif body.until > date(today.year + MAX_DEFER_YEARS, today.month, min(today.day, 28)):
        errors["until"] = f"Höchstens {MAX_DEFER_YEARS} Jahre"
    if errors:
        raise bad_request("Bitte prüfen Sie die markierten Eingaben.", errors)
    return reason


def defer(db: Session, req: DeletionRequest, version: int, body: DeferIn, actor: Actor,
          today: date | None = None) -> DeletionRequest:  # fmt: skip
    """Offenen Vorschlag zurückstellen (auch durch die vorschlagende Person, z. B. als Rücknahme)."""
    today = today or berlin_today()
    if req.version != version:
        raise conflict()
    if req.status != "proposed":
        raise bad_request("Nur offene Vorschläge lassen sich zurückstellen.")
    req.decision_reason = _check_defer(body, today)
    req.status, req.deferred_until = "deferred", body.until
    req.decided_at, req.decided_by = utcnow(), actor.user_id
    db.flush()
    _audit(db, "privacy.deletion.deferred", actor, req, until=body.until.isoformat())
    return req


def defer_candidate(db: Session, body: DeferCandidateIn, actor: Actor, today: date | None = None) -> DeletionRequest:
    """Fälligen Fall ohne Vorschlag zurückstellen, z. B. wegen eines laufenden Verfahrens."""
    today = today or berlin_today()
    cand = _resolve(db, body.kind, body, today)
    reason = _check_defer(body, today)
    now = utcnow()
    req = _new_request(
        cand,
        body.kind,
        status="deferred",
        proposed_by=actor.user_id,
        decided_at=now,
        decided_by=actor.user_id,
        decision_reason=reason,
        deferred_until=body.until,
    )
    db.add(req)
    db.flush()
    _audit(db, "privacy.deletion.deferred", actor, req, until=body.until.isoformat())
    return req


def approve(
    db: Session, req: DeletionRequest, version: int, actor: Actor, today: date | None = None
) -> DeletionRequest:
    """Freigabe durch eine zweite Person; führt die Löschung sofort aus."""
    today = today or berlin_today()
    if req.version != version:
        raise conflict()
    if req.status != "proposed":
        raise bad_request("Dieser Vorschlag ist bereits entschieden.")
    if req.proposed_by == actor.user_id:
        raise bad_request("Die Freigabe muss eine zweite Person erteilen (Vier-Augen-Prinzip).")
    cand = _candidate(
        db,
        req.kind,
        req.contact_id,
        req.bank_account_id,
        today,
        application_id=req.application_id,
        change_request_id=req.change_request_id,
        circular_id=req.circular_id,
        records_year=req.records_year,
    )
    if cand.blockers:
        raise bad_request("Dieser Fall ist inzwischen gesperrt: " + "; ".join(cand.blockers) + ".")
    target = _target(req)
    # Zuerst als ausgeführt kennzeichnen: Beim Löschen eines Antrags leert die Datenbank den Verweis darauf
    now = utcnow()
    req.status, req.approved_by, req.executed_at = "executed", actor.user_id, now
    req.decided_at, req.decided_by = now, actor.user_id
    db.flush()
    if req.kind == "application":
        assert cand.application is not None
        result = delete_application(db, cand.application)
    elif req.kind == "change_request":
        assert cand.change_request is not None
        result = delete_change_requests(db, [cand.change_request.id])
    elif req.kind == "circular":
        from app.services import circulars

        assert cand.circular is not None
        result = circulars.purge(db, cand.circular)
    elif req.kind == "records":
        assert req.records_year is not None
        result = rec_svc.purge_year(db, req.records_year, today)
    else:
        contact = db.scalar(select(Contact).where(Contact.id == req.contact_id).with_for_update())
        assert contact is not None
        if req.kind == "contact":
            result = anonymize_contact(db, contact, actor, today)
        else:
            assert cand.account is not None
            result = erase_bank_account(db, cand.account, actor, today)
    req.result = result
    db.flush()
    db.refresh(req)
    _audit(db, "privacy.deletion.executed", actor, req, target, result=result)
    return req


# ------------------------------------------------------------------------------------------------- Ausführung


def erase_bank_account(db: Session, acc: MemberBankAccount, actor: Actor, today: date) -> dict[str, int]:
    """IBAN, BIC, Kontoinhaber und Bank löschen, Mandate widerrufen und ihre Angaben leeren (Q-6).

    Bleiben: Gültigkeitszeitraum der Verbindung, Mandatsreferenz, Unterschriftsdatum, Gläubiger-ID, letzter Einzug
    und Anzahl der Einzüge, weil sie in Lastschriftdateien und Umsätzen stehen.
    """
    now = utcnow()
    revoked = 0
    mandates = list(db.scalars(select(SepaMandate).where(SepaMandate.bank_account_id == acc.id).with_for_update()))
    for m in mandates:
        if m.revoked_at is None:
            m.revoked_on, m.revoked_at, m.revoked_by, m.revoke_reason = today, now, actor.user_id, REVOKE_REASON
            revoked += 1
        m.evidence = None
        m.note = None
        m.original_iban_encrypted = None
        m.original_creditor_id = None
        m.amendment_pending = False
        m.erased_at = now
    acc.iban_encrypted = None
    acc.iban_masked = None
    acc.iban_hmac = None
    acc.bic = None
    acc.account_holder = None
    acc.bank_name = None
    acc.erased_at, acc.erased_by = now, actor.user_id
    db.flush()
    result = {"bank_accounts": 1, "mandates": len(mandates), "mandates_revoked": revoked}
    return {k: v for k, v in result.items() if v}


def delete_application(db: Session, app: MembershipApplication) -> dict[str, int]:
    """Aufnahmeantrag mit Verlauf und Nachweis löschen (W-13)."""
    from app.services import applications

    has_proof = app.proof_storage_key is not None
    db.delete(app)
    db.flush()
    applications.remove_proof(app)
    return {"applications": 1, "proof_files": int(has_proof)}


def delete_change_requests(db: Session, ids: list[uuid.UUID]) -> dict[str, int]:
    """Anträge auf Beitragsänderung mit Verlauf löschen. Offene Löschvorschläge zu diesen Anträgen entfallen."""
    if not ids:
        return {}
    db.execute(
        delete(DeletionRequest).where(DeletionRequest.change_request_id.in_(ids), DeletionRequest.status == "proposed")
    )
    count = _rows(db, delete(ContributionChangeRequest).where(ContributionChangeRequest.id.in_(ids)))
    db.flush()
    return {"change_requests": count}


def _rows(db: Session, stmt: Any) -> int:
    """Anzahl der von einer UPDATE-Anweisung geänderten Zeilen."""
    return int(getattr(db.execute(stmt), "rowcount", 0) or 0)


def anonymize_contact(db: Session, contact: Contact, actor: Actor, today: date) -> dict[str, int]:
    """Personenbezug eines Kontakts entfernen (Q-5).

    Bleiben: Mitglieds- bzw. Kontaktnummer (nie wiederverwendet), Personenart, Mitgliedszeitraum, Funktionen, Gruppen
    und Ehrungen mit Zeitraum bzw. Datum, Historie der Mitgliedschaftsangaben, Beitragszuordnungen ohne Notizen.
    Festgeschriebene Rechnungen, Lastschriftpositionen und Umsätze behalten ihre eigene Kopie von Name und Anschrift
    bis zum Ende ihrer Frist. Haushalt und eigene gesetzliche Vertretungen entfallen (0.7.5).
    """
    result: dict[str, int] = {"contacts": 1}
    accounts = list(
        db.scalars(
            select(MemberBankAccount)
            .where(MemberBankAccount.contact_id == contact.id, MemberBankAccount.erased_at.is_(None))
            .with_for_update()
        )
    )
    for acc in accounts:
        for k, v in erase_bank_account(db, acc, actor, today).items():
            result[k] = result.get(k, 0) + v
    persons = list(db.scalars(select(ContactPerson).where(ContactPerson.contact_id == contact.id)))
    contact.contact_persons.clear()
    result["contact_persons"] = len(persons)
    result["fields"] = sum(1 for f in CLEARED_CONTACT_FIELDS if getattr(contact, f) not in (None, ""))
    for f in CLEARED_CONTACT_FIELDS:
        setattr(contact, f, None)
    if contact.custom_values:
        result["custom_values"] = len(contact.custom_values)
    contact.custom_values = {}
    contact.last_name = ANONYMIZED_NAME
    now = utcnow()
    if contact.archived_at is None:
        contact.archived_at, contact.archived_by, contact.archive_reason = now, actor.user_id, ARCHIVE_REASON
    contact.anonymized_at, contact.anonymized_by, contact.updated_by = now, actor.user_id, actor.user_id
    sources = 0
    for ident in db.scalars(select(ExternalIdentity).where(ExternalIdentity.contact_id == contact.id)):
        if ident.source_values:
            ident.source_values = {}
            sources += 1
    result["import_sources"] = sources
    result["import_rows"] = _rows(
        db, update(ImportRow).where(ImportRow.contact_id == contact.id).values(values={}, changes=[], messages=[])
    )
    result["contribution_notes"] = _rows(
        db,
        update(MemberContribution)
        .where(
            MemberContribution.contact_id == contact.id,
            or_(MemberContribution.note.is_not(None), MemberContribution.overlap_reason.is_not(None)),
        )
        .values(note=None, overlap_reason=None),
    )
    # Anträge aus dem Portal: angenommene Aufnahmeanträge (Nachweis der Kenntnisnahme, W-13) und alle Anträge auf
    # Beitragsänderung des Mitglieds
    for app in list(db.scalars(select(MembershipApplication).where(MembershipApplication.contact_id == contact.id))):
        for k, v in delete_application(db, app).items():
            result[k] = result.get(k, 0) + v
    change_ids = list(
        db.scalars(select(ContributionChangeRequest.id).where(ContributionChangeRequest.contact_id == contact.id))
    )
    result.update(delete_change_requests(db, change_ids))
    from app.services import circulars

    result["circular_recipients"] = circulars.anonymize_recipients(db, contact.id)
    # 0.7.5: Haushalt und eigene gesetzliche Vertretungen entfallen; Gruppen und Ehrungen bleiben wie die Funktionen
    from app.services import guardians, households

    result["households"] = households.remove_contact(db, contact.id)
    result["guardians"] = guardians.erase_for(db, contact.id)
    db.flush()
    return {k: v for k, v in result.items() if v}
