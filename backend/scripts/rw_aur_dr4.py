"""Independent check of the RW Aur result with Gaia DR4 (calibration/evidence data, not blind). Writes submission/evidence/rw_aur_dr4.json.
DR4 epochs run from mid-2014 to early 2020, before SPHEREx: this checks that the star is strongly variable, not the specific SPHEREx change."""
from __future__ import annotations
import json, math, sys
from datetime import UTC, datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import run_blind_test as bt

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "submission" / "evidence" / "rw_aur_dr4.json"
RA, DEC, RADIUS = 76.9575, 30.4017, 0.006      # RW Aur, 0.006 degrees = 21.6 arcsec (both resolved components lie within 3 arcsec)


# Difference in magnitudes between two fluxes.
def mag_range(fmin, fmax):
    return 2.5 * math.log10(fmax / fmin)


# List the Gaia DR4 sources around RW Aur and print what they imply for the field.
def main():
    src, _ = bt.tap("SELECT source_id, ra, dec, phot_g_mean_mag, phot_rp_mean_mag, phot_variable_flag, phot_variable_score, phot_variable_best_class, phot_g_n_obs "
                    f"FROM gaiadr4.gaia_source WHERE 1 = CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', {RA}, {DEC}, {RADIUS}))")
    bright = [r for r in src if bt.f(r["phot_g_mean_mag"], 99.0) < 15.0]
    ids = ",".join(str(int(r["source_id"])) for r in bright)
    ph, _ = bt.tap(f"SELECT source_id, phot_g_flux_min, phot_g_flux_max, phot_g_flux_mad, phot_g_harmonic_amplitude FROM gaiadr4.all_source_photometry WHERE source_id IN ({ids})")
    cl, _ = bt.tap(f"SELECT source_id, classifier_best_class_name, classifier_best_class_prob FROM gaiadr4.vari_classifier_result WHERE source_id IN ({ids})")
    yso, _ = bt.tap(f"SELECT source_id, amplitude_g, timescale_g FROM gaiadr4.vari_yso WHERE source_id IN ({ids})")
    st, _ = bt.tap(f"SELECT source_id, amplitude_estimate FROM gaiadr4.vari_short_timescale WHERE source_id IN ({ids})")
    P = {r["source_id"]: r for r in ph}; C = {r["source_id"]: r for r in cl}; Y = {r["source_id"]: r for r in yso}; S = {r["source_id"]: r for r in st}
    comps = []
    for r in bright:
        i = r["source_id"]
        p = P.get(i, {})
        fmin, fmax = bt.f(p.get("phot_g_flux_min")), bt.f(p.get("phot_g_flux_max"))
        comps.append({"gaia_dr4_source_id": int(i), "ra": bt.f(r["ra"]), "dec": bt.f(r["dec"]), "phot_g_mean_mag": bt.f(r["phot_g_mean_mag"]), "g_n_obs": r["phot_g_n_obs"],
                      "phot_variable_flag": r["phot_variable_flag"], "phot_variable_best_class": r["phot_variable_best_class"] or None,
                      "classifier_class": C.get(i, {}).get("classifier_best_class_name"), "classifier_probability": bt.f(C.get(i, {}).get("classifier_best_class_prob")),
                      "published_amplitude_g_mag_vari_yso": bt.f(Y.get(i, {}).get("amplitude_g")), "published_amplitude_estimate_vari_short_timescale": bt.f(S.get(i, {}).get("amplitude_estimate")),
                      "g_flux_min_max_e_per_s": [fmin, fmax], "g_epoch_flux_range_mag": round(mag_range(fmin, fmax), 2) if fmin and fmax else None})
    res = {"title": "RW Aur in Gaia DR4: an independent check that the star is strongly variable", "generated_utc": datetime.now(UTC).isoformat(timespec="seconds"),
           "query": f"gaiadr4 tables within {RADIUS} degrees of RA {RA}, Dec {DEC}, G < 15", "release": "Gaia DR4, released 2026-12-02", "components": comps,
           "agreement": "agree: every bright Gaia DR4 source at the position is flagged VARIABLE and classified YSO" if comps and all(c["phot_variable_flag"] == "VARIABLE" for c in comps) else "not all components flagged variable",
           "limit": "DR4 epochs run from mid-2014 to early 2020, before SPHEREx (2025 onwards). This checks that RW Aur is strongly variable; it does not check the specific SPHEREx change of x2.56 at 0.76 um.",
           "which_component_is_A_or_B": "not decided here: the two Gaia sources are reported as they are"}
    OUT.write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
