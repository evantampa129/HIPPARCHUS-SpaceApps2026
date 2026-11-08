"""Smoke test with the outside services replaced by in-process fakes: no network, no download.

Pipeline stage: EXPLAIN (deployment check).
Run:   python -m hipparchus.smoke_mocked        (the parity check runs it inside the built image)
Checks: (1) a fake IRSA listing of 56 exposures is read by the real archive code, (2) a run capped at 30 epochs reports
        used 30 of available 56, (3) the stored RW Aur preset still says 56 epochs, 18 usable, 8 valid comparisons,
        (4) a fake Sesame answers a name, and an unreachable Sesame is reported as such (no position invented).
Nothing here touches a real service; the fakes live only in this process.
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import httpx

from hipparchus import archive, pipeline
from hipparchus.sesame import SesameClient

N_LISTED, CAP = 56, 30
PRESET = {"epochs": 56, "usable_epochs": 18, "valid_comparisons": 8}

_FIELDS = ("obs_id", "dataproduct_subtype", "energy_bandpassname", "t_min", "t_max", "t_exptime", "em_min", "em_max",
           "access_url", "obs_publisher_did", "obs_release_date")


def fake_votable(n: int) -> bytes:
    """A VOTable with the column names IRSA uses (the real parser maps them by name)."""
    cols = "".join(f'<FIELD name="{f}" ID="col_{i}" datatype="char" arraysize="*"/>' for i, f in enumerate(_FIELDS))
    rows = "".join(
        "<TR>" + "".join(f"<TD>{v}</TD>" for v in (
            f"fake_{i:03d}", "science", "SPHEREx-D1", 60800 + i, 60800.01 + i, 71.0, 7.5e-7, 1.0e-6,
            f"https://example.invalid/fake_{i:03d}", f"ivo://fake/{i:03d}", "2026-01-01")) + "</TR>" for i in range(n))
    return (f'<?xml version="1.0"?><VOTABLE version="1.4" xmlns="http://www.ivoa.net/xml/VOTable/v1.3"><RESOURCE><TABLE>'
            f"{cols}<DATA><TABLEDATA>{rows}</TABLEDATA></DATA></TABLE></RESOURCE></VOTABLE>").encode()


# Fake Sesame answer with a fixed position.
def _sesame_ok(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, content=b"<Sesame><Target><Resolver><jradeg>76.956</jradeg><jdedeg>30.401</jdedeg>"
                                      b"</Resolver></Target></Sesame>")


# Run the checks with the network replaced by fake answers and return a short report.
def run() -> dict:
    report: dict = {}
    real_get = httpx.get

    # Fake HTTP get that accepts only the archive host and returns a made-up table.
    def fake_get(url, params=None, **kw):
        assert "irsa.ipac.caltech.edu" in str(url), f"unexpected host in the smoke test: {url}"
        return httpx.Response(200, content=fake_votable(N_LISTED), request=httpx.Request("GET", str(url), params=params))

    saved = (archive.OFFLINE, archive.LISTING_GATE)
    httpx.get, archive.OFFLINE, archive.LISTING_GATE = fake_get, False, None     # a stored-only server has the archive switched off: lift it for this process only
    try:
        with tempfile.TemporaryDirectory() as tmp:
            listing = archive.query(76.956, 30.401, retries=0, manifest_dir=Path(tmp))
        report["listed"] = len(listing["observations"])
        assert report["listed"] == N_LISTED, report["listed"]
        out = pipeline.analyze(76.956, 30.401, "SPHEREx-D1", CAP, query_archive=lambda ra, dec: listing,
                               fetch_cutout=lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no cutout in the smoke test")))
        report["epoch_cap"] = out.get("epoch_cap")
        assert (report["epoch_cap"]["used"], report["epoch_cap"]["available"]) == (CAP, N_LISTED), report["epoch_cap"]
    finally:
        httpx.get = real_get
        archive.OFFLINE, archive.LISTING_GATE = saved

    root = Path(archive.__file__).resolve().parents[2]
    manifest = json.loads((root / "submission" / "evidence" / "evidence_manifest.json").read_text())
    rw = next(c for c in manifest["cases"] if c["target"].startswith("RW Aur"))
    report["preset"] = {k: rw[k] for k in PRESET}
    assert report["preset"] == PRESET, report["preset"]

    ok = SesameClient(("https://a.test/x",), client=httpx.Client(transport=httpx.MockTransport(_sesame_ok)), sleep=lambda s: None, min_interval=0)
    got = ok.resolve("RW Aur")
    assert got["status"] == "ok", got
    down = SesameClient(("https://a.test/x",), retries=0, client=httpx.Client(transport=httpx.MockTransport(
        lambda r: (_ for _ in ()).throw(httpx.ConnectTimeout("down")))), sleep=lambda s: None, min_interval=0)
    bad = down.resolve("RW Aur")
    assert bad["status"] == "sesame_unreachable" and "ra" not in bad and "positions" not in bad, bad
    report["sesame"] = {"answered": got["status"], "down": bad["status"]}
    return report


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True))
    sys.exit(0)
