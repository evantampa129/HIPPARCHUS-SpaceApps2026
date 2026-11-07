"""The LaTeX source of a live analysis: a zip with the .tex and its figures, no TeX needed on the server."""
import io
import json
import shutil
import subprocess
import zipfile

import pytest
from fastapi.testclient import TestClient
from hipparchus import api, bundle, minireport_tex

client = TestClient(api.app)


def _live(monkeypatch):
    """An analysis with the schema of a live result (the published RW Aur evidence without its target block), stored under an id."""
    ev = json.loads((bundle.EVIDENCE / "rw_aur_spherex-d1.json").read_text())
    ev.pop("target")
    ev["ra"], ev["dec"] = 76.956, 30.401
    monkeypatch.setattr(api, "_RESULTS", {"abc123": {"request": None, "full": ev, "public": ev, "expires_at": 1e18}})
    return ev


def test_zip_has_source_figures_evidence_and_readme(monkeypatch):
    ev = _live(monkeypatch)
    r = client.get("/analysis/abc123/report.tex.zip")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    assert 'filename="hipparchus_abc123_latex.zip"' in r.headers["content-disposition"]
    z = zipfile.ZipFile(io.BytesIO(r.content))
    names = set(z.namelist())
    assert {"report.tex", "evidence.json", "README.txt", "figures/epochs.png", "figures/pairs.png"} <= names
    tex = z.read("report.tex").decode()
    assert "\\section{Data}" in tex and "live analysis" in tex.lower() and "not a published result" in tex
    assert f"{len(ev['comparisons'])} valid pairs" in tex or "valid pairs" in tex
    assert z.read("figures/epochs.png")[:4] == b"\x89PNG"


def test_unknown_analysis_is_404():
    assert client.get("/analysis/nope/report.tex.zip").status_code == 404


def test_the_server_never_runs_tex_for_this_route(monkeypatch):
    _live(monkeypatch)
    calls = []
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: calls.append(a))
    assert client.get("/analysis/abc123/report.tex.zip").status_code == 200
    assert not calls


def test_the_docker_images_do_not_install_tex():
    from pathlib import Path
    for f in ("Dockerfile", "Dockerfile.live"):
        text = (Path(__file__).resolve().parents[2] / "deploy" / f).read_text().lower()
        assert not any(w in text for w in ("texlive", "latexmk", "pdflatex", "xelatex")), f


@pytest.mark.skipif(not shutil.which("latexmk"), reason="latexmk is not installed")
def test_the_unzipped_source_compiles(monkeypatch, tmp_path):
    _live(monkeypatch)
    z = zipfile.ZipFile(io.BytesIO(client.get("/analysis/abc123/report.tex.zip").content))
    z.extractall(tmp_path)
    r = subprocess.run(["latexmk", "-pdf", "-interaction=nonstopmode", "-halt-on-error", "report.tex"], cwd=tmp_path, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout[-800:]
    assert (tmp_path / "report.pdf").stat().st_size > 10000
    assert minireport_tex.latexmk_tool()
