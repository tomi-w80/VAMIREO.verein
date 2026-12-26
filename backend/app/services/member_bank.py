"""Bankverbindungen der Mitglieder (Pflichtenheft §6, Vorgabe des Vereins vom 22.12.2026).

Die IBAN wird geprüft (Aufbau, Länge, Prüfziffer) und nur verschlüsselt gespeichert (AES-256-GCM mit einem aus
dem Master-Key abgeleiteten Schlüssel; Kontext = Datensatz-ID, damit ein Chiffrat nicht in einen anderen
Datensatz kopiert werden kann). Angezeigt wird die maskierte Form; die vollständige IBAN sieht nur, wer
``members.bank.read`` hat, und jede Anzeige steht im Audit-Protokoll. Audit und Historie enthalten nie die IBAN.
Mehrere Verbindungen je Kontakt sind möglich und über den Zeitraum historisierbar. SEPA-Mandate (0.4.2) verweisen
auf eine Bankverbindung: Eine geänderte IBAN wird beim nächsten Einzug gemeldet, eine Verbindung mit Mandat lässt sich
nicht löschen (``app/services/mandates.py``).
"""

import uuid
from datetime import date

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import crypto
from app.core.errors import bad_request, conflict, not_found
from app.core.ids import uuid7
from app.domain import iban as ibandom
from app.models import Contact, MemberBankAccount
from app.services import audit
from app.services.audit import Actor

_HMAC_PURPOSE = "member-iban"


class BankAccountIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    #: Beim Ändern leer lassen, um die gespeicherte IBAN zu behalten
    iban: str | None = Field(default=None, max_length=50)
    bic: str | None = Field(default=None, max_length=20)
    account_holder: str | None = Field(default=None, max_length=200)
    bank_name: str | None = Field(default=None, max_length=200)
    valid_from: date | None = None
    valid_to: date | None = None


def _context(account_id: uuid.UUID) -> str:
    return f"member_bank_accounts:{account_id}"


def iban_hmac(iban: str) -> str:
    return crypto.hmac_hex(_HMAC_PURPOSE, iban)


ERASED_MESSAGE = "Die Bankdaten dieser Verbindung sind nach dem Löschkonzept gelöscht."


def reveal(account: MemberBankAccount) -> str:
    if account.iban_encrypted is None:
        raise bad_request(ERASED_MESSAGE)
    return crypto.decrypt_secret(account.iban_encrypted, _context(account.id))


def _clean(v: str | None) -> str | None:
    v = (v or "").strip()
    return v or None


def list_accounts(db: Session, contact_id: uuid.UUID) -> list[MemberBankAccount]:
    return list(
        db.execute(
            select(MemberBankAccount)
            .where(MemberBankAccount.contact_id == contact_id)
            .order_by(MemberBankAccount.valid_to.desc().nulls_first(), MemberBankAccount.created_at.desc())
        ).scalars()
    )


def get_account(db: Session, contact: Contact, account_id: uuid.UUID) -> MemberBankAccount:
    acc = db.get(MemberBankAccount, account_id)
    if acc is None or acc.contact_id != contact.id:
        raise not_found()
    return acc


def save_account(
    db: Session,
    contact: Contact,
    account: MemberBankAccount | None,
    version: int | None,
    body: BankAccountIn,
    actor: Actor,
    *,
    source: str = "manual",
) -> MemberBankAccount:
    errors: dict[str, str] = {}
    raw_iban, raw_bic = _clean(body.iban), _clean(body.bic)
    iban = ibandom.normalize(raw_iban) if raw_iban else None
    if account is None and iban is None:
        errors["iban"] = "Pflichtfeld"
    if iban is not None and (msg := ibandom.check(iban)):
        errors["iban"] = msg
    bic = ibandom.normalize(raw_bic) if raw_bic else None
    if bic is not None and (msg := ibandom.check_bic(bic)):
        errors["bic"] = msg
    if body.valid_from and body.valid_to and body.valid_to < body.valid_from:
        errors["valid_to"] = "„Bis“ liegt vor „Von“"
    if errors:
        raise bad_request("Bitte prüfen Sie die markierten Eingaben.", errors)
    if account is None:
        account = MemberBankAccount(id=uuid7(), contact_id=contact.id, created_by=actor.user_id)
        action = "members.bank_account.created"
    else:
        if version != account.version:
            raise conflict()
        if account.erased_at is not None:
            raise bad_request(ERASED_MESSAGE + " Bitte eine neue Bankverbindung anlegen.")
        action = "members.bank_account.changed"
        from app.services import mandates  # zyklischer Import (mandates nutzt reveal)

        mandates.before_account_change(db, account, iban)
    if iban is not None:
        account.iban_encrypted = crypto.encrypt_secret(iban, _context(account.id))
        account.iban_masked = ibandom.mask(iban)
        account.iban_hmac = iban_hmac(iban)
    account.bic = bic
    account.account_holder = _clean(body.account_holder)
    account.bank_name = _clean(body.bank_name)
    account.valid_from, account.valid_to = body.valid_from, body.valid_to
    if account not in db:
        db.add(account)
    db.flush()
    details = {"iban": account.iban_masked, "iban_changed": iban is not None, "source": source}
    audit.record(db, action, actor, object_type="contact", object_id=contact.id, details=details)
    return account


def delete_account(db: Session, contact: Contact, account: MemberBankAccount, version: int, actor: Actor) -> None:
    if version != account.version:
        raise conflict()
    from app.services import mandates

    if mandates.has_mandates(db, account.id):
        raise bad_request(
            "Zu dieser Bankverbindung gibt es ein SEPA-Mandat. Bitte die Verbindung beenden (Gültig bis) statt sie zu "
            "löschen."
        )
    audit.record(db, "members.bank_account.deleted", actor, object_type="contact", object_id=contact.id,
                 details={"iban": account.iban_masked})  # fmt: skip
    db.delete(account)


def reveal_logged(db: Session, contact: Contact, account: MemberBankAccount, actor: Actor) -> str:
    """Vollständige IBAN für die Anzeige; die Anzeige wird protokolliert."""
    value = reveal(account)
    audit.record(db, "members.bank_account.revealed", actor, object_type="contact", object_id=contact.id,
                 details={"iban": account.iban_masked})  # fmt: skip
    return value


def find_contacts_with_iban(db: Session, iban: str) -> list[uuid.UUID]:
    """Kontakte, bei denen dieselbe IBAN hinterlegt ist (Abgleich über HMAC, ohne Entschlüsselung)."""
    rows = db.execute(select(MemberBankAccount.contact_id).where(MemberBankAccount.iban_hmac == iban_hmac(iban)))
    return list(dict.fromkeys(rows.scalars()))
