"""Links to files of the public repository.

The full text, the experiments, the replication guide, the sky film and the submission page are one page, docs/details.html,
read rendered on GitHub Pages; so are REPRODUCE, API and LIMITATIONS, which are inside the full text. The licences and resources
are in NOTICE. Every other document (.md) is read at the commit of the branch archive/full-docs, which keeps them all.
Everything that is not a document follows main. The web app has the same rule in frontend/src/repoLinks.ts.
"""

REPO = "https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026"
ARCHIVE_COMMIT = "e4c9089c51f192d98b9a628144b3a8affa0c17ad"
PAGE = "https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/details.html"
MOVED = {
    "SUBMISSION.md": "details.html#doc-submission",
    "docs/DETAILS.md": "details.html#doc-details",
    "docs/EXPERIMENTS.md": "details.html#doc-experiments",
    "docs/REPLICATE.md": "details.html#doc-replicate",
    "docs/SKY_FILM.md": "details.html#doc-sky-film",
    "REPRODUCE.md": "details.html#reproduce-the-results",
    "docs/API.md": "details.html#api-example-calls",
    "docs/LIMITATIONS.md": "details.html#known-limits",
    "docs/LICENCES.md": "NOTICE",
    "docs/RESOURCES_AND_ATTRIBUTIONS.md": "NOTICE",
}
ON_MAIN = ("README.md",)


def blob(path: str) -> str:
    """The address of one repository file, given its path from the root (an anchor may follow)."""
    name, _, anchor = path.partition("#")
    name = name.split("?")[0]
    if name == "docs/details.html":
        return f"{PAGE}#{anchor}" if anchor else PAGE
    if name in MOVED:
        to, _, own = MOVED[name].partition("#")
        return f"{PAGE}#{anchor or own}" if to == "details.html" else f"{REPO}/blob/main/{to}"
    ref = ARCHIVE_COMMIT if name.endswith(".md") and name not in ON_MAIN else "main"
    return f"{REPO}/blob/{ref}/{path}"
