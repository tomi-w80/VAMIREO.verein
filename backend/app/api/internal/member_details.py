"""Funktionen im Verein, Bankverbindungen und SEPA-Mandate der Mitglieder (Phase 0.3.7, Mandate ab 0.4.2).

Rechte:
* Liste der Funktionen ansehen: ``members.read``; pflegen: ``members.functions``.
* Funktionen eines Kontakts ansehen: ``members.read``; zuordnen, ändern, entfernen: ``members.write``.
* Bankverbindungen ansehen (IBAN maskiert): ``members.read``; vollständige IBAN anzeigen: ``members.bank.read``
  (jede Anzeige im Audit-Protokoll); anlegen, ändern, löschen: ``members.bank.write``.
* SEPA-Mandate ansehen: ``members.read``; erfassen, ändern, widerrufen, löschen (nur ungenutzt): ``members.bank.write``.
"""

import uuid
from datetime import date, datetime

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.authn.deps import require_object_permission
from app.authz.policy import visible_or_404
from app.authz.principal import Principal
from app.core.errors import bad_request, conflict, not_found
from app.db.session import get_db
from app.domain import iban as ibandom
from app.models import Contact, ContactFunction, MemberBankAccount, MemberFunction, SepaMandate
from app.services import mandates as mandsvc
from app.services import member_bank as banksvc
from app.services import member_functions as fnsvc
from app.services import members as svc

router = APIRouter(tags=["Mitglieder"])
_read = require_object_permission("members.read")
_write = require_object_permission("members.write")
_functions = require_object_permission("members.functions")
_bank_read = require_object_permission("members.bank.read")
_bank_write = require_object_permission("members.bank.write")


class FunctionOut(BaseModel):
    id: uuid.UUID
    name: str
    active: bool
    sort_order: int
    used: int
    version: int


class FunctionSave(fnsvc.FunctionIn):
    version: int | None = None


class ContactFunctionOut(BaseModel):
    id: uuid.UUID
    function_id: uuid.UUID
    name: str
    valid_from: date | None
    valid_to: date | None
    current: bool
    version: int


class ContactFunctionSave(fnsvc.ContactFunctionIn):
    version: int


class BankAccountOut(BaseModel):
    id: uuid.UUID
    #: leer, wenn die Bankdaten nach dem Löschkonzept gelöscht sind (0.5.5)
    iban_masked: str | None
    erased_at: datetime | None
    bic: str | None
    account_holder: str | None
    bank_name: str | None
    valid_from: date | None
    valid_to: date | None
    current: bool
    created_at: datetime
    version: int


class BankAccountSave(banksvc.BankAccountIn):
    version: int


class RevealOut(BaseModel):
    iban: str


class VersionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if "uq_member_functions_name" in str(exc.orig):
            raise bad_request(
                "Eine Funktion mit dieser Bezeichnung besteht bereits.", {"name": "Bereits vergeben"}
            ) from None
        raise conflict() from None


def _contact(db: Session, principal: Principal, contact_id: uuid.UUID, permission: str) -> Contact:
    return visible_or_404(principal, permission, svc.get_contact(db, contact_id))


def _fn_out(fn: MemberFunction, counts: dict[uuid.UUID, int]) -> FunctionOut:
    return FunctionOut(
        id=fn.id, name=fn.name, active=fn.active, sort_order=fn.sort_order, used=counts.get(fn.id, 0),
        version=fn.version,
    )  # fmt: skip


def _cf_out(cf: ContactFunction) -> ContactFunctionOut:
    return ContactFunctionOut(
        id=cf.id, function_id=cf.function_id, name=cf.function.name, valid_from=cf.valid_from,
        valid_to=cf.valid_to, current=fnsvc.is_current(cf), version=cf.version,
    )  # fmt: skip


def _bank_out(a: MemberBankAccount) -> BankAccountOut:
    today = svc.berlin_today()
    current = (a.valid_from is None or a.valid_from <= today) and (a.valid_to is None or a.valid_to >= today)
    return BankAccountOut(
        id=a.id, iban_masked=a.iban_masked, erased_at=a.erased_at, bic=a.bic, account_holder=a.account_holder,
        bank_name=a.bank_name,
        valid_from=a.valid_from, valid_to=a.valid_to, current=current, created_at=a.created_at, version=a.version,
    )  # fmt: skip


# ------------------------------------------------------------------------------- Liste der Funktionen


@router.get("/member-functions", response_model=list[FunctionOut])
def list_functions(
    include_inactive: bool = Query(default=True), _: Principal = Depends(_read), db: Session = Depends(get_db)
) -> list[FunctionOut]:
    counts = fnsvc.usage_counts(db)
    return [_fn_out(f, counts) for f in fnsvc.list_functions(db, include_inactive=include_inactive)]


@router.post("/member-functions", response_model=FunctionOut, status_code=201)
def create_function(
    body: fnsvc.FunctionIn, principal: Principal = Depends(_functions), db: Session = Depends(get_db)
) -> FunctionOut:
    fn = fnsvc.save_function(db, None, None, body, principal.actor)
    _commit(db)
    return _fn_out(fn, fnsvc.usage_counts(db))


def _function(db: Session, function_id: uuid.UUID) -> MemberFunction:
    fn = db.get(MemberFunction, function_id)
    if fn is None:
        raise not_found()
    return fn


@router.put("/member-functions/{function_id}", response_model=FunctionOut)
def update_function(
    function_id: uuid.UUID,
    body: FunctionSave,
    principal: Principal = Depends(_functions),
    db: Session = Depends(get_db),
) -> FunctionOut:
    fn = _function(db, function_id)
    data = fnsvc.FunctionIn.model_validate(body.model_dump(exclude={"version"}))
    fnsvc.save_function(db, fn, body.version, data, principal.actor)
    _commit(db)
    return _fn_out(fn, fnsvc.usage_counts(db))


@router.delete("/member-functions/{function_id}", status_code=204, response_class=Response)
def delete_function(
    function_id: uuid.UUID,
    version: int = Query(),
    principal: Principal = Depends(_functions),
    db: Session = Depends(get_db),
) -> Response:
    fnsvc.delete_function(db, _function(db, function_id), version, principal.actor)
    _commit(db)
    return Response(status_code=204)


# ------------------------------------------------------------------------- Funktionen eines Kontakts


@router.get("/members/{contact_id}/functions", response_model=list[ContactFunctionOut])
def contact_functions(
    contact_id: uuid.UUID, principal: Principal = Depends(_read), db: Session = Depends(get_db)
) -> list[ContactFunctionOut]:
    contact = _contact(db, principal, contact_id, "members.read")
    return [_cf_out(cf) for cf in fnsvc.contact_functions(db, contact.id)]


@router.post("/members/{contact_id}/functions", response_model=ContactFunctionOut, status_code=201)
def add_contact_function(
    contact_id: uuid.UUID,
    body: fnsvc.ContactFunctionIn,
    principal: Principal = Depends(_write),
    db: Session = Depends(get_db),
) -> ContactFunctionOut:
    contact = _contact(db, principal, contact_id, "members.write")
    cf = fnsvc.add_contact_function(db, contact, body, principal.actor)
    _commit(db)
    db.refresh(cf)
    return _cf_out(cf)


@router.put("/members/{contact_id}/functions/{cf_id}", response_model=ContactFunctionOut)
def update_contact_function(
    contact_id: uuid.UUID,
    cf_id: uuid.UUID,
    body: ContactFunctionSave,
    principal: Principal = Depends(_write),
    db: Session = Depends(get_db),
) -> ContactFunctionOut:
    contact = _contact(db, principal, contact_id, "members.write")
    cf = fnsvc.get_contact_function(db, contact, cf_id)
    data = fnsvc.ContactFunctionIn.model_validate(body.model_dump(exclude={"version"}))
    fnsvc.update_contact_function(db, contact, cf, body.version, data, principal.actor)
    _commit(db)
    db.refresh(cf)
    return _cf_out(cf)


@router.delete("/members/{contact_id}/functions/{cf_id}", status_code=204, response_class=Response)
def remove_contact_function(
    contact_id: uuid.UUID,
    cf_id: uuid.UUID,
    version: int = Query(),
    principal: Principal = Depends(_write),
    db: Session = Depends(get_db),
) -> Response:
    contact = _contact(db, principal, contact_id, "members.write")
    fnsvc.remove_contact_function(db, contact, fnsvc.get_contact_function(db, contact, cf_id), version,
                                  principal.actor)  # fmt: skip
    _commit(db)
    return Response(status_code=204)


# ---------------------------------------------------------------------------------- Bankverbindungen


@router.get("/members/{contact_id}/bank-accounts", response_model=list[BankAccountOut])
def bank_accounts(
    contact_id: uuid.UUID, principal: Principal = Depends(_read), db: Session = Depends(get_db)
) -> list[BankAccountOut]:
    contact = _contact(db, principal, contact_id, "members.read")
    return [_bank_out(a) for a in banksvc.list_accounts(db, contact.id)]


@router.post("/members/{contact_id}/bank-accounts", response_model=BankAccountOut, status_code=201)
def create_bank_account(
    contact_id: uuid.UUID,
    body: banksvc.BankAccountIn,
    principal: Principal = Depends(_bank_write),
    db: Session = Depends(get_db),
) -> BankAccountOut:
    contact = _contact(db, principal, contact_id, "members.bank.write")
    acc = banksvc.save_account(db, contact, None, None, body, principal.actor)
    _commit(db)
    db.refresh(acc)
    return _bank_out(acc)


@router.put("/members/{contact_id}/bank-accounts/{account_id}", response_model=BankAccountOut)
def update_bank_account(
    contact_id: uuid.UUID,
    account_id: uuid.UUID,
    body: BankAccountSave,
    principal: Principal = Depends(_bank_write),
    db: Session = Depends(get_db),
) -> BankAccountOut:
    contact = _contact(db, principal, contact_id, "members.bank.write")
    acc = banksvc.get_account(db, contact, account_id)
    data = banksvc.BankAccountIn.model_validate(body.model_dump(exclude={"version"}))
    banksvc.save_account(db, contact, acc, body.version, data, principal.actor)
    _commit(db)
    db.refresh(acc)
    return _bank_out(acc)


@router.delete("/members/{contact_id}/bank-accounts/{account_id}", status_code=204, response_class=Response)
def delete_bank_account(
    contact_id: uuid.UUID,
    account_id: uuid.UUID,
    version: int = Query(),
    principal: Principal = Depends(_bank_write),
    db: Session = Depends(get_db),
) -> Response:
    contact = _contact(db, principal, contact_id, "members.bank.write")
    banksvc.delete_account(db, contact, banksvc.get_account(db, contact, account_id), version, principal.actor)
    _commit(db)
    return Response(status_code=204)


@router.post("/members/{contact_id}/bank-accounts/{account_id}/reveal", response_model=RevealOut)
def reveal_iban(
    contact_id: uuid.UUID,
    account_id: uuid.UUID,
    principal: Principal = Depends(_bank_read),
    db: Session = Depends(get_db),
) -> RevealOut:
    contact = _contact(db, principal, contact_id, "members.bank.read")
    value = banksvc.reveal_logged(db, contact, banksvc.get_account(db, contact, account_id), principal.actor)
    _commit(db)
    return RevealOut(iban=ibandom.group(value))


# ------------------------------------------------------------------------------------------ SEPA-Mandate (0.4.2)


class MandateOut(BaseModel):
    id: uuid.UUID
    bank_account_id: uuid.UUID
    iban_masked: str | None
    reference: str
    mandate_type: str
    signed_on: date
    creditor_id: str
    evidence: str | None
    note: str | None
    status: str
    status_label: str
    expires_on: date
    last_used_on: date | None
    use_count: int
    amendment_pending: bool
    revoked_on: date | None
    revoke_reason: str | None
    created_at: datetime
    version: int


class MandateSave(mandsvc.MandateIn):
    version: int


class MandateRevoke(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int
    revoked_on: date
    reason: str


def _mandate_out(db: Session, m: SepaMandate) -> MandateOut:
    acc = db.get(MemberBankAccount, m.bank_account_id)
    st = mandsvc.status(m)
    return MandateOut(
        id=m.id, bank_account_id=m.bank_account_id, iban_masked=acc.iban_masked if acc else "", reference=m.reference,
        mandate_type=m.mandate_type, signed_on=m.signed_on, creditor_id=m.creditor_id, evidence=m.evidence,
        note=m.note, status=st, status_label=mandsvc.STATUS_LABELS[st], expires_on=mandsvc.expires_on(m),
        last_used_on=m.last_used_on, use_count=m.use_count, amendment_pending=m.amendment_pending,
        revoked_on=m.revoked_on, revoke_reason=m.revoke_reason, created_at=m.created_at, version=m.version,
    )  # fmt: skip


@router.get("/members/{contact_id}/mandates", response_model=list[MandateOut])
def mandates(
    contact_id: uuid.UUID, principal: Principal = Depends(_read), db: Session = Depends(get_db)
) -> list[MandateOut]:
    contact = _contact(db, principal, contact_id, "members.read")
    return [_mandate_out(db, m) for m in mandsvc.list_mandates(db, contact.id)]


@router.post("/members/{contact_id}/mandates", response_model=MandateOut, status_code=201)
def create_mandate(
    contact_id: uuid.UUID,
    body: mandsvc.MandateIn,
    principal: Principal = Depends(_bank_write),
    db: Session = Depends(get_db),
) -> MandateOut:
    contact = _contact(db, principal, contact_id, "members.bank.write")
    m = mandsvc.create_mandate(db, contact, body, principal.actor)
    _commit(db)
    db.refresh(m)
    return _mandate_out(db, m)


@router.put("/members/{contact_id}/mandates/{mandate_id}", response_model=MandateOut)
def update_mandate(
    contact_id: uuid.UUID,
    mandate_id: uuid.UUID,
    body: MandateSave,
    principal: Principal = Depends(_bank_write),
    db: Session = Depends(get_db),
) -> MandateOut:
    contact = _contact(db, principal, contact_id, "members.bank.write")
    m = mandsvc.get_mandate(db, contact, mandate_id)
    data = mandsvc.MandateIn.model_validate(body.model_dump(exclude={"version"}))
    mandsvc.update_mandate(db, contact, m, body.version, data, principal.actor)
    _commit(db)
    db.refresh(m)
    return _mandate_out(db, m)


@router.post("/members/{contact_id}/mandates/{mandate_id}/revoke", response_model=MandateOut)
def revoke_mandate(
    contact_id: uuid.UUID,
    mandate_id: uuid.UUID,
    body: MandateRevoke,
    principal: Principal = Depends(_bank_write),
    db: Session = Depends(get_db),
) -> MandateOut:
    contact = _contact(db, principal, contact_id, "members.bank.write")
    m = mandsvc.get_mandate(db, contact, mandate_id)
    mandsvc.revoke_mandate(db, contact, m, body.version, body.revoked_on, body.reason, principal.actor)
    _commit(db)
    db.refresh(m)
    return _mandate_out(db, m)


@router.delete("/members/{contact_id}/mandates/{mandate_id}", status_code=204, response_class=Response)
def delete_mandate(
    contact_id: uuid.UUID,
    mandate_id: uuid.UUID,
    version: int = Query(...),
    principal: Principal = Depends(_bank_write),
    db: Session = Depends(get_db),
) -> Response:
    contact = _contact(db, principal, contact_id, "members.bank.write")
    mandsvc.delete_mandate(db, contact, mandsvc.get_mandate(db, contact, mandate_id), version, principal.actor)
    _commit(db)
    return Response(status_code=204)
