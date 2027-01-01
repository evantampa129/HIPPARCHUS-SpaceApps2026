"""Which epochs a capped live analysis uses.

Pipeline stage: OBSERVE (choice of exposures before any download).
Inputs : The exposures of one detector, oldest first, and the cap.
Outputs: At most `cap` of them: the first and the last, the rest spread evenly over the list, and at least one of every release.

Keeping the first `cap` exposures in date order (the earlier behaviour) drops the latest release and the longest baselines, which are the pairs most
sensitive to a real change. The list is sorted by date, so an even spread over its positions follows the density of the visits: every visit period
and every release is represented in proportion to how often it was observed. The choice is deterministic: the same listing and cap give the same
epochs. Nothing is random and nothing depends on the data in the cutouts.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any


# Picks k indices spread evenly over n items, keeping the first and the last.
def _spread_indices(n: int, k: int) -> list[int]:
    if k >= n:
        return list(range(n))
    if k <= 1:
        return [0]
    return sorted({round(i * (n - 1) / (k - 1)) for i in range(k)})


def select(obs: Sequence[dict[str, Any]], cap: int) -> list[dict[str, Any]]:
    """At most `cap` entries of `obs` (oldest first), in the same order. The first, the last and one of every release are always kept."""
    n = len(obs)
    if cap is None or cap >= n:
        return list(obs)
    cap = max(2, cap)
    picked = set(_spread_indices(n, cap))
    # Every release must be present: swap an over-represented interior pick for the middle exposure of a missing release.
    releases: dict[Any, list[int]] = {}
    for i, o in enumerate(obs):
        releases.setdefault(o.get("release"), []).append(i)
    if len(releases) > 1:
        for rel, idx in releases.items():
            if picked & set(idx):
                continue
            counts = {r: len(picked & set(ix)) for r, ix in releases.items()}
            donor = max(counts, key=lambda r: counts[r])
            if counts[donor] <= 1:
                continue
            drop = [i for i in sorted(picked & set(releases[donor])) if i not in (0, n - 1)]
            if not drop:
                continue
            target = idx[len(idx) // 2]
            picked.discard(drop[len(drop) // 2])
            picked.add(target)
    return [obs[i] for i in sorted(picked)]


def date_range(obs: Sequence[dict[str, Any]]) -> tuple[str, str] | None:
    """(first, last) UTC date of the exposures, as YYYY-MM-DD, or None when the listing carries no dates."""
    days = sorted(str(o["utc_mid"])[:10] for o in obs if o.get("utc_mid"))
    return (days[0], days[-1]) if days else None
