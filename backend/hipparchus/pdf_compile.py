"""Compile a report.tex and its figures to a PDF on the server, with hard limits.

Inputs: the LaTeX source made by minireport_tex (never text typed by a visitor) and its PNG figures. Output: PDF bytes.
pdflatex runs without shell escape in a fresh temporary directory that is deleted afterwards, with a time limit, a limit on how many
compiles run at once, and a limit on the size of the result."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

TIMEOUT_S = 20.0
MAX_CONCURRENT = 2
MAX_PDF_BYTES = 15 * 1024 * 1024
UNAVAILABLE_TEXT = "The PDF is not available on this server. Use the LaTeX source (.tex.zip) and compile it on your own machine."
BUSY_TEXT = "The PDF maker is busy. Try again in a few seconds."

_slots = threading.BoundedSemaphore(MAX_CONCURRENT)


class PdfUnavailable(Exception):
    """TeX is not installed on this server."""


class PdfBusy(Exception):
    """Two compiles are already running."""


class PdfFailed(Exception):
    """The compile timed out, failed or gave an oversized file."""


# Path of the pdflatex program, or None when it is not installed.
def tool() -> str | None:
    return shutil.which("pdflatex")


def _run(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess:
    # A separate function so a test can replace it with a slow fake.
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(cwd), "SOURCE_DATE_EPOCH": "0", "FORCE_SOURCE_DATE": "1", "openout_any": "p", "openin_any": "p"}
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=TIMEOUT_S, env=env)


# Compile LaTeX text and its figures to PDF bytes in a throw-away folder.
def compile_pdf(tex: str, figures: dict[str, bytes]) -> bytes:
    exe = tool()
    if not exe:
        raise PdfUnavailable(UNAVAILABLE_TEXT)
    if not _slots.acquire(blocking=False):
        raise PdfBusy(BUSY_TEXT)
    try:
        with tempfile.TemporaryDirectory(prefix="hipparchus_pdf_") as tmp:
            d = Path(tmp)
            (d / "figures").mkdir()
            for name, data in figures.items():
                (d / "figures" / Path(name).name).write_bytes(data)
            (d / "report.tex").write_text(tex, encoding="utf-8")
            try:
                # Two passes so the cross-references (\ref) resolve.
                for _ in range(2):
                    r = _run([exe, "-no-shell-escape", "-interaction=nonstopmode", "-halt-on-error", "report.tex"], d)
                    if r.returncode != 0:
                        raise PdfFailed("The PDF could not be compiled.")
            except subprocess.TimeoutExpired as e:
                raise PdfFailed(f"The PDF took longer than {TIMEOUT_S:g} seconds and was stopped.") from e
            out = d / "report.pdf"
            if not out.exists():
                raise PdfFailed("The PDF could not be compiled.")
            if out.stat().st_size > MAX_PDF_BYTES:
                raise PdfFailed("The PDF is larger than the limit of this server.")
            return out.read_bytes()
    finally:
        _slots.release()
