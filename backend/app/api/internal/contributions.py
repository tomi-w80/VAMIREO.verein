"""Beiträge und Spenden (Phase 0.3.0, V-B-01 bis V-B-03). Jede Aktion ist über ein contributions.*-Recht autorisiert.

Zuordnungen betreffen Mitgliederdaten; das Laden eines Kontakts folgt deshalb derselben objektbezogenen Prüfung
wie in der Mitgliederverwaltung (``visible_or_404``).
"""

import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.authn.deps import require_object_permission
from app.authz.policy import visible_or_404
from app.authz.principal import Principal
from app.core.errors import AppError, bad_request, conflict
from app.core.time import berlin_today
from app.db.session import get_db
from app.domain import contributions as dom
from app.domain import placeholders
from app.models import Contact, ContributionType, MemberContribution, PaymentTerm, TextTemplate
from app.services import contributions as svc
from app.services import members as members_svc

router = APIRouter(prefix="/contributions", tags=["Beiträge"])
_read = require_object_permission("contributions.read")
_write = require_object_permission("contributions.write")
_PERM_READ, _PERM_WRITE = "contributions.read", "contributions.write"


def _integrity(exc: IntegrityError) -> AppError:
    text = str(exc.orig)
    if "ex_member_contributions_no_overlap" in text:
        return bad_request(
            "Dieser Eintrag ist dem Kontakt im selben Zeitraum bereits zugeordnet.",
            {"valid_from": "Überschneidet sich mit einer bestehenden Zuordnung"},
        )
    if "uq_" in text and "_name" in text:
        return bad_request("Der Name ist bereits vergeben.", {"name": "Bereits vergeben"})
    return conflict("Der Eintrag wurde gerade anderweitig geändert. Bitte erneut speichern.")


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise _integrity(exc) from None


# ------------------------------------------------------------------------------------------ Meta


class PlaceholderMeta(BaseModel):
    name: str
    description: str
    available: bool
    sample: str


class ContributionMeta(BaseModel):
    intervals: dict[str, str]
    kinds: dict[str, str]
    payment_methods: dict[str, str]
    placeholders: list[PlaceholderMeta]
    can_write: bool
    billing_bases: dict[str, str]
    prorations: dict[str, str]
    #: Beginnmonat des Geschäftsjahres (sys → Organisation)
    fiscal_year_start_month: int


@router.get("/meta", response_model=ContributionMeta)
def meta(principal: Principal = Depends(_read), db: Session = Depends(get_db)) -> ContributionMeta:
    return ContributionMeta(
        intervals=dict(dom.INTERVAL_LABELS),
        kinds=svc.KIND_LABELS,
        payment_methods=svc.METHOD_LABELS,
        placeholders=[
            PlaceholderMeta(
                name=n,
                description=d,
                available=n not in placeholders.NOT_YET_AVAILABLE,
                sample=placeholders.SAMPLE_VALUES.get(n, ""),
            )
            for n, d in placeholders.PLACEHOLDERS.items()
        ],
        can_write=principal.holds(_PERM_WRITE),
        billing_bases=dict(dom.BASIS_LABELS),
        prorations=dict(dom.PRORATION_LABELS),
        fiscal_year_start_month=svc.fiscal_year_start(db),
    )


# ------------------------------------------------------------------------------------------ Zahlungsarten


class PaymentTermOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    method: str
    due_days: int
    is_default: bool
    active: bool
    version: int


class PaymentTermUpdate(svc.PaymentTermIn):
    version: int


def _term(db: Session, principal: Principal, term_id: uuid.UUID, perm: str) -> PaymentTerm:
    return visible_or_404(principal, perm, db.get(PaymentTerm, term_id))


@router.get("/payment-terms", response_model=list[PaymentTermOut])
def list_payment_terms(principal: Principal = Depends(_read), db: Session = Depends(get_db)) -> list[PaymentTerm]:
    return list(db.execute(select(PaymentTerm).order_by(PaymentTerm.name)).scalars())


@router.post("/payment-terms", response_model=PaymentTermOut, status_code=201)
def create_payment_term(
    body: svc.PaymentTermIn, principal: Principal = Depends(_write), db: Session = Depends(get_db)
) -> PaymentTerm:
    term = svc.save_payment_term(db, None, None, body, principal.actor)
    _commit(db)
    return term


@router.put("/payment-terms/{term_id}", response_model=PaymentTermOut)
def update_payment_term(
    term_id: uuid.UUID, body: PaymentTermUpdate, principal: Principal = Depends(_write), db: Session = Depends(get_db)
) -> PaymentTerm:
    term = _term(db, principal, term_id, _PERM_WRITE)
    data = svc.PaymentTermIn.model_validate(body.model_dump(exclude={"version"}))
    svc.save_payment_term(db, term, body.version, data, principal.actor)
    _commit(db)
    db.refresh(term)
    return term


@router.delete("/payment-terms/{term_id}", status_code=204)
def delete_payment_term(
    term_id: uuid.UUID, principal: Principal = Depends(_write), db: Session = Depends(get_db)
) -> Response:
    svc.delete_payment_term(db, _term(db, principal, term_id, _PERM_WRITE), principal.actor)
    _commit(db)
    return Response(status_code=204)


# ------------------------------------------------------------------------------------------ Textbausteine


class ProblemOut(BaseModel):
    field: str
    message: str
    severity: str


class TextTemplateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    title: str
    line_label: str
    intro: str
    closing: str
    payment_note: str
    is_default: bool
    active: bool
    version: int
    problems: list[ProblemOut] = []


class TextTemplateUpdate(svc.TextTemplateIn):
    version: int


class TemplatePreview(BaseModel):
    title: str
    line_label: str
    intro: str
    closing: str
    payment_note: str
    problems: list[ProblemOut]


def _problems(t: svc.TextTemplateIn | TextTemplate) -> list[ProblemOut]:
    return [
        ProblemOut(field=f, message=p.message, severity=p.severity)
        for f, probs in svc.template_problems(t).items()
        for p in probs
    ]


def _template_out(t: TextTemplate) -> TextTemplateOut:
    out = TextTemplateOut.model_validate(t)
    out.problems = _problems(t)
    return out


def _template(db: Session, principal: Principal, tpl_id: uuid.UUID, perm: str) -> TextTemplate:
    return visible_or_404(principal, perm, db.get(TextTemplate, tpl_id))


@router.get("/text-templates", response_model=list[TextTemplateOut])
def list_text_templates(principal: Principal = Depends(_read), db: Session = Depends(get_db)) -> list[TextTemplateOut]:
    return [_template_out(t) for t in db.execute(select(TextTemplate).order_by(TextTemplate.name)).scalars()]


@router.post("/text-templates/preview", response_model=TemplatePreview)
def preview_text_template(body: svc.TextTemplateIn, principal: Principal = Depends(_read)) -> TemplatePreview:
    """Vorschau mit erfundenen Beispielwerten; speichert nichts."""
    return TemplatePreview(**svc.render_template(body, placeholders.SAMPLE_VALUES), problems=_problems(body))


@router.post("/text-templates", response_model=TextTemplateOut, status_code=201)
def create_text_template(
    body: svc.TextTemplateIn, principal: Principal = Depends(_write), db: Session = Depends(get_db)
) -> TextTemplateOut:
    tpl = svc.save_text_template(db, None, None, body, principal.actor)
    _commit(db)
    return _template_out(tpl)


@router.put("/text-templates/{tpl_id}", response_model=TextTemplateOut)
def update_text_template(
    tpl_id: uuid.UUID, body: TextTemplateUpdate, principal: Principal = Depends(_write), db: Session = Depends(get_db)
) -> TextTemplateOut:
    tpl = _template(db, principal, tpl_id, _PERM_WRITE)
    data = svc.TextTemplateIn.model_validate(body.model_dump(exclude={"version"}))
    svc.save_text_template(db, tpl, body.version, data, principal.actor)
    _commit(db)
    db.refresh(tpl)
    return _template_out(tpl)


@router.delete("/text-templates/{tpl_id}", status_code=204)
def delete_text_template(
    tpl_id: uuid.UUID, principal: Principal = Depends(_write), db: Session = Depends(get_db)
) -> Response:
    svc.delete_text_template(db, _template(db, principal, tpl_id, _PERM_WRITE), principal.actor)
    _commit(db)
    return Response(status_code=204)


# ------------------------------------------------------------------------------------------ Pool


class RateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    valid_from: date
    amount: Decimal
    note: str | None
    deletable: bool = False


class ContributionTypeOut(BaseModel):
    id: uuid.UUID
    name: str
    kind: str
    description: str | None
    default_interval: str
    exclusive_group: str | None
    default_payment_term_id: uuid.UUID | None
    default_text_template_id: uuid.UUID | None
    active: bool
    billing_basis: str
    proration: str
    free_last_months: int | None
    prorate_additional: bool
    portal_offered: bool
    portal_proof: bool
    version: int
    current_amount: Decimal | None
    next_rate: RateOut | None
    rates: list[RateOut]
    assigned_count: int


class ContributionTypeUpdate(svc.ContributionTypeIn):
    version: int


def _type_out(t: ContributionType, today: date, counts: dict[uuid.UUID, int]) -> ContributionTypeOut:
    rates = [
        RateOut(id=r.id, valid_from=r.valid_from, amount=r.amount, note=r.note, deletable=r.valid_from > today)
        for r in t.rates
    ]
    future = [r for r in rates if r.valid_from > today]
    return ContributionTypeOut(
        id=t.id,
        name=t.name,
        kind=t.kind,
        description=t.description,
        default_interval=t.default_interval,
        exclusive_group=t.exclusive_group,
        default_payment_term_id=t.default_payment_term_id,
        default_text_template_id=t.default_text_template_id,
        active=t.active,
        billing_basis=t.billing_basis,
        proration=t.proration,
        free_last_months=t.free_last_months,
        prorate_additional=t.prorate_additional,
        portal_offered=t.portal_offered,
        portal_proof=t.portal_proof,
        version=t.version,
        current_amount=dom.rate_at(svc.rates_of(t), today),
        next_rate=future[0] if future else None,
        rates=rates,
        assigned_count=counts.get(t.id, 0),
    )


def _ctype(db: Session, principal: Principal, type_id: uuid.UUID, perm: str) -> ContributionType:
    return visible_or_404(principal, perm, db.get(ContributionType, type_id))


def _type_response(db: Session, t: ContributionType) -> ContributionTypeOut:
    today = berlin_today()
    return _type_out(t, today, svc.assignment_counts(db, today))


@router.get("/types", response_model=list[ContributionTypeOut])
def list_types(
    include_inactive: bool = Query(default=True),
    principal: Principal = Depends(_read),
    db: Session = Depends(get_db),
) -> list[ContributionTypeOut]:
    stmt = select(ContributionType).order_by(ContributionType.kind, ContributionType.name)
    if not include_inactive:
        stmt = stmt.where(ContributionType.active.is_(True))
    today = berlin_today()
    counts = svc.assignment_counts(db, today)
    return [_type_out(t, today, counts) for t in db.execute(stmt).scalars()]


@router.post("/types", response_model=ContributionTypeOut, status_code=201)
def create_type(
    body: svc.ContributionTypeCreate, principal: Principal = Depends(_write), db: Session = Depends(get_db)
) -> ContributionTypeOut:
    t = svc.create_type(db, body, principal.actor)
    _commit(db)
    return _type_response(db, t)


@router.put("/types/{type_id}", response_model=ContributionTypeOut)
def update_type(
    type_id: uuid.UUID,
    body: ContributionTypeUpdate,
    principal: Principal = Depends(_write),
    db: Session = Depends(get_db),
) -> ContributionTypeOut:
    t = _ctype(db, principal, type_id, _PERM_WRITE)
    data = svc.ContributionTypeIn.model_validate(body.model_dump(exclude={"version"}))
    svc.update_type(db, t, body.version, data, principal.actor)
    _commit(db)
    db.refresh(t)
    return _type_response(db, t)


@router.delete("/types/{type_id}", status_code=204)
def delete_type(type_id: uuid.UUID, principal: Principal = Depends(_write), db: Session = Depends(get_db)) -> Response:
    svc.delete_type(db, _ctype(db, principal, type_id, _PERM_WRITE), principal.actor)
    _commit(db)
    return Response(status_code=204)


@router.post("/types/{type_id}/rates", response_model=ContributionTypeOut, status_code=201)
def add_rate(
    type_id: uuid.UUID, body: svc.RateIn, principal: Principal = Depends(_write), db: Session = Depends(get_db)
) -> ContributionTypeOut:
    t = _ctype(db, principal, type_id, _PERM_WRITE)
    svc.add_rate(db, t, body, principal.actor)
    _commit(db)
    db.refresh(t)
    return _type_response(db, t)


@router.delete("/types/{type_id}/rates/{rate_id}", response_model=ContributionTypeOut)
def delete_rate(
    type_id: uuid.UUID, rate_id: uuid.UUID, principal: Principal = Depends(_write), db: Session = Depends(get_db)
) -> ContributionTypeOut:
    t = _ctype(db, principal, type_id, _PERM_WRITE)
    svc.delete_rate(db, t, rate_id, principal.actor)
    _commit(db)
    db.refresh(t)
    return _type_response(db, t)


# ------------------------------------------------------------------------------------------ Zuordnungen


class NextInvoiceOut(BaseModel):
    invoice_date: date
    period_from: date
    period_to: date
    base_amount: Decimal | None
    additional_amount: Decimal
    total: Decimal | None
    due_date: date | None
    share_label: str | None


class AssignmentOut(BaseModel):
    id: uuid.UUID
    contact_id: uuid.UUID
    contribution_type_id: uuid.UUID
    contribution_type_name: str
    kind: str
    additional_amount: Decimal
    interval: str
    valid_from: date
    valid_to: date | None
    next_invoice_date: date | None
    payer_contact_id: uuid.UUID | None
    payer_name: str | None
    payment_term_id: uuid.UUID | None
    payment_term_name: str | None
    text_template_id: uuid.UUID | None
    text_template_name: str | None
    note: str | None
    overlap_reason: str | None
    previous_id: uuid.UUID | None
    state: str
    next_invoice: NextInvoiceOut | None
    version: int


class AssignmentUpdate(svc.AssignmentIn):
    version: int


class EndIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    valid_to: date
    version: int


class AssignmentList(BaseModel):
    can_write: bool
    items: list[AssignmentOut]


def _contact_name(c: Contact | None) -> str | None:
    if c is None:
        return None
    name = " ".join(x for x in (c.first_name, c.last_name) if x)
    return f"{name} ({c.number})" if c.number else name


def _assignment_out(db: Session, a: MemberContribution, today: date) -> AssignmentOut:
    nxt = svc.next_invoice(a, svc.fiscal_year_start(db))
    return AssignmentOut(
        id=a.id,
        contact_id=a.contact_id,
        contribution_type_id=a.contribution_type_id,
        contribution_type_name=a.contribution_type.name,
        kind=a.contribution_type.kind,
        additional_amount=a.additional_amount,
        interval=a.interval,
        valid_from=a.valid_from,
        valid_to=a.valid_to,
        next_invoice_date=a.next_invoice_date,
        payer_contact_id=a.payer_contact_id,
        payer_name=_contact_name(db.get(Contact, a.payer_contact_id)) if a.payer_contact_id else None,
        payment_term_id=a.payment_term_id,
        payment_term_name=a.payment_term.name if a.payment_term else None,
        text_template_id=a.text_template_id,
        text_template_name=a.text_template.name if a.text_template else None,
        note=a.note,
        overlap_reason=a.overlap_reason,
        previous_id=a.previous_id,
        state=svc.assignment_state(a, today),
        next_invoice=NextInvoiceOut(**nxt.__dict__) if nxt else None,
        version=a.version,
    )


def _contact(db: Session, principal: Principal, contact_id: uuid.UUID, perm: str, *, lock: bool = False) -> Contact:
    return visible_or_404(principal, perm, members_svc.get_contact(db, contact_id, for_update=lock))


def _assignment(db: Session, principal: Principal, assignment_id: uuid.UUID, perm: str) -> MemberContribution:
    a = visible_or_404(principal, perm, db.get(MemberContribution, assignment_id))
    _contact(db, principal, a.contact_id, perm)
    return a


@router.get("/members/{contact_id}", response_model=AssignmentList)
def list_assignments(
    contact_id: uuid.UUID, principal: Principal = Depends(_read), db: Session = Depends(get_db)
) -> AssignmentList:
    contact = _contact(db, principal, contact_id, _PERM_READ)
    today = berlin_today()
    return AssignmentList(
        can_write=principal.holds(_PERM_WRITE),
        items=[_assignment_out(db, a, today) for a in svc.assignments_of(db, contact.id)],
    )


@router.post("/members/{contact_id}", response_model=AssignmentOut, status_code=201)
def create_assignment(
    contact_id: uuid.UUID, body: svc.AssignmentIn, principal: Principal = Depends(_write), db: Session = Depends(get_db)
) -> AssignmentOut:
    contact = _contact(db, principal, contact_id, _PERM_WRITE, lock=True)
    a = svc.create_assignment(db, contact, body, principal.actor)
    _commit(db)
    return _assignment_out(db, a, berlin_today())


@router.put("/assignments/{assignment_id}", response_model=AssignmentOut)
def update_assignment(
    assignment_id: uuid.UUID,
    body: AssignmentUpdate,
    principal: Principal = Depends(_write),
    db: Session = Depends(get_db),
) -> AssignmentOut:
    a = _assignment(db, principal, assignment_id, _PERM_WRITE)
    data = svc.AssignmentIn.model_validate(body.model_dump(exclude={"version"}))
    svc.update_assignment(db, a, body.version, data, principal.actor)
    _commit(db)
    db.refresh(a)
    return _assignment_out(db, a, berlin_today())


@router.post("/assignments/{assignment_id}/change", response_model=AssignmentOut, status_code=201)
def change_assignment(
    assignment_id: uuid.UUID,
    body: svc.AssignmentChange,
    principal: Principal = Depends(_write),
    db: Session = Depends(get_db),
) -> AssignmentOut:
    a = _assignment(db, principal, assignment_id, _PERM_WRITE)
    successor = svc.change_assignment(db, a, body, principal.actor)
    _commit(db)
    return _assignment_out(db, successor, berlin_today())


@router.post("/assignments/{assignment_id}/end", response_model=AssignmentOut)
def end_assignment(
    assignment_id: uuid.UUID, body: EndIn, principal: Principal = Depends(_write), db: Session = Depends(get_db)
) -> AssignmentOut:
    a = _assignment(db, principal, assignment_id, _PERM_WRITE)
    svc.end_assignment(db, a, body.version, body.valid_to, principal.actor)
    _commit(db)
    db.refresh(a)
    return _assignment_out(db, a, berlin_today())


@router.delete("/assignments/{assignment_id}", status_code=204)
def delete_assignment(
    assignment_id: uuid.UUID, principal: Principal = Depends(_write), db: Session = Depends(get_db)
) -> Response:
    svc.delete_assignment(db, _assignment(db, principal, assignment_id, _PERM_WRITE), principal.actor)
    _commit(db)
    return Response(status_code=204)
