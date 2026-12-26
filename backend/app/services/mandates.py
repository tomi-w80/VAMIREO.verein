"""SEPA-Lastschriftmandate (Phase 0.4.2, V-F-06, F-1, F-2).

- Erfassung von Hand in der Mitgliedsmaske (F-2); Referenz automatisch als Mitgliedsnummer mit laufender Nummer
  (``10.081-01``, F-1) oder von Hand (z. B. die bisherige Referenz aus WISO).
- Ein Mandat gehört zu einer Bankverbindung des Kontakts (Zahler). Es ist **gültig**, solange es nicht widerrufen,
  nicht verfallen (36 Monate ohne Einzug), bei einmaligen Mandaten noch nicht genutzt und die Bankverbindung am
  Einzugstag gültig ist.
- Nach dem ersten Einzug sind Referenz, Art und Unterschriftsdatum fest. Wechselt die Bankverbindung bzw. deren
  IBAN oder die Gläubiger-ID des Vereins, wird das beim nächsten Einzug als Änderung (Amendment) gemeldet.
- Widerruf statt Löschen; ungenutzte Mandate lassen sich löschen (Erfassungsfehler).
Rechte: ansehen mit ``members.read``, pflegen mit ``members.bank.write``. Audit und Historie enthalten nie die IBAN.
"""

import re
import uuid
from datetime import date

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import crypto
from app.core.errors import bad_request, conflict, not_found
from app.core.ids import uuid7
from app.core.time import berlin_today, utcnow
from app.domain import sepa
from app.models import Contact, DirectDebitItem, MemberBankAccount, SepaMandate
from app.models.sepa import MANDATE_TYPES, SEPA_REFERENCE_PATTERN
from app.services import audit
from app.services import member_bank as banksvc
from app.services.audit import Actor
from app.services.organization import get_organization

#: Verfall eines Mandats ohne Einzug (EPC SDD Core Rulebook)
EXPIRY_MONTHS = 36
STATUS_LABELS = {
    "active": "gültig",
    "revoked": "widerrufen",
    "expired": "verfallen",
    "used": "genutzt (einmalig)",
}
TYPE_LABELS = {"recurring": "wiederkehrend", "one_off": "einmalig"}
_REFERENCE = re.compile(SEPA_REFERENCE_PATTERN)


class MandateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bank_account_id: uuid.UUID
    #: leer = automatisch (Mitgliedsnummer mit laufender Nummer, F-1)
    reference: str | None = Field(default=None, max_length=35)
    mandate_type: str = "recurring"
    signed_on: date
    evidence: str | None = Field(default=None, max_length=500)
    note: str | None = Field(default=None, max_length=500)


def _clean(v: str | None) -> str | None:
    v = (v or "").strip()
    return v or None


def _context(mandate_id: uuid.UUID) -> str:
    return f"sepa_mandates:{mandate_id}"


def add_months(d: date, months: int) -> date:
    month = d.month - 1 + months
    year, month = d.year + month // 12, month % 12 + 1
    days = [31, 29 if year % 4 == 0 and (year % 100 != 0 or year % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31,
            30, 31][month - 1]  # fmt: skip
    return date(year, month, min(d.day, days))


def expires_on(m: SepaMandate) -> date:
    """Letzter Tag, an dem das Mandat ohne erneuten Einzug genutzt werden kann."""
    return add_months(m.last_used_on or m.signed_on, EXPIRY_MONTHS)


def status(m: SepaMandate, on: date | None = None) -> str:
    on = on or berlin_today()
    if m.revoked_at is not None:
        return "revoked"
    if m.mandate_type == "one_off" and m.use_count > 0:
        return "used"
    if on > expires_on(m):
        return "expired"
    return "active"


def usable_problem(db: Session, m: SepaMandate, on: date) -> str | None:
    """Grund, warum das Mandat am Einzugstag ``on`` nicht genutzt werden kann (None = nutzbar)."""
    st = status(m, on)
    if st != "active":
        return f"Mandat {m.reference} ist {STATUS_LABELS[st]}."
    if m.signed_on > on:
        return f"Mandat {m.reference} ist erst ab {m.signed_on:%d.%m.%Y} unterschrieben."
    acc = db.get(MemberBankAccount, m.bank_account_id)
    if acc is None or acc.erased_at is not None:
        return f"Zum Mandat {m.reference} fehlt die Bankverbindung."
    if (acc.valid_from and acc.valid_from > on) or (acc.valid_to and acc.valid_to < on):
        return f"Die Bankverbindung des Mandats {m.reference} ist am Einzugstag nicht gültig."
    return None


def list_mandates(db: Session, contact_id: uuid.UUID) -> list[SepaMandate]:
    return list(
        db.scalars(
            select(SepaMandate)
            .where(SepaMandate.contact_id == contact_id)
            .order_by(SepaMandate.revoked_at.is_not(None), SepaMandate.created_at.desc())
        )
    )


def get_mandate(db: Session, contact: Contact, mandate_id: uuid.UUID) -> SepaMandate:
    m = db.get(SepaMandate, mandate_id)
    if m is None or m.contact_id != contact.id:
        raise not_found()
    return m


def usable_mandate(db: Session, contact_id: uuid.UUID, on: date) -> tuple[SepaMandate | None, str | None]:
    """Neuestes nutzbares Mandat des Kontakts für den Einzugstag; sonst der Grund des neuesten Mandats."""
    mandates = list_mandates(db, contact_id)
    if not mandates:
        return None, "Kein SEPA-Mandat erfasst."
    first_problem = None
    for m in mandates:
        problem = usable_problem(db, m, on)
        if problem is None:
            return m, None
        first_problem = first_problem or problem
    return None, first_problem


def next_reference(db: Session, contact: Contact) -> str:
    if not contact.number:
        raise bad_request(
            "Ohne Mitgliedsnummer lässt sich die Mandatsreferenz nicht automatisch bilden. Bitte von Hand angeben.",
            {"reference": "Pflichtfeld (keine Mitgliedsnummer)"},
        )
    base = re.sub(r"[^A-Za-z0-9+?/:().,'-]", "", contact.number)
    n = db.scalar(select(func.count()).select_from(SepaMandate).where(SepaMandate.contact_id == contact.id)) or 0
    while True:
        n += 1
        ref = f"{base}-{n:02d}"
        if db.scalar(select(SepaMandate.id).where(SepaMandate.reference == ref)) is None:
            return ref


def _check(db: Session, contact: Contact, body: MandateIn, m: SepaMandate | None) -> MemberBankAccount:
    errors: dict[str, str] = {}
    acc = db.get(MemberBankAccount, body.bank_account_id)
    if acc is None or acc.contact_id != contact.id:
        errors["bank_account_id"] = "Bitte eine Bankverbindung dieses Kontakts wählen"
    elif acc.erased_at is not None:
        errors["bank_account_id"] = "Die Bankdaten dieser Verbindung sind gelöscht"
    if body.mandate_type not in MANDATE_TYPES:
        errors["mandate_type"] = "Unzulässiger Wert"
    if body.signed_on > berlin_today():
        errors["signed_on"] = "Das Datum der Unterschrift liegt in der Zukunft"
    ref = _clean(body.reference)
    if ref is not None:
        if not _REFERENCE.fullmatch(ref):
            errors["reference"] = (
                "Höchstens 35 Zeichen: Buchstaben, Ziffern und + ? / - : ( ) . , ' – ohne Leerzeichen und Umlaute"
            )
        else:
            other = db.scalar(select(SepaMandate.id).where(func.upper(SepaMandate.reference) == ref.upper()))
            if other is not None and (m is None or other != m.id):
                errors["reference"] = "Diese Mandatsreferenz ist bereits vergeben"
    if errors:
        raise bad_request("Bitte prüfen Sie die markierten Eingaben.", errors)
    assert acc is not None
    return acc


def _creditor_id(db: Session) -> str:
    cid = get_organization(db).creditor_id
    if not cid:
        raise bad_request(
            "Für SEPA-Mandate fehlt die Gläubiger-Identifikationsnummer des Vereins (sys → Organisation)."
        )
    return sepa.normalize(cid)


def create_mandate(db: Session, contact: Contact, body: MandateIn, actor: Actor) -> SepaMandate:
    creditor_id = _creditor_id(db)
    acc = _check(db, contact, body, None)
    m = SepaMandate(
        id=uuid7(),
        contact_id=contact.id,
        bank_account_id=acc.id,
        reference=_clean(body.reference) or next_reference(db, contact),
        mandate_type=body.mandate_type,
        signed_on=body.signed_on,
        creditor_id=creditor_id,
        evidence=_clean(body.evidence),
        note=_clean(body.note),
        created_by=actor.user_id,
    )
    db.add(m)
    db.flush()
    audit.record(db, "members.mandate.created", actor, object_type="contact", object_id=contact.id,
                 details={"mandate_id": str(m.id), "reference": m.reference, "iban": acc.iban_masked})  # fmt: skip
    return m


def _mark_amended(m: SepaMandate, old_iban: str) -> None:
    """Ursprüngliche IBAN für die Meldung beim nächsten Einzug merken (nur einmal bis zum Einzug)."""
    if m.use_count == 0 or m.original_iban_encrypted is not None:
        return
    m.original_iban_encrypted = crypto.encrypt_secret(old_iban, _context(m.id))
    m.amendment_pending = True


def original_iban(m: SepaMandate) -> str | None:
    return crypto.decrypt_secret(m.original_iban_encrypted, _context(m.id)) if m.original_iban_encrypted else None


def update_mandate(
    db: Session, contact: Contact, m: SepaMandate, version: int, body: MandateIn, actor: Actor
) -> SepaMandate:
    if version != m.version:
        raise conflict()
    if m.revoked_at is not None:
        raise bad_request("Ein widerrufenes Mandat lässt sich nicht mehr ändern.")
    acc = _check(db, contact, body, m)
    ref = _clean(body.reference) or m.reference
    if m.use_count > 0 and (ref != m.reference or body.mandate_type != m.mandate_type or body.signed_on != m.signed_on):
        raise bad_request(
            "Nach dem ersten Einzug lassen sich Referenz, Art und Datum der Unterschrift nicht mehr ändern. "
            "Für ein neues Mandat bitte ein weiteres erfassen und das bisherige widerrufen."
        )
    changed_account = acc.id != m.bank_account_id
    if changed_account:
        old = db.get(MemberBankAccount, m.bank_account_id)
        if old is not None and banksvc.reveal(old) != banksvc.reveal(acc):
            _mark_amended(m, banksvc.reveal(old))
    m.bank_account_id, m.reference, m.mandate_type, m.signed_on = acc.id, ref, body.mandate_type, body.signed_on
    m.evidence, m.note = _clean(body.evidence), _clean(body.note)
    db.flush()
    audit.record(db, "members.mandate.changed", actor, object_type="contact", object_id=contact.id,
                 details={"mandate_id": str(m.id), "reference": m.reference, "account_changed": changed_account,
                          "amendment_pending": m.amendment_pending})  # fmt: skip
    return m


def revoke_mandate(
    db: Session, contact: Contact, m: SepaMandate, version: int, revoked_on: date, reason: str, actor: Actor
) -> SepaMandate:
    if version != m.version:
        raise conflict()
    if m.revoked_at is not None:
        raise bad_request("Das Mandat ist bereits widerrufen.")
    text = (reason or "").strip()
    if len(text) < 3:
        raise bad_request("Bitte einen Grund angeben.", {"reason": "Pflichtfeld"})
    if revoked_on > berlin_today():
        raise bad_request("Bitte prüfen Sie die markierten Eingaben.", {"revoked_on": "Datum liegt in der Zukunft"})
    m.revoked_on, m.revoked_at, m.revoked_by, m.revoke_reason = revoked_on, utcnow(), actor.user_id, text[:500]
    db.flush()
    details = {"mandate_id": str(m.id), "reference": m.reference, "revoked_on": revoked_on.isoformat()}
    audit.record(db, "members.mandate.revoked", actor, object_type="contact", object_id=contact.id, details=details)
    return m


def delete_mandate(db: Session, contact: Contact, m: SepaMandate, version: int, actor: Actor) -> None:
    if version != m.version:
        raise conflict()
    used = db.scalar(select(DirectDebitItem.id).where(DirectDebitItem.mandate_id == m.id).limit(1))
    if m.use_count > 0 or used is not None:
        raise bad_request("Ein Mandat, das in einer Lastschrift steckt, lässt sich nur widerrufen, nicht löschen.")
    audit.record(db, "members.mandate.deleted", actor, object_type="contact", object_id=contact.id,
                 details={"mandate_id": str(m.id), "reference": m.reference})  # fmt: skip
    db.delete(m)


# ------------------------------------------------------------------------------------ Bankverbindung ändern


def before_account_change(db: Session, account: MemberBankAccount, new_iban: str | None) -> None:
    """Aufruf vor dem Ändern einer Bankverbindung: neue IBAN bei genutzten Mandaten als Änderung melden."""
    if new_iban is None:
        return
    old_iban = banksvc.reveal(account)
    if sepa.normalize(old_iban) == sepa.normalize(new_iban):
        return
    for m in db.scalars(select(SepaMandate).where(SepaMandate.bank_account_id == account.id)):
        _mark_amended(m, old_iban)


def has_mandates(db: Session, account_id: uuid.UUID) -> bool:
    return db.scalar(select(SepaMandate.id).where(SepaMandate.bank_account_id == account_id).limit(1)) is not None
