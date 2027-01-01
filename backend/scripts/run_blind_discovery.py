"""EXPERIMENTAL bounded blind-discovery prototype on one real SPHEREx field (no target is assumed).

Field: the 0.1 degree square around the calibration FIT star WD 0947+857 (acquire_discovery_field.py), 83 real D1
exposures. The star is only the centre of the field; every source in the cutouts is treated the same way.

Steps, all with existing, tested code:
  1. quality.load on every cutout (production checks); epochs with a reject issue are set aside, and counted.
  2. discovery.detect_sources on every usable epoch (blind).
  3. every compatible pair (compare.compatibility): the sources of epoch a and those of epoch b (mapped to a's grid)
     are measured with the production photometry, once per pair (discovery.measure_pair), with the wavelength rule
     checked at each source in BOTH epochs.
  4. negative controls: BLANK_PER_PAIR random positions per pair, at least BLANK_MIN_SEP_PX from every detected source,
     measured the same way. The same-visit pairs (compatibility kind "null_test") are kept as a separate control.
  5. places with at least one |significance| >= 5 become candidate records (discovery.candidate_record), matched to Gaia
     (discovery.crossmatch_gaia, one cone answer for the field) and assessed with falsealarm.assess_candidate against
     the blank-sky null.

What this run can and cannot say:
  * The significance is the production nominal statistic. The blank-sky sample is its empirical null for blank
    positions; whether it represents bright detected sources is not known.
  * The independent unit of the null is the VISIT of epoch a (a gap of more than 0.5 d starts a new visit), not the
    measurement: pairs and positions that share an exposure are dependent.
  * No pass/fail criterion for the controls was fixed before this run, so controls_passed stays None and no
    candidate can reach SUPPORTED_CANDIDATE. Candidates are records for human review, never discoveries.
  * This field is a development field. Results here are not independent validation.

Output: submission/benchmark/discovery_prototype.json (settings, counts, diagnostics) and
submission/benchmark/discovery_candidates.json (the records). Deterministic: the only randomness is the blank-sky
positions, seeded.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import platform
import time
import warnings
from collections import Counter
from pathlib import Path

import numpy as np
from hipparchus import catalogs, quality
from hipparchus import discovery as D
from hipparchus import falsealarm as F
from hipparchus.cache_io import atomic_write
from hipparchus.compare import DETECTION_SIGMA, SAME_VISIT_DAYS, compatibility

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "submission" / "benchmark" / "discovery_field_manifest.json"
OUT = ROOT / "submission" / "benchmark" / "discovery_prototype.json"
OUT_CANDIDATES = ROOT / "submission" / "benchmark" / "discovery_candidates.json"
GAIA_CACHE = ROOT / "data" / "cache" / "discovery_field" / "gaia.json"
SEED = 20261124
BLANK_PER_PAIR = 30
BLANK_MIN_SEP_PX = 6.0
MERGE_ARCSEC = 9.2           # 1.5 pixels: detections closer than this are one place
Q = 0.05
PIXEL_ARCSEC = catalogs.PIXEL_ARCSEC


def visit_ids(epochs) -> dict:
    """Visit number per obs_id: a gap of more than SAME_VISIT_DAYS between consecutive exposures starts a new visit."""
    order = sorted(epochs, key=lambda e: e.mjd)
    out, v = {}, 0
    for i, e in enumerate(order):
        if i and e.mjd - order[i - 1].mjd > SAME_VISIT_DAYS:
            v += 1
        out[e.obs_id] = v
    return out


# Gaia answer for the field, read from the cache or queried once and saved.
def gaia_answer(ra, dec, radius_arcsec):
    GAIA_CACHE.parent.mkdir(parents=True, exist_ok=True)
    if GAIA_CACHE.exists():
        return json.loads(GAIA_CACHE.read_text())
    g = catalogs.gaia_cone(ra, dec, radius_arcsec=radius_arcsec)
    if g["status"] == "ok":
        atomic_write(GAIA_CACHE, (json.dumps(g) + "\n").encode())
    return g


def union_sources(a, b, det_a, det_b):
    """Sources of a, plus those of b mapped onto a's grid, merged within 1.5 px, kept if a photometric ring fits on a."""
    srcs = [dict(s, origin="a") for s in det_a]
    ny, nx = a.image.shape
    for s in det_b:
        sky = b.wcs.pixel_to_world_values(s["x"], s["y"])
        x, y = (float(v) for v in a.wcs.world_to_pixel_values(*sky))
        if D.EDGE_PX <= x <= nx - 1 - D.EDGE_PX and D.EDGE_PX <= y <= ny - 1 - D.EDGE_PX:
            if all(np.hypot(x - t["x"], y - t["y"]) > 1.5 for t in srcs):
                srcs.append({"x": x, "y": y, "peak_snr": s["peak_snr"], "n_pix": s["n_pix"], "origin": "b"})
    return srcs


# Pick random positions on the image away from every catalogued source.
def blank_positions(a, sources, rng, n):
    ny, nx = a.image.shape
    out, tries = [], 0
    while len(out) < n and tries < 50 * n:
        tries += 1
        x, y = rng.uniform(D.EDGE_PX, nx - 1 - D.EDGE_PX), rng.uniform(D.EDGE_PX, ny - 1 - D.EDGE_PX)
        if all(np.hypot(x - s["x"], y - s["y"]) >= BLANK_MIN_SEP_PX for s in sources):
            out.append({"x": float(x), "y": float(y)})
    return out


# Run the blind discovery test and write its results and candidate list.
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--output", type=Path, default=OUT)
    ap.add_argument("--candidates", type=Path, default=OUT_CANDIDATES)
    args = ap.parse_args()
    warnings.filterwarnings("ignore")
    t0 = time.perf_counter()
    man = json.loads(MANIFEST.read_text())
    ra0, dec0, field_id = man["ra"], man["dec"], f"{man['star']}_0.1deg"

    # 1. load every cutout through the production checks
    epochs, wl, load_failures = {}, {}, []
    for r in man["exposures"]:
        if "error" in r:
            load_failures.append({"obs_id": r["obs_id"], "reason": r["error"]})
            continue
        path = str(ROOT / r["path"])
        try:
            ep = quality.load(path, r["obs_id"], ra0, dec0)
        except Exception as e:  # a file that does not load is a recorded result
            load_failures.append({"obs_id": r["obs_id"], "reason": f"{type(e).__name__}: {e}"})
            continue
        epochs[ep.obs_id] = (ep, r)
        wl[ep.obs_id] = D.WavelengthMap(path)
    usable = {k: v for k, v in epochs.items() if v[0].usable}
    reject_reasons = Counter(i.code for e, _ in epochs.values() for i in e.issues if i.severity == "reject")
    visits = visit_ids([e for e, _ in usable.values()])

    # 2. blind detection once per usable epoch
    detections, det_ref = {}, {}
    for k, (e, _) in usable.items():
        detections[k] = D.detect_sources(e.image, e.bad)
        det_ref[k] = D.detect_peaks_reference(e.image, e.bad)
    agree = [D.match_detections(detections[k], det_ref[k], 1.5) for k in usable]

    # 3. compatible pairs and measurements
    ordered = sorted(usable.values(), key=lambda t: t[0].mjd)
    pairs = [(a, b) for (a, _), (b, _) in itertools.combinations(ordered, 2) if compatibility(a, b).comparable]
    rng = np.random.default_rng(SEED)
    det_rows, blank_rows, per_pair = [], [], []
    for a, b in pairs:
        srcs = union_sources(a, b, detections[a.obs_id], detections[b.obs_id])
        kind = compatibility(a, b).kind
        meas = D.measure_pair(a, b, srcs, wl[a.obs_id], wl[b.obs_id])
        blanks = D.measure_pair(a, b, blank_positions(a, srcs, rng, BLANK_PER_PAIR), wl[a.obs_id], wl[b.obs_id])
        for r in meas:
            r.update(group=f"visit{visits[a.obs_id]}", kind=kind, source_kind="detected")
        for r in blanks:
            r.update(group=f"visit{visits[a.obs_id]}", kind=kind, source_kind="blank")
        det_rows += meas
        blank_rows += blanks
        per_pair.append({"a": a.obs_id, "b": b.obs_id, "kind": kind, "n_sources": len(srcs), "n_measured": sum(r["reason"] is None for r in meas),
                         "n_blank_measured": sum(r["reason"] is None for r in blanks)})

    # Significances of the usable rows of one kind.
    def sig(rows, kind):
        return np.array([r["significance"] for r in rows if r["reason"] is None and r["kind"] == kind and np.isfinite(r["significance"])], float)

    # Group labels of the usable rows of one kind.
    def grp(rows, kind):
        return np.array([r["group"] for r in rows if r["reason"] is None and r["kind"] == kind and np.isfinite(r["significance"])])

    # 4. empirical nulls and diagnostics
    blank_z, blank_g = sig(blank_rows, "comparison"), grp(blank_rows, "comparison")
    det_z, det_g = sig(det_rows, "comparison"), grp(det_rows, "comparison")
    null_z, null_g = sig(blank_rows, "null_test"), grp(blank_rows, "null_test")
    release_mix = Counter(r["release"] for _, r in usable.values())
    null_evidence = {
        "statistic": "nominal significance of the production compare() (flux difference over formal error), two-sided",
        "dataset": f"blank positions of {field_id}, compatible pairs of different visits", "detector": "SPHEREx-D1",
        "wavelength_um": [round(min(e.wavelength_um for e, _ in usable.values()), 3), round(max(e.wavelength_um for e, _ in usable.values()), 3)],
        "release": "+".join(sorted(release_mix)), "grouping_unit": "visit of epoch a",
        "n_realizations": len(blank_z), "n_independent_units": len(set(blank_g.tolist())),
        "dependence_assumptions": "pairs sharing an exposure or a visit are dependent; the visit of epoch a is the independent unit, an optimistic choice because epoch b is shared across visits",
        "limitations": ["blank positions only: the noise of bright detected sources is not sampled",
                        "one field, one detector, development data",
                        "exchangeability with detected sources is not verified"]}
    null_check = F.validate_null_evidence(null_evidence, Q)
    diagnostics = {
        "blank_sky_comparison_pairs": {"exceedance_5sigma": F.exceedance(blank_z, blank_g, 5.0), "exceedance_3sigma": F.exceedance(blank_z, blank_g, 3.0),
                                       "empirical_null": F.empirical_null(blank_z, blank_g)},
        "detected_sources_comparison_pairs": {"exceedance_5sigma": F.exceedance(det_z, det_g, 5.0), "empirical_scale": F.empirical_null(det_z, det_g)},
        "same_visit_pairs_blank": {"n_pairs": sum(p["kind"] == "null_test" for p in per_pair), "n_measurements": len(null_z),
                                   "exceedance_5sigma": F.exceedance(null_z, null_g, 5.0) if len(null_z) else None,
                                   "empirical_null": F.empirical_null(null_z, null_g) if len(null_z) else None},
        "null_evidence_check": null_check,
        "multiplicity_detected_vs_blank": {k: v for k, v in F.multiplicity_report(det_z, blank_z, blank_g, Q).items() if k != "p_values"},
        "controls_rejected_as_invalid": [
            {"control": "time shuffling", "why": "a pair has two epochs; shuffling their order only flips the sign of the statistic and keeps the structure, so it cannot test the null"},
            {"control": "pairs of unrelated sky positions", "why": "epochs of different pointings cannot be compared on one grid"}],
        "source_detection": {"epochs": len(usable), "mean_sources_per_epoch": float(np.mean([len(v) for v in detections.values()])) if detections else 0.0,
                             "reference_method_agreement": {"matched": int(sum(m for m, _, _ in agree)), "only_main": int(sum(a for _, a, _ in agree)),
                                                            "only_reference": int(sum(b for _, _, b in agree))}}}

    # 5. candidates
    gaia = gaia_answer(ra0, dec0, 330.0)
    flagged_rows = [r for r in det_rows if r["reason"] is None and r["kind"] == "comparison" and abs(r["significance"]) >= DETECTION_SIGMA]
    measured = [r for r in det_rows if r["reason"] is None and r["kind"] == "comparison" and np.isfinite(r["significance"])]
    candidates = []
    if flagged_rows:
        lab = D.cluster_sky([r["ra"] for r in measured], [r["dec"] for r in measured], MERGE_ARCSEC)
        flagged_places = {int(l) for r, l in zip(measured, lab) if abs(r["significance"]) >= DETECTION_SIGMA}
        for place in sorted(flagged_places):
            rows = [r for r, l in zip(measured, lab) if l == place]
            rec = D.candidate_record(rows, field_id, n_tests=len(measured))
            rec["catalogue"] = D.crossmatch_gaia(rec["ra"], rec["dec"], gaia)
            rec["catalogue_status"] = rec["catalogue"]["status"]
            rec = F.assess_candidate(rec, null_evidence=null_evidence, null_stats=blank_z, null_groups=blank_g, q=Q, controls_passed=None,
                                     catalogue_status=rec["catalogue"]["status"], ambiguous_association=rec["catalogue"].get("association") == "ambiguous",
                                     exchangeability_argument=None)
            rec["negative_controls"] = {"blank_sky": "empirical null used (see discovery_prototype.json)", "pass_fail_criterion": "none fixed in advance, so controls_passed is None"}
            candidates.append(rec)
    candidates.sort(key=lambda c: -c["statistic"]["max_abs"])

    inputs = {r["obs_id"]: r["sha256"] for _, r in epochs.values()}
    out = {
        "schema_version": 1, "processing_version": D.PROCESSING_VERSION,
        "label": "EXPERIMENTAL; development field; real SPHEREx D1 exposures; candidates are records for human review",
        "field": {"id": field_id, "ra": ra0, "dec": dec0, "size_deg": man["size_deg"], "manifest": "submission/benchmark/discovery_field_manifest.json",
                  "manifest_sha256": hashlib.sha256(MANIFEST.read_bytes()).hexdigest(), "inputs_sha256_of_sorted": hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()},
        "settings": {"detection_nsigma": 5.0, "smooth_sigma_px": 1.0, "min_pixels": 3, "edge_px": D.EDGE_PX, "merge_arcsec": MERGE_ARCSEC,
                     "blank_per_pair": BLANK_PER_PAIR, "blank_min_sep_px": BLANK_MIN_SEP_PX, "seed": SEED, "q": Q, "flag_threshold": DETECTION_SIGMA},
        "environment": {"python": platform.python_version(), "numpy": np.__version__},
        "counts": {"exposures_listed": man["n_listed"], "loaded": len(epochs), "load_failures": len(load_failures), "usable": len(usable),
                   "reject_reasons": dict(reject_reasons), "release_mix_usable": dict(release_mix), "independent_visits": len(set(visits.values())),
                   "compatible_pairs": len(pairs), "pairs_by_kind": dict(Counter(p["kind"] for p in per_pair)),
                   "measurements_detected_sources": len(det_rows), "measurements_valid": len(measured),
                   "measurements_refused": dict(Counter(r["reason"] for r in det_rows if r["reason"] is not None)),
                   "blank_measurements_valid": int(len(blank_z) + len(null_z)),
                   "flagged_measurements": len(flagged_rows), "candidate_places": len(candidates),
                   "development_overlap": 0},
        "diagnostics": diagnostics,
        "candidate_categories": dict(Counter(c["reliability"]["category"] for c in candidates)),
        "candidate_gaia_associations": dict(Counter(c["catalogue"]["association"] for c in candidates)),
        "pairs": per_pair,
        "limitations": ["development field: not independent validation", "nominal significance, uncalibrated", "one detector, one field",
                        "no pass/fail criterion for negative controls was fixed in advance", "candidates are not discoveries"],
        "runtime_s": time.perf_counter() - t0}
    atomic_write(args.output, (json.dumps(out, indent=1, allow_nan=False, default=str) + "\n").encode())
    atomic_write(args.candidates, (json.dumps({"schema_version": 1, "processing_version": D.PROCESSING_VERSION, "field": field_id, "candidates": candidates},
                                              indent=1, allow_nan=False, default=str) + "\n").encode())
    for w in wl.values():
        w.close()
    print(json.dumps({"counts": out["counts"], "categories": out["candidate_categories"], "associations": out["candidate_gaia_associations"],
                      "blank_5sigma": diagnostics["blank_sky_comparison_pairs"]["exceedance_5sigma"]["n_exceed"],
                      "null_scale": diagnostics["blank_sky_comparison_pairs"]["empirical_null"]["robust_scale"], "runtime_s": out["runtime_s"]}, indent=1, default=str))


if __name__ == "__main__":
    main()
