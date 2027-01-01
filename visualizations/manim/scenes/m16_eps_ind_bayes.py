"""M16: epsilon Indi B, three hypotheses for the same eight measured positions (EXPERIMENTAL)."""

from manim import DOWN, LEFT, RIGHT, UP, BOLD, FadeIn, Line, Rectangle, VGroup, Write

import _path  # noqa: F401
from hviz import data as D
from hviz.style import BG, MODEL, MUTED, OBSERVED, TEXT, UNCERTAINTY, HScene, T

EVIDENCE = ["eps_ind_b_bayes_factor.json"]
BAR_MAX = 7.0   # screen width (units) given to the largest ln B


def numbers():
    d = D.load("eps_ind_b_bayes_factor.json")
    ref = d["data"]["eps_ind_bayes"]["reference_case"]
    rows = [("proper motion vs independent", ref["lnB_pm_vs_indep"]),
            ("proper motion vs static", ref["lnB_pm_vs_static"]),
            ("static vs independent", ref["lnB_static_vs_indep"])]
    return {"rows": rows, "n": d["data"]["eps_ind_bayes"]["n_epochs"], "label": d["label"],
            "sys": ref["sys_arcsec"], "caveat": d["caveat"].split(";")[0]}


class M16EpsIndBayes(HScene):
    SCENE_ID = "M16"
    TITLE = "Epsilon Indi B: does the motion explain the positions?"
    LABELS = ("EXPERIMENTAL",)
    SOURCE = "SPHEREx DR1/QR3, NASA/IPAC IRSA · eps_ind_b_bayes_factor.json · HIPPARCHUS"

    def construct(self):
        n = numbers()
        top = max(v for _, v in n["rows"])
        head = T(f'ln B from {n["n"]} measured positions, systematic floor {n["sys"]:.0f}″', 18, TEXT, weight=BOLD)
        head.move_to([0, 2.2, 0])
        self.play(FadeIn(head), run_time=0.6)
        bars = VGroup()
        for i, (name, v) in enumerate(n["rows"]):
            y = 1.0 - i * 1.05
            w = BAR_MAX * v / top
            bar = Rectangle(width=w, height=0.5, stroke_width=0, fill_color=MODEL if i == 0 else OBSERVED,
                            fill_opacity=1)
            bar.move_to([-5.0 + w / 2, y, 0])
            lab = T(name, 16, TEXT).move_to([-5.0, y + 0.45, 0]).align_to([-5.0, 0, 0], LEFT)
            val = T(f"ln B = {v:.1f}", 18, TEXT, weight=BOLD).next_to(bar, RIGHT, buff=0.2)
            bars.add(VGroup(lab, bar, val))
        for b in bars:
            self.play(FadeIn(b), run_time=0.7)
        axis = Line([-5.0, -2.0, 0], [-5.0, 1.6, 0], stroke_color=MUTED, stroke_width=1.5)
        self.add(axis)
        note = T(f'{n["label"]}: {n["caveat"]}', 14, UNCERTAINTY).move_to([0, -2.55, 0])
        self.play(Write(note), run_time=0.8)
        self.wait(1.2)
