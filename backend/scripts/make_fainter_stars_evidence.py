"""Write submission/evidence/fainter_stars.json: what the app itself shows for the two fainter stars that had a valid pair (WASP-18, WASP-12).

    .venv/bin/python scripts/make_fainter_stars_evidence.py

It asks the app's own /analyze (live archive listing; the 309 cutouts of the pre-registered run are in the cache, so nothing is downloaded) and counts the
pairs under the same three error models as the page (photon noise only, central floor, conservative floor). The verdict and chip repeat the page rule
(frontend/src/ResultView.tsx runVerdict, Chip.tsx). No threshold is touched.
"""
import json
import statistics as st
from datetime import UTC, datetime
from pathlib import Path

from fastapi.testclient import TestClient
from hipparchus import api

# Selected stars, chip wording for each kind of verdict and the 5-sigma rule.
ROOT = Path(__file__).resolve().parents[2]
SEL = {r["name"]: r for r in json.loads((ROOT / "submission/experiments/fainter_stars/selection.json").read_text())["results"]}
CHIP = {"changed": "Changed", "likely": "Likely changed", "refused": "We can't tell", "notsig": "No clear change"}
RULE = 5.0


# True when a significance reaches the rule.
def ge(v):
    return v is not None and abs(v) >= RULE


def within_allowance(comps):
    """Some pair reaches the rule on photon noise, every pair carries the central floor, and none passes the rule with it (frontend/src/verdict.ts)."""
    return (bool(comps) and any(c["changed"] for c in comps) and all(c.get("significance_with_floor") is not None for c in comps)
            and not any(ge(c["significance_with_floor"]) for c in comps))


def kind_before_rule_change(comps):
    """The chip until 2026-12-15: any pair at the rule on photon noise made the run Changed or Likely changed."""
    if not comps:
        return "refused"
    if not any(c["changed"] for c in comps):
        return "notsig"
    head = max(comps, key=lambda c: abs(c["significance"] or 0))
    return "likely" if head.get("control_check") == "outside_floor" else "changed"


def kind_of(comps):
    """RULE CHANGE (owner 2026-12-16): Changed / Likely changed need at least one pair that passes the rule with the central floor."""
    if not comps:
        return "refused"
    if not any(c["changed"] for c in comps) or within_allowance(comps):
        return "notsig"
    head = max(comps, key=lambda c: abs(c["significance"] or 0))
    return "likely" if head.get("control_check") == "outside_floor" else "changed"


# Ask the app about one star and summarise its pairs under the three error models.
def star(client, name):
    s = SEL[name]
    d = client.get("/analyze", params={"ra": s["ra"], "dec": s["dec"], "detector": s["detector"]}).json()
    c = d["comparisons"]
    head = max(c, key=lambda p: abs(p["significance"] or 0))
    flagged = [p for p in c if p["changed"]]
    dev = sorted(abs(p["flux_ratio"] - 1) for p in flagged)
    k = kind_of(c)
    return {
        "name": name, "ra": s["ra"], "dec": s["dec"], "detector": s["detector"], "gaia_g": s["gaia_g"],
        "n_epochs": d["n_epochs"], "n_usable": d["n_usable"], "valid_pairs": len(c),
        "flagged_no_floor": sum(ge(p["significance"]) for p in c),
        "flagged_central_floor": sum(ge(p.get("significance_with_floor")) for p in c),
        "flagged_conservative_floor": sum(ge(p.get("significance_with_floor_conservative")) for p in c),
        "floor_central": d["calibration_floor"]["floor"], "floor_conservative": d["calibration_floor"]["upper_95"],
        "app_verdict_kind": k, "app_chip": CHIP[k],
        "chip_before_rule_change_2026_12_16": CHIP[kind_before_rule_change(c)],
        "pairs": [{k2: p.get(k2) for k2 in ("changed", "significance", "significance_with_floor", "significance_with_floor_conservative", "control_check", "flux_ratio")} for p in c],
        "headline_pair": {"a": head["a"], "b": head["b"], "flux_ratio": head["flux_ratio"], "significance": head["significance"],
                          "significance_central_floor": head.get("significance_with_floor"),
                          "significance_conservative_floor": head.get("significance_with_floor_conservative"),
                          "control_check": head.get("control_check")},
        "flagged_control_check": {x: sum(1 for p in flagged if p.get("control_check") == x) for x in sorted({p.get("control_check") for p in flagged})},
        "flagged_abs_flux_change": ({"min": dev[0], "median": st.median(dev), "max": dev[-1]} if dev else None),
    }


# Write the evidence file for both stars and the test fixture used by the verdict test.
def main():
    client = TestClient(api.app)
    w18, w12 = star(client, "WASP-18"), star(client, "WASP-12")
    out = {
        "what": "What the app shows (live search, unchanged method v2.1, 5-sigma rule, display rule of 2026-12-16) for the two fainter stars with valid pairs; the chip before that display rule is kept beside it.",
        "generated": datetime.now(UTC).date().isoformat(), "selection": "submission/experiments/fainter_stars/candidates_and_rule.md",
        "wasp18": w18, "wasp12": w12,
        "transit_check": {
            "question": "Can the known WASP-18b transit explain any flagged pair?",
            "transit_depth_fraction_stated_by_owner": 0.01,
            "secondary_eclipse_depth_percent_3p6_to_8um": [0.30, 0.41],
            "secondary_eclipse_source": "Nymeyer et al. 2011, ApJ 742, 35, doi:10.1088/0004-637X/742/1/35 (arXiv:1005.1017, abstract read 2026-12-16)",
            "smallest_flagged_change_fraction": w18["flagged_abs_flux_change"]["min"],
            "answer": "no: every flagged pair changes by more than the transit depth, so the transit cannot explain any of them",
        },
    }
    # A transit cannot explain the flagged pairs only if each changes by more than the stated depth.
    assert w18["flagged_abs_flux_change"]["min"] > 0.01
    # The test fixture of the display rule: the same minimal pair fields for RW Aur (stored evidence, floor annotated as the server does), WASP-18 and WASP-12.
    from hipparchus import calibration_floor
    rw = json.loads((ROOT / "submission/evidence/rw_aur_spherex-d1.json").read_text())
    for p in rw["comparisons"]:
        calibration_floor.annotate(p, calibration_floor.load())
    keep = ("changed", "significance", "significance_with_floor", "significance_with_floor_conservative", "control_check", "flux_ratio")
    fx = {"what": "Minimal pair fields behind frontend/tests/verdict.test.mjs; written by backend/scripts/make_fainter_stars_evidence.py.",
          "rw_aur": [{k: p.get(k) for k in keep} for p in rw["comparisons"]], "wasp18": w18["pairs"], "wasp12": w12["pairs"]}
    (ROOT / "frontend/tests/fixtures").mkdir(exist_ok=True)
    (ROOT / "frontend/tests/fixtures/verdict_pairs.json").write_text(json.dumps(fx) + "\n")
    (ROOT / "submission/evidence/fainter_stars.json").write_text(json.dumps(out, indent=1) + "\n")
    print({n: (out[n]["app_chip"], out[n]["chip_before_rule_change_2026_12_16"], out[n]["flagged_no_floor"], out[n]["flagged_central_floor"]) for n in ("wasp18", "wasp12")})


if __name__ == "__main__":
    main()
