"""The live Space README keeps valid frontmatter and carries the AETHENOVA logo with its AI-generated label."""
import re
from pathlib import Path

# Text of the live Space README.
TEXT = (Path(__file__).resolve().parents[2] / "deploy" / "space_README_live.txt").read_text()


def test_frontmatter_is_valid_for_a_docker_space():
    m = re.match(r"---\n(.*?)\n---\n", TEXT, re.S)
    assert m
    kv = dict(line.split(": ", 1) for line in m.group(1).splitlines())
    assert kv["sdk"] == "docker" and kv["app_port"] == "7860"
    for k in ("title", "emoji", "colorFrom", "colorTo", "pinned", "license", "short_description"):
        assert k in kv, k


def test_logo_is_labelled_ai_generated_and_the_limit_matches_the_config():
    assert "docs/img/aethenova-logo_ai.png" in TEXT and "banner" not in TEXT.lower()
    assert "AI-generated" in TEXT
    assert "at most 30 epochs" in TEXT and "HIPPARCHUS_MAX_EPOCHS=30" in (Path(__file__).resolve().parents[2] / "deploy" / "Dockerfile.live").read_text()
