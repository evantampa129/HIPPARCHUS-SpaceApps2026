"""The seven story slides (presentation/HIPPARCHUS_STORY.pptx and .pdf). Written mostly by an AI coding assistant (Anthropic Claude).

Seven slides of at most 30 words each: the problem, who it helps, the false discovery, how we answer, NASA SPHEREx, what we cannot do, the next step.
Pictures are the stored real SPHEREx pairs; numbers are read from frontend/public/fooled/data.json. The submitted deck is not touched.

    backend/.venv/bin/python presentation/build_story_deck.py
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import qrcode
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

HERE = Path(__file__).parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
import pdf_stamps  # noqa: E402

FOOLED = ROOT / "frontend" / "public" / "fooled"
OUT = HERE / "HIPPARCHUS_STORY.pptx"
APP = "https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/"
# The app's own dark theme (frontend/src/tokens.css); one colour per badge, the same as in the app and the film.
BG, TEXT, MUTED, BAD = (RGBColor.from_string(c) for c in ("0B1426", "E6E9F0", "9AA3B5", "FF6B6B"))


def slides() -> list[dict]:
    d = json.loads((FOOLED / "data.json").read_text())
    t = next(p for p in d["journey"] if p["key"] == "trap")
    c = d["counts"]
    pair = [f"{t['img']}_a.png", f"{t['img']}_b.png"]
    return [
        {"title": "The problem", "body": "Two correct images, compared the wrong way, can show a discovery that is not there.", "pictures": pair},
        {"title": "Who it helps", "body": "Students aged 15 to 18, their teachers, and amateur astronomers who want to check a change before believing it.", "pictures": ["passing_a.png"]},
        {"title": "A false discovery", "body": f"One star, {t['minutes_apart']} minutes apart. Subtraction says {t['percent']}% change. The two pictures saw different colours of light.",
         "pictures": pair + [f"{t['img']}_diff.png"], "badge": "✕ Can we trust this comparison? No"},
        {"title": "How we answer", "body": "Pick a star. We check whether the pictures can be compared. Then we answer, or say why we can't.", "pictures": ["passing_a.png", "passing_b.png"]},
        {"title": "NASA SPHEREx", "body": f"In our test, subtraction called {c['naive_changes']} of {c['clean_pairs']} good picture pairs of one star a change. We refuse to compare {c['naive_changes_in_refused_pairs']} of them.",
         "pictures": ["passing_b.png"]},
        {"title": "What we cannot do", "body": "We cannot compare saturated or flagged pixels, or different wavelengths. We have found no new object. Our new finder for slow objects failed its test.", "pictures": ["saturated_a_marked.png"]},
        {"title": "Next step", "body": "Try it, then test it with your class and tell us what confused you.", "pictures": [], "last": True},
    ]


def text(slide, words, left, top, width, height, size, colour=None, bold=False, align=PP_ALIGN.LEFT):
    frame = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height)).text_frame
    frame.word_wrap = True
    p = frame.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = words
    run.font.size, run.font.bold, run.font.name = Pt(size), bold, "Jost"
    run.font.color.rgb = colour or TEXT


def build() -> Path:
    deck = Presentation()
    deck.slide_width, deck.slide_height = Inches(13.333), Inches(7.5)
    with tempfile.TemporaryDirectory() as tmp:
        qr = Path(tmp) / "qr.png"
        qrcode.make(APP, border=2).save(qr)
        for s in slides():
            slide = deck.slides.add_slide(deck.slide_layouts[6])
            slide.background.fill.solid()
            slide.background.fill.fore_color.rgb = BG
            text(slide, s["title"], 0.8, 0.4, 11.7, 0.9, 36, bold=True)
            text(slide, s["body"], 0.8, 1.4, 11.7, 1.4, 28)
            n = len(s["pictures"])
            for i, name in enumerate(s["pictures"]):
                slide.shapes.add_picture(str(FOOLED / name), Inches((13.333 - 3.6 * n - 0.3 * (n - 1)) / 2 + 3.9 * i), Inches(3.1), Inches(3.6), Inches(3.6))
            if s.get("badge"):
                badge = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(6.9), Inches(0.5), Inches(5.7), Inches(0.7))
                badge.fill.background()
                badge.line.color.rgb, badge.line.width = BAD, Pt(3)
                text(slide, s["badge"], 6.9, 0.55, 5.7, 0.6, 22, colour=BAD, align=PP_ALIGN.CENTER)
            if s.get("last"):
                slide.shapes.add_picture(str(qr), Inches(1.2), Inches(3.0), Inches(3.2), Inches(3.2))
                text(slide, APP, 0.8, 6.3, 6, 0.4, 14, colour=MUTED)
                box = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(8.6), Inches(3.0), Inches(3.2), Inches(3.2))
                box.fill.background()
                box.line.color.rgb = MUTED
                text(slide, "Photo", 8.6, 4.35, 3.2, 0.5, 16, colour=MUTED, align=PP_ALIGN.CENTER)
            text(slide, "Data: NASA SPHEREx, from the IRSA archive" if s.get("last") else "Real images: NASA SPHEREx", 7.6, 6.95, 5.2, 0.4, 14, colour=MUTED, align=PP_ALIGN.RIGHT)
        deck.save(OUT)
    subprocess.run(["soffice", "--headless", "--convert-to", "pdf", str(OUT), "--outdir", str(HERE)], check=True, capture_output=True, timeout=300)
    pdf_stamps.blank(OUT.with_suffix(".pdf"))
    return OUT


if __name__ == "__main__":
    print(build())
