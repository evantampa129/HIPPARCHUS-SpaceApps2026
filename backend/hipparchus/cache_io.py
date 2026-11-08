"""Publish cache files only after all their contents have been written.

Pipeline stage: OBSERVE (support for cutout and manifest caching).
Inputs : a destination path and the complete bytes to store.
Outputs: the file, written atomically so an interrupted run never leaves a partial cache entry.
"""

import os
from pathlib import Path
from tempfile import NamedTemporaryFile


# Writes a file so that a reader sees either the old file or the whole new one.
def atomic_write(path: Path, data: bytes) -> None:
    # We write into a temporary file in the same directory, so the final rename stays on one filesystem and is atomic.
    with NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp", delete=False) as file:
        temp = Path(file.name)
        try:
            file.write(data)
            file.close()
            # We replace the target only after the data is complete, so readers never see a partial file.
            os.replace(temp, path)
        finally:
            # We remove the temporary file if anything failed before the replace.
            temp.unlink(missing_ok=True)
