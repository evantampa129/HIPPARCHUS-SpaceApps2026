# Written mostly by an AI coding assistant (Anthropic Claude); see "The sky film" in docs/details.html.
"""Write the films of the five challenge targets into frontend/public/sky/, so the home page can play them at once.

Uses the same route the app serves (GET /sky/frames), on real IRSA cutouts; it downloads what the cache does not hold. Nothing is simulated.
Run: HIPPARCHUS_CACHE_DIR=<dir> python backend/scripts/make_sky_frames.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "frontend" / "public" / "sky"

# (id, name, RA, Dec, detector). RA/Dec are positions at about 2026.0. WISE 0855 moves 8 arcsec a year: the coordinates the challenge page prints are
# where it was years ago, about 126 arcsec east of where it is now, so its film is centred on the present position and says so (MOVED below).
TARGETS = [
    ("barnard", "Barnard's Star", 269.4463, 4.7667, "SPHEREx-D6"),
    ("eps_indi_b", "Epsilon Indi B", 331.096644, -56.80066, "SPHEREx-D3"),
    ("wise0855", "WISE 0855-0714", 133.759985, -7.242397, "SPHEREx-D6"),
    ("rw_aur", "RW Aurigae", 76.956, 30.401, "SPHEREx-D1"),
]

# Targets whose often-quoted coordinates are out of date: (the old position, the sentence shown with the film).
MOVED = {"wise0855": ((133.795129, -7.245147), "This object moves fast. The often-quoted position 08h55m10.8s, \u221207\u00b014\u203243\u2033 is where it was "
                      "years ago; this film is centred about 2\u2032 west, where it is now.")}


def main() -> int:
    # Listings of this build go to a throwaway folder: left in data/runtime/manifests they would change what an offline server of this tree answers.
    os.environ.setdefault("HIPPARCHUS_RUNTIME_MANIFEST_DIR", tempfile.mkdtemp(prefix="sky-listings-"))
    from hipparchus import api_sky
    from hipparchus.target_evidence import preset_position
    OUT.mkdir(parents=True, exist_ok=True)
    targets = TARGETS + [("r_dra", "R Draconis", *preset_position("r_dra"), "SPHEREx-D3")]
    index = []
    for tid, name, ra, dec, detector in targets:
        film = api_sky.sky_frames(ra=ra, dec=dec, detector=detector, limit=None, fov_arcmin=None, progress_id=None)
        if not film["visits"] or film["n_failed"]:
            print(f"{tid}: {len(film['visits'])} frames, {film['n_failed']} failed downloads; not written", file=sys.stderr)
            return 1
        film.update(id=tid, name=name, generated_at=datetime.now(UTC).isoformat(timespec="seconds"))
        # The day view is most of the bytes and is rarely opened: it goes in its own file, fetched when asked for.
        days = film["days"]
        (OUT / f"{tid}.days.json").write_text(json.dumps(days, separators=(",", ":")) + "\n")
        film = {**film, "days": [], "days_file": True}
        (OUT / f"{tid}.json").write_text(json.dumps(film, separators=(",", ":")) + "\n")
        was, note = MOVED.get(tid, (None, None))
        index.append({"id": tid, "name": name, "ra": ra, "dec": dec, "detector": detector, "fov_arcmin": film["fov_arcmin"],
                      **({"was_ra": was[0], "was_dec": was[1], "note": note} if was else {})})
        print(f"{tid}: {film['n_exposures']} exposures, {len(film['visits'])} visits, {len(days)} days", flush=True)
    (OUT / "index.json").write_text(json.dumps(index, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
