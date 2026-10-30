"""Brand assets under the owner's AI-image rule (2026-12-13).

- The WORDMARKS are typeset text in Jost 600 (SIL Open Font Licence; frontend/src/assets/fonts/jost-latin-600-normal.woff2). They are rendered here to PNG
  for the deck and the film, and written as standalone SVG text files for the docs. No AI image is involved.
- The SYMBOL (the "H" with its orbit) is AI-generated artwork. It is never shown without a visible "AI-generated" watermark: this script writes the
  watermarked PNGs (light and dark variants) used by the deck and the film end card.

    python3 presentation/make_brand_assets.py     (system python: needs Pillow, fontTools and brotli)
"""
from io import BytesIO
from pathlib import Path

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FONT_WOFF2 = ROOT / "frontend" / "src" / "assets" / "fonts" / "jost-latin-600-normal.woff2"
LOGOS = ROOT / "docs" / "design" / "HIPPARCHUS_logos_cutout" / "logos"
OUT = ROOT / "presentation" / "assets" / "brand"
SVG_OUT = ROOT / "docs" / "design" / "brand"
WATERMARK = "AI-generated"


def font(size: int) -> ImageFont.FreeTypeFont:
    f = TTFont(str(FONT_WOFF2))
    f.flavor = None
    buf = BytesIO()
    f.save(buf)
    buf.seek(0)
    return ImageFont.truetype(buf, size)


def wordmark(text: str, colour: tuple[int, int, int], height: int = 160) -> Image.Image:
    fnt = font(int(height * 0.8))
    pad = int(height * 0.12)
    track = int(height * 0.06)
    w = sum(fnt.getlength(c) + track for c in text) + 2 * pad
    im = Image.new("RGBA", (int(w), height + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x = pad
    for c in text:
        d.text((x, pad), c, font=fnt, fill=colour + (255,))
        x += fnt.getlength(c) + track
    return im


def watermarked_mark(src: Path, label_rgb: tuple[int, int, int]) -> Image.Image:
    im = Image.open(src).convert("RGBA")
    fnt = font(max(18, im.width // 14))
    bar_h = int(fnt.size * 1.5)
    out = Image.new("RGBA", (im.width, im.height + bar_h), (0, 0, 0, 0))
    out.paste(im, (0, 0))
    d = ImageDraw.Draw(out)
    tw = fnt.getlength(WATERMARK)
    x0 = (im.width - tw) / 2 - fnt.size * 0.4
    d.rounded_rectangle((x0, im.height + 4, x0 + tw + fnt.size * 0.8, im.height + bar_h - 2), radius=6, fill=(0, 0, 0, 190))
    d.text((x0 + fnt.size * 0.4, im.height + 4 + (bar_h - 6 - fnt.size) / 2 - 2), WATERMARK, font=fnt, fill=label_rgb + (255,))
    return out


def svg(text: str, fill: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 215 22" role="img" aria-label="{text}">'
            f'<text x="0" y="17" textLength="215" lengthAdjust="spacing" fill="{fill}" font-family="Jost, Futura, \'Century Gothic\', system-ui, sans-serif" '
            f'font-weight="600" font-size="17">{text}</text></svg>\n')


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    SVG_OUT.mkdir(parents=True, exist_ok=True)
    for name in ("HIPPARCHUS", "AETHENOVA"):
        for theme, rgb in (("light", (255, 255, 255)), ("dark", (20, 24, 36))):   # "light" = light text for dark backgrounds
            wordmark(name, rgb).save(OUT / f"{name.lower()}_wordmark_{theme}.png")
        (SVG_OUT / f"{name.lower()}_wordmark.svg").write_text(svg(name, "currentColor"))
    for theme in ("light", "dark"):
        watermarked_mark(LOGOS / f"hipparchus_mark_{theme}.png", (255, 255, 255)).save(OUT / f"hipparchus_mark_{theme}_watermarked.png")
    print("wrote", sorted(p.name for p in OUT.iterdir()))


if __name__ == "__main__":
    main()
