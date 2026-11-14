"""Mini scientific report per validated case, generated from the evidence JSON.

Pipeline stage: EXPLAIN (per-case report).
Inputs : Evidence JSON under submission/evidence.
Outputs: One self-contained HTML mini report, plus a PDF when headless Chrome is available.

Every number on the page is read from submission/evidence at build time; the
prose around it holds none. Output is one self-contained HTML file (CSS and
figures inline). If headless Chrome/Chromium is installed we also print it to
PDF; otherwise we say so and keep the HTML.

    python -m hipparchus.minireport            # all cases -> submission/bundles/reports/
"""

from __future__ import annotations

import base64
import hashlib
import html
import io
import json
import shutil
import subprocess
from collections import Counter
from pathlib import Path

from hipparchus import calibration_floor, floor_text
from hipparchus.bundle import CASES, EVIDENCE, ROOT
from hipparchus.display_verdict import report_word, verdict_sentence

REPORT_DIR = ROOT / "submission" / "bundles" / "reports"
BANNER = "Built from the published evidence (cached, not recomputed)."


# Copies of the pairs with the calibration allowance added the way the live route adds it (the input of the shared display rule).
def annotated_pairs(comps: list[dict]) -> list[dict]:
    floor = calibration_floor.load()
    pairs = [json.loads(json.dumps(c)) for c in comps]
    for p in pairs:
        calibration_floor.annotate(p, floor)
    return pairs


# The verdict word and sentence of a report, from the same display rule as the app chip.
def verdict_html(ev: dict) -> str:
    pairs = annotated_pairs(ev["comparisons"])
    return f'<p class="verdict"><b>{_e(report_word(pairs))}.</b> {_e(verdict_sentence(pairs, ev["config"]["detection_sigma"]))}</p>'


# Load an evidence file as JSON, or None when it is missing.
def _load(name: str, evidence_dir: Path) -> dict | None:
    p = evidence_dir / name
    return json.loads(p.read_text()) if p.exists() else None


# Format a value for a table cell: yes/no, integers, fixed or scientific floats, n/a for None.
def _f(x, nd=2) -> str:
    if x is None:
        return "n/a"
    if isinstance(x, bool):
        return "yes" if x else "no"
    # A displayed negative number gets a real minus sign (U+2212); machine formats (CSV, JSON) are never written through here.
    if isinstance(x, int):
        return str(x).replace("-", "\u2212")
    if isinstance(x, float):
        if x != 0 and (abs(x) < 10 ** -nd or abs(x) >= 1e5):
            return f"{x:.{nd}e}".replace("-", "\u2212")
        return f"{x:.{nd}f}".replace("-", "\u2212")
    return html.escape(str(x))


# Escape text for HTML.
def _e(s) -> str:
    return html.escape(str(s))


# HTML table from a header row and body rows.
def _table(head: list[str], rows: list[list]) -> str:
    h = "".join(f"<th>{_e(c)}</th>" for c in head)
    b = "".join("<tr>" + "".join(f"<td>{c if isinstance(c, str) else _f(c)}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>"


# HTML link with escaped address and text.
def _link(url: str, text: str | None = None) -> str:
    return f'<a href="{_e(url)}">{_e(text or url)}</a>'


# ---------------------------------------------------------------- figures

# Render a matplotlib figure to PNG bytes and close it.
def _png(fig) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, bbox_inches="tight")
    import matplotlib.pyplot as plt
    plt.close(fig)
    return buf.getvalue()


def figures(case: str, evidence_dir: Path = EVIDENCE) -> dict[str, bytes]:
    """Small PNGs drawn straight from the evidence."""
    spec = CASES[case]
    return figures_from_evidence(_load(spec["evidence"], evidence_dir), spec["kind"])


def figures_from_evidence(ev: dict, kind: str = "change") -> dict[str, bytes]:
    """The same figures from an evidence dict of either kind; a live analysis has the schema of a "change" evidence file."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out = {}
    if kind == "change":
        # where each epoch sits in wavelength and time, and whether it was usable
        fig, ax = plt.subplots(figsize=(6.4, 3.2))
        for usable, colour, label in ((True, "#1f6f43", "usable"), (False, "#b03a2e", "rejected")):
            pts = [(e["mjd"], e["wavelength_um"]) for e in ev["epochs"] if e["usable"] == usable]
            if pts:
                ax.scatter(*zip(*pts), s=14, c=colour, label=f"{label} ({len(pts)})")
        ax.set_xlabel("MJD")
        ax.set_ylabel("wavelength at target (µm)")
        ax.legend(fontsize=8)
        ax.set_title(f"{ev['target']['name'] if ev.get('target') else ((ev.get('target_evidence') or {}).get('name') or 'live analysis')}: epochs ({ev['detector']})", fontsize=10)
        out["epochs"] = _png(fig)
        comps = ev["comparisons"]
        if comps:
            fig, ax = plt.subplots(figsize=(6.4, 3.2))
            x = list(range(len(comps)))
            ax.errorbar(x, [c["delta_flux"] for c in comps], yerr=[c["delta_flux_err"] for c in comps],
                        fmt="o", ms=4, c="#1f4e79", label="target: flux_b − flux_a")
            # We plot a nearby control star beside the target so a shared systematic shows up in both.
            ctrl = [(i, c["control_star"]["flux_b"] - c["control_star"]["flux_a"]) for i, c in enumerate(comps)
                    if c.get("control_star")]
            if ctrl:
                ax.scatter(*zip(*ctrl), marker="x", c="#888", label="control star")
            ax.axhline(0, c="k", lw=0.6)
            ax.set_xticks(x, [f"{c['a'][:7]}\n{c['b'][:7]}" for c in comps], fontsize=6)
            ax.set_ylabel("flux difference (MJy/sr summed over aperture pixels)")
            ax.legend(fontsize=8)
            ax.set_title("valid pairs (same wavelength, different visits)", fontsize=10)
            out["pairs"] = _png(fig)
    else:
        import math
        rows = []
        for e in ev["exposures"]:
            m, h = e.get("measured"), e.get("horizons_spherex")
            if m and h and m.get("ra") is not None:
                c = math.cos(math.radians(h["dec"]))
                rows.append((e["mjd_mid"], (m["ra"] - h["ra"]) * c * 3600, (m["dec"] - h["dec"]) * 3600))
        if rows:
            t0 = min(r[0] for r in rows)
            fig, ax = plt.subplots(figsize=(6.4, 3.2))
            ax.scatter([(r[0] - t0) * 24 for r in rows], [r[1] for r in rows], s=12, label="RA cos Dec")
            ax.scatter([(r[0] - t0) * 24 for r in rows], [r[2] for r in rows], s=12, marker="s", label="Dec")
            ax.axhline(0, c="k", lw=0.6)
            ax.set_xlabel("hours since first detection")
            ax.set_ylabel("measured − Horizons@SPHEREx (arcsec)")
            ax.legend(fontsize=8)
            ax.set_title(f"{ev['object']}: astrometric residuals", fontsize=10)
            out["residuals"] = _png(fig)
    return out


# ---------------------------------------------------------------- sections

# Report sections for a change-detection case, built from its evidence file.
def _change_sections(case: str, evidence_dir: Path) -> list[tuple[str, str]]:
    spec = CASES[case]
    ev = _load(spec["evidence"], evidence_dir)
    cfg = ev["config"]
    val = _load("validation.json", evidence_dir) or {}
    vt = next((t for t in val.get("targets", []) if t["id"] == spec["target_id"]), None)
    rob = (_load("robustness.json", evidence_dir) or {}).get("targets", {}).get(spec["target_id"])
    comps = ev["comparisons"]
    # We keep only the pairs that passed every check and exceeded the threshold; the rest stay as 'no change'.
    changed = [c for c in comps if c["changed"]]
    dates = sorted(e["date_obs"] for e in ev["epochs"])
    dois = Counter((e["provenance"]["obs"]["release"], e["provenance"]["obs"]["doi"]) for e in ev["epochs"])
    t = ev["target"]
    s = []

    s.append(("Question", verdict_html(ev) + f"<p>{_e(t['why'])}</p><p>Did <b>{_e(t['name'])}</b> (RA {_f(t['ra'], 4)}, Dec "
              f"{_f(t['dec'], 4)}) change brightness between SPHEREx visits, comparing only exposures that "
              f"saw it at the same wavelength on detector {_e(ev['detector'])}?</p>"))

    s.append(("Data", f"<p>{_f(ev['n_epochs'])} exposures between {_e(dates[0][:10] if dates else 'n/a')} and "
              f"{_e(dates[-1][:10] if dates else 'n/a')}; archive answer: <code>{_e(ev['archive_status'])}</code>; "
              f"failed downloads: {_f(len(ev['failed_downloads']))}.</p>"
              + _table(["release", "DOI", "exposures"], [[_e(r), _link('https://doi.org/' + d, d), n] for (r, d), n in sorted(dois.items())])
              + _table(["archive query", "sha256 of the raw answer"],
                       [[_link(q["url"], q["release"]), f"<code>{_e(q['sha256'])}</code>"] for q in ev["archive_queries"]])))

    # We count only reject-level issues, so warnings do not inflate the list of excluded exposures.
    issues = Counter(i["code"] for e in ev["epochs"] for i in e["issues"] if i["severity"] == "reject")
    s.append(("Filtering and refusals",
              f"<p>{_f(ev['n_usable'])} of {_f(ev['n_epochs'])} exposures are usable. A pair is compared only "
              f"when the wavelength shift is at most {_f(cfg['max_wavelength_shift_fraction_of_bandwidth'])} of a "
              f"channel width and no pixel in the {_f(cfg['aperture_radius_px'], 1)}-px aperture carries a bad flag.</p>"
              + _table(["exposure rejected because", "exposures"], [[_e(k), v] for k, v in issues.most_common()])
              + _table(["pair refused because", "pairs"], [[_e(k), v] for k, v in sorted(ev["refused_pairs"].items(), key=lambda kv: -kv[1])])
              + f"<p>Bad flag planes: <code>{_e(', '.join(cfg['bad_flag_planes']))}</code>.</p>"))

    rows = [[_e(c["a"]), _e(c["b"]), c["dt_days"], c["lambda_a_um"], f"{_f(c['flux_a']['flux'])} ± {_f(c['flux_a']['flux_err'])}",
             f"{_f(c['flux_b']['flux'])} ± {_f(c['flux_b']['flux_err'])}", c["flux_ratio"] if c["flux_ratio_valid"] else _e(calibration_floor.RATIO_NA), c["significance"],
             "<b>change</b>" if c["changed"] else "no"] for c in annotated_pairs(comps)]
    verdict = (f"{len(changed)} of {len(comps)} valid pairs differ by at least {_f(cfg['detection_sigma'], 1)}σ."
               if comps else "No pair passed the checks, so the tool makes no brightness claim for this target.")
    s.append(("Measurement", f"<p data-testid='report-floors'>{_e(floor_text.pair_sentence(comps))}</p><p>{_e(floor_text.control_sentence())}</p>"
              f"<p><b>{_e(verdict)}</b> Aperture photometry, radius {_f(cfg['aperture_radius_px'], 1)} px, "
              f"sky annulus {_f(cfg['sky_annulus_px'][0], 1)}-{_f(cfg['sky_annulus_px'][1], 1)} px, after reprojecting one "
              f"epoch onto the other.</p>"
              + (_table(["epoch a", "epoch b", "dt (d)", "λ (µm)", "flux a", "flux b", "ratio b/a", "σ", "verdict"], rows) if rows else "")))

    u = ["<p>Each pair's error combines both epochs' pipeline variances, propagated through the aperture "
         "and the reprojection.</p>"]
    nt = (vt or {}).get("null_test", {})
    # We state explicitly when no same-visit pair exists, because then the noise check cannot be made.
    if vt and not nt.get("n"):
        u.append(f"<p>Blank-sky null test: no blank position could be measured (n = {_f(nt.get('n', 0))}), so no noise check is possible here.</p>")
    if nt.get("n"):
        u.append(f"<p>Blank-sky null test (the same photometry at empty positions of the valid pairs): n = {_f(nt['n'])}, mean "
                 f"{_f(nt['mean'])}σ, std {_f(nt['std'])}, robust std {_f(nt['robust_std'])}, fraction beyond "
                 f"5σ {_f(nt['frac_abs_over_5'])}.</p>")
        inj = vt.get("injection_SIMULATED", [])
        if inj:
            u.append("<p><b>SIMULATED</b> injections into the real cutouts (recovered fraction by injected S/N):</p>"
                     + _table(["injected S/N", "n", "recovered"], [[i["snr_injected"], i["n"], i["recovered_fraction"]] for i in inj]))
    if rob:
        tr = rob.get("trials")
        if tr:
            u.append(f"<p>Look-elsewhere: {_f(tr['n_tests'])} tests; chance of any false alarm at the threshold "
                     f"{_f(tr['p_any_false_alarm'], 3)}; Bonferroni-equivalent threshold {_f(tr['sigma_bonferroni'])} sigma.</p>")
    s.append(("Uncertainty", "".join(u)))

    ctrl = [[_e(c["a"]), _e(c["b"]), c["control_star"]["ratio"], c["control_star"]["significance"],
             c["centroid_shift_arcsec"]["total"]] for c in comps if c.get("control_star")]
    cx = []
    if ctrl:
        cx.append("<p>A field star measured the same way in every pair must not change:</p>"
                  + _table(["epoch a", "epoch b", "control ratio", "control σ", "target centroid shift (arcsec)"], ctrl))
    if rob and rob.get("verdict"):
        cx.append(f"<p>Robustness over the aperture/annulus/mask/calibration grid: <code>{_e(json.dumps(rob['verdict']))[:600]}</code></p>")
    if not cx:
        cx.append("<p>No valid pair, so there is no pair-level control; the refusal itself is the result.</p>")
    s.append(("Controls", "".join(cx)))

    s.append(("Limitations", "<ul><li>Fixed circular aperture, not PSF fitting; a change in PSF width between "
              "visits leaks into the ratio for small apertures (see the robustness grid).</li>"
              "<li>Only pairs at matching wavelength are compared, so most possible pairs are refused by design.</li>"
              "<li>Fluxes are in MJy/sr summed over aperture pixels; the ratio is the claim, not an absolute calibration.</li>"
              "<li>Photometry is taken at one fixed sky position; a star that has moved out of the aperture is not followed.</li></ul>"))

    cut = [e["provenance"]["cutout"]["url"] for e in ev["epochs"] if e["provenance"].get("cutout")]
    s.append(("Links", "<ul>" + "".join(f"<li>{_link('https://doi.org/' + d, d)} ({_e(r)})</li>" for r, d in sorted(dois))
              + f"<li>Reproduction bundle: <code>/reproduce/{_e(case)}.zip</code></li></ul>"
              + f"<details><summary>{len(cut)} cutout URLs</summary><ul>"
              + "".join(f"<li>{_link(u)}</li>" for u in cut) + "</ul></details>"))
    return s


# Report sections for the moving-object case, built from its evidence file.
def _motion_sections(evidence_dir: Path) -> list[tuple[str, str]]:
    ev = _load(CASES["kleopatra"]["evidence"], evidence_dir)
    st, fm = ev["settings"], ev["fitted_motion"]
    res = ev["residuals_vs_horizons_spherex_arcsec"]["linked_track_members"]
    geo = ev["residuals_vs_horizons_geocentric_arcsec"]["all_detections_near_prediction"]
    dois = Counter(e["doi"] for e in ev["exposures"])
    s = []
    s.append(("Question", f"<p>{_e(ev['experiment'])}.</p><p>Claim: {_e(ev['claim'])}.</p>"))
    s.append(("Data", f"<p>{_e(ev['object'])}; {_f(ev['archive']['n_exposures_in_window'])} SPHEREx exposures in MJD "
              f"{_f(ev['field']['window_mjd'][0], 2)}-{_f(ev['field']['window_mjd'][1], 2)}, cutouts of "
              f"{_f(ev['field']['cutout_size_deg'], 3)} deg. Ephemeris: JPL Horizons at SPHEREx "
              f"(<code>{_e(ev['horizons']['observer_spherex'])}</code>).</p>"
              + _table(["DOI", "exposures"], [[_link('https://doi.org/' + d, d), n] for d, n in sorted(dois.items())])
              + _table(["archive query", "sha256"], [[_link(q["url"], q["release"]), f"<code>{_e(q['sha256'])}</code>"] for q in ev["archive"]["queries"]])))
    pf = ev["pipeline_flag_finding"]
    s.append(("Filtering and refusals", f"<p>Blind search first: {_f(ev['blind_search']['n_detections'])} detections at "
              f"{_f(st['nsigma'], 1)}σ, {_f(ev['blind_search']['n_static'])} removed as static (within "
              f"{_f(st['static_radius_arcsec'], 1)} arcsec over at least {_f(st['min_dt_static_hours'], 1)} h); links need "
              f"{_f(st['min_visits'])} visits and rates {_f(st['v_min_arcsec_h'], 1)}-{_f(st['v_max_arcsec_h'], 1)} arcsec/h.</p>"
              f"<p>{_e(pf['what'])}: {_f(pf['n_with_outlier'])} of {_f(pf['n_exposures'])}. {_e(pf['consequence'])}.</p>"))
    tr = ev["blind_search"]["tracks"]
    s.append(("Measurement", _table(["track", "detections", "visits", "rate RA cosDec (\"/h)", "rate Dec (\"/h)", "fit rms (\")", "median offset from Horizons (\")", "matches Horizons"],
                                    [[t["track"], t["n_detections"], t["n_visits"], t["rate_ra_cosdec_arcsec_h"], t["rate_dec_arcsec_h"], t["fit_rms_arcsec"], t["median_offset_from_horizons_arcsec"], t["matches_horizons"]] for t in tr])
              + f"<p>Fitted rate {_f(fm['measured_rate_arcsec_h']['ra_cosdec'], 4)}, {_f(fm['measured_rate_arcsec_h']['dec'], 4)} arcsec/h; "
              f"Horizons with the same model {_f(fm['horizons_same_model_rate_arcsec_h']['ra_cosdec'], 4)}, "
              f"{_f(fm['horizons_same_model_rate_arcsec_h']['dec'], 4)} arcsec/h.</p>"))
    fl = ev["astrometric_floor_field_stars"]
    s.append(("Uncertainty", f"<p>Rate difference {_f(fm['rate_difference_arcsec_h']['sigma_ra_cosdec'])}σ (RA) and "
              f"{_f(fm['rate_difference_arcsec_h']['sigma_dec'])}σ (Dec); rate errors "
              f"{_f(fm['measured_rate_arcsec_h']['err_ra_cosdec'], 4)} arcsec/h. Residuals of the {_f(res['n'])} linked detections: "
              f"rms {_f(res['rms_ra_cosdec'])}\" (RA cos Dec), {_f(res['rms_dec'])}\" (Dec), median total {_f(res['median_total'])}\". "
              f"Field-star floor (S/N >= 20): {_f(fl['floor_arcsec_bright_snr_ge_20'])}\" from {_f(fl['n_stars'])} stars.</p>"))
    inj = ev["simulated_injection_recovery"]
    fp = ev["simulated_false_positive_tests"]
    s.append(("Controls", f"<p>Parallax control: against a <i>geocentric</i> ephemeris the median residual grows to "
              f"{_f(geo['median_total'])}\", as expected for an observer in low Earth orbit.</p>"
              f"<p>Tracks not matching Kleopatra: {_f(ev['blind_search']['n_tracks_not_matching_kleopatra'])} (vetted in the follow-up evidence).</p>"
              "<p><b>SIMULATED</b> movers injected into the real cutouts:</p>"
              + _table(["S/N", "speed (\"/h)", "trials in frame", "recovered", "rate"], [[i["snr"], i["speed_arcsec_h"], i["trials_with_ge_3_visits_in_frame"], i["recovered"], i["recovery_rate"]] for i in inj])
              + f"<p><b>{_e(fp['label'])}</b> time-shuffled real data: {_f(fp['time_shuffled_real_data']['runs_with_any_track'])} of "
              f"{_f(fp['time_shuffled_real_data']['runs'])} runs give a 3-visit link, {_f(fp['time_shuffled_real_data']['runs_with_track_ge_5_visits'])} a 5-visit one.</p>"))
    s.append(("Limitations", "<ul>" + "".join(f"<li>{_e(x)}</li>" for x in ev["limitations"]) + "</ul>"))
    s.append(("Links", "<ul>" + "".join(f"<li>{_link('https://doi.org/' + d, d)}</li>" for d in sorted(dois))
              + f"<li>{_link(ev['horizons']['api'], 'JPL Horizons API')}</li><li>Reproduction bundle: <code>/reproduce/kleopatra.zip</code></li></ul>"
              + f"<details><summary>{len(ev['exposures'])} cutout URLs</summary><ul>"
              + "".join(f"<li>{_link(e['cutout_url'])}</li>" for e in ev["exposures"]) + "</ul></details>"))
    return s


FONT_DIR = Path(__file__).resolve().parent / "fonts"
_FONTS = (("regular", "normal", "normal"), ("bold", "normal", "bold"), ("italic", "italic", "normal"))


def _font_css() -> str:
    """The serif face as base64 @font-face rules: the report stays one self-contained file and loads nothing from the network."""
    out = []
    for name, style, weight in _FONTS:
        f = FONT_DIR / f"lmroman10-{name}.woff"
        if f.exists():
            out.append("@font-face{font-family:'LM Roman';font-style:%s;font-weight:%s;src:url(data:font/woff;base64,%s) format('woff')}"
                       % (style, weight, base64.b64encode(f.read_bytes()).decode()))
    return "".join(out)


CSS = """body{font:17px/1.55 'LM Roman','Latin Modern Roman','Times New Roman',Georgia,serif;max-width:46rem;margin:0 auto;padding:1.2rem;color:#111;background:#fff;counter-reset:sec fig}
h1{font-size:1.7rem;font-weight:normal;text-align:center;margin:1.2rem 0 .3rem}
h2{font-size:1.2rem;margin:1.8rem 0 .4rem;counter-increment:sec}h2::before{content:counter(sec) "\\2002"}
.banner{font-style:italic;font-size:.9rem;text-align:center;color:#333;margin:.2rem 0 1.2rem}
table{border-collapse:collapse;margin:.6rem auto;font-size:.82rem;display:block;overflow-x:auto;border-top:1.5px solid #111;border-bottom:1.5px solid #111}
th{border-bottom:1px solid #111;text-align:left;padding:.2rem .5rem;font-weight:bold}td{padding:.15rem .5rem;text-align:left;white-space:nowrap}
code{font-family:ui-monospace,Menlo,monospace;font-size:.76rem;word-break:break-all}a{color:#0b4f8a}
figure{margin:1rem 0;text-align:center;counter-increment:fig}img{max-width:100%}
figcaption{font-size:.88rem;text-align:left;color:#222}figcaption::before{content:"Figure " counter(fig) ". ";font-weight:bold}
sup a{text-decoration:none}ol.notes{font-size:.82rem;padding-left:1.4rem}ol.notes li{margin:.2rem 0;word-break:break-word}
footer{margin-top:2rem;font-size:.8rem;color:#444;border-top:1px solid #bbb;padding-top:.4rem}
@page{margin:2cm}
@media print{body{font-size:11pt;max-width:none;padding:0}details{display:none}table{display:table;font-size:.7rem;overflow:visible}td,th{white-space:normal}
a{color:#111;text-decoration:none}h2,figure{break-inside:avoid}h2{break-after:avoid}}"""

_CAPTIONS = {
    "epochs": "Position of every exposure in time and wavelength at the target, and whether it passed the quality checks.",
    "pairs": "Flux difference of every valid pair with its propagated error, and the same quantity for a field star measured the same way.",
    "residuals": "Measured position minus the Horizons position at SPHEREx, in arcseconds, against time since the first detection.",
}


def _notes(evidence_file: str, sha: str, secs: list[tuple[str, str]]) -> str:
    """Numbered notes for the sources: the evidence file with its hash, then every DOI and archive query found in the sections."""
    import re
    notes = [f"Evidence file <code>submission/evidence/{_e(evidence_file)}</code>, sha256 <code>{sha}</code>."]
    seen = set()
    for _, c in secs:
        for m in re.finditer(r'<a href="(https://doi\.org/[^"]+)">', c):
            u = html.unescape(m.group(1))
            if u not in seen:
                seen.add(u)
                notes.append(f"Dataset DOI: {_link(u)}.")
    for _, c in secs:
        for m in re.finditer(r'<a href="(https?://[^"]+(?:SIA|TAP|sync|query|api)[^"]*)">', c):
            u = html.unescape(m.group(1))
            if u not in seen and "doi.org" not in u:
                seen.add(u)
                notes.append(f"Archive source: {_link(u)}.")
    return '<h2 id="notes-title" style="counter-increment:none"></h2><ol class="notes">' + "".join(f'<li id="fn{i}">{n}</li>' for i, n in enumerate(notes, 1)) + "</ol>"


# Assemble the full HTML report for one case.
def render_html(case: str, evidence_dir: Path = EVIDENCE) -> str:
    spec = CASES[case]
    secs = _motion_sections(evidence_dir) if spec["kind"] == "motion" else _change_sections(case, evidence_dir)
    figs = figures(case, evidence_dir)
    imgs = "".join(f'<figure><img alt="{_e(_CAPTIONS.get(n, n))}" src="data:image/png;base64,{base64.b64encode(b).decode()}">'
                   f'<figcaption>{_e(_CAPTIONS.get(n, n))}</figcaption></figure>' for n, b in figs.items())
    body = "".join(f"<h2>{_e(t)}</h2>{c}" + (imgs if t == "Measurement" else "") for t, c in secs)
    src = evidence_dir / spec["evidence"]
    sha = hashlib.sha256(src.read_bytes()).hexdigest()
    notes = _notes(spec["evidence"], sha, secs).replace('<h2 id="notes-title" style="counter-increment:none"></h2>',
                                                        '<h2 id="notes-title" style="counter-increment:none">Notes</h2>')
    return (f"<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" "
            f"content=\"width=device-width,initial-scale=1\"><title>{_e(spec['title'])}</title><style>{_font_css()}{CSS}</style></head>"
            f"<body><h1>{_e(spec['title'])}</h1><p class=\"banner\">{_e(BANNER)} Source: "
            f"<code>submission/evidence/{_e(spec['evidence'])}</code>, sha256 <code>{sha}</code>"
            f"<sup><a href=\"#fn1\">1</a></sup>.</p>{body}{notes}"
            f"<footer>HIPPARCHUS mini report, built from the evidence file above.</footer></body></html>")


# Find a browser that can print HTML to PDF, or None.
def pdf_tool() -> str | None:
    for name in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable"):
        p = shutil.which(name)
        if p:
            return p
    return None


def to_pdf(html_path: Path, pdf_path: Path) -> bool:
    """Print with headless Chrome if present. Returns False when no tool is installed."""
    tool = pdf_tool()
    if not tool:
        return False
    subprocess.run([tool, "--headless", "--disable-gpu", "--no-sandbox", "--no-pdf-header-footer",
                    f"--print-to-pdf={pdf_path}", html_path.resolve().as_uri()],
                   capture_output=True, timeout=120, check=False)
    return pdf_path.exists() and pdf_path.stat().st_size > 0


# Write the HTML (and optionally PDF) reports for the chosen cases and return what was written.
def export(cases=None, out_dir: Path = REPORT_DIR, evidence_dir: Path = EVIDENCE, pdf: bool = True) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    done = {}
    for c in cases or CASES:
        h = out_dir / f"{c}.html"
        h.write_text(render_html(c, evidence_dir))
        done[c] = {"html": str(h), "pdf": None}
        if pdf:
            p = out_dir / f"{c}.pdf"
            if to_pdf(h, p):
                done[c]["pdf"] = str(p)
    return done


if __name__ == "__main__":
    r = export()
    for c, v in r.items():
        print(c, v["html"], v["pdf"] or "(no PDF: no headless Chrome/Chromium found)")
