"""deploy_space.sh must stage every file that vite.config.ts needs to build."""
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


# Page files that the frontend build lists as inputs.
def _rollup_inputs():
    cfg = (ROOT / "frontend" / "vite.config.ts").read_text()
    block = re.search(r"rollupOptions:\s*\{\s*input:\s*\{(.*?)\}\s*\}", cfg, re.S).group(1)
    files = re.findall(r'resolve\(__dirname,\s*"([^"]+)"\)', block)
    assert len(files) >= 2, files
    return files


def test_every_rollup_input_exists_in_the_repository():
    for f in _rollup_inputs():
        assert (ROOT / "frontend" / f).is_file(), f


def test_every_rollup_input_is_staged_by_the_script(tmp_path):
    out = tmp_path / "stage"
    out.mkdir()
    for mode in ("stored", "live"):
        target = tmp_path / mode
        target.mkdir()
        r = subprocess.run(["bash", str(ROOT / "deploy" / "deploy_space.sh"), "--stage", str(target)], capture_output=True, text=True,
                           env={"PATH": "/usr/bin:/bin", "HIPPARCHUS_SPACE_MODE": mode}, timeout=300)
        assert r.returncode == 0, r.stderr[-500:]
        missing = [f for f in _rollup_inputs() if not (target / "frontend" / f).is_file()]
        assert not missing, f"{mode}: not staged: {missing}"


# Run the deploy script in staging mode into a temporary folder and return the result.
def _stage(tmp_path, mode="live", extra_env=None):
    target = tmp_path / f"stage_{mode}"
    target.mkdir()
    env = {"PATH": "/usr/bin:/bin", "HIPPARCHUS_SPACE_MODE": mode, **(extra_env or {})}
    r = subprocess.run(["bash", str(ROOT / "deploy" / "deploy_space.sh"), "--stage", str(target)], capture_output=True, text=True, env=env, timeout=300)
    assert r.returncode == 0, r.stderr[-500:]
    return target


def _files_the_api_reads():
    """Every file /api/candidates and /api/evidence read: the module constants plus every artifact the registry names."""
    import json

    from hipparchus import candidates_api, evidence_api

    names = [candidates_api.CANDIDATES_FILE, candidates_api.INVESTIGATION_FILE, candidates_api.SINGLE_PIXEL_FILE,
             candidates_api.SIMULTANEOUS_D4_FILE, candidates_api.MANIFEST_FILE, evidence_api.REGISTRY_FILE]
    files = [f"submission/benchmark/{n}" for n in names]
    registry = json.loads((ROOT / "submission" / "benchmark" / evidence_api.REGISTRY_FILE).read_text())
    for art in registry["artifacts"].values() if isinstance(registry["artifacts"], dict) else registry["artifacts"]:
        path = art.get("path") if isinstance(art, dict) else None
        if path:
            files.append(path)
    return sorted(set(files))


def test_every_file_the_candidates_and_evidence_routes_read_is_staged(tmp_path):
    files = _files_the_api_reads()
    assert len(files) >= 8, files
    for mode in ("stored", "live"):
        target = _stage(tmp_path, mode)
        missing = [f for f in files if not (target / f).is_file()]
        assert not missing, f"{mode}: not staged: {missing}"


def test_files_that_gitignore_holds_back_are_not_staged(tmp_path):
    """The script copies whole folders. A held-back file present in the working tree must not reach the public image. Uses a copy of the repository
    with made-up contents, so no real held-back file is read or written."""
    import shutil

    repo = tmp_path / "repo"
    # Stage in a small fixture. Keep private benchmark inputs and the local science cache out of it.
    repo.mkdir()
    for name in ("backend", "deploy", "frontend", "data", "submission"):
        (repo / name).mkdir()
    for name in ("LICENSE", ".gitignore", "backend/pyproject.toml", "backend/scripts", "backend/hipparchus",
                 "data/manifests", "submission/evidence", "submission/bundles", "frontend/src", "frontend/public",
                 "frontend/index.html", "frontend/combine-host.html", "frontend/package.json", "frontend/package-lock.json",
                 "frontend/tsconfig.json", "frontend/vite.config.ts", "docs/img", "docs/details.html", "report/figures"):
        if (ROOT / name).is_dir():
            shutil.copytree(ROOT / name, repo / name, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copyfile(ROOT / name, repo / name)
    for name in ("deploy_space.sh", "constraints.txt", "cutouts_manifest.json", "Dockerfile", "Dockerfile.live",
                 ".dockerignore", "space_README.txt", "space_README_live.txt"):
        shutil.copyfile(ROOT / "deploy" / name, repo / "deploy" / name)
    benchmark = repo / "submission/benchmark"
    benchmark.mkdir()
    (benchmark / "manifest.json").write_text("{}")
    patterns = [p.lstrip("/") for p in (ROOT / ".gitignore").read_text().splitlines() if re.match(r"/?submission/benchmark/", p)]
    assert any("calibration_coverage" in p for p in patterns)
    planted = [p.replace("*", "planted") for p in patterns]
    for p in planted:
        (repo / p).parent.mkdir(parents=True, exist_ok=True)
        (repo / p).write_text("{}")
    for mode in ("stored", "live"):
        target = tmp_path / mode
        target.mkdir()
        r = subprocess.run(["bash", str(repo / "deploy" / "deploy_space.sh"), "--stage", str(target)], capture_output=True, text=True,
                           env={"PATH": "/usr/bin:/bin", "HIPPARCHUS_SPACE_MODE": mode}, timeout=300)
        assert r.returncode == 0, r.stderr[-500:]
        assert not [p for p in planted if (target / p).exists()], mode
        assert (target / "submission" / "benchmark" / "manifest.json").is_file()


def test_a_preview_says_so_on_the_page_and_never_reaches_the_public_space(tmp_path):
    env = {"PATH": "/usr/bin:/bin", "HIPPARCHUS_PREVIEW": "1", "HIPPARCHUS_DRY_RUN": "1"}
    script = str(ROOT / "deploy" / "deploy_space.sh")
    target = tmp_path / "preview"
    r = subprocess.run(["bash", script, "--stage", str(target)], capture_output=True, text=True, env=env, timeout=300)
    assert r.returncode == 0, r.stderr[-500:]
    assert "Preview, not the submitted version</div></body>" in (target / "frontend" / "index.html").read_text()
    readme = (target / "README.md").read_text()
    assert "**Preview, not the submitted version.**" in readme and "short_description: Preview, not the submitted version." in readme
    assert "Preview, not the submitted" not in (ROOT / "frontend" / "index.html").read_text()
    text = (ROOT / "deploy" / "deploy_space.sh").read_text()
    assert '"$REPO" == evantampa129/hipparchus ]]; then echo "refusing' in text


def test_the_live_image_copies_what_the_routes_read_and_names_the_target_directory():
    docker = (ROOT / "deploy" / "Dockerfile.live").read_text()
    assert "COPY submission/benchmark submission/benchmark" in docker
    assert "COPY data/targets data/targets" in docker
    assert "HIPPARCHUS_TARGET_EVIDENCE_DIR=/app/data/targets" in docker


def test_the_target_directory_is_always_staged_and_cutouts_only_when_the_operator_names_them(tmp_path):
    plain = _stage(tmp_path)
    assert (plain / "data" / "targets").is_dir() and [f.name for f in (plain / "data" / "targets").iterdir()] == [".keep"]
    src = tmp_path / "src"
    (src / "cutouts").mkdir(parents=True)
    (src / "retrieval_ledger.json").write_text("{}")
    (src / "cutouts" / "a.fits").write_bytes(b"x")
    baked = tmp_path / "baked"
    baked.mkdir()
    r = subprocess.run(["bash", str(ROOT / "deploy" / "deploy_space.sh"), "--stage", str(baked / "o")], capture_output=True, text=True,
                       env={"PATH": "/usr/bin:/bin", "HIPPARCHUS_SPACE_MODE": "live", "HIPPARCHUS_BAKE_TARGET_DIR": str(src)}, timeout=300)
    assert r.returncode == 0, r.stderr[-500:]
    assert (baked / "o" / "data" / "targets" / "cutouts" / "a.fits").is_file()
    bad = subprocess.run(["bash", str(ROOT / "deploy" / "deploy_space.sh"), "--stage", str(baked / "p")], capture_output=True, text=True,
                         env={"PATH": "/usr/bin:/bin", "HIPPARCHUS_BAKE_TARGET_DIR": str(tmp_path)}, timeout=300)
    assert bad.returncode != 0


def test_push_target_is_a_parameter_with_the_public_space_as_default():
    script = str(ROOT / "deploy" / "deploy_space.sh")
    env = {**os.environ, "HIPPARCHUS_DRY_RUN": "1"}
    env.pop("HIPPARCHUS_SPACE", None)
    run = lambda *a, e=env: subprocess.run(["bash", script, "--push", *a], capture_output=True, text=True, env=e, timeout=120)
    assert "would push to evantampa129/hipparchus\n" in run().stdout or run().stdout.strip().endswith("evantampa129/hipparchus")
    assert run("evantampa129/hipparchus-staging").stdout.strip().endswith("evantampa129/hipparchus-staging")
    assert run(e={**env, "HIPPARCHUS_SPACE": "someone/else"}).stdout.strip().endswith("someone/else")


def test_the_deploy_parity_check_builds_from_files_only_and_runs_in_ci():
    script = (ROOT / "deploy" / "parity_check.sh").read_text()
    assert "find . -type f" in script and "/api/health" in script and "docker build" in script
    ci = (ROOT / ".github" / "workflows" / "verify.yml").read_text()
    assert "deploy/parity_check.sh stored" in ci and "deploy/parity_check.sh live" in ci
    assert "workflow_dispatch" in ci
    # the stored build runs on every push (no condition); the live build, which downloads about 630 MB, only when a deploy-related file changed
    stored = ci.split("deploy-parity-stored:")[1].split("deploy-parity-live:")[0]
    live = ci.split("deploy-parity-live:")[1]
    assert "if:" not in stored
    assert "steps.need.outputs.run == 'true'" in live
    for path in ("deploy/", "Dockerfile", r"backend/scripts/fetch_cutouts\.py", ):
        assert path in live, path


# Source paths of the COPY lines of a Dockerfile, with line continuations joined.
def _copy_sources(dockerfile: str) -> list[str]:
    text = dockerfile.replace("\\\n", " ")
    out = []
    for line in text.splitlines():
        parts = line.strip().split()
        if not parts or parts[0].upper() != "COPY":
            continue
        args = [a for a in parts[1:] if not a.startswith("--")]
        if any(a.startswith("--from") for a in parts[1:]):
            continue
        out += args[:-1]
    return out


def test_every_copy_source_of_the_dockerfiles_is_a_file_or_a_non_empty_directory_in_the_staged_tree(tmp_path):
    for mode in ("stored", "live"):
        staged = tmp_path / mode
        r = subprocess.run(["bash", str(ROOT / "deploy" / "deploy_space.sh"), "--stage", str(staged)], capture_output=True, text=True,
                           env={"PATH": "/usr/bin:/bin", "HIPPARCHUS_SPACE_MODE": mode}, timeout=300)
        assert r.returncode == 0, r.stderr[-500:]
        sources = _copy_sources((staged / "Dockerfile").read_text())
        assert sources, mode
        for s in sources:
            if any(c in s for c in "*?["):   # RULE CHANGE: a wildcard COPY (COMMI[T]) is allowed: resolve the pattern, it must match a file in the staged tree
                assert [m for m in staged.glob(s) if m.is_file()], f"{mode}: COPY source {s} matches nothing in the staged tree"
                continue
            p = staged / s.rstrip("/")
            if p.is_dir():
                assert any(f.is_file() for f in p.rglob("*")), f"{mode}: COPY source {s} is an empty directory (it would not be uploaded)"
            else:
                assert p.is_file(), f"{mode}: COPY source {s} is not in the staged tree"


def test_the_copy_source_check_finds_the_data_targets_fault(tmp_path):
    d = tmp_path / "data" / "targets"
    d.mkdir(parents=True)
    assert not any(f.is_file() for f in d.rglob("*"))
    assert "data/targets" in _copy_sources("FROM x\nCOPY data/targets data/targets\nCOPY --from=web /a /b\n")


def test_the_staged_tree_holds_frontend_public_so_the_share_image_is_served(tmp_path):
    """Audit H2: og.png lives in frontend/public; the live Space returned 404 for it because the staging list did not copy that folder."""
    assert (ROOT / "frontend" / "public" / "og.png").is_file()
    for mode in ("stored", "live"):
        staged = tmp_path / mode
        r = subprocess.run(["bash", str(ROOT / "deploy" / "deploy_space.sh"), "--stage", str(staged)], capture_output=True, text=True,
                           env={"PATH": "/usr/bin:/bin", "HIPPARCHUS_SPACE_MODE": mode}, timeout=300)
        assert r.returncode == 0, r.stderr[-500:]
        assert (staged / "frontend" / "public" / "og.png").is_file(), mode
        docker = (staged / "Dockerfile").read_text()
        # the build stage copies the whole frontend folder (so public/ too) and Vite copies public/ into dist/; the image serves dist/
        assert "COPY frontend/ ./" in docker and "RUN npm run build" in docker and "COPY --from=web /src/frontend/dist frontend/dist" in docker
        ignore = (staged / ".dockerignore").read_text().split()
        assert not any(line.strip("/*") in ("frontend", "public", "frontend/public") for line in ignore)


def test_the_stored_only_image_bakes_the_preset_cutouts_like_the_live_image():
    """Audit M12: the stored-only image used to ship without cutouts, so the three cards said Changed while the case said 0 photos."""
    for name in ("Dockerfile", "Dockerfile.live"):
        d = (ROOT / "deploy" / name).read_text()
        assert "COPY data/baked data/cache" in d, name
        assert "fetch_cutouts.py /tmp/cutouts_manifest.json data/cache" in d, name
    stored = (ROOT / "deploy" / "Dockerfile").read_text()
    assert "HIPPARCHUS_PUBLIC=1" in stored and "HIPPARCHUS_PUBLIC_LIVE" not in stored      # still stored-only: baking adds data, not outgoing access


def test_a_docker_build_from_the_working_copy_leaves_held_back_files_out():
    """Dockerfile.live copies whole folders under submission/, so the root .dockerignore must name every file .gitignore holds back there."""
    held = {p.lstrip("/") for p in (ROOT / ".gitignore").read_text().splitlines() if re.match(r"/?submission/", p)}
    assert held and held <= set((ROOT / ".dockerignore").read_text().splitlines())
