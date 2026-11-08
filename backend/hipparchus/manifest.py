"""Reproducibility manifests: what a run consumed, which code ran, and how it ended.

Pipeline stage: EXPLAIN (provenance of any run).
Inputs : input files, settings and the code version of a run.
Outputs: a manifest with sha256 hashes, environment and outcome.

Why this exists (needs seen in this repository): the 660-exposure photometry run and the clean-environment
reproduction scripts leave their provenance in prose and in shell exit codes that were captured
inconsistently. bundle.py already records source hashes inside evidence bundles, but a bundle is built for
publication from published evidence; it cannot describe an arbitrary run. This module is the small, stdlib
only record we attach to any run (a job, a script, an SDK call):

  * the sha256 of every input file, so a later change of the data is detected, not assumed away;
  * the sha256 of the named modules that ran (the code actually on disk, not a version string);
  * python, numpy and astropy versions (read from package metadata, nothing is imported);
  * the parameters, the UTC time, and the exit status as the caller observed it.

Honesty rules:
  * the exit status has no default: the caller passes the integer it observed, or None when it is unknown,
    and None is reported as "unknown", never as success;
  * the home directory, user names, anything that looks like a token and the path forms listed at scrub_text are
    scrubbed from everything we write; environment variables are never recorded at all. Scrubbing is non-destructive for
    numbers: a count such as `n_tokens: 12` is kept, and job results are never passed through it (see scrub_text);
  * `content_id` hashes only the reproducible part (inputs, code, versions, parameters), not the time and
    not the exit status, so two runs of the same thing get the same id.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import platform
import re
import subprocess
import sys
from collections.abc import Iterable
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path
from typing import Any

from hipparchus.cache_io import atomic_write

SCHEMA = "hipparchus.manifest/1"
REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PACKAGES = ("numpy", "astropy")
REDACTED = "[REDACTED]"

# ---------- scrubbing ----------

# Keys whose values we never write, whatever they contain.
_SECRET_KEY = re.compile(r"(token|secret|passw(or)?d|api[_-]?key|authorization|credential|cookie|private[_-]?key)", re.IGNORECASE)
# Values that look like credentials. A bare 40 or 64 hex string is NOT matched: it is indistinguishable from a
# git commit or a sha256, which we need to keep (see the limits in the M5 infrastructure notes).
_SECRET_VALUE = re.compile(
    r"(hf_[A-Za-z0-9]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,}"
    r"|xox[abpr]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30,}"
    r"|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,})")
_BEARER = re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}")
_ASSIGNED = re.compile(r"(?i)\b([A-Za-z0-9_.-]*(?:token|secret|passw(?:or)?d|api[_-]?key|authorization|credential)[A-Za-z0-9_.-]*)\s*([=:])\s*([^\s,;\"']+)")
_URL_USERINFO = re.compile(r"(?<=://)[^/\s:@]+:[^/\s@]+@")
_HOME_GENERIC = re.compile(r"(?:/home|/Users)/[^/\s\"'\\:]+|[A-Za-z]:\\Users\\[^\\\s\"']+")
# Path forms that identify a machine or a user without containing /home/<name>. Each is a documented redaction (scrub_text).
_FILE_URL = re.compile(r"(?i)\bfile:(?://[^/\s\"'<>]*)?/[^\s\"'<>]*")
_WIN_DRIVE = re.compile(r"(?<![\w/.\-])[A-Za-z]:[\\/][^\s\"'<>|*?]*")
_UNC = re.compile(r"(?<![\w\\])\\\\[^\s\\/\"'<>]+(?:\\[^\s\"'<>]*)?")
_PATH_ENTRY = r"(?:~)?/[^\s:\"'<>]*"
_PATH_LIST = re.compile(rf"(?<![\w.:/-]){_PATH_ENTRY}(?::{_PATH_ENTRY})+")
_ROOT_HOME = re.compile(r"(?<![\w.~/-])/root(?![\w.-])")
# Every absolute POSIX path (opt-in, absolute_paths=True): a path list is a path too, so a ':' may precede it, but "//" never does.
_ABS_PATH = re.compile(r"(?<![\w.\-/])/(?!/)(?:[\w.+@-]+/)+[\w.+@-]*")
# A plain number under a clearly counting name (n_tokens, max_tokens, token_count ...) is a count, not a credential; a bare
# `token`, `tokens` or `max_token` stays redacted (tokens=4829175 may be a PIN or a key).
_COUNT_NAME = re.compile(r"(?i)(?:^|[_.-])(?:n|num|number|count|total|max|min|limit|len|length|size)[_.-]?tokens$"
                         r"|^token[_.-]?(?:count|total|limit|len|length|used)$")
_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def scrub_text(text: str, *, absolute_paths: bool = False) -> str:
    """Remove identifying paths and credential-looking strings from one string. What it redacts (and nothing else):
      * the home directory of this process, `/home/<user>`, `/Users/<user>`, `C:\\Users\\<user>` and `/root` -> `~`;
      * `file:` URLs -> `file://<path>`; Windows drive paths (`D:\\data\\x`) and UNC paths (`\\\\host\\share`) -> `<path>`;
      * a list of two or more absolute paths joined by `:` (PATH, second and later entries too) -> `<path-list>`;
      * URL user info, `Bearer`/`Basic` tokens, `name=value` pairs whose name looks like a secret, and well-known
        credential shapes -> `[REDACTED]`;
      * with absolute_paths=True (the HTTP error text) every other absolute POSIX path -> `<path>`.
    It is non-destructive for numbers: a plain number under a counting name (`n_tokens: 12`) is left alone, and it never
    touches a stored job result (those are served as stored; this function is for errors, logs and manifest provenance)."""
    home = str(Path.home())
    if len(home) > 1:  # "/" would eat every path
        if home.count("/") > 1 or "\\" in home:
            text = text.replace(home, "~")
        else:  # a one-component home such as /app must not eat /application
            text = re.sub(r"(?<![\w.~/-])" + re.escape(home) + r"(?![\w.-])", "~", text)
    text = _HOME_GENERIC.sub("~", text)
    text = _ROOT_HOME.sub("~", text)
    text = _FILE_URL.sub("file://<path>", text)
    text = _PATH_LIST.sub("<path-list>", text)
    text = _UNC.sub("<path>", text)
    text = _WIN_DRIVE.sub("<path>", text)
    text = _URL_USERINFO.sub(f"{REDACTED}@", text)
    text = _BEARER.sub(lambda m: f"{m.group(1)} {REDACTED}", text)
    text = _ASSIGNED.sub(_assigned, text)
    text = _SECRET_VALUE.sub(REDACTED, text)
    return _ABS_PATH.sub("<path>", text) if absolute_paths else text


# Keep a number that belongs to a count-like name, otherwise redact the assigned value.
def _assigned(m: re.Match) -> str:
    if _COUNT_NAME.search(m.group(1)) and _NUMBER.fullmatch(m.group(3)):
        return m.group(0)
    return f"{m.group(1)}{m.group(2)}{REDACTED}"


def jsonable(x: Any, *, finite: bool = False) -> Any:
    """Plain JSON types only. Unknown objects are refused: a manifest we cannot reproduce is worse than an error."""
    if x is None or isinstance(x, (bool, int, str)):
        return x
    if isinstance(x, float):
        if finite and not math.isfinite(x):
            raise ValueError("JSON numbers must be finite")
        return x if math.isfinite(x) else ("NaN" if math.isnan(x) else "Infinity" if x > 0 else "-Infinity")
    if isinstance(x, Path):
        return str(x)
    if isinstance(x, dict):
        if not all(isinstance(k, str) for k in x):
            raise TypeError("manifest dictionaries need string keys")
        return {k: jsonable(v, finite=finite) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v, finite=finite) for v in x]
    if isinstance(x, (set, frozenset)):
        return sorted((jsonable(v, finite=finite) for v in x), key=lambda v: json.dumps(v, sort_keys=True))
    if hasattr(x, "item") and hasattr(x, "dtype"):  # numpy scalar, without importing numpy
        return jsonable(x.item(), finite=finite)
    raise TypeError(f"not JSON-serialisable in a manifest: {type(x).__name__}")


# Parse JSON strictly: no NaN or infinity, no duplicate keys, optional depth limit.
def strict_json_loads(raw: str | bytes, *, max_depth: int | None = None) -> Any:
    # Refuse the non-finite constants NaN and Infinity.
    def reject_constant(value: str):
        raise ValueError("JSON numbers must be finite")

    # Build an object from key/value pairs and refuse repeated keys.
    def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("duplicate JSON object key")
        return result

    value = json.loads(raw.decode("utf-8") if isinstance(raw, bytes) else raw,
                       parse_constant=reject_constant, object_pairs_hook=unique_object)
    pending = [(value, 0)]
    while pending:
        item, depth = pending.pop()
        if max_depth is not None and depth > max_depth:
            raise ValueError("JSON nesting limit exceeded")
        if isinstance(item, dict):
            pending.extend((key, depth + 1) for key in item)
            pending.extend((child, depth + 1) for child in item.values())
        elif isinstance(item, list):
            pending.extend((child, depth + 1) for child in item)
        elif isinstance(item, str):
            item.encode("utf-8")  # Refuse unpaired surrogates that cannot be sent back as UTF-8.
        elif isinstance(item, float) and not math.isfinite(item):
            reject_constant("")
    return value


def scrub(x: Any) -> Any:
    """jsonable() plus scrubbing of every string and of the value of every secret-looking key."""
    x = jsonable(x)
    if isinstance(x, str):
        return scrub_text(x)
    if isinstance(x, dict):
        return {scrub_text(k): (REDACTED if _SECRET_KEY.search(k) and not _is_count(k, v) else scrub(v))
                for k, v in x.items()}
    if isinstance(x, list):
        return [scrub(v) for v in x]
    return x


def _scrub_text_v1(text: str) -> str:
    """The scrubbing in force before the wider path rules (kept only to verify manifests written back then)."""
    home = str(Path.home())
    if len(home) > 1:
        text = text.replace(home, "~")
    text = _HOME_GENERIC.sub("~", text)
    text = _URL_USERINFO.sub(f"{REDACTED}@", text)
    text = _BEARER.sub(lambda m: f"{m.group(1)} {REDACTED}", text)
    text = _ASSIGNED.sub(lambda m: f"{m.group(1)}{m.group(2)}{REDACTED}", text)
    return _SECRET_VALUE.sub(REDACTED, text)


def scrub_v1(x: Any) -> Any:
    """scrub() as it was before the wider path rules and the count exemption. A manifest written by that code stores
    parameters scrubbed this way, so verification accepts either form (see parameters_match)."""
    x = jsonable(x)
    if isinstance(x, str):
        return _scrub_text_v1(x)
    if isinstance(x, dict):
        return {_scrub_text_v1(k): (REDACTED if _SECRET_KEY.search(k) else scrub_v1(v)) for k, v in x.items()}
    if isinstance(x, list):
        return [scrub_v1(v) for v in x]
    return x


def parameters_match(stored: Any, params: Any) -> bool:
    """True when `stored` (the parameters inside a manifest) is the scrubbed form of `params` under the current rules or
    under the rules of the manifests written before the change."""
    return stored == scrub(params) or stored == scrub_v1(params)


def mkdir_private(path: Path | str) -> None:
    """Create `path` and any missing parent directory with mode 0700 (the process umask can only tighten it).
    Existing directories keep their mode."""
    path = Path(path)
    missing = []
    for p in (path, *path.parents):
        if p.exists():
            break
        missing.append(p)
    for p in reversed(missing):
        try:
            p.mkdir(mode=0o700)
        except FileExistsError:
            pass


# True for a plain number whose key name says it is a count.
def _is_count(key: str, value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and bool(_COUNT_NAME.search(key))


# Stable JSON text of a value: sorted keys, no spaces, ASCII only.
def canonical(x: Any) -> str:
    return json.dumps(jsonable(x), sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


# SHA-256 hex digest of a text.
def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


# SHA-256 hex digest of a file, read in chunks.
def sha256_file(path: Path | str, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


# Current UTC time as an ISO 8601 string with a Z suffix.
def utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------- inputs ----------

def _relative(path: Path | str, root: Path) -> str:
    """Path under root, as a posix string. Anything outside root is refused rather than recorded absolutely,
    because an absolute path is exactly what leaks the home directory."""
    p = Path(path)
    p = p if p.is_absolute() else root / p
    try:
        return p.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        raise ValueError(f"input {p.name!r} is outside the manifest root; copy or link it under the root") from None


# Manifest entry for one input file: relative path, SHA-256 and size; the file must exist.
def input_entry(path: Path | str, root: Path = REPO_ROOT) -> dict[str, Any]:
    rel = _relative(path, root)
    p = root / rel
    if not p.is_file():
        raise FileNotFoundError(f"input {rel!r} does not exist under the manifest root")
    return {"path": rel, "sha256": sha256_file(p), "size_bytes": p.stat().st_size}


def input_entries(paths: Iterable[Path | str | dict], root: Path = REPO_ROOT) -> list[dict[str, Any]]:
    """Hash every input. A dict that already carries path and sha256 is kept as it is (a recorded entry)."""
    out = [dict(p) if isinstance(p, dict) else input_entry(p, root) for p in paths]
    return sorted(out, key=lambda e: e["path"])


# ---------- code and environment ----------

def module_file(name: str) -> Path:
    """File of an importable module, found without importing it (the code on disk is what we hash)."""
    spec = importlib.util.find_spec(name)
    if spec is None or not spec.origin or not Path(spec.origin).is_file():
        raise ModuleNotFoundError(f"no source file for module {name!r}")
    return Path(spec.origin)


# Manifest entries (path and hash) for the source files of the named modules.
def module_entries(names: Iterable[str], root: Path = REPO_ROOT) -> dict[str, dict[str, str]]:
    out = {}
    for name in sorted(set(names)):
        f = module_file(name)
        try:
            shown = f.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            shown = f.name  # installed elsewhere: the file name and the hash are what matter
        out[name] = {"path": shown, "sha256": sha256_file(f)}
    return out


def git_commit(root: Path = REPO_ROOT) -> str | None:
    """HEAD commit when the root is a git work tree, else None. Fixed argv, no shell, short timeout."""
    try:
        r = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    out = r.stdout.strip()
    return out if r.returncode == 0 and re.fullmatch(r"[0-9a-f]{40}", out) else None


# Python and platform description plus the installed version of each listed package (None when missing).
def environment(packages: Iterable[str] = DEFAULT_PACKAGES) -> dict[str, Any]:
    versions: dict[str, str | None] = {}
    for pkg in packages:
        try:
            versions[pkg] = metadata.version(pkg)
        except metadata.PackageNotFoundError:
            versions[pkg] = None
    return {"python": ".".join(map(str, sys.version_info[:3])), "implementation": platform.python_implementation(),
            "platform": f"{platform.system()}-{platform.machine()}", "packages": versions}


# ---------- the manifest ----------

# Word for a process exit status: ok, failed or unknown.
def outcome_of(exit_status: int | None) -> str:
    return "unknown" if exit_status is None else "ok" if exit_status == 0 else "failed"


def build_manifest(*, inputs: Iterable[Path | str | dict] = (), modules: Iterable[str] = (), parameters: dict[str, Any] | None = None,
                   exit_status: int | None, error: str | None = None, job_type: str | None = None,
                   started_utc: str | None = None, finished_utc: str | None = None, root: Path = REPO_ROOT,
                   packages: Iterable[str] = DEFAULT_PACKAGES, include_git: bool = True) -> dict[str, Any]:
    """`exit_status` is keyword-only with no default on purpose: say what you observed, or say None."""
    if exit_status is not None and (isinstance(exit_status, bool) or not isinstance(exit_status, int)):
        raise TypeError("exit_status must be an int or None")
    entries = input_entries(inputs, root)
    mods = module_entries(modules, root)
    env = environment(packages)
    params = scrub(parameters or {})
    # We hash the scrubbed parameters on purpose: the manifest must identify itself from what it contains.
    reproducible = {"job_type": job_type, "inputs": [{"path": e["path"], "sha256": e["sha256"]} for e in entries],
                    "modules": {k: v["sha256"] for k, v in mods.items()}, "python": env["python"],
                    "packages": env["packages"], "parameters": params}
    now = utc_now()
    return {
        "schema": SCHEMA,
        "job_type": job_type,
        "inputs": entries,
        "code": {"git_commit": git_commit(root) if include_git else None, "modules": mods},
        "environment": env,
        "parameters": params,
        "content_id": sha256_text(canonical(reproducible)),
        "run": {"started_utc": started_utc or now, "finished_utc": finished_utc or now, "exit_status": exit_status,
                "outcome": outcome_of(exit_status), "error": scrub_text(error)[:500] if error else None},
        "scrubbed": True,
    }


def content_id(manifest: dict[str, Any]) -> str:
    """Recompute the id from the manifest's own fields (detects an edited manifest)."""
    reproducible = {"job_type": manifest.get("job_type"),
                    "inputs": [{"path": e["path"], "sha256": e["sha256"]} for e in manifest["inputs"]],
                    "modules": {k: v["sha256"] for k, v in manifest["code"]["modules"].items()},
                    "python": manifest["environment"]["python"], "packages": manifest["environment"]["packages"],
                    "parameters": manifest["parameters"]}
    return sha256_text(canonical(reproducible))


def verify_inputs(entries: Iterable[dict[str, Any]], root: Path = REPO_ROOT) -> list[dict[str, Any]]:
    """match / CHANGED / MISSING / REFUSED for each recorded input entry (path, sha256)."""
    out = []
    base = root.resolve()
    for e in entries:
        rec = {"path": e["path"], "expected_sha256": e["sha256"], "got_sha256": None}
        p = (base / e["path"]).resolve()
        if Path(e["path"]).is_absolute() or not p.is_relative_to(base):
            rec["status"] = "REFUSED"          # a manifest must not make us read outside the root
        elif not p.is_file():
            rec["status"] = "MISSING"
        else:
            rec["got_sha256"] = sha256_file(p)
            rec["status"] = "match" if rec["got_sha256"] == e["sha256"] else "CHANGED"
        out.append(rec)
    return out


def verify(manifest: dict[str, Any], root: Path = REPO_ROOT) -> dict[str, Any]:
    """Check a recorded manifest against the files on disk now.

    ok is True only when every input and every module still hashes to the recorded value and the manifest is
    internally consistent. A different python/numpy/astropy does not make ok False (the files are the same) but is
    reported under environment_differs, because it can still change numbers.
    """
    if manifest.get("schema") != SCHEMA:
        raise ValueError(f"unknown manifest schema {manifest.get('schema')!r}")
    report: dict[str, Any] = {"inputs": verify_inputs(manifest["inputs"], root), "modules": [], "environment_differs": {}}
    for name, m in manifest["code"]["modules"].items():
        rec = {"module": name, "expected_sha256": m["sha256"], "got_sha256": None}
        try:
            rec["got_sha256"] = sha256_file(module_file(name))
            rec["status"] = "match" if rec["got_sha256"] == m["sha256"] else "CHANGED"
        except ModuleNotFoundError:
            rec["status"] = "MISSING"
        report["modules"].append(rec)
    now = environment(tuple(manifest["environment"]["packages"]))
    then = manifest["environment"]
    for key in ("python", "platform"):
        if now[key] != then.get(key):
            report["environment_differs"][key] = {"recorded": then.get(key), "now": now[key]}
    for pkg, v in then["packages"].items():
        if now["packages"].get(pkg) != v:
            report["environment_differs"][pkg] = {"recorded": v, "now": now["packages"].get(pkg)}
    report["self_consistent"] = content_id(manifest) == manifest.get("content_id")
    report["ok"] = (report["self_consistent"] and all(r["status"] == "match" for r in report["inputs"] + report["modules"]))
    return report


def write_manifest(path: Path, manifest: dict[str, Any]) -> None:
    """Atomic: a reader sees a whole old manifest or a whole new one (cache_io.atomic_write)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(path, (json.dumps(manifest, indent=1, sort_keys=True, allow_nan=False) + "\n").encode())


# Read a manifest file and validate it.
def read_manifest(path: Path) -> dict[str, Any]:
    return parse_manifest(Path(path).read_bytes())


def record_digest(manifest: dict[str, Any]) -> str:
    """Cover the entire stored record, including execution metadata excluded from content_id."""
    return sha256_text(canonical({k: v for k, v in manifest.items() if k != "record_sha256"}))


# Parse manifest bytes strictly and check the schema, content ID and record checksum.
def parse_manifest(raw: bytes) -> dict[str, Any]:
    m = strict_json_loads(raw)
    if not isinstance(m, dict):
        raise ValueError("manifest must be an object")
    if m.get("schema") != SCHEMA:
        raise ValueError(f"unknown manifest schema {m.get('schema')!r}")
    if content_id(m) != m.get("content_id"):
        raise ValueError("manifest content ID mismatch")
    if "record_sha256" in m and record_digest(m) != m["record_sha256"]:
        raise ValueError("manifest record checksum mismatch")
    return m
