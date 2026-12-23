"""Simulationsadapter (0.4.4, V-F-08): keine Bank, nur erfundene Daten; PIN und TAN erscheinen nirgends."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.domain import bank_statements as bs
from app.domain import banking as bk

GIRO = bk.SIM_ACCOUNTS[0].iban
TODAY = date(2027, 3, 15)


def test_simulated_statement_is_valid_camt_with_matching_balances() -> None:
    data = bk.simulated_camt(bk.SIM_ACCOUNTS[0], date(2027, 1, 1), date(2027, 2, 28))
    assert data == bk.simulated_camt(bk.SIM_ACCOUNTS[0], date(2027, 1, 1), date(2027, 2, 28))  # reproduzierbar
    result = bs.parse(data, own_iban=GIRO)
    assert result.format == "camt.053"
    entries = result.entries
    assert entries, "im Zeitraum entstehen erfundene Umsätze"
    assert all(e.purpose and e.purpose.startswith("SIMULATION") for e in entries)
    assert len({e.bank_reference for e in entries}) == len(entries)
    st = result.statements[0]
    assert st.opening_balance is not None and st.closing_balance is not None
    assert st.opening_balance + sum((e.amount for e in entries), Decimal("0")) == st.closing_balance
    # Anschluss: Schlusssaldo Februar = Anfangssaldo März
    march = bs.parse(bk.simulated_camt(bk.SIM_ACCOUNTS[0], date(2027, 3, 1), date(2027, 3, 10)), own_iban=GIRO)
    assert march.statements[0].opening_balance == st.closing_balance


def test_pin_tan_and_approval_flows() -> None:
    sim = bk.SimulationAdapter()
    with pytest.raises(bk.BankError) as err:
        sim.sync("login", bk.SIM_WRONG_PIN, None)
    assert err.value.kind == "pin" and bk.SIM_WRONG_PIN in err.value.message  # Hinweis der Simulation, keine echte PIN
    ch = sim.sync("login", "geheim", "sim-tan")
    assert isinstance(ch, bk.TanChallenge) and not ch.decoupled
    assert "geheim" not in repr(ch.state)
    with pytest.raises(bk.BankError) as err:
        sim.resume(ch.state, "login", "geheim", "999999")
    assert err.value.kind == "tan" and "999999" not in err.value.message
    with pytest.raises(bk.BankError) as err:
        sim.resume(ch.state, "login", "geheim", bk.SIM_TAN_CONNECTION_LOST)
    assert err.value.kind == "connection"
    done = sim.resume(ch.state, "login", "geheim", bk.SIM_TAN)
    assert isinstance(done, bk.SyncResult) and [a.iban for a in done.accounts] == [a.iban for a in bk.SIM_ACCOUNTS]

    app = sim.sync("login", "geheim", "sim-app")
    assert isinstance(app, bk.TanChallenge) and app.decoupled
    assert isinstance(sim.resume(app.state, "login", "geheim", None), bk.SyncResult)


def test_statement_needs_tan_only_for_older_periods() -> None:
    sim = bk.SimulationAdapter()
    recent = sim.fetch_statement("l", "p", None, GIRO, TODAY - timedelta(days=30), TODAY, TODAY)
    assert isinstance(recent, bk.StatementResult) and recent.file_name.startswith("Simulation_")
    old = sim.fetch_statement("l", "p", "sim-tan", GIRO, TODAY - timedelta(days=120), TODAY, TODAY)
    assert isinstance(old, bk.TanChallenge)
    assert isinstance(sim.resume(old.state, "l", "p", bk.SIM_TAN), bk.StatementResult)
    with pytest.raises(bk.BankError):
        sim.fetch_statement("l", "p", None, "DE02500105170137075030", TODAY, TODAY, TODAY)  # fremdes Konto
    with pytest.raises(bk.BankError) as err:
        sim.fetch_statement("l", "p", None, GIRO, date(2024, 12, 1), TODAY, TODAY)
    assert err.value.kind == "period"
