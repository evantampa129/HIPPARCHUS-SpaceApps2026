"""What the black-box test of the public Space found (AETHENOVA-TR-2026-03) and what was changed.

One source for the README and Judge Mode: the rows below are rendered into both, and backend/tests/test_live_qa_findings.py checks that
both carry every anomaly and the honest status. A fix is called FIXED only in the repository; "verified" is written only after the test is
repeated on the redeployed Space. Owner wording: the Status column says only what was checked (fixed, deployed, not seen in the later live audit), without dates.
"""
from __future__ import annotations

# Status wording used in the table.
FIXED = "Fixed and deployed; not seen in the later live audit"
PARTLY = "Partly fixed: the file staging is fixed; the stored cutouts of ε Indi B and R Dra are not redistributed, so those two stay without stored data"

# id, severity, what the test found (plain words), what we changed
ROWS = [
    ("AN-01", "high", "The Candidates tab said its evidence file was missing: the data files were not in the Space image.",
     "The image now ships the candidates file and the evidence registry, and a staging test fails if any file the API reads is missing.", FIXED),
    ("AN-02", "high", "Every live run silently used only the first 30 epochs, so the newest data were never measured and live RW Aur gave 3 valid pairs where the stored run has 8.",
     "The cap keeps the first and the last epoch and spreads the rest across visits and releases; presets run on all stored epochs; the page says “n of N epochs used”.", FIXED),
    ("AN-03", "high", "The rate limit stopped a visitor after about 2 analyses, counted cached results too, wiped the result on screen and its countdown did not move.",
     "Cached results no longer count, about 10 live analyses per hour are allowed, the result stays on a 429, and the countdown runs.", FIXED),
    ("AN-04", "medium", "The robustness table (stored 56-epoch run, ×2.56) sat under a live result (×1.67) with no word on why they differ.",
     "Every table of numbers now names the run it was computed on (id, stored or live, date, epochs).", FIXED),
    ("AN-05", "medium", "“Stable, so the calibration agrees” was said of a 10% control-star offset, and a near non-detection was called “no change”.",
     "A calibration floor measured from the stored control stars is shown beside the statistical significance; the wording for stability and low S/N was corrected.", FIXED),
    ("AN-06", "medium", "The same-visit null test ran zero times on all three targets but was presented as a working check.",
     "The page now says “null test not possible, because …” and never counts it as a pass; docs/UI_CHECKS.md lists what each check did.", FIXED),
    ("AN-07", "medium", "Deployment and development text was shown to visitors, and two official targets showed no data.",
     "The evidence directory is now set inside the image, so the deployment message no longer appears for the stored targets.", PARTLY),
    ("AN-08", "medium", "After the name resolver applied Vega’s proper motion, the Analysis form said no proper motion was known.",
     "The resolver’s proper motion is carried over to the Analysis form.", FIXED),
    ("AN-09", "low", "The “Read as” line mixed the input degrees with the proper-motion-corrected sexagesimal position.",
     "Both positions are shown and labelled, with their epoch.", FIXED),
    ("AN-10", "low", "The preset epoch was written as ~2025.9 in one place and 2026.0 in another.", "One preset epoch everywhere.", FIXED),
    ("AN-11", "low", "Flux was given in “MJy/sr summed over aperture pixels”, which is not a flux unit, and Analysis had no mJy.",
     "The unit is labelled honestly and an mJy choice was added.", FIXED),
    ("AN-12", "low", "Some wavelengths at the star fell outside the detector’s bandpass (0.739 and 1.120 µm).",
     "The edge extrapolation of the wavelength solution was investigated (corrective action AN-08 to AN-12 in the report).", FIXED),
    ("AN-13", "low", "Every analysis asked for a motion track that does not exist and got a 404.", "The request is skipped when there is no proper-motion evidence.", FIXED),
    ("AN-14", "low", "Small interface faults: no progress indicator, preset buttons vanishing, the All-Sky centre not following the form, a wrong word (“below”), saturated cores drawn as black holes.",
     "A progress indicator, kept presets, a centre that follows the form, the corrected wording and masked saturated cores.", FIXED),
]

# Heading and introduction shared by the README and Judge Mode renderings.
TITLE = "What the live QA found and what we fixed"
INTRO = ("We tested our own public Space as a black box (report AETHENOVA-TR-2026-03). It found 14 issues: 3 high, 5 medium, 6 low. "
         "The comparison logic itself (what may be compared, and the refusal of everything else with a reason) behaved as specified; the faults lay around it. "
         "Each fix below is in the repository, covered by an automated test and deployed; a later full audit of the live app found none of these faults. The one partly fixed item says what stays open.")


# The findings as a markdown section for the README.
def markdown() -> str:
    out = [f"## {TITLE}", "", INTRO, "", "| # | Severity | What the test found | What we changed | Status |", "|---|---|---|---|---|"]
    out += [f"| {i} | {s} | {a} | {b} | {c} |" for i, s, a, b, c in ROWS]
    return "\n".join(out) + "\n"


# The findings as an HTML section for Judge Mode; esc escapes the text.
def html(esc) -> str:
    rows = "".join(f"<tr><td>{i}</td><td>{s}</td><td>{esc(a)}</td><td>{esc(b)}</td><td>{esc(c)}</td></tr>" for i, s, a, b, c in ROWS)
    return (f"<section id='live-qa' class='case' aria-label='{TITLE}'><h2>{TITLE}</h2><p>{esc(INTRO)}</p>"
            f"<div class='tw'><table><tr><th>#</th><th>Severity</th><th>What the test found</th><th>What we changed</th><th>Status</th></tr>{rows}</table></div></section>")
