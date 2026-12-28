"""Anträge auf Beitragsänderung aus dem Mitgliederportal bearbeiten (V-P-03, 0.6.2, W-9 bis W-11).

Alle Endpunkte verlangen ``portal.applications`` (dasselbe Recht wie für Aufnahmeanträge, W-11). Die Genehmigung legt
die neue Beitragszuordnung an („Ändern ab“); dafür ist kein Recht der Beitragsverwaltung nötig, die Änderung steht im
Audit-Protokoll.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.authn.deps import require_object_permission
from app.authz.principal import Principal
from app.core.errors import bad_request
from app.core.time import berlin_today
from app.db.session import get_db
from app.domain import contributions as cdom
from app.models import Contact, ContributionChangeRequest, ContributionType
from app.models.portal import CHANGE_STATUS_LABELS, OPEN_CHANGE_STATUSES
from app.services import applications, contributions
from app.services import contribution_changes as svc

router = APIRouter(prefix="/change-requests", tags=["Beitragsänderungen"])

_perm = require_object_permission(svc.PERMISSION)

EVENT_LABELS = {
    "submitted": "Antrag im Portal gestellt",
    "review": "Prüfung begonnen",
    "question": "Rückfrage gesendet",
    "answer": "Antwort des Mitglieds",
    "approved": "Genehmigt",
    "rejected": "Abgelehnt",
    "withdrawn": "Zurückgezogen",
}


def _user_name(db: Session, user_id: uuid.UUID | None) -> str | None:
    if user_id is None:
        return None
    from app.models import User

    u = db.get(User, user_id)
    return (f"{u.first_name} {u.last_name}".strip() or u.username) if u else None


def _type_name(db: Session, type_id: uuid.UUID) -> str:
    t = db.get(ContributionType, type_id)
    return t.name if t else "–"


class ChangeRow(BaseModel):
    id: uuid.UUID
    reference: str
    status: str
    status_label: str
    contact_id: uuid.UUID
    member_number: str | None
    name: str
    contribution: str
    additional_amount: Decimal
    desired_from: date
    created_at: datetime
    decided_at: datetime | None


class ListOut(BaseModel):
    items: list[ChangeRow]
    open_count: int


def _row(db: Session, r: ContributionChangeRequest) -> ChangeRow:
    c = db.get(Contact, r.contact_id)
    return ChangeRow(
        id=r.id,
        reference=r.reference,
        status=r.status,
        status_label=CHANGE_STATUS_LABELS[r.status],
        contact_id=r.contact_id,
        member_number=c.number if c else None,
        name=", ".join(p for p in (c.last_name, c.first_name) if p) if c else "",
        contribution=_type_name(db, r.contribution_type_id),
        additional_amount=r.additional_amount,
        desired_from=r.desired_from,
        created_at=r.created_at,
        decided_at=r.decided_at,
    )


@router.get("")
def list_requests(status: str | None = None, db: Session = Depends(get_db), _p: Principal = Depends(_perm)) -> ListOut:
    return ListOut(items=[_row(db, r) for r in svc.list_requests(db, status)], open_count=svc.open_count(db))


class EventOut(BaseModel):
    kind: str
    label: str
    text: str | None
    created_at: datetime
    by: str | None


class CurrentOut(BaseModel):
    """Beitrag des Mitglieds zum heutigen Stand (bzw. künftig geplanter Beitrag)."""

    assignment_id: uuid.UUID | None
    name: str | None
    amount: Decimal | None
    additional_amount: Decimal
    interval_label: str | None
    valid_from: date | None
    valid_to: date | None
    next_invoice_date: date | None


class RequestedOut(BaseModel):
    contribution_type_id: uuid.UUID
    name: str
    amount: Decimal | None
    interval_label: str | None


class DetailOut(ChangeRow):
    email: str | None
    remark: str | None
    requested: RequestedOut
    current: CurrentOut
    #: Frühester Termin beim Antrag und heute (W-10)
    earliest_at_submission: date
    earliest_now: date | None
    #: Vorbelegung für die Genehmigung: Wunschtermin, frühestens der heutige früheste Termin
    proposed_from: date | None
    #: Rechnungsentwürfe der bisherigen Zuordnung ab dem vorgeschlagenen Termin (vor der Genehmigung verwerfen)
    drafts_after: int
    #: Die Zuordnung hat sich seit dem Antrag geändert
    assignment_changed: bool
    decided_by: str | None
    decision_note: str | None
    effective_from: date | None
    new_assignment_id: uuid.UUID | None
    events: list[EventOut]
    version: int


def _detail(db: Session, r: ContributionChangeRequest) -> DetailOut:
    today = berlin_today()
    contact = db.get(Contact, r.contact_id)
    assert contact is not None
    open_ = r.status in OPEN_CHANGE_STATUSES
    a = svc.current_assignment(db, contact.id, today) if open_ else None
    cur = svc.describe(a, today)
    earliest = svc.earliest_from(db, a, today) if open_ else None
    proposed = max(r.desired_from, earliest) if earliest else None
    t = db.get(ContributionType, r.contribution_type_id)
    assert t is not None
    on = proposed or r.effective_from or r.desired_from
    return DetailOut(
        **_row(db, r).model_dump(),
        email=contact.email,
        remark=r.remark,
        requested=RequestedOut(
            contribution_type_id=t.id,
            name=t.name,
            amount=cdom.rate_at(contributions.rates_of(t), on),
            interval_label=cdom.INTERVAL_LABELS.get(t.default_interval, t.default_interval),
        ),
        current=CurrentOut(
            assignment_id=a.id if a else None,
            name=cur.name,
            amount=cur.amount,
            additional_amount=cur.additional_amount,
            interval_label=cur.interval_label,
            valid_from=a.valid_from if a else None,
            valid_to=a.valid_to if a else None,
            next_invoice_date=a.next_invoice_date if a else None,
        ),
        earliest_at_submission=r.earliest_from,
        earliest_now=earliest,
        proposed_from=proposed,
        drafts_after=svc.drafts_from(db, a, proposed) if proposed else 0,
        assignment_changed=open_ and (a.id if a else None) != r.assignment_id,
        decided_by=_user_name(db, r.decided_by),
        decision_note=r.decision_note,
        effective_from=r.effective_from,
        new_assignment_id=r.new_assignment_id,
        events=[
            EventOut(
                kind=e.kind,
                label=EVENT_LABELS.get(e.kind, e.kind),
                text=e.text,
                created_at=e.created_at,
                by=_user_name(db, e.created_by),
            )
            for e in svc.events(db, r)
        ],
        version=r.version,
    )


@router.get("/{req_id}")
def get_request(req_id: uuid.UUID, db: Session = Depends(get_db), _p: Principal = Depends(_perm)) -> DetailOut:
    return _detail(db, svc.get_request(db, req_id))


class VersionIn(BaseModel):
    version: int


@router.post("/{req_id}/review")
def start_review(
    req_id: uuid.UUID, body: VersionIn, db: Session = Depends(get_db), principal: Principal = Depends(_perm)
) -> DetailOut:
    r = svc.get_request(db, req_id, for_update=True)
    svc.start_review(db, r, body.version, principal.actor)
    db.commit()
    return _detail(db, r)


class QuestionIn(BaseModel):
    version: int
    text: str


@router.post("/{req_id}/question")
def ask(
    req_id: uuid.UUID, body: QuestionIn, db: Session = Depends(get_db), principal: Principal = Depends(_perm)
) -> DetailOut:
    if len(body.text) > 4000:
        raise bad_request("Die Rückfrage ist zu lang (höchstens 4000 Zeichen).", {"text": "Zu lang"})
    r = svc.get_request(db, req_id, for_update=True)
    svc.ask(db, r, body.version, body.text, principal.actor)
    db.commit()
    return _detail(db, r)


@router.post("/{req_id}/approve")
def approve(
    req_id: uuid.UUID, body: svc.ApproveIn, db: Session = Depends(get_db), principal: Principal = Depends(_perm)
) -> DetailOut:
    r = svc.get_request(db, req_id, for_update=True)
    svc.approve(db, r, body, principal.actor)
    db.commit()
    return _detail(db, r)


@router.post("/{req_id}/reject")
def reject(
    req_id: uuid.UUID,
    body: applications.RejectIn,
    db: Session = Depends(get_db),
    principal: Principal = Depends(_perm),
) -> DetailOut:
    r = svc.get_request(db, req_id, for_update=True)
    svc.reject(db, r, body, principal.actor)
    db.commit()
    return _detail(db, r)


@router.post("/{req_id}/withdrawn")
def mark_withdrawn(
    req_id: uuid.UUID,
    body: applications.WithdrawIn,
    db: Session = Depends(get_db),
    principal: Principal = Depends(_perm),
) -> DetailOut:
    r = svc.get_request(db, req_id, for_update=True)
    svc.mark_withdrawn(db, r, body, principal.actor)
    db.commit()
    return _detail(db, r)
