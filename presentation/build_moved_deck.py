"""Seven slides in the look of the films (black star field, Inter): presentation/HIPPARCHUS_AETHENOVA_FINAL.pptx and .pdf.

Written by an AI coding assistant (Anthropic Claude). The pictures are the real ones the app serves and screens of the running app
(frontend/scripts/film_moved.mjs). The line on slide 4 is drawn from frontend/src/found.json. The submitted deck and the story deck are not touched.
Three hidden boxes (story, tests, photo) wait for the owner: PowerPoint lists them in its Selection pane.

    python presentation/build_moved_deck.py
"""
import base64
import io
import json
import random
import subprocess
import sys
import tempfile
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Emu, Inches, Pt

HERE = Path(__file__).parent
APP = HERE.parent / "frontend"
OUT = HERE / "HIPPARCHUS_AETHENOVA_FINAL.pptx"
LINK = "evantampa129.github.io/HIPPARCHUS-SpaceApps2026"
colour = RGBColor.from_string
BG, FG, MUTED, ACC, WARM, LINE = (colour(c) for c in ("000000", "E9EDF5", "93A0B8", "7CC4FF", "E8B04A", "2A3A5C"))

deck = Presentation()
deck.slide_width, deck.slide_height = Inches(13.333), Inches(7.5)


def text(slide, words, left, top, width, height, size, tone=FG, bold=False, spacing=0, centre=True):
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    box.text_frame.word_wrap = True
    paragraph = box.text_frame.paragraphs[0]
    paragraph.alignment = PP_ALIGN.CENTER if centre else PP_ALIGN.LEFT
    run = paragraph.add_run()
    run.text = words
    font = run.font
    font.size, font.bold, font.name, font.color.rgb = Pt(size), bold, "Inter", tone
    if spacing:
        run._r.get_or_add_rPr().set("spc", str(spacing))
    return box


def dot(slide, x, y, d, tone, shape=MSO_SHAPE.OVAL):
    mark = slide.shapes.add_shape(shape, Emu(int(x)), Emu(int(y)), Emu(int(d)), Emu(int(d)))
    mark.fill.solid()
    mark.fill.fore_color.rgb = tone
    mark.line.fill.background()
    return mark


def new_slide(title):
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = BG
    star = random.Random(title)                    # the same star field every time the deck is built
    for _ in range(90):
        bright = star.random()
        level = int(60 + 130 * bright * bright)
        dot(slide, star.random() * deck.slide_width, star.random() * deck.slide_height, Inches(0.012 + 0.025 * bright * bright), RGBColor(level, level, min(255, level + 30)))
    text(slide, title.upper(), 0.4, 0.35, 12.5, 0.9, 40, bold=True, spacing=600)
    return slide


def picture(slide, source, left, top, width, height):
    """The picture as large as the box allows, centred in it."""
    shape = slide.shapes.add_picture(source, 0, 0)
    scale = min(Inches(width) / shape.width, Inches(height) / shape.height)
    shape.width, shape.height = int(shape.width * scale), int(shape.height * scale)
    shape.left, shape.top = int(Inches(left) + (Inches(width) - shape.width) / 2), int(Inches(top) + (Inches(height) - shape.height) / 2)
    return shape


def hidden(slide, words):
    box = text(slide, words, 0.4, 6.9, 12.5, 0.4, 14, MUTED)
    box._element.nvSpPr.cNvPr.set("hidden", "1")


def symbol(slide):
    """The team symbol, in the copy that carries its AI-generated label."""
    picture(slide, str(HERE / "assets" / "brand" / "hipparchus_mark_light_watermarked.png"), 0.25, 0.2, 1.9, 1.15)


def film_frame(name, index):
    """One picture of a film, and where its published motion puts the object (percent of the picture)."""
    frame = json.loads((APP / "public" / "motion" / f"{name}.json").read_text())["frames"][index]
    from PIL import Image
    png = io.BytesIO()
    Image.open(io.BytesIO(base64.b64decode(frame["image"].split(",", 1)[1]))).save(png, "PNG")
    return png, frame["at"]


def screen(name):
    return str(HERE / "screens" / f"{name}.png")


# 1
s = new_slide("Something moved")
for n, (index, year) in enumerate(((0, "1950"), (-1, "2026"))):
    png, at_star = film_frame("barnard", index)
    shown = picture(s, png, 1.6 + n * 5.4, 1.35, 4.7, 4.7)
    ring = int(shown.width * 0.1)
    mark = s.shapes.add_shape(MSO_SHAPE.OVAL, shown.left + int(shown.width * at_star["x"] / 100) - ring // 2,
                              shown.top + int(shown.height * at_star["y"] / 100) - ring // 2, ring, ring)
    mark.fill.background()
    mark.line.color.rgb, mark.line.width = ACC, Pt(2.5)
    text(s, year, 1.6 + n * 5.4, 6.0, 4.7, 0.5, 28, bold=True)
text(s, "Barnard's Star on real survey pictures.", 0.4, 6.5, 12.5, 0.45, 20, MUTED)
text(s, "evantampa129-hipparchus.hf.space", 0.4, 7.0, 12.5, 0.4, 14, MUTED)
symbol(s)
hidden(s, "OUR STORY: to be written by the team.")

# 2
s = new_slide("Is it real?")
for n, name in enumerate(("refused_a", "refused_b", "refused_diff")):
    picture(s, str(APP / "public" / "fooled" / f"{name}.png"), 0.85 + n * 4.0, 1.7, 3.65, 3.65)
text(s, "Subtraction says 30% change.", 0.4, 5.6, 12.5, 0.6, 26)
text(s, "No: two different infrared colours.", 0.4, 6.3, 12.5, 0.6, 26, WARM, bold=True)

# 3
s = new_slide("How we check")
picture(s, screen("moved_3_why"), 0.6, 1.4, 12.1, 4.9)
text(s, "Can these pictures be compared? If not, we say why.", 0.4, 6.55, 12.5, 0.6, 24)

# 4: the line from 1950 to 2026
found = json.loads((APP / "src" / "found.json").read_text())
points, ours = found["study"]["points"], found["stars"][1]
s = new_slide("One result")
text(s, f"{ours['ours']} ″/year", 0.4, 1.35, 12.5, 1.0, 54, bold=True)
text(s, f"Gaia DR3: {ours['published']}. EXPERIMENTAL.", 0.4, 2.35, 12.5, 0.6, 24, ACC)


def at(point):
    return Inches(1.4 + (point["year"] - 1950) / 77 * 10.5), Inches(6.5 - point["moved"] / (points[-1]["moved"] * 1.05) * 3.2)


for x1, y1, x2, y2, tone, width in ((Inches(1.3), Inches(6.55), Inches(12.0), Inches(6.55), LINE, 1.5), (*at(points[0]), *at(points[-1]), ACC, 3)):
    line = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, x1, y1, x2, y2)
    line.line.color.rgb, line.line.width = tone, Pt(width)
for point in points:
    x, y = at(point)
    dot(s, x - Inches(0.07), y - Inches(0.07), Inches(0.14), WARM)
for year in (1950, 2026):
    text(s, str(year), at({"year": year, "moved": 0})[0] / 914400 - 0.6, 6.6, 1.2, 0.35, 16, MUTED)
text(s, "We have not found Planet X.", 0.4, 7.0, 12.5, 0.4, 16, MUTED)

# 5
moved, runs, limit = found["failed"]["shuffled"]
s = new_slide("What failed")
text(s, f"{moved} of {runs:,} shuffled runs still found a moving object.", 1.2, 1.9, 10.9, 2.4, 54, bold=True)
text(s, f"Our limit was {limit}%.", 1.2, 4.45, 10.9, 0.9, 44, WARM, bold=True)
text(s, "It failed its test.", 0.4, 6.1, 12.5, 0.6, 28)

# 6
s = new_slide("Who it helps")
for n, (who, what) in enumerate((("Students 15 to 18", "test a change."), ("Teachers", "play it with a class."), ("Amateur astronomers", "check any position."))):
    text(s, f"{who}: {what}", 0.6, 2.0 + n * 1.45, 12.1, 0.8, 36, ACC if n == 1 else FG, bold=True)
hidden(s, "USER TESTS: to be filled in by the team.")

# 7
s = new_slide("Who made it")
text(s, "Team AETHENOVA", 0.9, 1.8, 7.6, 0.7, 34, bold=True, centre=False)
text(s, LINK, 0.9, 2.75, 7.8, 0.5, 20, ACC, centre=False)
text(s, "Data: SPHEREx, WISE, 2MASS, DSS, Gaia.", 0.9, 3.7, 7.6, 0.5, 20, centre=False)
text(s, "AI wrote most later code; logos are AI-generated.", 0.9, 4.45, 7.8, 0.9, 20, centre=False)
text(s, "Not NASA.", 0.9, 5.55, 7.6, 0.5, 20, MUTED, centre=False)
picture(s, screen("moved_qr"), 9.1, 2.0, 3.4, 3.4)
symbol(s)
hidden(s, "TEAM PHOTO: to be added by the team.")

deck.save(OUT)
with tempfile.TemporaryDirectory() as tmp:       # a throwaway profile, so an open LibreOffice window does not block the conversion
    subprocess.run(["soffice", f"-env:UserInstallation=file://{tmp}", "--headless", "--convert-to", "pdf", str(OUT), "--outdir", str(HERE)],
                   check=True, capture_output=True, timeout=300)
sys.path.insert(0, str(HERE.parent / "backend" / "scripts"))
from pdf_stamps import blank   # a build time in the PDF would change the file on every rebuild
blank(OUT.with_suffix(".pdf"))
for number, slide in enumerate(deck.slides, 1):
    shown = [sh.text_frame.text for sh in slide.shapes if sh.has_text_frame and sh._element.xpath("string(./*/p:cNvPr/@hidden)") != "1"]
    print(number, len(" ".join(shown).split()), "words")
print(OUT)
