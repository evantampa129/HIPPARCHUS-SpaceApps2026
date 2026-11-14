"""Build the final 7-slide deck (editable PPTX) and its PDF: the problem, the idea, then one slide per judging
criterion (Impact, Creativity, Validity, Relevance, Presentation) answered with evidence.

    backend/.venv/bin/python presentation/build_deck.py

We read every number on the slides from submission/evidence/*.json at build
time, so the deck cannot drift from the report and the Judge Mode page.
"""

import csv
import json
import subprocess
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import qrcode  # noqa: E402
from pptx import Presentation  # noqa: E402
from pptx.dml.color import RGBColor  # noqa: E402
from pptx.enum.shapes import MSO_SHAPE  # noqa: E402
from pptx.util import Inches, Pt  # noqa: E402

HERE = Path(__file__).parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
import pdf_stamps  # noqa: E402
FIG = ROOT / "report" / "figures"
EVID = ROOT / "submission" / "evidence"
SCR = HERE / "screens"
ASSETS = HERE / "assets"
OUT = HERE / "HIPPARCHUS_AETHENOVA_FINAL.pptx"
DEMO = "https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/"
REPO = "https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026"
# Colours and type come from design/tokens.json (dark theme), the same file the app and Judge Mode use.
_tok = json.loads((ROOT / "design" / "tokens.json").read_text())["colors"]["dark"]
_h = lambda k: _tok[k].lstrip("#").upper()  # noqa: E731
BG, PANEL, TXT, MUTED, ACC, OK, WARN, BAD = (_h("bg"), _h("card"), _h("text"), _h("muted"), _h("accent"), _h("ok"), _h("warn"), _h("bad"))
FONT = "Inter"
TESTER = ROOT / "docs" / "img" / "tester"
LOGOS = ROOT / "docs" / "design" / "HIPPARCHUS_logos_cutout" / "logos"
BRAND = ROOT / "presentation" / "assets" / "brand"   # AI symbol WITH its watermark; wordmarks as typeset text (make_brand_assets.py)
MEMBERS = "Evangelos Tampachaniotis"  # we add team members ourselves; the script never invents them

ev = {p.stem: json.loads(p.read_text()) for p in EVID.glob("*.json")}
rob = ev["robustness_current_floor"]["targets"]  # NF-01: the checks with the current floors (the frozen robustness.json used the retired 12.5% floor)
rw = ev["rw_aur_spherex-d1"]
epsf = ev.get("epsf_check")
motion = ev.get("motion_check")

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]


def png(fig):
    # We keep vector PDFs in the report; the slides need raster copies.
    out = SCR / f"fig_{fig}.png"
    if not out.exists():
        subprocess.run(["pdftoppm", "-r", "220", "-png", "-singlefile", str(FIG / f"{fig}.pdf"),
                        str(out.with_suffix(""))], check=True)
    return out


def stability_png():
    """Heatmap of the RW Aur 'x1.5 at >= 5 sigma' claim over the settings grid."""
    out = SCR / "fig_stability.png"
    claim = next(c["claim"] for c in rob["rw_aur"]["claims"] if "1.5" in c["claim"])
    cfg = [c for c in rob["rw_aur"]["stability"] if c["mask"] == "as_flagged" and c["calibration"] == "none"]
    aps = sorted({c["r_ap"] for c in cfg})
    ann = sorted({tuple(c["annulus"]) for c in cfg})
    fig, ax = plt.subplots(figsize=(5.2, 3.3), facecolor="#" + PANEL)
    ax.set_facecolor("#" + PANEL)
    for i, a in enumerate(aps):
        for j, an in enumerate(ann):
            c = next(x for x in cfg if x["r_ap"] == a and tuple(x["annulus"]) == an)
            # We grey out settings where a pair was refused (flags inside the larger aperture): the
            # claim is not evaluated there, which is different from failing.
            if not c["complete"]:
                col, lab = "#3A4258", "not evaluated\n(pair refused)"
            else:
                col = "#2E8B57" if c["claim_holds"][claim] else "#B8860B"
                lab = f'x{c["strongest_ratio"]:.2f}\n{c["max_abs_sig"]:.0f}σ'
            ax.add_patch(plt.Rectangle((j, i), 0.94, 0.94, color=col))
            ax.text(j + 0.47, i + 0.47, lab, ha="center", va="center", color="white", fontsize=7.5)
    ax.set_xlim(0, len(ann)); ax.set_ylim(0, len(aps))
    ax.set_xticks([j + 0.47 for j in range(len(ann))], [f"sky {a[0]:g}–{a[1]:g} px" for a in ann], color="#" + TXT, fontsize=8)
    ax.set_yticks([i + 0.47 for i in range(len(aps))], [f"r = {a:g} px" for a in aps], color="#" + TXT, fontsize=8)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.tick_params(length=0)
    ax.set_title("RW Aur: strongest pair under each aperture / sky choice", color="#" + TXT, fontsize=9)
    fig.tight_layout()
    fig.savefig(out, dpi=220, facecolor=fig.get_facecolor())
    plt.close(fig)
    return out


def qr_png():
    out = SCR / "qr_demo.png"
    qrcode.make(DEMO, border=2).save(out)
    return out


def slide(title=None, kicker=None):
    s = prs.slides.add_slide(BLANK)
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = RGBColor.from_string(BG)
    if kicker:
        text(s, kicker, 0.6, 0.3, 12.1, 0.4, 12, color=ACC, bold=True)
    if title:
        text(s, title, 0.6, 0.62, 12.1, 0.9, 30, bold=True)
    # We put the data credit and the independence statement on every slide.
    text(s, "Data: NASA SPHEREx (DR1 doi:10.26131/IRSA678, QR3 doi:10.26131/IRSA662) via NASA/IPAC IRSA · Team AETHENOVA · "
            "NASA Space Apps Challenge 2026 · independent project, not endorsed by NASA",
         0.6, 7.05, 12.1, 0.35, 9, color=MUTED)
    return s


def text(s, body, x, y, w, h, size=18, bold=False, color=TXT):
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    for i, line in enumerate(body if isinstance(body, list) else [body]):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        txt, c, sz, b = (line + (None,) * 3)[:4] if isinstance(line, tuple) else (line, None, None, None)
        r = p.add_run()
        r.text = txt
        r.font.size = Pt(sz or size)
        r.font.bold = bold if b is None else b
        r.font.color.rgb = RGBColor.from_string(c or color)
        r.font.name = FONT
        p.space_after = Pt(6)
    return tb


def panel(s, x, y, w, h, color=PANEL):
    sh = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.fill.solid()
    sh.fill.fore_color.rgb = RGBColor.from_string(color)
    sh.line.fill.background()
    sh.adjustments[0] = 0.06
    return sh


def pic(s, path, x, y, w=None, h=None):
    return s.shapes.add_picture(str(path), Inches(x), Inches(y), Inches(w) if w else None, Inches(h) if h else None)


best = max(rw["comparisons"], key=lambda c: c["significance"])
# The one floor definition (submission/evidence/floor_pair_table.json): control-star floor, central and conservative; the retired 12.5% field-star floor is not used.
ft = ev["floor_pair_table"]
fcount = ft["n_at_or_above_rule"]
floor_line = (f"RW Aur, {ft['n_pairs']} valid pairs at ≥{ft['rule_sigma']:.0f}σ: {fcount['stat']}/{ft['n_pairs']} statistical · "
              f"{fcount['central']}/{ft['n_pairs']} with the central floor ({100 * ft['floor_central']:.1f}%) · "
              f"{fcount['conservative']}/{ft['n_pairs']} with the conservative floor ({100 * ft['floor_conservative']:.1f}%)")
n_pairs_rw = rw["n_epochs"] * (rw["n_epochs"] - 1) // 2   # every epoch pair; the refusal reasons overlap, so they are not summed
n_refused_all = sum(1 for _ in csv.DictReader((EVID / "refused_pairs.csv").open()))
claims = {c["claim"]: c for c in rob["rw_aur"]["claims"]}
c15 = next(v for k, v in claims.items() if "1.5" in k)
call = next(v for k, v in claims.items() if "every" in k)
cw = rob["wise0855"]["claims"][0]

naive = ev["naive_baseline"]["targets"]["rw_aur"]["naive_on_clean_epochs"]
pix = ev["naive_baseline_pixels"]["totals"]
pm = ev["proper_motion"]["targets"]
verdict = {t["id"]: t for t in ev["target_verdicts"]["targets"]}
bar = ev["barnard_spherex-d6"]
wi = ev["wise0855_spherex-d6"]

# 1. The problem
s = slide("A difference is not always a discovery", "1 · THE PROBLEM · HIPPARCHUS · PLANET X AND SPHEREx")
text(s, [("SPHEREx photographs the same star many times. Most comparisons between those photographs are unfair. "
          "HIPPARCHUS refuses those and shows the few it can trust.", ACC, 18, True),
         ("Most differences are the instrument, not the sky:", TXT, 16),
         ("•  Each visit sees the star at a different wavelength (linear variable filters).", TXT, 15),
         (f"•  Bright stars saturate: Barnard's Star is flagged in all {bar['n_epochs']} of its epochs.", TXT, 15),
         ("•  Zodiacal light changes with the season.", TXT, 15),
         (f"Subtracting naively calls {naive['naive_changes']} of {naive['clean_pairs']} clean RW Aur pairs a change at 5σ, "
          f"{naive['naive_changes_within_same_visit']} of {naive['same_visit_pairs']} taken minutes apart in one visit.", WARN, 15, True)],
     0.6, 1.55, 6.7, 4.6, 16)
text(s, [("Open the app: evantampa129-hipparchus.hf.space", ACC, 13, True)], 0.6, 6.55, 7.5, 0.4, 13)
pic(s, BRAND / "hipparchus_mark_light_watermarked.png", 0.6, 5.45, w=1.6)
pic(s, BRAND / "hipparchus_wordmark_light.png", 2.4, 5.95, w=2.0)
pic(s, ROOT / "docs" / "img" / "rw_aur_a.png", 7.6, 1.6, w=2.2)
pic(s, ROOT / "docs" / "img" / "rw_aur_b.png", 10.3, 1.6, w=2.2)
pic(s, ROOT / "docs" / "img" / "barnard_epoch.png", 8.95, 4.4, w=2.2)
dates = {e["obs_id"]: e["date_obs"][:10] for e in rw["epochs"]}
text(s, f'RW Aur, {dates[best["a"]]} vs {dates[best["b"]]} (real SPHEREx cutouts)', 7.6, 3.85, 5.2, 0.3, 10, color=MUTED)
text(s, "Barnard's Star: saturated, refused", 8.95, 6.65, 3, 0.3, 10, color=WARN)

# 2. Our idea
s = slide("Check first, then compare", "2 · OUR IDEA · OBSERVE → VERIFY → CHALLENGE → EXPLAIN")
steps = [("OBSERVE", "Live IRSA search of SPHEREx DR1 + QR3; server-side FITS cutouts with SHA-256 checksums.",
          f"RW Aur: {rw['n_epochs']} epochs on detector 1"),
         ("VERIFY", "Zodiacal light removed, wavelength read at the star, 18 flag planes, variance. Pair only same "
                    "detector and |Δλ| ≤ ½ channel.", f"RW Aur: {len(rw['comparisons'])} of {n_pairs_rw:,} pairs pass · Barnard: 0 of {bar['n_epochs']} epochs"),
         ("CHALLENGE", "Repeat with other apertures, sky annuli, masks, calibration, wavelength rules; drop each pair; "
                       "fit the SPHEREx ePSF as a second measurement.", f'"×1.5 at ≥5σ": {c15["n_holding"]}/{c15["n_checks"]} checks hold'),
         ("EXPLAIN", "Result with formal and systematic error, refusal reasons and an evidence file that rebuilds it.",
          floor_line)]
for i, (h, body, ex) in enumerate(steps):
    x = 0.6 + i * 3.08
    panel(s, x, 1.7, 2.9, 4.6)
    text(s, h, x + 0.2, 1.85, 2.5, 0.5, 18, bold=True, color=ACC)
    text(s, body, x + 0.2, 2.45, 2.55, 2.7, 14)
    text(s, ex, x + 0.2, 4.9, 2.55, 1.35, 11, color=OK)
text(s, "A refusal is a result: every pair that fails a check comes back with its reason, never as a silent gap.",
     0.6, 6.5, 12.1, 0.4, 14, color=ACC, bold=True)

# 3. IMPACT
s = slide("Impact: who it helps, and what is already in their hands", "3 · IMPACT")
who = [("SPHEREx researchers", f"Avoid false variability: {pix['naive_detections_on_refused_pairs']:,} of {pix['naive_detections']:,} naive "
        "detections fall on pairs the rule refuses."),
       ("Anyone checking their own pairs", f"Download all {n_refused_all:,} refused pairs of the three stars with reason codes (CSV, VOTable), "
        "or call check_pair(a, b)."),
       ("Students and teachers", "A 15-minute classroom activity and a tester kit, on real data, in Judge Mode or live."),
       ("Astronomers", "A one-page expert pack states the method, the limits and three open questions.")]
for i, (h, body) in enumerate(who):
    x, y = 0.6 + (i % 2) * 3.55, 1.6 + (i // 2) * 2.2
    panel(s, x, y, 3.4, 2.05)
    text(s, [(h, ACC, 14, True), (body, TXT, 11)], x + 0.15, y + 0.08, 3.1, 1.9, 11)
pic(s, TESTER / "01_home.png", 7.9, 1.6, w=4.6)
text(s, "The Home page of the new interface: three cases, each with its evidence.", 7.9, 4.85, 4.9, 0.4, 10, color=MUTED)
text(s, [("Pilot use and review: a few people tried the tool and some astronomers gave informal feedback. Not a formal review and not an endorsement.", WARN, 12, True),
         ("Evidence: docs/VALIDATION.md, docs/CLASSROOM_WORKSHEET.md, docs/EXPERT_PACK.md, the refused-pairs download in the app.", MUTED, 11)],
     0.6, 6.05, 12.1, 0.9, 12)

# 4. CREATIVITY
s = slide("Creativity: the refusal is the result", "4 · CREATIVITY")
pic(s, TESTER / "04_trust_map.png", 0.6, 1.5, w=4.7)
pic(s, TESTER / "03_barnard_refusal.png", 6.6, 1.5, w=5.0)
text(s, [("Most tools hide the pairs they cannot use. HIPPARCHUS draws them.", ACC, 15, True),
         (f"•  The trust map shows all {n_pairs_rw:,} RW Aur pairs: {len(rw['comparisons'])} compared, the rest refused, each with its reason on hover.", TXT, 13),
         ("•  A Why not? drawing explains every refusal, and the Planet X slider shows what a distant planet would need to be caught or refused.", TXT, 13),
         ("•  Self-challenge: the result is repeated under other analysis choices before it is shown.", TXT, 13)],
     0.6, 5.35, 12.2, 1.6, 13)

# 5. VALIDITY
s = slide("Validity: we try to break our own result", "5 · VALIDITY")
pic(s, stability_png(), 0.6, 1.55, w=5.6)
ctl = ev["control_floor"]["pooled_estimate"]
bm = json.loads((ROOT / "submission" / "benchmark" / "results.json").read_text())["metrics"]["held_out"]
fs, fp = bm["false_positive_rate_objects_stable"], bm["false_positive_rate_pairs_stable"]
comp = json.loads((ROOT / "submission" / "benchmark" / "injection_completeness.json").read_text())
c6 = next(c for c in comp["completeness_vs_snr"] if c["formal_snr_injected"] == 6)
lines = [(f'Stability fingerprint: "RW Aur ×1.5 at ≥5σ" holds in {c15["n_holding"]}/{c15["n_checks"]} settings; '
          f'"WISE 0855 no ≥5σ change" in {cw["n_holding"]}/{cw["n_checks"]}. "Brighter in every pair" is sensitive '
          f'({call["n_holding"]}/{call["n_checks"]}), and we say so.', OK, 13),
         (f"Against plain differencing: on the cutout pixels it gives {pix['naive_detections']:,} detections at 5σ in "
          f"{pix['pairs']:,} pairs, {pix['naive_detections_on_refused_pairs']:,} of them on pairs the rule refused "
          "(unreliable, not false).", TXT, 13),
         (f"SIMULATED stars injected into {c6['n_pairs']} real pairs: {100 * c6['completeness']:.0f}% recovered at formal S/N 6.", TXT, 13),
         (f"Held-out benchmark (fixed in advance): {bm['completeness']['k']}/{bm['completeness']['n']} variables found, but "
          f"{fs['k']}/{fs['n']} stable stars flagged. Formal errors miss the calibration systematic.", WARN, 13),
         (f"One published floor everywhere; it rests on N = 6 control ratios and is poorly constrained. EXPERIMENTAL: 24 later "
          f"control stars give {100 * ctl['floor']:.1f}% (68%: {100 * ctl['interval_68'][0]:.1f} to {100 * ctl['interval_68'][1]:.1f}%), "
          "shown beside it, changing no verdict. HIPPARCHUS has not found Planet X.", ACC, 13, True)]
text(s, lines, 6.5, 1.55, 6.3, 5.3, 13)
text(s, "Green: claim holds. Grey: not evaluated (a pair was refused). Numbers: strongest ratio and significance (robustness_current_floor.json).",
     0.6, 5.2, 5.6, 0.5, 10, color=MUTED)

# 6. RELEVANCE
s = slide("Relevance: the challenge, on real NASA data", "6 · RELEVANCE · RESULTS ARE REAL, THE MAP IS SIMULATED")
rows = [("Target", "Epochs", "Usable", "What the data allow"),
        ("RW Aurigae", rw["n_epochs"], rw["n_usable"], f"{len(rw['comparisons'])} valid pairs: likely a change, not confirmed (control star: 14% ± 9%)"),
        ("WISE 0855", wi["n_epochs"], wi["n_usable"], f"{len(wi['comparisons'])} valid pairs: faint, no clear change"),
        ("Barnard's Star", bar["n_epochs"], bar["n_usable"], "none: saturation flags in every epoch")]
for r, row in enumerate(rows):
    y = 1.65 + r * 0.62
    panel(s, 0.6, y, 7.6, 0.54, PANEL if r else _h("row"))
    for c, (v, x, w) in enumerate(zip(row, (0.75, 3.1, 4.2, 5.2), (2.3, 1.0, 1.0, 3.0))):
        text(s, str(v), x, y + 0.06, w, 0.4, 11 if (r and c == 3) else 13, bold=(r == 0), color=ACC if r == 0 else TXT)
pic(s, ROOT / "report" / "figures" / "planetx_sensitivity_map.png", 0.6, 4.1, w=5.9)
text(s, [("SIMULATED, not a detection limit: injected slow movers in the real RW Aur cutouts. The blind spot is geometry: a Planet-X-like mover has moved a whole cutout width after 19 to 50 days at the earliest, "
          "the accepted pairs are 182 to 371 days apart. HIPPARCHUS has not found Planet X.", WARN, 10),
         ("Each challenge objective maps to a feature or an honest \"not done\" in the project documentation.", MUTED, 10)], 0.6, 5.92, 7.7, 0.9, 10)
pic(s, TESTER / "02_rw_aur_result.png", 8.5, 1.65, w=4.3)
text(s, f"RW Aurigae in the app: ×{best['flux_ratio']:.2f}, with its sentence and its limits." if "flux_ratio" in best else "RW Aurigae in the app.", 8.5, 4.6, 4.3, 0.6, 10, color=MUTED)
vcol = {"Changed": OK, "Likely changed, not confirmed": WARN, "Not confirmed": WARN, "No clear change": MUTED, "We can't tell": WARN, "not measurable": WARN}
vy = 5.2
for tid in ("rw_aur", "wise0855", "barnard"):
    v = verdict.get(tid)
    if v:
        # The evidence file says "changed" for RW Aur; the app, the report and the table on this slide say "likely changed, not confirmed" (control star moved 14%).
        label, colour = ("likely changed, not confirmed", WARN) if tid == "rw_aur" else (v["verdict"], vcol.get(v["verdict"], TXT))
        text(s, f'{v["name"]}: {label}', 8.5, vy, 4.3, 0.3, 11, bold=True, color=colour)
        vy += 0.32

# 7. PRESENTATION and try it
s = slide("Presentation: film, Judge Mode, pages for every reader", "7 · PRESENTATION · TRY IT")
pic(s, BRAND / "hipparchus_mark_light_watermarked.png", 0.6, 1.4, w=1.7)
pic(s, BRAND / "hipparchus_wordmark_light.png", 2.45, 1.75, w=1.7)
pic(s, BRAND / "aethenova_wordmark_light.png", 0.6, 3.35, w=3.3)
text(s, "The symbol is AI-generated (watermarked). The wordmarks are typeset text.", 0.6, 3.95, 3.5, 0.5, 10, color=MUTED)
text(s, [("THE UNIVERSE IS NEVER STILL.", ACC, 15, True),
         ("The 29-second film, with English subtitles.", TXT, 13),
         ("Judge Mode opens the stored evidence in a browser, no archive access needed. The app shows the same numbers.", TXT, 13),
         ("Rebuild any number: REPRODUCE.md names the evidence file, the command and what it needs.", TXT, 13),
         ("HIPPARCHUS has not found Planet X; not seeing one does not rule it out.", TXT, 13),
         ("AI use: the symbol (AI-generated, watermarked), video assembly, and help with coding, method review and literature. "
          "All measurements come from real NASA SPHEREx images and are checked by reproducible tests.", MUTED, 10)],
     4.3, 1.5, 4.8, 5.4, 13)
panel(s, 9.35, 1.55, 3.4, 5.1)
pic(s, qr_png(), 9.75, 1.75, w=2.6)
text(s, [("Open the app", ACC, 14, True), ("evantampa129-hipparchus.hf.space", TXT, 12), ("Judge Mode", ACC, 14, True), ("evantampa129.github.io/\nHIPPARCHUS-SpaceApps2026", TXT, 12),
         ("Code: github.com/evantampa129/\nHIPPARCHUS-SpaceApps2026", MUTED, 11)], 9.55, 4.45, 3.1, 2.1, 12)
text(s, "Team AETHENOVA · " + MEMBERS, 0.6, 6.5, 3.6, 0.3, 11, color=MUTED)

cp = prs.core_properties
cp.author = cp.last_modified_by = MEMBERS
cp.title = "HIPPARCHUS — Team AETHENOVA"
prs.save(OUT)
assert len(prs.slides) == 7
subprocess.run(["soffice", "--headless", "--convert-to", "pdf", str(OUT), "--outdir", str(HERE)], check=True,
               capture_output=True)
pdf_stamps.blank(OUT.with_suffix(".pdf"))
print(OUT, len(prs.slides), "slides")
