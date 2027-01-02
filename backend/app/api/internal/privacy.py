"""Datenschutz: Löschliste mit Vier-Augen-Freigabe und Auskunft nach Art. 15 DSGVO (Phase 0.5.5, OE-15).

Löschliste ansehen, vorschlagen, zurückstellen und freigeben mit ``privacy.deletions``; die Freigabe erteilt immer eine
zweite Person. Auskunft als PDF mit ``privacy.disclosure``; jeder Abruf steht im Audit-Protokoll. Beide Rechte gehören
zu keiner Standardrolle.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from urllib.parse import quote

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.authn.deps import require_object_permission
from app.authz.principal import Principal
from app.core.time import berlin_today
from app.db.session import get_db
from app.models import Circular, Contact, DeletionRequest, MemberBankAccount, MembershipApplication, User
from app.services import applications, audit, disclosure, organization
from app.services import privacy as svc
from app.services import records_retention as rec_svc

router = APIRouter(prefix="/privacy", tags=["Datenschutz"])

_deletions = require_object_permission("privacy.deletions")
_disclosure = require_object_permission("privacy.disclosure")


class RecordCountOut(BaseModel):
    key: str
    label: str
    count: int


def _counts(counts: dict[str, int] | None) -> list[RecordCountOut]:
    return [RecordCountOut(key=k, label=rec_svc.LABELS[k], count=n) for k, n in (counts or {}).items() if n]


class CandidateOut(BaseModel):
    kind: str
    kind_label: str
    #: Leer bei Aufnahmeanträgen (Name aus dem Antrag)
    contact_id: uuid.UUID | None
    contact_number: str | None
    contact_name: str
    is_member: bool
    bank_account_id: uuid.UUID | None
    application_id: uuid.UUID | None = None
    change_request_id: uuid.UUID | None = None
    circular_id: uuid.UUID | None = None
    #: Kalenderjahr der Buchhaltungsunterlagen (ab 0.9.3) und Anzahlen je Art
    records_year: int | None = None
    record_counts: list[RecordCountOut] = []
    #: Referenz des Antrags (bei Anträgen aus dem Portal)
    reference: str | None = None
    iban_masked: str | None
    due_on: date
    basis: str
    blockers: list[str]
    deferred_until: date | None = None
    deferred_reason: str | None = None


class RequestOut(BaseModel):
    id: uuid.UUID
    kind: str
    kind_label: str
    status: str
    contact_id: uuid.UUID | None
    contact_number: str | None
    contact_name: str
    bank_account_id: uuid.UUID | None
    iban_masked: str | None
    application_id: uuid.UUID | None = None
    change_request_id: uuid.UUID | None = None
    circular_id: uuid.UUID | None = None
    records_year: int | None = None
    #: Anzahlen je Art: aktuell fällig (offene Vorschläge) bzw. bereinigt (ausgeführt)
    record_counts: list[RecordCountOut] = []
    reference: str | None = None
    due_on: date
    proposed_at: datetime
    proposed_by_name: str | None
    proposal_note: str | None
    approved_by_name: str | None
    executed_at: datetime | None
    result: dict[str, int]
    decided_at: datetime | None
    decided_by_name: str | None
    decision_reason: str | None
    deferred_until: date | None
    #: aktuelle Sperrgründe (nur bei offenen Vorschlägen); None = nicht mehr fällig
    blockers: list[str] | None
    can_approve: bool
    version: int


class OverviewOut(BaseModel):
    today: date
    candidates: list[CandidateOut]
    deferred: list[CandidateOut]
    proposals: list[RequestOut]
    history: list[RequestOut]


def _user_name(db: Session, user_id: uuid.UUID | None) -> str | None:
    if user_id is None:
        return None
    u = db.get(User, user_id)
    return (f"{u.first_name} {u.last_name}".strip() or u.username) if u else None


def _contact_name(c: Contact) -> str:
    return ", ".join(p for p in (c.last_name, c.first_name) if p)


def _application_name(app: MembershipApplication) -> str:
    return applications.display_name(app)


def _candidate_out(c: svc.Candidate) -> CandidateOut:
    return CandidateOut(
        kind=c.kind,
        kind_label=svc.KIND_LABELS[c.kind],
        contact_id=c.contact.id if c.contact else None,
        contact_number=c.contact.number if c.contact else None,
        contact_name=_contact_name(c.contact)
        if c.contact
        else _application_name(c.application)
        if c.application
        else f"Rundschreiben: {c.circular.subject}"
        if c.circular
        else f"Buchhaltungsunterlagen {c.records.year}"
        if c.records
        else "",
        is_member=c.contact.is_member if c.contact else False,
        bank_account_id=c.account.id if c.account else None,
        application_id=c.application.id if c.application else None,
        change_request_id=c.change_request.id if c.change_request else None,
        circular_id=c.circular.id if c.circular else None,
        records_year=c.records.year if c.records else None,
        record_counts=_counts(c.records.counts if c.records else None),
        reference=c.reference,
        iban_masked=c.account.iban_masked if c.account else None,
        due_on=c.due_on,
        basis=c.basis,
        blockers=c.blockers,
        deferred_until=c.deferred.deferred_until if c.deferred else None,
        deferred_reason=c.deferred.decision_reason if c.deferred else None,
    )


def _request_out(
    db: Session, r: DeletionRequest, principal: Principal, cand: svc.Candidate | None = None, *, current: bool = False
) -> RequestOut:
    contact = db.get(Contact, r.contact_id) if r.contact_id else None
    acc = db.get(MemberBankAccount, r.bank_account_id) if r.bank_account_id else None
    app = db.get(MembershipApplication, r.application_id) if r.application_id else None
    circ = db.get(Circular, r.circular_id) if r.circular_id else None
    name = (
        _contact_name(contact)
        if contact
        else _application_name(app)
        if app
        else f"Rundschreiben: {circ.subject}"
        if circ
        else f"Buchhaltungsunterlagen {r.records_year}"
        if r.records_year is not None
        else ""
    )
    if r.records_year is None:
        counts: dict[str, int] | None = None
    elif r.status == "executed":
        counts = {k: v for k, v in (r.result or {}).items() if k in rec_svc.LABELS}
    else:
        counts = cand.records.counts if cand and cand.records else None
    return RequestOut(
        id=r.id,
        kind=r.kind,
        kind_label=svc.KIND_LABELS[r.kind],
        status=r.status,
        contact_id=r.contact_id,
        contact_number=contact.number if contact else None,
        contact_name=name,
        bank_account_id=r.bank_account_id,
        iban_masked=acc.iban_masked if acc else None,
        application_id=r.application_id,
        change_request_id=r.change_request_id,
        circular_id=r.circular_id,
        records_year=r.records_year,
        record_counts=_counts(counts),
        reference=r.object_reference,
        due_on=r.due_on,
        proposed_at=r.proposed_at,
        proposed_by_name=_user_name(db, r.proposed_by),
        proposal_note=r.proposal_note,
        approved_by_name=_user_name(db, r.approved_by),
        executed_at=r.executed_at,
        result=r.result or {},
        decided_at=r.decided_at,
        decided_by_name=_user_name(db, r.decided_by),
        decision_reason=r.decision_reason,
        deferred_until=r.deferred_until,
        blockers=(cand.blockers if cand else None) if current else [],
        can_approve=r.status == "proposed" and r.proposed_by != principal.user.id,
        version=r.version,
    )


@router.get("/deletions")
def get_overview(db: Session = Depends(get_db), principal: Principal = Depends(_deletions)) -> OverviewOut:
    today = berlin_today()
    ov = svc.overview(db, today)
    return OverviewOut(
        today=today,
        candidates=[_candidate_out(c) for c in ov.candidates],
        deferred=[_candidate_out(c) for c in ov.deferred],
        proposals=[_request_out(db, r, principal, c, current=True) for r, c in ov.proposals],
        history=[_request_out(db, r, principal) for r in ov.history],
    )


@router.post("/deletions", status_code=201)
def propose(
    body: svc.ProposeIn, db: Session = Depends(get_db), principal: Principal = Depends(_deletions)
) -> RequestOut:
    req = svc.propose(db, body, principal.actor)
    db.commit()
    return _request_out(db, req, principal)


class VersionIn(BaseModel):
    version: int


class DeferRequestIn(svc.DeferIn):
    version: int


@router.post("/deletions/defer", status_code=201)
def defer_candidate(
    body: svc.DeferCandidateIn, db: Session = Depends(get_db), principal: Principal = Depends(_deletions)
) -> RequestOut:
    req = svc.defer_candidate(db, body, principal.actor)
    db.commit()
    return _request_out(db, req, principal)


@router.post("/deletions/{request_id}/approve")
def approve(
    request_id: uuid.UUID, body: VersionIn, db: Session = Depends(get_db), principal: Principal = Depends(_deletions)
) -> RequestOut:
    req = svc.get_request(db, request_id, for_update=True)
    try:
        svc.approve(db, req, body.version, principal.actor)
        db.commit()
    except Exception:
        rec_svc.discard_pending_files(db)
        raise
    # Originaldateien bereinigter Belege erst nach dem Commit entfernen (0.9.3)
    rec_svc.remove_pending_files(db)
    return _request_out(db, req, principal)


@router.post("/deletions/{request_id}/defer")
def defer(
    request_id: uuid.UUID,
    body: DeferRequestIn,
    db: Session = Depends(get_db),
    principal: Principal = Depends(_deletions),
) -> RequestOut:
    req = svc.get_request(db, request_id, for_update=True)
    svc.defer(db, req, body.version, body, principal.actor)
    db.commit()
    return _request_out(db, req, principal)


@router.get("/disclosure/{contact_id}")
def disclosure_pdf(
    contact_id: uuid.UUID, db: Session = Depends(get_db), principal: Principal = Depends(_disclosure)
) -> Response:
    contact = disclosure.get_contact(db, contact_id)
    data = disclosure.pdf(db, contact, organization.display_name(db))
    audit.record(db, "privacy.disclosure.created", principal.actor, object_type="contact", object_id=contact.id)
    db.commit()
    name = f"Auskunft_{contact.number or contact.id}.pdf".replace("/", "-")
    return Response(
        data,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}", "Cache-Control": "no-store"},
    )
