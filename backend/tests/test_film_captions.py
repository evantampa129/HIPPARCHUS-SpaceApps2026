"""Owner 2026-12-16 (B4): the captions of the 29-second film never say RW Aur brightened or changed without "likely" or "not confirmed", and the title cards of the
film say the same. video/remotion/ is the source of the re-recorded film: its .srt and .vtt are the burned-in text of captions.ts, cue for cue.
The film under the usual name is the earlier recording; its own subtitles are held to the same wording rule."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
V = ROOT / "video"
CLAIM = re.compile(r"\b(brighten(?:ed|s)?|brighter|changed|changes)\b", re.I)
SAFE = re.compile(r"likely|not confirmed", re.I)


# The caption texts written in the film's captions source file.
def _cues_ts():
    src = (V / "remotion" / "src" / "captions.ts").read_text()
    return [json.loads(f'"{m.group(3)}"') for m in re.finditer(r'startMs: (\d+), endMs: (\d+), text: "((?:[^"\\]|\\.)*)"', src)]


# The caption texts of a subtitle file, one line per cue.
def _cues_srt(name):
    blocks = [b for b in (V / name).read_text().split("\n\n") if "-->" in b]
    return [b.strip().split("\n", 2)[2].replace("\n", " ") for b in blocks]


# Sentences about RW Aur that make a claim without a hedge.
def _bad(text):
    return [s for s in re.split(r"(?<=[.!?])\s+", text) if re.search(r"RW\s*Aur", s, re.I) and CLAIM.search(s) and not SAFE.search(s)]


def test_the_caption_checker_catches_a_bare_claim():
    assert _bad("RW Aurigae: ×2.56 brighter.") and not _bad("RW Aurigae: likely ×2.56 brighter, not confirmed.")


def test_no_caption_of_the_film_says_rw_aur_brightened_or_changed_without_likely_or_not_confirmed():
    cues = _cues_ts()
    assert len(cues) >= 9 and any("RW Aur" in c for c in cues)
    for c in cues:
        assert not _bad(c), c


def test_the_srt_and_vtt_carry_exactly_the_burned_in_text():
    ts = _cues_ts()
    assert _cues_srt("hipparchus_demo_30s_rerecorded.en.srt") == ts
    assert _cues_srt("hipparchus_demo_30s_rerecorded.en.vtt") == ts


def test_the_subtitles_of_the_earlier_film_agree_and_make_no_bare_claim():
    cues = _cues_srt("hipparchus_aethenova_29s.en.srt")
    assert len(cues) >= 9 and cues == _cues_srt("hipparchus_aethenova_29s.en.vtt")
    for c in cues:
        assert not _bad(c), c


def test_the_title_cards_of_the_film_say_likely_and_not_confirmed():
    tsx = (V / "remotion" / "src" / "hipparchus.tsx").read_text()
    heads = re.findall(r'headline="([^"]+)"', tsx)
    rw = [h for h in heads if "RW AUR" in h]
    assert rw and all("LIKELY" in h for h in rw), rw
    assert 'tag="NOT CONFIRMED"' in tsx and "comparison star differs by 14% ± 9%" in tsx
    assert not re.search(r"BRIGHTENED|×2\.56\s*measured", tsx.split("export const Hipparchus")[1])
