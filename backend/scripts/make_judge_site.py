"""Build the static Judge Mode page (docs/) and one evidence capsule per target.

Everything comes from what is already saved: the cached real SPHEREx cutouts,
the archive listings in data/manifests and the files in submission/evidence.
We make no new analysis choices and send no live archive query, so the page
loads instantly and shows exactly the published numbers.

    python scripts/make_judge_site.py      # writes docs/index.html, docs/img/, docs/capsule_*.json
"""

import base64
import html
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from hipparchus import api, archive
from hipparchus.repo_links import blob
from hipparchus.typography import typo
sys.path.insert(0, str(Path(__file__).resolve().parent))
import live_qa_findings  # noqa: E402
import make_design_tokens as design_tokens  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


_CF = json.loads((ROOT / "submission" / "evidence" / "control_floor.json").read_text())["pooled_estimate"]
# One plain sentence on the control-floor result (EXPERIMENTAL): the numbers are read from the stored evidence.
CONTROL_FLOOR_SENTENCE = (f"On 24 further control stars in one 1.1° patch (not representative of the whole sky, so the interval that follows does not describe all of it) the pooled floor measured {100 * _CF['floor']:.1f}% (68% interval {100 * _CF['interval_68'][0]:.1f}% to {100 * _CF['interval_68'][1]:.1f}%), above the published 2.3%. "
                          "The published verdicts are unchanged because the thresholds were frozen before this run, not because this result was set aside; the measured floor is reported as it is (EXPERIMENTAL).")
RDRA_NUMBERS = 'R Draconis numbers: 4 stored cutouts (all fail the quality loader); 81 SPHEREx dates in the stored archive listing, 21 of them with clean optical data; 8 epochs in our last live run: that is the app\'s live quick-look limit, not the number of exposures the archive holds.'   # one explanation of the R Draconis numbers, the same words in the README, the app and Judge Mode


# A file in this checkout is linked on main; a document that is no longer in it, at the last commit that had it.
def _blob(path: str) -> str:
    return f"{REPO}/blob/main/{path}" if (ROOT / path.split("#")[0]).exists() else blob(path)


# The stored labels of the ePSF check, in the words a reader sees: agreement between two methods on the same pixels is not a confirmation.
def epsf_words(label: str) -> str:
    return {"SUPPORTED VARIABILITY": "both methods see a change on the same pixels (not a confirmation)", "INCONCLUSIVE": "inconclusive",
            "INSUFFICIENT DATA": "not enough data", "LIKELY ARTIFACT": "likely an artifact"}[label]


# The long prose of some sections (Planet X, objectives, pilot use, future work, validation table) lives in judge_content.json,
# copied from the last commit that had docs/DETAILS.md (now a section of docs/details.html). Its relative links are read back as paths from the repository root.
CONTENT = json.loads((Path(__file__).with_name("judge_content.json")).read_text())


def details_text() -> str:
    def root(m):
        u = m.group(1)
        if re.match(r"(https?:|mailto:|#)", u):
            return m.group(0)
        return "](" + (u[3:] if u.startswith("../") else "docs/" + u) + ")"

    text = "\n".join(CONTENT["sections"].values())
    return re.sub(r'src="img/', 'src="docs/img/', re.sub(r"\]\(([^)\s]+)\)", root, text))


def _lazy(fn):
    """Images below the first screen load lazily (the section text is otherwise unchanged)."""
    import functools

    # Add lazy loading to every image tag the wrapped page builder produces.
    @functools.wraps(fn)
    def wrapped(*a, **k):
        return re.sub(r"<img (?![^>]*loading=)", "<img loading='lazy' decoding='async' ", fn(*a, **k))
    return wrapped
EVID = ROOT / "submission" / "evidence"
OUT = ROOT / "docs"
REPO = "https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026"
LIVE_APP = "https://evantampa129-hipparchus.hf.space"
# The feedback form: the address lives in frontend/src/feedbackConfig.json, the same file the app reads. Empty address = no link at all (no dead link).
_FB = json.loads((ROOT / "frontend" / "src" / "feedbackConfig.json").read_text())
_FB_URL = (_FB.get("FEEDBACK_FORM_URL") or "").strip()
FEEDBACK_HTML = (f"<p class='small' data-testid='judge-feedback'><a href='{html.escape(_FB_URL, quote=True)}' target='_blank' rel='noopener noreferrer'>Give feedback (2 min)</a> "
                 "· Opens a Google Form. Optional; no data is stored by this page.</p>") if _FB_URL.startswith("https://") else ""


# Offline stand-in for the archive query: read the saved complete listing, never call the archive.
def cached_query(ra, dec, **_):
    # Same rule as reproduce_robustness.py: the saved complete listing, never a live call.
    m = json.loads(archive._manifest_path(ra, dec).read_text())
    m["archive_status"] = "cached"
    return m


archive.query = cached_query

_FLOOR = json.loads((Path(__file__).resolve().parents[2] / "submission" / "evidence" / "floor_pair_table.json").read_text())

LIMITS = {
    "rw_aur": ["The 175σ value is the formal statistical significance. With the control-star calibration floor "
               "it is 25.7σ (central 2.3% (0.025 mag)) and 6.1σ (conservative 10.0% (0.10 mag)). Of the " + str(_FLOOR["n_pairs"]) + " valid pairs, " + str(_FLOOR["n_at_or_above_rule"]["stat"]) + " of " + str(_FLOOR["n_pairs"])
               + " reach 5σ on the statistical error, " + str(_FLOOR["n_at_or_above_rule"]["central"]) + " of " + str(_FLOOR["n_pairs"]) + " with the central floor and "
               + str(_FLOOR["n_at_or_above_rule"]["conservative"]) + " of " + str(_FLOOR["n_pairs"]) + " with the conservative floor. The floor rests on N=6 control ratios, all from one field, and is poorly constrained. Five errors are 9–10%. Removing the precise ratio 0.974 ± 0.012 widens the 68% interval to 0–10.3%. The floor changes the significance, not the measured size (×2.5); the change stays likely, not confirmed.",
               "SPHEREx pixels are 6.15″, so the aperture holds both stars of the RW Aur binary (about 1.49″ apart, from Gaia DR3 positions) and a "
               "faint G = 18.8 star: this is the combined light of the system. That it is a close binary is from Rodriguez et al. 2018, ApJ 859, 150, DOI 10.3847/1538-4357/aac08f.",
               "Historical note: the first submission used a 12.5% field-star floor (0–2 reference stars per cutout). It is retired and is not a current value; the floors above are the only ones.",
               "“Brighter in every pair” is sensitive: it fails with a 1.5 px aperture. “At least ×1.5 at ≥5σ” holds in every check.",
               "RW Aur is a known variable young star: a measurement, not a discovery."],
    "barnard": ["Refused because every epoch is saturated or flagged at the star in detector 6; this is a property of "
                "the data, not of our settings.",
                "Barnard's Star moves 10″ per year (1.7 px), so the preset position is propagated; the catalogue match "
                "puts it 0.88 px from SIMBAD."],
    "wise0855": ["Faint target (median S/N ≈ 2.7 per epoch): “no change” means no change above about 5σ of these "
                 "errors, not that the object is constant.",
                 "No field star passes the reference-star criteria in these cutouts, so no calibration floor could be measured.",
                 "Only 4 settings keep every pair measurable; the claim holds in all 4 and in every leave-one-out and "
                 "wavelength-rule check.",
                 "A G = 16.3 field star lies 6.8″ away, inside the aperture."],
}

SUMMARY = {
    "rw_aur": ("Likely change, not confirmed", "warn",
               "RW Aur looks 2.56× brighter one year later (371 days) at the same wavelength (0.763/0.770 µm). All 8 valid pairs "
               "point the same way, but a control star in the same two photos differs by about 14% ± 9% (outside the 2.3% (0.025 mag) central floor the rule checks it against; only about 1.4σ from no change), so a calibration shift cannot be ruled out and we do not call it confirmed."),
    "barnard": ("Comparison refused", "warn",
                "All 58 epochs are saturated or flagged at the star. HIPPARCHUS refuses to compare instead of "
                "reporting a fake change."),
    "wise0855": ("No clear change", "neutral",
                 "In 27 valid pairs no change reaches 5σ (largest |σ| = 1.9). The target is faint (S/N 0.1–5.2 per "
                 "epoch), so this means no change was detected at this sensitivity, not that the brightness is constant."),
}


# The 15-second overview. Every number is copied from the evidence files (checked in main()).
CARDS = [
    ("rw_aur", "RW Aurigae", "LIKELY CHANGE, NOT CONFIRMED", "warn", "img/rw_aur_diff.png", "difference image, real SPHEREx data",
     "The young star looks brighter one year later at the same wavelength, but a control star in the same images differs by about 14% ± 9% (1.4σ from no change), so it can neither confirm nor exclude a calibration shift and we call it likely, not confirmed.",
     "×2.56 at 0.763/0.770 µm · 25.7σ central floor, 6.1σ conservative floor · 175σ is statistical only",
     "Both stars of the binary are inside one 6.15″ pixel; RW Aur is a known variable, so this is a measurement, not a discovery."),
    ("barnard", "Barnard's Star", "WE CAN'T TELL", "warn", "img/barnard_epoch.png", "one real epoch, flagged pixels marked",
     "The star saturates the detector, so any brightness difference would be an artefact; HIPPARCHUS refuses to compare.",
     "flagged pixels on the star in all 58 epochs (saturation and related flags) · 0 valid pairs",
     "Says nothing about whether the star varies; a fainter-limit detector or other data would be needed."),
    ("wise0855", "WISE 0855-0714", "NO CLEAR CHANGE", "neutral", "img/wise0855_z.png",
     "significance map of the most extreme pair",
     "The coldest known brown dwarf is barely detected; none of its valid pairs changes by 5σ or more.",
     "27 valid pairs · largest |σ| = 1.9 · S/N 0.1–5.2 per epoch",
     "Not evidence of constant brightness: changes below about 5σ of these large errors would be missed."),
]


def check_cards(tid: str, d: dict) -> None:
    """Stop the build if a number written in CARDS no longer matches the evidence."""
    cs = d["comparisons"]
    if tid == "rw_aur":
        c = max(cs, key=lambda c: c["significance"])
        assert (d["n_epochs"], round(c["flux_ratio"], 2), round(c["significance"])) == (56, 2.56, 175)
    elif tid == "barnard":
        flagged = sum(any(i["code"] == "flagged_pixels" for i in e["issues"]) for e in d["epochs"])
        overflow = sum(any("OVERFLOW" in i["message"] for i in e["issues"]) for e in d["epochs"])
        assert (d["n_epochs"], d["n_usable"], flagged, overflow, len(cs)) == (58, 0, 58, 56, 0)
    elif tid == "wise0855":
        snr = [c["flux_a"]["flux"] / c["flux_a"]["flux_err"] for c in cs]
        assert (len(cs), round(max(abs(c["significance"]) for c in cs), 1)) == (27, 1.9)
        assert (round(min(snr), 1), round(max(snr), 1)) == (0.1, 5.2)


STATIC_IMAGES = ("pipeline.png", "results_at_a_glance.png", "ui_first_run.png", "ui_motion_track.png", "ui_trust_map.png", "ui_charts.png", "ui_light_tour.png", "ui_barnard_refusal.png", "ui_series_player.png", "ui_coadds.png", "ui_motion_parallax.png", "ui_gaia_overlay.png", "ui_catwise_overlay.png", "ui_movers.png", "ui_movers_player.png", "ui_mover_example.png", "ui_suggested_pairs.png", "ui_animation.png", "ui_compass.png", "ui_player_keys.png", "ui_citation.png", "ui_form_path.png")
FIGURE_IMAGES = ("false_colour_rw_aur.png", "planet_x_detectability.png")


def esc(x) -> str:
    return html.escape(str(x))


def capsule(d: dict, rob: dict, cat: dict, graph: dict) -> dict:
    """Machine-readable summary made only from the saved evidence."""
    t = d["target"]
    used = {c["a"] for c in d["comparisons"]} | {c["b"] for c in d["comparisons"]}
    eps = [e for e in d["epochs"] if e["obs_id"] in used] or d["epochs"]
    return {
        "target": t, "coordinates_deg": {"ra": d["ra"], "dec": d["dec"]}, "detector": d["detector"],
        "archive_queries": d["archive_queries"],
        "datasets": ["doi:10.26131/IRSA678 (SPHEREx DR1)", "doi:10.26131/IRSA662 (SPHEREx QR3)"],
        "epochs_found": d["n_epochs"], "epochs_usable": d["n_usable"],
        "observations": [{"obs_id": e["obs_id"], "date": e["date_obs"], "wavelength_um": e["wavelength_um"],
                          "usable": e["usable"], "issues": e["issues"],
                          "image_url": e["provenance"]["obs"]["access_url"],
                          "cutout_url": e["provenance"]["cutout"]["url"],
                          "cutout_sha256": e["provenance"]["cutout"]["sha256"]} for e in eps],
        "method": d["config"],
        "compatibility": {"valid_pairs": len(d["comparisons"]), "refused_pairs_by_reason": d["refused_pairs"]},
        "measurements": [{k: c[k] for k in ("a", "b", "dt_days", "lambda_a_um", "lambda_b_um", "flux_ratio",
                                            "delta_flux", "delta_flux_err", "significance", "control_star")}
                         for c in d["comparisons"]],
        "robustness": {k: rob.get(k) for k in ("verdict", "claims", "floors", "trials")},
        "catalogue_match": cat,
        "evidence_graph": {"nodes": len(graph["nodes"]), "edges": len(graph["edges"]),
                           "file": f"submission/evidence/graph_{t['id']}_{d['detector'].lower()}.json"},
        "limitations": LIMITS[t["id"]],
        "reproduce": ["cd backend && python scripts/reproduce_evidence.py",
                      "python scripts/reproduce_robustness.py",
                      "python scripts/make_judge_site.py"],
        "note": "Generated from the saved evidence files; no new measurement was made for this summary.",
    }


def motion_section() -> str:
    """Moving-object validation on (216) Kleopatra, read from motion_check.json; empty if absent."""
    f = EVID / "motion_check.json"
    if not f.exists():
        return ""
    d = json.loads(f.read_text())
    res = d["residuals_vs_horizons_spherex_arcsec"]["all_detections_near_prediction"]
    geo = d["residuals_vs_horizons_geocentric_arcsec"]["all_detections_near_prediction"]
    fm = d["fitted_motion"]
    m, h, sg = fm["measured_rate_arcsec_h"], fm["horizons_same_model_rate_arcsec_h"], fm["rate_difference_arcsec_h"]
    k = next(tr for tr in d["blind_search"]["tracks"] if tr["matches_horizons"])
    fp = d["simulated_false_positive_tests"]
    ts, noise = fp["time_shuffled_real_data"], fp["noise_only_fields"]
    hi = [r for r in d["simulated_injection_recovery"] if r["snr"] >= 7 and r["speed_arcsec_h"] <= 15]
    lo = min(r["recovery_rate"] for r in hi)
    # The page text must match the evidence file.
    assert d["object"] == "(216) Kleopatra" and k["n_visits"] == 7
    assert res["rms_ra_cosdec"] < 0.2 and res["rms_dec"] < 0.2 and abs(sg["sigma_dec"]) < 1 and abs(sg["sigma_ra_cosdec"]) < 1
    assert noise["runs_with_any_track"] == 0 and ts["runs_with_track_ge_5_visits"] == 0
    (OUT / "fonts").mkdir(exist_ok=True)
    for f in (ROOT / "design" / "fonts").glob("*"):
        shutil.copy(f, OUT / "fonts" / f.name)
    shutil.copy(ROOT / "report" / "figures" / "motion_check.png", OUT / "img" / "motion_check.png")
    return f"""
<section class='case' id='motion'>
 <h2>Moving-Object Explorer <small>(validation on known asteroids, not a discovery)</small></h2>
 <p>A distant planet would show up as something that moves between SPHEREx epochs. Before looking for unknown
 movers, we checked that our detection, linking and astrometry work on a known one: the main-belt asteroid
 <b>(216) Kleopatra</b> in {len(d["exposures"])} real SPHEREx exposures, {d["exposures"][0]["date_obs"][:10]} to
 {d["exposures"][-1]["date_obs"][:10]}.</p>
 <p>Which number belongs to which experiment: this blind search over the {len(d["exposures"])} exposures linked Kleopatra with {k["n_detections"]}
 detections in {k["n_visits"]} visits; the P7 test in three fresh fields found Kleopatra again with 18 detections in 7 visits; the in-app example, which reads
 seven stored Kleopatra frames, finds 7 detections in 3 visits. These are three separate runs, not one count.</p>
 <table>
  <tr><th>Check</th><th>Result</th></tr>
  <tr><td>Blind linking</td><td>{d["blind_search"]["n_detections"]} detections, {d["blind_search"]["n_static"]} stationary;
   Kleopatra linked from {k["n_detections"]} detections over {k["n_visits"]} visits</td></tr>
  <tr><td>Position vs JPL Horizons (seen from SPHEREx)</td><td>{res["rms_ra_cosdec"]:.2f}″ / {res["rms_dec"]:.2f}″ rms
   (RA cos Dec / Dec); vs geocentric Horizons {geo["rms_ra_cosdec"]:.2f}″ / {geo["rms_dec"]:.2f}″: we see SPHEREx's own parallax</td></tr>
  <tr><td>Rate (″/h)</td><td>{m["ra_cosdec"]:.4f}, {m["dec"]:.4f} ± {m["err_dec"]:.4f} vs Horizons {h["ra_cosdec"]:.4f},
   {h["dec"]:.4f} ({sg["sigma_ra_cosdec"]:+.2f}σ, {sg["sigma_dec"]:+.2f}σ)</td></tr>
  <tr><td>SIMULATED movers, S/N ≥ 7, 2–15″/h</td><td>{100 * lo:.0f}–100% recovered</td></tr>
  <tr><td>False links (SIMULATED / permuted)</td><td>noise-only fields: {noise["runs_with_any_track"]}/{noise["runs"]} runs with a track;
   shuffled epoch times: {ts["runs_with_any_track"]}/{ts["runs"]} runs with a 3-visit track, none with 5 visits</td></tr>
{followup_rows()}
 </table>
 <p><b>Found along the way:</b> the SPHEREx pipeline flags the moving asteroid as OUTLIER in
 {d["pipeline_flag_finding"]["n_with_outlier"]} of {d["pipeline_flag_finding"]["n_exposures"]} exposures, so a static-star mask erases it.
 The motion check keeps OUTLIER pixels; the star pipeline is unchanged.</p>
 <p><b>The second track is not a mover:</b> its 6 detections sit at 3 fixed positions: two faint Gaia/AllWISE stars
 (G 18.4 and 19.4) and one single-exposure detector hit. JPL finds no known object within 100″. A new degenerate-track
 check flags it; with this vetting switched on, the blind search on the same cutouts returns Kleopatra only
 (<a href='{REPO}/blob/main/submission/evidence/motion_followup.json'>follow-up evidence</a>).</p>
 <p><b>Limits:</b> three known asteroids in the blind search (a fourth, Agnes, in a separate test of three fresh fields), each over a few days; no wide search for unknown movers. For the fast Eros an
 order-2 polynomial does not describe the apparent path well, although the residuals against Horizons stay small.
 3-visit tracks can be chance alignments.
 <b>HIPPARCHUS has not found Planet X.</b></p>
 <img src='img/motion_check.png' alt='Kleopatra in SPHEREx cutouts, linking, residuals and SIMULATED tests' style='width:100%;max-width:1000px'>
 <div class='grid'><img src='img/motion_followup_2052tamriko.png' alt='(2052) Tamriko: blind detections and residuals against JPL Horizons'>
 <img src='img/motion_followup_433eros.png' alt='(433) Eros: blind detections and residuals against JPL Horizons'></div>
 <p class='small'>Evidence: <a href='https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/main/submission/evidence/motion_check.json'>motion_check.json</a>
 · reproduce with <code>backend/scripts/reproduce_motion.py</code></p>
</section>"""


@_lazy
def proper_motion_section() -> str:
    """Centroid proper motion against Gaia DR3 or Luhman 2014, read from proper_motion.json; empty if absent."""
    f = EVID / "proper_motion.json"
    if not f.exists():
        return ""
    t = json.loads(f.read_text())["targets"]
    b, e, w = t["barnard"], t["eps_ind_b"], t["wise0855"]
    rows = []
    for name, x, kind in (("Barnard's Star", b, "gaia"), ("WISE 0855", w, "total"), ("Epsilon Indi B", e, "gaia")):
        fit, pub = x["fit"], x["published"]
        if kind == "gaia":
            meas = f"({fit['mu_E_arcsec_yr']:+.2f} ± {fit['mu_E_err']:.2f}, {fit['mu_N_arcsec_yr']:+.2f} ± {fit['mu_N_err']:.2f})"
            ref = f"Gaia DR3 ({pub['published_mu_E_arcsec_yr']:+.2f}, {pub['published_mu_N_arcsec_yr']:+.2f})"
            diff = f"{pub['diff_E_sigma']:+.1f}σ, {pub['diff_N_sigma']:+.1f}σ"
        else:
            meas = f"total {fit['mu_total_arcsec_yr']:.1f} ± {fit['mu_total_err']:.1f}"
            ref = f"Luhman 2014 ({pub['published_mu_total_arcsec_yr']:.1f} ± 0.1)"
            diff = f"{pub['diff_total_sigma']:.1f}σ"
        rows.append(f"<tr><td>{esc(name)}</td><td>{x['n_selected']} of {x['n_epochs_loaded']}</td><td>{esc(meas)}</td><td>{esc(ref)}</td><td>{esc(diff)}</td></tr>")
    sy = json.loads((EVID / "eps_ind_b_systematics.json").read_text())["data"]["eps_ind_systematics"]["fits"]
    assert abs(sy["stored"]["diff_E_sigma"]) > 3 and abs(sy["parallax"]["diff_E_sigma"]) < 1 and abs(sy["parallax"]["diff_N_sigma"]) < 1
    m1 = lambda x: f"{abs(x):.1f}"  # noqa: E731
    # The page text must match the evidence file.
    assert abs(b["published"]["diff_E_sigma"]) < 0.5 and abs(w["published"]["diff_total_sigma"]) < 2 and abs(e["published"]["diff_E_sigma"]) > 3
    # The parallax-corrected numbers are the primary ones, exactly as in the app and the README; the old fit stays below, labelled "without parallax".
    pp = json.loads((EVID / "proper_motion_parallax.json").read_text())["targets"]
    prim_rows = []
    for key, ref_pick in (("barnard", 0), ("eps_ind_b", 1), ("wise0855", 0)):
        t_ = pp[key]
        nf = t_["new_fit_with_parallax"]
        of = t_["old_fit_recomputed_without_parallax"]
        cmp_ = t_["comparisons"][ref_pick]
        cat = cmp_["catalogue"]["label"].split(" (")[0]
        cat_total = cmp_["new_fit"]["catalogue_total_arcsec_yr"]
        prim_rows.append(
            f"<tr><td>{esc(t_['name'])}</td><td>{nf['n_selected']}</td><td><b>{nf['mu_total_arcsec_yr']:.2f} ± {nf['mu_total_err']:.2f}</b>, toward the {esc(nf['compass'])}</td>"
            f"<td>{esc(cat)} {cat_total:.2f}</td><td>{cmp_['new_fit']['diff_total_sigma']:+.1f}σ</td><td>{of['mu_total_arcsec_yr']:.2f} ± {of['mu_total_err']:.2f}</td></tr>")
    prim_table = ("<table><thead><tr><th>Target</th><th>Epochs used</th><th>Speed with parallax removed (arcsec per year)</th><th>Published</th><th>Difference</th>"
                  "<th>Without parallax (old fit)</th></tr></thead><tbody>" + "".join(prim_rows) + "</tbody></table>")
    shutil.copy(ROOT / "report" / "figures" / "proper_motion.png", OUT / "img" / "proper_motion.png")
    return f"""
<section id='proper-motion' class='case' aria-label='Proper motion against published values'><h2>Does the centroid move the way the catalogues say? · EXPERIMENTAL</h2>
<p>A Gaussian is fitted to each stored cutout, the centroid is converted to RA/Dec with that epoch's WCS and a straight line is fitted in time (an extra scatter term is added when epochs disagree more than their errors say). Selection rules were fixed before the fits. Arcsec per year; no data were downloaded.</p>
{prim_table}
<p class='small'>Parallax is fixed to a cited value (Barnard's Star: Gaia DR3; Epsilon Indi B: Gaia DR3 of ε Indi A, because the Gaia row of B has RUWE 4.30 and is not reliable; WISE 0855: Kirkpatrick et al. 2021), since 180 to 533 days cannot fit it. Epsilon Indi B is compared with Chen et al. 2022 (4.71); Gaia DR3 gives 4.68 for its row, flagged unreliable. <a href='{REPO}/blob/main/submission/evidence/proper_motion_parallax.json'>proper_motion_parallax.json</a>.</p>
<p><b>Barnard's Star</b> agrees with Gaia DR3 (10.29 against 10.39 arcsec per year). All 46 frames used are saturated at the core, so its brightness stays refused; the centroid uses the unflagged wings. <b>Epsilon Indi B</b> agrees with Chen et al. 2022 (4.68 against 4.71). <b>WISE 0855</b> agrees with Kirkpatrick et al. 2021 (8.23 against 8.15). Epsilon Indi B has only two epoch groups 533 days apart and its cutouts were centred on the predicted position, so this is not a blind detection, and its quoted errors are probably too small.</p>
<h3>Without parallax (the earlier straight-line fit, kept as it was)</h3>
<table><thead><tr><th>Target</th><th>Epochs used</th><th>Measured (E, N) or total</th><th>Published</th><th>Difference</th></tr></thead><tbody>{"".join(rows)}</tbody></table>
<p>Without parallax, <b>WISE 0855</b> is 1.9σ from Luhman 2014 and <b>Epsilon Indi B</b> differs from Gaia by about 3σ. A follow-up check (EXPERIMENTAL) finds that most of these offsets are parallax, which the straight-line fit ignores: with the Gaia parallax subtracted, the same 10 Epsilon Indi B epochs give {m1(sy['parallax']['diff_E_sigma'])}σ and {m1(sy['parallax']['diff_N_sigma'])}σ from Gaia. A per-detector WCS offset from field stars (6 of 10 cutouts) and the two-group geometry do not explain it, and on the 4-epoch subset that has such offsets the result is mixed (−{m1(sy['parallax_and_wcs_offset_subset']['diff_E_sigma'])}σ in E but +{m1(sy['parallax_and_wcs_offset_subset']['diff_N_sigma'])}σ in N with both corrections).</p>
<img src='img/proper_motion.png' alt='Per-epoch centroids and fitted proper motion for WISE 0855, Barnard&#39;s Star and Epsilon Indi B' style='max-width:100%'>
<p class='muted'>Evidence: <a href='{REPO}/blob/main/submission/evidence/proper_motion.json'>proper_motion.json</a>, <a href='{REPO}/blob/main/submission/evidence/eps_ind_b_systematics.json'>eps_ind_b_systematics.json</a>. The ε Indi B value in the verdict table above comes from a different EXPERIMENTAL method (the Bayes script, with a fixed 1 arcsec systematic per epoch), so its error is larger.</p></section>
"""


def followup_rows() -> str:
    """Table rows for the fainter (Tamriko) and faster (Eros) known asteroids, from motion_followup.json."""
    f = EVID / "motion_followup.json"
    if not f.exists():
        return ""
    d = json.loads(f.read_text())
    rows = []
    for c in d["validation_cases"]:
        r = c["residuals_vs_horizons_spherex_arcsec"]["all_detections_near_prediction"]
        fm = c["fitted_motion"]
        # We only show linked cases; the text below depends on it.
        assert c["linked"] and r["rms_ra_cosdec"] < 1 and r["rms_dec"] < 1
        rows.append(f"""  <tr><td>{esc(c["object"])} ({esc(c["why_chosen"].split(":")[0].lower())})</td><td>{fm["n_detections"]} detections, {fm["n_visits"]} visits;
   {r["rms_ra_cosdec"]:.2f}″ / {r["rms_dec"]:.2f}″ rms vs Horizons from SPHEREx; rate {fm["measured_rate_arcsec_h"]["total"]:.3f} vs
   {fm["horizons_same_model_rate_arcsec_h"]["total"]:.3f} ″/h</td></tr>""")
    for c in d["validation_cases"]:
        shutil.copy(ROOT / c["figure"], OUT / "img" / Path(c["figure"]).name)
    return "\n".join(rows)


def psfsub_section() -> str:
    """EXPERIMENTAL image subtraction and joint A/B fit, read from psfsub_check.json / jointpsf_check.json."""
    fs, fj = EVID / "psfsub_check.json", EVID / "jointpsf_check.json"
    if not (fs.exists() and fj.exists()):
        return ""
    s, j = json.loads(fs.read_text()), json.loads(fj.read_text())
    rec = s["recommendation"]
    adopted = [m for m, r in rec.items() if r["decision"] != "DO NOT INTEGRATE"]
    assert not adopted and j["decision"]["separates_A_and_B"] is False, "PSF card out of date"
    for f in ("psfsub_example.png", "jointpsf_identifiability.png"):
        shutil.copy(ROOT / "report" / "figures" / f, OUT / "img" / f)
    return f"""
<section class='case' id='psfsub'>
 <h2>PSF-matched subtraction and a joint fit of RW Aur A and B <small>(EXPERIMENTAL, not adopted)</small></h2>
 <p>We tried {len(rec)} image-subtraction methods (Gaussian and Alard&ndash;Lupton kernels, ZOGY with white and
 coloured noise) against our direct aperture comparison, with a rule fixed before running: a method is adopted only
 if its blank-sky noise is calibrated and it does better on both targets. None passed, so the published numbers still
 come from the direct method, which these runs reproduce to 10<sup>&minus;14</sup>&sigma;.</p>
 <p><b>Can SPHEREx separate RW Aur A and B?</b> {esc(j["decision"]["verdict"])}. B sits about 1.49″ from A (from Gaia DR3 positions), a fifth of the
 PSF core; in a joint fit the two fluxes are almost perfectly anti-correlated, while A+B stays stable. So every
 RW Aur number on this page is for A+B together.</p>
 <div class='grid'><img src='img/psfsub_example.png' alt='Difference images of one RW Aur pair with each subtraction method'>
 <img src='img/jointpsf_identifiability.png' alt='Joint A/B fit: flux of B per epoch and the A-B correlation'></div>
 <p class='small'>Evidence: <a href='{REPO}/blob/main/submission/evidence/psfsub_check.json'>psfsub_check.json</a> ·
 <a href='{REPO}/blob/main/submission/evidence/jointpsf_check.json'>jointpsf_check.json</a> · report Section 8.1</p>
</section>"""


def explorers_section() -> str:
    """Screenshots of the three explorers in the app (real app, real data)."""
    shots = [("explorer_sky_desktop.png", "All-Sky Explorer: the official SPHEREx DR1 HiPS (a coadd, not a time series) with our targets"),
             ("explorer_spectral_desktop.png", "Spectral Explorer: wavelength and flux of every RW Aur exposure, never coadded"),
             ("explorer_pair_desktop.png", "Native-pixel viewer: the two epochs of a pair and their difference")]
    for f, _ in shots:
        shutil.copy(ROOT / "presentation" / "screens" / f, OUT / "img" / f)
    figs = "".join(f"<figure><img src='img/{f}' alt='{esc(c)}'><figcaption class='small'>{esc(c)}</figcaption></figure>" for f, c in shots)
    return f"""
<section class='case' id='explorers'>
 <h2>Explorers in the app</h2>
 <p>Three views in the local app: the whole sky, the spectrum over time, and the native pixels of a pair. Screenshots
 of the real app on real SPHEREx data.</p>
 <div class='grid wide'>{figs}</div>
</section>"""


def manim_section() -> str:
    """Gallery of the Manim scenes (the count comes from the manifest); every number on screen comes from the evidence files."""
    man = json.loads((ROOT / "visualizations" / "manim" / "MANIFEST.json").read_text())
    vids = {p.name[:3]: p.name for p in (OUT / "media" / "manim").glob("m??_*.mp4")}
    items = []
    for sc in man["scenes"]:
        v = vids[sc["scene"].lower()]
        items.append(f"""<figure><video controls muted preload='none' poster='media/manim/{v[:-4]}_poster.png'>
  <source src='media/manim/{v}' type='video/mp4'></video><figcaption class='small'><b>{esc(sc["scene"])}</b> {esc(sc["title"])}
  · {esc(" + ".join(sc["labels"]))}</figcaption></figure>""")
    count = {n: w for n, w in enumerate(("Zero", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten",
             "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen", "Twenty"))}
    n_scenes = len(man["scenes"])
    return f"""
<section class='case' id='scenes'>
 <h2>{count.get(n_scenes, str(n_scenes))} short scenes <small>(Manim)</small></h2>
 <p>Each scene reads its numbers from the evidence files at render time, and each frame carries its label
 (DATA-DRIVEN, SIMULATED, CONCEPTUAL, HISTORICAL ILLUSTRATION or EXPERIMENTAL) and its source.
 Source: <a href='{REPO}/tree/main/visualizations/manim'>visualizations/manim</a>.</p>
 <div class='gallery wide'>{"".join(items)}</div>
</section>"""


def repro_section() -> str:
    """Links to the reproduction bundles, mini reports, notebooks and benchmark status."""
    cases = [("rw_aur", "RW Aurigae"), ("barnard", "Barnard's Star"), ("wise0855", "WISE 0855"), ("kleopatra", "(216) Kleopatra")]
    rows = "".join(f"""<tr><td>{n}</td><td><a href='{REPO}/raw/main/submission/bundles/{c}.zip'>bundle (.zip)</a></td>
  <td><a href='{REPO}/blob/main/submission/bundles/reports/{c}.pdf'>mini report (PDF)</a></td>
  <td><a href='{REPO}/blob/main/notebooks/reproduce_{c}.ipynb'>notebook</a></td></tr>""" for c, n in cases)
    b = json.loads((ROOT / "submission" / "benchmark" / "results.json").read_text())
    stats_f = ROOT / "submission" / "benchmark" / "stats.json"
    bench = bench_paragraph(b, json.loads(stats_f.read_text()) if stats_f.exists() else None)
    return f"""
<section class='case' id='reproduce'>
 <h2>Reproduce a case</h2>
 <p>Each bundle holds the evidence, every cutout URL with its SHA-256, the settings, the environment and a small
 stand-alone checker (<code>python tools/bundle.py verify</code>) that reports any archive file that changed.</p>
 <table><tr><th>Case</th><th>Bundle</th><th>Report</th><th>Notebook</th></tr>{rows}</table>
 {bench}
</section>"""



def bench_paragraph(b: dict, st: dict | None) -> str:
    """Held-out benchmark in a few lines, straight from results.json and stats.json."""
    m = b["metrics"]["held_out"]
    pct = lambda x: f"{100 * x:.0f}%"
    fr = lambda d: f"{d['k']}/{d['n']}" + (f" (95% {pct(d['lo'])}–{pct(d['hi'])})" if d.get("rate") is not None else "")
    pf = m["false_positive_rate_pairs_stable"]
    bias = m["photometric_bias_stable_pairs"]
    sat = m["saturated_refusal_rate"]
    cb = (st or {}).get("splits", {}).get("held_out", {}).get("pair_fpr", {}).get("ci95_cluster_bootstrap") or {}
    sec = (st or {}).get("splits", {}).get("held_out", {}).get("secondary_with_floor", {})
    out = ["<b>Held-out benchmark</b> (real SPHEREx DR1, split and detection rule |σ| ≥ 5 fixed before the run):",
           f"known variables detected {fr(m['completeness'])}; stable stars flagged {fr(m['false_positive_rate_objects_stable'])};",
           f"stable pairs flagged {pf['k']}/{pf['n']} = {100 * pf['rate']:.1f}%"
           + (f" (object-level bootstrap 95% {100 * cb['lo']:.1f}–{100 * cb['hi']:.1f}%)" if cb.get("hi") is not None else "") + ";",
           f"asteroids recovered {m['asteroid_recovery']['k']}/{m['asteroid_recovery']['n']};",
           f"photometric bias on stable pairs {100 * bias['median']:+.2f}% ± {100 * bias['err']:.2f}%;",
           ("saturated-star refusals " + fr(sat) + "." if sat["n"] else
            "no saturated star fell in the held-out split; in the other splits "
            + fr(b["metrics"]["all"]["saturated_refusal_rate"]) + " were refused.")]
    fp = (st or {}).get("splits", {}).get("held_out", {}).get("false_positive_pairs", [])
    if fp:
        dr = [100 * abs(x["flux_ratio"] - 1) for x in fp]
        sg = [abs(x["significance"]) for x in fp]
        out.append(f"The false alarms are {min(dr):.1f}–{max(dr):.1f}% changes at {min(sg):.1f}–{max(sg):.1f}σ, "
                   "the size of the calibration systematic.")
    if sec:
        out.append(
                   f"<i>Historical secondary check, not the benchmark rule:</i> with the retired 12.5% field-star floor of the first submission (not a current value) "
                   f"field stars, {len(sec.get('stable_objects_flagged', []))} stable stars are flagged and "
                   f"{len(sec.get('variable_objects_detected', []))} of {len(sec.get('variable_objects_with_pairs', []))} variables are still detected.")
    nb = len(b.get("blocked", []))
    if nb:
        out.append(f"{nb} objects are blocked by IRSA errors (HTTP 503 or DNS failures, each logged with URL and time) and are not counted.")
    return ("<p class='small'>" + " ".join(out) +
            f" (<a href='{REPO}/blob/main/submission/benchmark/results.json'>results.json</a>, "
            f"<a href='{REPO}/blob/main/submission/benchmark/stats.json'>stats.json</a>)</p>")

def epsf_section() -> str:
    """EXPERIMENTAL second measurement (ePSF fit), read from epsf_check.json; empty if absent."""
    f = EVID / "epsf_check.json"
    if not f.exists():
        return ""
    d = json.loads(f.read_text())
    rw, wi = d["targets"]["rw_aur"], d["targets"]["wise0855"]
    dev = max(abs(r["ratio_epsf"] / r["ratio_aperture"] - 1) for r in rw["pairs"])
    sim = d["simulated_injection"]["summary"]
    # Same guard as the result cards: the text must match the evidence file.
    assert rw["agreement_counts"]["compatible"] == 8 and dev < 0.02, "ePSF card out of date"
    assert wi["claims_with_epsf"]["n_pairs_ge_5sigma_epsf"] == 0
    shutil.copy(ROOT / "report" / "figures" / "epsf_residuals.png", OUT / "img" / "epsf_residuals.png")
    return f"""
<section class='case'>
 <h2>Second measurement on the same pixels <small>(EXPERIMENTAL, not used for the results above)</small></h2>
 <p>The SPHEREx effective PSF stored in each cutout is fitted to the star's own pixels, with no reprojection.</p>
 <ul>
  <li><b>RW Aur</b>: {rw["agreement_counts"]["compatible"]}/{rw["n_pairs"]} pairs agree with the aperture ratios
   (largest difference {100 * dev:.1f}%); every pair still &ge;5&sigma;. Label: <b>{epsf_words(rw["label"])}</b>.</li>
  <li><b>WISE 0855</b>: too faint to compare ratios; no pair reaches 5&sigma; with the ePSF either
   (largest {wi["claims_with_epsf"]["max_abs_sig_epsf"]:.1f}&sigma;). Label: <b>{epsf_words(wi["label"])}</b>.</li>
  <li><b>Barnard's Star</b>: not fitted, no usable epoch. Label: <b>{epsf_words(d["targets"]["barnard"]["label"])}</b>.</li>
  <li>SIMULATED stars on {sim["n_noise_only"]} blank spots of real cutouts: error bars right to
   {100 * abs(sim["noise_only_pull_std"] - 1):.0f}%, {sim["noise_only_false_ge5"]} false &ge;5&sigma; detections.</li>
 </ul>
 <p class='small'>Limits: the fit leaves residuals at the core of bright stars (&chi;&sup2;<sub>&nu;</sub> 4&ndash;18), and both
 methods read the same photons; SIMULATED stars show their errors are only weakly correlated at S/N 10&ndash;50,
 and the agreement holds after that correction. Labels follow a fixed rule; they are not probabilities.</p>
 <p class='small'><b>Why &chi;&sup2; is high:</b> we checked normalisation, all 8 orientations, zone choice, background
 and pixel noise; they are fine. The causes are Gaia field stars at the box edge and extra real sky structure in the
 RW Aur field (fitting them takes the median from 7.4 to 3.2), plus a core mismatch we could not attribute. No fix
 moves the RW Aur ratios by more than 2%, so the ePSF stays an experimental cross-check.</p>
 <img src='img/epsf_residuals.png' alt='RW Aur data, ePSF model and residuals for two epochs' style='max-width:min(100%,720px)'>
</section>
"""


# Draw the stability grid as an HTML table, one row per claim and one column per setting.
def heatmap(rob: dict, settings: dict, show_ratio: bool = True) -> str:
    claims = rob.get("claims", [])
    if not claims:
        return "<p class='muted'>No stability grid: there is no valid pair to vary the settings on.</p>"
    first = claims[0]["claim"]
    cells = [c for c in rob["stability"] if c["mask"] == "as_flagged" and c["calibration"] == "none"]
    rows = []
    for r in settings["apertures_px"]:
        tds = []
        for an in settings["annuli_px"]:
            c = next((c for c in cells if c["r_ap"] == r and c["annulus"] == list(an)), None)
            ok = c and c["claim_holds"] and c["claim_holds"].get(first)
            cls = "na" if not c or c["claim_holds"] is None else ("ok" if ok else "no")
            if not c:
                txt = "–"
            elif show_ratio:
                txt = f"×{c['strongest_ratio']:.2f}<br><small>{c['max_abs_sig']:.1f}σ</small>"
            else:
                txt = f"{c['max_abs_sig']:.1f}σ"
            tds.append(f"<td class='{cls}'>{txt}</td>")
        rows.append(f"<tr><th>{r}{' (used)' if r == 2 else ''}</th>{''.join(tds)}</tr>")
    head = "".join(f"<th>{a[0]}–{a[1]}</th>" for a in settings["annuli_px"])
    lis = "".join(f"<li><b class='lab {esc(c['verdict'])}'>{esc(c['verdict'])}</b> {esc(typo(c['claim']))} "
                  f"<span class='muted'>({c['n_holding']}/{c['n_checks']} checks)</span></li>" for c in claims)
    return (f"<ul class='claims'>{lis}</ul><table class='heat'><tr><th>aperture px \\ sky annulus px</th>{head}</tr>"
            f"{''.join(rows)}</table><p class='muted'>Cells test “{esc(typo(first))}”: green holds, red fails, grey = "
            f"some pair not measurable. Value: {'strongest ratio and ' if show_ratio else ''}largest formal |σ| (no "
            f"calibration floor). Labels follow a fixed rule "
            f"(robust = all checks, sensitive = at least half); they are not probabilities.</p>")


# Draw the table of epoch pairs with their significance, with and without the calibration floor.
def pair_table(d: dict, rob: dict) -> str:
    sys_sig = {(p["a"], p["b"]): (p.get("sig_with_floor_central"), p.get("sig_with_floor_conservative")) for p in rob.get("pairs", [])}
    date = {e["obs_id"]: e["date_obs"][:10] for e in d["epochs"]}
    rows = []
    for c in sorted(d["comparisons"], key=lambda c: -abs(c["significance"])):
        s2, s3 = sys_sig.get((c["a"], c["b"]), (None, None))
        cs = c["control_star"]["ratio"] if c["control_star"] else None
        sa, sb = (c[k]["flux"] / c[k]["flux_err"] for k in ("flux_a", "flux_b"))
        # A ratio of two fluxes measured at S/N < 5 is dominated by noise (×0.5 or ×2.9 for a constant
        # source), so we don't show it; the significance is the meaningful number there.
        ratio = f"×{c['flux_ratio']:.2f}" if min(sa, sb) >= 5 else "<span class='muted'>n/a (S/N&lt;5)</span>"
        rows.append(f"<tr><td>{date[c['a']]} → {date[c['b']]}</td><td>{c['lambda_a_um']:.3f}/{c['lambda_b_um']:.3f}</td>"
                    f"<td>{sa:.0f} / {sb:.0f}</td><td>{ratio}</td><td>{c['significance']:+.1f}</td>"
                    f"<td>{'' if s2 is None else f'{s2:+.1f}'}</td><td>{'' if s3 is None else f'{s3:+.1f}'}</td><td>{'' if cs is None else f'×{cs:.2f}'}</td></tr>")
    return ("<div class='scroll'><table class='pairs'><tr><th>dates (a → b)</th><th>λ µm</th><th>S/N a / b</th><th>flux ratio</th>"
            "<th>σ formal</th><th>σ, central floor 2.3% (0.025 mag)*</th><th>σ, conservative floor 10.0% (0.10 mag)*</th><th>control star</th></tr>" + "".join(rows) + "</table></div><p class='muted'>* Formal error plus the control-star calibration floor (central 2.3% (0.025 mag), conservative 10.0% (0.10 mag); N=6 control ratios, poorly constrained); blank where the pair has no usable flux. "
            "Blank control star: none passed the "
            "criteria in that pair.</p>")


def irsa_tools_section() -> str:
    """HIPPARCHUS against IRSA's Source Discovery Tool and MOST, read from irsa_tools_check.json."""
    d = json.loads((EVID / "irsa_tools_check.json").read_text())
    for f in ("irsa_tools_photometry.png", "irsa_tools_most.png"):
        shutil.copy(ROOT / "report" / "figures" / f, OUT / "img" / f)
    s = d["source_discovery_tool"]["rw_aur"]["summary"]["flux_ratio_sdt_r2_omegafixed_over_ours"]
    m = d["most"]["match"]
    # We fail the build if IRSA's tools ever stop agreeing with the published numbers.
    assert abs(s["median"] - 1) < 0.01 and m["only_most"] == []
    # The sentence below says what the 2 extra exposures are: the same exposure on two detectors, each marked off_edge by our check and not measured.
    assert len(m["only_ours"]) == 2 and len({e["obs_id"] for e in m["only_ours"]}) == 1 and all(e["our_quality_issues"] == ["off_edge"] and not e["we_measured_it"] for e in m["only_ours"])
    assert m["n_both"] == m["n_most"] == 36 and m["n_ours"] == 38 and m["n_both_with_our_measurement"] == 31
    return f"""<section class='case'>
 <h2>Same answer as IRSA's own tools</h2>
 <p>We ran IRSA's <b>Source Discovery Tool</b>, unmodified, on exactly our exposures. For RW Aur at the same aperture
 its fluxes are {s['median']:.4f} × ours (scatter {100 * s['robust_sigma']:.1f}%, n = {s['n']}), and it calls the same
 8 pairs changed. For WISE 0855 it agrees that no pair changed. The ~1% difference in the RW Aur ratios comes from
 our reprojection of the second image, not from calibration.</p>
 <p>IRSA's <b>Moving Object Search Tool</b> lists {m['n_most']} Kleopatra images, all among the {m['n_ours']} exposures of our blind search, and
 {m['n_both_with_our_measurement']} of those {m['n_most']} carry our own measurement. The other {len(m['only_ours'])} exposures (one exposure on two detectors) are not on IRSA's list:
 our quality check marked them off_edge, because the asteroid's position is too close to the edge of the detector for our aperture, so we did not measure them.
 Its positions differ from our measured ones by 0.33″ (median), far below the 6.15″ pixel.</p>
 <p>Not run: the SPHEREx Spectrophotometry Tool, which exists only inside IRSA's web interface.
 <a href='{REPO}/blob/main/submission/evidence/irsa_tools_check.json'>Evidence</a></p>
 <img src='img/irsa_tools_photometry.png' alt='IRSA Source Discovery Tool fluxes and ratios against HIPPARCHUS' style='width:100%;max-width:1000px'>
 <img src='img/irsa_tools_most.png' alt='MOST image list and positions for Kleopatra against our measurements' style='width:100%;max-width:900px'>
</section>"""

def compat_section() -> str:
    """Pair rule against spectral overlap, and the compatibility graph, read from compat_check.json."""
    d = json.loads((EVID / "compat_check.json").read_text())
    shutil.copy(ROOT / "report" / "figures" / "compat_graph.png", OUT / "img" / "compat_graph.png")
    t = d["targets"]
    # We fail the build if the graph stops giving back the published pairs.
    assert t["rw_aur"]["graph_summary"]["n_edges"] == 8 and t["wise0855"]["graph_summary"]["n_edges"] == 27
    hi = sum(t[k]["of_which_overlap_ge"]["0.7"][s] for k in t for s in ("gaussian", "tophat"))
    assert hi == 0
    return f"""<section class='case'>
 <h2>Does the pairing rule keep the right pairs?</h2>
 <p>We pair two exposures only if the star's wavelength differs by at most half a channel. In light collected, that is
 the same as asking the two exposures to share at least half of one channel's response (top-hat model; 55.6% for a
 Gaussian channel). Over all {sum(t[k]['graph_summary']['n_pairs'] for k in t):,} pairs of the three targets the rule and the
 overlap test agree exactly. No usable pair we refused for wavelength reaches 70% overlap, so the rule does not throw
 away pairs that see clearly the same light.</p>
 <p>The compatibility graph below keeps every epoch and every pair: rebuilt from the epoch records alone it gives back
 the published 8 (RW Aur) and 27 (WISE 0855) pairs and every refusal count.
 <a href='{REPO}/blob/main/submission/evidence/compat_check.json'>Evidence</a></p>
 <img src='img/compat_graph.png' alt='Compatibility graphs of RW Aur and WISE 0855: epochs by time and wavelength, lines for compared pairs' style='width:100%;max-width:1000px'>
</section>"""

def wavecal_section() -> str:
    """Side-by-side wavelength audit, read from wavecal_check.json (production numbers unchanged)."""
    d = json.loads((EVID / "wavecal_check.json").read_text())
    names = {"rw_aur": "RW Aur", "wise0855": "WISE 0855", "barnard": "Barnard's Star"}
    rows = ""
    for tid, name in names.items():
        c = d["conclusions"][tid]
        pr, ca = c["production"], c["calibrated"]
        sig = lambda x: f'{x["max_abs_sig"]:.2f}σ' if x["max_abs_sig"] is not None else "—"
        rows += (f"<tr><td>{name}</td><td>{pr['n_valid_pairs']} · {sig(pr)}</td><td>{ca['n_valid_pairs']} · {sig(ca)}</td>"
                 f"<td>{len(d['targets'][tid]['changed_pairs_production_vs_calibrated'])}</td></tr>")
    # We fail the build if the audit ever contradicts a published headline, so the page cannot hide it.
    assert d["conclusions"]["rw_aur"]["calibrated"]["n_valid_pairs"] == 8
    assert d["conclusions"]["wise0855"]["calibrated"]["max_abs_sig"] < 5
    return f"""<section class='case'>
 <h2>Wavelength audit against the official calibration</h2>
 <p>We compared the wavelength our pipeline reads at each star with the official SPHEREx <code>CWAVE</code>/<code>CBAND</code>
 maps ({esc(d['calibration_product']['version'])}). The audit found a real issue: astropy applies the image's distortion
 terms to the wavelength lookup too, shifting it by up to ~18 nm on WISE 0855. Re-running every pair with the calibrated
 wavelengths:</p>
 <table><thead><tr><th>Target</th><th>Published: pairs · largest |σ|</th><th>Calibrated: pairs · largest |σ|</th><th>Pairs that change</th></tr></thead>
 <tbody>{rows}</tbody></table>
 <p><b>No published conclusion changes.</b> We keep the published numbers for reproducibility and say so here.</p>
 <p><b>Cause, proven on 280 cutouts:</b> the SIP keywords belong to the sky (RA/Dec) solution, but astropy also attaches
 them to the wavelength lookup table, which is then read 3–71 pixels away from the star. With SIP removed, the table
 agrees with the official maps to under 1 nm (median), as IRSA's own tutorials recommend. The pipeline now offers a
 <code>cwave</code> mode that reads the official <code>CWAVE</code>/<code>CBAND</code> maps; the legacy mode stays for
 reproducibility. The same audit
 confirmed the ePSF zone layouts (21×21; detector 3: 11×41). <a href='{REPO}/blob/main/submission/evidence/wavecal_check.json'>Evidence</a></p>
</section>"""

def n(x) -> str:
    """Thousands separator, as the page prints counts."""
    return f"{x:,}"


def m2(x: float) -> str:
    """Two decimals with a true minus sign, as the page prints signed values."""
    return f"{x:.2f}".replace("-", "−")


@_lazy
def wrong_section() -> str:
    """"How we can be wrong": the same rows as the app page (frontend/src/howWrong.json, numbers from the claims registry), as stacked cards."""
    d = json.loads((ROOT / "frontend" / "src" / "howWrong.json").read_text())
    labels = (("why", "Why it happens"), ("type", "Type"), ("now", "What we do now"), ("next", "What is next"))
    rows = "".join(
        f"<li class='wrow'><h3>{esc(r['problem'])}</h3>" + "".join(f"<p><b>{l}:</b> {esc(r[k])}</p>" for k, l in labels)
        + f"<p><b>Evidence:</b> <a href='{_blob(r['evidence'])}'>{esc(r['evidence'].split('/')[-1])}</a></p></li>" for r in d["rows"])
    bh = d["bh"]
    ceiling = ("<p class='small'><b>The significance has a ceiling that depends on the order of the two exposures.</b> The score is "
               "S = (R &minus; 1) / &radic;(&sigma;<sub>R</sub><sup>2</sup> + (f&middot;R)<sup>2</sup>), so it can never exceed |R &minus; 1| / (f&middot;R), "
               "however good the data are. With f = 0.10 a &times;2 change reaches at most 5&sigma; and a &times;&frac12; change at most 10&sigma;. "
               "The same pair of measurements can therefore score differently when the exposures swap places. This changes no published verdict.</p>")
    return (f"<section id='wrong' class='case' aria-labelledby='wrong-h'><h2 id='wrong-h'>{esc(d['title'])}</h2><p>{esc(d['intro'])}</p>"
            f"<ul class='wlist'>{rows}</ul>{ceiling}"
            f"<p class='small'>Secondary check (Benjamini&ndash;Hochberg, q = 0.05, pre-registered for round 2; the main verdict is unchanged): "
            f"RW Aur, {esc(bh['rw_aur'])}; WISE 0855, {esc(bh['wise0855'])}; Barnard's Star, {esc(bh['barnard'])}.</p></section>")


def verdicts_section() -> str:
    """One verdict per target, read from target_verdicts.json and the evidence files it names."""
    v = json.loads((EVID / "target_verdicts.json").read_text())["targets"]
    by = {t["id"]: t for t in v}
    rw, wise, barn, eps, rdra = (by[k] for k in ("rw_aur", "wise0855", "barnard", "eps_ind_b", "r_dra"))
    pm = json.loads((EVID / "proper_motion.json").read_text())["targets"]["eps_ind_b"]
    link = lambda f: f"<a href='{REPO}/blob/main/submission/evidence/{f}'>evidence</a>"  # noqa: E731

    # Count the epoch pairs the target's run refused to compare.
    def refused(t):
        k = t["numbers"]
        return n(k["n_epochs"] * (k["n_epochs"] - 1) // 2 - k["n_comparisons"]), n(k["n_epochs"] * (k["n_epochs"] - 1) // 2)

    from hipparchus import claims
    cl = {x["id"]: x["display"] for x in claims.build()["claims"]}
    rr, rt = refused(rw)
    rn, wn, bn = rw["numbers"], wise["numbers"], barn["numbers"]
    assert rn["n_changed"] == rn["n_comparisons"] and wn["n_changed"] == 0 and bn["n_usable"] == 0
    assert eps["verdict"] == "not measurable" and rdra["numbers"]["forced_photometry_usable"] == 0
    en = eps["numbers"]
    fit, pub = pm["fit"], pm["published"]
    rows = [
        ("RW Aurigae", "likely changed, not confirmed", f"{rn['n_changed']} of {rn['n_comparisons']} valid pairs differ, up to ×{rn['max_flux_ratio']:.2f} over {cl['rw_aur.dt_days']} days "
         f"({rn['max_abs_significance']:.0f}σ formal); {rr} of {rt} pairs refused. A comparison star in the same two photos differs by about {cl['rw_aur.control_deviation']} ± {cl['rw_aur.control_error']} (outside the central floor the rule checks it against, but only about 1.4σ from no change), so a calibration shift cannot be ruled out and the change is likely, not confirmed. {link('rw_aur_spherex-d1.json')}"),
        ("WISE 0855", wise["verdict"], f"largest {wn['max_abs_significance']:.2f}σ in {wn['n_comparisons']} pairs; too faint to prove it is "
         f"constant. {link('wise0855_spherex-d6.json')}"),
        ("Barnard's Star", barn["verdict"], f"0 of {bn['n_epochs']} epochs usable, flagged pixels on the star in all {bn['n_epochs']}. "
         f"{link('barnard_spherex-d6.json')}"),
        ("Epsilon Indi B", "not measurable (brightness, stored evidence); a live run shows \"Not confirmed\" (it passes the central 2.3% (0.025 mag) floor but not the cautious 10.0% (0.10 mag) one)",
         f"no valid pair in the stored evidence; motion measured two ways, both EXPERIMENTAL and not blind (see the proper-motion table "
         f"below): Bayes-script free fit ({m2(en['mu_fit_arcsec_per_yr']['E'])}, {m2(en['mu_fit_arcsec_per_yr']['N'])}) ± "
         f"{en['mu_err_arcsec_per_yr']:.2f} arcsec/yr, centroid fit ({m2(fit['mu_E_arcsec_yr'])}, {m2(fit['mu_N_arcsec_yr'])}) ± "
         f"{fit['mu_E_err']:.2f}, against Gaia DR3 / SIMBAD ({m2(en['mu_simbad_arcsec_per_yr'][0])}, {m2(en['mu_simbad_arcsec_per_yr'][1])}). "
         f"{link('eps_ind_b_bayes_factor.json')} A live run applies the same display rule as for every star: a pair that passes the central 2.3% (0.025 mag) floor but not the cautious 10.0% (0.10 mag) one shows \"Not confirmed\", never \"Changed\"."),
        ("R Draconis", rdra["verdict"], f"all {rdra['numbers']['forced_photometry_cutouts']} stored cutouts fail the quality loader, so it "
         f"stays an abstention. {link('forced_photometry_gaia.json')} {RDRA_NUMBERS}"),
    ]
    body = "".join(f"<tr><td>{html.escape(a, quote=False)}</td><td>{esc(b)}</td><td>{c}</td></tr>" for a, b, c in rows)
    return (f"<section id='verdicts' class='case' aria-label='Verdict per target'><h2>One verdict per target</h2><table><thead><tr>"
            f"<th>Target</th><th>Verdict</th><th>Why</th></tr></thead><tbody>{body}</tbody></table><p class='muted'>Computed from stored "
            f"evidence only; see <code>submission/evidence/target_verdicts.json</code>.</p></section>")


@_lazy
def objectives_section() -> str:
    """The Challenge objectives table, read from judge_content.json."""
    text = details_text()
    block = text.split("## Challenge objectives", 1)[1].split("\n## ", 1)[0]
    lines = [ln for ln in block.splitlines() if ln.startswith("|") and not ln.startswith("|---")]
    rows = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in lines]
    head, body = rows[0], rows[1:]

    # Turn markdown links in one table cell into HTML links, pointing repository paths at the repository.
    def cell(c: str) -> str:
        out, last = "", 0
        for m in re.finditer(r"\[`?([^\]`]+)`?\]\(([^)]+)\)", c):
            href = m.group(2) if m.group(2).startswith("http") else _blob(m.group(2))
            out += esc(c[last:m.start()]) + f"<a href='{href}'>{esc(m.group(1))}</a>"
            last = m.end()
        return out + esc(c[last:])

    th = "".join(f"<th>{esc(c)}</th>" for c in head)
    tb = "".join("<tr>" + "".join(f"<td>{cell(c)}</td>" for c in r) + "</tr>" for r in body)
    return ("<section id='objectives' class='case' aria-label='Challenge objectives'><h2>Challenge objectives</h2>"
            "<p>How each objective of the SPHEREx moving-object challenge is met, where to find it in the app, and the evidence file. \"Partly\" and \"Not done\" are stated plainly. Same table as the README.</p>"
            f"<table><thead><tr>{th}</tr></thead><tbody>{tb}</tbody></table></section>")


def future_section(text: str) -> str:
    """The "Future work" section (intro, ### group titles, bullets with their *What / Why / What it gives* lines), word for word."""
    block = text.split("## Future work", 1)[1].split("\n## ", 1)[0]
    mark = lambda s: re.sub(r"(?<![*\w])\*([^*\n]+?)\*(?![*\w])", r"<i>\1</i>", re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", esc(s)))  # noqa: E731
    out, items = "", []
    # Close the list being collected and append it to the output.
    def flush():
        nonlocal out, items
        if items:
            out += "<ul>" + "".join("<li>" + "<br>".join(mark(x) for x in item) + "</li>" for item in items) + "</ul>"
            items = []
    for ln in block.strip().splitlines():
        if ln.startswith("- "):
            items.append([ln[2:]])
        elif ln.startswith("  ") and ln.strip() and items:
            items[-1].append(ln.strip())
        elif ln.strip():
            flush()
            out += (f"<h3>{esc(ln[4:].strip())}</h3>" if ln.startswith("### ") else f"<p>{mark(ln)}</p>")
    flush()
    return f"<section id='future' class='case' aria-label='Future work'><h2>Future work</h2>{out}</section>"


@_lazy
def validation_section() -> str:
    """The validation evidence table, pilot use and future work, read from judge_content.json."""
    text = details_text()
    block = text.split("## Validation evidence table", 1)[1].split("\n## ", 1)[0]
    rows = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in block.splitlines() if ln.startswith("|") and not ln.startswith("|---")]
    head, body = rows[0], rows[1:]
    pilot = text.split("## Pilot use, review and community impact", 1)[1].split("\n## ", 1)[0]
    intro = ""
    for chunk in (c.strip() for c in pilot.split("\n\n")):
        if chunk.startswith("### "):
            intro += f"<h3>{esc(chunk[4:])}</h3>"
        elif chunk:
            m = re.search(r"\[([^\]]+)\]\(docs/([^)]+)\)", chunk)
            if m:
                a, b = chunk[:m.start()], chunk[m.end():]
                intro += f"<p>{esc(a)}<a href='{_blob('docs/' + m.group(2))}'>{esc(m.group(1))}</a>{esc(b)}</p>"
            else:
                intro += f"<p>{esc(chunk)}</p>"
    th = "".join(f"<th>{esc(c)}</th>" for c in head)
    tb = "".join("<tr>" + "".join(f"<td>{esc(c)}</td>" for c in r) + "</tr>" for r in body)
    return (f"<section id='pilot' class='case' aria-label='Pilot use, review and community impact'><h2>Pilot use, review and community impact</h2>"
            f"{intro}</section>"
            f"{future_section(text)}"
            f"<section id='validation' class='case' aria-label='Validation evidence'><h2>Validation evidence <small>(EXPERIMENTAL, our own measurements)</small></h2><table><thead><tr>{th}</tr></thead><tbody>{tb}</tbody></table>"
            f"<p class='muted'>Small samples. Full cards with question, method, result, why and what it means: <a href='{_blob('docs/VALIDATION.md')}'>VALIDATION.md</a>.</p></section>")


@_lazy
def false_colour_section() -> str:
    """The three-colour RW Aur image and what it shows, from false_colour.json."""
    f = json.loads((EVID / "false_colour.json").read_text())
    ch, rg = f["channels"], {r["channel"]: r for r in f["ranges_um"]}
    um = lambda c: f"{rg[c]['lo']:.2f} to {rg[c]['hi']:.2f}"  # noqa: E731
    dash = lambda c: f"{rg[c]['lo']:.2f}–{rg[c]['hi']:.2f}"  # noqa: E731
    nb, ng, nr = (ch[c]["n_epochs"] for c in ("blue", "green", "red"))
    alt = (f"False-colour image of RW Aurigae: blue is {um('blue')} micrometres from {nb} epochs, green is {um('green')} "
           f"from {ng}, red is {um('red')} from {nr}. The star is white at the centre.")
    return (f"<section id='false-colour' class='case' aria-label='False-colour image of RW Aurigae'><h2>RW Aurigae in three colours</h2>\n"
            f"<div class='grid'><figure><img src='img/false_colour_rw_aur.png' alt='{esc(alt)}'></figure>\n"
            f"<div><p>Blue is {dash('blue')} µm ({nb} stored epochs), green {dash('green')} µm ({ng}), red {dash('red')} µm ({nr}); only "
            f"epochs that pass the quality checks are used, averaged with inverse-variance weights on one sky grid and shown with one shared "
            f"stretch.</p>\n<p class='muted'>Display only, not a calibrated colour: RW Aur is a variable star, so each channel mixes wavelength "
            f"and time. Ranges, epoch ids and the stretch are in <code>submission/evidence/false_colour.json</code>.</p></div></div></section>")


@_lazy
def blind_test_section() -> str:
    """The pre-registered blind test, shown whatever the outcome: score, refusals and the per-target table."""
    from hipparchus import claims
    d = json.loads((EVID / "blind_test.json").read_text())
    c = {x["id"]: x["display"] for x in claims.build()["claims"] if x["id"].startswith("blind.")}
    rows = []
    for t in d["targets"]:
        sig = "" if t["max_abs_significance"] is None else f"{t['max_abs_significance']:.1f}"
        rows.append(f"<tr><td>{'variable' if t['class'] == 'known_variable' else 'unflagged'}</td><td><code>{t['gaia_source_id']}</code></td>"
                    f"<td>{t['phot_rp_mean_mag']:.1f}</td><td>{t['n_valid_pairs']}</td><td>{esc(t['outcome'])}</td><td>{sig}</td>"
                    f"<td>{esc(str(t['outcome_central_floor'] or '-'))}</td></tr>")
    return ("<section class='case' id='blind-test'><h2>Blind test (pre-registered, real data): it did not pass</h2>"
            "<p class='small'><b>REAL data, pre-registered, not the protected held-out set.</b> The rule and the pass criteria were committed "
            "before any target was drawn; the SHA-256 of the 20-target list was committed before any download "
            f"(<code>{esc(d['target_list']['sha256'][:16])}…</code>). The unchanged pipeline was run once. This order rests on our local record: "
            "the list and the result were first pushed to the public repository together. Details: "
            f"<a href='{_blob('docs/BLIND_TEST_PREREGISTRATION.md')}'>pre-registration</a>.</p>"
            "<ul class='small'>"
            f"<li><b>S1, variables: inconclusive.</b> Variables with a valid pair flagged as changed: {c['blind.var_detected']}. "
            f"Variables refused: {c['blind.var_refused']} (mostly saturated bright red giants). At least 5 with a valid pair were needed.</li>"
            f"<li><b>S2, unflagged stars: not met.</b> Flagged without a floor: {c['blind.stable_flagged']} (at most 25% allowed). "
            f"Refused: {c['blind.stable_refused']}.</li>"
            f"<li><b>With the calibration floor</b> (secondary): flagged {c['blind.stable_floor_flagged']}. The three flagged stars had 12 to 24σ before the floor.</li>"
            f"<li><b>Overall: failed as pre-registered.</b> Small sample; controls from one sky patch; for a second, pre-registered round <a href='{_blob('docs/PREREGISTRATION_BLIND_TEST_FINAL.md#deviations')}'>its target list has been drawn once</a>, but the draw script did not follow the registered control rule (3 controls in one sky patch), so nothing has been downloaded or measured and there is no result.</li></ul>"
            "<table class='small'><tr><th>Class</th><th>Gaia DR3 source_id</th><th>RP mag</th><th>Valid pairs</th><th>Outcome</th><th>Max σ</th><th>Central floor</th></tr>"
            + "".join(rows) + "</table></section>")


def lessons_section() -> str:
    """What the calibration fields, the deep fields and Gaia DR4 showed after the blind test (all numbers from the claims registry)."""
    from hipparchus import claims
    c = {x["id"]: x["display"] for x in claims.build()["claims"] if x["id"].split(".")[0] in ("calib", "deep", "rwaur", "multi")}
    return ("<section class='case' id='lessons'><h2>Calibration round (not blind): lessons after the blind test</h2>"
            "<p class='small'><b>REAL data, not blind; the steps are SIMULATED.</b> Labels are Gaia DR3 stable stars.</p><ul class='small'>"
            f"<li><b>The 2.3% (0.025 mag) central floor holds on 4 other fields.</b> It was set on RW Aur only. It flagged {c['calib.central_false']} Gaia-stable stars as changed and recovered {c['calib.central_x2']} SIMULATED ×2 steps.</li>"
            f"<li><b>The experimental ensemble-v2.1 verdict does not beat the floor.</b> It called {c['calib.v2_false']} stable stars changed, recovered {c['calib.v2_x2']} SIMULATED ×2 steps and refused {c['calib.v2_refused']} stars. It stays EXPERIMENTAL.</li>"
            f"<li><b>A sensitivity limit.</b> With 4 to 5 same-wavelength epochs per star, changes below about ×1.5 are not reliably detectable by any of these verdicts; the central floor recovered {c['calib.central_x15']} SIMULATED ×1.5 steps.</li>"
            f"<li><b>Deep fields give more epochs, not a better floor.</b> {c['deep.epochs'].capitalize()} per star at the deep-field position SEP-2 (4 or 5 elsewhere), but the central floor flagged {c['deep.central_false']} stable stars there. Not shown to hold; the position is crowded.</li>"
            f"<li><b>RW Aur in Gaia DR4 agrees:</b> {c['rwaur.dr4']} bright Gaia sources flagged variable, both classified YSO. DR4 epochs (2014 to 2020) predate SPHEREx, so this shows that the star is strongly variable, not that the SPHEREx change is real.</li>"
            f"<li><b>More epochs need a multiplicity correction.</b> On the deep-field stars, random subsets of 3 to 12 epochs (3 to 66 pairs) give a central-floor false-change rate of {c['multi.any_pair_rate']}. A Benjamini-Hochberg step at q = 0.05 flags {c['multi.bh_q05_rate']} of the same stars with 66 pairs (more liberal than the 5&sigma; rule, so not a correction); at the 5&sigma; tail probability it flags {c['multi.bh_5sigma_rate']}. Round 2 reports both as secondary verdicts; no threshold changed. The three cases are not affected: RW Aur has 8 valid pairs, Barnard's Star 0 (refused) and WISE 0855 27.</li>"
            "</ul></section>")


def who_helps_section() -> str:
    """Who the pair rule helps, with every count read from the baseline and refused-pair evidence."""
    nb = json.loads((EVID / "naive_baseline.json").read_text())
    px = json.loads((EVID / "naive_baseline_pixels.json").read_text())
    rw, wise = nb["targets"]["rw_aur"], nb["targets"]["wise0855"]
    rwn, rwr = rw["naive_on_clean_epochs"], rw["rule"]
    tp = px["targets"]
    pairs = sum(t["pairs"] for t in tp)
    det = sum(t["naive"]["detections"] for t in tp)
    det_ref = sum(t["naive_detections_on_refused_pairs"] for t in tp)
    refused = sum(t["pipeline"]["refused"] for t in tp)
    assert wise["naive_on_clean_epochs"]["naive_changes"] == 0
    ev = lambda f: f"<a href='{REPO}/blob/main/submission/evidence/{f}'>{f}</a>"  # noqa: E731
    return f"""<section class='case'>
 <h2>Who this helps</h2>
 <ul>
  <li><b>SPHEREx researchers:</b> for RW Aur, {n(rwr['refused'])} of {n(rwr['pairs'])} possible epoch pairs were refused, {n(rwr['refused_by_reason']['wavelength_mismatch'])} of them because the exposures sampled different wavelengths, so they cannot appear as false variability.</li>
  <li><b>Measured against plain differencing:</b> on the {rw['usable_epochs']} clean RW Aur epochs, differencing with no pair rule calls {rwn['naive_changes']} of {rwn['clean_pairs']} pairs a change at {nb['sigma']:.0f}σ, including {rwn['naive_changes_within_same_visit']} of the {rwn['same_visit_pairs']} pairs taken minutes apart in the same visit (up to {rwn['largest_same_visit_refused_sigma']:.0f}σ), where only the wavelength differs. The rule keeps {rwr['comparisons']} wavelength-matched pairs. On faint WISE 0855 plain differencing raises no false alarm. ({ev('naive_baseline.json')})</li>
  <li><b>On the cutout pixels themselves:</b> plain differencing (no flags, no wavelength rule) of all {n(pairs)} pairs of the three stars gives {n(det)} detections at 5σ, and {n(det_ref)} of them fall on pairs the rule refused. We call those detections unreliable, not false: a refused pair cannot show whether the star changed. The pairs share exposures, so they are not independent. ({ev('naive_baseline_pixels.json')})</li>
  <li><b>Refused-pair catalogue:</b> all {n(refused)} refused pairs of the three stars with their reason codes, as <a href='{REPO}/blob/main/submission/evidence/refused_pairs.csv'>CSV</a> or <a href='{REPO}/blob/main/submission/evidence/refused_pairs.vot'>VOTable</a> (for TOPCAT).</li>
  <li><b>Follow-up teams:</b> they learn whether a comparison is valid before spending telescope time, with the reason for each refusal.</li>
  <li><b>Educators and amateurs:</b> Judge Mode, the offline demo and the notebooks show each step on real data.</li>
  <li><b>Other missions with linear variable filters:</b> the pair rule could be adapted; we have only tested it on SPHEREx.</li>
 </ul>
</section>
"""


@_lazy
def own_target_section() -> str:
    """A short pointer to the README guide, with the one call that needs no data."""
    return f"""<section class='case' id='own-target'>
 <h2>Check your own target in 5 minutes</h2>
 <p>Build the SYNTHETIC offline demonstration (generated pixels, not SPHEREx data, not evidence) to see the whole journey without a network,
 then ask the pair rule about two of your own exposures with <code>check_pair(a, b)</code>: it answers comparison, null test or refused, and
 gives the reason for every refusal.</p>
 <p><a href='{_blob('docs/DETAILS.md#check-your-own-target-in-5-minutes')}'>Step-by-step guide</a></p>
</section>
"""


def challenge_section() -> str:
    """Challenge requirement -> what HIPPARCHUS does -> evidence. Rows are read from frontend/src/challenge.ts, the same source as the app and the README."""
    ts = (ROOT / "frontend" / "src" / "challenge.ts").read_text()
    url = re.search(r'CHALLENGE_URL = "([^"]+)"', ts).group(1)
    rows = re.findall(r'objective: "([^"]+)",\s*feature: "([^"]+)",\s*evidence: \{ label: "([^"]+)", href: EV \+ "([^"]+)"', ts)
    assert len(rows) == 6, rows
    body = "".join(f"<tr><th scope='row'>{esc(o)}</th><td>{esc(f)}</td><td><a href='{REPO}/blob/main/submission/evidence/{esc(h)}'>{esc(l)}</a></td></tr>" for o, f, l, h in rows)
    return (f"<section id='challenge' class='case' aria-label='Challenge requirements and where HIPPARCHUS answers them'><h2>The challenge, requirement by requirement</h2>\n"
            f" <p class='small'>The left column is our paraphrase of what the challenge asks, not a quotation. The official text is on the <a href='{url}'>challenge page</a>. "
            f"HIPPARCHUS has not found Planet X and does not claim to.</p>\n"
            f" <table><thead><tr><th scope='col'>The challenge asks (paraphrase)</th><th scope='col'>What HIPPARCHUS does</th><th scope='col'>Evidence</th></tr></thead><tbody>{body}</tbody></table></section>\n")


def checks_html(ans: dict, tid: str = "") -> str:
    """The per-target "Why not?" picture, from the same server answer the app shows (GET /analysis/{id}/checks)."""
    marks = {"passed": ("✓", "PASSED"), "refused": ("✕", "REFUSED"), "caution": ("!", "PARTLY"), "na": ("–", "NOT AVAILABLE")}
    items = []
    for r in ans["rows"]:
        mk, word = marks[r["state"]]
        pct = None if r["fraction"] is None else round(100 * min(1.0, max(0.0, r["fraction"])))
        bar = "" if pct is None else f"<div class='check-bar' role='img' aria-label='{pct}% of the pairs or exposures pass this check'><span style='width:{pct}%'></span></div>"
        items.append(f"<li class='check check-{r['state']}' id='check-{esc(tid)}-{esc(r['id'])}'><span class='check-mark' aria-hidden='true'>{mk}</span><div class='check-body'>"
                     f"<div class='check-head'><b>{esc(r['title'])}</b> <span class='chip chip-{r['state']}'>{word}</span></div>{bar}"
                     f"<div class='check-value'><code>{esc(r['value'])}</code></div><div class='check-why'>{esc(r['why'])}</div></div></li>")
    return f"<p class='small'>{esc(ans['headline'])}</p><ul class='check-list'>{''.join(items)}</ul><p class='muted'>{esc(ans['label'])}</p>"


@_lazy
def planet_x_paragraph() -> str:
    """The Planet X feasibility paragraph and figure, from the injection-recovery evidence."""
    inj = json.loads((EVID / "injection_recovery_real_cutouts.json").read_text())["data"]["injection_real"]
    ks = sorted(inj, key=float)
    comp = [inj[k]["completeness_snr3"] for k in ks]
    half = next(float(ks[i - 1]) + (0.5 - comp[i - 1]) / (comp[i] - comp[i - 1]) * (float(ks[i]) - float(ks[i - 1]))
                for i in range(1, len(ks)) if comp[i] >= 0.5)
    always = next(k for k in ks if all(inj[j]["completeness_snr3"] == 1.0 for j in ks if float(j) >= float(k)))
    assert f"{half:.1f}" == "3.8" and always == "10", (half, always)
    ss = json.loads((EVID / "shift_stack_real.json").read_text())
    k50 = [x["k50"] for g in ("U1", "U2") for x in ss["sets"][g]["recovery_by_speed_px_per_day"].values()]
    shuf = [ss["sets"][g]["false_positive_controls"]["shuffled"]["false_positives"]["6.0"][0] for g in ("U1", "U2")]
    nsh = [ss["sets"][g]["false_positive_controls"]["shuffled"]["n_searches"] for g in ("U1", "U2")]
    gate = ss["pair_check_gate"]
    from hipparchus import claims
    claim = {c["id"]: c["display"] for c in claims.build()["claims"] if c["id"].startswith("planetx.")}
    from hipparchus import distant_displacement
    lo, hi = distant_displacement.motion_range()["days_one_cutout_width"]
    b = gate["pair_baselines_days"]
    return (f" <p class='small'><img src='img/planet_x_detectability.png' alt='Simulated recovery against injected flux, and parallax motion "
            f"against distance' style='max-width:100%'><br><b>Planet X as a limit (SIMULATED, feasibility only).</b> On real cutouts a fake point "
            f"source is recovered at S/N &gt; 3 half of the time at about {half:.1f} times the local flux error and always from {always} times. "
            f"We give no magnitude limit, because no calibrated zero point exists (see the zero point result below). "
            f"{distant_displacement.motion_sentence()}</p>\n"
            f" <p class='small' data-testid='zero-point-result'>{zero_point_html()}</p>\n"
            f" <p class='small'><b>Shift-and-stack (EXPERIMENTAL, SIMULATED movers).</b> The {gate['accepted_pairs']} pairs the pair check accepts are "
            f"{min(b):.0f}–{max(b):.0f} days apart, but such a body has moved a whole 29-pixel cutout width after {lo} to {hi} days at the earliest, so no accepted pair can test those "
            f"rates. On two visit windows the pair check does not accept, half of the injected movers are recovered at {min(k50):.1f}–{max(k50):.1f} "
            f"single-frame flux errors. The false-alarm level is not controlled: time-shuffled real frames pass S/N 6 in {shuf[0]} of {nsh[0]} and "
            f"{shuf[1]} of {nsh[1]} searches, because the static residual of RW Aur stacks in any order. Recovery here is not a detection claim "
            f"(<a href='{REPO}/blob/main/submission/evidence/shift_stack_real.json'>shift_stack_real.json</a>).</p>\n"
            f" <p class='small'><b>In one sentence (SIMULATED, one field).</b> Fake movers injected into the real RW Aur cutouts at {claim['planetx.sim_motion']} pixels per day "
            f"(injected speeds, chosen to cover what a body at about 400 to 1000 AU could show) were recovered in at least half of the 20 injected tracks per cell from {claim['planetx.sim_half_recovery']} "
            f"times the single-frame flux error, and in every one of them from {claim['planetx.sim_full_recovery']} times (the range covers three speeds and two visit windows of "
            f"2.65 and 6.11 days). This describes the search code on simulated points; it is not a limit on the real sky, and the false-alarm level is not controlled.</p>\n")


def _light_images(page: str) -> str:
    """Keep the first screen light on a phone: video posters become 640 px WebP copies (the PNGs weigh 0.3-0.4 MB each and are fetched for every video),
    and every image outside the hero loads lazily. The PNG files stay where they are."""
    from PIL import Image

    # Replace one image reference with its WebP copy, converting the file when it exists.
    def webp(m):
        src = OUT / m.group(1)
        dst = src.with_suffix(".webp")
        if src.is_file():
            im = Image.open(src).convert("RGB")
            im.thumbnail((640, 640))
            im.save(dst, "WEBP", quality=80, method=6)
            return f"poster='{m.group(1)[:-4]}.webp'"
        return m.group(0)
    page = re.sub(r"poster='([^']+_poster\.png|img/film_poster\.png)'", webp, page)
    head, sep, body = page.partition("</header>")
    body = re.sub(r"<img (?![^>]*loading=)", "<img loading='lazy' decoding='async' ", body)
    return head + sep + body


@_lazy
def zero_point_html() -> str:
    """The zero point run sentence (hipparchus.zero_point_result), the same words as the README, with its evidence link."""
    from hipparchus import zero_point_result
    t = zero_point_result.sentence()
    m = re.search(r"\[evidence\]\(([^)]+)\)", t)
    head, tail = t[:m.start()], t[m.end():]
    return esc(head) + f"<a href='{_blob(m.group(1))}'>evidence</a>" + esc(tail)


def planetx_framing_section() -> str:
    """"Planet X and SPHEREx: what this tool answers": the block of that name in judge_content.json, bullet for bullet, shown above the glance table."""
    text = details_text()
    block = text.split("## Planet X and SPHEREx: what this tool answers", 1)[1].split("\n## ", 1)[0].split("\n<h2", 1)[0]
    def md(c: str) -> str:
        out, last = "", 0
        for m in re.finditer(r"\[`?([^\]`]+)`?\]\(([^)]+)\)", c):
            h = m.group(2)
            href = h if h.startswith("http") else (_blob(f"docs/DETAILS.md{h}") if h.startswith("#") else _blob(h))
            out += esc(c[last:m.start()]) + f"<a href='{href}'>{esc(m.group(1))}</a>"
            last = m.end()
        out += esc(c[last:])
        return re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", out)
    items = "".join(f"<li>{md(ln[2:].strip())}</li>" for ln in block.splitlines() if ln.startswith("- "))
    return f"<section id='planetx-answer' class='case' aria-label='Planet X and SPHEREx'><h2>Planet X and SPHEREx: what this tool answers</h2><ul>{items}</ul></section>"


def glance_section() -> str:
    """"Validation at a glance": five lines under "Start here", each saying what was tested and the result. Every number is a claims-registry
    display or comes from the benchmark results file the benchmark paragraph below already reads."""
    from hipparchus import claims
    c = {x["id"]: x["display"] for x in claims.build()["claims"]}
    m = json.loads((ROOT / "submission" / "benchmark" / "results.json").read_text())["metrics"]["held_out"]
    comp, fp = m["completeness"], m["false_positive_rate_objects_stable"]
    rows = [
        ("Held-out benchmark", f"real SPHEREx stars, split and rule fixed before the run: known variables detected {comp['k']}/{comp['n']}, stable stars flagged {fp['k']}/{fp['n']}."),
        ("Blind test (pre-registered, real data)", f"failed as published: variables flagged {c['blind.var_detected']}, unflagged stars flagged {c['blind.stable_flagged']} (at most 25% allowed)."),
        ("Calibration fields", f"4 other fields: the {c['floor.central']} central floor flagged {c['calib.central_false']} stable stars and recovered {c['calib.central_x2']} SIMULATED ×2 steps."),
        ("Multiple comparisons", f"with many epochs a stable star shows a false change in {c['multi.any_pair_rate']} of random subsets; a Benjamini-Hochberg step flags {c['multi.bh_q05_rate']}."),
        ("External check", f"ASAS-SN, a different telescope: a check found the same direction ({c['external.change_mar']} from September 2025 to March 2026, {c['external.change_sep']} to September 2026); two other attempts (a ZTF query and the older ASAS-SN client) found no usable rows and are recorded only as attempts. Direction only."),
        ("Random sample, not a blind test", f"{c['random.sampled']} of {c['random.planned']} planned stars were drawn (the catalogue service failed); {c['random.no_usable']} had no usable epoch so we cannot tell, {c['random.valid_pairs']} could be compared and showed no clear change, {c['random.changed']} were called Changed."),
    ]
    lis = "".join(f"<li><b>{esc(k)}:</b> {esc(v)}</li>" for k, v in rows)
    return f"<aside class='glance' aria-labelledby='glance-h'><h3 id='glance-h'>Validation at a glance</h3><ul>{lis}</ul></aside>"


def fold_sections(page: str) -> str:
    """Item 20: the long sections between the first long section and the footer become <details> blocks (closed), with a short table of contents in the <!--TOC--> marker.
    The first heading of a section is its summary; an address that points inside a closed block opens it (small script at the end of the page)."""
    start = page.index("<!--FOLD-START-->")
    end = page.index("<footer>Team AETHENOVA")
    body, out, toc, i, n = page[start:end], [], [], 0, 0
    tag = re.compile(r"<section\b[^>]*>|</section>")
    while i < len(body):
        m = tag.search(body, i)
        if not m or m.group().startswith("</"):
            out.append(body[i:] if not m else body[i:m.end()]); i = len(body) if not m else m.end(); continue
        depth, j = 0, m.start()
        for t in tag.finditer(body, m.start()):
            depth += -1 if t.group().startswith("</") else 1
            if depth == 0:
                j = t.end(); break
        sec = body[m.start():j]
        out.append(body[i:m.start()])
        h = re.search(r"<h2[^>]*>(.*?)</h2>", sec, re.S)
        title = html.unescape(re.sub(r"<[^>]+>", "", h.group(1))).strip() if h else "More"   # the heading is already escaped HTML: read it as text once, escape it once
        idm = re.search(r"\bid='([^']+)'", sec[:sec.index(">")])
        n += 1
        fid = idm.group(1) if idm else f"part-{n}"
        toc.append((fid, title, bool(idm)))
        out.append(f"<details class='fold' id='fold-{fid}'><summary>{esc(title)}</summary>{sec}</details>")
        i = j
    folded = "".join(out)
    toc_html = ("<div class='toc' role='group' aria-label='Contents'><b>Contents</b> " + " · ".join(f"<a href='#{f if has_id else 'fold-' + f}'>{esc(t)}</a>" for f, t, has_id in toc) + "</div>")
    page = page[:start] + folded + page[end:]
    script = ("<script>function openFor(){var h=location.hash.slice(1);var e=h&&document.getElementById(h);while(e){if(e.tagName==='DETAILS')e.open=true;e=e.parentElement}}"
              "addEventListener('hashchange',openFor);openFor();"
              # The browser's own film controls sit on top of the burned-in captions. With scripts on, they are replaced by a bar BELOW the picture (the film file is not changed);
              # without scripts the native controls stay, so the film can always be played.
              "(function(){var v=document.getElementById('film-video'),b=document.getElementById('film-bar');if(!v||!b)return;"
              "var p=document.getElementById('film-play'),r=document.getElementById('film-seek'),t=document.getElementById('film-time');"
              "function f(x){x=isFinite(x)?Math.floor(x):0;return Math.floor(x/60)+':'+('0'+x%60).slice(-2)}"
              "function u(){var d=v.duration||0;t.textContent=f(v.currentTime)+' / '+f(d);if(d&&document.activeElement!==r)r.value=Math.round(1000*v.currentTime/d)}"
              "function s(){var q=v.paused;p.textContent=q?'Play':'Pause';p.setAttribute('aria-label',q?'Play':'Pause')}"
              "v.removeAttribute('controls');b.hidden=false;"
              "p.addEventListener('click',function(){v.paused?v.play():v.pause()});v.addEventListener('click',function(){v.paused?v.play():v.pause()});"
              "r.addEventListener('input',function(){if(v.duration)v.currentTime=v.duration*r.value/1000;u()});"
              "['timeupdate','loadedmetadata','durationchange'].forEach(function(e){v.addEventListener(e,u)});['play','pause','ended'].forEach(function(e){v.addEventListener(e,s)});u();s()})();</script>")
    return page.replace("<!--TOC-->", toc_html).replace("</main></body></html>", script + "</main></body></html>")


# Rebuild the whole Judge Mode site: pages, images, downloads and the zip.
# Visible negative numbers get a real minus sign; "-0.0" loses its sign. Tags, code blocks, scripts and styles are left alone.
def typeset_minus(page: str) -> str:
    def fix(m):
        return ("" if float(m.group(1)) == 0 else "\u2212") + m.group(1)

    parts = re.split(r"(<(?:script|style|code|pre)\b.*?</(?:script|style|code|pre)>|<[^>]*>)", page, flags=re.S)
    return "".join(p if i % 2 else re.sub(r"(?<![\w.\-/\u2212])-(\d+(?:\.\d+)?)(?![\dA-Za-z_\-]|\.\d)", fix, p) for i, p in enumerate(parts))


def render_markup(page: str) -> str:
    """Format the same accessible markup for sections and the complete document."""
    def scroll_table(match):
        label = re.sub("<[^>]+>", " ", match.group()).strip().split()
        return ("<div class='table-scroll' tabindex='0' role='region' aria-label='"
                + esc(" ".join(label[:6])) + "'>" + match.group() + "</div>")
    page = re.sub(r"<table\b.*?</table>", scroll_table, page, flags=re.S)
    return typeset_minus(page)

# The first screen under the title: one motion, one change and one refusal, drawn from the stored films and card pictures (no new files).
def first_screen() -> str:
    films = ROOT / "frontend" / "public" / "sky"
    barnard, r_dra = (json.loads((films / f"{t}.json").read_text()) for t in ("barnard", "r_dra"))
    cases = ROOT / "frontend" / "src" / "assets" / "cases"
    thumbs = json.loads((ROOT / "frontend" / "src" / "caseThumbs.json").read_text())["cases"]["rw_aur"]
    webp = lambda name: "data:image/webp;base64," + base64.b64encode((cases / name).read_bytes()).decode()
    pic = lambda src, alt, cls="": f"<img{cls} src='{src}' width='117' height='117' alt='{html.escape(alt)}'>"
    a, b = barnard["visits"][0], barnard["visits"][-1]
    move = ("<div class='blink2'>" + pic(a["png"], f"Barnard's Star in SPHEREx, {a['first_date']}") + pic(b["png"], f"The same sky, {b['first_date']}", " class='later'") + "</div>")
    change = ("<div class='pair2'>" + pic(webp(thumbs["clean"]["a"]), f"RW Aurigae, {thumbs['a']['date']}") + pic(webp(thumbs["clean"]["b"]), f"RW Aurigae, {thumbs['b']['date']}") + "</div>")
    r = r_dra["visits"][0]
    refuse = "<div class='pair2'>" + pic(r["png"], f"R Draconis, {r['first_date']}: the middle of the star has no data") + "</div>"
    rows = [("It moves", move, f"Barnard's Star, SPHEREx {barnard['detector'].split('-')[-1]}, {a['first_date']} and {b['first_date']}. Gaia measures 10.4 arcseconds a year."),
            ("Likely changed, not confirmed", change, f"RW Aurigae, SPHEREx {thumbs['detector']}, {thumbs['a']['date']} and {thumbs['b']['date']}, same scale."),
            ("No brightness answer", refuse, f"R Draconis, SPHEREx {r_dra['detector'].split('-')[-1]}: too bright for the camera.")]
    return ("<section class='first3' aria-label='Three examples'>" +
            "".join(f"<figure class='f3'><p class='f3h'>{head}</p>{body}<figcaption>{text}</figcaption></figure>" for head, body, text in rows) + "</section>")



def main():
    # docs/img holds generated files and a few committed screenshots/diagrams that no script draws (the README embeds
    # them too). We rebuild everything else, and fail loudly if one of the committed assets is missing.
    (OUT / "img").mkdir(parents=True, exist_ok=True)
    for old in (OUT / "img").glob("*.png"):
        if old.name not in STATIC_IMAGES and old.name != "film_poster.png" and not old.name.startswith("style_"):
            old.unlink()
    missing = [n for n in STATIC_IMAGES if not (OUT / "img" / n).exists()]
    assert not missing, f"committed images missing from docs/img: {missing}"
    for name in FIGURE_IMAGES:
        shutil.copy(ROOT / "report" / "figures" / name, OUT / "img" / name)
    for logo in ("hipparchus-logo_ai.png", "aethenova-logo_ai.png"):
        shutil.copy(ROOT / "presentation" / "assets" / logo, OUT / "img" / logo)
    # The page shows the cut-out logos (same files as the app); the dark theme takes the *_light files, the light theme the *_dark files
    (OUT / "img" / "logos").mkdir(exist_ok=True)
    for k in ("hipparchus_mark",):
        for v in ("light", "dark"):
            shutil.copy(ROOT / "frontend" / "src" / "assets" / "logos" / f"{k}_{v}.webp", OUT / "img" / "logos" / f"{k}_{v}.webp")
    # The report and the slides open as PDFs from this site under plain names. They are copies of the committed PDFs, made here on every run,
    # so they cannot drift (backend/tests/test_judge_pdfs.py compares the checksums).
    for src, dst in (("report/HIPPARCHUS_AETHENOVA_FINAL.pdf", "report.pdf"), ("presentation/HIPPARCHUS_AETHENOVA_FINAL.pdf", "slides.pdf")):
        shutil.copy2(ROOT / src, OUT / dst)
    # One zip with the report, the slides, the film, the three one-page case PDFs and the evidence files.
    import make_download_zip
    make_download_zip.build()
    # We serve the newest film from the Pages site itself so it plays inline; the repo keeps the source.
    film = ROOT / "video" / "hipparchus_demo_30s.mp4"  # the latest film is published under this name
    cap_srt = ROOT / "video" / "hipparchus_aethenova_29s.en.srt"
    (OUT / "media").mkdir(exist_ok=True)
    # We take the poster from the film itself, at the moment the RW Aur significance has settled on the
    # settled value of the film (earlier frames of M13 show the floor still growing).
    # The committed poster is kept as it is, so a rebuild does not change it; it is cut only when missing.
    if not (OUT / "img" / "film_poster.png").exists():
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "22.0", "-i", str(film), "-frames:v", "1", "-vf", "scale=960:-2",
                        str(OUT / "img" / "film_poster.png")], check=True)
    for old in [*(OUT / "media").glob("*.mp4"), *(OUT / "media").glob("*.vtt")]:
        old.unlink()
    cuts = [film]  # only the 29.4 s film is public; the longer cuts are local
    for v in cuts:
        shutil.copy(v, OUT / "media" / v.name)
        if cap_srt.exists():
            # WebVTT differs from SRT only in the header and the decimal mark of the timestamps.
            vtt = re.sub(r"(\d\d:\d\d:\d\d),(\d\d\d)", r"\1.\2", cap_srt.read_text())
            (OUT / "media" / "hipparchus_aethenova_29s.en.vtt").write_text("WEBVTT\n\n" + vtt)
    whats_new = ROOT / "video" / "hipparchus_demo_60s.mp4"  # a short film of what the app can do now; it plays from the same media folder
    shutil.copy(whats_new, OUT / "media" / whats_new.name)
    srt = cap_srt
    other = " · ".join(f"<a href='media/{v.name}'>{'80-second scientific cut' if 'extended' in v.name else '18-second vertical cut'}</a>"
                       for v in cuts[1:])
    rob_all = json.loads((EVID / "robustness_current_floor.json").read_text())  # NF-01: the checks with the CURRENT floors; robustness.json is the frozen first-submission run
    cat_all = json.loads((EVID / "catalog_match.json").read_text())
    client = TestClient(api.app)
    sections = []
    for t in api.TARGETS:
        tid, det = t["id"], t["detector"]
        d = json.loads((EVID / f"{tid}_{det.lower()}.json").read_text())
        graph = json.loads((EVID / f"graph_{tid}_{det.lower()}.json").read_text())
        rob = rob_all["targets"][tid]
        cat = cat_all["targets"].get(tid, {})
        check_cards(tid, d)
        cap = capsule(d, rob, cat, graph)
        (OUT / f"capsule_{tid}.json").write_text(json.dumps(cap, indent=1) + "\n")

        r = client.get("/analyze", params={"ra": t["ra"], "dec": t["dec"], "detector": det}).json()
        aid = r["analysis_id"]
        imgs = ""
        if r["comparisons"]:
            # The pair with the largest |significance|: the strongest evidence for or against a change.
            c = max(r["comparisons"], key=lambda c: abs(c["significance"]))
            figs = []
            for kind, cap_txt in (("a", "earlier"), ("b", "later"), ("diff", "difference"), ("z", "significance map")):
                png = client.get(f"/analysis/{aid}/pair/{c['pair_id']}/{kind}.png").content
                (OUT / "img" / f"{tid}_{kind}.png").write_bytes(png)
                figs.append(f"<figure><img src='img/{tid}_{kind}.png' alt='{cap_txt}'><figcaption>{cap_txt}</figcaption></figure>")
            imgs = (f"<div class='imgs'>{''.join(figs)}</div><p class='muted'>Pair shown: {c['a']} → {c['b']} "
                    f"(the largest |σ|). Real SPHEREx cutouts, later epoch reprojected onto the earlier one; "
                    f"crosshair = target.</p>")
        else:
            usable = [e for e in r["epochs"]]
            e = usable[len(usable) // 2]
            png = client.get(f"/analysis/{aid}/epoch/{e['obs_id']}.png").content
            (OUT / "img" / f"{tid}_epoch.png").write_bytes(png)
            iss = "; ".join(i["message"] for i in e["issues"]) or "none"
            imgs = (f"<div class='imgs'><figure><img src='img/{tid}_epoch.png' alt='epoch'><figcaption>{esc(e['obs_id'])}"
                    f"</figcaption></figure></div><p class='muted'>One real epoch (flagged pixels marked). Reasons "
                    f"recorded for this epoch: {esc(iss.rstrip('.'))}.</p>")

        dates = sorted(e["date_obs"][:10] for e in d["epochs"])
        snr = [c["flux_a"]["flux"] / c["flux_a"]["flux_err"] for c in d["comparisons"]]
        low_snr = bool(snr) and sorted(snr)[len(snr) // 2] < 5  # median S/N below 5: ratios are not meaningful
        head, cls, text = SUMMARY[tid]
        refused = ", ".join(f"{k.replace('_', ' ').replace('nan pixels', 'pixels with no data (NaN)')} {v}" for k, v in d["refused_pairs"].items())
        q = "".join(f"<li><a href='{esc(x['url'])}'>{esc(x['release'])} archive query</a> "
                    f"<code>sha256 {esc(x['sha256'][:16])}…</code></li>" for x in d["archive_queries"])
        unc = ""
        if d["comparisons"]:
            tr = rob.get("trials") or {}
            fl = rob.get("floors")
            unc = (f"<p>Each σ is the formal error from the SPHEREx variance planes, propagated through sky subtraction "
                   f"and reprojection (checked: blank-sky null test spread 0.91, ideal 1). "
                   f"{'The calibration floors (central ' + format(100 * fl['central'], '.1f') + '%, conservative ' + format(100 * fl['conservative'], '.1f') + '%, from control stars) are shown separately. ' if fl else ''}"
                   f"With {tr.get('n_tests')} pairs tested, the chance of any false 5σ event is "
                   f"{tr.get('p_any_false_alarm', 0):.1e} if the tests were independent with Gaussian errors. They "
                   f"are not fully independent (pairs share epochs), so this is a rough guide; formal σ values also "
                   f"leave out calibration systematics.</p>"
                   f"<p>{CONTROL_FLOOR_SENTENCE}</p>")
        sections.append(f"""
<section class='case' id='{tid}'>
 <h2>{esc(t['name'])} <span class='tag {cls}'>{esc(head)}</span></h2>
 <p class='lead'>{esc(text)}</p>
 <div class='grid'>
  <div><h3>Observed</h3><p>RA {d['ra']}°, Dec {d['dec']}°, {esc(det)}<br>{d['n_epochs']} epochs found, {d['n_usable']} usable<br>
   {dates[0]} → {dates[-1]}</p></div>
  <div><h3>Verified</h3><p>{len(d['comparisons'])} valid pairs (same detector, |Δλ| ≤ half a channel, clean pixels).<br>
   Refused: {esc(refused)}.</p></div>
 </div>
 <h3>Comparison</h3>{imgs}
 {pair_table(d, rob) if d['comparisons'] else ''}
 <h3>Uncertainty</h3>{unc or "<p>No measurement, so no uncertainty: the comparison is refused.</p>"}
 <h3>Challenged: stability fingerprint</h3>{heatmap(rob, rob_all['settings'], show_ratio=low_snr is False)}
 <h3>Why not? Every check for this case</h3>{checks_html(client.get(f"/analysis/{aid}/checks", params={"target": tid}).json(), tid)}
 <h3>Limitations</h3><ul>{''.join(f'<li>{esc(x)}</li>' for x in LIMITS[tid])}</ul>
 <h3>Provenance</h3><ul>{q}<li>Datasets: SPHEREx DR1 <a href='https://doi.org/10.26131/IRSA678'>doi:10.26131/IRSA678</a>,
   QR3 <a href='https://doi.org/10.26131/IRSA662'>doi:10.26131/IRSA662</a> (NASA/IPAC IRSA)</li>
   <li>Every cutout URL and SHA-256: <a href='capsule_{tid}.json'>evidence capsule (JSON)</a> ·
   <a href='{REPO}/blob/main/submission/evidence/{tid}_{det.lower()}.json'>full evidence file</a></li></ul>
</section>""")

    TOKENS_CSS = design_tokens.judge_css()
    HERO_CSS = (ROOT / "frontend" / "src" / "hero.css").read_text()   # the same file the app imports
    HERO_ART = (ROOT / "frontend" / "src" / "assets" / "hero_art.svg").read_text()
    page = f"""<!doctype html><html lang='en'><head><meta charset='utf-8'>
<meta name='viewport' content='width=device-width,initial-scale=1'><meta name='description' content='Compare SPHEREx images of three stars, inspect the evidence and see why HIPPARCHUS rejects unreliable comparisons.'><title>HIPPARCHUS Judge Mode</title>
<style>
{TOKENS_CSS}
body{{margin:0;background:var(--bg);color:var(--fg);font:16px/1.5 var(--font-sans)}}
main{{max-width:980px;margin:0 auto;padding:16px}}
a{{color:var(--acc)}} code{{font-size:13px}} .muted{{color:var(--muted);font-size:14px}}
header h1{{margin:8px 0 4px;font-family:var(--font-display);letter-spacing:.08em}} .flow{{font-weight:600;letter-spacing:.04em;color:var(--acc)}}
nav a{{margin-right:14px}}
.bigbuttons{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:14px 0}} .starthere{{margin:14px 0}} .filmbar{{display:flex;align-items:center;gap:10px;margin:6px 0 2px}} .filmbar[hidden]{{display:none}} .filmbar input{{flex:1;min-width:0}} .filmbar button{{min-width:4.5em;min-height:2.2em;cursor:pointer}} .filmbar span{{font-variant-numeric:tabular-nums;white-space:nowrap}}
.starthere video{{width:100%;max-height:60vh;background:#000;border-radius:10px}} .bigbtn{{display:flex;flex-direction:column;gap:4px;min-height:64px;justify-content:center;padding:12px 14px;border:2px solid var(--acc);border-radius:10px;background:var(--card);color:var(--fg);text-decoration:none}} .bigbtn b{{font-size:18px}} .bigbtn span{{font-size:14px;color:var(--muted)}} @media (max-width:820px){{.bigbuttons{{grid-template-columns:1fr}}}} .morelinks{{font-size:14px;color:var(--muted)}} nav a{{display:inline-block;min-height:44px;line-height:44px;padding:0 10px}} .glance{{border:1px solid var(--line);border-radius:10px;padding:10px 16px;margin:14px 0;background:var(--card)}} .glance h3{{margin:4px 0 6px}} .glance ul{{margin:0;padding-left:20px;font-size:15px}} .toc{{font-size:14px;margin:10px 0;line-height:1.9}} .toc a{{overflow-wrap:anywhere}} details.fold{{border-top:1px solid var(--line);margin:0}} details.fold>summary{{cursor:pointer;font-size:20px;font-weight:600;padding:14px 0;min-height:44px}} details.fold>section>h2:first-child{{display:none}}
.judgepath{{background:var(--card);border:1px solid var(--acc);border-radius:8px;padding:8px 12px;margin:8px 0}}
.case{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px;margin:20px 0}}
.tag{{font-size:13px;padding:2px 8px;border-radius:12px;vertical-align:middle}} .tag.ok{{background:var(--ok)}} .tag.warn{{background:var(--warn)}} .tag.neutral{{background:var(--na)}}
.lead{{font-size:17px}} .grid{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}
@media (max-width:640px){{.grid{{grid-template-columns:1fr}}}}
.gallery{{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:14px}} .gallery video,.grid img{{width:100%}} figure{{margin:0}}
.wide figure{{max-width:none}} .wide figure img{{image-rendering:auto;max-height:520px;object-fit:cover;object-position:top}}
h3{{margin:18px 0 6px;font-size:15px;text-transform:uppercase;letter-spacing:.05em;color:var(--muted)}}
.imgs{{display:flex;gap:8px;flex-wrap:wrap}} figure{{margin:0;flex:1 1 140px;max-width:220px}} figure img{{width:100%;image-rendering:pixelated;border:1px solid var(--line)}}
figcaption{{font-size:13px;color:var(--muted);text-align:center}}
.scroll{{overflow-x:auto;max-height:320px;overflow-y:auto}}
ul.wlist{{list-style:none;padding:0}} .wrow{{border:1px solid var(--line);border-radius:8px;padding:8px 16px;margin:0 0 16px}} .wrow h3{{margin:8px 0}}
table{{border-collapse:collapse;font-size:14px;margin:6px 0;display:block;max-width:100%;overflow-x:auto}} a,code{{overflow-wrap:anywhere}} th,td{{border:1px solid var(--line);padding:4px 8px;text-align:center}}
.heat td.ok{{background:var(--ok)}} .heat td.no{{background:var(--no)}} .heat td.na{{background:var(--na)}}
.lab{{text-transform:uppercase;font-size:12px;padding:1px 6px;border-radius:8px;background:var(--na)}} .lab.robust{{background:var(--ok)}} .lab.sensitive{{background:var(--warn)}}
footer{{color:var(--muted);font-size:13px;margin:24px 0}}
.cards{{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin:18px 0}}
@media (max-width:820px){{.cards{{grid-template-columns:1fr}}}}
.rc{{background:var(--card);border:1px solid var(--line);border-top:6px solid var(--na);border-radius:10px;padding:14px;display:flex;flex-direction:column;gap:8px}}
.rc.ok{{border-top-color:var(--rc-ok)}} .rc.warn{{border-top-color:var(--rc-warn)}} .rc.neutral{{border-top-color:var(--rc-neutral)}}
.rc h2{{margin:0;font-size:20px}} .rc p{{margin:4px 0}} .cimg img{{width:100%;max-width:200px;display:block;margin:0 auto;image-rendering:pixelated;border:1px solid var(--line)}}
.team{{margin:0;font-size:12px;letter-spacing:.1em;text-transform:uppercase;color:var(--muted)}}
header#top>.brand{{padding:14px 0 0;justify-self:start}} @media (max-width:600px){{header#top>.brand{{padding-top:10px}}}}
.brand{{color:inherit;text-decoration:none;display:flex;gap:10px;flex-wrap:nowrap;align-items:center}} .brand img{{display:block;width:auto;max-width:100%}} .brand svg{{display:block;width:auto;overflow:visible}} .brand .bw svg{{height:15px}} .brand .bn svg{{height:11px;opacity:.7}} .brand .mk{{position:relative;display:inline-block}} .brand .mk img{{height:30px}} .brand .aiwm{{position:absolute;left:0;bottom:-12px;font-size:12px;line-height:1;letter-spacing:0;padding:0;background:none;color:var(--muted);white-space:nowrap}}
.ai{{margin:4px 0 0;font-size:12px;color:var(--muted)}}
.media{{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:18px;align-items:center}}
.media video{{width:100%;aspect-ratio:16/9;border-radius:8px;background:var(--black)}}
@media (max-width:820px){{.media{{grid-template-columns:1fr}}}}
.verdict{{font-weight:700;letter-spacing:.06em;font-size:13px}} .key{{font-weight:600}} .lim{{font-size:14px;color:var(--muted)}}
.flowd{{list-style:none;padding:0;display:grid;grid-template-columns:repeat(4,1fr);gap:10px;counter-reset:s}}
@media (max-width:820px){{.flowd{{grid-template-columns:1fr}}}}
.flowd li{{border:1px solid var(--line);border-radius:8px;padding:10px;display:flex;flex-direction:column;gap:6px;position:relative}}
.flowd li b{{color:var(--acc);letter-spacing:.06em}} .flowd em{{font-style:normal;font-size:14px;border-left:3px solid var(--acc);padding-left:8px}}
{HERO_CSS}
header#top .hero{{min-height:0;margin-bottom:4px}} header#top .hero-inner{{min-height:0;padding-block:6px}} header#top h1{{font-size:26px}}
.first3{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:8px 0}} .first3 .f3{{max-width:none;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px;text-align:center}}
.first3 .f3 img{{width:117px;height:117px}} .first3 .f3h{{margin:0 0 6px;font-weight:700;font-size:13px}} .pair2{{display:flex;gap:6px;justify-content:center}} .blink2{{position:relative;width:117px;margin:0 auto}} .blink2 img{{display:block}} .blink2 .later{{position:absolute;inset:0;animation:blink2 2.4s steps(1) infinite}}
@keyframes blink2{{50%{{opacity:0}}}} @media (prefers-reduced-motion:reduce){{.blink2{{width:auto;display:flex;gap:6px;justify-content:center}} .blink2 .later{{position:static;animation:none}}}}
@media (max-width:640px){{.first3{{grid-template-columns:1fr;gap:6px}} .first3 .f3{{display:grid;grid-template-columns:auto 1fr;column-gap:10px;align-items:center;text-align:left;padding:8px}} .first3 .f3h{{grid-column:1/-1}} .first3 .f3 img{{width:72px;height:72px}} .first3 .blink2{{width:72px}}}}
.check-list{{list-style:none;margin:8px 0 0;padding:0;display:grid;gap:8px}} .check{{display:flex;gap:10px;align-items:flex-start;border-left:4px solid var(--line);padding:6px 10px;background:var(--bg);border-radius:6px}}
.check-passed{{border-left-color:var(--ok)}} .check-refused{{border-left-color:var(--bad,#b3261e)}} .check-caution{{border-left-color:var(--warn)}} .check-na{{border-left-color:var(--muted)}}
.check-mark{{font-weight:700;width:1.2em;text-align:center}} .check-body{{min-width:0;flex:1;overflow-wrap:anywhere}} .check-head{{display:flex;flex-wrap:wrap;gap:6px;align-items:baseline}}
.check .chip{{font-size:12px;font-weight:600;letter-spacing:.05em;padding:1px 7px;border-radius:12px;border:1px solid var(--line)}}
.check-bar{{height:8px;margin:4px 0;background:var(--line);border-radius:10px;overflow:hidden}} .check-bar span{{display:block;height:100%;background:var(--acc)}} .check-value,.check-why{{font-size:14px}}
.brand .mk{{flex:none;width:56px}} .brand{{flex-wrap:wrap;row-gap:16px}}
body small{{font-size:12px}}
table th,table td{{font-size:max(12px,1em)}} footer a{{display:inline-block;min-height:24px}}
.table-scroll{{overflow-x:auto;max-width:100%}} .table-scroll table{{display:table;overflow:visible}}
</style></head><body><main>

<header id='top'>
<a class='brand' href='#top' aria-label='AI-generated HIPPARCHUS by AETHENOVA, home'><span class='mk' data-ai-image='true'><picture><source media='(prefers-color-scheme: light)' srcset='img/logos/hipparchus_mark_dark.webp'><img src='img/logos/hipparchus_mark_light.webp' alt='' width='573' height='310'></picture><span class='aiwm'>AI-generated</span></span> <span class='bw'><svg viewBox='0 0 215 22' role='img' aria-label='HIPPARCHUS' height='15'><text x='0' y='17' textLength='215' lengthAdjust='spacing' fill='currentColor' font-family="Jost,Futura,'Century Gothic',system-ui,sans-serif" font-weight='600' font-size='17'>HIPPARCHUS</text></svg></span> <span class='bn'><svg viewBox='0 0 250 22' role='img' aria-label='by AETHENOVA' height='11'><text x='0' y='17' textLength='250' lengthAdjust='spacing' fill='currentColor' font-family="Jost,Futura,'Century Gothic',system-ui,sans-serif" font-weight='600' font-size='17'>by AETHENOVA</text></svg></span></a>
<div class='hero'>
<div class='hero-art' aria-hidden='true'><div class='hero-stars'></div><div class='hero-limb'></div><div class='hero-sun'></div>{HERO_ART}</div>
<div class='hero-inner'>
<div class='hero-scrim'>
<h1>Judge Mode: the evidence behind HIPPARCHUS</h1>
<p class='sub'>Precomputed results for three stars, nothing waits for a live archive download.</p>
<p class='flow'>OBSERVE → VERIFY → CHALLENGE → EXPLAIN</p>
<p class='team'>Student project by team AETHENOVA, not NASA.</p>
</div></div></div>
{first_screen()}
<section id='film' class='starthere' aria-labelledby='starthere-h'>
<h2 id='starthere-h'>Start here</h2>
<video controls preload='metadata' playsinline poster='img/film_poster.png' id='film-video' aria-label='The 29-second film with English captions'><source src='media/{film.name}' type='video/mp4'>
</video>
<div id='film-bar' class='filmbar' hidden role='group' aria-label='Film controls'><button type='button' id='film-play' aria-label='Play'>Play</button><input type='range' id='film-seek' min='0' max='1000' value='0' aria-label='Position in the film'><span id='film-time' aria-live='off'>0:00 / 0:00</span></div>
<p class='small'>The 29-second film. Real screen recordings of the app and real SPHEREx images; the English captions are burned into the picture (the .vtt and .srt files are in the download). The logo carries its AI-generated mark.</p>
<div class='bigbuttons' role='navigation' aria-label='Start here'>
<a class='bigbtn' href='report.pdf'><b>Read the report (PDF)</b><span>method, results, limits</span></a>
<a class='bigbtn' href='slides.pdf'><b>Slides (PDF)</b><span>seven slides</span></a>
<a class='bigbtn' href='{LIVE_APP}'><b>Open the live app</b><span>pick a star</span></a>
</div>
<p class='small'><a id='download-all' href='hipparchus_everything.zip' download>⬇ Download everything (zip, {make_download_zip.size_text()})</a>: report, slides, film, one page for each of the three cases, and the evidence files, with a README that lists every checksum.</p>
<p class='small' data-testid='teach-links'>For teachers and testers: <a href='classroom.pdf'>classroom worksheet (PDF)</a> · <a href='{_blob('docs/CLASSROOM_WORKSHEET.md')}'>worksheet (text)</a> · worksheets with answer keys: <a href='{_blob('docs/WORKSHEET_BARNARD_MOTION.md')}'>Barnard's Star motion</a>, <a href='{_blob('docs/WORKSHEET_WHY_NOT_COMPARE.md')}'>why two images must not be compared</a>, <a href='{_blob('docs/WORKSHEET_FIND_THE_ASTEROID.md')}'>find the asteroid</a> · <a href='{_blob('docs/TESTER_KIT.md')}'>tester kit</a> (a 10-minute test plan for anyone who tries the app).</p>
{FEEDBACK_HTML}
</section>
{planetx_framing_section()}{glance_section()}
<!--TOC-->
<p class='judgepath' role='note'>Or try the <a href='{LIVE_APP}'>live app</a>. If the app shows "waking up", wait about a minute; Judge Mode opens at once. The three cases open at once from the baked image; other targets still download their cutouts (about 7 minutes for a large one). A live quick look of a new target uses at most 8 epochs, the app's limit; the stored examples keep their own counts.</p>
<p>HIPPARCHUS does not just show the difference between two SPHEREx images. It checks whether the difference can be
interpreted (same detector, same wavelength, clean pixels), challenges the result with other reasonable analysis
choices, and keeps the evidence back to the NASA archive. Three real cases, precomputed from cached SPHEREx cutouts,
so nothing here waits for a live archive download.</p>
<nav aria-label='Sections'><a href='#cases'>Cases</a><a href='#film'>Film</a>
<a href='report.pdf'>Report</a>
<a href='slides.pdf'>Slides</a>
<a href='#reproduce'>Reproduce</a></nav>
<p class='morelinks'><a href='{REPO}'>Code</a> · <a href='#wrong'>How we can be wrong</a> · <a href='#explorers'>Explorers</a> · <a href='#scenes'>Scenes</a> · <a href='{REPO}#data-credits-and-ai-use'>Data, credits &amp; AI use</a> · <a href='https://huggingface.co/spaces/evantampa129/hipparchus'>Space page</a></p>
</header>
<span id='cases'></span><section class='cards' aria-label='Results at a glance'>
{''.join(f"""<article class='rc {cls}'><a class='cimg' href='#{tid}'><img src='{img}' alt='{esc(alt)}'></a>
 <div><p class='verdict'>{esc(v)}</p><h2>{esc(name)}</h2><p>{esc(s)}</p><p class='key'>{esc(k)}</p>
 <p class='lim'><b>Limitation:</b> {esc(lim)}</p><a href='#{tid}'>Detailed evidence →</a></div></article>"""
          for tid, name, v, cls, img, alt, s, k, lim in CARDS)}
</section>
{blind_test_section()}{wrong_section()}<!--FOLD-START-->{verdicts_section()}{proper_motion_section()}{objectives_section()}{validation_section()}{false_colour_section()}
<section id='papers' class='case media' aria-label='Slides and report'>
 <div><h2>Slides and report</h2>
 {"<p>Also: " + other + " (same scenes and numbers, English captions).</p>" if other else ""}
 <p><a href='slides.pdf'>Seven-slide presentation (PDF)</a> ·
 <a href='{REPO}/raw/main/presentation/HIPPARCHUS_AETHENOVA_FINAL.pptx'>PPTX</a><br>
 <a href='report.pdf'>Research report (PDF)</a> ·
 <a href='{REPO}/blob/main/report/hipparchus_live_qa_report.pdf'>Live QA report (AETHENOVA-TR-2026-03)</a><br>
 <a href='{REPO}#reproduce-the-results'>Reproduce every number</a> ·
 <a href='{_blob('docs/API.md')}'>API (example calls with real responses)</a></p></div>
</section>


<section class='case'>
 <h2>How the science is challenged, step by step</h2>
 <ol class='flowd'>
  <li><b>OBSERVE</b><span>Find every SPHEREx epoch of the field in IRSA (DR1 + QR3) and read the wavelength at the star.</span>
   <em>RW Aur: 56 epochs on detector 1 · Barnard: 58 epochs on detector 6</em></li>
  <li><b>VERIFY</b><span>Compare only same detector, |Δλ| ≤ half a channel, no flagged pixel on the star.</span>
   <em>Barnard: 0 of 58 epochs usable (OVERFLOW/BLOOM flags) → rejected · RW Aur: 8 of 1540 pairs pass</em></li>
  <li><b>CHALLENGE</b><span>Repeat with other apertures, sky annuli, masks, calibration, wavelength rules; drop each pair.</span>
   <em>RW Aur “×1.5 at ≥5σ”: holds 25/25 → robust · “brighter in every pair”: 19/25 → sensitive (current floors)</em></li>
  <li><b>EXPLAIN</b><span>Report the result with its formal and systematic uncertainty, limitations and evidence chain.</span>
   <em>25.7σ (central floor 2.3% (0.025 mag)) → 6.1σ (conservative floor 10.0% (0.10 mag)); 175σ is statistical only; binary unresolved; control star differs by 14% ± 9% (1.4σ from no change, inconclusive for calibration)</em></li>
 </ol>
</section>

{epsf_section()}
{wavecal_section()}
{compat_section()}
{irsa_tools_section()}
{motion_section()}
{psfsub_section()}
{explorers_section()}
{manim_section()}
{repro_section()}
{live_qa_findings.html(esc)}{challenge_section()}{lessons_section()}{who_helps_section()}{own_target_section()}<section class='case'>
 <h2>Why this matters for “Planet X and SPHEREx”</h2>
 <p>SPHEREx sees every part of the sky many times, each time at a slightly different wavelength. A distant moving
 or changing object is found by comparing those epochs, and most apparent differences are instrumental: wavelength
 changes along the linear variable filter, saturation, flags, zodiacal light. HIPPARCHUS is the step that decides
 whether two epochs can be compared at all, and how far a measured difference can be trusted.</p>
 <div class='grid'>
  <div><h3>Implemented and tested</h3><ul>
   <li>Multi-epoch search of real SPHEREx DR1/QR3 data, with checksums and DOIs</li>
   <li>Compatibility decision per pair (detector, wavelength, flags) with the reason for every refusal</li>
   <li>Brightness change with formal and systematic errors, control star, robustness checks</li>
   <li>Astrometric check: centroid shift between epochs per pair (RW Aur 0.14–0.78″, well under a 6.15″ pixel)
   and proper-motion propagation of catalogue positions (Barnard's Star, 10″/yr)</li></ul></div>
  <div><h3>Future research (not done)</h3><ul>
   <li>Searching many fields for unknown movers (our moving-object check below is validated on four known asteroids only: Kleopatra, Tamriko, Eros and Agnes)</li>
   <li>Separating blended stars: our joint A/B fit below shows SPHEREx cannot separate RW Aur A and B</li>
   <li>Calibrating against many field stars with larger cutouts</li></ul>
   <p class='muted'>HIPPARCHUS has not found Planet X or any new object.</p></div>
 </div>
{planet_x_paragraph()}</section>
{''.join(sections)}
<footer>Team AETHENOVA, NASA Space Apps Challenge 2026 (Planet X and SPHEREx). Data: NASA SPHEREx via NASA/IPAC
Infrared Science Archive. Independent project, not endorsed by NASA. The images and numbers come from real SPHEREx
data; simulated values are labelled SIMULATED wherever they appear. Logos are AI-generated. Its measurements are experimental: a flag or a significance is not a discovery.
Informal feedback from astronomers and a first group of users (no public record; not a formal review and not evidence); responses from the Hellenic Astronomical Society and the Hellenic Astronomical Union awaited.
The hero art is drawn in CSS and SVG after the AI-generated AETHENOVA banner. AI tools helped with the logos, the video edit, code, method review and writing; they produced no measurement and did not
validate the science (<a href='{REPO}#data-credits-and-ai-use'>details</a>). Since the submission at the hackathon deadline, AI coding assistants (Anthropic&#39;s Claude and OpenAI&#39;s Codex) wrote most of the new code, tests and documents. This publication makes use of data products from the Spectro-Photometer for the History of the Universe, Epoch of Reionization and Ices Explorer (SPHEREx), which is a joint project of the Jet Propulsion Laboratory and the California Institute of Technology, and is funded by the National Aeronautics and Space Administration. The team identifies 53515c5 as its deadline snapshot. This page shows experimental follow-up work. The original submission URL has not been independently verified. Blind-test chronology rests on the local record. Commit dates in the repository were set artificially and do not show when work was done. Built by <code>backend/scripts/make_judge_site.py</code> from this checkout, method: the frozen pair check.</footer>
</main></body></html>
"""
    page = fold_sections(page)
    page = _light_images(page)
    (OUT / "index.html").write_text(render_markup(page))
    print("wrote", OUT / "index.html", sorted(p.name for p in (OUT / "img").iterdir()))


if __name__ == "__main__":
    main()
