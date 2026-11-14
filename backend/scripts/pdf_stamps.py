"""Blank the build timestamps of a presentation-only PDF. The bytes are overwritten with spaces of the same length, so
the file's offsets stay valid. Never used on reports or evidence, whose dates help show what was built when."""
import re
from pathlib import Path

STAMP = re.compile(rb"/(?:CreationDate|ModDate)\s*\(D:[^)]*\)")


def blank(path: Path) -> None:
    path.write_bytes(STAMP.sub(lambda m: b" " * len(m.group()), path.read_bytes()))
