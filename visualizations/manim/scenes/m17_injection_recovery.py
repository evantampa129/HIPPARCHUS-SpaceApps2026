"""M17: injection-recovery on real cutouts, completeness against injected S/N (SIMULATED)."""

from manim import DOWN, LEFT, RIGHT, UP, BOLD, FadeIn, Line, Rectangle, VGroup, Write

import _path  # noqa: F401
from hviz import data as D
from hviz.style import BG, MODEL, MUTED, OBSERVED, TEXT, UNCERTAINTY, HScene, T

EVIDENCE = ["injection_recovery_real_cutouts.json"]
BAR_MAX_H = 3.0   # screen height (units) of a completeness of 1.0


def numbers():
    d = D.load("injection_recovery_real_cutouts.json")
    inj = d["data"]["injection_real"]
    rows = [(int(k), v["completeness_snr3"], v["median_ratio"], v["n"]) for k, v in inj.items()]
    rows.sort()
    return {"rows": rows, "label": d["label"], "caveat": d["caveat"].split(";")[0]}


class M17InjectionRecovery(HScene):
    SCENE_ID = "M17"
    TITLE = "Injection-recovery: how faint can the aperture still see?"
    LABELS = ("SIMULATED",)
    SOURCE = "SPHEREx DR1/QR3, NASA/IPAC IRSA · injection_recovery_real_cutouts.json · HIPPARCHUS"

    def construct(self):
        n = numbers()
        head = T(f'Synthetic sources injected into {n["rows"][0][3]} real cutout positions', 18, TEXT, weight=BOLD)
        head.move_to([0, 2.5, 0])
        self.play(FadeIn(head), run_time=0.6)
        base_y = -1.6
        self.add(Line([-5.5, base_y, 0], [5.5, base_y, 0], stroke_color=MUTED, stroke_width=1.5))
        x0, dx = -4.5, 1.8
        for i, (snr, comp, ratio, _n) in enumerate(n["rows"]):
            h = max(BAR_MAX_H * comp, 0.03)
            bar = Rectangle(width=0.9, height=h, stroke_width=0, fill_color=MODEL if comp >= 0.5 else OBSERVED,
                            fill_opacity=1)
            bar.move_to([x0 + i * dx, base_y + h / 2, 0])
            val = T(f"{comp * 100:.0f}%", 18, TEXT, weight=BOLD).next_to(bar, UP, buff=0.1)
            lab = T(f"S/N {snr}", 16, TEXT).move_to([x0 + i * dx, base_y - 0.35, 0])
            self.play(FadeIn(VGroup(bar, val, lab)), run_time=0.45)
        sub = T("fraction recovered at S/N > 3, by injected S/N", 14, MUTED).move_to([0, base_y - 0.85, 0])
        note = T(f'{n["label"]}: {n["caveat"]}', 14, UNCERTAINTY).move_to([0, -2.9, 0])
        self.play(FadeIn(sub), Write(note), run_time=0.8)
        self.wait(1.2)
