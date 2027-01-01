"""Estimate track false alarms from matched controls or a labelled shuffle pilot."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from hipparchus import archive, cutouts, motion, quality
from hipparchus.cache_io import atomic_write
from reproduce_motion import arrays, detect_all, motion_mask
from reproduce_motion_followup import run_link_vetted

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "submission/evidence/motion_check.json"


# Load the Kleopatra field and its detections from the saved report.
def kleopatra():
    report = json.loads(EVIDENCE.read_text())
    field = report["field"]
    ra, dec, size = (field[key] for key in ("ra_center", "dec_center", "cutout_size_deg"))
    epochs = []
    for ex in report["exposures"]:
        url = ex["cutout_url"].split("?", 1)[0]
        cached = cutouts.fetch(url, ra, dec, size=size, offline=True)
        if cached["sha256"] != ex["cutout_sha256"]:
            raise ValueError(f"Cutout checksum mismatch for {ex['obs_id']}")
        pos = ex["horizons_spherex"]
        epoch = quality.load(cached["path"], ex["obs_id"], pos["ra"], pos["dec"])
        epoch.bad, _ = motion_mask(cached["path"], epoch)
        epochs.append(epoch)
    t, xi, eta, err, epoch, _ = arrays(detect_all(epochs), ra, dec)
    return t, xi, eta, err, epoch


# Link the detections of the real field into tracks.
def field_tracks(field):
    return run_link_vetted(*(field[key] for key in ("mjd", "xi", "eta", "error", "epoch")))[1]


# Shuffle the visit labels count times and link the detections again, to see how many tracks arise by chance.
def shuffled_controls(detections, count, seed):
    t, xi, eta, err, epoch = detections
    labels = motion.visits(t)
    starts = np.array([t[labels == label].min() for label in np.unique(labels)])
    offsets = t - starts[labels]
    rng = np.random.default_rng(seed)
    for _ in range(count):
        shuffled = rng.permutation(starts)[labels] + offsets
        yield run_link_vetted(shuffled, xi, eta, err, epoch)[1]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--controls", type=Path, help="JSON list of independent field detection tables")
    parser.add_argument("--trials", type=int, default=19, help="number of visit shuffles for the pilot")
    parser.add_argument("--seed", type=int, default=20261119)
    parser.add_argument("--output", type=Path, default=archive.DATA_DIR / "cache/track_false_alarm.json")
    args = parser.parse_args()
    if args.trials < 1:
        parser.error("--trials must be positive")
    detections = kleopatra()
    tracks = run_link_vetted(*detections)[1]
    report = {"input_evidence_sha256": hashlib.sha256(EVIDENCE.read_bytes()).hexdigest()}
    if args.controls:
        content = args.controls.read_bytes()
        fields = json.loads(content)
        ids = [field["id"] for field in fields]
        if len(ids) != len(set(ids)) or "kleopatra" in ids:
            parser.error("control fields must have unique IDs and exclude the candidate field")
        controls = [field_tracks(field) for field in fields]
        report.update(method="independent control fields", fields=ids,
                      controls_sha256=hashlib.sha256(content).hexdigest())
    else:
        controls = list(shuffled_controls(detections, args.trials, args.seed))
        report.update(method="SIMULATED null pilot: permuted visit start times of the real Kleopatra detections",
                      seed=args.seed, limitation="Reuses one field, including the real asteroid detections. "
                      "These empirical ranks cannot substitute for independent matched control fields.")
    report["tracks"] = motion.track_false_alarm(tracks, controls)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(args.output, (json.dumps(report, indent=1, allow_nan=False) + "\n").encode())
    print(json.dumps(report, indent=1))
