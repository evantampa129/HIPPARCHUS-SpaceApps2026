"""Metamorphic tests of the quality-flag decoding (quality.plane_bits / quality.load / quality.check) and of the JSON responses of /position and
/combine. SIMULATED flags and epochs, plus the committed fixture header (no download, no network).

Flag decoding. A FLAGS pixel is an integer whose bits are the planes named in the file's own header. The pipeline treats a pixel as unusable when it
carries ANY plane of BAD_PLANES. Therefore, independently of the implementation:
  * bad(pixel) = OR over the BAD planes p of [flags & bit(p) != 0], i.e. the bad mask of the OR of the planes is the UNION of the per-plane masks;
  * adding or removing bits of non-bad planes (SOURCE, FULLSAMPLE, the warn planes) never changes the bad mask;
  * a plane's bit pattern can be rearranged (renumbering) without changing the mask if the header is renumbered with it;
  * every flagged pixel inside the aperture is counted once per plane in flag_counts, and the epoch is rejected iff the count is non-zero.
Serialisation. Every number the API sends must be finite: JSON has no NaN/Infinity, and the response models declare allow_inf_nan=False for /position.
We feed random valid inputs (and NaN/inf-laden images for /combine) and parse the body with a parser that raises on NaN/Infinity tokens, then
round-trip the body through the pydantic response model.
Existing tests (test_quality.py, test_position.py, test_api_combine*.py) check the fixtures, a few spellings and the contract on hand-picked inputs.
"""

import json
import math
import shutil
import socket
from pathlib import Path

import numpy as np
import pytest
from astropy.io import fits
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hipparchus import api, api_combine, api_position, quality
from metamorphic_helpers import make_epoch, make_wcs

FX = Path(__file__).parent / "fixtures"
RWAUR = (76.956, 30.401)


# Flag plane bits read from the test FITS file.
def _planes(path=FX / "rwaur_d1_2025.fits"):
    with fits.open(path) as h:
        return quality.plane_bits(h["FLAGS"].header)


# json.loads that refuses the NaN and Infinity tokens Python would otherwise accept.
def _strict(text):
    """json.loads that refuses the NaN / Infinity / -Infinity tokens Python would otherwise accept."""
    def refuse(tok):
        raise ValueError(f"non-finite JSON token {tok}")
    return json.loads(text, parse_constant=refuse)


# Fail the test if anything tries to open a network connection.
@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("network access attempted")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


# ---------------------------------------------------------------- flag decoding on the real header, synthetic pixels

# Copy the test FITS file and write the given flag array into it.
def _with_flags(tmp_path, flags, name="f.fits"):
    dst = tmp_path / name
    shutil.copy(FX / "rwaur_d1_2025.fits", dst)
    with fits.open(dst, mode="update") as h:
        h["FLAGS"].data[:] = flags
    return dst


# Random flag patterns over all 31 bits, sparse enough that the aperture is often clean.
def _random_flags(seed, shape=(29, 29)):
    """Random bit patterns over ALL 31 bits (named and unnamed planes), sparse enough that the aperture is often clean."""
    rng = np.random.default_rng(seed)
    flags = np.zeros(shape, np.int64)
    for bit in range(31):
        flags |= (rng.random(shape) < 0.02).astype(np.int64) << bit
    return flags


def test_the_bad_mask_is_the_union_of_the_bad_plane_masks(tmp_path):
    """Seeds 4001-4004. quality.load's `bad` equals the union over the BAD_PLANES named in the header of (flags & bit != 0), computed here plane by
    plane (not as one OR-ed constant); SOURCE, FULLSAMPLE, DICHROIC, PHANMISS and bits the header does not name play no part."""
    planes = _planes()
    for seed in range(4001, 4005):
        flags = _random_flags(seed)
        ep = quality.load(str(_with_flags(tmp_path, flags, f"s{seed}.fits")), "x", *RWAUR)
        union = np.zeros(flags.shape, bool)
        for name, bit in planes.items():
            if name in quality.BAD_PLANES:
                union |= (flags & bit) != 0
        np.testing.assert_array_equal(ep.bad, union)
        assert 0 < union.sum() < union.size


def test_non_bad_planes_and_unnamed_bits_never_change_the_bad_mask(tmp_path):
    """Seed 4010. Set every non-BAD named plane and every UNNAMED bit on all pixels: the bad mask equals that of the same file without them."""
    planes = _planes()
    flags = _random_flags(4010)
    ignored = sum(b for n, b in planes.items() if n not in quality.BAD_PLANES)
    unnamed = sum(1 << k for k in range(31) if (1 << k) not in planes.values())
    clean = flags & ~np.int64(ignored | unnamed)
    a = quality.load(str(_with_flags(tmp_path, clean, "a.fits")), "x", *RWAUR)
    b = quality.load(str(_with_flags(tmp_path, clean | (ignored | unnamed), "b.fits")), "x", *RWAUR)
    np.testing.assert_array_equal(a.bad, b.bad)
    assert not a.bad.all() and a.bad.any()


def test_a_single_plane_gives_exactly_its_own_mask(tmp_path):
    """For each BAD plane, a frame with only that bit set on a seeded random subset is bad exactly there; the other planes alone leave it clean."""
    planes = _planes()
    rng = np.random.default_rng(4011)
    for name, bit in planes.items():
        sel = rng.random((29, 29)) < 0.1
        ep = quality.load(str(_with_flags(tmp_path, np.where(sel, bit, 0).astype(np.int64), f"{name}.fits")), "x", *RWAUR)
        if name in quality.BAD_PLANES:
            np.testing.assert_array_equal(ep.bad, sel)
        else:
            assert not ep.bad.any(), name


# Small epoch used to check how the quality gate treats a pixel flag.
def _epoch_for_check(n=21):
    img = np.ones((n, n))
    ep = make_epoch("E", 60000.0, img, np.ones((n, n)), wl=1.0, bw=0.02, wcs=make_wcs(*RWAUR, n))
    ep.x = ep.y = (n - 1) / 2
    return ep


def test_check_counts_each_bad_plane_in_the_aperture_and_rejects_iff_any_is_set():
    """Seed 4020, 400 random frames: flag_counts[plane] equals the number of aperture pixels with that bit (computed independently with the disc
    definition (x - cx)^2 + (y - cy)^2 <= r^2), the epoch is rejected with 'flagged_pixels' iff some BAD plane count is non-zero, a WARN plane alone
    only warns, and flags outside the aperture do not matter."""
    planes = _planes()
    rng = np.random.default_rng(4020)
    n = 21
    yy, xx = np.mgrid[0:n, 0:n]
    disc = (xx - 10.0) ** 2 + (yy - 10.0) ** 2 <= quality.APERTURE_PX ** 2
    names = list(planes)
    seen_reject = seen_clean = seen_warn = 0
    for _ in range(400):
        flags = np.zeros((n, n), np.int64)
        for name in rng.choice(names, int(rng.integers(0, 4)), replace=False):
            flags[rng.random((n, n)) < 0.05] |= planes[str(name)]
        outside = flags.copy()
        outside[disc] = 0
        ep = _epoch_for_check(n)
        issues = quality.check(ep, flags, planes, sum(planes[k] for k in quality.WARN_PLANES if k in planes))
        expected = {nm: int(np.count_nonzero(disc & ((flags & b) != 0))) for nm, b in planes.items() if nm in quality.BAD_PLANES}
        expected = {k: v for k, v in expected.items() if v}
        assert ep.flag_counts == expected
        codes = {i.code for i in issues}
        assert ("flagged_pixels" in codes) == bool(expected)
        warn_here = any(np.any(disc & ((flags & planes[k]) != 0)) for k in quality.WARN_PLANES if k in planes)
        assert ("calibration_warning" in codes) == warn_here
        seen_reject += bool(expected)
        seen_clean += not expected
        seen_warn += warn_here
        # Flags only outside the aperture: nothing is reported.
        ep2 = _epoch_for_check(n)
        assert "flagged_pixels" not in {i.code for i in quality.check(ep2, outside, planes, 0)} and not ep2.flag_counts
    assert seen_reject > 30 and seen_clean > 30 and seen_warn > 10


def test_renumbering_the_header_and_the_data_together_changes_nothing(tmp_path):
    """The names come from the file, so a pipeline that renumbers its bits gives the same mask: we permute the bit positions of the BAD planes in the
    header cards (MSKM) and in the pixels with the same permutation. Seed 4030."""
    planes = _planes()
    bad_names = [n for n in planes if n in quality.BAD_PLANES]
    rng = np.random.default_rng(4030)
    flags = _random_flags(4030)
    ref = quality.load(str(_with_flags(tmp_path, flags, "ref.fits")), "x", *RWAUR)
    new_bits = list(rng.permutation([planes[n] for n in bad_names]))
    mapping = {planes[n]: int(nb) for n, nb in zip(bad_names, new_bits)}
    moved = np.zeros_like(flags)
    for old, new in mapping.items():
        moved |= np.where((flags & old) != 0, new, 0)
    rest = sum(b for n, b in planes.items() if n not in quality.BAD_PLANES)
    moved |= flags & rest
    dst = _with_flags(tmp_path, moved, "moved.fits")
    with fits.open(dst, mode="update") as h:
        hdr = h["FLAGS"].header
        for key in list(hdr):
            if key.startswith("MSKN") and str(hdr[key]).strip() in bad_names:
                hdr["MSKM" + key[4:]] = mapping[planes[str(hdr[key]).strip()]]
    got = quality.load(str(dst), "x", *RWAUR)
    np.testing.assert_array_equal(got.bad, ref.bad)


@pytest.mark.xfail(strict=True, reason="FINDING R5-1-F1: a flag bit that the FLAGS header does not name, set inside the aperture, is silently ignored: "
                                       "no Issue, no flag_counts entry. A bit whose meaning is unknown cannot be asserted harmless on the target pixels, so "
                                       "we expect at least a warning. Reproducer: flags[10, 10] = 1 << 3 (bit value 8, absent from the header) on an "
                                       "epoch at (10, 10); quality.check returns []. Whether unknown bits should warn is a policy decision for the owner.")
def test_an_unnamed_flag_bit_on_the_target_is_never_silently_dropped():
    planes = _planes()
    assert 8 not in planes.values()
    flags = np.zeros((21, 21), np.int64)
    flags[10, 10] = 1 << 3
    ep = _epoch_for_check()
    issues = quality.check(ep, flags, planes, 0)
    assert issues or ep.flag_counts


def test_plane_bits_reads_exactly_the_cards_it_is_given():
    """Property of the decoder on synthetic headers (seed 4040): {name: bit} contains exactly the names whose MSKN and MSKM cards both exist; a name
    without a bit value is skipped; blank padding in the name is stripped; the bits survive as int."""
    rng = np.random.default_rng(4040)
    for _ in range(50):
        h = fits.Header()
        expected = {}
        for i in range(1, int(rng.integers(1, 25))):
            name = f"PLANE_{i}"
            h[f"MSKN{i:04d}"] = name + " "
            if rng.random() < 0.8:
                bit = 1 << int(rng.integers(0, 31))
                h[f"MSKM{i:04d}"] = bit
                expected[name] = bit
        assert quality.plane_bits(h) == expected


# ---------------------------------------------------------------- /position

# Test client for the API app.
@pytest.fixture(scope="module")
def pos_client():
    return TestClient(api.app)


# Random position query, written in degrees or in sexagesimal form.
def _random_position_query(rng):
    q = {"ra": f"{rng.uniform(0, 360):.6f}" if rng.random() < 0.5 else f"{int(rng.integers(0, 24)):02d}h{int(rng.integers(0, 60)):02d}m{rng.uniform(0, 59.99):05.2f}s",
         "dec": f"{rng.uniform(-90, 90):.6f}" if rng.random() < 0.5 else f"{'-' if rng.random() < 0.5 else '+'}{int(rng.integers(0, 90)):02d}d{int(rng.integers(0, 60)):02d}m{rng.uniform(0, 59.99):05.2f}s"}
    if rng.random() < 0.7:
        q.update(epoch=f"{rng.uniform(1900, 2100):.3f}", pm_ra=f"{rng.uniform(-2e5, 2e5):.3f}", pm_dec=f"{rng.uniform(-2e5, 2e5):.3f}")
    if rng.random() < 0.3:
        q["fov_arcmin"] = f"{round(float(rng.uniform(2.0, 12.0)), 1):.1f}"
    return q


@pytest.mark.parametrize("extra", [{}, {"epoch": "1900", "pm_ra": "200000", "pm_dec": "-200000"}, {"epoch": "2100", "pm_ra": "-200000", "pm_dec": "200000"},
                                   {"epoch": "2000", "pm_ra": "0", "pm_dec": "0"}])
@pytest.mark.parametrize("ra,dec", [("0", "0"), ("359.9999999", "-0"), ("24h", "+90"), ("0", "-90"), ("23h59m59.9996s", "-00d00m00.001s"), ("133.7951", "-7.2451")])
def test_position_responses_for_extreme_valid_inputs_are_strict_json_and_round_trip_through_the_model(pos_client, ra, dec, extra):
    """The corners of the documented domain (RA wrap, poles, -0, the largest proper motion over the longest baseline) give 200 with finite numbers, a
    body a strict JSON parser accepts, and PositionResult.model_validate(body).model_dump() == body."""
    r = pos_client.get("/position", params={"ra": ra, "dec": dec, **extra})
    assert r.status_code == 200, r.text
    body = _strict(r.text)
    assert api_position.PositionResult.model_validate(body).model_dump(mode="json") == body
    assert 0.0 <= body["ra"] < 360.0 and -90.0 <= body["dec"] <= 90.0


def test_position_responses_for_random_valid_inputs_never_leak_nan_or_inf_and_round_trip(pos_client):
    """Seed 4101, 150 random valid queries (decimal and sexagesimal, with and without epoch + proper motion up to the documented 2e5 mas/yr, with a field
    of view): every response is 200, parses strictly, validates, re-serialises to itself, and its sexagesimal text parses back to the numbers."""
    from hipparchus import coords
    rng = np.random.default_rng(4101)
    for _ in range(150):
        q = _random_position_query(rng)
        r = pos_client.get("/position", params=q)
        assert r.status_code == 200, (q, r.text)
        body = _strict(r.text)
        model = api_position.PositionResult.model_validate(body)
        assert model.model_dump(mode="json") == body and json.loads(model.model_dump_json()) == body
        assert abs(((coords.parse_ra(body["ra_sexagesimal"]) - body["ra"] + 180) % 360) - 180) < 15 * 0.5e-3 / 3600 * 1.001 + 1e-9
        assert abs(coords.parse_dec(body["dec_sexagesimal"]) - body["dec"]) < 0.5e-2 / 3600 * 1.001 + 1e-9


def test_the_position_model_refuses_non_finite_numbers():
    """The documented guarantee (allow_inf_nan=False): a NaN or inf anywhere in a response becomes a validation error, never an invalid JSON body."""
    from pydantic import ValidationError
    good = {"ra": 1.0, "dec": 2.0, "epoch": None, "pm_ra_masyr": None, "pm_dec_masyr": None}
    api_position.PositionInput.model_validate(good)
    for bad in (math.nan, math.inf, -math.inf):
        with pytest.raises(ValidationError):
            api_position.PositionInput.model_validate({**good, "ra": bad})


# ---------------------------------------------------------------- /combine

AID = "0123456789abcdef"
N = 21
app = FastAPI()
app.include_router(api_combine.router)
client = TestClient(app)


# Put a finished result with the given epochs into the API's store.
def _install(eps):
    full = {"ra": RWAUR[0], "dec": RWAUR[1], "detector": "SPHEREx-D1", "_epochs": eps,
            "epochs": [{"obs_id": e.obs_id, "provenance": {"obs": {"release": "DR1", "doi": "x"}, "cutout": {"sha256": "x"}}} for e in eps],
            "comparisons": [], "null_tests": [], "refused_pairs": {}}
    with api._LOCK:
        api._RESULTS[AID] = {"full": full, "public": {}}


# Fixture that gives `_install` and removes the stored result afterwards.
@pytest.fixture
def installed():
    yield _install
    with api._LOCK:
        api._RESULTS.pop(AID, None)


# Random epochs, with some poisoned values, for the API checks.
def _random_epochs(seed, n_epochs=3, poison=True):
    rng = np.random.default_rng(seed)
    eps = []
    for i in range(n_epochs):
        img = 100.0 + rng.normal(0, 5, (N, N))
        var = rng.uniform(0.5, 4.0, (N, N))
        bad = rng.random((N, N)) < 0.05
        if poison:
            img[rng.random((N, N)) < 0.03] = np.nan
            img[rng.random((N, N)) < 0.02] = np.inf
            var[rng.random((N, N)) < 0.03] = np.nan
            var[rng.random((N, N)) < 0.02] = 0.0
            var[rng.random((N, N)) < 0.01] = np.inf
        wcs = make_wcs(*RWAUR, N, shift=(float(rng.uniform(-1.5, 1.5)), float(rng.uniform(-1.5, 1.5))), rot_deg=float(rng.uniform(-5, 5))) if i else make_wcs(*RWAUR, N)
        eps.append(make_epoch(f"E{i}", 60000.0 + 90 * i, img, var, bad=bad, wcs=wcs, n=N))
    return eps


@pytest.mark.parametrize("op", ["sum", "mean", "difference", "significance"])
@pytest.mark.parametrize("weights,background", [("auto", "median"), ("ivar", "none"), ("none", "median")])
def test_combine_responses_with_nan_and_inf_pixels_are_strict_json_and_round_trip(installed, op, weights, background):
    """Seed 4201. Images and variances laden with NaN, inf, zeros and flagged pixels (the worst valid inputs a combination can meet): the response body is
    a 200 with no NaN/Infinity token anywhere (non-finite pixels are null), validates against CombineResponse and re-serialises to itself."""
    eps = _random_epochs(4201, n_epochs=2 if op in ("difference", "significance") else 3)
    installed(eps)
    r = client.get(f"/combine/{AID}", params={"epochs": ",".join(e.obs_id for e in eps), "op": op, "weights": weights, "background": background, "include_pixels": "true"})
    assert r.status_code == 200, r.text
    body = _strict(r.text)
    model = api_combine.CombineResponse.model_validate(body)
    assert json.loads(model.model_dump_json()) == body
    assert body["is_measurement"] is False and np.isfinite(np.array([v for row in body["pixels"]["result"] for v in row if v is not None])).all()


def test_the_combine_view_does_not_depend_on_the_order_of_the_non_reference_epochs(installed):
    """Seed 4202. With the reference fixed, every other epoch is resampled onto it independently, so listing them in another order gives the same pixels
    and statistics (sum and mean; the compat pairs and epoch facts are reported in listing order, so we compare as sets)."""
    eps = _random_epochs(4202, n_epochs=4, poison=False)
    installed(eps)
    res = []
    for order in (["E0", "E1", "E2", "E3"], ["E0", "E3", "E1", "E2"], ["E0", "E2", "E3", "E1"]):
        r = client.get(f"/combine/{AID}", params={"epochs": ",".join(order), "op": "sum", "ref": "E0", "include_pixels": "true"})
        assert r.status_code == 200
        res.append(r.json())
    for other in res[1:]:
        assert other["pixels"]["n_used"] == res[0]["pixels"]["n_used"]
        a = np.array([[np.nan if v is None else v for v in row] for row in res[0]["pixels"]["result"]])
        b = np.array([[np.nan if v is None else v for v in row] for row in other["pixels"]["result"]])
        np.testing.assert_allclose(a, b, rtol=1e-5, atol=1e-5, equal_nan=True)                   # the server rounds to 6 significant digits
        assert other["stats"]["n_valid"] == res[0]["stats"]["n_valid"]
        assert {p["a"] + p["b"] if p["a"] < p["b"] else p["b"] + p["a"] for p in other["compat"]["pairs"]} == {
            p["a"] + p["b"] if p["a"] < p["b"] else p["b"] + p["a"] for p in res[0]["compat"]["pairs"]}


def test_the_combine_view_is_the_analytic_weighted_mean_of_the_resampled_layers(installed):
    """Seed 4203. Three epochs with the SAME grid (no resampling) and no poison: the router's sum/ivar pixels equal sum(v/s)/sum(1/s) computed by hand
    from the epochs, and scaling every variance of every epoch by k leaves the pixels unchanged."""
    eps = []
    rng = np.random.default_rng(4203)
    for i in range(3):
        eps.append(make_epoch(f"E{i}", 60000.0 + 90 * i, 100 + rng.normal(0, 5, (N, N)), rng.uniform(0.5, 4.0, (N, N)), n=N))
    installed(eps)
    r = client.get(f"/combine/{AID}", params={"epochs": "E0,E1,E2", "op": "sum", "weights": "ivar", "ref": "E0", "include_pixels": "true"}).json()
    got = np.array([[np.nan if v is None else v for v in row] for row in r["pixels"]["result"]])
    interior = (slice(2, -2), slice(2, -2))
    w = [1.0 / e.variance for e in eps]
    want = sum(wi * e.image for wi, e in zip(w, eps)) / sum(w)
    ok = np.isfinite(got)
    assert ok[interior].mean() > 0.9
    np.testing.assert_allclose(got[interior][ok[interior]], want[interior][ok[interior]], rtol=1e-4)
    for e in eps:
        e.variance = e.variance * 9.0
    installed(eps)
    r2 = client.get(f"/combine/{AID}", params={"epochs": "E0,E1,E2", "op": "sum", "weights": "ivar", "ref": "E0", "include_pixels": "true"}).json()
    np.testing.assert_allclose(np.array([[np.nan if v is None else v for v in row] for row in r2["pixels"]["result"]]), got, rtol=1e-5, atol=1e-5, equal_nan=True)


def test_the_response_helpers_never_return_a_non_finite_number():
    """api_combine._num and _grid are the last step before the model: non-finite values must become None THERE, not rely on the serialiser's choice
    to print NaN as null (a different serialiser setting would otherwise put NaN in the body)."""
    for bad in (math.nan, math.inf, -math.inf):
        assert api_combine._num(bad) is None
    assert api_combine._num(None) is None and api_combine._num(1.23456789012) == 1.234568
    grid = api_combine._grid(np.array([[1.0, np.nan], [np.inf, -np.inf]]))
    assert grid == [[1.0, None], [None, None]]
