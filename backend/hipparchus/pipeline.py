"""From a sky position to a list of valid, refused and null-test epoch pairs.
Stage: Observe, Verify.
Inputs: sky position (RA, Dec), detector, optional limit and cutout size.
Outputs: epoch tables, valid/refused/null-test pair lists.
"""

from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations

from hipparchus import archive, cutouts, epoch_select, quality
from hipparchus.compare import SAME_VISIT_DAYS, compare, compatibility


def load_epochs(ra: float, dec: float, detector: str, limit: int | None = None,
                size: float = cutouts.DEFAULT_SIZE_DEG, wavelength_source: str | None = None, *,
                query_archive=None, fetch_cutout=None, progress=None, all_if_cached: bool = False) -> dict:
    """Download and check every exposure of one detector that covers (ra, dec).

    wavelength_source: one of quality.WAVELENGTH_SOURCES; None = quality's default.
    """
    if progress:
        progress.stage("archive")
    manifest = (query_archive or archive.query)(ra, dec)
    real_fetch = fetch_cutout is None
    fetch_cutout = fetch_cutout or cutouts.fetch
    obs = [o for o in manifest["observations"] if o["detector"] == detector]
    n_available = len(obs)
    chosen = obs
    if limit and len(obs) > limit:
        # Cutouts that are already stored cost no download, so a result built from stored cutouts uses every epoch (presets with baked cutouts).
        # Otherwise the first and last epochs are kept and the rest spread over the visits and releases (hipparchus.epoch_select).
        if not (all_if_cached and all(cutouts.is_cached(o["access_url"], ra, dec, size) for o in obs)):
            chosen = epoch_select.select(obs, limit)
    obs = chosen
    # We stored cutouts only at the default size. An offline server with no verified cutout of another size answers "unavailable" before any file
    # is looked up one by one, so a field of view is never answered with an empty result or with the default size's data.
    if (size != cutouts.DEFAULT_SIZE_DEG and real_fetch and cutouts.OFFLINE and obs
            and not any(cutouts.is_cached(o["access_url"], ra, dec, size) for o in obs)):
        raise cutouts.FovUnavailable(size)

    if progress:
        progress.stage("download", n=len(obs), downloaded=0, checked=0)

    def one(o):
        got = False
        try:
            c = fetch_cutout(o["access_url"], ra, dec, size)
            got = True
            if progress:
                progress.bump("downloaded")
            ep = quality.load(c["path"], o["obs_id"], ra, dec, wavelength_source)
            note_outside_band(ep, o)
            if progress:
                progress.bump("checked")
            return ep, {"obs": o, "cutout": {k: c[k] for k in ("url", "sha256", "cached")}}
        except Exception as e:  # one broken file must not stop the whole target
            if progress:
                if not got:
                    progress.bump("downloaded")
                progress.bump("checked")
            return None, {"obs": o, "error": str(e)}

    # Downloads are I/O-bound, so we use a few threads; they cut the wait roughly in proportion.
    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(one, obs))
    epochs = [ep for ep, _ in results if ep is not None]
    prov = {ep.obs_id: p for ep, p in results if ep is not None}
    failed = [p for ep, p in results if ep is None]
    rng = epoch_select.date_range(obs) if len(obs) < n_available else None
    return {"manifest": manifest, "epochs": epochs, "provenance": prov, "failed": failed, "n_available": n_available, "n_requested": len(obs),
            "cap_dates": {"first_date": rng[0], "last_date": rng[1]} if rng else {}}


def note_outside_band(ep, obs: dict) -> None:
    """Flag, never hide, an epoch whose wavelength at the star lies outside the nominal bandpass of its detector.

    The wavelength is read at the star's pixel from the linear variable filter solution and can fall slightly past the nominal band edge
    (the band limits come from the archive record). The epoch stays usable; the message says what the number is and is not."""
    lo, hi = obs.get("em_min_um"), obs.get("em_max_um")
    if lo is None or hi is None or lo <= ep.wavelength_um <= hi:
        return
    ep.issues.append(quality.Issue(
        "outside_band", "warn",
        f"The wavelength at the star ({ep.wavelength_um:.4f} um) is outside the nominal band of this detector ({lo:.4f}-{hi:.4f} um). "
        "It comes from the filter solution at the edge of the detector; the epoch is kept and its colour should be read with extra care."))


def null_test_status(n_run: int, same_visit: Counter) -> dict:
    """What happened to the same-visit null test, so that zero runs is never shown as a pass.

    The null test compares two exposures of one visit, which should show no change. With linear variable filters the star falls at a different wavelength
    in every exposure of a visit, so such a pair normally fails the half-channel wavelength rule and cannot be compared. We keep that rule and say so."""
    n_pairs = same_visit.get("pairs", 0)
    if n_run:
        return {"possible": True, "ran": n_run, "same_visit_pairs": n_pairs, "reason": None}
    if n_pairs == 0:
        reason = "no two exposures of this target come from the same visit (closer than 0.5 days)"
    else:
        wave = same_visit.get("wavelength_mismatch", 0)
        parts = []
        if wave:
            parts.append(f"{wave} {'falls' if wave == 1 else 'fall'} at wavelengths further apart than half a channel")
        other = n_pairs - wave
        if other:
            parts.append(f"{other} {'has' if other == 1 else 'have'} flagged pixels or another refusal")
        reason = f"of {n_pairs} same-visit pairs, " + " and ".join(parts) + "; exposures of one visit see the star at different wavelengths, so none could be compared"
    return {"possible": False, "ran": 0, "same_visit_pairs": n_pairs, "reason": reason}


def analyze(ra: float, dec: float, detector: str, limit: int | None = None,
            wavelength_source: str | None = None, *, size: float = cutouts.DEFAULT_SIZE_DEG, query_archive=None, fetch_cutout=None, progress=None,
            all_if_cached: bool = False) -> dict:
    wavelength_source = wavelength_source or quality.DEFAULT_WAVELENGTH_SOURCE
    loaded = load_epochs(ra, dec, detector, limit, size=size, wavelength_source=wavelength_source,
                         query_archive=query_archive, fetch_cutout=fetch_cutout, progress=progress, all_if_cached=all_if_cached)
    epochs = sorted(loaded["epochs"], key=lambda e: e.mjd)
    if progress:
        n = len(epochs)
        progress.stage("pairs", pairs_done=0, pairs_total=n * (n - 1) // 2)

    refusals: Counter = Counter()
    nulls, comparisons = [], []
    same_visit = Counter()   # pairs of one visit (closer than SAME_VISIT_DAYS): how many there were and why they could not be compared
    for a, b in combinations(epochs, 2):
        if progress:
            progress.bump("pairs_done")
        v = compatibility(a, b)
        is_same_visit = abs(b.mjd - a.mjd) < SAME_VISIT_DAYS
        if is_same_visit:
            same_visit["pairs"] += 1
        if not v.comparable:
            if is_same_visit:
                same_visit.update(set(v.codes))
            # We count every cause, so the summary can say how many pairs failed
            # on wavelength and how many on flagged pixels (a pair can have both).
            refusals.update(set(v.codes))
            continue
        c = compare(a, b, v)
        if not c["verdict"]["comparable"]:
            # We can only refuse these after aligning the pixels (bad aperture or no sky).
            refusals.update(set(c["verdict"]["codes"]))
            continue
        (nulls if v.kind == "null_test" else comparisons).append(c)

    return {
        "ra": ra, "dec": dec, "detector": detector,
        "archive_status": loaded["manifest"]["archive_status"],
        "archive_errors": loaded["manifest"].get("errors", []),
        # The archive queries behind this result, with the checksum of each raw answer.
        "archive_queries": loaded["manifest"].get("sources", []),
        "wavelength_source": wavelength_source,
        # Only a non-default field is named: the result of a default request keeps exactly the keys it always had.
        **({"fov_arcmin": round(size * 60.0, 1)} if size != cutouts.DEFAULT_SIZE_DEG else {}),
        # Only a capped analysis names its cap (the first `used` of `available` exposures of this detector), so an uncapped result keeps its keys.
        **({"epoch_cap": {"used": loaded["n_requested"], "available": loaded["n_available"], **loaded.get("cap_dates", {})}}
           if loaded.get("n_requested", 0) < loaded.get("n_available", 0) else {}),
        "n_epochs": len(epochs),
        "n_usable": sum(e.usable for e in epochs),
        "epochs": [
            {"obs_id": e.obs_id, "mjd": e.mjd, "date_obs": e.date_obs,
             "wavelength_um": e.wavelength_um, "bandwidth_um": e.bandwidth_um,
             "wavelength_source": e.wavelength_source,
             "usable": e.usable, "issues": [i.__dict__ for i in e.issues],
             "provenance": loaded["provenance"][e.obs_id]}
            for e in epochs
        ],
        "failed_downloads": loaded["failed"],
        "refused_pairs": dict(refusals),
        "null_tests": nulls,
        "null_test_status": null_test_status(len(nulls), same_visit),
        "comparisons": comparisons,
        "_epochs": epochs,  # kept in memory for image rendering; not serialised
    }
