"""Test helper: publish a verified public snapshot of a throw-away jobs database (tmp directories only)."""

from pathlib import Path

from hipparchus import jobs_snapshot


def publish(live_db: Path | str, dest_dir: Path | str, name: str = "jobs.db") -> Path:
    """Export `live_db` with the documented export function and return the published database path."""
    jobs_snapshot.export_snapshot(live_db, dest_dir, name=name)
    return Path(dest_dir) / name
