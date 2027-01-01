"""Writes submission/evidence/zero_point_run_files.json: the SHA-256 and size of every cutout the zero point run downloaded, from the run's download log (local/zp_download_log.json), and the counts of the region selection (local/zp_selection.json). No path of the machine is stored."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def selection(sel: dict) -> dict:
    return {b: {"candidate_regions_read": len(v["candidates_tried"]), "most_reference_stars_in_one_region": max(x["n_reference_stars"] for x in v["candidates_tried"]), "qualifying_regions": v["qualifying_regions"], "size_deg": v["size_deg"]} for b, v in sel["bands"].items()}


def build(log: dict, sel: dict) -> dict:
    files = []
    for key, reg in sorted(log["regions"].items()):
        for fe in reg.get("files", []):
            if "sha256" in fe:
                files.append({"field": key, "file": fe["file"], "obs_id": fe.get("obs_id"), "detector": fe.get("detector"), "bytes": fe["bytes"], "sha256": fe["sha256"], "in_band_at_centre": fe.get("in_band_at_centre")})
    return {"label": "SHA-256 of every cutout downloaded for the zero point run (EXPERIMENTAL)", "n_files": len(files), "selection": selection(sel), "total_bytes": sum(f["bytes"] for f in files), "run_total_bytes": log["total_bytes"], "files": files}


if __name__ == "__main__":
    out = build(json.loads((ROOT / "local" / "zp_download_log.json").read_text()), json.loads((ROOT / "local" / "zp_selection.json").read_text()))
    (ROOT / "submission" / "evidence" / "zero_point_run_files.json").write_text(json.dumps(out, indent=1) + "\n")
    print(out["n_files"], out["total_bytes"], out["run_total_bytes"])
