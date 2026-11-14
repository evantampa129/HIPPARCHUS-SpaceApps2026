"""Write frontend/src/methodPage.json, the "Method in one page" for experts, from the CODE (constants imported, line numbers searched), not from memory.

    python scripts/make_method_page.py --write
"""
import hashlib, inspect, json, re, sys
from pathlib import Path
from hipparchus import calibration_floor as cf, compare, ensemble_v2, quality
from hipparchus.method_info import PRIMARY_METHOD_VERSION
ROOT = Path(__file__).resolve().parents[2]
REPO = "https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/main/"

# Return a link to the first line of a repository file that matches the pattern.
def line(path, pattern):
    for i, l in enumerate((ROOT / path).read_text().splitlines(), 1):
        if re.search(pattern, l):
            return f"{REPO}{path}#L{i}"
    raise SystemExit(f"{pattern} not found in {path}")

# Build the method page, checking that the quoted formula is still the one in the code.
def build():
    reg = {c["id"]: c["display"] for c in json.loads((ROOT / "submission/FINAL_CLAIMS_AND_ASSETS.json").read_text())["claims"]}
    src = inspect.getsource(cf.significance_with_floor)
    assert "sigma_r = delta_flux_err / flux_a" in src and "math.hypot(sigma_r, floor * ratio)" in src and "(ratio - 1.0) / total" in src   # the formula shown below is this code
    sha = hashlib.sha256((ROOT / "backend/hipparchus/ensemble_v2.py").read_bytes()).hexdigest()[:12]
    return {
        "title": "Method in one page",
        "constants": {"detection_sigma": compare.DETECTION_SIGMA, "aperture_px": quality.APERTURE_PX, "max_dlambda_fraction": compare.MAX_DLAMBDA_FRACTION,
                      "same_visit_days": compare.SAME_VISIT_DAYS, "barely_detected_snr": cf.BARELY_DETECTED_SNR,
                      "bad_planes": sorted(quality.BAD_PLANES), "warn_planes": sorted(quality.WARN_PLANES), "frozen_sha256_prefix": sha},
        "formula": {"text": "S = (R − 1) / √(σ_R² + (f·R)²)", "where": "R is the flux ratio between the two photos, σ_R = ΔF_err / F_a is the photon-noise error of R, and f is the calibration floor (a fraction). With f = 0 this is the statistical significance.",
                    "code": line("backend/hipparchus/calibration_floor.py", r"def significance_with_floor")},
        "floors": {"central": reg["floor.central"], "conservative": reg["floor.conservative"], "n_control": reg["floor.n_control"]},
        "levels": [
            ["Statistical only", "f = 0. Photon noise is the only error."],
            [f"Central floor ({reg['floor.central']})", "The best-fit floor from the control stars."],
            [f"Conservative floor ({reg['floor.conservative']})", "The 95% upper limit of the floor. This one decides “significant with floor”."]],
        "rule": f"A pair counts as changed when S is at least {compare.DETECTION_SIGMA:g} (DETECTION_SIGMA).",
        "rule_code": line("backend/hipparchus/compare.py", r"^DETECTION_SIGMA"),
        "display": [
            "Changed: at least one valid pair reaches the threshold with the conservative floor AND the comparison star of that pair is within the central floor.",
            "Likely changed, not confirmed: a pair reaches the threshold with the central floor, but not both of the conditions above. The comparison star is checked against the central floor, not the conservative one.",
            "Not confirmed: a likely case in which no pair reaches the threshold with the conservative floor.",
            "No clear change: no pair reaches the threshold with the central floor.",
            "We can't tell: no pair of photos can be compared."],
        "display_note": "The thresholds and the measurement were frozen before the runs. The rule that turns the pair results into these words is a display rule: it was changed after results had been seen, so it is not pre-registered.",
        "display_code": line("backend/hipparchus/display_verdict.py", r"^def run_verdict"),
        "refusals": [
            f"Different detector, or a wavelength shift above {compare.MAX_DLAMBDA_FRACTION:g} of a spectral channel (compare.compatibility).",
            f"Flagged pixels inside the {quality.APERTURE_PX:g}-pixel aperture (any of {len(quality.BAD_PLANES)} bad flag planes); two warning planes only warn: {', '.join(sorted(quality.WARN_PLANES))}.",
            "Target too close to the cutout edge; missing pixels or a missing noise estimate; a target that moved too far between exposures.",
            f"Exposures less than {compare.SAME_VISIT_DAYS:g} days apart are one visit: kept only as a null test."],
        "refusal_code": line("backend/hipparchus/quality.py", r"^BAD_PLANES"),
        "frozen": [f"Primary method {PRIMARY_METHOD_VERSION} (compare.py, pipeline.py, quality.py and pair_check.py).", f"EXPERIMENTAL method v2.1 (backend/hipparchus/ensemble_v2.py, sha256 prefix {sha}).", f"DETECTION_SIGMA = {compare.DETECTION_SIGMA:g} and every threshold.", "The protected holdout and the evidence files.", "Round 1 of the blind test and the round-2 pre-registration."],
        "frozen_code": line("backend/hipparchus/ensemble_v2.py", r"^\"\"\""),
        "evidence": [["Floor and pair table", "submission/evidence/floor_pair_table.json"], ["Calibration validation", "submission/evidence/method_v2_validation.json"],
                     ["Blind test", "submission/evidence/blind_test.json"], ["Pre-registration, round 2", "docs/BLIND_TEST_ROUND2_PREREGISTRATION.md"], ["Method v2", "docs/METHOD_V2.md"]],
    }

if __name__ == "__main__":
    out = json.dumps(build(), indent=1, ensure_ascii=False) + "\n"
    if "--write" in sys.argv: (ROOT / "frontend/src/methodPage.json").write_text(out)
    else: print(out)
