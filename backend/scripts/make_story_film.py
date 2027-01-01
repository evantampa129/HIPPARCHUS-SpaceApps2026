"""The 30-second story film (video/hipparchus_story_30s.mp4). Written mostly by an AI coding assistant (Anthropic Claude).

The pictures are the stored real SPHEREx pairs of the app (frontend/public/fooled/) and every number is read from data.json there.
Words are burned into the frames as subtitles; there is no sound. The submitted film (hipparchus_demo_30s.mp4) is not touched.

    python backend/scripts/make_story_film.py
"""
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FOOLED = ROOT / "frontend" / "public" / "fooled"
FONTS = ROOT / "frontend" / "src" / "assets" / "fonts"
OUT = ROOT / "video" / "hipparchus_story_30s.mp4"
SENTENCE = "Learn to tell a real discovery from a false one."


def scenes() -> list[tuple[int, str, list[tuple[str, str]], str]]:
    """(seconds, subtitle, [(picture, label)], badge) in order: the trap (0-10), its cause (10-20), the right answer (20-30)."""
    t = next(p for p in json.loads((FOOLED / "data.json").read_text())["journey"] if p["key"] == "trap")
    a, b = (f"{t['img']}_a.png", "First"), (f"{t['img']}_b.png", "Second")
    colour = [(a[0], f"{t['wavelength_a_um']} µm"), (b[0], f"{t['wavelength_b_um']} µm")]
    return [
        (4, "Correct images, compared wrongly, can make false discoveries.", [a, b], ""),
        (6, f"One star, {t['minutes_apart']} minutes apart. Subtraction says: {t['percent']}% change!", [a, b, (f"{t['img']}_diff.png", "Second minus first")], ""),
        (10, "But each picture saw a different colour of infrared light.", colour, ""),
        (5, "We can't tell. That does not mean the change is false.", colour, "✕ Can we trust this comparison? No"),
        (5, SENTENCE, [], ""),
    ]


def page(subtitle: str, pictures: list[tuple[str, str]], badge: str) -> str:
    figures = "".join(f"<figure><img src='{(FOOLED / f).as_uri()}'><figcaption>{label}</figcaption></figure>" for f, label in pictures)
    return f"""<!doctype html><meta charset='utf-8'><style>
@font-face{{font-family:J;src:url('{(FONTS / "jost-latin-400-normal.woff2").as_uri()}')}}
@font-face{{font-family:J;font-weight:600;src:url('{(FONTS / "jost-latin-600-normal.woff2").as_uri()}')}}
html,body{{margin:0;width:1280px;height:720px;overflow:hidden;background:#0b1426;color:#e6e9f0;font-family:J,sans-serif}}
main{{height:560px;display:flex;align-items:center;justify-content:center;gap:40px}}
figure{{margin:0;text-align:center;font-size:28px;color:#9aa3b5}} img{{width:360px;height:360px;image-rendering:pixelated;border:1px solid #26365a;border-radius:8px}}
p{{margin:0 auto;max-width:1100px;height:160px;display:flex;align-items:center;justify-content:center;text-align:center;font-size:40px;line-height:1.3}}
.big{{font-size:56px;font-weight:600;max-width:900px}} .badge{{position:absolute;top:8px;left:50%;transform:translateX(-50%);color:#ff6b6b;border:4px solid;border-radius:999px;padding:0 24px;font-size:28px;white-space:nowrap}}
.src{{position:absolute;top:16px;right:24px;font-size:18px;color:#9aa3b5}}
</style>{'<div class="badge">' + badge + '</div>' if badge else ''}<div class='src'>Real images: NASA SPHEREx</div>
<main>{figures or '<p class="big">' + subtitle + '</p>'}</main><p>{subtitle if figures else 'Data: NASA SPHEREx, from the IRSA archive'}</p>"""


def build() -> Path:
    chrome = next(p for p in (shutil.which(c) for c in ("google-chrome", "chromium", "chromium-browser")) if p)
    OUT.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        listing = []
        for i, (seconds, subtitle, pictures, badge) in enumerate(scenes()):
            (d / f"{i}.html").write_text(page(subtitle, pictures, badge), encoding="utf-8")
            subprocess.run([chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--allow-file-access-from-files", "--hide-scrollbars", "--force-device-scale-factor=1",
                            "--window-size=1280,720", f"--screenshot={d / f'{i}.png'}", (d / f"{i}.html").as_uri()], check=True, capture_output=True, timeout=120)
            listing += [f"file '{i}.png'", f"duration {seconds}"]
        listing.append(f"file '{len(scenes()) - 1}.png'")
        (d / "list.txt").write_text("\n".join(listing))
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(d / "list.txt"), "-vf", "fps=25,format=yuv420p",
                        "-t", str(sum(s[0] for s in scenes())), "-c:v", "libx264", "-movflags", "+faststart", str(OUT)], check=True, timeout=300)
    return OUT


if __name__ == "__main__":
    print(build())
