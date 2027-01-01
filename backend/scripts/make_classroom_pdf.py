"""Builds docs/classroom.pdf: the 15-minute, one-page classroom activity for the footer link "For teachers" (owner 2026-12-15, Group 4). It is the same activity as
docs/CLASSROOM_WORKSHEET.md (which adds screenshots) and says the same things the app says (RW Aur: Likely changed, not confirmed). No numbers are added except the 15 minutes.

    cd backend && .venv/bin/python scripts/make_classroom_pdf.py
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# Repository root, the output PDF and the public address of the live app that the activity links to.
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
import pdf_stamps  # noqa: E402
OUT = ROOT / "docs" / "classroom.pdf"
APP = "https://evantampa129-hipparchus.hf.space"


# The one-page activity as an HTML string, with the plain-language case sentences read from homeCases.json.
def html() -> str:
    plain = json.loads((ROOT / "frontend" / "src" / "homeCases.json").read_text())["plain"]
    return f"""<!doctype html><html lang='en'><meta charset='utf-8'><title>HIPPARCHUS: classroom activity</title>
<style>@page{{size:A4;margin:14mm}}body{{font-size:11pt;line-height:1.4;font-family:var(--f);color:CanvasText}}:root{{--f:system-ui,sans-serif}}
h1{{font-size:18pt;margin:0 0 4pt}}h2{{font-size:12pt;margin:10pt 0 3pt}}li{{margin-bottom:3pt}}.s{{font-size:9pt;color:GrayText}}</style>
<h1>Has this star really changed? A 15-minute activity</h1>
<p><b>DRAFT: no teacher has reviewed or tried this activity yet.</b></p>
<p class='s'>For students aged about 14 and over. One browser per pair (a phone is fine). No account and nothing to install.</p>
<h2>Before you start (2 minutes, read aloud)</h2>
<p>SPHEREx is a NASA infrared telescope that photographs the same star many times. HIPPARCHUS compares those photos over time. It refuses to compare two photos when the comparison would be unfair, and it says why. This is a student project, not NASA.</p>
<h2>Do it (10 minutes)</h2>
<ol>
<li><b>Guess first.</b> Open {APP}. Under <i>Be the astronomer</i>, look at the two photos and pick an answer. Then read what the app says.</li>
<li><b>RW Aurigae.</b> Open the first card. The app says: <i>{plain['rw_aur']}</i> Why does it say &ldquo;Likely changed&rdquo; and not &ldquo;Changed&rdquo;?</li>
<li><b>WISE 0855.</b> Open it. {plain['wise0855']} Is &ldquo;no clear change&rdquo; the same as &ldquo;nothing happened&rdquo;?</li>
<li><b>Barnard&rsquo;s Star.</b> Open it. {plain['barnard']} Is a refusal a failure or a result? Give your reason.</li>
<li><b>Save one.</b> Press &ldquo;Save this result&rdquo; and keep the one-page PDF.</li>
</ol>
<h2>Talk about it (3 minutes)</h2>
<ul><li>Why is it better for a tool to say &ldquo;I will not compare these&rdquo; than to give a number every time?</li>
<li>What would you need before calling RW Aurigae&rsquo;s change confirmed?</li></ul>
<p class='s'>The results are real stored measurements and are experimental. Data: SPHEREx via NASA/IPAC IRSA. Team AETHENOVA, independent student project, not endorsed by NASA. The same activity with screenshots: docs/CLASSROOM_WORKSHEET.md in the repository.</p>
</html>"""


# Print the HTML to docs/classroom.pdf with headless Chrome or Chromium.
def build() -> Path:
    chrome = next(p for p in (shutil.which(c) for c in ("google-chrome", "chromium", "chromium-browser")) if p)
    with tempfile.TemporaryDirectory() as d:
        h = Path(d) / "c.html"
        h.write_text(html(), encoding="utf-8")
        subprocess.run([chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={OUT}", h.as_uri()], check=True, capture_output=True, timeout=120)
        pdf_stamps.blank(OUT)
    return OUT


if __name__ == "__main__":
    print(build())
