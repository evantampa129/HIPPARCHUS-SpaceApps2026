"""EXPERIMENTAL, SYNTHETIC: injection-recovery benchmark and PSF-aware photometry comparison on real development-field epochs.

Hosts: ONLY the cached D1 cutouts of the development field (WD 0947+857, 0.1 deg) listed in
submission/benchmark/discovery_field_manifest.json. No calibration holdout, no network. Every injected row is SYNTHETIC; nothing
in the output is an observational result. Framework and caveats: hipparchus/injection.py; write-up:
the M1 injection-recovery notes.

Design (fixed before the run):
  * host epochs: cutouts of full size (>= 55 px each way), sorted by wavelength, N_HOSTS evenly spaced. We do not use the
    quality verdict of the field centre (it concerns one target pixel, not the blind field); flagged pixels are masked per pixel.
  * injections: the exposure's own ePSF (EPSF extension, psf_photometry.load_epsf) at known sub-pixel positions, with source shot
    noise (k from the file's VARIANCE plane), at expected aperture S/N LEVELS; positions away from real detections (3 sigma) and
    from flagged pixels. Secondary: a Gaussian of the header FWHM (mismatch test), single-pixel spikes, PSF sources next to real
    flagged pixels (nearest flag within 2 px, and between 2 and 4.5 px).
  * path: detect_sources with and without the variance map, then compare.photometry at the true and the detected position, then
    photometry_v2 and the ePSF forced fit where they run.
  * controls: every full-size epoch, no injection. Detections per image on the image and on the NEGATED image (symmetric-noise
    proxy for false positives), and positive detections that do not recur in other epochs (an upper bound on false positives).
  * seed fixed; the run stops starting new hosts after MAX_SECONDS and records which hosts finished.

Revision 2 (after the independent review): rows now carry the null measurements, the error decomposition, the
matched-filter S/N from the variance map, the sub-pixel phase, the noise-free sharpness and the distance to the nearest real
detection; a second spike group carries candidate 1's variance signature; the negated-image control is kept but relabelled and a
pure-noise null with the host variance map is added; completeness is reported against matched-filter S/N as well as against the
label; the sharpness cut of the first release is withdrawn. The first release is kept as injection_recovery_v1.json.

Output: submission/benchmark/injection_recovery.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import time
import warnings
from pathlib import Path

import numpy as np
from astropy.io import fits
from hipparchus import discovery as D
from hipparchus import injection as I
from hipparchus import psf_photometry as P
from hipparchus import quality
from hipparchus import validation as V
from hipparchus.cache_io import atomic_write

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "submission" / "benchmark" / "discovery_field_manifest.json"
OUT = ROOT / "submission" / "benchmark" / "injection_recovery.json"
SEED = 20261125
N_HOSTS = 20
MAX_SECONDS = 1500
MIN_SIZE = 55
RECUR_ARCSEC = 9.2          # same merge radius as run_blind_discovery (1.5 px)
RECUR_MIN_OTHER = 2         # a detection is "recurrent" if >= this many OTHER exposures detect something within RECUR_ARCSEC
FLAG_GROUPS = {"flag_in_aperture": (0.0, 2.0), "flag_2_to_4.5px": (2.0, 4.5)}
# (group, kind, profile, flag distance range, replicates per host, spike variance signature). The first five groups and their
# random streams are unchanged from the first release; the new group is appended, so those rows reproduce exactly.
KINDS = [("psf_epsf", "psf", "epsf", None, 2, False), ("psf_gaussian", "psf", "gaussian", None, 1, False),
         ("spike", "spike", "epsf", None, 1, False),
         ("flag_in_aperture", "psf_flag", "epsf", FLAG_GROUPS["flag_in_aperture"], 1, False),
         ("flag_2_to_4.5px", "psf_flag", "epsf", FLAG_GROUPS["flag_2_to_4.5px"], 1, False),
         ("spike_var_signature", "spike", "epsf", None, 1, True)]
CANDIDATE1 = {"id": "hc-6f2e8ca680bf", "obs_id": "2026W38_1A_0673_1", "pixel_xy_near": (41, 44)}
N_NOISE_SIM = 3


# SHA-256 of a file, as hex.
def sha256(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# Pick the host exposures that the injections go into.
def load_hosts(man):
    hosts = []
    for r in man["exposures"]:
        if "error" in r:
            continue
        path = ROOT / r["path"]
        if not path.exists():
            continue
        ep = quality.load(str(path), r["obs_id"], man["ra"], man["dec"])
        if min(ep.image.shape) < MIN_SIZE:
            continue
        hosts.append({"ep": ep, "path": path, "manifest": r})
    return sorted(hosts, key=lambda h: h["ep"].wavelength_um)


def control_block(hosts) -> dict:
    """Detections per un-injected image: positive, negated, and positive-but-non-recurrent."""
    n = len(hosts)
    pos = {"var": [], "novar": []}
    neg = {"var": [], "novar": []}
    for h in hosts:
        e = h["ep"]
        # We detect on the image and on its negative; for symmetric noise the negative has the same false positives and no stars.
        for key, img in (("pos", e.image), ("neg", -e.image)):
            d = I.detect_pair(img, e.bad, e.variance)
            for v in ("var", "novar"):
                (pos if key == "pos" else neg)[v].append(d[v])
    out = {"n_images": n, "wavelength_um_range": [hosts[0]["ep"].wavelength_um, hosts[-1]["ep"].wavelength_um]}
    for v in ("var", "novar"):
        # Recurrence: merge all positive detections of all epochs on the sky, count distinct exposures per place.
        ra, dec, who = [], [], []
        for i, (h, dets) in enumerate(zip(hosts, pos[v])):
            for s in dets:
                r, d = h["ep"].wcs.pixel_to_world_values(s["x"], s["y"])
                ra.append(float(r)); dec.append(float(d)); who.append(i)
        lab = D.cluster_sky(ra, dec, RECUR_ARCSEC) if ra else np.array([], int)
        who = np.array(who)
        recurrent = []
        for j in range(len(ra)):
            others = set(who[(lab == lab[j])].tolist()) - {int(who[j])}
            recurrent.append(len(others) >= RECUR_MIN_OTHER)
        recurrent = np.array(recurrent, bool)
        sharp = np.array([s["sharpness"] for dets in pos[v] for s in dets])
        npx = np.array([s["n_pix"] for dets in pos[v] for s in dets])
        per_img_pos = np.array([len(x) for x in pos[v]])
        per_img_neg = np.array([len(x) for x in neg[v]])
        per_img_nonrec = np.array([int(((who == i) & ~recurrent).sum()) for i in range(n)])
        # We name every non-recurrent detection, so nobody has to guess what the "2 detections" are.
        flat_dets = [(hosts[i]["ep"].obs_id, s_) for i, dets in enumerate(pos[v]) for s_ in dets]
        nonrec_list = [{"host": h_, "x": s_["x"], "y": s_["y"], "peak_snr": s_["peak_snr"], "sharpness": s_["sharpness"], "n_pix": s_["n_pix"]}
                       for (h_, s_), rec_ in zip(flat_dets, recurrent) if not rec_]
        q = lambda a: {k: float(np.percentile(a, p)) for k, p in (("q0", 0), ("q25", 25), ("q50", 50), ("q75", 75), ("q100", 100))} if len(a) else None
        out[f"detector_{v}"] = {
            "positive_detections_per_image": {"mean": float(per_img_pos.mean()), "median": float(np.median(per_img_pos)), "total": int(per_img_pos.sum())},
            "negated_image_detections_per_image": {"mean": float(per_img_neg.mean()), "images_with_any": int((per_img_neg > 0).sum()),
                                                   "total": int(per_img_neg.sum()),
                                                   "label": "NOT A VALID NULL (revision 2): the detector sigma is the MAD of the smoothed image, 1.5 to 2.7 times (median 1.7) the pure-noise value, and the smoothed image is strongly asymmetric, so the negated image gives 0 detections even at 2.5 sigma; uninformative about false positives"},
            "positive_nonrecurrent_per_image": {"mean": float(per_img_nonrec.mean()), "images_with_any": int((per_img_nonrec > 0).sum()),
                                                "total": int(per_img_nonrec.sum()),
                                                "label": "UPPER BOUND on false positives: faint real sources seen once, and sources that fall outside other pointings, are counted here"},
            "nonrecurrent_detections": nonrec_list,
            "sharpness_recurrent_detections": q(sharp[recurrent]), "sharpness_nonrecurrent_detections": q(sharp[~recurrent]),
            "n_pix_recurrent_detections": q(npx[recurrent]), "n_pix_nonrecurrent_detections": q(npx[~recurrent]),
            "sharpness_negated_image_detections": q(np.array([s["sharpness"] for x in neg[v] for s in x])),
            "recurrence_rule": f"another >= {RECUR_MIN_OTHER} exposures with a detection within {RECUR_ARCSEC} arcsec"}
    return out


def control_extras(hosts, rng) -> dict:
    """Why the negated-image control is uninformative, and a pure-noise null with each host's variance map."""
    infl, pos3, neg3, nulls = [], [], [], {"5.0": [0, 0], "4.0": [0, 0], "3.0": [0, 0], "2.5": [0, 0]}
    nsim = 0
    scale = []
    for h in hosts:
        e = h["ep"]
        nn = I.noise_null(e.variance, e.bad, rng, N_NOISE_SIM)
        nsim += nn["n_sim"]
        for k_, v_ in nn["detections"].items():
            nulls[k_][0] += v_["var"]
            nulls[k_][1] += v_["novar"]
        data_sigma = I.smoothed_sigma(e.image, e.bad, e.variance)
        infl.append(data_sigma / nn["smoothed_sigma_mean"])
        good = np.isfinite(e.image) & ~e.bad & np.isfinite(e.variance) & (e.variance > 0)
        from scipy import ndimage
        resid = D.background_residual(e.image, e.bad, 21)
        sm = ndimage.gaussian_filter(np.where(good, resid / np.sqrt(np.where(good, e.variance, 1.0)), 0.0), 1.0)
        pos3.append(float((sm[good] > 3 * data_sigma).mean()))
        neg3.append(float((sm[good] < -3 * data_sigma).mean()))
        scale.append(P.blank_sky_scale(e.image, e.variance, e.bad, e.x, e.y))
    infl = np.array(infl)
    return {
        "pure_noise_null_with_host_variance_map": {
            "n_images_per_threshold": nsim, "label": "SYNTHETIC: Gaussian noise with each host's variance map, no sources",
            "detections_per_image": {k_: {"var": v_[0] / nsim, "novar": v_[1] / nsim, "total_var": v_[0], "total_novar": v_[1]} for k_, v_ in nulls.items()},
            "note": "the variance-map detector gives 0 at 5 sigma on white noise (its sigma is relative to its own MAD scale), but the variance-LESS detector gives 0.107 per image at 5 and 0.27 at 4 because the host variance is not uniform; the rows at 3 and 2.5 show what the detectors would do on white noise. This is NOT the false-positive rate on real sky (correlated noise, hot pixels, faint stars)."},
        "detector_scale_inflation_data_over_pure_noise": {"min": float(infl.min()), "median": float(np.median(infl)), "max": float(infl.max()),
                                                           "meaning": "5 detector sigma is this many times 5 pure-noise sigma on these images"},
        "smoothed_image_asymmetry": {"fraction_above_plus3_sigma_median": float(np.median(pos3)), "fraction_below_minus3_sigma_median": float(np.median(neg3))},
        "variance_map_scale_blank_sky_robust": {"min": float(np.nanmin(scale)), "median": float(np.nanmedian(scale)), "max": float(np.nanmax(scale)),
                                                "meaning": "robust scatter of the variance-normalised pixel residual (psf_photometry.blank_sky_scale); above 1 means the variance map is too small",
                                                "per_host": [float(v) for v in scale]},
        "independence": "the 81 images are the same sky field seen at different wavelengths and pointings, not 81 independent trials",
        "limitation": "no sensitivity to positive-only artifacts; no time-shuffled null is possible (a pair needs a common pointing)"}


def candidate1_check(hosts) -> dict:
    """Reproduce candidate 1 (hc-6f2e8ca680bf) in its own cutout: its pixel, its variance signature, what each detector does."""
    h = next((h for h in hosts if h["ep"].obs_id == CANDIDATE1["obs_id"]), None)
    if h is None:
        return {"available": False}
    e = h["ep"]
    cands = [(41, 44), (44, 41)]
    px, py = max(cands, key=lambda c: e.image[c[1], c[0]])
    med_var = float(np.median(e.variance[py - 2:py + 3, px - 2:px + 3]))
    out = {"available": True, "id": CANDIDATE1["id"], "obs_id": CANDIDATE1["obs_id"], "pixel_xy": [px, py], "image_value": float(e.image[py, px]),
           "variance_pixel": float(e.variance[py, px]), "variance_5x5_median": med_var,
           "variance_factor": float(e.variance[py, px] / med_var), "detections": {}}
    for name, v in (("var", e.variance), ("novar", None)):
        for ns in (5.0, 3.0):
            m = I.match_nearest(D.detect_sources(e.image, e.bad, nsigma=ns, variance=v), px, py)
            out["detections"][f"{name}_nsigma{ns}"] = None if m is None else {k: float(m[k]) for k in ("x", "y", "peak_snr", "sharpness", "n_pix")}
    return out


def clean(o):
    """Round floats, turn NaN and inf into null, so the JSON is strict."""
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (float, np.floating)):
        return None if not np.isfinite(o) else round(float(o), 5)
    if isinstance(o, (np.integer, np.bool_)):
        return o.item()
    return o


# Rows that belong to one group.
def rows_of(frows, group):
    return [r for r in frows if r["group"] == group]


def rows_for_rule(rows, group):
    """The old hypothesis_rule works on the in-memory rows (det_var, level); same fields as the flat rows."""
    return [r for r in rows if r["group"] == group]


REVISION_LOG = [
    {"item": "C1 S/N label", "first_release": "completeness 0.16/0.21/0.20/0.26 at labels 3-6 read as completeness at that S/N; 'achieved S/N matches the label to better than 0.5%' (maximum deviation 0.58%)",
     "corrected_reading": "the label is not a fixed S/N: the error contains a non-robust annulus variance; per-label completeness at labels 3-6 is the fraction of sites with a bright star in the annulus. Use revision_2.completeness_vs_matched_filter_snr. The 0.5% agreement is circular (same error in numerator and denominator). All per-label numbers are kept unchanged in per_level."},
    {"item": "C2 candidate 1", "first_release": "spike group called 'candidate 1 type', variance map untouched",
     "corrected_reading": "the variance-untouched spike is a different artifact class; candidate 1 has a variance about 200x the local median at the pixel, and the variance-map detector does not detect it. New group spike_var_signature carries that signature; candidate1_reproduction records the check."},
    {"item": "C3 sharpness cut", "first_release": "HYPOTHESIS cut 0.593, spikes AUC 1.0",
     "corrected_reading": "withdrawn; see sharpness_by_phase_psf_epsf and the separation tables for both detector variants."},
    {"item": "H1 error ratio", "first_release": "aperture 0.91 pooled ('conservative by 10%')",
     "corrected_reading": "a mixture of strata of mf/label; see error_ratio_stratified_level_ge_8. The benchmark stops at label 30 and cannot test the bright-star error floor."},
    {"item": "H2 negated-image control", "first_release": "0 detections in 81 negated images, upper limit 0.037 per image",
     "corrected_reading": "uninformative; replaced by pure-noise null with the host variance map (controls_uninjected.pure_noise_null_with_host_variance_map)."},
    {"item": "H3 placement", "first_release": "completeness reported without the sampled area",
     "corrected_reading": "injections sample only the fraction of the usable area given in hosts.per_host.*.placement.fraction_both; completeness is an upper bound for an area-averaged population."},
    {"item": "H4 photometry_v2", "first_release": "+1% to +4% flux bias", "corrected_reading": "an additive offset of about 0.17 formal sigma (revision_2.additive_offset_z; 0.18 injected, 0.17 with no source), also present with no source; cause not isolated."},
    {"item": "H5 ePSF truncation", "first_release": "annulus contamination by source wings shows up as bias",
     "corrected_reading": "the ePSF table ends at 3.3 px, so the injected flux in the 4-7 px annulus is (almost) zero; see epsf_properties_noise_free. The aperture total-flux bias is the aperture fraction."},
]

LIMITATIONS = [
    "The S/N label is not a fixed physical S/N; completeness is reported against the matched-filter S/N from the variance map as well, and neither is validated detection completeness.",
    "ePSF injected = ePSF fitted: the ePSF fit has no model mismatch (best case). The Gaussian group skips the fit.",
    "The independent unit is the host epoch (20); all hosts and controls are one sky field; the three estimators share pixels; spike, flag and Gaussian groups reuse the same 20 exposures. Clopper-Pearson (independence) is too narrow; design-effect corrected and host-bootstrap intervals are given.",
    "Placement samples only the quietest 12 to 26% (median 19%) of the usable area (hosts.per_host.*.placement): completeness is an upper bound for an area-averaged source population. Completeness near 1.0 at high S/N is for isolated sites only; misses are blends (no deblending).",
    "Single field, D1 only, 0.74-1.12 um; 58x58 px cutouts leave about 40x40 px usable.",
    "Labels stop at 30 and matched-filter S/N at a few hundred: the bright-star error floor (about 1.2 to 1.7% in the calibration fit analysis) is not tested.",
    "The variance map is too small on real sky: psf_photometry.blank_sky_scale is 1.02 to 1.17 (median 1.09) on the 20 hosts, and the reviewer's per-pixel robust scatter on three hosts was 1.16 to 1.24; the matched-filter S/N is optimistic by 10 to 20%.",
    "Gaussian shot noise with one empirical k per host (k varies about 2x between hosts); no Poisson, no correlated noise, no real artifacts such as persistence.",
    "The pure-noise null is white Gaussian noise: not a false-positive rate on real sky. No time-shuffled null is possible. No sensitivity to positive-only artifacts.",
    "The ePSF table is 33 x 33 at oversampling 5 (3.3 px half-width): the injected source has no wings beyond 3.3 px; the real PSF has; the aperture total-flux bias (median -2.8%, whole-pixel aperture fraction 0.960 to 0.990) is worse for the real PSF.",
    "Sharpness depends on sub-pixel phase (correlation about -0.8) and on the detector variant; no sharpness rule is proposed.",
    "photometry_v2 has an additive offset of about 0.17 formal sigma; the cause is not isolated."]


# Run the injection-recovery test and write the result.
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--output", type=Path, default=OUT)
    ap.add_argument("--n-hosts", type=int, default=N_HOSTS)
    ap.add_argument("--max-seconds", type=float, default=MAX_SECONDS)
    ap.add_argument("--no-rows", action="store_true", help="omit the per-injection rows from the JSON")
    args = ap.parse_args()
    warnings.filterwarnings("ignore")
    t0 = time.perf_counter()
    man = json.loads(MANIFEST.read_text())
    hosts = load_hosts(man)
    pick = np.unique(np.linspace(0, len(hosts) - 1, args.n_hosts).round().astype(int))
    chosen = [hosts[i] for i in pick]

    # We verify the cached files against the manifest before using them.
    bad_hash = [h["ep"].obs_id for h in chosen if sha256(h["path"]) != h["manifest"]["sha256"]]
    if bad_hash:
        raise SystemExit(f"checksum mismatch for {bad_hash}")

    ctrl = control_block(hosts)
    ctrl.update(control_extras(hosts, np.random.default_rng([SEED, 999])))
    cand1 = candidate1_check(hosts)
    # We take the variance signature from candidate 1's own pixel (ratio of its variance to the 5x5 median), not from a guess.
    var_factor = cand1["variance_factor"] if cand1.get("available") else None
    for r_ in ctrl["detector_novar"]["nonrecurrent_detections"]:
        r_["is_candidate1_pixel"] = bool(cand1.get("available") and r_["host"] == cand1["obs_id"]
                                         and np.hypot(r_["x"] - cand1["pixel_xy"][0], r_["y"] - cand1["pixel_xy"][1]) <= 1.5)

    # Shot-noise scale per host from its own VARIANCE plane; a host whose fit is unreliable gets the median of the others.
    fits_k = [V.estimate_shot_scale(str(h["path"])) for h in chosen]
    good = [f["k"] for f in fits_k if np.isfinite(f["k"]) and f["k"] > 0 and f["corr"] >= 0.5]
    k_med = float(np.median(good))
    rows, done, per_host, epsf_props = [], [], {}, None
    for hi, (h, fk) in enumerate(zip(chosen, fits_k)):
        if time.perf_counter() - t0 > args.max_seconds:
            break
        e = h["ep"]
        k = fk["k"] if np.isfinite(fk["k"]) and fk["k"] > 0 and fk["corr"] >= 0.5 else k_med
        real = I.real_source_catalog(e.image, e.bad, e.variance)
        fwhm = V.fwhm_px(e)
        per_host[e.obs_id] = {"shot_k": k, "shot_k_fit_ok": bool(k == fk["k"]), "placement": I.placement_fraction(e.image.shape, e.bad, real),
                              "variance_map_scale": float(P.blank_sky_scale(e.image, e.variance, e.bad, e.x, e.y))}
        with fits.open(h["path"]) as hdul:
            epsf_at = lambda x, y: P.load_epsf(hdul, x, y)
            if epsf_props is None:
                epsf_props = I.epsf_properties(epsf_at(29.0, 29.0), e.image.shape)
            for ki, (name, kind, profile, bad_range, reps, signature) in enumerate(KINDS):
                for rep in range(reps):
                    # One generator per (host, kind, replicate): every block is reproducible on its own.
                    rng = np.random.default_rng([SEED, hi, ki, rep])
                    for r in I.run_kind(e.image, e.variance, e.bad, real, epsf_at, k, rng, kind=kind, profile=profile,
                                        fwhm_px=fwhm, bad_range=bad_range, var_factor=var_factor if signature else None):
                        r.update(group=name, host=e.obs_id, replicate=rep, wavelength_um=e.wavelength_um, shot_k=k)
                        rows.append(r)
        done.append(e.obs_id)

    # Flatten one result row into the fields saved to file.
    def flat(r):
        f = {"group": r["group"], "host": r["host"], "rep": r["replicate"], "level": r["level"], "x": r["x"], "y": r["y"],
             "snr_ach": r["snr_achieved"], "d_flag": r["d_flag"], "pixel_snr": r["pixel_snr"],
             "det_var": r["det_var"], "det_novar": r["det_novar"],
             "mf_snr_base": r["mf_snr_base"], "decomposition": r["decomposition"], "phase_dist": r["phase_dist"],
             "sharp_free": r["sharp_free"], "d_src": r["d_src"], "var_factor": r["var_factor"], "shot_k": r["shot_k"]}
        f["null"] = {}
        for m in ("ap", "v2", "epsf"):
            mm = r["meas"].get(m)
            if mm:
                f[m] = [mm.get("flux"), mm.get("err"), r["truth"][m], mm.get("chi2_red")]
            nn = r["null"].get(m)
            if nn:
                f["null"][m] = [nn.get("flux"), nn.get("err")]
        return f

    frows = [flat(r) for r in rows]
    summary, sep = {}, {}
    for name, *_ in KINDS:
        sub = [r for r in rows if r["group"] == name]
        summary[name] = {str(l): I.summarize_level([r for r in sub if r["level"] == l], [r["host"] for r in sub if r["level"] == l])
                         for l in I.LEVELS}
    psf = [r for r in frows if r["group"] == "psf_epsf"]
    # The old separation tables used the variance-map detector only; revision 2 reports both, and a spike group with candidate 1's variance signature.
    others = ("spike", "spike_var_signature", "flag_in_aperture", "flag_2_to_4.5px", "psf_gaussian")
    for det in ("det_var", "det_novar"):
        sep[det] = {name: I.separation(psf, [r for r in rows_of(frows, name)], det=det) for name in others}
    old_rule = I.hypothesis_rule(rows_for_rule(rows, "psf_epsf"), rows_for_rule(rows, "spike"))

    levels = list(I.LEVELS)
    revision2 = {
        "completeness_vs_matched_filter_snr": {g: I.completeness_vs_mf(rows_of(frows, g)) for g in ("psf_epsf", "psf_gaussian")},
        "completeness_by_quartile_of_mf_over_label": I.label_ratio_quartiles(psf, levels),
        "mf_over_label_quantiles_psf_epsf": {str(q): float(np.percentile([I.mf_snr(r) / r["level"] for r in psf], q)) for q in (0, 5, 25, 50, 75, 95, 100)},
        "mf_base_over_mf_fit_median": float(np.median([r["mf_snr_base"] / (r["epsf"][2] / r["epsf"][1]) for r in psf if r.get("epsf") and r["epsf"][1]])),
        "completeness_per_label_design_effect": {det: {str(l): I.completeness_cell([r for r in psf if r["level"] == l], det) for l in levels}
                                                 for det in ("det_var", "det_novar")},
        "error_decomposition_sky_over_var_term": {
            "quantiles_q25_q50_q75_q95_max": [float(v) for v in np.percentile([r["decomposition"]["sky_term"] / r["decomposition"]["var_term"] for r in psf], [25, 50, 75, 95, 100])],
            "fraction_sky_term_above_aperture_variance_term": float(np.mean([r["decomposition"]["sky_term"] > r["decomposition"]["var_term"] for r in psf])),
            "robust_sky_term_quantiles_q25_q50_q75_q95_max": [float(v) for v in np.percentile([r["decomposition"]["sky_term_robust"] / r["decomposition"]["var_term"] for r in psf], [25, 50, 75, 95, 100])],
            "error_inflation_sqrt_ratio_quantiles_q50_q75_q95_max": [float(v) for v in np.percentile(
                [math.sqrt((d["var_term"] + d["sky_term"]) / (d["var_term"] + d["sky_term_robust"])) for d in (r["decomposition"] for r in psf)], [50, 75, 95, 100])]},
        "error_ratio_stratified_level_ge_8": {m: I.error_ratio_strata(psf, m) for m in ("ap", "v2", "epsf")},
        "additive_offset_z": {m: I.additive_offset(psf, m) for m in ("ap", "v2", "epsf")},
        "aperture_fraction_of_total": {
            "whole_pixel": [float(v) for v in np.percentile([r["ap"][2] / r["epsf"][2] for r in psf if r.get("epsf")], [0, 5, 50, 95, 100])],
            "fractional_v2": [float(v) for v in np.percentile([r["v2"][2] / r["epsf"][2] for r in psf if r.get("epsf")], [0, 5, 50, 95, 100])],
            "aperture_total_flux_bias_median": float(np.median([r["ap"][0] / r["epsf"][2] - 1 for r in psf if r["ap"][0] is not None and r.get("epsf")]))},
        "sharpness_by_phase_psf_epsf": {det: I.sharpness_by_phase(psf, det) for det in ("det_var", "det_novar")},
        "spike_detected_pixel_snr_min": {g: float(min([r["pixel_snr"] for r in rows_of(frows, g) if r["det_var"]["det"]] or [float("nan")]))
                                         for g in ("spike", "spike_var_signature")},
        "completeness_spikes_by_label": {g: {det: {str(l): float(np.mean([r[det]["det"] for r in rows_of(frows, g) if r["level"] == l])) for l in levels}
                                             for det in ("det_var", "det_novar")} for g in ("spike", "spike_var_signature")},
        "blends": {"note": "misses at high matched-filter S/N: ALL 166 injections with mf >= 60 lie 6.0 to 8.2 px (median 6.4) from a real 3 sigma detection and carry a sky term about 67x the aperture variance, so 'blend' and 'bright star in the annulus' are not separated here; no deblending is done and the mechanism of the 0.84 completeness is not isolated",
                   "mf_ge_60": {"n": sum(I.mf_snr(r) >= 60 for r in psf),
                                "completeness_var_d_src_lt_10": float(np.mean([r["det_var"]["det"] for r in psf if I.mf_snr(r) >= 60 and r["d_src"] < 10] or [float("nan")])),
                                "completeness_var_d_src_ge_10": float(np.mean([r["det_var"]["det"] for r in psf if I.mf_snr(r) >= 60 and r["d_src"] >= 10] or [float("nan")]))}},
    }

    out = {
        "schema_version": 2, "label": "SYNTHETIC injections into real SPHEREx D1 cutouts (WD 0947+857 development field); EXPERIMENTAL; no observational result; not a validated completeness",
        "seed": SEED, "levels_expected_aperture_snr": levels, "detection_nsigma": 5.0, "match_radius_px": I.MATCH_PX,
        "revision_log": REVISION_LOG,
        "hosts": {"manifest": str(MANIFEST.relative_to(ROOT)), "n_full_size_epochs": len(hosts), "n_chosen": len(chosen),
                  "n_completed": len(done), "completed": done,
                  "wavelength_um": [round(h["ep"].wavelength_um, 3) for h in chosen], "sha256_verified": True,
                  "psf_fwhm_arcsec_header": float(chosen[0]["ep"].psf_fwhm_arcsec),
                  "independent_unit": "the host epoch (20); all hosts and all 81 control images are one sky field; the three estimators share the same pixels; the spike, flag and Gaussian groups reuse the same 20 exposures",
                  "per_host": per_host},
        "injection": {"primary_profile": "exposure ePSF (EPSF extension, zone nearest the position, psf_photometry.load_epsf), unit total flux",
                      "secondary_profile": "Gaussian of the header PSF_FWHM (mismatch test; the ePSF fit is not run on it)",
                      "shot_noise": {"model": "Gaussian, variance k * signal, in image and variance map", "k_median_MJy_per_sr": k_med,
                                     "k_per_host": [round(f["k"], 5) for f in fits_k],
                                     "note": "k differs by about a factor of 2 between hosts (0.0010 to 0.0021); one host-specific value is used per host"},
                      "sn_definition": "LABEL = injected whole-pixel aperture flux (r = 2 px) / compare.photometry error after the source variance is added. The error contains n^2 var(annulus)/n_sky with a non-robust variance, so the label is not a fixed physical S/N (see revision_2.completeness_vs_matched_filter_snr).",
                      "matched_filter_snr": "total injected flux / formal error of the ePSF forced fit (mf_snr), or the noise-only matched filter from the variance map (mf_snr_base) for rows without an ePSF fit",
                      "injections_per_image_per_level": 5, "min_separation_px": I.MIN_SEP_PX, "source_clear_px": I.SOURCE_CLEAR_PX,
                      "spike_variance_factor_from_candidate1": var_factor,
                      "kinds": {n: {"replicates_per_host": reps, "profile": p, "flag_distance_px": br, "variance_signature": sg} for n, _, p, br, reps, sg in KINDS}},
        "epsf_properties_noise_free": epsf_props,
        "candidate1_reproduction": cand1,
        "controls_uninjected": ctrl,
        "per_level": summary,
        "revision_2": revision2,
        "artifact_separation": sep,
        "hypothesis_sharpness_rule_WITHDRAWN": {"status": "WITHDRAWN in revision 2: the cut lies below the noise-free ePSF sharpness at a pixel centre (about 0.66), holds for one detector variant only and ignores the sub-pixel phase", "first_release_values": old_rule},
        "limitations": LIMITATIONS,
        "runtime_s": time.perf_counter() - t0,
    }

    # Summaries are indented for reading; the per-injection rows go on one compact line each block.
    text = json.dumps(clean(out), indent=1, allow_nan=False)
    if not args.no_rows:
        text = text[:-2] + ',\n "rows": [\n' + ",\n".join(json.dumps(clean(r), allow_nan=False) for r in frows) + "\n]\n}"
    atomic_write(args.output, (text + "\n").encode())
    print(f"hosts done {len(done)}/{len(chosen)}, rows {len(rows)}, runtime {out['runtime_s']:.0f}s")


if __name__ == "__main__":
    main()
