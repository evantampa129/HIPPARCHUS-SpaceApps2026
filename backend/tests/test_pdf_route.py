"""The server-side PDF: compiled from the same report.tex as the .tex.zip, with a time limit, a limit of two compiles at once and a plain message when TeX is missing."""
import json
import re
import shutil
import subprocess
import threading
import time
import zipfile
import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from hipparchus import api, archive, cutouts, pdf_compile

needs_tex = pytest.mark.skipif(not (shutil.which("pdflatex") and shutil.which("pdftotext")), reason="pdflatex or pdftotext is not installed on this machine")
RW = {"ra": 76.956, "dec": 30.401, "detector": "SPHEREx-D1"}


# Run an analysis and return its id.
def _aid(client):
    r = client.get("/analyze", params=RW)
    assert r.status_code == 200
    return r.json()["analysis_id"]


@needs_tex
def test_pdf_has_the_verdict_the_ratio_the_dois_and_no_made_date():
    c = TestClient(api.app)
    aid = _aid(c)
    r = c.get(f"/analysis/{aid}/report.pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content[:5] == b"%PDF-"
    text = subprocess.run(["pdftotext", "-", "-"], input=r.content, capture_output=True, check=True).stdout.decode()
    flat = " ".join(text.split())
    assert "Likely changed, not confirmed" in flat
    assert "×2.56" in flat
    assert "10.26131/IRSA678" in flat and "10.26131/IRSA662" in flat
    ev = c.get(f"/analysis/{aid}/evidence.json").json()
    observed = {e["date_obs"][:10] for e in ev["epochs"]}
    for d in re.findall(r"\b20\d\d-\d\d-\d\d\b", flat):
        assert d in observed, f"a date that is not an observation date: {d}"
    assert not re.search(r"\b(generated|compiled|built|saved|downloaded)\b[^.]{0,40}\b20\d\d", flat, re.I)


@needs_tex
def test_pdf_is_made_from_the_same_tex_as_the_zip():
    c = TestClient(api.app)
    aid = _aid(c)
    z = zipfile.ZipFile(io.BytesIO(c.get(f"/analysis/{aid}/report.tex.zip").content))
    tex = z.read("report.tex").decode()
    assert "\\usepackage{mathpazo}" in tex and "Likely changed, not confirmed" in tex


def test_a_slow_compile_is_stopped_with_a_plain_message(monkeypatch):
    monkeypatch.setattr(pdf_compile, "tool", lambda: "/bin/true")

    # Compile step that times out.
    def slow(cmd, cwd):
        raise subprocess.TimeoutExpired(cmd, 20)
    monkeypatch.setattr(pdf_compile, "_run", slow)
    with pytest.raises(pdf_compile.PdfFailed, match="longer than"):
        pdf_compile.compile_pdf("x", {})


def test_a_third_compile_at_once_is_told_to_try_again(monkeypatch):
    monkeypatch.setattr(pdf_compile, "tool", lambda: "/bin/true")
    started, release = threading.Semaphore(0), threading.Event()

    # Compile step that signals it started, waits, then writes a fake PDF.
    def fake(cmd, cwd):
        started.release()
        release.wait(5)
        (cwd / "report.pdf").write_bytes(b"%PDF-1.5 fake")
        return subprocess.CompletedProcess(cmd, 0, "", "")
    monkeypatch.setattr(pdf_compile, "_run", fake)
    results = []
    ts = [threading.Thread(target=lambda: results.append(pdf_compile.compile_pdf("x", {}))) for _ in range(2)]
    for t in ts:
        t.start()
    assert started.acquire(timeout=5) and started.acquire(timeout=5)
    with pytest.raises(pdf_compile.PdfBusy, match="busy"):
        pdf_compile.compile_pdf("x", {})
    release.set()
    for t in ts:
        t.join(5)
    assert len(results) == 2
    # A slot is free again afterwards.
    assert pdf_compile.compile_pdf("x", {}).startswith(b"%PDF")


def test_an_oversized_pdf_is_refused(monkeypatch):
    monkeypatch.setattr(pdf_compile, "tool", lambda: "/bin/true")
    monkeypatch.setattr(pdf_compile, "MAX_PDF_BYTES", 10)
    monkeypatch.setattr(pdf_compile, "_run", lambda cmd, cwd: (cwd / "report.pdf").write_bytes(b"%PDF" + b"0" * 100) and subprocess.CompletedProcess(cmd, 0, "", ""))
    with pytest.raises(pdf_compile.PdfFailed, match="larger"):
        pdf_compile.compile_pdf("x", {})


# The analysis comes from the stored evidence, not from a run: where the cutouts are not stored (CI), a run downloads them from IRSA, and a
# connection that did not answer once held the whole job for thirty minutes.
def test_without_tex_the_route_says_so_and_points_to_the_zip(monkeypatch):
    def no_network(*a, **k):
        raise AssertionError("network used")
    monkeypatch.setattr(archive.httpx, "get", no_network)
    monkeypatch.setattr(cutouts.httpx, "stream", no_network)
    evidence = json.loads((Path(__file__).resolve().parents[2] / "submission" / "evidence" / "rw_aur_spherex-d1.json").read_text())
    monkeypatch.setattr(api, "_RESULTS", {})
    monkeypatch.setattr(api, "analyze", lambda *a, **k: {**evidence, "_epochs": []})
    monkeypatch.setattr(pdf_compile, "tool", lambda: None)
    c = TestClient(api.app)
    aid = _aid(c)
    r = c.get(f"/analysis/{aid}/report.pdf")
    assert r.status_code == 503
    assert "not available on this server" in r.json()["detail"] and ".tex.zip" in r.json()["detail"]


def test_the_temporary_folder_is_removed(monkeypatch, tmp_path):
    monkeypatch.setattr(pdf_compile, "tool", lambda: "/bin/true")
    monkeypatch.setattr(pdf_compile.tempfile, "tempdir", str(tmp_path))
    monkeypatch.setattr(pdf_compile, "_run", lambda cmd, cwd: (cwd / "report.pdf").write_bytes(b"%PDF-1.5") and subprocess.CompletedProcess(cmd, 0, "", ""))
    pdf_compile.compile_pdf("x", {})
    assert list(tmp_path.iterdir()) == []
