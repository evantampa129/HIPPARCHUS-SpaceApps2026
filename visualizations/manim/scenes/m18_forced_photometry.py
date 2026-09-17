"""M18: forced aperture photometry at Gaia DR3 positions, fraction measured at S/N > 3 (EXPERIMENTAL)."""

from manim import DOWN, LEFT, RIGHT, UP, BOLD, FadeIn, Line, Rectangle, VGroup, Write

import _path  # noqa: F401
from hviz import data as D
from hviz.style import BG, MODEL, MUTED, OBSERVED, TEXT, UNCERTAINTY, HScene, T

EVIDENCE = ["forced_photometry_gaia.json"]
BAR_MAX_H = 2.6   # screen height (units) of a fraction of 1.0


def numbers():
    d = D.load("forced_photometry_gaia.json")
    fp = d["data"]["forced_phot_gaia"]
    # We keep only the epochs the stored run could use; the others carry no measurement.
    rows = [(e["obs_id"], e["detector"], e["n_snr_gt3"], e["n_measured"])
            for e in fp["epsilon_indi_B"] if e.get("usable")]
    rdra = fp["r_draconis"]
    return {"rows": rows, "rdra_usable": sum(1 for e in rdra if e.get("usable")), "rdra_total": len(rdra),
            "label": d["label"], "caveat": d["caveat"].split(",")[0]}


class M18ForcedPhotometry(HScene):
    SCENE_ID = "M18"
    TITLE = "Forced photometry: do the Gaia positions carry measurable flux?"
    LABELS = ("EXPERIMENTAL",)
    SOURCE = "SPHEREx DR1/QR3, NASA/IPAC IRSA · forced_photometry_gaia.json · HIPPARCHUS"

    def construct(self):
        n = numbers()
        head = T(f'Epsilon Indi B field: {len(n["rows"])} usable detector images, aperture fixed at Gaia DR3 positions',
                 18, TEXT, weight=BOLD)
        head.move_to([0, 2.5, 0])
        self.play(FadeIn(head), run_time=0.6)
        base_y = -1.4
        self.add(Line([-5.8, base_y, 0], [5.8, base_y, 0], stroke_color=MUTED, stroke_width=1.5))
        x0, dx = -4.6, 1.85
        for i, (obs, det, k, m) in enumerate(n["rows"]):
            frac = k / m
            h = max(BAR_MAX_H * frac, 0.03)
            bar = Rectangle(width=0.9, height=h, stroke_width=0, fill_color=MODEL if frac >= 0.5 else OBSERVED,
                            fill_opacity=1)
            bar.move_to([x0 + i * dx, base_y + h / 2, 0])
            val = T(f"{k}/{m}", 16, TEXT, weight=BOLD).next_to(bar, UP, buff=0.1)
            lab = T(f"{obs[:9]} d{det}", 12, TEXT).move_to([x0 + i * dx, base_y - 0.35, 0])
            self.play(FadeIn(VGroup(bar, val, lab)), run_time=0.45)
        sub = T("Gaia sources measured at S/N > 3, per image", 14, MUTED).move_to([0, base_y - 0.8, 0])
        rd = T(f'R Draconis: {n["rdra_usable"]} of {n["rdra_total"]} images usable, no measurement made',
               14, TEXT).move_to([0, -2.6, 0])
        note = T(f'{n["label"]}: {n["caveat"]}', 14, UNCERTAINTY).move_to([0, -3.1, 0])
        self.play(FadeIn(sub), FadeIn(rd), Write(note), run_time=0.8)
        self.wait(1.2)
