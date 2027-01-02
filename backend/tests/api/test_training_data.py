"""Übungsdaten für die Übungsinstallation (0.9.4, Entscheidungen AB-2 und AB-3).

Alle Daten des Generators sind erfunden (V-X-04). Der Stichtag ist fest, damit der Lauf reproduzierbar bleibt.
"""

from datetime import date

import pytest
from sqlalchemy import func, select

from app import cli
from app.core.config import get_settings
from app.models import (
    AccountTransaction,
    Contact,
    DirectDebitBatch,
    DirectDebitItem,
    DonationReceipt,
    Invoice,
    LegalGuardian,
    SepaMandate,
    User,
)
from app.services import dunning, finance
from app.services import training_data as td
from tests.conftest import login, make_user

TODAY = date(2027, 1, 14)
PASSWORD = "Uebung-Passwort-2027-fiktiv"


@pytest.fixture
def training(monkeypatch):  # noqa: ANN001, ANN201
    monkeypatch.setenv("VEREIN_TRAINING_MODE", "true")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _count(db, model) -> int:  # noqa: ANN001
    return db.scalar(select(func.count()).select_from(model))


def test_refused_without_training_mode(db) -> None:  # noqa: ANN001
    with pytest.raises(td.TrainingDataRefused, match="Übungsinstallation"):
        td.seed(db, today=TODAY, password=PASSWORD)
    assert _count(db, Contact) == 0


def test_refused_with_existing_data(db, training, client_factory) -> None:  # noqa: ANN001
    make_user(db, "mv.vorab", roles=["member_management"])
    s = login(client_factory(), "mv.vorab")
    r = s.client.post("/api/internal/v1/members", json={"kind": "person", "last_name": "Vorhanden"})
    assert r.status_code == 201, r.text
    with pytest.raises(td.TrainingDataRefused, match="bereits fachliche Daten"):
        td.seed(db, today=TODAY, password=PASSWORD)


def test_cli_refused_without_training_mode(capsys) -> None:  # noqa: ANN001
    assert cli.main(["training-data", "--password-stdin"]) == 1
    assert "Übungsinstallation" in capsys.readouterr().out


def test_seed_creates_a_year_of_training_data(db, training, client_factory) -> None:  # noqa: ANN001
    counts = td.seed(db, today=TODAY, password=PASSWORD)
    db.expire_all()

    # Kontakte: Familien, Minderjährige mit Vertretung, Ausgetretene, Nichtmitglieder
    assert 55 <= counts["contacts"] <= 65 and counts["contacts"] == _count(db, Contact)
    assert counts["members"] < counts["contacts"]
    assert _count(db, LegalGuardian) == counts["guardians"] >= 3
    assert db.scalar(select(func.count()).select_from(Contact).where(Contact.exit_date.is_not(None))) >= 3
    assert counts["households"] == 2

    # Abrechnung des Vorjahres: festgeschrieben, größtenteils bezahlt, einige offen
    invoices = list(db.scalars(select(Invoice).where(Invoice.status == "finalized")))
    assert len(invoices) == counts["invoices"] >= 40
    assert all(i.issue_date and i.issue_date.year == TODAY.year - 1 for i in invoices)
    sums = finance.receivable_sums(db, [i.id for i in invoices])
    open_ = [i for i in invoices if sums[i.id].open_amount(i.total) > 0]
    assert 5 <= len(open_) < len(invoices) // 2
    assert counts["open_invoices"] == len(open_)

    # Lastschrift mit Mandaten, gebucht, eine Rücklastschrift
    assert _count(db, SepaMandate) == counts["mandates"] >= 15
    batch = db.scalars(select(DirectDebitBatch)).one()
    assert batch.status in ("exported", "booked")
    statuses = [i.status for i in db.scalars(select(DirectDebitItem).where(DirectDebitItem.batch_id == batch.id))]
    assert statuses.count("returned") == 1 and statuses.count("paid") == len(statuses) - 1

    # Bank und Kasse, Buchungen, Spende mit Entwurf der Bestätigung
    assert _count(db, AccountTransaction) == counts["transactions"] >= 25
    assert counts["bookings"] >= 15 and counts["finalized_bookings"] >= 5
    receipt = db.scalars(select(DonationReceipt)).one()
    assert receipt.status == "draft"
    assert counts["funding_projects"] == 1 and counts["budgets"] == 6

    # Mahnwesen: Vorschläge zum Stichtag
    assert counts["dunning_proposals"] >= 2
    assert len(dunning.overview(db, TODAY).ready) == counts["dunning_proposals"]

    # Übungsbenutzer ohne Zwei-Faktor; Anmeldung mit dem gewählten Passwort
    users = list(db.scalars(select(User).where(User.username.like("uebung.%"))))
    assert sorted(u.username for u in users) == sorted(td.usernames())
    assert not any(u.mfa_enabled or u.mfa_enforced for u in users)
    s = login(client_factory(), "uebung.finanzen", password=PASSWORD)
    r = s.client.get("/api/internal/v1/finance/receivables")
    assert r.status_code == 200, r.text
    s = login(client_factory(), "uebung.vorstand", password=PASSWORD)
    assert s.client.get("/api/internal/v1/privacy/deletions").status_code == 200

    # Kein zweiter Lauf
    with pytest.raises(td.TrainingDataRefused):
        td.seed(db, today=TODAY, password=PASSWORD)


def test_iban_is_valid() -> None:
    from app.domain import iban as ibandom

    assert td.iban("0532013000") == "DE89370400440532013000"
    assert ibandom.check(td.iban("1000000007")) is None
