"""F4: the "Method in one page" is generated from the code; its formula and constants match the code."""
import inspect, json, pathlib, re, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import make_method_page as mmp
from hipparchus import calibration_floor, compare, quality
from removed_docs import existed  # noqa: E402

R = pathlib.Path(__file__).resolve().parents[2]
PAGE = json.loads((R / "frontend/src/methodPage.json").read_text())


def test_page_is_the_rendering_of_the_code():
    assert PAGE == mmp.build(), "run backend/scripts/make_method_page.py --write"
    c = PAGE["constants"]
    assert c["detection_sigma"] == compare.DETECTION_SIGMA == 5.0
    assert c["aperture_px"] == quality.APERTURE_PX and set(c["bad_planes"]) == quality.BAD_PLANES and set(c["warn_planes"]) == quality.WARN_PLANES
    src = inspect.getsource(calibration_floor.significance_with_floor)
    assert "(ratio - 1.0) / total" in src and "math.hypot(sigma_r, floor * ratio)" in src   # S = (R - 1) / sqrt(sigma_R^2 + (fR)^2)
    assert "σ_R² + (f·R)²" in PAGE["formula"]["text"]


def test_split_formula_on_the_pair_matches_the_floor_function():
    # frontend/src/pairs.ts uncertaintySplit: sigma_R = delta_flux_err / flux_a and f R; the same terms the function squares and adds.
    ratio, err, fa, f = 2.56, 0.9, 10.0, 0.023
    s = calibration_floor.significance_with_floor(ratio, err, fa, f)
    sigma_r, fr = err / fa, f * ratio
    assert abs(s - (ratio - 1) / (sigma_r ** 2 + fr ** 2) ** 0.5) < 1e-12
    ts = (R / "frontend/src/pairs.ts").read_text()
    assert "p.delta_flux_err / fa" in ts and "p.calibration_floor * R" in ts


def test_code_links_point_at_real_lines():
    for url in (PAGE["formula"]["code"], PAGE["rule_code"], PAGE["refusal_code"], PAGE["frozen_code"]):
        path, ln = re.search(r"main/(.+)#L(\d+)", url).groups()
        assert 0 < int(ln) <= len((R / path).read_text().splitlines())
    for _, p in PAGE["evidence"]:
        assert existed(p), p


def test_the_display_rule_is_described_in_full_and_not_called_preregistered():
    assert len(PAGE["display"]) == 5 and "not pre-registered" in PAGE["display_note"]
    assert not any("display rule" in t for t in PAGE["frozen"])
    assert "frozen and pre-registered, not because" not in (R / "README.md").read_text()
