"""Rechenregeln für Rechnungen über Erlöse (Phase 0.3.5, S-2): Positionsbetrag, Steuer je Satz, Hinweise."""

from decimal import Decimal as D

import pytest

from app.domain import revenue as dom


def test_totals_group_tax_per_rate_and_round_once_per_group() -> None:
    lines = [
        dom.Line(D("3"), D("10.00"), "S", D("19.00")),
        dom.Line(D("1"), D("12.34"), "S", D("19.00")),
        dom.Line(D("1"), D("9.99"), "S", D("7.00")),
        dom.Line(D("1"), D("50.00"), "E", D("0"), "Steuerfrei nach § 4 Nr. 22 UStG"),
    ]
    t = dom.totals(lines)
    assert [(g.category, g.rate, g.net, g.tax) for g in t.groups] == [
        ("S", D("19.00"), D("42.34"), D("8.04")),  # 42,34 × 19 % = 8,0446 → 8,04 (einmal je Satz gerundet)
        ("S", D("7.00"), D("9.99"), D("0.70")),
        ("E", D("0"), D("50.00"), D("0.00")),
    ]
    assert t.net == D("102.33") and t.tax == D("8.74") and t.gross == D("111.07")
    assert t.groups[2].note == "Steuerfrei nach § 4 Nr. 22 UStG"


def test_line_net_rounds_half_up_to_cent() -> None:
    assert dom.Line(D("1.5"), D("33.33"), "S", D("19")).net == D("50.00")  # 49,995 → 50,00
    assert dom.Line(D("0.333"), D("10.00"), "O", D("0"), "x").net == D("3.33")


def test_exempt_groups_are_separated_by_note() -> None:
    t = dom.totals(
        [
            dom.Line(D("1"), D("10"), "E", D("0"), "A"),
            dom.Line(D("1"), D("10"), "E", D("0"), "B"),
            dom.Line(D("1"), D("10"), "E", D("0"), "A"),
        ]
    )
    assert [(g.note, g.net) for g in t.groups] == [("A", D("20")), ("B", D("10"))]
    assert t.tax == 0


@pytest.mark.parametrize(
    ("category", "rate", "note", "fields"),
    [
        ("S", D("19"), None, set()),
        ("S", D("0"), None, {"tax_rate"}),
        ("S", D("100"), None, {"tax_rate"}),
        ("E", D("0"), "Steuerfrei nach § 4 Nr. 22 UStG", set()),
        ("E", D("0"), "  ", {"tax_note"}),
        ("O", D("7"), "nicht steuerbar", {"tax_rate"}),
        ("X", D("0"), None, {"tax_category"}),
    ],
)
def test_check_tax(category: str, rate: D, note: str | None, fields: set[str]) -> None:
    assert set(dom.check_tax(category, rate, note)) == fields


def test_labels() -> None:
    assert dom.format_rate(D("19.00")) == "19 %"
    assert dom.format_rate(D("5.50")) == "5,5 %"
    assert dom.tax_label("S", D("7.00")) == "7 % USt."
    assert dom.tax_label("E", D("0")) == "steuerfrei (0 %)"
