"""The reproduction guide (docs/DETAILS.md) and the evidence manifest must agree with the repository.

Every file and every command named in the guide has to exist (commands are run from backend/), and every file in
submission/evidence/ has to be listed in evidence_manifest.json with the checksum it has now.
"""

import hashlib
import importlib.util
import json
import re
from pathlib import Path
from public_docs import section
from removed_docs import needs  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
# The reproduction guide: the section of docs/DETAILS.md that was REPRODUCE.md.
DOC = section("reproduce")
# Every inline code span in the document.
SPANS = re.findall(r"`([^`\n]+)`", DOC)
# Shape of a repository path written in a code span.
REPO_PATH = re.compile(r"^(?:submission|report|docs|presentation|backend|data|frontend)/[\w./<>-]*[\w>]$")


# Repository paths named in the document, without placeholders.
def _repo_paths():
    return sorted({s for s in SPANS if REPO_PATH.match(s) and "<" not in s})


# Code spans that are shell commands.
def _commands():
    return [s for s in SPANS if re.match(r"^(?:python|pytest|cd|scripts/|HIPPARCHUS_)", s)]


# Folder that exists only on a local machine and is not in the repository.
LOCAL_CACHE = "data/cache"
# Words the document must use next to a path in the local cache.
LOCAL_CACHE_NOTE = "local cache, not in the repository"


def _is_local_cache(p: str) -> bool:
    return p == LOCAL_CACHE or p.startswith(LOCAL_CACHE + "/")


@needs("docs/DETAILS.md")
def test_every_path_in_the_doc_exists():
    # Every tracked path is checked strictly. The only exception is the git-ignored local cache, which is absent on a fresh clone or on CI.
    missing = [p for p in _repo_paths() if not _is_local_cache(p) and not (ROOT / p).exists()]
    assert not missing, missing


@needs("docs/DETAILS.md")
def test_paths_under_the_local_cache_are_marked_as_such_and_ignored_by_git():
    ignored = [l.strip() for l in (ROOT / ".gitignore").read_text().splitlines()]
    assert LOCAL_CACHE + "/" in ignored or LOCAL_CACHE in ignored, "data/cache must be in .gitignore"
    paragraphs = re.split(r"\n\s*\n", DOC)
    for p in (p for p in _repo_paths() if _is_local_cache(p)):
        assert any(f"`{p}`" in para and LOCAL_CACHE_NOTE in para for para in paragraphs), f"{p} is not marked '{LOCAL_CACHE_NOTE}'"


@needs("docs/DETAILS.md")
def test_doc_names_files_and_commands():
    assert len(_repo_paths()) >= 20 and len(_commands()) >= 20


@needs("docs/DETAILS.md")
def test_every_command_target_exists():
    bad = []
    for c in _commands():
        for part in c.split("&&"):
            part = re.sub(r"^HIPPARCHUS_\w+=\S+\s+", "", part.strip())
            m = re.match(r"python\s+(\.\./)?([\w./-]+\.py)", part)
            if m:
                base = ROOT if m.group(1) else BACKEND
                if not (base / m.group(2)).exists():
                    bad.append(c)
                continue
            m = re.match(r"python -m ([\w.]+)", part)
            if m:
                import sys
                sys.path.insert(0, str(BACKEND))
                if importlib.util.find_spec(m.group(1)) is None:
                    bad.append(c)
                continue
            m = re.match(r"pytest\s+([\w./-]+\.py)", part)
            if m and not (BACKEND / m.group(1)).exists():
                bad.append(c)
                continue
            m = re.match(r"(scripts/[\w./-]+\.sh)", part)
            if m and not (BACKEND / m.group(1)).exists():
                bad.append(c)
                continue
            m = re.match(r"cd \.\./(\w+) && \./([\w.]+\.sh)", part)
            if m and not (ROOT / m.group(1) / m.group(2)).exists():
                bad.append(c)
    assert not bad, bad


def test_manifest_lists_every_evidence_file_with_its_checksum():
    evid = ROOT / "submission" / "evidence"
    m = json.loads((evid / "evidence_manifest.json").read_text())
    listed = {f["file"]: f for f in m["files"]}
    on_disk = {f"submission/evidence/{p.name}" for p in evid.iterdir() if p.is_file() and p.name != "evidence_manifest.json"}
    assert on_disk == set(listed), sorted(on_disk ^ set(listed))
    for rel, f in listed.items():
        data = (ROOT / rel).read_bytes()
        assert hashlib.sha256(data).hexdigest() == f["sha256"], rel
        assert len(data) == f["bytes"], rel


def test_manifest_keeps_its_original_keys():
    m = json.loads((ROOT / "submission/evidence/evidence_manifest.json").read_text())
    assert {"generated_at", "code_commit", "config", "cases"} <= set(m)


def test_every_script_named_as_writer_exists():
    m = json.loads((ROOT / "submission/evidence/evidence_manifest.json").read_text())
    for f in m["files"]:
        w = f["written_by"]
        assert w is None or (ROOT / w).exists(), f
