"""Proper motion of the three movers with a cited parallax removed (new evidence file; the frozen proper_motion.json is only read).

    python backend/scripts/make_proper_motion_parallax.py [--write]

Reads submission/evidence/proper_motion.json (per-epoch centroids and the old straight-line fit without parallax) and writes
submission/evidence/proper_motion_parallax.json: for each of Barnard's Star, Epsilon Indi B and WISE 0855 the old fit, the new fit with a fixed catalogue
parallax, and the comparison with each catalogue proper motion. Every catalogue value carries its source. Nothing is invented: where a catalogue has no
entry (Gaia DR3 for WISE 0855) the file says so.
"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from hipparchus import motion_parallax as mp  # noqa: E402

SRC = ROOT / "submission" / "evidence" / "proper_motion.json"
OUT = ROOT / "submission" / "evidence" / "proper_motion_parallax.json"
GAIA = "Gaia DR3 (gaiadr3.gaia_source, queried through the Gaia archive TAP service https://gea.esac.esa.int/tap-server/tap on 2026-12-17), ref_epoch 2016.0"
REFS = {
    "barnard": {
        "name": "Barnard's Star",
        "parallax": {"value_mas": 546.975939730948, "err_mas": 0.040116355, "source": "Gaia DR3 4472832130942575872, " + GAIA + "; RUWE 1.085", "reliable": True},
        "catalogues": [{"label": "Gaia DR3", "pmra_cosdec_mas_yr": -801.5509783684709, "pmra_err": 0.031820867, "pmdec_mas_yr": 10362.394206546573, "pmdec_err": 0.036070455,
                        "source": "Gaia DR3 4472832130942575872, " + GAIA + "; RUWE 1.085, G 8.19", "reliable": True}]},
    "eps_ind_b": {
        "name": "Epsilon Indi B",
        "parallax": {"value_mas": 274.8431415216296, "err_mas": 0.09561499,
                     "source": "Gaia DR3 6412595290592307840 (epsilon Indi A, the bright primary at the same distance), " + GAIA + "; RUWE 1.148, G 4.32. "
                               "The Gaia DR3 row of epsilon Indi B itself (6412596012146801152) has RUWE 4.30 and a parallax of 270.658 +/- 0.690 mas, so it is not used",
                     "reliable": True},
        "parallax_sensitivity": {"value_mas": 274.99, "err_mas": 0.43, "source": "Chen et al. 2022, arXiv:2205.08077, Table 4 (orbit fit of the epsilon Indi B system)"},
        "catalogues": [
            {"label": "Gaia DR3 (unreliable: RUWE 4.30, unresolved brown-dwarf binary)", "pmra_cosdec_mas_yr": 3981.97666296105, "pmra_err": 0.6016568,
             "pmdec_mas_yr": -2466.8318147663504, "pmdec_err": 0.6256827, "source": "Gaia DR3 6412596012146801152, " + GAIA + "; RUWE 4.30, G 18.03", "reliable": False},
            {"label": "Chen et al. 2022 (orbit fit of the B system)", "pmra_cosdec_mas_yr": 3987.41, "pmra_err": 0.12, "pmdec_mas_yr": -2505.35, "pmdec_err": 0.10,
             "source": "Chen, Li, Brandt, Dupuy, Cardoso, McCaughrean 2022, arXiv:2205.08077, Table 4", "reliable": True}]},
    "wise0855": {
        "name": "WISE 0855-0714",
        "parallax": {"value_mas": 439.0, "err_mas": 2.4,
                     "source": "Kirkpatrick et al. 2021, ApJS 253, 7, arXiv:2011.11616, Table 5 (Spitzer astrometry)", "reliable": True},
        "gaia_note": "Gaia DR3 has no astrometric solution for this object. A faint source near where it was around 2010 (5756955854113730432, G 21.0, about 2 arcmin east of the position used here) has no parallax or proper motion. It is not the G = 16.3 star 6.8 arcsec from the position used here. Gaia DR3 positions are for epoch 2016.0.",
        "catalogues": [{"label": "Kirkpatrick et al. 2021", "pmra_cosdec_mas_yr": -8123.7, "pmra_err": 1.3, "pmdec_mas_yr": 673.2, "pmdec_err": 1.3,
                        "source": "Kirkpatrick et al. 2021, ApJS 253, 7, arXiv:2011.11616, Table 5", "reliable": True}]},
}


# Refit the proper motion with the catalogue parallax removed, reading the frozen evidence file only.
def build():
    src = json.loads(SRC.read_text())
    out = {"label": "EXPERIMENTAL; proper motion with a fixed catalogue parallax removed (new path; backend/hipparchus/motion_parallax.py)",
           "source_file": "submission/evidence/proper_motion.json (read only: per-epoch centroids and the old fit)",
           "method": "Straight line per axis as in the old fit (jitter to reduced chi2 1, one 4-sigma clip), after subtracting the annual parallax offset of the Earth's "
                     "barycentric position (fixed parallax, not fitted: about 180 days cannot separate it from the motion). Parallax errors are far below the fit errors and are not propagated.",
           "targets": {}}
    for tid, ref in REFS.items():
        t = src["targets"][tid]
        rows = t["epochs"]
        plx = ref["parallax"]["value_mas"] / 1000.0
        old = mp.fit_motion(rows, 0.0)
        new = mp.fit_motion(rows, plx)
        entry = {"name": ref["name"], "old_fit_stored": {k: t["fit"][k] for k in ("mu_E_arcsec_yr", "mu_E_err", "mu_N_arcsec_yr", "mu_N_err", "mu_total_arcsec_yr", "mu_total_err", "baseline_days", "n_selected")},
                 "old_fit_recomputed_without_parallax": old, "parallax": ref["parallax"], "new_fit_with_parallax": new,
                 "comparisons": []}
        if "gaia_note" in ref: entry["gaia_note"] = ref["gaia_note"]
        for c in ref["catalogues"]:
            entry["comparisons"].append({"catalogue": c, "old_fit": mp.compare_catalogue(old, c["pmra_cosdec_mas_yr"], c["pmdec_mas_yr"], c["pmra_err"], c["pmdec_err"]),
                                         "new_fit": mp.compare_catalogue(new, c["pmra_cosdec_mas_yr"], c["pmdec_mas_yr"], c["pmra_err"], c["pmdec_err"])})
        if "parallax_sensitivity" in ref:
            s = mp.fit_motion(rows, ref["parallax_sensitivity"]["value_mas"] / 1000.0)
            entry["parallax_sensitivity"] = {**ref["parallax_sensitivity"], "mu_E_arcsec_yr": s["mu_E_arcsec_yr"], "mu_N_arcsec_yr": s["mu_N_arcsec_yr"], "mu_total_arcsec_yr": s["mu_total_arcsec_yr"]}
        out["targets"][tid] = entry
    return out


if __name__ == "__main__":
    res = build()
    for tid, e in res["targets"].items():
        o, n = e["old_fit_recomputed_without_parallax"], e["new_fit_with_parallax"]
        print(f"{e['name']}: stored {e['old_fit_stored']['mu_total_arcsec_yr']:.3f}  recomputed old {o['mu_total_arcsec_yr']:.3f}  new {n['mu_total_arcsec_yr']:.3f} +/- {n['mu_total_err']:.3f} toward {n['compass']} ({n['bearing_deg']:.0f} deg)")
        print(f"   new E {n['mu_E_arcsec_yr']:.3f}+/-{n['mu_E_err']:.3f} N {n['mu_N_arcsec_yr']:.3f}+/-{n['mu_N_err']:.3f}  chi2 {n['chi2_red_E']:.2f}/{n['chi2_red_N']:.2f} used {n['n_used_E']}/{n['n_used_N']} of {n['n_selected']}")
        for c in e["comparisons"]:
            print(f"   vs {c['catalogue']['label']}: old dE {c['old_fit']['diff_E_sigma']:+.1f}s dN {c['old_fit']['diff_N_sigma']:+.1f}s | new dE {c['new_fit']['diff_E_sigma']:+.1f}s dN {c['new_fit']['diff_N_sigma']:+.1f}s total {c['new_fit']['diff_total_sigma']:+.1f}s agrees {c['new_fit']['agrees_within_3_sigma']}")
        if "parallax_sensitivity" in e: print("   parallax sensitivity", {k: round(v, 3) for k, v in e["parallax_sensitivity"].items() if isinstance(v, float)})
    if "--write" in sys.argv:
        OUT.write_text(json.dumps(res, indent=1, sort_keys=True) + "\n"); print("wrote", OUT)
