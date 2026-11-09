"""Why do field sources reach |z| >= 5 in pairs of stable-star fields? (real data)

injection_completeness.json found 22 of 62 field-source positions at |z| >= 5.
Two explanations are tested on the same 100 pairs (same seed and selection):

H1  wavelength: the pair rule checks the wavelength only at the target. With
    linear variable filters a field source elsewhere in the cutout is seen at a
    different wavelength in each epoch. If H1 holds, flagged field positions
    should have a larger wavelength shift, in units of the channel width, at
    their own position than unflagged ones.
H2  calibration floor: a bright source has a tiny formal error, so a ~1-2%
    flux difference (the per-exposure scatter measured on the standards)
    already gives |z| >= 5. If H2 holds, flagged positions should be the bright
    ones, with small fractional changes.

Wavelengths at each position use the documented WCS-WAVE table read (no SIP).
Descriptive; the stable stars include held-out data; no rule is changed.
"""

from __future__ import annotations

import json
import warnings
from dataclasses import replace

import numpy as np
from astropy.io import fits
from diagnose_stable_false_alarms import CACHE, ROOT, load_epochs
from hipparchus import spectral_cal
from hipparchus.compare import DETECTION_SIGMA, compare
from hipparchus.validation import test_positions
from run_injection_completeness import OBJECTS, SEED
from scipy.stats import mannwhitneyu

OUT = ROOT / "submission" / "benchmark" / "field_source_diagnosis.json"


# Wavelength and bandwidth at pixel (x, y) of the epoch's own cutout file.
def wave_at(ep, x, y, path_by_obs):
    with fits.open(path_by_obs[ep.obs_id]) as h:
        return spectral_cal.wcs_wave_table(h, x, y)


# Measure field-source pairs, then compare flagged and unflagged positions on wavelength shift (H1) and brightness (H2).
def main() -> None:
    warnings.filterwarnings("ignore")
    rng = np.random.default_rng(SEED)
    rows = []
    for oid in OBJECTS:
        r = json.loads((CACHE / "results" / f"{oid}.json").read_text())
        eps = load_epochs(r)
        comps = [c for c in r["comparisons"] if c["a"] in eps and c["b"] in eps]
        # We draw exactly as run_injection_completeness.py does, so the pairs are the same.
        pick = sorted(rng.choice(len(comps), size=min(20, len(comps)), replace=False))
        # Find each epoch's cached cutout file so wavelengths can be read at any position.
        paths = {}
        from urllib.parse import parse_qs, urlparse

        from hipparchus import cutouts
        for e in r["epochs"]:
            p = e["provenance"]
            if "cutout" in p and e["obs_id"] in eps:
                q = parse_qs(urlparse(p["cutout"]["url"]).query)
                ra, dec = map(float, q["center"][0].split(","))
                paths[e["obs_id"]] = cutouts.fetch(p["obs"]["access_url"], ra, dec, size=float(q["size"][0]),
                                                   offline=True, cache_dir=CACHE / "cutouts")["path"]
        for i in pick:
            c = comps[i]
            a, b = eps[c["a"]], eps[c["b"]]
            for x, y in test_positions(a.image.shape, a.x, a.y):
                bx, by = (float(v) for v in b.wcs.world_to_pixel_values(*a.wcs.pixel_to_world_values(x, y)))
                m = compare(replace(a, x=x, y=y), replace(b, x=bx, y=by))
                if not m["verdict"]["comparable"] or not np.isfinite(m.get("significance", np.nan)):
                    continue
                fa, fb = m["flux_a"], m["flux_b"]
                snr_a = fa["flux"] / fa["flux_err"] if fa["flux_err"] > 0 else np.nan
                if not snr_a >= 5:
                    continue
                la, ba = wave_at(a, x, y, paths)
                lb, bb = wave_at(b, bx, by, paths)
                rows.append({"star": oid, "pair": f"{c['a']}->{c['b']}", "x": x, "y": y,
                             "z": m["significance"], "snr_a": snr_a, "frac_change": m["flux_ratio"] - 1,
                             "dlam_over_band": abs(la - lb) / min(ba, bb),
                             "dlam_target_over_band": abs(a.wavelength_um - b.wavelength_um) / min(a.bandwidth_um, b.bandwidth_um)})
        print(oid, len(rows), flush=True)
    # Arrays for the H1 and H2 statistics: flagged mask, wavelength shift, S/N and fractional change.
    flag = np.array([abs(q["z"]) >= DETECTION_SIGMA for q in rows])
    d = np.array([q["dlam_over_band"] for q in rows])
    s = np.array([q["snr_a"] for q in rows])
    fc = np.abs(np.array([q["frac_change"] for q in rows]))

    # Median of flagged and unflagged positions with a two-sided Mann-Whitney p-value.
    def summ(v):
        return {"flagged_median": float(np.median(v[flag])), "unflagged_median": float(np.median(v[~flag])),
                "mann_whitney_p_two_sided": float(mannwhitneyu(v[flag], v[~flag]).pvalue)}

    out = {"schema_version": 1, "label": "MEASURED on real SPHEREx D1 cutouts; descriptive",
           "n_field_positions": len(rows), "n_flagged": int(flag.sum()),
           "H1_wavelength_shift_over_channel_width": summ(d),
           "H1_flagged_beyond_half_channel": int(np.sum(flag & (d > 0.5))),
           "H1_unflagged_beyond_half_channel": int(np.sum(~flag & (d > 0.5))),
           "H2_earlier_snr": summ(s), "H2_abs_fractional_change": summ(fc),
           "positions": rows,
           "caveat": ("Positions repeat the same few field stars across pairs, so the p-values treat dependent "
                      "measurements as independent and are optimistic. Two hypotheses, three statistics.")}
    OUT.write_text(json.dumps(out, indent=1, allow_nan=False) + "\n")
    print(json.dumps({k: v for k, v in out.items() if k != "positions"}, indent=1))



def add_h3() -> None:
    """H3 (added after H1 and H2 were read): the fixed grid aperture sits off the
    field star's centre, so small PSF or pointing differences between epochs move
    a large fraction of the light in or out of the aperture. If so, flagged
    positions should lie farther from the star's centroid. Post hoc, labelled so."""
    from hipparchus.compare import centroid
    res = json.loads(OUT.read_text())
    by_star = {}
    for q in res["positions"]:
        by_star.setdefault(q["star"], []).append(q)
    for oid, qs in by_star.items():
        r = json.loads((CACHE / "results" / f"{oid}.json").read_text())
        eps = load_epochs(r)
        for q in qs:
            a = eps[q["pair"].split("->")[0]]
            cx, cy = centroid(a.image, a.bad, q["x"], q["y"])
            q["centroid_offset_px"] = float(np.hypot(cx - q["x"], cy - q["y"]))
    rows = res["positions"]
    flag = np.array([abs(q["z"]) >= DETECTION_SIGMA for q in rows])
    off = np.array([q["centroid_offset_px"] for q in rows])
    res["H3_post_hoc_centroid_offset_px"] = {"flagged_median": float(np.median(off[flag])),
                                             "unflagged_median": float(np.median(off[~flag])),
                                             "mann_whitney_p_two_sided": float(mannwhitneyu(off[flag], off[~flag]).pvalue)}
    # The rows repeat a few field stars across many pairs, so we also test at the level of
    # unique positions: one median offset per position, flagged if any of its pairs is.
    pos = {}
    for q, f in zip(rows, flag):
        pos.setdefault((q["star"], q["x"], q["y"]), []).append((q["centroid_offset_px"], f))
    p_off = np.array([np.median([o for o, _ in v]) for v in pos.values()])
    p_flag = np.array([any(f for _, f in v) for v in pos.values()])
    res["H3_by_unique_position"] = {
        "n_positions": len(pos), "n_flagged": int(p_flag.sum()),
        "flagged_median": float(np.median(p_off[p_flag])), "unflagged_median": float(np.median(p_off[~p_flag])),
        "mann_whitney_p_two_sided": float(mannwhitneyu(p_off[p_flag], p_off[~p_flag]).pvalue),
        "caveat": ("centroid() searches a box of +-3 px, so offsets near 3 px sit at the box edge and the true "
                   "offset is unknown; brightness is not controlled. The row-level p above counts repeats as "
                   "independent and should not be used.")}
    OUT.write_text(json.dumps(res, indent=1, allow_nan=False) + "\n")
    print(res["H3_post_hoc_centroid_offset_px"], res["H3_by_unique_position"])


# With --h3-only the measurement is skipped and the H3 test is added to the existing output file.
if __name__ == "__main__":
    import sys
    if "--h3-only" not in sys.argv:
        main()
    add_h3()
