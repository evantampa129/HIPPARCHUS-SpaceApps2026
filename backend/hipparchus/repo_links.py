"""Links to files of the public repository.

Documents (.md) were removed from main, so they are read at the last commit
that had them; everything else follows main. The web app has the same rule in
frontend/src/repoLinks.ts.
"""

import re

REPO = "https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026"
DOCS_COMMIT = "474e80f8e4d3446a0c249ddbe333582631133cee"
_DOC = re.compile(r"\.md(?:[#?]|$)")


def blob(path: str) -> str:
    """The address of one repository file, given its path from the root (an anchor may follow)."""
    return f"{REPO}/blob/{DOCS_COMMIT if _DOC.search(path) else 'main'}/{path}"
