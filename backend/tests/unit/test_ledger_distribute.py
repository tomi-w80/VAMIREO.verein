"""Centgenaue anteilige Verteilung für die Vorbelegung (0.5.1, L-1)."""

from decimal import Decimal as D

from app.services.ledger import distribute


def test_distribute_is_cent_exact() -> None:
    assert distribute(D("50.00"), [D("40.00"), D("10.00")]) == [D("40.00"), D("10.00")]
    # Teilzahlung: 25 € auf 40/10 → 20/5
    assert distribute(D("25.00"), [D("40.00"), D("10.00")]) == [D("20.00"), D("5.00")]
    # Drei gleiche Teile: der Rest-Cent geht an den größten Rest, Summe bleibt exakt
    parts = distribute(D("10.00"), [D("1"), D("1"), D("1")])
    assert sum(parts) == D("10.00") and sorted(parts) == [D("3.33"), D("3.33"), D("3.34")]
    # Negative Beträge (Gutschrift) behalten das Vorzeichen
    neg = distribute(D("-10.00"), [D("1"), D("1"), D("1")])
    assert sum(neg) == D("-10.00") and all(p < 0 for p in neg)
    assert sorted(neg) == [D("-3.34"), D("-3.33"), D("-3.33")]
    assert distribute(D("0"), [D("1")]) == [D("0")]
