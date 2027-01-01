"""M20: proper motion of Barnard's Star from per-epoch centroids, against Gaia DR3 (EXPERIMENTAL)."""

import math

from manim import BOLD, DOWN, LEFT, RIGHT, UP, Dot, DashedLine, FadeIn, Line, VGroup, Write, Create, LaggedStart

import _path  # noqa: F401
from hviz import data as D
from hviz.plot import Panel
from hviz.style import BG, MODEL, MUTED, OBSERVED, TEXT, UNCERTAINTY, HScene, T

EVIDENCE = ["proper_motion.json", "proper_motion_parallax.json"]
T_RANGE = (-0.7, 0.5)     # years since the fit's reference epoch
Y_RANGE = (-8.0, 6.0)     # arcsec north of the fitted reference position


def numbers():
    # The per-epoch centroids come from proper_motion.json; the fit, the parallax and the Gaia comparison are the published ones in proper_motion_parallax.json.
    d = D.load("proper_motion.json")
    px = D.load("proper_motion_parallax.json")
    b = d["targets"]["barnard"]
    pb = px["targets"]["barnard"]
    f, new, cmp_ = b["fit"], pb["new_fit_with_parallax"], pb["comparisons"][0]
    plx = pb["parallax"]["value_mas"] / 1000.0
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "backend"))
    from hipparchus.motion_parallax import parallax_factors
    rows = [e for e in b["epochs"] if e["selected"]]
    _, f_north = parallax_factors([e["mjd"] for e in rows], f["ref_ra_deg"], f["ref_dec_deg"])
    pts = []
    for e, fn in zip(rows, f_north):
        t = (e["mjd"] - f["t0_mjd"]) / 365.25
        north = (e["dec"] - f["ref_dec_deg"]) * 3600.0 - plx * float(fn)
        pts.append((t, north))
    return {"pts": pts, "n_used": f["n_selected"], "n_loaded": b["n_epochs_loaded"],
            "mu_n": new["mu_N_arcsec_yr"], "gaia_mu_n": cmp_["new_fit"]["catalogue_N_arcsec_yr"],
            "mu_tot": new["mu_total_arcsec_yr"], "mu_tot_err": new["mu_total_err"],
            "gaia_tot": cmp_["new_fit"]["catalogue_total_arcsec_yr"], "diff_sigma": cmp_["new_fit"]["diff_total_sigma"],
            "label": d["label"], "name": b["name"]}


class M20ProperMotion(HScene):
    SCENE_ID = "M20"
    TITLE = "Proper motion: does the centroid move the way Gaia says?"
    LABELS = ("EXPERIMENTAL",)
    SOURCE = "SPHEREx DR1/QR3, NASA/IPAC IRSA · Gaia DR3 · proper_motion.json · HIPPARCHUS"

    def construct(self):
        n = numbers()
        head = T(f'{n["name"]}: {n["n_used"]} of {n["n_loaded"]} stored exposures, one centroid each', 18, TEXT, weight=BOLD)
        head.move_to([0, 2.85, 0])
        self.play(FadeIn(head), run_time=0.5)
        panel = Panel(T_RANGE, Y_RANGE, 8.6, 3.8, x_label="years since the reference epoch",
                      y_label="north offset (arcsec)",
                      x_ticks=[(-0.6, "−0.6"), (-0.3, "−0.3"), (0.0, "0"), (0.3, "0.3")],
                      y_ticks=[(-6.0, "−6"), (-3.0, "−3"), (0.0, "0"), (3.0, "3")], size=14)
        panel.move_to([0, 0.5, 0])
        self.play(FadeIn(panel), run_time=0.5)
        dots = VGroup(*[Dot(panel.c2p(t, y), radius=0.055, color=OBSERVED) for t, y in n["pts"]])
        self.play(LaggedStart(*[FadeIn(d) for d in dots], lag_ratio=0.03), run_time=1.2)

        def line(mu, color, dashed):
            a, b = panel.c2p(T_RANGE[0], mu * T_RANGE[0]), panel.c2p(T_RANGE[1], mu * T_RANGE[1])
            return (DashedLine(a, b, dash_length=0.12, stroke_color=color, stroke_width=3) if dashed
                    else Line(a, b, stroke_color=color, stroke_width=4))
        gaia = line(n["gaia_mu_n"], TEXT, True)
        fit = line(n["mu_n"], MODEL, False)
        self.play(Create(fit), run_time=0.5)
        self.play(Create(gaia), run_time=0.7)   # dashed, drawn over the fit: the two slopes differ by less than a line width
        k_fit = T(f'fit, parallax removed: {n["mu_tot"]:.2f} ± {n["mu_tot_err"]:.2f} arcsec/yr, toward north', 16, MODEL, weight=BOLD)
        k_gaia = T(f'Gaia DR3: {n["gaia_tot"]:.2f} arcsec/yr  ({n["diff_sigma"]:+.1f}σ from the fit)', 16, TEXT)
        key = VGroup(k_fit, k_gaia).arrange(DOWN, aligned_edge=LEFT, buff=0.1).move_to([-1.9, -2.6, 0])
        key.align_to(panel.box, LEFT)
        note = T(f'{n["label"]}: cutouts centred on the catalogue position, not a blind detection', 14, UNCERTAINTY)
        note.move_to([0, -3.2, 0]).align_to(panel.box, LEFT)
        self.play(FadeIn(key), Write(note), run_time=0.6)
        self.wait(5.4 - 0.5 - 0.5 - 1.2 - 0.5 - 0.7 - 0.6)
