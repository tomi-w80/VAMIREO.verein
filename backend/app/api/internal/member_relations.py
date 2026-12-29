"""Gruppen, Haushalte, gesetzliche Vertretung, Ehrungen und Jubiläen (0.7.5, V-M-04, I-1 bis I-8).

Rechte (I-8, wie bei den Funktionen):
* Stammdaten (Gruppen, Ehrungsarten, Jubiläumsjahre) ansehen: ``members.read``; pflegen: ``members.functions``.
* Zuordnungen am Kontakt (Gruppen, Haushalt, Vertretung, Ehrungen) ansehen: ``members.read``; ändern:
  ``members.write``.
* Listen (Jubiläen, Ehrungen, Haushalte) herunterladen: ``members.export``.
"""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.authn.deps import require_object_permission
from app.authz.policy import visible_or_404
from app.authz.principal import Principal
from app.core.errors import bad_request, conflict, not_found
from app.core.time import berlin_today
from app.db.session import get_db
from app.models import Contact, ContactGroup, HonorType, Household, LegalGuardian, MemberGroup
from app.services import guardians as gdsvc
from app.services import honors as hnsvc
from app.services import households as hhsvc
from app.services import member_groups as grpsvc
from app.services import members as svc

router = APIRouter(tags=["Mitglieder"])
_read = require_object_permission("members.read")
_write = require_object_permission("members.write")
_master = require_object_permission("members.functions")

UNIQUE_MESSAGES = {
    "uq_member_groups_name": ("Eine Gruppe mit dieser Bezeichnung besteht bereits.", "name"),
    "uq_honor_types_name": ("Eine Ehrungsart mit dieser Bezeichnung besteht bereits.", "name"),
    "uq_household_members_contact": ("Der Kontakt gehört bereits einem Haushalt an.", "contact_id"),
}


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        for key, (msg, field) in UNIQUE_MESSAGES.items():
            if key in str(exc.orig):
                raise bad_request(msg, {field: "Bereits vergeben"}) from None
        raise conflict() from None


def _contact(db: Session, principal: Principal, contact_id: uuid.UUID, permission: str) -> Contact:
    return visible_or_404(principal, permission, svc.get_contact(db, contact_id))


# ------------------------------------------------------------------------------------------------ Gruppen


class GroupOut(BaseModel):
    id: uuid.UUID
    name: str
    kind: str | None
    parent_id: uuid.UUID | None
    path: str
    leader: str | None
    active: bool
    sort_order: int
    #: heute zugehörige Kontakte (ohne Untergruppen)
    current: int
    #: Zuordnungen insgesamt, einschließlich beendeter
    used: int
    version: int


class GroupSave(grpsvc.GroupIn):
    version: int | None = None


class ContactGroupOut(BaseModel):
    id: uuid.UUID
    group_id: uuid.UUID
    name: str
    path: str
    valid_from: date | None
    valid_to: date | None
    current: bool
    version: int


class ContactGroupSave(grpsvc.ContactGroupIn):
    version: int


def _group_out(db: Session, g: MemberGroup, current: dict[uuid.UUID, int], used: dict[uuid.UUID, int]) -> GroupOut:
    return GroupOut(
        id=g.id, name=g.name, kind=g.kind, parent_id=g.parent_id, path=grpsvc.path(db, g), leader=g.leader,
        active=g.active, sort_order=g.sort_order, current=current.get(g.id, 0), used=used.get(g.id, 0),
        version=g.version,
    )  # fmt: skip


def _cg_out(db: Session, cg: ContactGroup) -> ContactGroupOut:
    return ContactGroupOut(
        id=cg.id, group_id=cg.group_id, name=cg.group.name, path=grpsvc.path(db, cg.group),
        valid_from=cg.valid_from, valid_to=cg.valid_to, current=grpsvc.is_current(cg), version=cg.version,
    )  # fmt: skip


def _group(db: Session, group_id: uuid.UUID) -> MemberGroup:
    g = db.get(MemberGroup, group_id)
    if g is None:
        raise not_found()
    return g


def _groups_out(db: Session, groups: list[MemberGroup]) -> list[GroupOut]:
    current, used = grpsvc.usage_counts(db, berlin_today()), grpsvc.assignment_counts(db)
    return [_group_out(db, g, current, used) for g in groups]


@router.get("/member-groups", response_model=list[GroupOut])
def list_groups(
    include_inactive: bool = True, principal: Principal = Depends(_read), db: Session = Depends(get_db)
) -> list[GroupOut]:
    return _groups_out(db, grpsvc.list_groups(db, include_inactive=include_inactive))


@router.post("/member-groups", response_model=GroupOut, status_code=201)
def create_group(
    body: grpsvc.GroupIn, principal: Principal = Depends(_master), db: Session = Depends(get_db)
) -> GroupOut:
    g = grpsvc.save_group(db, None, None, body, principal.actor)
    _commit(db)
    return _groups_out(db, [g])[0]


@router.put("/member-groups/{group_id}", response_model=GroupOut)
def update_group(
    group_id: uuid.UUID, body: GroupSave, principal: Principal = Depends(_master), db: Session = Depends(get_db)
) -> GroupOut:
    g = _group(db, group_id)
    data = grpsvc.GroupIn.model_validate(body.model_dump(exclude={"version"}))
    grpsvc.save_group(db, g, body.version, data, principal.actor)
    _commit(db)
    return _groups_out(db, [g])[0]


@router.delete("/member-groups/{group_id}", status_code=204, response_class=Response)
def delete_group(
    group_id: uuid.UUID,
    version: int = Query(),
    principal: Principal = Depends(_master),
    db: Session = Depends(get_db),
) -> Response:
    grpsvc.delete_group(db, _group(db, group_id), version, principal.actor)
    _commit(db)
    return Response(status_code=204)


@router.get("/members/{contact_id}/groups", response_model=list[ContactGroupOut])
def contact_groups(
    contact_id: uuid.UUID, principal: Principal = Depends(_read), db: Session = Depends(get_db)
) -> list[ContactGroupOut]:
    contact = _contact(db, principal, contact_id, "members.read")
    return [_cg_out(db, cg) for cg in grpsvc.contact_groups(db, contact.id)]


@router.post("/members/{contact_id}/groups", response_model=ContactGroupOut, status_code=201)
def add_contact_group(
    contact_id: uuid.UUID,
    body: grpsvc.ContactGroupIn,
    principal: Principal = Depends(_write),
    db: Session = Depends(get_db),
) -> ContactGroupOut:
    contact = _contact(db, principal, contact_id, "members.write")
    cg = grpsvc.add_contact_group(db, contact, body, principal.actor)
    _commit(db)
    db.refresh(cg)
    return _cg_out(db, cg)


@router.put("/members/{contact_id}/groups/{cg_id}", response_model=ContactGroupOut)
def update_contact_group(
    contact_id: uuid.UUID,
    cg_id: uuid.UUID,
    body: ContactGroupSave,
    principal: Principal = Depends(_write),
    db: Session = Depends(get_db),
) -> ContactGroupOut:
    contact = _contact(db, principal, contact_id, "members.write")
    cg = grpsvc.get_contact_group(db, contact, cg_id)
    data = grpsvc.ContactGroupIn.model_validate(body.model_dump(exclude={"version"}))
    grpsvc.update_contact_group(db, contact, cg, body.version, data, principal.actor)
    _commit(db)
    db.refresh(cg)
    return _cg_out(db, cg)


@router.delete("/members/{contact_id}/groups/{cg_id}", status_code=204, response_class=Response)
def remove_contact_group(
    contact_id: uuid.UUID,
    cg_id: uuid.UUID,
    version: int = Query(),
    principal: Principal = Depends(_write),
    db: Session = Depends(get_db),
) -> Response:
    contact = _contact(db, principal, contact_id, "members.write")
    grpsvc.remove_contact_group(db, contact, grpsvc.get_contact_group(db, contact, cg_id), version,
                                principal.actor)  # fmt: skip
    _commit(db)
    return Response(status_code=204)


# ---------------------------------------------------------------------------------------------- Haushalte


class HouseholdMemberOut(BaseModel):
    id: uuid.UUID
    contact_id: uuid.UUID
    label: str
    number: str | None
    is_member: bool
    role: str
    role_label: str


class HouseholdOut(BaseModel):
    id: uuid.UUID
    name: str
    note: str | None
    members: list[HouseholdMemberOut]
    version: int


class HouseholdCreate(hhsvc.HouseholdIn):
    #: erste Person (z. B. der Kontakt, von dem aus angelegt wird)
    member: hhsvc.MemberIn | None = None


class HouseholdSave(hhsvc.HouseholdIn):
    version: int


class HouseholdMemberAdd(hhsvc.MemberIn):
    version: int


class RoleSave(BaseModel):
    role: hhsvc.Role
    version: int


def _household_out(db: Session, h: Household) -> HouseholdOut:
    members = []
    for m in hhsvc.sorted_members(h):
        c = db.get(Contact, m.contact_id)
        assert c is not None
        members.append(HouseholdMemberOut(
            id=m.id, contact_id=c.id, label=hhsvc.contact_label(c), number=c.number, is_member=c.is_member,
            role=m.role, role_label=hhsvc.ROLE_LABELS[m.role],
        ))  # fmt: skip
    return HouseholdOut(id=h.id, name=h.name, note=h.note, members=members, version=h.version)


@router.get("/households", response_model=list[HouseholdOut])
def list_households(
    q: str | None = Query(default=None, max_length=100),
    principal: Principal = Depends(_read),
    db: Session = Depends(get_db),
) -> list[HouseholdOut]:
    return [_household_out(db, h) for h in hhsvc.list_households(db, q)]


@router.post("/households", response_model=HouseholdOut, status_code=201)
def create_household(
    body: HouseholdCreate, principal: Principal = Depends(_write), db: Session = Depends(get_db)
) -> HouseholdOut:
    if body.member is not None:
        _contact(db, principal, body.member.contact_id, "members.write")
    h = hhsvc.create_household(db, hhsvc.HouseholdIn(name=body.name, note=body.note), body.member, principal.actor)
    _commit(db)
    db.refresh(h)
    return _household_out(db, h)


@router.get("/households/{household_id}", response_model=HouseholdOut)
def get_household(
    household_id: uuid.UUID, principal: Principal = Depends(_read), db: Session = Depends(get_db)
) -> HouseholdOut:
    return _household_out(db, hhsvc.get_household(db, household_id))


@router.put("/households/{household_id}", response_model=HouseholdOut)
def update_household(
    household_id: uuid.UUID, body: HouseholdSave, principal: Principal = Depends(_write), db: Session = Depends(get_db)
) -> HouseholdOut:
    h = hhsvc.get_household(db, household_id)
    hhsvc.update_household(db, h, body.version, hhsvc.HouseholdIn(name=body.name, note=body.note), principal.actor)
    _commit(db)
    db.refresh(h)
    return _household_out(db, h)


@router.delete("/households/{household_id}", status_code=204, response_class=Response)
def delete_household(
    household_id: uuid.UUID,
    version: int = Query(),
    principal: Principal = Depends(_write),
    db: Session = Depends(get_db),
) -> Response:
    hhsvc.delete_household(db, hhsvc.get_household(db, household_id), version, principal.actor)
    _commit(db)
    return Response(status_code=204)


@router.post("/households/{household_id}/members", response_model=HouseholdOut, status_code=201)
def add_household_member(
    household_id: uuid.UUID,
    body: HouseholdMemberAdd,
    principal: Principal = Depends(_write),
    db: Session = Depends(get_db),
) -> HouseholdOut:
    _contact(db, principal, body.contact_id, "members.write")
    h = hhsvc.get_household(db, household_id)
    hhsvc.add_member(db, h, body.version, hhsvc.MemberIn(contact_id=body.contact_id, role=body.role),
                     principal.actor)  # fmt: skip
    _commit(db)
    db.refresh(h)
    return _household_out(db, h)


@router.put("/households/{household_id}/members/{member_id}", response_model=HouseholdOut)
def change_household_role(
    household_id: uuid.UUID,
    member_id: uuid.UUID,
    body: RoleSave,
    principal: Principal = Depends(_write),
    db: Session = Depends(get_db),
) -> HouseholdOut:
    h = hhsvc.get_household(db, household_id)
    hhsvc.change_role(db, h, body.version, member_id, body.role, principal.actor)
    _commit(db)
    db.refresh(h)
    return _household_out(db, h)


@router.delete("/households/{household_id}/members/{member_id}", status_code=204, response_class=Response)
def remove_household_member(
    household_id: uuid.UUID,
    member_id: uuid.UUID,
    version: int = Query(),
    principal: Principal = Depends(_write),
    db: Session = Depends(get_db),
) -> Response:
    hhsvc.remove_member(db, hhsvc.get_household(db, household_id), version, member_id, principal.actor)
    _commit(db)
    return Response(status_code=204)


@router.get("/members/{contact_id}/household", response_model=HouseholdOut | None)
def contact_household(
    contact_id: uuid.UUID, principal: Principal = Depends(_read), db: Session = Depends(get_db)
) -> HouseholdOut | None:
    contact = _contact(db, principal, contact_id, "members.read")
    h = hhsvc.of_contact(db, contact.id)
    return _household_out(db, h) if h is not None else None


# ------------------------------------------------------------------------------- Gesetzliche Vertretung


class GuardianOut(BaseModel):
    id: uuid.UUID
    guardian_contact_id: uuid.UUID | None
    label: str
    relation: str | None
    name: str | None
    street: str | None
    postal_code: str | None
    city: str | None
    email: str | None
    phone: str | None
    version: int


class WardOut(BaseModel):
    contact_id: uuid.UUID
    label: str


class GuardianshipOut(BaseModel):
    minor: bool
    #: Person unter 18 Jahren ohne eingetragene Vertretung
    missing: bool
    consent_on: date | None
    contact_version: int
    guardians: list[GuardianOut]
    #: Kontakte, für die dieser Kontakt Vertretung ist
    wards: list[WardOut]


class GuardianSave(gdsvc.GuardianIn):
    version: int


def _guardian_out(db: Session, g: LegalGuardian) -> GuardianOut:
    return GuardianOut(
        id=g.id, guardian_contact_id=g.guardian_contact_id, label=gdsvc.label(db, g), relation=g.relation,
        name=g.name, street=g.street, postal_code=g.postal_code, city=g.city, email=g.email, phone=g.phone,
        version=g.version,
    )  # fmt: skip


def _guardianship(db: Session, contact: Contact) -> GuardianshipOut:
    rows = gdsvc.guardians_of(db, contact.id)
    minor = gdsvc.is_minor(contact)
    return GuardianshipOut(
        minor=minor, missing=minor and not rows, consent_on=contact.guardian_consent_on,
        contact_version=contact.version, guardians=[_guardian_out(db, g) for g in rows],
        wards=[WardOut(contact_id=w.id, label=hhsvc.contact_label(w)) for w in gdsvc.wards_of(db, contact.id)],
    )  # fmt: skip


@router.get("/members/{contact_id}/guardians", response_model=GuardianshipOut)
def contact_guardians(
    contact_id: uuid.UUID, principal: Principal = Depends(_read), db: Session = Depends(get_db)
) -> GuardianshipOut:
    return _guardianship(db, _contact(db, principal, contact_id, "members.read"))


@router.post("/members/{contact_id}/guardians", response_model=GuardianshipOut, status_code=201)
def add_guardian(
    contact_id: uuid.UUID,
    body: gdsvc.GuardianIn,
    principal: Principal = Depends(_write),
    db: Session = Depends(get_db),
) -> GuardianshipOut:
    contact = _contact(db, principal, contact_id, "members.write")
    if body.guardian_contact_id is not None:
        _contact(db, principal, body.guardian_contact_id, "members.read")
    gdsvc.add_guardian(db, contact, body, principal.actor)
    _commit(db)
    db.refresh(contact)
    return _guardianship(db, contact)


@router.put("/members/{contact_id}/guardians/{guardian_id}", response_model=GuardianshipOut)
def update_guardian(
    contact_id: uuid.UUID,
    guardian_id: uuid.UUID,
    body: GuardianSave,
    principal: Principal = Depends(_write),
    db: Session = Depends(get_db),
) -> GuardianshipOut:
    contact = _contact(db, principal, contact_id, "members.write")
    if body.guardian_contact_id is not None:
        _contact(db, principal, body.guardian_contact_id, "members.read")
    g = gdsvc.get_guardian(db, contact, guardian_id)
    data = gdsvc.GuardianIn.model_validate(body.model_dump(exclude={"version"}))
    gdsvc.update_guardian(db, contact, g, body.version, data, principal.actor)
    _commit(db)
    db.refresh(contact)
    return _guardianship(db, contact)


@router.delete("/members/{contact_id}/guardians/{guardian_id}", status_code=204, response_class=Response)
def remove_guardian(
    contact_id: uuid.UUID,
    guardian_id: uuid.UUID,
    version: int = Query(),
    principal: Principal = Depends(_write),
    db: Session = Depends(get_db),
) -> Response:
    contact = _contact(db, principal, contact_id, "members.write")
    gdsvc.remove_guardian(db, contact, gdsvc.get_guardian(db, contact, guardian_id), version, principal.actor)
    _commit(db)
    return Response(status_code=204)


@router.put("/members/{contact_id}/guardian-consent", response_model=GuardianshipOut)
def set_guardian_consent(
    contact_id: uuid.UUID,
    body: gdsvc.ConsentIn,
    principal: Principal = Depends(_write),
    db: Session = Depends(get_db),
) -> GuardianshipOut:
    contact = _contact(db, principal, contact_id, "members.write")
    gdsvc.set_consent(db, contact, body, principal.actor)
    _commit(db)
    db.refresh(contact)
    return _guardianship(db, contact)


# ------------------------------------------------------------------------------------ Ehrungen und Jubiläen


class HonorTypeOut(BaseModel):
    id: uuid.UUID
    name: str
    min_years: int | None
    active: bool
    sort_order: int
    used: int
    version: int


class HonorTypeSave(hnsvc.HonorTypeIn):
    version: int


class HonorOut(BaseModel):
    id: uuid.UUID
    honor_type_id: uuid.UUID
    honor_type_name: str
    awarded_on: date
    note: str | None
    version: int


class HonorSave(hnsvc.HonorIn):
    version: int


class HonorsOut(BaseModel):
    honors: list[HonorOut]
    entry_date: date | None
    credited_entry_date: date | None
    #: Beginn der Mitgliedschaft für Jubiläen
    membership_start: date | None
    contact_version: int


class JubileeSettingsOut(BaseModel):
    years: list[int]
    version: int


def _types_out(db: Session, types: list[HonorType]) -> list[HonorTypeOut]:
    used = hnsvc.usage_counts(db)
    return [
        HonorTypeOut(id=t.id, name=t.name, min_years=t.min_years, active=t.active, sort_order=t.sort_order,
                     used=used.get(t.id, 0), version=t.version)
        for t in types
    ]  # fmt: skip


def _honors_out(db: Session, contact: Contact) -> HonorsOut:
    return HonorsOut(
        honors=[
            HonorOut(id=h.id, honor_type_id=h.honor_type_id, honor_type_name=h.honor_type.name,
                     awarded_on=h.awarded_on, note=h.note, version=h.version)
            for h in hnsvc.contact_honors(db, contact.id)
        ],
        entry_date=contact.entry_date, credited_entry_date=contact.credited_entry_date,
        membership_start=hnsvc.membership_start(contact), contact_version=contact.version,
    )  # fmt: skip


@router.get("/honor-types", response_model=list[HonorTypeOut])
def list_honor_types(principal: Principal = Depends(_read), db: Session = Depends(get_db)) -> list[HonorTypeOut]:
    return _types_out(db, hnsvc.list_types(db))


@router.post("/honor-types", response_model=HonorTypeOut, status_code=201)
def create_honor_type(
    body: hnsvc.HonorTypeIn, principal: Principal = Depends(_master), db: Session = Depends(get_db)
) -> HonorTypeOut:
    t = hnsvc.save_type(db, None, None, body, principal.actor)
    _commit(db)
    return _types_out(db, [t])[0]


@router.put("/honor-types/{type_id}", response_model=HonorTypeOut)
def update_honor_type(
    type_id: uuid.UUID, body: HonorTypeSave, principal: Principal = Depends(_master), db: Session = Depends(get_db)
) -> HonorTypeOut:
    t = hnsvc.get_type(db, type_id)
    hnsvc.save_type(db, t, body.version, hnsvc.HonorTypeIn.model_validate(body.model_dump(exclude={"version"})),
                    principal.actor)  # fmt: skip
    _commit(db)
    db.refresh(t)
    return _types_out(db, [t])[0]


@router.delete("/honor-types/{type_id}", status_code=204, response_class=Response)
def delete_honor_type(
    type_id: uuid.UUID,
    version: int = Query(),
    principal: Principal = Depends(_master),
    db: Session = Depends(get_db),
) -> Response:
    hnsvc.delete_type(db, hnsvc.get_type(db, type_id), version, principal.actor)
    _commit(db)
    return Response(status_code=204)


@router.get("/jubilee-settings", response_model=JubileeSettingsOut)
def get_jubilee_settings(principal: Principal = Depends(_read), db: Session = Depends(get_db)) -> JubileeSettingsOut:
    return JubileeSettingsOut(years=hnsvc.get_settings(db).years, version=hnsvc.settings_version(db))


@router.put("/jubilee-settings", response_model=JubileeSettingsOut)
def save_jubilee_settings(
    body: hnsvc.JubileeSettingsIn, principal: Principal = Depends(_master), db: Session = Depends(get_db)
) -> JubileeSettingsOut:
    hnsvc.save_settings(db, body, principal.actor)
    _commit(db)
    return JubileeSettingsOut(years=hnsvc.get_settings(db).years, version=hnsvc.settings_version(db))


@router.get("/members/{contact_id}/honors", response_model=HonorsOut)
def contact_honors(
    contact_id: uuid.UUID, principal: Principal = Depends(_read), db: Session = Depends(get_db)
) -> HonorsOut:
    return _honors_out(db, _contact(db, principal, contact_id, "members.read"))


@router.post("/members/{contact_id}/honors", response_model=HonorsOut, status_code=201)
def add_honor(
    contact_id: uuid.UUID, body: hnsvc.HonorIn, principal: Principal = Depends(_write), db: Session = Depends(get_db)
) -> HonorsOut:
    contact = _contact(db, principal, contact_id, "members.write")
    hnsvc.add_honor(db, contact, body, principal.actor)
    _commit(db)
    db.refresh(contact)
    return _honors_out(db, contact)


@router.put("/members/{contact_id}/honors/{honor_id}", response_model=HonorsOut)
def update_honor(
    contact_id: uuid.UUID,
    honor_id: uuid.UUID,
    body: HonorSave,
    principal: Principal = Depends(_write),
    db: Session = Depends(get_db),
) -> HonorsOut:
    contact = _contact(db, principal, contact_id, "members.write")
    h = hnsvc.get_honor(db, contact, honor_id)
    hnsvc.update_honor(db, contact, h, body.version, hnsvc.HonorIn.model_validate(body.model_dump(exclude={"version"})),
                       principal.actor)  # fmt: skip
    _commit(db)
    db.refresh(contact)
    return _honors_out(db, contact)


@router.delete("/members/{contact_id}/honors/{honor_id}", status_code=204, response_class=Response)
def remove_honor(
    contact_id: uuid.UUID,
    honor_id: uuid.UUID,
    version: int = Query(),
    principal: Principal = Depends(_write),
    db: Session = Depends(get_db),
) -> Response:
    contact = _contact(db, principal, contact_id, "members.write")
    hnsvc.remove_honor(db, contact, hnsvc.get_honor(db, contact, honor_id), version, principal.actor)
    _commit(db)
    return Response(status_code=204)


@router.put("/members/{contact_id}/credited-entry", response_model=HonorsOut)
def set_credited_entry(
    contact_id: uuid.UUID,
    body: hnsvc.CreditedEntryIn,
    principal: Principal = Depends(_write),
    db: Session = Depends(get_db),
) -> HonorsOut:
    contact = _contact(db, principal, contact_id, "members.write")
    hnsvc.set_credited_entry(db, contact, body, principal.actor)
    _commit(db)
    db.refresh(contact)
    return _honors_out(db, contact)
