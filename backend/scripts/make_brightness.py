# Written by an AI coding assistant (Anthropic Claude).
"""Yearly ground-based brightness of RW Aurigae and R Draconis, for the diagram on the first screen.

    python backend/scripts/make_brightness.py path/to/folder_with_rw_aur.csv_and_r_dra.csv

The inputs are the ASAS-SN Sky Patrol V3 light curves (stars 1026680 and 17295172), kept outside the repository: only one number
per year leaves them. One band (g), the Sky Patrol "Default" quality mask and detections only, as in the external check; each
night is reduced to its median, and a year is the middle, brightest and faintest of its nights. The dates of SPHEREx pictures
are only marked: an optical magnitude is never compared with a SPHEREx value.
"""
import collections
import csv
import hashlib
import json
import statistics
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "submission" / "evidence"
OUT = ROOT / "frontend" / "src" / "brightness.json"
BAD = 0x617   # Sky Patrol "Default": bad pixel, saturated, and the other rejection bits
STARS = {"rw_aur": ("RW Aurigae", 1026680), "r_dra": ("R Draconis", 17295172)}


# The date of a Julian day number.
def day(jd: float) -> datetime:
    return datetime(1858, 11, 17) + timedelta(days=jd - 2400000.5)


# The dates of the SPHEREx pictures of one star, from the stored evidence.
def spherex_dates(star: str) -> list[str]:
    if star == "rw_aur":
        epochs = json.loads((EVIDENCE / "rw_aur_spherex-d1.json").read_text())["epochs"]
        return sorted({e["date_obs"][:10] for e in epochs})
    return [d["date"] for d in json.loads((EVIDENCE / "rdra_optical.json").read_text())["days"]]


# One value per year from the accepted nights, and how many measurements were left out.
def years(rows: list[dict]) -> tuple[list[dict], int]:
    nights: dict[int, list[float]] = collections.defaultdict(list)
    left_out = 0
    for r in rows:
        if r["band"] != "g":
            continue
        if int(r["quality"]) & BAD or r["detected"] != "1":
            left_out += 1
            continue
        nights[int(float(r["bjd"]))].append(float(r["mag"]))
    by_year: dict[int, list[float]] = collections.defaultdict(list)
    for jd, mags in nights.items():
        by_year[day(jd + 0.5).year].append(statistics.median(mags))
    return [{"year": y, "nights": len(v), "middle": round(statistics.median(v), 2), "brightest": round(min(v), 2), "faintest": round(max(v), 2)}
            for y, v in sorted(by_year.items())], left_out


def build(folder: Path) -> dict:
    out = {}
    for star, (name, number) in STARS.items():
        path = folder / f"{star}.csv"
        text = path.read_text()
        head = [line for line in text.splitlines() if line.startswith("#")]
        release = next(line for line in head if line.startswith("# citation")).split("release ")[1].split()[0]
        values, left_out = years(list(csv.DictReader(line for line in text.splitlines() if not line.startswith("#"))))
        out[star] = {"name": name, "band": "g", "asassn_star_id": number, "release_id": release, "file_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                     "left_out_measurements": left_out, "years": values, "spherex_dates": spherex_dates(star)}
    return out


if __name__ == "__main__":
    out = build(Path(sys.argv[1]))
    OUT.write_text(json.dumps(out, separators=(",", ":")) + "\n")
    for star, o in out.items():
        print(star, o["left_out_measurements"], [(y["year"], y["middle"], y["nights"]) for y in o["years"]], len(o["spherex_dates"]))
