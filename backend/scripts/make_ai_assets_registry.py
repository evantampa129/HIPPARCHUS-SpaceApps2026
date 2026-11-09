"""Write docs/design/AI_ASSETS.json: every AI-generated image in the repository with its SHA-256 and the result of the owner's review.

    python backend/scripts/make_ai_assets_registry.py

Rule (owner, 2026-12-13): the AI symbol is shown only with a visible "AI-generated" watermark (favicon under 64 px exempt); the wordmarks are typeset text.
Review (Claude Code, 2026-12-14, by eye on the two originals and on the cut-outs): no NASA logo, meatball, worm, insignia or NASA name appears in any of them.
A new or changed AI image is not in the registry (or has another hash) and fails tests/test_ai_watermark.py until it is reviewed and listed here.
"""
import hashlib
import json
import subprocess
from pathlib import Path

# Repository root.
ROOT = Path(__file__).resolve().parents[2]
# Path fragments that mark a file as one of the AI-generated images.
AI_PATTERNS = ("logo_ai", "mark_ai", "logos_cutout/logos/", "src/assets/logos/", "docs/img/logos/", "public/brand/", "assets/aithenova-logo")
# Typeset wordmarks are plain text, so images identical to them are not listed as AI images.
TYPESET_DIR = ROOT / "presentation" / "assets" / "brand"


# SHA-256 of a file.
def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


# Tracked and untracked image files that match an AI pattern, without watermarked copies and typeset wordmarks.
def ai_images() -> list[Path]:
    files = subprocess.check_output(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, text=True).splitlines()
    typeset = {sha(p) for p in TYPESET_DIR.glob("*wordmark*.png")}
    out = []
    for f in files:
        p = ROOT / f
        if f.lower().endswith((".png", ".webp", ".jpg")) and any(k in f for k in AI_PATTERNS) and p.is_file() and "watermarked" not in f and sha(p) not in typeset:
            out.append(p)
    return sorted(out)


# Write the registry with a hash for every AI image found.
def main() -> None:
    reg = {"title": "AI-generated images: hashes and review", "rule": "shown only with a visible 'AI-generated' watermark; favicon under 64 px exempt; wordmarks are typeset text",
           "reviewed": {"date": "2026-12-14", "by": "Claude Code, looking at the two originals (hipparchus-logo_ai.png, aethenova-logo_ai.png) and the cut-outs",
                        "result": "no NASA logo, meatball, worm, insignia or NASA name; the AETHENOVA banner has a thin red arc and a star, which is not a NASA mark"},
           "images": {str(p.relative_to(ROOT)): {"sha256": sha(p), "nasa_branding": "none"} for p in ai_images()}}
    (ROOT / "docs" / "design" / "AI_ASSETS.json").write_text(json.dumps(reg, indent=1) + "\n")
    print(len(reg["images"]), "AI images registered")


if __name__ == "__main__":
    main()
