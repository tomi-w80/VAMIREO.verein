"""Übungsdaten für eine Übungsinstallation (0.9.4, Entscheidungen AB-2 und AB-3).

Füllt eine **leere** Übungsinstallation mit erfundenen Daten: etwa 60 Kontakte (Familien, Minderjährige mit
gesetzlicher Vertretung, Ausgetretene, Nichtmitglieder), Beiträge mit Lastschrift und Überweisung, ein abgerechnetes
Vorjahr mit Rechnungen, Zahlungen, einer Rücklastschrift und offenen Posten, Bankkonto und Kasse mit Umsätzen,
Buchungen und Belegen, einer Spende mit Entwurf der Zuwendungsbestätigung, einem Förderprojekt und Budgets.

Alle Namen, Anschriften, Bankverbindungen und Beträge sind erfunden (V-X-04). Die Bankleitzahl 37040044 und die
Gläubiger-ID DE98ZZZ09999999999 sind die üblichen Beispielwerte; Lastschriftdateien der Übung werden nie bei einer
Bank eingereicht (Übungsmodus, AB-2).

Die Vorgänge des Vorjahres laufen über die fachlichen Dienste, als wären sie an den jeweiligen Tagen ausgeführt
worden: Für die Dauer eines Schritts liefert ``berlin_today`` in den Diensten den simulierten Tag (``_clock``).
Zeitstempel (z. B. „angelegt am“) tragen die tatsächliche Uhrzeit des Laufs; nur die Versanddaten der Rechnungen
werden auf den simulierten Tag gesetzt, weil die Vorabinformation der Lastschrift daran gemessen wird.
"""

from __future__ import annotations

import sys
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.authn import passwords
from app.authz.permissions import DEFAULT_ROLES
from app.core import time as clock_module
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.time import BERLIN, utcnow
from app.domain import pain008
from app.models import (
    AccountTransaction,
    ClassPurpose,
    ClassType,
    Contact,
    ContributionType,
    FinanceAccount,
    Invoice,
    PaymentTerm,
    Role,
    RolePermission,
    User,
    UserRoleAssignment,
)
from app.services import (
    accounting,
    audit,
    billing,
    budgets,
    clamav,
    contributions,
    delivery,
    direct_debits,
    donations,
    dunning,
    finance,
    funding,
    guardians,
    honors,
    households,
    ledger,
    mandates,
    member_bank,
    member_functions,
    member_groups,
    members,
    organization,
    receipts,
    statement_import,
)
from app.services.audit import Actor

CLUB_NAME = "Übungsverein Musterstadt e. V."
CLUB_IBAN_ACCOUNT = "0532013000"
BLZ = "37040044"
CREDITOR_ID = "DE98ZZZ09999999999"
USER_PREFIX = "uebung."

#: Kurzname des Benutzers je Standardrolle (die Systemadministration legt das Skript mit ``create-admin`` an)
ROLE_USERS = {
    "member_management": ("mitglieder", "Mira", "Mitgliederpflege"),
    "contribution_management": ("beitraege", "Bea", "Beitragswesen"),
    "billing": ("abrechnung", "Arne", "Abrechnung"),
    "finance": ("finanzen", "Fiona", "Finanzen"),
    "accounting": ("buchhaltung", "Bruno", "Buchhaltung"),
    "cash_audit": ("kassenpruefung", "Kai", "Kassenprüfung"),
}
#: Rechte, die keine Standardrolle enthält; die Übungsrolle „Übung Vorstand“ bündelt sie (für zwei Personen,
#: weil Löschungen eine zweite Person freigeben muss)
BOARD_PERMISSIONS = (
    "privacy.deletions",
    "privacy.disclosure",
    "billing.settings",
    "accounting.settings",
    "accounting.reopen",
    "members.read",
)
BOARD_USERS = (("vorstand", "Vera", "Vorstand"), ("vorstand2", "Viktor", "Vorstand"))

_FIRST_F = (
    "Anna",
    "Berta",
    "Clara",
    "Doris",
    "Elke",
    "Frieda",
    "Gisela",
    "Hanna",
    "Ilse",
    "Jana",
    "Karin",
    "Lena",
    "Maria",
    "Nora",
    "Olga",
    "Paula",
    "Rita",
    "Sabine",
    "Tina",
    "Ute",
    "Vera",
    "Wilma",
    "Xenia",
)
_FIRST_M = (
    "Anton",
    "Bernd",
    "Carl",
    "Dieter",
    "Emil",
    "Frank",
    "Georg",
    "Hugo",
    "Ingo",
    "Jonas",
    "Klaus",
    "Lars",
    "Martin",
    "Norbert",
    "Otto",
    "Peter",
    "Ralf",
    "Stefan",
    "Tom",
    "Uwe",
    "Volker",
    "Walter",
    "Xaver",
)
_LAST = (
    "Ahorn",
    "Birke",
    "Eiche",
    "Linde",
    "Tanne",
    "Kiefer",
    "Esche",
    "Ulme",
    "Buche",
    "Erle",
    "Weide",
    "Pappel",
    "Kastanie",
    "Holunder",
    "Hasel",
    "Lärche",
    "Eibe",
    "Fichte",
    "Wacholder",
    "Mistel",
)
_STREETS = ("Musterstraße", "Lindenweg", "Am Beispielpark", "Probegasse", "Schulstraße", "Gartenweg")
_DISTRICTS = ("Altstadt", "Nord", "Süd")
GENERIC_MEMBERS = 46
#: Mitglieder (Index in der Liste), die das Vorjahr nicht bezahlt haben – daraus entstehen die Mahnvorschläge
UNPAID = (3, 9, 15, 21, 27)
#: teilweise bezahlt (20 € von der Rechnung)
PARTIAL = 33
#: zum 30.06. des Vorjahres ausgetreten
EXIT_MIDYEAR = (5, 17, 29)
#: schon vor dem Vorjahr ausgetreten (keine Beiträge mehr)
EXIT_EARLIER = (41,)


#: Bezeichnungen der Anzahlen für die Ausgabe der Kommandozeile
LABELS = {
    "users": "Übungsbenutzer",
    "contacts": "Kontakte",
    "members": "davon Mitglieder",
    "households": "Haushalte",
    "guardians": "Gesetzliche Vertretungen",
    "contribution_types": "Beiträge im Pool",
    "assignments": "Beitragszuordnungen",
    "mandates": "SEPA-Mandate",
    "invoices": "Rechnungen",
    "open_invoices": "davon offen",
    "debit_batches": "Lastschriftstapel",
    "debit_returns": "Rücklastschriften",
    "statement_imports": "Kontoauszüge",
    "transactions": "Umsätze",
    "allocations": "Zahlungszuordnungen",
    "bookings": "Buchungen von Hand (weitere aus Zahlungszuordnungen vorbelegt)",
    "finalized_bookings": "Festgeschriebene Buchungen",
    "documents": "Belege",
    "funding_projects": "Förderprojekte",
    "donations": "Spenden",
    "donation_receipt_drafts": "Entwürfe von Zuwendungsbestätigungen",
    "budgets": "Budgets",
    "dunning_proposals": "Mahnvorschläge",
    "deferrals": "Stundungen",
}


def usernames() -> list[str]:
    return [USER_PREFIX + short for short, _, _ in (*ROLE_USERS.values(), *BOARD_USERS)]


class TrainingDataRefused(Exception):
    """Die Übungsdaten lassen sich nicht anlegen (Grund in deutscher Sprache)."""


@dataclass
class _Ctx:
    today: date
    year: int
    admin: Actor = field(default_factory=lambda: audit.SYSTEM)
    users: dict[str, Actor] = field(default_factory=dict)
    contacts: list[Contact] = field(default_factory=list)
    generic: list[Contact] = field(default_factory=list)
    types: dict[str, ContributionType] = field(default_factory=dict)
    terms: dict[str, uuid.UUID] = field(default_factory=dict)
    bank: FinanceAccount | None = None
    cash: FinanceAccount | None = None
    counts: dict[str, int] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def actor(self, key: str) -> Actor:
        return self.users.get(key, self.admin)

    def add(self, key: str, n: int = 1) -> None:
        self.counts[key] = self.counts.get(key, 0) + n


# --------------------------------------------------------------------------------------------------------- Hilfen


@contextmanager
def _clock(day: date) -> Iterator[None]:
    """Für die Dauer des Blocks liefert ``berlin_today`` in allen geladenen App-Modulen den simulierten Tag."""
    original = clock_module.berlin_today
    patched = [
        mod
        for name, mod in list(sys.modules.items())
        if (name == "app" or name.startswith("app.")) and getattr(mod, "berlin_today", None) is original
    ]
    for mod in patched:
        mod.berlin_today = lambda d=day: d  # type: ignore[attr-defined]
    try:
        yield
    finally:
        for mod in patched:
            mod.berlin_today = original  # type: ignore[attr-defined]


def iban(account: str, blz: str = BLZ) -> str:
    """Prüfziffernrichtige, erfundene deutsche IBAN."""
    bban = blz + account.zfill(10)
    number = int("".join(str(int(c, 36)) for c in bban + "DE00"))
    return f"DE{98 - number % 97:02d}{bban}"


def _ascii(text: str) -> str:
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss"), ("Ä", "Ae"), ("Ö", "Oe"), ("Ü", "Ue")):
        text = text.replace(a, b)
    return text


def _euro(value: str) -> Decimal:
    return Decimal(value)


def _de(amount: Decimal) -> str:
    return f"{amount:.2f}".replace(".", ",")


def _on(day: date, hour: int = 12) -> datetime:
    return datetime.combine(day, time(hour, 0), tzinfo=BERLIN).astimezone(UTC)


def has_business_data(db: Session) -> bool:
    for model in (Contact, Invoice, AccountTransaction, FinanceAccount, ContributionType):
        if db.scalar(select(func.count()).select_from(model)):
            return True
    return False


# ------------------------------------------------------------------------------------------------------ Einstieg


def seed(db: Session, *, today: date, password: str) -> dict[str, int]:
    """Legt die Übungsdaten an und gibt die Anzahlen je Bereich zurück. Der Aufrufer committet nicht: ``seed``
    committet selbst am Ende; bei einem Fehler wird alles zurückgerollt."""
    if not get_settings().training_mode:
        raise TrainingDataRefused("Übungsdaten gibt es nur in einer Übungsinstallation (VEREIN_TRAINING_MODE=true).")
    if has_business_data(db):
        raise TrainingDataRefused(
            "Die Datenbank enthält bereits fachliche Daten. Übungsdaten werden nur in eine leere Übungsinstallation "
            "geschrieben."
        )
    if db.scalar(select(User.id).where(User.username.like(f"{USER_PREFIX}%"))):
        raise TrainingDataRefused("Es gibt bereits Übungsbenutzer; die Übungsdaten sind schon angelegt.")
    if problems := passwords.policy_violations(password, USER_PREFIX + "benutzer"):
        raise TrainingDataRefused("Das Passwort entspricht nicht der Richtlinie: " + " ".join(problems))
    ctx = _Ctx(today=today, year=today.year - 1)
    try:
        _users(db, ctx, password)
        with _clock(date(ctx.year, 1, 2)):
            _organization(db, ctx)
            _classification(db, ctx)
            _accounts(db, ctx)
            _pool(db, ctx)
            _master_data(db, ctx)
            _contacts(db, ctx)
            _relations(db, ctx)
            _assignments(db, ctx)
        _first_billing(db, ctx)
        _midyear(db, ctx)
        _recent(db, ctx)
        audit.record(db, "training.seeded", audit.SYSTEM, details=dict(ctx.counts), system=True)
        db.commit()
    except AppError as exc:
        db.rollback()
        fields = "; ".join(f"{k}: {v}" for k, v in (exc.field_errors or {}).items())
        detail = f" ({fields})" if fields else ""
        raise TrainingDataRefused(f"Übungsdaten konnten nicht angelegt werden: {exc.message}{detail}") from exc
    except Exception:
        db.rollback()
        raise
    return dict(ctx.counts)


def notes_of(counts: dict[str, int]) -> list[str]:
    """Hinweise zum Ergebnis (z. B. ausgelassene Belege ohne Virenprüfung)."""
    out = []
    if counts.get("documents", 0) == 0:
        out.append("Belege wurden nicht abgelegt, weil die Virenprüfung (ClamAV) nicht erreichbar war.")
    return out


# ---------------------------------------------------------------------------------------------------- Benutzer


def _user(db: Session, ctx: _Ctx, short: str, first: str, last: str, password: str, role: Role) -> Actor:
    username = USER_PREFIX + short
    user = User(
        account_type="local",
        username=username,
        first_name=first,
        last_name=last,
        email=f"{username}@example.org",
        is_active=True,
        password_hash=passwords.hash_password(password),
        must_change_password=False,
        password_changed_at=utcnow(),
    )
    db.add(user)
    db.flush()
    db.add(UserRoleAssignment(user_id=user.id, role_id=role.id, scope_type="global", reason="Übungsdaten"))
    audit.record(
        db,
        "user.created",
        audit.SYSTEM,
        object_type="user",
        object_id=user.id,
        details={"account_type": "local", "via": "training-data", "role": role.key},
        system=True,
    )
    ctx.add("users")
    return Actor(user.id)


def _users(db: Session, ctx: _Ctx, password: str) -> None:
    roles = {r.key: r for r in db.scalars(select(Role))}
    for d in DEFAULT_ROLES:
        if d.key in ROLE_USERS:
            short, first, last = ROLE_USERS[d.key]
            ctx.users[d.key] = _user(db, ctx, short, first, last, password, roles[d.key])
    board = Role(
        key="uebung_vorstand",
        name="Übung Vorstand",
        description="Nur in der Übungsinstallation: Löschliste, Auskunft, Abrechnungs- und Buchhaltungseinstellungen.",
        is_system=False,
        permissions=[RolePermission(permission_key=p) for p in sorted(BOARD_PERMISSIONS)],
    )
    db.add(board)
    db.flush()
    for short, first, last in BOARD_USERS:
        ctx.users[short] = _user(db, ctx, short, first, last, password, board)
    ctx.admin = ctx.users["finance"]


# ------------------------------------------------------------------------------------------------ Stammdaten


def _organization(db: Session, ctx: _Ctx) -> None:
    org = organization.get_organization(db)
    values = {
        **org.model_dump(),
        "name": CLUB_NAME,
        "short_name": "Übungsverein",
        "street": "Musterstraße 1",
        "postal_code": "01234",
        "city": "Musterstadt",
        "email": "vorstand@example.org",
        "register_court": "Amtsgericht Musterstadt",
        "register_number": "VR 0000",
        "tax_office": "Finanzamt Musterstadt",
        "tax_number": "00/000/00000",
        "exemption_kind": "notice",
        "exemption_notice_date": date(ctx.year, 3, 1),
        "exemption_period": f"{ctx.year - 3} bis {ctx.year - 1}",
        "tax_privileged_purposes": "der Jugendhilfe und des Sports",
        "creditor_id": CREDITOR_ID,
        "bank_account_holder": CLUB_NAME,
        "iban": iban(CLUB_IBAN_ACCOUNT),
        "bic": "COBADEFFXXX",
        "bank_name": "Beispielbank",
        "fiscal_year_start_month": 1,
    }
    org = organization.Organization.model_validate({k: v for k, v in values.items() if k in org.model_fields})
    organization.save_organization(db, org, ctx.admin.user_id)
    members.save_number_range(db, members.NumberRange(auto=True, next=10001), ctx.admin.user_id)
    cfg = donations.get_settings(db)
    body = donations.DonationSettingsIn.model_validate(
        {
            **cfg.model_dump(),
            "signatory_name": "Vera Vorstand",
            "signatory_function": "Vorsitzende",
            "version": donations.settings_version(db),
        }
    )
    donations.save_settings(db, body, ctx.admin)


def _type(db: Session, code: str) -> ClassType:
    return db.scalars(select(ClassType).where(ClassType.code == code)).one()


def _purpose(db: Session, typ: ClassType) -> ClassPurpose | None:
    return db.scalars(select(ClassPurpose).where(ClassPurpose.type_id == typ.id).order_by(ClassPurpose.code)).first()


def _split(
    db: Session,
    code: str,
    amount: Decimal,
    *,
    project_id: uuid.UUID | None = None,
    purpose: ClassPurpose | None = None,
    sphere: str = "ideell",
) -> accounting.SplitIn:
    typ = _type(db, code)
    pur = purpose or _purpose(db, typ)
    assert pur is not None
    return accounting.SplitIn(
        amount=amount,
        category_id=typ.category_id,
        type_id=typ.id,
        purpose_id=pur.id,
        project_id=project_id,
        sphere=typ.default_sphere or sphere,
    )


def _classification(db: Session, ctx: _Ctx) -> None:
    ctx.add("classification_types", accounting.seed_proposal(db, ctx.actor("accounting")))


def _accounts(db: Session, ctx: _Ctx) -> None:
    start = date(ctx.year, 1, 1)
    ctx.bank = finance.create_account(
        db,
        finance.AccountIn(
            kind="bank",
            name="Girokonto Übung",
            iban=iban(CLUB_IBAN_ACCOUNT),
            bic="COBADEFFXXX",
            bank_name="Beispielbank",
            holder=CLUB_NAME,
            opening_balance=_euro("4850.00"),
            opening_date=start,
        ),
        ctx.actor("finance"),
    )
    ctx.cash = finance.create_account(
        db,
        finance.AccountIn(kind="cash", name="Vereinskasse", opening_balance=_euro("320.00"), opening_date=start),
        ctx.actor("finance"),
    )
    ctx.add("finance_accounts", 2)


def _pool(db: Session, ctx: _Ctx) -> None:
    actor = ctx.actor("contribution_management")
    # „Überweisung 30 Tage“ legt die Migration als Startwert an; sonst neu anlegen
    transfer = db.scalars(select(PaymentTerm).where(PaymentTerm.name == "Überweisung 30 Tage")).first()
    if transfer is None:
        transfer = contributions.save_payment_term(
            db,
            None,
            None,
            contributions.PaymentTermIn(name="Überweisung 30 Tage", method="transfer", due_days=30, is_default=True),
            actor,
        )
    debit = contributions.save_payment_term(
        db, None, None, contributions.PaymentTermIn(name="SEPA-Lastschrift", method="direct_debit", due_days=14), actor
    )
    ctx.terms = {"transfer": transfer.id, "debit": debit.id}
    start = date(ctx.year, 1, 1)
    for key, name, amount, code in (
        ("adult", "Mitgliedsbeitrag Erwachsene", "60.00", "E10.01"),
        ("reduced", "Mitgliedsbeitrag ermäßigt", "30.00", "E10.02"),
        ("family", "Familienbeitrag", "96.00", "E10.01"),
        ("support", "Fördermitgliedschaft", "120.00", "E10.01"),
    ):
        t = contributions.create_type(
            db,
            contributions.ContributionTypeCreate(
                name=name, amount=_euro(amount), valid_from=start, description="Übungsdaten (erfunden)"
            ),
            actor,
        )
        ctx.types[key] = t
        typ = _type(db, code)
        pur = _purpose(db, typ)
        assert pur is not None
        ledger.set_default(
            db,
            "pool",
            t.id,
            ledger.DefaultIn(category_id=typ.category_id, type_id=typ.id, purpose_id=pur.id),
            ctx.actor("accounting"),
        )
        extra = _type(db, "E10.03")
        extra_pur = _purpose(db, extra)
        assert extra_pur is not None
        ledger.set_default(
            db,
            "pool_extra",
            t.id,
            ledger.DefaultIn(category_id=extra.category_id, type_id=extra.id, purpose_id=extra_pur.id),
            ctx.actor("accounting"),
        )
    # Beitragserhöhung zum laufenden Jahr (Rate ab 01.01.)
    contributions.add_rate(
        db,
        ctx.types["adult"],
        contributions.RateIn(
            valid_from=date(ctx.today.year, 1, 1),
            amount=_euro("66.00"),
            note="Beschluss der Mitgliederversammlung (fiktiv)",
        ),
        actor,
    )
    ctx.add("contribution_types", len(ctx.types))


@dataclass
class _Master:
    functions: dict[str, uuid.UUID] = field(default_factory=dict)
    groups: dict[str, uuid.UUID] = field(default_factory=dict)
    honors: dict[str, uuid.UUID] = field(default_factory=dict)


_MASTER = _Master()


def _master_data(db: Session, ctx: _Ctx) -> None:
    actor = ctx.actor("member_management")
    _MASTER.functions.clear()
    _MASTER.groups.clear()
    _MASTER.honors.clear()
    for pos, name in enumerate(("Vorsitz", "Kassenwart", "Schriftführung", "Kassenprüfung", "Übungsleitung"), 1):
        fn = member_functions.save_function(
            db, None, None, member_functions.FunctionIn(name=name, sort_order=pos), actor
        )
        _MASTER.functions[name] = fn.id
    sport = member_groups.save_group(
        db, None, None, member_groups.GroupIn(name="Abteilung Sport", kind="Abteilung"), actor
    )
    _MASTER.groups["sport"] = sport.id
    for key, name, parent, leader in (
        ("swim", "Schwimmgruppe", sport.id, "Otto Tanne"),
        ("choir", "Chor", None, "Hanna Kiefer"),
    ):
        g = member_groups.save_group(
            db, None, None, member_groups.GroupIn(name=name, kind="Gruppe", parent_id=parent, leader=leader), actor
        )
        _MASTER.groups[key] = g.id
    for pos, (name, years) in enumerate(
        (("Ehrennadel Silber", 10), ("Ehrennadel Gold", 25), ("Ehrenmitglied", None)), 1
    ):
        h = honors.save_type(db, None, None, honors.HonorTypeIn(name=name, min_years=years, sort_order=pos), actor)
        _MASTER.honors[name] = h.id
    ctx.add("functions", len(_MASTER.functions))
    ctx.add("groups", len(_MASTER.groups))
    ctx.add("honor_types", len(_MASTER.honors))


# ------------------------------------------------------------------------------------------------- Kontakte


def _contact(db: Session, ctx: _Ctx, **values: Any) -> Contact:
    body = members.ContactIn.model_validate({"assign_number": values.get("is_member", True), **values})
    c = members.create_contact(db, body, ctx.actor("member_management"))
    ctx.contacts.append(c)
    ctx.add("contacts")
    if c.is_member:
        ctx.add("members")
    return c


def _address(i: int) -> dict[str, str]:
    return {
        "street": f"{_STREETS[i % len(_STREETS)]} {1 + (i * 7) % 60}",
        "postal_code": "01234",
        "city": "Musterstadt",
        "country": "DE",
        "district": _DISTRICTS[i % len(_DISTRICTS)],
    }


def _email(first: str, last: str) -> str:
    return f"{_ascii(first).lower()}.{_ascii(last).lower()}@example.org"


def _contacts(db: Session, ctx: _Ctx) -> None:
    y = ctx.year
    for i in range(GENERIC_MEMBERS):
        female = i % 2 == 0
        first = (_FIRST_F if female else _FIRST_M)[(i // 2) % len(_FIRST_F)]
        last = _LAST[i % len(_LAST)]
        entry = date(1990 + (i * 5) % (y - 1990), 1 + (i * 5) % 12, 1)
        exit_date = date(y, 6, 30) if i in EXIT_MIDYEAR else (date(y - 1, 12, 31) if i in EXIT_EARLIER else None)
        c = _contact(
            db,
            ctx,
            kind="person",
            salutation="Frau" if female else "Herr",
            first_name=first,
            last_name=last,
            birth_date=date(1948 + (i * 7) % 52, 1 + i % 12, 1 + (i * 3) % 28),
            entry_date=entry,
            exit_date=exit_date,
            email=_email(first, last) if i % 3 else None,
            phone1=f"01234 {100000 + i * 137}" if i % 4 == 0 else None,
            **_address(i),
        )
        ctx.generic.append(c)


@dataclass
class _Family:
    household: str
    people: list[tuple[Contact, str]]


_FAMILIES: list[_Family] = []
_EXTRA: dict[str, Contact] = {}


def _relations(db: Session, ctx: _Ctx) -> None:
    """Familien mit Haushalten, Minderjährige mit gesetzlicher Vertretung, Nichtmitglieder, Neuzugänge."""
    y, t = ctx.year, ctx.today
    _FAMILIES.clear()
    _EXTRA.clear()
    addr = _address(50)
    julia = _contact(
        db,
        ctx,
        salutation="Frau",
        first_name="Julia",
        last_name="Morgenroth",
        birth_date=date(1984, 4, 12),
        entry_date=date(2015, 3, 1),
        email="julia.morgenroth@example.org",
        **addr,
    )
    markus = _contact(
        db,
        ctx,
        salutation="Herr",
        first_name="Markus",
        last_name="Morgenroth",
        birth_date=date(1982, 9, 3),
        entry_date=date(2015, 3, 1),
        **addr,
    )
    lina = _contact(
        db,
        ctx,
        first_name="Lina",
        last_name="Morgenroth",
        birth_date=date(t.year - 10, 5, 12),
        entry_date=date(2019, 6, 1),
        **addr,
    )
    paul = _contact(
        db,
        ctx,
        first_name="Paul",
        last_name="Morgenroth",
        birth_date=date(t.year - 14, 11, 2),
        entry_date=date(2017, 1, 1),
        **addr,
    )
    addr2 = _address(51)
    sandra = _contact(
        db,
        ctx,
        salutation="Frau",
        first_name="Sandra",
        last_name="Abendstern",
        birth_date=date(1979, 2, 22),
        entry_date=date(2012, 5, 1),
        **addr2,
    )
    mia = _contact(
        db,
        ctx,
        first_name="Mia",
        last_name="Abendstern",
        birth_date=date(t.year - 16, 7, 30),
        entry_date=date(2020, 9, 1),
        **addr2,
    )
    _FAMILIES.append(
        _Family("Familie Morgenroth", [(julia, "parent"), (markus, "partner"), (lina, "child"), (paul, "child")])
    )
    _FAMILIES.append(_Family("Familie Abendstern", [(sandra, "parent"), (mia, "child")]))
    _EXTRA.update(julia=julia, markus=markus, lina=lina, paul=paul, sandra=sandra, mia=mia)
    # Nichtmitglieder
    _EXTRA["donor"] = _contact(
        db,
        ctx,
        is_member=False,
        salutation="Frau",
        first_name="Elfriede",
        last_name="Spendenreich",
        email="elfriede.spendenreich@example.org",
        **_address(52),
    )
    _EXTRA["company"] = _contact(
        db,
        ctx,
        is_member=False,
        kind="organization",
        last_name="Musterbau GmbH (fiktiv)",
        email="buchhaltung@musterbau.example.org",
        **_address(53),
    )
    _EXTRA["foundation"] = _contact(
        db, ctx, is_member=False, kind="organization", last_name="Stiftung Musterstadt (fiktiv)", **_address(54)
    )
    _EXTRA["prospect"] = _contact(
        db,
        ctx,
        is_member=False,
        salutation="Herr",
        first_name="Hans",
        last_name="Förderlich",
        email="hans.foerderlich@example.org",
        **_address(55),
    )
    # Neuzugänge im Vorjahr (01.09.) und zum Beginn des laufenden Jahres
    _EXTRA["new1"] = _contact(
        db,
        ctx,
        salutation="Frau",
        first_name="Greta",
        last_name="Neumann",
        birth_date=date(1995, 8, 8),
        entry_date=date(y, 9, 1),
        email="greta.neumann@example.org",
        **_address(56),
    )
    _EXTRA["new2"] = _contact(
        db,
        ctx,
        salutation="Herr",
        first_name="Felix",
        last_name="Neumann",
        birth_date=date(1993, 1, 19),
        entry_date=date(y, 9, 1),
        **_address(57),
    )
    _EXTRA["new3"] = _contact(
        db,
        ctx,
        salutation="Frau",
        first_name="Lotte",
        last_name="Frisch",
        birth_date=date(2001, 3, 3),
        entry_date=date(t.year, 1, 1),
        email="lotte.frisch@example.org",
        **_address(58),
    )
    _EXTRA["new4"] = _contact(
        db,
        ctx,
        salutation="Herr",
        first_name="Jan",
        last_name="Frisch",
        birth_date=date(2000, 12, 24),
        entry_date=date(t.year, 1, 1),
        **_address(59),
    )

    actor = ctx.actor("member_management")
    for fam in _FAMILIES:
        first_c, first_role = fam.people[0]
        h = households.create_household(
            db,
            households.HouseholdIn(name=fam.household),
            households.MemberIn(contact_id=first_c.id, role=first_role),
            actor,
        )
        for c, role in fam.people[1:]:
            households.add_member(db, h, h.version, households.MemberIn(contact_id=c.id, role=role), actor)
        ctx.add("households")
    for child, parents in ((lina, (julia,)), (paul, (julia, markus)), (mia, (sandra,))):
        for p in parents:
            guardians.add_guardian(
                db,
                child,
                guardians.GuardianIn(
                    guardian_contact_id=p.id, relation="Mutter" if p.salutation == "Frau" else "Vater"
                ),
                actor,
            )
            ctx.add("guardians")
        guardians.set_consent(db, child, guardians.ConsentIn(consent_on=child.entry_date, version=child.version), actor)
    guardians.add_guardian(
        db,
        mia,
        guardians.GuardianIn(
            name="Thomas Abendstern", relation="Vater", street="Probegasse 4", postal_code="01234", city="Musterstadt"
        ),
        actor,
    )
    ctx.add("guardians")

    # Funktionen, Gruppen, Ehrungen
    g = ctx.generic
    for idx, name in (
        (1, "Vorsitz"),
        (2, "Kassenwart"),
        (3, "Schriftführung"),
        (4, "Kassenprüfung"),
        (6, "Kassenprüfung"),
        (8, "Übungsleitung"),
        (10, "Übungsleitung"),
    ):
        member_functions.add_contact_function(
            db,
            g[idx],
            member_functions.ContactFunctionIn(function_id=_MASTER.functions[name], valid_from=date(y - 2, 4, 1)),
            actor,
        )
        ctx.add("contact_functions")
    for i, c in enumerate(g):
        if i in EXIT_EARLIER or i in EXIT_MIDYEAR:
            continue
        key = "swim" if i % 4 == 1 else ("choir" if i % 5 == 2 else None)
        if key:
            member_groups.add_contact_group(
                db, c, member_groups.ContactGroupIn(group_id=_MASTER.groups[key], valid_from=date(y - 1, 1, 1)), actor
            )
            ctx.add("contact_groups")
    for child in (lina, paul, mia):
        member_groups.add_contact_group(
            db, child, member_groups.ContactGroupIn(group_id=_MASTER.groups["swim"], valid_from=child.entry_date), actor
        )
        ctx.add("contact_groups")
    honors.add_honor(
        db,
        g[0],
        honors.HonorIn(
            honor_type_id=_MASTER.honors["Ehrennadel Gold"],
            awarded_on=date(y - 1, 3, 15),
            note="Jahreshauptversammlung (fiktiv)",
        ),
        actor,
    )
    honors.add_honor(
        db,
        g[2],
        honors.HonorIn(honor_type_id=_MASTER.honors["Ehrennadel Silber"], awarded_on=date(y - 1, 3, 15)),
        actor,
    )
    ctx.add("honors", 2)


# --------------------------------------------------------------------------------------------- Zuordnungen


def _mandate(db: Session, ctx: _Ctx, c: Contact, n: int) -> None:
    holder = f"{c.first_name or ''} {c.last_name}".strip()
    acc = member_bank.save_account(
        db,
        c,
        None,
        None,
        member_bank.BankAccountIn(
            iban=iban(str(1000000000 + n)), bic="COBADEFFXXX", account_holder=holder, bank_name="Beispielbank"
        ),
        ctx.actor("member_management"),
    )
    mandates.create_mandate(
        db,
        c,
        mandates.MandateIn(
            bank_account_id=acc.id,
            signed_on=date(ctx.year - 1, 11, 1),
            evidence="Papierformular im Ordner Mitglieder (fiktiv)",
        ),
        ctx.actor("member_management"),
    )
    ctx.add("mandates")


def _assign(
    db: Session,
    ctx: _Ctx,
    c: Contact,
    key: str,
    *,
    debit: bool,
    start: date,
    end: date | None = None,
    extra: str = "0.00",
    payer: Contact | None = None,
) -> None:
    contributions.create_assignment(
        db,
        c,
        contributions.AssignmentIn(
            contribution_type_id=ctx.types[key].id,
            additional_amount=_euro(extra),
            valid_from=start,
            valid_to=end,
            next_invoice_date=start,
            payment_term_id=ctx.terms["debit" if debit else "transfer"],
            payer_contact_id=payer.id if payer else None,
        ),
        ctx.actor("contribution_management"),
    )
    ctx.add("assignments")


def _assignments(db: Session, ctx: _Ctx) -> None:
    y = ctx.year
    start = date(y, 1, 1)
    for i, c in enumerate(ctx.generic):
        if i in EXIT_EARLIER:
            continue
        debit = i % 2 == 0 and i not in UNPAID
        if debit:
            _mandate(db, ctx, c, i)
        key = "support" if i % 11 == 7 else ("reduced" if i % 7 == 0 else "adult")
        end = date(y, 6, 30) if i in EXIT_MIDYEAR else None
        _assign(db, ctx, c, key, debit=debit, start=start, end=end, extra="10.00" if i % 9 == 4 else "0.00")
    e = _EXTRA
    _mandate(db, ctx, e["julia"], 90)
    _assign(db, ctx, e["julia"], "family", debit=True, start=start)
    _assign(db, ctx, e["sandra"], "adult", debit=False, start=start)
    _assign(db, ctx, e["mia"], "reduced", debit=False, start=start, payer=e["sandra"])
    _assign(db, ctx, e["new1"], "adult", debit=False, start=date(y, 9, 1))
    _assign(db, ctx, e["new2"], "adult", debit=False, start=date(y, 9, 1))
    _assign(db, ctx, e["new3"], "reduced", debit=False, start=date(ctx.today.year, 1, 1))
    _mandate(db, ctx, e["new4"], 94)
    _assign(db, ctx, e["new4"], "adult", debit=True, start=date(ctx.today.year, 1, 1))


# ------------------------------------------------------------------------------------------------ Abrechnung


def _run_billing(db: Session, ctx: _Ctx, day: date) -> list[Invoice]:
    """Entwürfe erzeugen, freigeben, festschreiben und als gedruckt versendet kennzeichnen (am simulierten Tag)."""
    actor = ctx.actor("billing")
    with _clock(day):
        billing.generate(db, actor, origin="manual", today=day)
        drafts = list(db.scalars(select(Invoice).where(Invoice.status == "draft").order_by(Invoice.created_at)))
        for inv in drafts:
            billing.approve(db, inv, inv.version, actor)
            billing.finalize(db, inv, inv.version, actor)
            ctx.add("invoices")
        for inv in drafts:
            d = delivery.request(db, inv, "invoice", actor, channel="print")
            # Druckdatum zählt als Versandtag (Beginn der Vorabinformation); angefordert bleibt der echte Zeitpunkt
            d.status, d.printed_at, d.printed_by = "printed", _on(day, 16), actor.user_id
        db.flush()
    return drafts


def _statement(
    db: Session, ctx: _Ctx, day: date, rows: list[tuple[date, Decimal, str, str, str, str]], name: str
) -> list[AccountTransaction]:
    """Kontoauszug als CSV-Datei über den normalen Import übernehmen (Buchungstag, Betrag, Name, IBAN, Zweck, E2E)."""
    assert ctx.bank is not None
    lines = [
        "Buchungstag;Wertstellung;Betrag;Name Zahlungsbeteiligter;IBAN Zahlungsbeteiligter;Verwendungszweck;"
        "Kundenreferenz (End-to-End)"
    ]
    for d, amount, who, acct, purpose, e2e in rows:
        lines.append(f"{d:%d.%m.%Y};{d:%d.%m.%Y};{_de(amount)};{who};{acct};{purpose};{e2e}")
    data = ("\n".join(lines) + "\n").encode("utf-8")
    with _clock(day):
        imp = statement_import.create_import(db, ctx.bank, data, name, ctx.actor("finance"))
        statement_import.apply(db, imp, imp.version, ctx.actor("finance"))
    ctx.add("statement_imports")
    txs = list(
        db.scalars(
            select(AccountTransaction)
            .where(AccountTransaction.import_id == imp.id)
            .order_by(AccountTransaction.booking_date, AccountTransaction.id)
        )
    )
    ctx.add("transactions", len(txs))
    return txs


def _cash(db: Session, ctx: _Ctx, day: date, amount: str, purpose: str, who: str | None = None) -> AccountTransaction:
    assert ctx.cash is not None
    with _clock(day):
        tx = finance.create_cash_entry(
            db,
            ctx.cash.id,
            finance.CashEntryIn(booking_date=day, amount=_euro(amount), purpose=purpose, counterparty_name=who),
            ctx.actor("finance"),
        )
    ctx.add("transactions")
    return tx


def _book(db: Session, ctx: _Ctx, tx: AccountTransaction, text: str, splits: list[accounting.SplitIn]) -> None:
    accounting.save_booking(db, tx.id, accounting.BookingIn(booking_text=text, splits=splits), ctx.actor("accounting"))
    ctx.add("bookings")


def _pdf(title: str, lines: list[str]) -> bytes:
    from weasyprint import HTML  # noqa: PLC0415 – schwere Bibliothek nur bei Bedarf laden

    body = "".join(f"<p>{line}</p>" for line in lines)
    html = (
        f"<html><body style='font-family: sans-serif'><h1>{title}</h1>{body}"
        "<p><strong>ÜBUNG – erfundene Daten</strong></p></body></html>"
    )
    return HTML(string=html).write_pdf()


def _document(
    db: Session,
    ctx: _Ctx,
    tx: AccountTransaction | None,
    title: str,
    meta: dict[str, Any],
    lines: list[str],
    file_name: str,
) -> uuid.UUID | None:
    data = _pdf(title, lines)
    try:
        result = clamav.scan_bytes(data)
    except clamav.ScannerUnavailable:
        return None
    if not result.clean:
        return None
    doc, _ = receipts.create(
        db,
        data,
        file_name,
        receipts.DocumentMeta.model_validate(meta),
        ctx.actor("accounting"),
        transaction_id=tx.id if tx else None,
    )
    ctx.add("documents")
    return doc.id


def _payer_of(db: Session, inv: Invoice) -> Contact:
    c = db.get(Contact, inv.recipient_contact_id)
    assert c is not None
    return c


def _name(c: Contact) -> str:
    return f"{c.first_name or ''} {c.last_name}".strip()


def _first_billing(db: Session, ctx: _Ctx) -> None:
    y = ctx.year
    invoices = _run_billing(db, ctx, date(y, 1, 12))
    debit = [i for i in invoices if (i.text_snapshot or {}).get("payment_method") == "direct_debit"]
    transfer = [i for i in invoices if (i.text_snapshot or {}).get("payment_method") != "direct_debit"]

    # Lastschrift: Stapel anlegen, freigeben, exportieren (am Tag nach der Festschreibung)
    assert ctx.bank is not None
    collection = pain008.next_business_day(max(i.due_date for i in debit if i.due_date) + timedelta(days=1))
    with _clock(date(y, 1, 20)):
        batch = direct_debits.create_batch(
            db,
            direct_debits.BatchIn(
                creditor_account_id=ctx.bank.id,
                collection_date=collection,
                invoice_ids=[i.id for i in debit],
                note="Beiträge (Übung)",
            ),
            ctx.actor("finance"),
        )
        direct_debits.approve(db, batch, batch.version, ctx.actor("finance"))
        direct_debits.export(db, batch, batch.version, ctx.actor("finance"))
    ctx.add("debit_batches")

    # Kontoauszug Februar: Sammelgutschrift, Überweisungen, Ausgaben
    unpaid_ids = {ctx.generic[i].id for i in UNPAID}
    partial_id = ctx.generic[PARTIAL].id
    rows: list[tuple[date, Decimal, str, str, str, str]] = [
        (date(y, 1, 5), _euro("-250.00"), "Stadt Musterstadt Sportstätten", "", "Hallenmiete Januar (fiktiv)", ""),
        (date(y, 1, 20), _euro("-184.60"), "Beispiel Versicherung AG", "", "Vereinshaftpflicht (fiktiv)", ""),
        (date(y, 1, 30), _euro("-8.50"), "Beispielbank", "", "Kontoführung Januar", ""),
        (collection, batch.control_sum or Decimal("0"), CLUB_NAME, "", "SEPA-Sammelgutschrift Beiträge", ""),
    ]
    paying: list[tuple[Invoice, Decimal]] = []
    for n, inv in enumerate(transfer):
        payer = _payer_of(db, inv)
        if inv.contact_id in unpaid_ids:
            continue
        amount = _euro("20.00") if inv.contact_id == partial_id else inv.total
        paying.append((inv, amount))
        rows.append(
            (
                date(y, 1, 15) + timedelta(days=n % 20),
                amount,
                _name(payer),
                iban(str(2000000000 + n)),
                inv.payment_reference or inv.number or "",
                "",
            )
        )
    txs = _statement(db, ctx, date(y, 2, 6), rows, f"Kontoauszug-Uebung-{y}-02.csv")
    by_purpose = {t.purpose: t for t in txs}
    credit = next(t for t in txs if t.purpose == "SEPA-Sammelgutschrift Beiträge")
    with _clock(date(y, 2, 6)):
        direct_debits.book_collective(db, batch, batch.version, credit.id, ctx.actor("finance"))
        for inv, amount in paying:
            tx = by_purpose[inv.payment_reference or inv.number or ""]
            finance.allocate(
                db, finance.AllocationIn(transaction_id=tx.id, invoice_id=inv.id, amount=amount), ctx.actor("finance")
            )
            ctx.add("allocations")
    rent_jan = next(t for t in txs if t.purpose == "Hallenmiete Januar (fiktiv)")
    insurance = next(t for t in txs if t.purpose == "Vereinshaftpflicht (fiktiv)")
    fee_jan = next(t for t in txs if t.purpose == "Kontoführung Januar")
    _book(db, ctx, rent_jan, "Hallenmiete", [_split(db, "A40.01", rent_jan.amount)])
    _book(db, ctx, insurance, "Haftpflichtversicherung", [_split(db, "A30.01", insurance.amount)])
    _book(db, ctx, fee_jan, "Kontoführung", [_split(db, "A20.01", fee_jan.amount)])
    _document(
        db,
        ctx,
        rent_jan,
        "Rechnung Hallenmiete Januar",
        {
            "doc_type": "invoice",
            "number": f"SM-{y}-001",
            "doc_date": date(y, 1, 2).isoformat(),
            "issuer": "Stadt Musterstadt Sportstätten (fiktiv)",
            "amount": "250.00",
        },
        ["Hallennutzung Januar", "Betrag: 250,00 €"],
        "hallenmiete-januar.pdf",
    )
    _document(
        db,
        ctx,
        insurance,
        "Beitragsrechnung Vereinshaftpflicht",
        {
            "doc_type": "invoice",
            "number": f"BV-{y}-4711",
            "doc_date": date(y, 1, 8).isoformat(),
            "issuer": "Beispiel Versicherung AG (fiktiv)",
            "amount": "184.60",
        },
        ["Vereinshaftpflicht", "Betrag: 184,60 €"],
        "versicherung.pdf",
    )

    # Rücklastschrift im Februar (Konto erloschen), Bankgebühr
    items = direct_debits.items_of(db, batch.id)
    returned = items[0]
    rows = [
        (date(y, 2, 12), -returned.amount, CLUB_NAME, "", f"Rücklastschrift {returned.end_to_end_id} AC04", ""),
        (date(y, 2, 12), _euro("-3.00"), "Beispielbank", "", "Entgelt Rücklastschrift", ""),
        (date(y, 2, 5), _euro("-250.00"), "Stadt Musterstadt Sportstätten", "", "Hallenmiete Februar (fiktiv)", ""),
    ]
    txs2 = _statement(db, ctx, date(y, 3, 2), rows, f"Kontoauszug-Uebung-{y}-03.csv")
    ret_tx = next(t for t in txs2 if t.purpose and t.purpose.startswith("Rücklastschrift"))
    with _clock(date(y, 3, 2)):
        batch = direct_debits.get_batch(db, batch.id)
        direct_debits.return_item(
            db,
            batch,
            returned.id,
            direct_debits.ReturnIn(
                version=batch.version,
                reason_code="AC04",
                note="Konto erloschen (fiktiv)",
                return_transaction_id=ret_tx.id,
            ),
            ctx.actor("finance"),
        )
    ctx.add("debit_returns")
    fee = next(t for t in txs2 if t.purpose == "Entgelt Rücklastschrift")
    rent_feb = next(t for t in txs2 if t.purpose == "Hallenmiete Februar (fiktiv)")
    _book(db, ctx, fee, "Rücklastschriftgebühr", [_split(db, "A20.03", fee.amount)])
    _book(db, ctx, rent_feb, "Hallenmiete", [_split(db, "A40.01", rent_feb.amount)])

    # Kasse
    office = _cash(db, ctx, date(y, 3, 10), "-35.40", "Büromaterial (Quittung, fiktiv)", "Schreibwaren Beispiel")
    _book(db, ctx, office, "Büromaterial", [_split(db, "A10.01", office.amount)])
    _document(
        db,
        ctx,
        office,
        "Kassenbon Schreibwaren",
        {
            "doc_type": "invoice",
            "doc_date": date(y, 3, 10).isoformat(),
            "issuer": "Schreibwaren Beispiel",
            "amount": "35.40",
        },
        ["Ordner, Papier", "Summe: 35,40 €"],
        "kassenbon-buero.pdf",
    )
    postage = _cash(db, ctx, date(y, 4, 2), "-12.00", "Briefmarken Einladung Mitgliederversammlung")
    _book(db, ctx, postage, "Porto", [_split(db, "A10.02", postage.amount)])
    cake = _cash(db, ctx, date(y, 6, 20), "186.50", "Kuchenverkauf Sommerfest")
    _book(db, ctx, cake, "Sommerfest", [_split(db, "E40.03", cake.amount, sphere="wirtschaft")])

    # Festschreiben des ersten Halbjahres (Buchhaltung)
    first_half = list(
        db.scalars(select(AccountTransaction.id).where(AccountTransaction.booking_date <= date(y, 6, 30)))
    )
    with _clock(date(y, 7, 15)):
        result = ledger.finalize(db, first_half, ctx.actor("accounting"))
    ctx.add("finalized_bookings", len(result.finalized))


def _midyear(db: Session, ctx: _Ctx) -> None:
    """Förderprojekt, Neuzugänge im September, Spende und laufende Ausgaben bis zum Jahresende."""
    y = ctx.year
    prj = accounting.save_project(
        db,
        None,
        None,
        accounting.ProjectIn(
            code="JF",
            name=f"Jugendfreizeit {y}",
            is_funding=True,
            starts_on=date(y, 5, 1),
            ends_on=date(y, 10, 31),
            description="Förderprojekt der Übung (fiktiv)",
        ),
        ctx.actor("accounting"),
    )
    eligible = [_type(db, "A60.01").id, _type(db, "A60.03").id]
    funding.save_funding(
        db,
        prj,
        prj.version,
        funding.FundingIn(
            funder="Stiftung Musterstadt (fiktiv)",
            file_reference=f"SM-JF-{y}",
            budget=_euro("3000.00"),
            own_share=_euro("500.00"),
            report_date=date(y + 1, 3, 31),
            retain_until=date(y + 10, 12, 31),
            eligible_type_ids=eligible,
        ),
        ctx.actor("accounting"),
    )
    ctx.add("funding_projects")

    new = _run_billing(db, ctx, date(y, 9, 5))
    donor = _EXTRA["donor"]
    rows: list[tuple[date, Decimal, str, str, str, str]] = [
        (date(y, 5, 20), _euro("1500.00"), "Stiftung Musterstadt (fiktiv)", "", f"Zuwendung SM-JF-{y} Rate 1", ""),
        (date(y, 7, 14), _euro("-812.40"), "Jugendherberge Beispielsee (fiktiv)", "", "Unterkunft Jugendfreizeit", ""),
        (date(y, 7, 20), _euro("-146.00"), "Busreisen Muster (fiktiv)", "", "Fahrt Jugendfreizeit", ""),
        (date(y, 10, 2), _euro("250.00"), _name(donor), iban("3000000001"), "Spende Jugendarbeit", ""),
    ]
    for month in range(3, 12):
        rows.append(
            (
                date(y, month, 5),
                _euro("-250.00"),
                "Stadt Musterstadt Sportstätten",
                "",
                f"Hallenmiete {month:02d}/{y} (fiktiv)",
                "",
            )
        )
    if new:
        inv = new[0]
        rows.append(
            (
                date(y, 9, 25),
                inv.total,
                _name(_payer_of(db, inv)),
                iban("2000000099"),
                inv.payment_reference or inv.number or "",
                "",
            )
        )
    txs = _statement(db, ctx, date(y, 11, 30), rows, f"Kontoauszug-Uebung-{y}-11.csv")
    by_purpose = {t.purpose: t for t in txs}
    grant = by_purpose[f"Zuwendung SM-JF-{y} Rate 1"]
    _book(db, ctx, grant, "Zuwendung Stiftung", [_split(db, "E30.02", grant.amount, project_id=prj.id)])
    lodging = by_purpose["Unterkunft Jugendfreizeit"]
    _book(db, ctx, lodging, "Unterkunft", [_split(db, "A60.01", lodging.amount, project_id=prj.id)])
    bus = by_purpose["Fahrt Jugendfreizeit"]
    _book(db, ctx, bus, "Busfahrt", [_split(db, "A60.03", bus.amount, project_id=prj.id)])
    notice = _document(
        db,
        ctx,
        grant,
        "Bewilligungsbescheid Jugendfreizeit",
        {
            "doc_type": "funding_notice",
            "number": f"SM-JF-{y}",
            "doc_date": date(y, 4, 15).isoformat(),
            "issuer": "Stiftung Musterstadt (fiktiv)",
            "amount": "3000.00",
        },
        ["Bewilligt: 3.000,00 €", "Eigenanteil: 500,00 €"],
        "bewilligung-jugendfreizeit.pdf",
    )
    if notice is not None:
        from app.models import Document  # noqa: PLC0415

        doc = db.get(Document, notice)
        assert doc is not None
        funding.add_document(db, prj, doc, ctx.actor("accounting"))
    _document(
        db,
        ctx,
        lodging,
        "Rechnung Unterkunft",
        {
            "doc_type": "invoice",
            "number": f"JH-{y}-118",
            "doc_date": date(y, 7, 10).isoformat(),
            "issuer": "Jugendherberge Beispielsee (fiktiv)",
            "amount": "812.40",
        },
        ["12 Personen, 3 Nächte", "Summe: 812,40 €"],
        "rechnung-unterkunft.pdf",
    )
    for t in txs:
        if t.purpose and t.purpose.startswith("Hallenmiete"):
            _book(db, ctx, t, "Hallenmiete", [_split(db, "A40.01", t.amount)])
    if new:
        inv = new[0]
        with _clock(date(y, 11, 30)):
            tx = by_purpose[inv.payment_reference or inv.number or ""]
            finance.allocate(
                db,
                finance.AllocationIn(transaction_id=tx.id, invoice_id=inv.id, amount=inv.total),
                ctx.actor("finance"),
            )
        ctx.add("allocations")

    # Spende mit Entwurf der Zuwendungsbestätigung
    gift = by_purpose["Spende Jugendarbeit"]
    with _clock(date(y, 11, 30)):
        d = donations.create_donation(
            db,
            donations.DonationIn(
                transaction_id=gift.id, contact_id=donor.id, amount=gift.amount, purpose="Jugendarbeit"
            ),
            ctx.actor("finance"),
        )
        _book(db, ctx, gift, "Spende", [_split(db, "E20.02", gift.amount)])
    ctx.add("donations")
    with _clock(ctx.today):
        donations.create_single(db, donations.SingleIn(source="donation", id=d.id), ctx.actor("finance"))
    ctx.add("donation_receipt_drafts")
    bar = _cash(db, ctx, date(y, 12, 5), "50.00", "Spende bar Weihnachtsfeier", _name(_EXTRA["prospect"]))
    _book(db, ctx, bar, "Spende bar", [_split(db, "E20.01", bar.amount)])

    # Budgets für Vorjahr und laufendes Jahr
    for year in (y, ctx.today.year):
        for direction, code, amount in (
            ("expense", "A40.01", "3000.00"),
            ("expense", "A10.01", "150.00"),
            ("income", "E10.01", "2800.00"),
        ):
            with _clock(ctx.today):
                budgets.create(
                    db,
                    budgets.BudgetIn(
                        fiscal_year=year,
                        direction=direction,
                        type_id=_type(db, code).id,
                        amount=_euro(amount),
                        note="Übung (fiktiv)",
                    ),
                    ctx.actor("accounting"),
                )
            ctx.add("budgets")


def _recent(db: Session, ctx: _Ctx) -> None:
    """Aktueller Kontoauszug (gestern/heute) mit offenen Zuordnungen und eine Stundung; Mahnlage zum heutigen Tag."""
    t = ctx.today
    first_unpaid = ctx.generic[UNPAID[0]]
    inv = db.scalars(
        select(Invoice)
        .where(Invoice.contact_id == first_unpaid.id, Invoice.status == "finalized")
        .order_by(Invoice.issue_date)
    ).first()
    rows: list[tuple[date, Decimal, str, str, str, str]] = [
        (t, _euro("25.00"), "Karla Kursteil (fiktiv)", iban("4000000001"), "Kursgebühr Yoga", ""),
        (t, _euro("-9.80"), "Beispielbank", "", "Kontoführung", ""),
    ]
    if inv is not None:
        rows.append((t, inv.total, _name(first_unpaid), iban("2000000003"), inv.payment_reference or "", ""))
    _statement(db, ctx, t, rows, f"Kontoauszug-Uebung-{t:%Y-%m-%d}.csv")
    second = ctx.generic[UNPAID[1]]
    inv2 = db.scalars(select(Invoice).where(Invoice.contact_id == second.id, Invoice.status == "finalized")).first()
    if inv2 is not None:
        with _clock(t):
            dunning.defer(
                db,
                inv2.id,
                dunning.DeferralIn(until=t + timedelta(days=30), reason="Ratenvereinbarung am Telefon (fiktiv)"),
                ctx.actor("finance"),
            )
        ctx.add("deferrals")
    with _clock(t):
        ov = dunning.overview(db, t)
    ctx.add("dunning_proposals", len(ov.ready))
    ctx.add(
        "open_invoices",
        sum(
            1
            for i in db.scalars(select(Invoice).where(Invoice.status == "finalized"))
            if finance.receivable_sums(db, [i.id])[i.id].open_amount(i.total) > 0
        ),
    )
