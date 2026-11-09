"""Item 0.5 (final list): no download, run, query, build, save or development date is readable anywhere.

Every date-like string (an ISO date or time, or "Month YYYY") in the README, in Judge Mode, in what the display routes send and in the generated downloads (the
mini reports, the reproduction bundles' text files, the LaTeX of the reports) must be an observation date of an epoch the project shows. Citation years (a bare
year) and observation ids are not date-like in this sense. Exempt records are not scanned: the evidence JSON files, the pre-registration records, the
owner-decision records (docs/*PREREGISTRATION*, CHANGELOG.md) and the commit history. The browser-built downloads are checked by frontend/tests/noDates.test.mjs."""
import html
import json
import re
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from hipparchus import api, minireport, minireport_tex

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "submission" / "evidence"
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
DATE = re.compile(r"\b20\d\d-\d\d-\d\d(?:[T ]\d\d:\d\d(?::\d\d)?(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)?)?|\b(?:" + "|".join(MONTHS) + r")(?: \d{1,2},)? 20\d\d\b")
ISO_DAY = re.compile(r"\b20\d\d-\d\d-\d\d\b")


# Every day an exposure or a light-curve point of the stored evidence was taken.
def _observation_dates() -> set[str]:
    """Every day an exposure or an ASAS-SN point of the stored evidence was taken: the strings under keys named date, date_obs, first_date, last_date, date_min, date_max."""
    days: set[str] = set()
    key = re.compile(r"date")

    def walk(o, k=""):
        if isinstance(o, str) and key.search(k) and re.match(r"20\d\d-\d\d-\d\d", o):
            days.add(o[:10])
        elif isinstance(o, dict):
            for kk, v in o.items():
                walk(v, kk)
        elif isinstance(o, list):
            for v in o:
                walk(v, k)
    for f in EVIDENCE.glob("*.json"):
        try:
            walk(json.loads(f.read_text(encoding="utf-8")))
        except ValueError:
            pass
    return days


OBS = _observation_dates()
OBS_MONTHS = {f"{MONTHS[int(d[5:7]) - 1]} {d[:4]}" for d in OBS}


# True if a date found in text is an allowed observation day or a stored time stamp.
def _allowed(m: str) -> bool:
    if ISO_DAY.fullmatch(m[:10]):
        # a full time stamp is a run time, not an observation day, unless the stored files hold that exact stamp (an exposure's own start time)
        return m[:10] in OBS and (len(m) == 10 or any(s.startswith(m) for s in _STAMPS))
    return m in OBS_MONTHS


# Every full time stamp that the stored evidence files contain.
def _stamps() -> set[str]:
    out: set[str] = set()
    for f in [*EVIDENCE.glob("*.json"), *(ROOT / "data" / "manifests").glob("*.json"), *(ROOT / "backend" / "hipparchus").glob("*.json"), *(ROOT / "data" / "manifests").glob("*/*.json")]:
        out |= set(re.findall(r"20\d\d-\d\d-\d\d[T ]\d\d:\d\d:\d\d[^\"\s,)]*", f.read_text(encoding="utf-8")))
    return out


_STAMPS = _stamps()


# Page text a reader sees, without comments, scripts, styles and tags.
def _visible(text: str) -> str:
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    text = re.sub(r"<(script|style)\b.*?</\1>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return html.unescape(text)


# List the dates found in `text`, each with a little context.
def _bad(name: str, text: str) -> list[str]:
    return [f"{name}: {m.group(0)!r} in ...{text[max(0, m.start() - 50):m.end() + 20]!r}" for m in DATE.finditer(text) if not _allowed(m.group(0))]


# Yield the path and value of every string in a nested structure.
def strings(o, path=""):
    if isinstance(o, str):
        yield path, o
    elif isinstance(o, dict):
        for k, v in o.items():
            yield from strings(v, f"{path}.{k}")
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from strings(v, f"{path}[{i}]")


def test_readme_and_judge_mode_show_only_observation_dates():
    assert _bad("README.md", _visible((ROOT / "README.md").read_text(encoding="utf-8"))) == []
    assert _bad("docs/index.html", _visible((ROOT / "docs" / "index.html").read_text(encoding="utf-8"))) == []


PRESETS = ["rw_aur", "barnard", "wise0855", "eps_indi_b", "r_dra"]


@pytest.mark.parametrize("route", [f"/{k}/{t}" for k in ("motion_summary", "motion_track", "external_check", "optical_check") for t in PRESETS] + ["/targets", "/explore/mover_example"])
def test_display_routes_send_only_observation_dates(route):
    r = TestClient(api.app).get(route)
    if r.status_code == 404:
        return
    bad = []
    for p, s in strings(r.json()):
        bad += _bad(f"{route}{p}", s)
    assert bad == []


@pytest.mark.parametrize("case", sorted(minireport.CASES))
def test_the_reports_the_bundles_and_the_latex_carry_no_run_date(case):
    assert _bad(f"{case}.html", _visible((minireport.REPORT_DIR / f"{case}.html").read_text(encoding="utf-8"))) == []
    assert _bad(f"{case} (rendered)", _visible(minireport.render_html(case))) == []
    assert _bad(f"{case}.tex", minireport_tex.render_tex(case)) == []
    z = zipfile.ZipFile(minireport.REPORT_DIR.parent / f"{case}.zip")
    for n in z.namelist():
        if n.endswith("README.txt"):
            assert _bad(f"{case}.zip:{n}", z.read(n).decode("utf-8", "replace")) == []
        elif n.endswith("/manifest.json"):
            man = json.loads(z.read(n))
            man.pop("run", None)             # the frozen evidence's own run record, copied as it is (an exempt record); the evidence/ files of the zip are exempt too
            assert _bad(f"{case}.zip:{n}", json.dumps(man)) == []


def test_the_date_pattern_catches_run_dates_and_lets_observation_dates_pass():
    assert _bad("x", "built 2099-01-01T10:00:00+00:00") and _bad("x", "saved March 2099") and _bad("x", "retrieved 2099-12-13")
    some = sorted(OBS)[0]
    assert OBS and _bad("x", f"taken {some}") == []
