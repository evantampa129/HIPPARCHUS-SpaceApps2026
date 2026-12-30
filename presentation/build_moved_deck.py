"""Six slides that follow the new first screen (presentation/HIPPARCHUS_MOVED.pptx and .pdf). Written by an AI coding assistant (Anthropic Claude).

Something moves, is it real, how we check, one result, what failed, who it helps. Every picture is a screen of the running app, taken by
frontend/scripts/film_moved.mjs. The submitted deck and the earlier story deck are not touched.

    python presentation/build_moved_deck.py
"""
import subprocess
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt

HERE = Path(__file__).parent
OUT = HERE / "HIPPARCHUS_MOVED.pptx"
BG, TEXT = RGBColor.from_string("0B1426"), RGBColor.from_string("E6E9F0")
SLIDES = [
    ("Something moved", "Barnard's Star, from a 1950 Palomar plate to NASA SPHEREx.", "moved_1_first_screen"),
    ("Is it real?", "Two pictures of one star. You decide before we answer.", "moved_2_guess"),
    ("How we check", "First: can these two pictures be compared at all? If not, we say so.", "moved_3_why"),
    ("One result", "Our motion of Barnard's Star agrees with ESA's Gaia. Experimental.", "moved_4_found"),
    ("What failed", "Our improved asteroid search failed its test. We show it.", "moved_6_failed"),
    ("Who it helps", "Students aged 15 to 18, their teachers, and amateur astronomers.", "moved_5_help"),
]


def text(slide, words, top, height, size, bold=False):
    frame = slide.shapes.add_textbox(Inches(0.6), Inches(top), Inches(12.1), Inches(height)).text_frame
    frame.word_wrap = True
    run = frame.paragraphs[0].add_run()
    run.text = words
    run.font.size, run.font.bold, run.font.name, run.font.color.rgb = Pt(size), bold, "Jost", TEXT


deck = Presentation()
deck.slide_width, deck.slide_height = Inches(13.333), Inches(7.5)
for title, body, picture in SLIDES:
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = BG
    text(slide, title, 0.2, 0.7, 32, bold=True)
    text(slide, body, 0.95, 0.6, 22)
    pic = slide.shapes.add_picture(str(HERE / "screens" / f"{picture}.png"), 0, Inches(1.7))
    scale = min(Inches(12.1) / pic.width, Inches(5.6) / pic.height)       # as large as the space under the words allows
    pic.width, pic.height = int(pic.width * scale), int(pic.height * scale)
    pic.left = (deck.slide_width - pic.width) // 2
deck.save(OUT)
subprocess.run(["soffice", "--headless", "--convert-to", "pdf", str(OUT), "--outdir", str(HERE)], check=True, capture_output=True, timeout=300)
print(OUT)
