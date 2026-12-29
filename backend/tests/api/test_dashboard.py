"""Übersicht (Dashboard, Phase 0.7.2, V-UI-03): Kennzahlen je Recht mit Sprung in die gefilterte Liste.

Ausschließlich erfundene Personen und Beträge (V-X-04).
"""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.models import Contact
from tests.api.test_finance import FIN, _cash, _entry, _invoice, today, treasurer  # noqa: F401 – Fixtures
from tests.api.test_invoice_finalize import fixed_today, staff  # noqa: F401 – Fixtures
from tests.conftest import login, make_role, make_user

DASH = "/api/internal/v1/dashboard"
DAY = date(2027, 3, 15)


@pytest.fixture
def day(monkeypatch, today):  # noqa: ANN001, ANN201, F811
    for target in (
        "app.services.dashboard.berlin_today",
        "app.services.finance.berlin_today",
        "app.api.internal.finance.berlin_today",
        "app.services.members.berlin_today",
    ):
        monkeypatch.setattr(target, lambda: DAY)
    return DAY


def _person(db, last: str, **values) -> Contact:  # noqa: ANN001, ANN003
    c = Contact(kind="person", is_member=values.pop("is_member", True), last_name=last, **values)
    db.add(c)
    db.flush()
    return c


def _session(db, client_factory, name: str, perms: list[str]):  # noqa: ANN001, ANN202
    make_role(db, f"rolle-{name}", perms)
    make_user(db, name, roles=[f"rolle-{name}"])
    return login(client_factory(), name)


def _tiles(s) -> dict:  # noqa: ANN001
    r = s.client.get(DASH)
    assert r.status_code == 200, r.text
    return {t["key"]: t for t in r.json()["tiles"]}


def _metric(tile: dict, label: str) -> dict:
    return next(m for m in tile["metrics"] if m["label"] == label)


def test_requires_a_business_right(admin) -> None:  # noqa: ANN001
    """Die Administration hat keine fachlichen Rechte und sieht keine Kennzahlen (CLAUDE.md Regel 5)."""
    assert admin.client.get(DASH).status_code == 403


def test_member_tiles_counts_and_links(db, client_factory, day) -> None:  # noqa: ANN001
    _person(db, "Aktiv", entry_date=date(2020, 1, 1))
    _person(db, "Austritt bald", entry_date=date(2020, 1, 1), exit_date=DAY + timedelta(days=5))
    _person(db, "Austritt heute", entry_date=date(2020, 1, 1), exit_date=DAY)
    _person(db, "Ausgetreten", entry_date=date(2020, 1, 1), exit_date=DAY - timedelta(days=1))
    _person(db, "Eintritt bald", entry_date=DAY + timedelta(days=10))
    _person(db, "Eintritt später", entry_date=DAY + timedelta(days=31))
    _person(db, "Kein Mitglied", is_member=False, entry_date=date(2020, 1, 1))
    db.commit()
    s = _session(db, client_factory, "mitglieder.lesen", ["members.read"])
    tiles = _tiles(s)
    assert set(tiles) == {"members", "member_changes"}  # keine Finanz- oder Antragskacheln ohne Recht
    active = _metric(tiles["members"], "aktiv")
    assert active["count"] == 3 and active["link"] == "/mitglieder?status=active"
    ch = tiles["member_changes"]
    entries, exits = _metric(ch, "Eintritte"), _metric(ch, "Austritte")
    assert entries["count"] == 1 and exits["count"] == 2
    assert entries["link"] == "/mitglieder?entry_from=2027-03-16&entry_to=2027-04-14"
    assert exits["link"] == "/mitglieder?exit_from=2027-03-15&exit_to=2027-04-14"
    # Die verlinkte Liste liefert dieselben Personen (Sprung in die gefilterte Liste)
    r = s.client.get("/api/internal/v1/members?exit_from=2027-03-15&exit_to=2027-04-14")
    assert r.status_code == 200, r.text
    assert sorted(i["last_name"] for i in r.json()["items"]) == ["Austritt bald", "Austritt heute"]
    r = s.client.get("/api/internal/v1/members?status=active")
    assert r.json()["total"] == 3


def test_finance_tiles_receivables_accounts_and_rights(db, client_factory, staff, treasurer, day) -> None:  # noqa: ANN001, F811
    inv = _invoice(db, staff, "Offen")  # 40 €, fällig 03.03.2027 – am 15.03.2027 überfällig
    cash = _cash(treasurer, opening="50.00")
    assert _entry(treasurer, cash, "12.50", day="2027-03-01").status_code == 201
    tiles = _tiles(treasurer)
    assert {"receivables", "debits", "accounts"} <= set(tiles)
    assert "bookings" not in tiles  # die Rolle „Finanzen“ hat keine Buchhaltungsrechte
    rec = tiles["receivables"]
    open_m, due = _metric(rec, "offen"), _metric(rec, "davon überfällig")
    assert open_m["count"] == 1 and Decimal(open_m["amount"]) == Decimal("40.00")
    assert due["count"] == 1 and due["attention"] and due["link"] == "/finanzen/offene-posten?state=overdue"
    incoming = _metric(rec, "Zahlungseingänge ohne Rechnung")
    assert incoming["count"] == 1 and Decimal(incoming["amount"]) == Decimal("12.50")
    assert incoming["link"] == "/finanzen/zuordnung"
    acc = _metric(tiles["accounts"], "Barkasse")
    assert Decimal(acc["amount"]) == Decimal("62.50") and acc["day"] == "2027-03-01"
    assert acc["link"] == f"/finanzen/konten/{cash['id']}"
    debits = tiles["debits"]
    assert _metric(debits, "nächster Einzugstermin")["day"] is None
    # Wer offene Posten nur ansehen darf, erhält keinen Verweis auf die Zuordnung (Zielseite nicht erlaubt)
    viewer = _session(db, client_factory, "op.lesen", ["receivables.read"])
    t = _tiles(viewer)
    assert set(t) == {"receivables"}
    assert _metric(t["receivables"], "Zahlungseingänge ohne Rechnung")["link"] is None
    assert inv["id"]


def test_accounting_and_application_tiles(db, client_factory, treasurer, day) -> None:  # noqa: ANN001, F811
    cash = _cash(treasurer, opening="0.00")
    assert _entry(treasurer, cash, "-8.00", purpose="Porto", day="2027-03-02").status_code == 201
    s = _session(db, client_factory, "buchhaltung.lesen", ["accounting.read", "portal.applications"])
    tiles = _tiles(s)
    assert set(tiles) == {"result", "bookings", "applications"}
    b = tiles["bookings"]
    assert _metric(b, "Umsätze ohne Zuordnung")["count"] == 1
    assert _metric(b, "Umsätze ohne Zuordnung")["link"] == "/finanzen/buchungen?status=open"
    assert _metric(b, "fehlende Belege")["count"] == 1
    res = tiles["result"]
    assert Decimal(_metric(res, "Ausgaben")["amount"]) == Decimal("8.00")
    assert Decimal(_metric(res, "Ergebnis")["amount"]) == Decimal("-8.00")
    apps = tiles["applications"]
    assert _metric(apps, "Aufnahmeanträge")["count"] == 0 and not _metric(apps, "Aufnahmeanträge")["attention"]
