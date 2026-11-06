"""M19: wide registration diagnostic, residual WCS offset between epoch pairs (EXPERIMENTAL)."""

from manim import DOWN, LEFT, RIGHT, UP, BOLD, FadeIn, Line, Rectangle, VGroup, Write

import _path  # noqa: F401
from hviz import data as D
from hviz.style import BG, MODEL, MUTED, OBSERVED, TEXT, UNCERTAINTY, HScene, T

EVIDENCE = ["registration_diagnostic_wide.json"]
BAR_MAX_H = 2.4   # screen height (units) of an offset of 0.25 px
SCALE_PX = 0.25


def numbers():
    d = D.load("registration_diagnostic_wide.json")
    rows = d["data"]["registration_diag_wide"]
    # We keep only pairs the stored run could register.
    ok = [(r["target"], r["detector"].replace("SPHEREx-", ""), r["n_match"], r["offset_mag_px"])
          for r in rows if r.get("status") == "ok"]
    return {"rows": ok, "label": d["label"], "caveat": d["caveat"].split(";")[0]}


class M19RegistrationDiagnostic(HScene):
    SCENE_ID = "M19"
    TITLE = "Registration: how far apart do two epochs sit on the sky?"
    LABELS = ("EXPERIMENTAL",)
    SOURCE = "SPHEREx DR1/QR3, NASA/IPAC IRSA · registration_diagnostic_wide.json · HIPPARCHUS"

    def construct(self):
        n = numbers()
        offs = sorted(r[3] for r in n["rows"])
        head = T(f'{len(n["rows"])} epoch pairs: residual offset {offs[0]:.2f}–{offs[-1]:.2f} px '
                 f'(median {offs[len(offs) // 2]:.2f}) after matching stars',
                 18, TEXT, weight=BOLD)
        head.move_to([0, 2.5, 0])
        self.play(FadeIn(head), run_time=0.6)
        base_y = -1.2
        self.add(Line([-6.0, base_y, 0], [6.0, base_y, 0], stroke_color=MUTED, stroke_width=1.5))
        x0, dx = -4.8, 1.6
        for i, (tgt, det, nm, off) in enumerate(n["rows"]):
            h = max(BAR_MAX_H * off / SCALE_PX, 0.03)
            # We colour pairs with fewer than 5 matched stars differently, since their offset is weakly constrained.
            bar = Rectangle(width=0.8, height=h, stroke_width=0, fill_color=MODEL if nm >= 5 else OBSERVED,
                            fill_opacity=1)
            bar.move_to([x0 + i * dx, base_y + h / 2, 0])
            val = T(f"{off:.2f}", 15, TEXT, weight=BOLD).next_to(bar, UP, buff=0.1)
            lab = T(f'{"eps Ind B" if tgt.startswith("eps") else "R Dra"} {det}', 12, TEXT).move_to(
                [x0 + i * dx, base_y - 0.35, 0])
            cnt = T(f"{nm} stars", 11, MUTED).move_to([x0 + i * dx, base_y - 0.65, 0])
            self.play(FadeIn(VGroup(bar, val, lab, cnt)), run_time=0.4)
        note = T(f'{n["label"]}: {n["caveat"]}', 14, UNCERTAINTY).move_to([0, -3.1, 0])
        self.play(Write(note), run_time=0.8)
        self.wait(1.2)
