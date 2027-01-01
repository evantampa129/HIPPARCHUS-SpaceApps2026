"""Data for "Can you fool HIPPARCHUS?" (frontend/public/foolus/). Written mostly by an AI coding assistant (Anthropic Claude).

SIMULATED CHANGE on real images. For one pair that can be compared and one that cannot, the brightness of the star in the second picture is multiplied
by each slider value (only within STAR_RADIUS_PX of the star, above its own sky), and the pair goes through the same frozen steps as any pair of the
app: compare.compare, calibration_floor.annotate, display_verdict.chip_word. Nothing here enters the evidence or any export.

    HIPPARCHUS_OFFLINE=1 python backend/scripts/make_fool_us.py      (needs the stored cutouts in data/cache)
"""
from __future__ import annotations

import dataclasses
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

sys.path.insert(0, str(Path(__file__).resolve().parent))

import make_fooled  # noqa: E402
import numpy as np  # noqa: E402

from hipparchus import calibration_floor, compare, display_verdict, pipeline  # noqa: E402

OUT = ROOT / "frontend" / "public" / "foolus"
TIMES = [0.5, 1.0, 1.5, 2.0, 2.5, 3.0]
STAR_RADIUS_PX = 4
TARGET = (76.956, 30.401, "SPHEREx-D1")      # RW Aurigae
PAIRS = {"comparable": ("2025W36_1A_0606_2", "2026W10_1A_0445_2"), "refused": ("2025W36_1A_0446_3", "2025W36_1A_0446_4")}


def scaled(b, k: float):
    """The picture b with the star's light above the sky multiplied by k; the rest of the picture and its noise are left as they are."""
    yy, xx = np.mgrid[: b.image.shape[0], : b.image.shape[1]]
    sky = compare.photometry(b.image, b.variance, b.bad, b.x, b.y)["sky"]
    near = np.hypot(xx - b.x, yy - b.y) <= STAR_RADIUS_PX
    return dataclasses.replace(b, image=np.where(near, sky + k * (b.image - sky), b.image))


def answer(a, b, k: float, floor) -> dict:
    c = compare.compare(a, scaled(b, k))
    if not c["verdict"]["comparable"]:
        return {"times": k, "word": display_verdict.chip_word([]), "codes": c["verdict"]["codes"], "ratio": None}
    calibration_floor.annotate(c, floor)
    return {"times": k, "word": display_verdict.chip_word([c]), "codes": [], "ratio": round(c["flux_ratio"], 2)}


def build() -> tuple[dict, dict[str, bytes]]:
    epochs = {e.obs_id: e for e in pipeline.load_epochs(*TARGET, all_if_cached=True)["epochs"]}
    floor = calibration_floor.load()
    data, pictures = {"label": "SIMULATED CHANGE on a real image", "star": "RW Aurigae", "times": TIMES, "pairs": []}, {}
    for key, (ida, idb) in PAIRS.items():
        a, b = epochs[ida], epochs[idb]
        # the same north-up drawing as the journey; one brightness scale for every picture of the pair, the brightest edit included
        edits = [scaled(b, k) for k in TIMES]
        for i, edit in enumerate(edits):
            made = make_fooled.north_up_pair(a, edit, *TARGET[:2], scale_with=(edits[-1],))
            pictures[f"{key}_a.png"], pictures[f"{key}_b{i}.png"] = made["a"], made["b"]
        data["pairs"].append({"key": key, "a": ida, "b": idb, "answers": [answer(a, b, k, floor) for k in TIMES]})
    return data, pictures


def main() -> None:
    data, pictures = build()
    OUT.mkdir(parents=True, exist_ok=True)
    for name, png in pictures.items():
        (OUT / name).write_bytes(png)
    (OUT / "data.json").write_text(json.dumps(data, indent=1) + "\n")
    print(json.dumps(data))


if __name__ == "__main__":
    main()
