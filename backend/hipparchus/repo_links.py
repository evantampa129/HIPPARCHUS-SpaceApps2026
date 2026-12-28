"""Links to files of the public repository.

A few documents are on main. The text of REPRODUCE, API and LIMITATIONS is inside docs/DETAILS.md, and the licences and
resources are in NOTICE. Every other document (.md) is read at the commit of the branch archive/full-docs, which keeps them all.
Everything that is not a document follows main. The web app has the same rule in frontend/src/repoLinks.ts.
"""

REPO = "https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026"
ARCHIVE_COMMIT = "e4c9089c51f192d98b9a628144b3a8affa0c17ad"
MOVED = {
    "REPRODUCE.md": "docs/DETAILS.md#reproduce-the-results",
    "docs/API.md": "docs/DETAILS.md#api-example-calls",
    "docs/LIMITATIONS.md": "docs/DETAILS.md#known-limits",
    "docs/LICENCES.md": "NOTICE",
    "docs/RESOURCES_AND_ATTRIBUTIONS.md": "NOTICE",
}
ON_MAIN = ("README.md", "SUBMISSION.md", "docs/DETAILS.md", "docs/EXPERIMENTS.md", "docs/REPLICATE.md", "docs/SKY_FILM.md",
           "deploy/space_README.md", "deploy/space_README_live.md")


def blob(path: str) -> str:
    """The address of one repository file, given its path from the root (an anchor may follow)."""
    name = path.split("#")[0].split("?")[0]
    if name in MOVED:
        return f"{REPO}/blob/main/{MOVED[name]}"
    ref = ARCHIVE_COMMIT if name.endswith(".md") and name not in ON_MAIN else "main"
    return f"{REPO}/blob/{ref}/{path}"
