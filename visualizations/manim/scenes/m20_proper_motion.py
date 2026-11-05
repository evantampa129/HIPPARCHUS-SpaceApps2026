"""M20: proper motion of Barnard's Star from per-epoch centroids, against Gaia DR3 (EXPERIMENTAL)."""

import math

from manim import BOLD, DOWN, LEFT, RIGHT, UP, Dot, DashedLine, FadeIn, Line, VGroup, Write, Create, LaggedStart

import _path  # noqa: F401
from hviz import data as D
from hviz.plot import Panel
from hviz.style import BG, MODEL, MUTED, OBSERVED, TEXT, UNCERTAINTY, HScene, T

EVIDENCE = ["proper_motion.json"]
T_RANGE = (-0.7, 0.5)     # years since the fit's reference epoch
Y_RANGE = (-8.0, 6.0)     # arcsec north of the fitted reference position


def numbers():
    d = D.load("proper_motion.json")
    b = d["targets"]["barnard"]
    f, pub = b["fit"], b["published"]
    pts = []
    for e in b["epochs"]:
        if not e["selected"]:
            continue
        t = (e["mjd"] - f["t0_mjd"]) / 365.25
        north = (e["dec"] - f["ref_dec_deg"]) * 3600.0
        pts.append((t, north))
    return {"pts": pts, "n_used": f["n_selected"], "n_loaded": b["n_epochs_loaded"],
            "mu_n": f["mu_N_arcsec_yr"], "mu_n_err": f["mu_N_err"], "gaia_mu_n": pub["published_mu_N_arcsec_yr"],
            "diff_sigma": pub["diff_N_sigma"], "label": d["label"], "name": b["name"]}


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
        k_fit = T(f'fit (weighted line): {n["mu_n"]:+.2f} ± {n["mu_n_err"]:.2f} arcsec/yr', 16, MODEL, weight=BOLD)
        k_gaia = T(f'Gaia DR3: {n["gaia_mu_n"]:+.2f} arcsec/yr  ({n["diff_sigma"]:+.1f}σ from the fit)', 16, TEXT)
        key = VGroup(k_fit, k_gaia).arrange(DOWN, aligned_edge=LEFT, buff=0.1).move_to([-1.9, -2.6, 0])
        key.align_to(panel.box, LEFT)
        note = T(f'{n["label"]}: cutouts centred on the catalogue position, not a blind detection', 14, UNCERTAINTY)
        note.move_to([0, -3.2, 0]).align_to(panel.box, LEFT)
        self.play(FadeIn(key), Write(note), run_time=0.6)
        self.wait(5.4 - 0.5 - 0.5 - 1.2 - 0.5 - 0.7 - 0.6)
