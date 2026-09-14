"""deploy_space.sh must stage every file that vite.config.ts needs to build."""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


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
