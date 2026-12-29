"""Data for "The big picture": every stored image pair is one dot, with the reason it cannot be compared, if any.

Written mostly by an AI coding assistant (Anthropic Claude). Nothing is measured here: each pair's state is what the app's own
compatibility rule says about the stored evidence of three stars. One cause per refused pair, in this order: saturation
(the star's pixels overflow in either picture), wavelength, flagged pixels, other.
"Can't be compared" does not mean "false".
Run: python backend/scripts/make_bigpicture.py
"""
from __future__ import annotations

import itertools
import json
import os
import sys
from pathlib import Path

os.environ["HIPPARCHUS_OFFLINE"] = "1"
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from hipparchus import pair_check  # noqa: E402

EVIDENCE = ROOT / "submission" / "evidence"
OUT = ROOT / "frontend" / "public" / "bigpicture"
STARS = (("rw_aur", "d1", "RW Aurigae"), ("wise0855", "d6", "WISE 0855"), ("barnard", "d6", "Barnard's Star"))
CAUSES = ("kept", "wavelength", "saturation", "flagged", "other")


def saturated(epoch: dict) -> bool:
    return any("OVERFLOW" in i["message"] for i in epoch["issues"])


def cause(a: dict, b: dict) -> str:
    v = pair_check.check_pair(a, b)
    if v["kind"] != "refused":
        return "kept"
    if saturated(a) or saturated(b):
        return "saturation"
    if "wavelength_mismatch" in v["codes"]:
        return "wavelength"
    return "flagged" if "flagged_pixels" in v["codes"] else "other"


def build() -> dict:
    stars, counts = [], dict.fromkeys(CAUSES, 0)
    for star, detector, name in STARS:
        epochs = json.loads((EVIDENCE / f"{star}_spherex-{detector}.json").read_text())["epochs"]
        pairs = []
        for i, j in itertools.combinations(range(len(epochs)), 2):
            c = cause(epochs[i], epochs[j])
            counts[c] += 1
            pairs.append([i, j, CAUSES.index(c)])
        stars.append({"id": star, "name": name,
                      "epochs": [[e["obs_id"], e["date_obs"][:10], None if e["wavelength_um"] is None else round(e["wavelength_um"], 3)] for e in epochs],
                      "pairs": pairs})
    return {"causes": list(CAUSES), "counts": counts, "total": sum(counts.values()), "stars": stars}


def main() -> None:
    from fastapi.testclient import TestClient

    from hipparchus import api

    data = build()
    client = TestClient(api.app)
    OUT.mkdir(parents=True, exist_ok=True)
    for s in data["stars"]:
        aid = client.get(f"/explore/stored_preset/{s['id']}/analysis").json()["analysis_id"]
        for obs_id, *_ in s["epochs"]:
            r = client.get(f"/analysis/{aid}/epoch/{obs_id}.png")
            if r.status_code == 200:
                (OUT / f"{obs_id}_{s['id']}.png").write_bytes(r.content)
            else:
                print("no picture", s["id"], obs_id, r.status_code)
    (OUT / "data.json").write_text(json.dumps(data, separators=(",", ":")) + "\n")
    print(data["total"], data["counts"])


if __name__ == "__main__":
    main()
