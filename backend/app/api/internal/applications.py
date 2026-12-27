"""Aufnahmeanträge aus dem Mitgliederportal bearbeiten (V-P-02, 0.6.1, W-11).

Alle Endpunkte verlangen ``portal.applications``. Die Annahme legt Mitglied, Beitrag und ggf. Bankverbindung an; dafür
ist kein weiteres Recht nötig, die Anlage steht im Audit-Protokoll. Die IBAN erscheint nur gekürzt; der Nachweis wird
nur mit Protokoll ausgeliefert.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.authn.deps import require_object_permission
from app.authz.principal import Principal
from app.core.errors import bad_request
from app.db.session import get_db
from app.domain.receipt_files import MIME
from app.models import Contact, ContributionType, MembershipApplication, User
from app.models.portal import APPLICATION_STATUS_LABELS
from app.services import applications as svc

router = APIRouter(prefix="/applications", tags=["Aufnahmeanträge"])

_perm = require_object_permission(svc.PERMISSION)

EVENT_LABELS = {
    "submitted": "Antrag im Portal gestellt",
    "confirmed": "Per E-Mail bestätigt – eingegangen",
    "review": "Prüfung begonnen",
    "question": "Rückfrage gesendet",
    "answer": "Antwort des Antragstellers",
    "accepted": "Angenommen",
    "rejected": "Abgelehnt",
    "withdrawn": "Zurückgezogen",
    "proof_viewed": "Nachweis angesehen",
}


def _user_name(db: Session, user_id: uuid.UUID | None) -> str | None:
    if user_id is None:
        return None
    u = db.get(User, user_id)
    return (f"{u.first_name} {u.last_name}".strip() or u.username) if u else None


class ApplicationRow(BaseModel):
    id: uuid.UUID
    reference: str
    status: str
    status_label: str
    name: str
    kind: str
    contribution: str
    confirmed_at: datetime | None
    decided_at: datetime | None
    minor: bool


class ListOut(BaseModel):
    items: list[ApplicationRow]
    open_count: int


def _type_name(db: Session, type_id: uuid.UUID) -> str:
    t = db.get(ContributionType, type_id)
    return t.name if t else "–"


def _row(db: Session, a: MembershipApplication) -> ApplicationRow:
    return ApplicationRow(
        id=a.id,
        reference=a.reference,
        status=a.status,
        status_label=APPLICATION_STATUS_LABELS[a.status],
        name=svc.display_name(a),
        kind=a.kind,
        contribution=_type_name(db, a.contribution_type_id),
        confirmed_at=a.confirmed_at,
        decided_at=a.decided_at,
        minor=a.guardian_name is not None,
    )


@router.get("")
def list_applications(
    status: str | None = None, db: Session = Depends(get_db), _p: Principal = Depends(_perm)
) -> ListOut:
    return ListOut(items=[_row(db, a) for a in svc.list_applications(db, status)], open_count=svc.open_count(db))


class EventOut(BaseModel):
    kind: str
    label: str
    text: str | None
    created_at: datetime
    by: str | None


class DuplicateOut(BaseModel):
    contact_id: uuid.UUID
    number: str | None
    name: str
    is_member: bool
    archived: bool
    reasons: list[str]


class DetailOut(ApplicationRow):
    salutation: str | None
    title: str | None
    first_name: str | None
    last_name: str
    contact_person: str | None
    birth_date: date | None
    street: str
    postal_code: str
    city: str
    district: str | None
    email: str
    phone: str | None
    remark: str | None
    guardian_name: str | None
    guardian_email: str | None
    contribution_type_id: uuid.UUID
    additional_amount: Decimal
    payment_method: str
    iban_masked: str | None
    account_holder: str | None
    desired_entry: date
    proof_file_name: str | None
    proof_size: int | None
    acknowledgements: list[dict[str, str]]
    acknowledged_at: datetime
    created_at: datetime
    decided_by: str | None
    decision_note: str | None
    contact_id: uuid.UUID | None
    contact_number: str | None
    events: list[EventOut]
    duplicates: list[DuplicateOut]
    #: Vorschlag aus dem Nummernkreis (W-15); die Nummer wird erst beim Annehmen vergeben
    suggested_number: str | None
    version: int


def _detail(db: Session, a: MembershipApplication) -> DetailOut:
    base = _row(db, a)
    open_ = a.status in ("received", "in_review", "question")
    contact = db.get(Contact, a.contact_id) if a.contact_id else None
    suggested = svc.suggest_number(db) if open_ else None
    return DetailOut(
        **base.model_dump(),
        salutation=a.salutation,
        title=a.title,
        first_name=a.first_name,
        last_name=a.last_name,
        contact_person=a.contact_person,
        birth_date=a.birth_date,
        street=a.street,
        postal_code=a.postal_code,
        city=a.city,
        district=a.district,
        email=a.email,
        phone=a.phone,
        remark=a.remark,
        guardian_name=a.guardian_name,
        guardian_email=a.guardian_email,
        contribution_type_id=a.contribution_type_id,
        additional_amount=a.additional_amount,
        payment_method=a.payment_method,
        iban_masked=a.iban_masked,
        account_holder=a.account_holder,
        desired_entry=a.desired_entry,
        proof_file_name=a.proof_file_name,
        proof_size=a.proof_size,
        acknowledgements=a.acknowledgements,
        acknowledged_at=a.acknowledged_at,
        created_at=a.created_at,
        decided_by=_user_name(db, a.decided_by),
        decision_note=a.decision_note,
        contact_id=a.contact_id,
        contact_number=contact.number if contact else None,
        events=[
            EventOut(
                kind=e.kind,
                label=EVENT_LABELS.get(e.kind, e.kind),
                text=e.text,
                created_at=e.created_at,
                by=_user_name(db, e.created_by),
            )
            for e in svc.events(db, a)
        ],
        duplicates=[
            DuplicateOut(
                contact_id=d.contact.id,
                number=d.contact.number,
                name=" ".join(p for p in (d.contact.first_name, d.contact.last_name) if p),
                is_member=d.contact.is_member,
                archived=d.contact.archived_at is not None,
                reasons=d.reasons,
            )
            for d in (svc.duplicates(db, a) if open_ else [])
        ],
        suggested_number=suggested,
        version=a.version,
    )


@router.get("/{app_id}")
def get_application(app_id: uuid.UUID, db: Session = Depends(get_db), _p: Principal = Depends(_perm)) -> DetailOut:
    return _detail(db, svc.get_application(db, app_id))


class VersionIn(BaseModel):
    version: int


@router.post("/{app_id}/review")
def start_review(
    app_id: uuid.UUID, body: VersionIn, db: Session = Depends(get_db), principal: Principal = Depends(_perm)
) -> DetailOut:
    a = svc.get_application(db, app_id, for_update=True)
    svc.start_review(db, a, body.version, principal.actor)
    db.commit()
    return _detail(db, a)


class QuestionIn(BaseModel):
    version: int
    text: str


@router.post("/{app_id}/question")
def ask(
    app_id: uuid.UUID, body: QuestionIn, db: Session = Depends(get_db), principal: Principal = Depends(_perm)
) -> DetailOut:
    if len(body.text) > 4000:
        raise bad_request("Die Rückfrage ist zu lang (höchstens 4000 Zeichen).", {"text": "Zu lang"})
    a = svc.get_application(db, app_id, for_update=True)
    svc.ask(db, a, body.version, body.text, principal.actor)
    db.commit()
    return _detail(db, a)


@router.post("/{app_id}/accept")
def accept(
    app_id: uuid.UUID, body: svc.AcceptIn, db: Session = Depends(get_db), principal: Principal = Depends(_perm)
) -> DetailOut:
    a = svc.get_application(db, app_id, for_update=True)
    svc.accept(db, a, body, principal.actor)
    db.commit()
    return _detail(db, a)


@router.post("/{app_id}/reject")
def reject(
    app_id: uuid.UUID, body: svc.RejectIn, db: Session = Depends(get_db), principal: Principal = Depends(_perm)
) -> DetailOut:
    a = svc.get_application(db, app_id, for_update=True)
    svc.reject(db, a, body, principal.actor)
    db.commit()
    return _detail(db, a)


@router.post("/{app_id}/withdrawn")
def mark_withdrawn(
    app_id: uuid.UUID, body: svc.WithdrawIn, db: Session = Depends(get_db), principal: Principal = Depends(_perm)
) -> DetailOut:
    a = svc.get_application(db, app_id, for_update=True)
    svc.mark_withdrawn(db, a, body, principal.actor)
    db.commit()
    return _detail(db, a)


@router.get("/{app_id}/proof")
def proof(app_id: uuid.UUID, db: Session = Depends(get_db), principal: Principal = Depends(_perm)) -> Response:
    """Nachweis für die Ermäßigung herunterladen (mit Protokoll)."""
    a = svc.get_application(db, app_id)
    data = svc.proof_logged(db, a, principal.actor)
    db.commit()
    name = a.proof_file_name or "Nachweis"
    return Response(
        data,
        media_type=MIME.get(a.proof_kind or "", "application/octet-stream"),
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}",
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
