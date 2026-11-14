"""Builds docs/hipparchus_everything.zip for Judge Mode (owner 2026-12-15, Group 3): the report, the slides, the film with its captions, a one-page PDF for each of the three
stored cases, the evidence files of the three cases and the blind test, and a README.txt that lists every file with its sha256. Nothing here computes a result: the one-pagers
only repeat the words and numbers already in frontend/src/homeCases.json and frontend/src/caseThumbs.json. The zip is made with fixed file dates, so a rebuild does not change it.

    cd backend && .venv/bin/python scripts/make_download_zip.py
"""
from __future__ import annotations

import base64
import hashlib
import html
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

# Paths, button labels for each kind of result, evidence file of each case and the fixed zip file date.
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "scripts"))
import pdf_stamps  # noqa: E402
OUT = ROOT / "docs"
ZIP = OUT / "hipparchus_everything.zip"
LABEL = {"likely": "Likely changed, not confirmed", "refused": "We can't tell: comparison refused", "notsig": "No clear change", "changed": "Changed"}
EVIDENCE = {"rw_aur": "rw_aur_spherex-d1.json", "barnard": "barnard_spherex-d6.json", "wise0855": "wise0855_spherex-d6.json"}
FILM = ROOT / "video" / "hipparchus_demo_30s.mp4"
FIXED = (2026, 1, 1, 0, 0, 0)


# Find a Chrome or Chromium binary to print the one-page PDFs.
def _chrome() -> str:
    for c in ("google-chrome", "chromium", "chromium-browser"):
        p = shutil.which(c)
        if p:
            return p
    raise SystemExit("no Chrome/Chromium found to make the one-page PDFs")


# A case thumbnail as an inline data address so the one-page HTML needs no other file.
def _img(name: str) -> str:
    b = (ROOT / "frontend" / "src" / "assets" / "cases" / name).read_bytes()
    return "data:image/webp;base64," + base64.b64encode(b).decode()


# The one-page HTML of a stored case, repeating only words and numbers that already exist in the app data.
def case_html(c: dict, plain: str, th: dict) -> str:
    e = html.escape
    return f"""<!doctype html><html lang='en'><meta charset='utf-8'><title>HIPPARCHUS {e(c['star'])}</title>
<style>@page{{size:A4;margin:14mm}}body{{font:11pt/1.4 system-ui,sans-serif;color:#111;margin:0}}h1{{font-size:20pt;margin:0 0 4pt}}
.b{{display:inline-block;border:1px solid #111;border-radius:4pt;padding:1pt 6pt;font-weight:600;margin-bottom:8pt}}
.ph{{display:flex;gap:8pt;margin:8pt 0}}.ph figure{{margin:0;flex:1}}.ph img{{width:100%;max-height:70mm;object-fit:contain;background:#000}}.ph figcaption{{font-size:9pt}}
.s{{font-size:9pt;color:#333}}.f{{margin-top:10pt;border-top:2px solid #111;padding-top:4pt}}</style>
<p class='s'>HIPPARCHUS · NASA SPHEREx photos compared fairly</p><h1>{e(c['star'])}: {e(c['title'])}</h1><div class='b'>{e(LABEL[c['kind']])}</div>
<p>{e(plain)}</p>
<div class='ph'><figure><img src='{_img(th['a']['file'])}' alt=''><figcaption>Earlier · {e(th['a']['date'])}</figcaption></figure>
<figure><img src='{_img(th['b']['file'])}' alt=''><figcaption>Later · {e(th['b']['date'])}</figcaption></figure></div>
<p><b>Key number.</b> {e(c['key'])}.</p><p class='s'>{e(c['detail'])}</p>
<p class='s'><b>Source.</b> SPHEREx data release 1, NASA/IPAC IRSA archive. <b>Method.</b> v2.1 (frozen), detection threshold 5 sigma.
<b>Evidence file.</b> submission/evidence/{EVIDENCE[c['id']]} (in this zip).</p>
<p class='f s'>Experimental. Student project by team AETHENOVA. Not NASA.</p></html>"""


# Make the one-page PDFs, collect the files, write the README with checksums and pack everything with fixed dates.
def build() -> Path:
    cases = json.loads((ROOT / "frontend" / "src" / "homeCases.json").read_text())
    thumbs = json.loads((ROOT / "frontend" / "src" / "caseThumbs.json").read_text())["cases"]
    chrome = _chrome()
    files: dict[str, Path] = {}
    tmp = Path(tempfile.mkdtemp(prefix="hipp_zip_"))
    try:
        for c in cases["cases"]:
            h = tmp / f"{c['id']}.html"
            h.write_text(case_html(c, cases["plain"][c["id"]], thumbs[c["id"]]), encoding="utf-8")
            pdf = tmp / f"case_{c['id']}.pdf"
            subprocess.run([chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={pdf}", h.as_uri()],
                           check=True, capture_output=True, timeout=120)
            pdf_stamps.blank(pdf)
            files[f"cases/{c['id']}_one_page.pdf"] = pdf
        files["report.pdf"] = ROOT / "report" / "HIPPARCHUS_AETHENOVA_FINAL.pdf"
        files["slides.pdf"] = ROOT / "presentation" / "HIPPARCHUS_AETHENOVA_FINAL.pdf"
        files[f"film/{FILM.name}"] = FILM
        vtt = FILM.with_name("hipparchus_aethenova_29s.en.vtt")
        if vtt.exists():
            files[f"film/{vtt.name}"] = vtt
        for name in (*EVIDENCE.values(), "blind_test.json", "external_check_rw_aur.json", "rw_aur_external_check.json", "calibration_floor.json"):
            p = ROOT / "submission" / "evidence" / name
            if p.exists():
                files[f"evidence/{name}"] = p
        for ws in ("WORKSHEET_BARNARD_MOTION.md", "WORKSHEET_WHY_NOT_COMPARE.md", "WORKSHEET_FIND_THE_ASTEROID.md"):
            files[f"classroom/{ws}"] = ROOT / "docs" / ws
        # Checksum of every file, listed in README.txt.
        sums = {k: hashlib.sha256(v.read_bytes()).hexdigest() for k, v in files.items()}
        readme = ["HIPPARCHUS (team AETHENOVA): everything for judges in one file.", "Student project, not NASA. Method: the frozen pair check.", "",
                  "Every file below, with its sha256 (check with: sha256sum -c, or compare by hand):", ""]
        readme += [f"{sums[k]}  {k}" for k in sorted(sums)]
        readme += ["", "report.pdf          the research report", "slides.pdf          the seven slides", "film/               the 29-second film and its English captions",
                   "cases/              one page per stored case (RW Aur, WISE 0855, Barnard's Star)", "evidence/           the evidence files behind those pages", "classroom/          three short worksheets with answer keys", ""]
        ZIP.parent.mkdir(parents=True, exist_ok=True)
        # README first, then the files in sorted order, each with the fixed date so a rebuild gives the same zip.
        with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as z:
            for name, data in [("README.txt", "\n".join(readme).encode())] + [(k, files[k].read_bytes()) for k in sorted(files)]:
                zi = zipfile.ZipInfo(name, FIXED); zi.compress_type = zipfile.ZIP_DEFLATED; zi.external_attr = 0o644 << 16
                z.writestr(zi, data)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return ZIP


# Zip size as text for the page, one decimal below 10 MB.
def size_text() -> str:
    mb = ZIP.stat().st_size / 1e6
    return f"{mb:.0f} MB" if mb >= 10 else f"{mb:.1f} MB"


if __name__ == "__main__":
    p = build()
    print(p, size_text())
