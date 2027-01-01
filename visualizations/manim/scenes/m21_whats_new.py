"""M21: "What's new" film of about 58 seconds. Real screenshots of the current app with English captions. No data is read here: the numbers are the ones on the screenshots."""

from manim import DOWN, UP, BOLD, FadeIn, FadeOut, ImageMobject, Rectangle, VGroup

import _path  # noqa: F401
from hviz.style import BG, GOLD, MUTED, SOURCE_SPHEREX, TEXT, HScene, T, chrome

from pathlib import Path

SHOTS = Path(__file__).resolve().parents[3] / "local" / "film_shots"
# (picture, caption lines, labels, seconds); the seconds add up to 57.
PARTS = [
    ("1_verdict.png", ["A one-word verdict first.", "RW Aurigae: Likely changed, about ×2.56 brighter, and not confirmed."], ("DATA-DRIVEN",), 10),
    ("2_curve.png", ["The same curve in magnitudes: brighter is up.", "The band is the calibration allowance around the median level."], ("DATA-DRIVEN",), 10),
    ("3_refusal.png", ["When no two photos compare fairly, we say so.", "Barnard's Star: 58 photos, 0 usable. Can't tell."], ("DATA-DRIVEN",), 10),
    ("4_mover.png", ["A moving object is tracked across 7 frames.", "It is never called a star and gets no brightness verdict."], ("DATA-DRIVEN",), 9),
    ("5_shift_stack.png", ["Shift and stack for slow movers.", "A stacked S/N of 6 or more also appears with nothing injected: not a detection."], ("EXPERIMENTAL", "SIMULATED"), 10),
    ("pdf", ["Download PDF: the same report, with the verdict at the top."], ("DATA-DRIVEN",), 8),
]


class M21WhatsNew(HScene):
    SCENE_ID = "M21"
    TITLE = "What's new"
    LABELS = ("DATA-DRIVEN",)
    SOURCE = SOURCE_SPHEREX + " · screenshots of the app"

    def construct(self):
        for name, lines, labels, secs in PARTS:
            path = SHOTS.parent / "pdf_page_rw_aur.png" if name == "pdf" else SHOTS / name
            img = ImageMobject(str(path))
            img.set_height(5.3)
            if img.width > 12.4:
                img.set_width(12.4)
            img.move_to([0, 0.35, 0])
            frame = Rectangle(width=img.width + 0.06, height=img.height + 0.06, stroke_color=MUTED, stroke_width=2, fill_opacity=0).move_to(img)
            cap = VGroup(*[T(t, 30 if i == 0 else 26, GOLD if i == 0 else TEXT, BOLD) if i == 0 else T(t, 26, TEXT) for i, t in enumerate(lines)]).arrange(DOWN, buff=0.12)
            cap.to_edge(DOWN, buff=0.75)
            new_chrome = chrome(self.SCENE_ID, self.TITLE, labels, self.SOURCE)
            self.remove(self.chrome)
            self.chrome = new_chrome
            self.add_foreground_mobject(self.chrome)
            self.play(FadeIn(img), FadeIn(frame), FadeIn(cap), run_time=0.6)
            self.wait(secs - 1.2)
            self.play(FadeOut(img), FadeOut(frame), FadeOut(cap), run_time=0.6)
