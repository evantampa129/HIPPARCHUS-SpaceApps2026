"""Round A8, item 12: display-side typography for text read on the page; machine formats never go through it."""
from hipparchus.typography import typo
from hipparchus import target_checks


def test_rules():
    assert typo("brightened by at least x1.5 at >= 5 sigma") == "brightened by at least ×1.5 at ≥ 5σ"
    assert typo("0.4 to 0.55 um and 5 micron") == "0.4 to 0.55 µm and 5 µm"
    assert typo("a +/- b <= c") == "a ± b ≤ c"
    assert typo("six pairs") == "six pairs"


def test_stored_check_rows_are_typeset():
    row = target_checks._row("x", "t", "passed", 1.0, "x1.5 at >= 5 sigma", "<= 3 sigma", "s")
    assert row["value"] == "×1.5 at ≥ 5σ" and row["why"] == "≤ 3σ"
