"""Property tests of the field-of-view geometry (hipparchus.fov.parse_fov).

We check invariants that follow from the definition of the grid, not from the implementation:
  * every accepted value is a multiple of 0.1 arcmin inside [2, 12];
  * the cutout size in degrees is the arcminute value divided by 60 (rounded to 6 decimals);
  * the comma and the point spell the same number, and a number and its decimal text agree;
  * parsing is idempotent on its own output;
  * pixel_ratio grows with the square of the side.
"""
import pytest
from hipparchus.fov import DEFAULT, MAX_FOV_ARCMIN, MIN_FOV_ARCMIN, FovError, parse_fov
from hypothesis import given, settings
from hypothesis import strategies as st

steps = st.integers(min_value=int(MIN_FOV_ARCMIN * 10), max_value=int(MAX_FOV_ARCMIN * 10))


@settings(max_examples=200, deadline=None)
@given(steps)
def test_grid_values_are_accepted_and_consistent(k):
    fov = parse_fov(f"{k / 10:.1f}")
    assert fov.arcmin == pytest.approx(k / 10)
    assert fov.size_deg == pytest.approx(fov.arcmin / 60.0, abs=1e-6)
    assert parse_fov(fov.arcmin) == fov                      # idempotent on its own output
    assert parse_fov(f"{k / 10:.1f}".replace(".", ",")) == fov  # comma spells the same number
    assert fov.pixel_ratio == pytest.approx((fov.arcmin / DEFAULT.arcmin) ** 2)


@settings(max_examples=200, deadline=None)
@given(st.floats(min_value=-1e3, max_value=1e3, allow_nan=False, allow_infinity=False))
def test_any_number_is_accepted_only_on_the_grid_inside_the_range(x):
    try:
        fov = parse_fov(x)
    except FovError:
        return
    assert MIN_FOV_ARCMIN <= fov.arcmin <= MAX_FOV_ARCMIN
    assert abs(fov.arcmin * 10 - round(fov.arcmin * 10)) < 1e-6


@settings(max_examples=100, deadline=None)
@given(st.text(max_size=20))
def test_text_never_raises_anything_but_fov_error(s):
    try:
        parse_fov(s)
    except FovError:
        pass
