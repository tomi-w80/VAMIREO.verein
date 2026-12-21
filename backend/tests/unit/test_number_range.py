"""Mitgliedsnummern in der WISO-Schreibweise mit Tausenderpunkt (OE-08)."""

from app.services.members import NumberRange


def test_grouping_is_default_and_matches_wiso_syntax() -> None:
    rng = NumberRange()
    assert [rng.format(n) for n in (5, 999, 1000, 10081, 1234567)] == ["5", "999", "1.000", "10.081", "1.234.567"]


def test_prefix_width_and_plain_digits() -> None:
    assert NumberRange(prefix="M", width=6).format(10081) == "M010.081"
    assert NumberRange(prefix="M", width=4, grouping=False).format(7) == "M0007"


def test_parse_accepts_only_own_syntax() -> None:
    rng = NumberRange()
    assert rng.parse("10.081") == 10081
    assert rng.parse("999") == 999
    for other in ("10081", "10.81", "1.0081", ".081", "10.081 ", "A-10.081", ""):
        assert rng.parse(other) is None, other
    assert NumberRange(grouping=False).parse("10081") == 10081
    assert NumberRange(prefix="M").parse("M1.000") == 1000
    assert rng.highest(["9.950", "10.081", "Alt-3"]) == 10081
    assert rng.highest(["Alt-3"]) is None
