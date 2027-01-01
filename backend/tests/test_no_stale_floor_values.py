"""Sweep: the retired 12.5% field-star floor and the frozen first-submission stability counts (24/24, 18/24, 34/34, 35/35, 12.4σ) are never shown as current values.

Every occurrence in a public text must sit next to a word that labels it as history. Dated records of what a past run found are listed with the reason they stay."""
import html
import re
import zipfile
from pathlib import Path

from public_docs import ON_THE_PAGE, exists, read

ROOT = Path(__file__).resolve().parents[2]
PATTERN = re.compile(r"12\.5\s?\\?%|\b24/24|\b18/24|\b34/34|\b35/35|12\.4\s?(?:σ|\\sigma|\$\\sigma)")
LABEL = re.compile(r"retired|historical|history|frozen|first[- ]submission|as published|earlier", re.I)

# Dated records that describe a past state and stay as they are (reason in the value).
STAYS = {
    "report/hipparchus_live_retest_report.tex": "TR-2026-04 is a dated record of what the live re-test found on 2026-12-09 (NF-01); its finding is closed by robustness_current_floor.json",
    "report/hipparchus_live_qa_report.tex": "dated QA record",
}
FILES = (["README.md", "CLAIMS.md", "docs/index.html", "docs/NUMBERS.txt", "docs/DETAILS.md", "docs/EXPERIMENTS.md", "docs/REPLICATE.md", "docs/SKY_FILM.md", "SUBMISSION.md", "docs/EXPERT_PACK.txt", "submission/portal_texts.md",
          "submission/benchmark/README.txt", "video/credits.txt", "FINAL_IMPLEMENTATION_CHECKLIST.md",
          "report/HIPPARCHUS_AETHENOVA_FINAL.tex", "report/hipparchus_scientific_report.tex", "frontend/src/App.tsx", "frontend/src/homeCases.json",
          "backend/scripts/make_judge_site.py", "presentation/build_deck.py"]
         + [str(p.relative_to(ROOT)) for pat in ("video/remotion/src/*.ts*", "video/*.srt", "video/*.vtt", "docs/media/*.vtt", "visualizations/manim/scenes/*.py", "docs/*.md", "docs/*.txt", "submission/preregistrations/*.txt")
            for p in ROOT.glob(pat)])


# Yield the text of each listed file that exists.
def _texts():
    for f in sorted(set(FILES)):
        if exists(f):
            yield f, re.sub(r"<[^>]+>", " ", read(f) if f in ON_THE_PAGE else (ROOT / f).read_text(errors="ignore"))
    for deck in ("presentation/HIPPARCHUS_AETHENOVA_FINAL.pptx", "submission/original/HIPPARCHUS_AETHENOVA_FINAL.pptx"):   # both the new and the submitted slides
        z = zipfile.ZipFile(ROOT / deck)
        yield deck, "\n".join(html.unescape(t) for n in sorted(z.namelist()) if re.fullmatch(r"ppt/slides/slide\d+\.xml", n) for t in re.findall(r"<a:t>([^<]*)</a:t>", z.read(n).decode("utf-8")))


def test_every_retired_value_is_labelled_as_history():
    bad = []
    for f, text in _texts():
        for m in PATTERN.finditer(text):
            around = text[max(0, m.start() - 320): m.end() + 320]
            if not LABEL.search(around):
                bad.append((f, m.group(0), around[250:420].replace("\n", " ")))
    assert not bad, bad


# RULE CHANGE (owner): the slides in use are the new seven short ones (test_new_deck.py). These rules are about the submitted slides, kept byte for byte.
def test_the_current_counts_are_what_the_slides_and_the_credits_show():
    z = zipfile.ZipFile(ROOT / "submission" / "original" / "HIPPARCHUS_AETHENOVA_FINAL.pptx")
    slides = " ".join(html.unescape(z.read(n).decode("utf-8")) for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n))
    assert "25/25" in slides and "36/36" in slides
    assert "25/25 robustness" in (ROOT / "video" / "credits.txt").read_text()


def test_the_stays_list_is_complete():
    # RULE CHANGE: docs/ops moved out of git, so the list names only tracked files; the check also fails on an untracked entry
    import subprocess
    tracked = set(subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split())
    assert all((ROOT / k).exists() and k in tracked for k in STAYS)
