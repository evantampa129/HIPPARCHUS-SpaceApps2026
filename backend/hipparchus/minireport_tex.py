"""Scientific-paper style LaTeX report per validated case, generated from the evidence JSON.

Pipeline stage: EXPLAIN (per-case report).
Inputs : Evidence JSON under submission/evidence and the matplotlib figures of minireport.figures.
Outputs: One LaTeX source (article class, serif, numbered sections Data, Method, Result, Checks, Limits,
         References), its figures, and a PDF when latexmk is installed.

Every number in the text is read from the evidence at build time; the prose around it holds none, and
the sentences that state a verdict are chosen from the evidence (valid pairs or none, changed or not).
The HTML reports stay the default for the app; this module only writes the paper version.

    python -m hipparchus.minireport_tex            # all cases -> submission/bundles/reports/<case>.pdf
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import unicodedata
from collections import Counter
from pathlib import Path

from hipparchus import calibration_floor, floor_text, minireport
from hipparchus.bundle import CASES, EVIDENCE, ROOT
from hipparchus.display_verdict import report_word, run_verdict, verdict_sentence

REPORT_DIR = ROOT / "submission" / "bundles" / "reports"

_SPECIAL = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_",
            "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}
_UNICODE = {"±": r"$\pm$", "σ": r"$\sigma$", "µ": r"$\mu$", "μ": r"$\mu$", "×": r"$\times$", "≥": r"$\geq$", "≤": r"$\leq$",
            "→": r"$\rightarrow$", "−": r"$-$", "–": "--", "—": "---", "’": "'", "‘": "`", "“": "``", "”": "''", "°": r"$^\circ$",
            "λ": r"$\lambda$", "Δ": r"$\Delta$", "≈": r"$\approx$", "·": r"$\cdot$", "′": "'", "″": "''"}


def esc(s) -> str:
    """Escape a string for LaTeX (pdflatex, T1): specials, a few symbols, everything else folded to ASCII."""
    out = []
    for ch in str(s):
        if ch in _SPECIAL:
            out.append(_SPECIAL[ch])
        elif ch in _UNICODE:
            out.append(_UNICODE[ch])
        elif ord(ch) < 128:
            out.append(ch)
        else:
            out.append(unicodedata.normalize("NFKD", ch).encode("ascii", "ignore").decode())
    return "".join(out)


def num(x, nd: int = 2) -> str:
    """A number as the report prints it (same rule as the HTML report), with a typeset minus sign."""
    s = minireport._f(x, nd).replace("\u2212", "-")
    if x is None or isinstance(x, bool):
        return esc(s)
    if "e" in s:
        mant, exp = s.split("e")
        return esc(mant).replace("-", "$-$") + r"$\times 10^{" + str(int(exp)) + "}$"
    return s.replace("-", "$-$")


def mono(s) -> str:
    """Typewriter text that may break at any character (hashes, identifiers)."""
    raw = str(s)
    return r"{\ttfamily\small " + "\\allowbreak ".join(esc(raw[i:i + 8]) for i in range(0, len(raw), 8)) + "}"


# LaTeX \url command with the characters that break it escaped.
def url(u: str) -> str:
    return r"\url{" + str(u).replace("%", r"\%").replace("#", r"\#") + "}"


# LaTeX table with a caption placeholder, built from a header row and body rows.
def table(head: list[str], rows: list[list], align: str | None = None, small: str = r"\small") -> str:
    align = align or "l" * len(head)
    body = "\n".join(" & ".join(c if isinstance(c, str) else num(c) for c in r) + r" \\" for r in rows)
    return (f"\\begin{{table}}[ht]\n\\centering{small}\n\\begin{{tabular}}{{{align}}}\n\\toprule\n"
            + " & ".join(h if "$" in h else esc(h) for h in head) + " \\\\\n\\midrule\n" + body + "\n\\bottomrule\n\\end{tabular}\n"
            "\\caption{@CAP@}\n\\end{table}\n")


# Collects the LaTeX source of a report piece by piece.
class _Paper:
    def __init__(self) -> None:
        self.parts: list[str] = []
        self.tables = 0

    def section(self, title: str) -> None:
        self.parts.append(f"\\section{{{esc(title)}}}\n")

    def p(self, text: str) -> None:
        self.parts.append(text + "\n\n")

    def table(self, caption: str, head: list[str], rows: list[list], align: str | None = None, small: str = r"\small") -> None:
        if rows:
            self.parts.append(table(head, rows, align, small).replace("@CAP@", caption) + "\n")

    def figure(self, name: str, caption: str) -> None:
        self.parts.append(f"\\begin{{figure}}[ht]\n\\centering\n\\includegraphics[width=\\linewidth]{{figures/{name}.png}}\n"
                          f"\\caption{{{caption}}}\n\\end{{figure}}\n\n")

    def items(self, items: list[str]) -> None:
        self.parts.append("\\begin{itemize}\n" + "\n".join(f"\\item {i}" for i in items) + "\n\\end{itemize}\n\n")

    def text(self) -> str:
        return "".join(self.parts)


PREAMBLE = r"""\documentclass[10pt,a4paper]{article}
\usepackage[T1]{fontenc}
\usepackage[utf8]{inputenc}
\usepackage{lmodern}
\usepackage{mathpazo}
\usepackage[margin=2.3cm]{geometry}
\usepackage{microtype}
\usepackage{booktabs}
\usepackage{graphicx}
\usepackage[font=small,labelfont=bf]{caption}
\usepackage{url}
\Urlmuskip=0mu\relax
\def\UrlBreaks{\do\/\do\-\do\.\do\_\do\=\do\?\do\&\do\:\do\a\do\b\do\c\do\d\do\e\do\f\do\0\do\1\do\2\do\3\do\4\do\5\do\6\do\7\do\8\do\9}
\usepackage[hidelinks]{hyperref}
\DeclareUnicodeCharacter{00B5}{\ensuremath{\mu}}
\DeclareUnicodeCharacter{03BC}{\ensuremath{\mu}}
\DeclareUnicodeCharacter{00D7}{\ensuremath{\times}}
\DeclareUnicodeCharacter{2265}{\ensuremath{\geq}}
\DeclareUnicodeCharacter{2264}{\ensuremath{\leq}}
\DeclareUnicodeCharacter{03C3}{\ensuremath{\sigma}}
\DeclareUnicodeCharacter{00B1}{\ensuremath{\pm}}
\DeclareUnicodeCharacter{2212}{\ensuremath{-}}
\setlength{\tabcolsep}{4pt}
\setlength{\parindent}{0pt}
\setlength{\parskip}{0.5em}
\sloppy
"""


def verdict_of(comps: list[dict]) -> str:
    """The run verdict of the app, from copies of the pairs with the calibration allowance added the way the live route adds it."""
    return run_verdict(minireport.annotated_pairs(comps))


def verdict_block(ev: dict) -> str:
    """The verdict word and its sentence for the top of the report, from the shared display rule (hipparchus.display_verdict, the rule of the app chip),
    with the numbers of the strongest valid pair (read from the evidence)."""
    comps = ev["comparisons"]
    pairs = minireport.annotated_pairs(comps)
    word = report_word(pairs)
    sentence = esc(verdict_sentence(pairs, ev["config"]["detection_sigma"]))
    if not comps:
        return f"\\noindent{{\\Large\\bfseries {esc(word)}.}}\\quad {sentence}\\par\\medskip\\hrule\\bigskip\n\n"
    best = max(pairs, key=lambda c: abs(c["significance"]))
    by = (f"$\\times${num(best['flux_ratio'])}" if best["flux_ratio_valid"] else "a ratio that is " + calibration_floor.RATIO_NA.replace("<", r"$<$"))
    strongest = (f"The strongest valid pair differs by {by} at {num(best['lambda_a_um'])} $\\mu$m "
                 f"over {num(best['dt_days'], 0)} days.")
    return f"\\noindent{{\\Large\\bfseries {esc(word)}.}}\\quad {strongest} {sentence}\\par\\medskip\\hrule\\bigskip\n\n"


# Load an evidence file through the HTML report loader.
def _load(name: str, evidence_dir: Path) -> dict | None:
    return minireport._load(name, evidence_dir)


# The name of the stored target a result belongs to (a stored result carries a target_evidence block), else None for a live run.
def stored_name(ev: dict) -> str | None:
    te = ev.get("target_evidence")
    return te.get("name") if isinstance(te, dict) and te.get("name") else None


def exposure_provenance(ev: dict) -> str:
    """How many exposures the archive returned and how many this result uses, and why (a live quick look is capped by the app)."""
    n = ev["n_epochs"]
    cap = ev.get("epoch_cap")
    if stored_name(ev):
        return f"This stored result uses {n} exposures from the stored archive listing."
    if cap and cap.get("available") is not None and cap["available"] > cap.get("used", n):
        return f"The archive returned {cap['available']} exposures; this live quick look uses {cap['used']}, the app's limit."
    return f"The archive returned {n} exposures and this live analysis uses all of them."


# Add the sections of a change-detection case to the paper.
def _change(case: str, evidence_dir: Path, P: _Paper) -> None:
    spec = CASES[case]
    ev = _load(spec["evidence"], evidence_dir)
    # A published case is always a stored result, even when its evidence file records the live run that made it.
    if not stored_name(ev) and ev.get("target", {}).get("name"):
        ev = {**ev, "target_evidence": {"name": ev["target"]["name"]}}
    val = _load("validation.json", evidence_dir) or {}
    vt = next((t for t in val.get("targets", []) if t["id"] == spec["target_id"]), None)
    rob = (_load("robustness.json", evidence_dir) or {}).get("targets", {}).get(spec["target_id"])
    _change_ev(ev, P, vt, rob, "submission/evidence/" + spec["evidence"])


def _change_ev(ev: dict, P: _Paper, vt: dict | None, rob: dict | None, source: str) -> None:
    """The sections of a brightness-change report from an evidence dict: a published case, or a live analysis (no target block, no validation)."""
    cfg = ev["config"]
    comps = ev["comparisons"]
    changed = [c for c in comps if c["changed"]]
    dates = sorted(e["date_obs"] for e in ev["epochs"])
    dois = Counter((e["provenance"]["obs"]["release"], e["provenance"]["obs"]["doi"]) for e in ev["epochs"])
    stored = stored_name(ev)
    t = ev.get("target") or {"name": stored or "the position", "ra": ev["ra"], "dec": ev["dec"],
                             "why": f"Stored result of {stored}." if stored else "Live analysis of a position chosen by the user."}

    P.p(verdict_block(ev))
    P.section("Data")
    P.p(f"{esc(t['why'])} We ask whether {esc(t['name'])} (RA {num(t['ra'], 4)}$^\\circ$, Dec {num(t['dec'], 4)}$^\\circ$) changed brightness "
        f"between SPHEREx visits, comparing only exposures that saw it at the same wavelength on detector {esc(ev['detector'])}.")
    P.p(f"{esc(exposure_provenance(ev))} The exposures were taken between {esc(dates[0][:10] if dates else 'n/a')} and "
        f"{esc(dates[-1][:10] if dates else 'n/a')} (archive answer: {mono(ev['archive_status'])}); {num(len(ev['failed_downloads']))} downloads failed. "
        f"The cutouts are read from the IRSA SPHEREx collections [\\ref{{ref:doi}}].")
    P.table("Exposures by data release.", ["release", "DOI", "exposures"],
            [[esc(r), mono(d), str(n)] for (r, d), n in sorted(dois.items())], "llr")
    P.figure("epochs", "Position of every exposure in time and wavelength at the target, and whether it passed the quality checks.")

    P.section("Method")
    issues = Counter(i["code"] for e in ev["epochs"] for i in e["issues"] if i["severity"] == "reject")
    P.p(f"{num(ev['n_usable'])} of {num(ev['n_epochs'])} exposures are usable. A pair of exposures is compared only when the wavelength at "
        f"the target differs by at most {num(cfg['max_wavelength_shift_fraction_of_bandwidth'])} of a channel width and no pixel in the "
        f"{num(cfg['aperture_radius_px'], 1)}-pixel aperture carries a bad flag. Fluxes are aperture sums of radius {num(cfg['aperture_radius_px'], 1)} pixels "
        f"with the sky taken from an annulus of {num(cfg['sky_annulus_px'][0], 1)} to {num(cfg['sky_annulus_px'][1], 1)} pixels, after reprojecting one "
        f"epoch onto the other. A change is flagged at {num(cfg['detection_sigma'], 1)}$\\sigma$ or more. The flag planes treated as bad are "
        f"{esc(', '.join(cfg['bad_flag_planes']))}.")
    P.table("Exposures rejected, by reason.", ["reason", "exposures"], [[esc(k), str(v)] for k, v in issues.most_common()], "lr")
    P.table("Pairs refused, by reason.", ["reason", "pairs"], [[esc(k), str(v)] for k, v in sorted(ev["refused_pairs"].items(), key=lambda kv: -kv[1])], "lr")

    P.section("Result")
    P.p(esc(floor_text.pair_sentence(comps)).replace("σ", r"$\sigma$"))
    P.p(esc(floor_text.control_sentence()))
    if comps:
        P.p(f"{num(len(changed))} of {num(len(comps))} valid pairs differ by at least {num(cfg['detection_sigma'], 1)}$\\sigma$.")
        rows = [[mono(c["a"]), mono(c["b"]), num(c["dt_days"]), num(c["lambda_a_um"], 3),
                 f"{num(c['flux_a']['flux'])}$\\pm${num(c['flux_a']['flux_err'])}", f"{num(c['flux_b']['flux'])}$\\pm${num(c['flux_b']['flux_err'])}",
                 num(c["flux_ratio"]) if c["flux_ratio_valid"] else "n/a", num(c["significance"]), "change" if c["changed"] else "no change"] for c in minireport.annotated_pairs(comps)]
        P.table("Valid pairs. Fluxes are in MJy/sr summed over aperture pixels; the ratio is the claim, not an absolute calibration. n/a: S/N below 5, the ratio is dominated by noise.",
                ["epoch a", "epoch b", "dt (d)", "$\\lambda$ ($\\mu$m)", "flux a", "flux b", "b/a", "$\\sigma$", "verdict"],
                rows, "llrrrrrrl", r"\scriptsize")
        P.figure("pairs", "Flux difference of every valid pair with its propagated error, and the same quantity for a field star measured the same way.")
    else:
        P.p("No pair passed the checks, so the tool makes no brightness claim for this target. The refusal is the result.")

    P.section("Checks")
    nt = (vt or {}).get("null_test", {})
    items = ["Each pair's error combines both epochs' pipeline variances, propagated through the aperture and the reprojection."]
    if vt and not nt.get("n"):
        items.append(f"Blank-sky null test: no blank position could be measured (n = {num(nt.get('n', 0))}), so no noise check is possible here.")
    if nt.get("n"):
        items.append(f"Blank-sky null test (the same photometry at empty positions of the valid pairs): n = {num(nt['n'])}, mean {num(nt['mean'])}$\\sigma$, "
                     f"standard deviation {num(nt['std'])}, robust standard deviation {num(nt['robust_std'])}, fraction beyond 5$\\sigma$ {num(nt['frac_abs_over_5'])}.")
    if rob and rob.get("trials"):
        tr = rob["trials"]
        items.append(f"Look-elsewhere: {num(tr['n_tests'])} tests; chance of any false alarm at the threshold {num(tr['p_any_false_alarm'], 3)}; "
                     f"Bonferroni-equivalent threshold {num(tr['sigma_bonferroni'])}$\\sigma$.")
    if rob and rob.get("verdict"):
        items.append(f"Robustness over the aperture, annulus, mask and calibration grid: {esc(json.dumps(rob['verdict']))}.")
    P.items(items)
    inj = (vt or {}).get("injection_SIMULATED", []) if nt.get("n") else []
    if inj:
        P.table("SIMULATED injections into the real cutouts: recovered fraction by injected S/N.", ["injected S/N", "n", "recovered"],
                [[num(i["snr_injected"]), num(i["n"]), num(i["recovered_fraction"])] for i in inj], "rrr")
    ctrl = [[mono(c["a"]), mono(c["b"]), num(c["control_star"]["ratio"]), num(c["control_star"]["significance"]),
             num(c["centroid_shift_arcsec"]["total"])] for c in comps if c.get("control_star")]
    if ctrl:
        P.table("A field star measured the same way in every pair must not change.",
                ["epoch a", "epoch b", "control ratio", "control $\\sigma$", "centroid shift (arcsec)"], ctrl, "llrrr", r"\scriptsize")
    elif not comps:
        P.p("There is no valid pair, so there is no pair-level control.")

    P.section("Limits")
    P.items(["The aperture is a fixed circle, not a PSF fit; a change in PSF width between visits leaks into the ratio for small apertures (see the robustness grid).",
             "Only pairs at matching wavelength are compared, so most possible pairs are refused by design.",
             "Fluxes are in MJy/sr summed over aperture pixels; the ratio is the claim, not an absolute calibration.",
             "Photometry is taken at one fixed sky position; a star that has moved out of the aperture is not followed."])

    cut = [e["provenance"]["cutout"]["url"] for e in ev["epochs"] if e["provenance"].get("cutout")]
    P.section("References")
    refs = [f"\\label{{ref:doi}}{esc(r)}, NASA/IPAC Infrared Science Archive, DOI {url('https://doi.org/' + d)}" for (r, d) in sorted(dois)]
    refs += [f"Archive query, {esc(q['release'])}: {url(q['url'])}; sha256 of the raw answer {mono(q['sha256'])}" for q in ev["archive_queries"]]
    refs.append(f"{num(len(cut))} cutout URLs and their checksums are listed in the evidence file {mono(source)}.")
    P.parts.append("\\begin{enumerate}\n" + "\n".join(f"\\item {r}" for r in refs) + "\n\\end{enumerate}\n\n")


# Add the sections of the moving-object case to the paper.
def _motion(evidence_dir: Path, P: _Paper) -> None:
    ev = _load(CASES["kleopatra"]["evidence"], evidence_dir)
    st, fm = ev["settings"], ev["fitted_motion"]
    res = ev["residuals_vs_horizons_spherex_arcsec"]["linked_track_members"]
    geo = ev["residuals_vs_horizons_geocentric_arcsec"]["all_detections_near_prediction"]
    dois = Counter(e["doi"] for e in ev["exposures"])
    pf = ev["pipeline_flag_finding"]
    fl = ev["astrometric_floor_field_stars"]
    inj = ev["simulated_injection_recovery"]
    fp = ev["simulated_false_positive_tests"]["time_shuffled_real_data"]

    P.section("Data")
    P.p(f"{esc(ev['experiment'])}. Claim: {esc(ev['claim'])}. The object is {esc(ev['object'])}; the archive holds {num(ev['archive']['n_exposures_in_window'])} "
        f"SPHEREx exposures in MJD {num(ev['field']['window_mjd'][0])} to {num(ev['field']['window_mjd'][1])}, cut out at {num(ev['field']['cutout_size_deg'], 3)}$^\\circ$. "
        f"The ephemeris is JPL Horizons at the SPHEREx position ({mono(ev['horizons']['observer_spherex'])}) [\\ref{{ref:doi}}].")
    P.table("Exposures by DOI.", ["DOI", "exposures"], [[mono(d), str(n)] for d, n in sorted(dois.items())], "lr")
    P.figure("residuals", "Measured position minus the Horizons position at SPHEREx, in arcseconds, against time since the first detection.")

    P.section("Method")
    P.p(f"A blind search runs first: {num(ev['blind_search']['n_detections'])} detections at {num(st['nsigma'], 1)}$\\sigma$, of which "
        f"{num(ev['blind_search']['n_static'])} are removed as static (within {num(st['static_radius_arcsec'], 1)} arcsec over at least "
        f"{num(st['min_dt_static_hours'], 1)} h). Links need {num(st['min_visits'])} visits and rates of {num(st['v_min_arcsec_h'], 1)} to "
        f"{num(st['v_max_arcsec_h'], 1)} arcsec/h. {esc(pf['what'])}: {num(pf['n_with_outlier'])} of {num(pf['n_exposures'])}. {esc(pf['consequence'])}.")

    P.section("Result")
    tr = ev["blind_search"]["tracks"]
    P.table("Tracks found by the blind search.", ["track", "detections", "visits", "RA rate", "Dec rate", "rms", "offset", "match"],
            [[str(t["track"]), num(t["n_detections"]), num(t["n_visits"]), num(t["rate_ra_cosdec_arcsec_h"]), num(t["rate_dec_arcsec_h"]),
              num(t["fit_rms_arcsec"]), num(t["median_offset_from_horizons_arcsec"]), num(t["matches_horizons"])] for t in tr], "lrrrrrrl", r"\scriptsize")
    P.p(f"The fitted rate is {num(fm['measured_rate_arcsec_h']['ra_cosdec'], 4)} arcsec/h in RA cos Dec and {num(fm['measured_rate_arcsec_h']['dec'], 4)} arcsec/h in Dec; "
        f"Horizons with the same model gives {num(fm['horizons_same_model_rate_arcsec_h']['ra_cosdec'], 4)} and {num(fm['horizons_same_model_rate_arcsec_h']['dec'], 4)} arcsec/h. "
        f"The rate difference is {num(fm['rate_difference_arcsec_h']['sigma_ra_cosdec'])}$\\sigma$ in RA and {num(fm['rate_difference_arcsec_h']['sigma_dec'])}$\\sigma$ in Dec "
        f"(rate error {num(fm['measured_rate_arcsec_h']['err_ra_cosdec'], 4)} arcsec/h).")

    P.section("Checks")
    P.items([f"Residuals of the {num(res['n'])} linked detections: rms {num(res['rms_ra_cosdec'])} arcsec in RA cos Dec and {num(res['rms_dec'])} arcsec in Dec, median total {num(res['median_total'])} arcsec.",
             f"Field-star astrometric floor (S/N of at least 20): {num(fl['floor_arcsec_bright_snr_ge_20'])} arcsec from {num(fl['n_stars'])} stars.",
             f"Parallax control: against a geocentric ephemeris the median residual grows to {num(geo['median_total'])} arcsec, as expected for an observer in low Earth orbit.",
             f"Tracks not matching the object: {num(ev['blind_search']['n_tracks_not_matching_kleopatra'])}.",
             f"{esc(ev['simulated_false_positive_tests']['label'])}: in time-shuffled real data {num(fp['runs_with_any_track'])} of {num(fp['runs'])} runs give a 3-visit link and "
             f"{num(fp['runs_with_track_ge_5_visits'])} a 5-visit one."])
    P.table("SIMULATED movers injected into the real cutouts.", ["S/N", "speed (arcsec/h)", "trials in frame", "recovered", "rate"],
            [[num(i["snr"]), num(i["speed_arcsec_h"]), num(i["trials_with_ge_3_visits_in_frame"]), num(i["recovered"]), num(i["recovery_rate"])] for i in inj], "rrrrr")

    P.section("Limits")
    P.items([esc(x) for x in ev["limitations"]])
    P.section("References")
    refs = [f"\\label{{ref:doi}}SPHEREx data, DOI {url('https://doi.org/' + d)}" for d in sorted(dois)]
    refs.append(f"JPL Horizons API: {url(ev['horizons']['api'])}")
    refs += [f"Archive query, {esc(q['release'])}: {url(q['url'])}; sha256 of the raw answer {mono(q['sha256'])}" for q in ev["archive"]["queries"]]
    refs.append(f"{num(len(ev['exposures']))} cutout URLs are listed in the evidence file {mono('submission/evidence/' + CASES['kleopatra']['evidence'])}.")
    P.parts.append("\\begin{enumerate}\n" + "\n".join(f"\\item {r}" for r in refs) + "\n\\end{enumerate}\n\n")


def render_tex(case: str, evidence_dir: Path = EVIDENCE) -> str:
    """The LaTeX source of one case. Figures are referenced as figures/<name>.png (see figure_files)."""
    spec = CASES[case]
    P = _Paper()
    if spec["kind"] == "motion":
        _motion(evidence_dir, P)
    else:
        _change(case, evidence_dir, P)
    sha = hashlib.sha256((evidence_dir / spec["evidence"]).read_bytes()).hexdigest()
    return _wrap(spec["title"], "Built from the published evidence (cached, not recomputed).", "submission/evidence/" + spec["evidence"], sha, P.text())


# Wrap the body in the preamble, title and a note naming the source file and its hash.
def _wrap(title: str, note: str, source: str, sha: str, body: str) -> str:
    head = (PREAMBLE + f"\\title{{{esc(title)}}}\n\\author{{HIPPARCHUS, Team AETHENOVA}}\n\\date{{}}\n\\begin{{document}}\n\\maketitle\n"
            f"\\noindent\\textit{{{esc(note)} Source: {mono(source)}, sha256 {mono(sha)}.}}\n\n")
    return head + body + "\\end{document}\n"


def render_tex_live(ev: dict) -> str:
    """The LaTeX source of a live analysis (the JSON of /analysis/<id>/evidence.json). Nothing is recomputed; the text says it is not a published case."""
    P = _Paper()
    _change_ev(ev, P, None, None, "evidence.json")
    sha = hashlib.sha256(json.dumps(ev, indent=1, sort_keys=True).encode()).hexdigest()
    pos = f"RA {ev['ra']:.4f}, Dec {ev['dec']:.4f}, {ev['detector']}"
    stored = stored_name(ev)
    named = (ev.get("target") or {}).get("name")
    if named and not stored:
        return _wrap(f"HIPPARCHUS live analysis of {named}", "Live analysis of a preset target; not a published result and not recomputed here.", "evidence.json", sha, P.text())
    if stored:
        return _wrap(f"HIPPARCHUS: stored result of {stored}", f"This is the stored result of {stored}, built from checked stored files and not recomputed here.", "evidence.json", sha, P.text())
    return _wrap(f"HIPPARCHUS live analysis: {pos}", "Live analysis; not a published result and not recomputed here.", "evidence.json", sha, P.text())


def live_source_zip(ev: dict) -> bytes:
    """A zip with report.tex, its figures, the evidence JSON and a README: compile it with TeX on your own machine, or use Download PDF for the finished document."""
    import io
    import zipfile
    ev = {k: v for k, v in ev.items() if k != "generated_at"}   # a run date is never written into a download
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("report.tex", render_tex_live(ev))
        for name, data in minireport.figures_from_evidence(ev, "change").items():
            z.writestr(f"figures/{name}.png", data)
        z.writestr("evidence.json", json.dumps(ev, indent=1, allow_nan=False))
        z.writestr("README.txt", "Compile with:  latexmk -pdf report.tex\nNeeds a TeX distribution (article class, lmodern, booktabs, url, hyperref, microtype, mathpazo).\n"
                   "The numbers are read from evidence.json at the time of the analysis; " + ("this is the stored result of " + stored_name(ev) + "." if stored_name(ev) else "this is a live result, not a published case.") + "\n")
    return buf.getvalue()


def figure_files(case: str, evidence_dir: Path = EVIDENCE) -> dict[str, bytes]:
    """The PNG figures the source expects, keyed by the file name inside figures/."""
    return {f"{n}.png": b for n, b in minireport.figures(case, evidence_dir).items()}


# Path of the latexmk program, or None when it is not installed.
def latexmk_tool() -> str | None:
    return shutil.which("latexmk")


def build_pdf(case: str, pdf_path: Path, evidence_dir: Path = EVIDENCE) -> bool:
    """Compile with latexmk (pdflatex). Returns False when latexmk is not installed or the build fails."""
    tool = latexmk_tool()
    if not tool:
        return False
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d / "figures").mkdir()
        for name, data in figure_files(case, evidence_dir).items():
            (d / "figures" / name).write_bytes(data)
        (d / "report.tex").write_text(render_tex(case, evidence_dir))
        r = subprocess.run([tool, "-pdf", "-interaction=nonstopmode", "-halt-on-error", "-no-shell-escape", "report.tex"],
                           cwd=d, capture_output=True, text=True, timeout=300,
                           env={**os.environ, "SOURCE_DATE_EPOCH": "0", "FORCE_SOURCE_DATE": "1"})   # a fixed stamp in the PDF info, so no build date is stored
        out = d / "report.pdf"
        if r.returncode != 0 or not out.exists():
            raise RuntimeError(f"latexmk failed for {case}:\n{r.stdout[-1500:]}")
        pdf_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(out, pdf_path)
    return True


# Write the LaTeX (and PDF when possible) reports for the chosen cases and return what was written.
def export(cases=None, out_dir: Path = REPORT_DIR, evidence_dir: Path = EVIDENCE) -> dict:
    done = {}
    for c in cases or CASES:
        p = out_dir / f"{c}.pdf"
        done[c] = str(p) if build_pdf(c, p, evidence_dir) else None
    return done


if __name__ == "__main__":
    for c, v in export().items():
        print(c, v or "(no PDF: latexmk not found)")
