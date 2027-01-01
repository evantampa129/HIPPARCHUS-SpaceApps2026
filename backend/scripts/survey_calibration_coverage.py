"""Coverage-only feasibility study for an independent D1 calibration test.

    cd backend
    python scripts/survey_calibration_coverage.py            # network: Sesame + IRSA SIA metadata

No photometry, no cutout download, no fit. We only ask the archive which
exposures contain each candidate star, then whether those lists can be split
into a fit set and a holdout set that really are independent.

Selection rule (fixed here, before any coverage was read):

1. Candidates are CALSPEC / HST spectrophotometric standards and other
   well-known stable standards named in CANDIDATES below. We drop any candidate
   whose name or position (within 1 arcmin) already appears in
   submission/benchmark/manifest.json or calibration_followup_manifest.json.
2. A candidate is "usable" if the archive answered live for both releases and
   returned at least MIN_D1_EXPOSURES SPHEREx-D1 science exposures (DR1 and QR3
   together). This is coverage only; it does not say the star reaches SNR >= 10,
   which the pair rule still needs.
3. Two usable stars CONFLICT if they share at least one D1 exposure id, or are
   closer than MIN_SEP_DEG on the sky. Conflict is closed transitively into
   groups, so two stars from different groups share no D1 exposure id and are at
   least MIN_SEP_DEG apart. That is all this survey checks. It does not check
   exposures taken close in time or in one orbit, the same detector region, the
   same release, or the same kind of star, which can share systematics.
4. A split puts whole groups on one side. It exists if some assignment gives at
   least MIN_HOLDOUT holdout stars and at least MIN_FIT fit stars. Among those
   we take the one with the largest min(fit, holdout); ties go to the smaller
   holdout, and the groups are chosen by an exact subset-sum, in a fixed order.
   The first version enumerated every subset ("first best in group order"); 39
   usable stars made that infeasible, so the subset-sum replaced it for every
   group count. The objective and the constraints are unchanged.
5. If none exists we say so and list the shared exposures that block it.
   If IRSA answers live for no candidate at all, the outcome is BLOCKED.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import sys
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from hipparchus import archive, resolve_cache
from hipparchus.sesame import SesameClient

BENCH = ROOT / "submission" / "benchmark"
OUT = BENCH / "calibration_coverage_v3.json"
CACHE = archive.DATA_DIR / "cache" / "calibration_coverage"
USED_MANIFESTS = ("manifest.json", "calibration_followup_manifest.json")
DETECTOR = "SPHEREx-D1"
EPOCH = 2026.0
MIN_D1_EXPOSURES = 10
MIN_SEP_DEG = 1.0
MIN_HOLDOUT = 5
MIN_FIT = 5
USED_RADIUS_DEG = 1 / 60
DUPLICATE_ARCSEC = 5.0  # two names that resolve this close, or to one SIMBAD name, are one star
SESAME_MIRRORS = ["https://cds.unistra.fr/cgi-bin/nph-sesame/-oxp/SNV",
                  "https://vizier.cfa.harvard.edu/cgi-bin/nph-sesame/-oxp/SNV"]

# CALSPEC (STScI) stars plus a few classical stable standards. We wrote the names
# from memory of the CALSPEC list; SIMBAD decides the coordinates, and a name it
# does not resolve is recorded as such, never guessed.
# The five held-out calibration stars are deliberately not listed (public gate); their survey rows live in the frozen coverage manifest.
CANDIDATES = [
    "GD 248", "Feige 34", "HZ 4", "HZ 21",
    "HZ 43", "HZ 44", "LDS 749B", "WD 1057+719", "WD 0947+857", "WD 1657+343",
    "HD 93521", "HD 14943", "HD 60753", "HD 128998", "HD 142331", "HD 158485", "HD 163466",
    "HD 167060", "HD 165459", "HD 101452", "HD 205905", "HD 106252", "HD 37962", "HD 38949",
    "BD+75 325", "BD+54 1216", "BD+26 2606", "BD+21 607", "BD+33 2642", "BD+60 1753",
    "LAWD 87", "LTT 9491", "LTT 3218", "LTT 1020",
]
# GJ 7541A was on the first list too; its query hung for over ten minutes on our
# first run (no answer from the service), so we dropped it and re-ran the rest.


# ------------------------------------------------------------ pure logic (tested offline)

def sep_deg(a, b):
    """Great-circle separation in degrees between two (ra, dec) pairs (haversine)."""
    r1, d1, r2, d2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((d2 - d1) / 2) ** 2 + math.cos(d1) * math.cos(d2) * math.sin((r2 - r1) / 2) ** 2
    return math.degrees(2 * math.asin(min(1.0, math.sqrt(h))))


def conflicts(stars, min_sep=MIN_SEP_DEG):
    """Pairs of star ids that share a D1 exposure or lie closer than min_sep degrees.

    stars: {id: {"ra", "dec", "exposures": iterable of obs_id}}
    """
    out = {}
    for a, b in itertools.combinations(sorted(stars), 2):
        sa, sb = stars[a], stars[b]
        shared = sorted(set(sa["exposures"]) & set(sb["exposures"]))
        sep = sep_deg((sa["ra"], sa["dec"]), (sb["ra"], sb["dec"]))
        if shared or sep < min_sep:
            out[(a, b)] = {"shared_exposures": shared, "sep_deg": round(sep, 3)}
    return out


def groups(stars, conf):
    """Connected components of the conflict graph (union-find), ordered by first member id."""
    parent = {s: s for s in stars}

    # Union-find lookup: the representative of the group that x belongs to.
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in conf:
        parent[find(a)] = find(b)
    comp = {}
    for s in sorted(stars):
        comp.setdefault(find(s), []).append(s)
    return sorted(comp.values(), key=lambda g: g[0])


def propose_split(stars, min_fit=MIN_FIT, min_holdout=MIN_HOLDOUT, min_sep=MIN_SEP_DEG):
    """Best fit/holdout assignment of whole conflict groups, or None (see rule 4 in the module text)."""
    return _split_by_subset_sum(groups(stars, conflicts(stars, min_sep)), min_fit, min_holdout)


def _split_by_subset_sum(gs, min_fit, min_holdout):
    """Same objective as the subset loop, exact. Ties between equal balances go to the smaller holdout.

    State: reach[i] is the set of star counts that some subset of the first i groups adds up to.
    Transition: reach[i+1] = reach[i] | {h + size_i}. Objective: max min(h, N - h) with h >= min_holdout and
    N - h >= min_fit. Time O(G * N), space O(G * N) for G groups and N stars (39 stars: 0.14 ms). A bitset
    (reach << size) is 10 to 470 times faster for 200 to 3000 groups, which this survey never reaches.
    """
    total = sum(len(g) for g in gs)
    # reach[i] holds every star count that some subset of the first i groups adds up to
    reach = [{0}]
    for g in gs:
        reach.append(reach[-1] | {h + len(g) for h in reach[-1]})
    feasible = [h for h in reach[-1] if h >= min_holdout and total - h >= min_fit]
    if not feasible:
        return None
    target = max(feasible, key=lambda h: (min(h, total - h), -h))
    chosen, h = [], target
    for i in range(len(gs) - 1, -1, -1):
        if h in reach[i]:
            continue  # the first i groups already reach h
        chosen.append(i)
        h -= len(gs[i])
    hold = [s for i in chosen for s in gs[i]]
    fit = [s for i, g in enumerate(gs) if i not in chosen for s in g]
    return {"fit": sorted(fit), "holdout": sorted(hold)}


def cross_check(stars, fit, holdout, min_sep=MIN_SEP_DEG):
    """Re-check a proposed split directly, without using the groups."""
    shared = sorted({e for f in fit for h in holdout
                     for e in set(stars[f]["exposures"]) & set(stars[h]["exposures"])})
    seps = [sep_deg((stars[f]["ra"], stars[f]["dec"]), (stars[h]["ra"], stars[h]["dec"]))
            for f in fit for h in holdout]
    return {"shared_exposures": shared, "min_fit_holdout_sep_deg": round(min(seps), 3) if seps else None,
            "independent": not shared and bool(seps) and min(seps) >= min_sep}


def visits(mjds, gap=0.5):
    """Visits as in audit_cadence.py: a gap of more than 0.5 d starts a new visit."""
    t = sorted(mjds)
    return (1 + sum(b - a > gap for a, b in zip(t, t[1:]))) if t else 0


# ------------------------------------------------------------ network parts

# Current UTC time as text, for the run record.
def now():
    return datetime.now(UTC).isoformat(timespec="seconds")


def resolve(name):
    """SIMBAD position via CDS Sesame, moved to EPOCH with the SIMBAD proper motion."""
    errors = []
    for base in SESAME_MIRRORS:
        try:
            r = httpx.get(base + "?" + quote(name), timeout=40, follow_redirects=True)
            r.raise_for_status()
            break
        except httpx.HTTPError as e:
            errors.append(f"{base}: {e}")
    else:
        return {"status": "sesame_unreachable", "errors": errors}
    res = ET.fromstring(r.content).find(".//Resolver")
    if res is None or res.find("jradeg") is None:
        return {"status": "not_resolved"}
    ra, dec = float(res.findtext("jradeg")), float(res.findtext("jdedeg"))
    pmra = float(res.findtext("pm/pmRA") or 0.0)  # mas/yr, already times cos(dec)
    pmde = float(res.findtext("pm/pmDE") or 0.0)
    dt = EPOCH - 2000.0
    return {"status": "ok", "simbad_name": res.findtext("oname"), "j2000": [ra, dec], "pm_mas_yr": [pmra, pmde],
            "ra": round(ra + pmra * dt / 3.6e6 / math.cos(math.radians(dec)), 6),
            "dec": round(dec + pmde * dt / 3.6e6, 6), "resolver_url": str(r.request.url)}


_SESAME = SesameClient(endpoints=SESAME_MIRRORS)


def resolve_cached(name):
    """resolve() through the resilient client and the persistent cache: only good answers are kept."""
    # The epoch is part of the cache service name: a different EPOCH moves the positions and must not reuse them.
    return resolve_cache.cached_resolve(name, _SESAME.resolve, CACHE / "sesame", service=f"sesame@{EPOCH}")


def used_objects():
    """Names and positions of everything the repo already used."""
    names, pos = set(), []
    for fn in USED_MANIFESTS:
        for o in json.loads((BENCH / fn).read_text())["objects"]:
            names |= {o["id"].lower(), o["name"].lower()}
            if o.get("ra") is not None:
                pos.append((o["ra"], o["dec"], o["id"]))
    return names, pos


def development_exposures():
    """Exposure ids the project has already measured (benchmark and calibration follow-up epochs).

    Those exposures informed the earlier findings on the error model, so a calibration test that claims
    unseen data must not use them. Returns (set of ids, provenance); with no local result files the set
    is empty and the provenance says so.
    """
    ids = set()
    for pattern in ("calibration_followup/*.json", "benchmark/results/*.json"):
        for f in sorted((ROOT / "data" / "cache").glob(pattern)):
            try:
                ids |= {e["obs_id"] for e in json.loads(f.read_text()).get("epochs", [])}
            except (OSError, ValueError, KeyError, TypeError):
                continue
    digest = hashlib.sha256("\n".join(sorted(ids)).encode()).hexdigest()
    return ids, {"n_exposures": len(ids), "sha256_of_sorted_ids": digest, "available": bool(ids)}


# Count the archive observations that cover a position, per detector.
def coverage(ra, dec):
    m = archive.query(ra, dec, timeout=60, retries=2, manifest_dir=CACHE)
    per_det = {}
    for o in m["observations"]:
        per_det.setdefault(o["detector"], []).append(o)
    det = {}
    for d, obs in sorted(per_det.items()):
        det[d] = {"exposures": len({o["obs_id"] for o in obs}), "visits": visits(o["mjd_mid"] for o in obs),
                  "dr1": len({o["obs_id"] for o in obs if o["release"] == "spherex_dr1"}),
                  "qr3": len({o["obs_id"] for o in obs if o["release"] == "spherex_qr3"})}
    d1 = sorted({o["obs_id"] for o in per_det.get(DETECTOR, [])})
    return {"archive_status": m["archive_status"], "errors": m.get("errors", []),
            "per_detector": det, "d1_exposure_ids": d1}


# Survey the coverage of the candidate fields and write the result.
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(OUT))
    out_path = Path(ap.parse_args().out)
    used_names, used_pos = used_objects()
    dev_ids, dev_info = development_exposures()
    rows, stars = {}, {}
    for name in CANDIDATES:
        key = name.lower().replace(" ", "_").replace("+", "p")
        row = {"name": name}
        rows[key] = row
        if name.lower() in used_names:
            row["status"] = "excluded_already_used"
            continue
        row.update(resolve_cached(name))
        if row["status"] != "ok":
            continue
        clash = [u[2] for u in used_pos if sep_deg((row["ra"], row["dec"]), u[:2]) < USED_RADIUS_DEG]
        if clash:
            row["status"] = "excluded_already_used"
            row["matches_used"] = clash
            continue
        row["coverage"] = cov = coverage(row["ra"], row["dec"])
        # Exposures already used in the project's own development are removed from the candidate (see development_exposures).
        kept = [e for e in cov["d1_exposure_ids"] if e not in dev_ids]
        cov["development_exposures_removed"] = len(cov["d1_exposure_ids"]) - len(kept)
        cov["d1_exposure_ids"] = kept
        # A cached, partial or failed answer is not a complete live one, so we keep it out of the split.
        if cov["archive_status"] != "live":
            row["status"] = "archive_" + cov["archive_status"]
        elif len(cov["d1_exposure_ids"]) < MIN_D1_EXPOSURES:
            row["status"] = "too_few_d1_exposures"
        else:
            row["status"] = "usable"
            stars[key] = {"ra": row["ra"], "dec": row["dec"], "exposures": cov["d1_exposure_ids"]}
        print(f"{name:14s} {row['status']:22s} D1 exposures {len(cov['d1_exposure_ids']):4d}", flush=True)

    # Two names for one star would put it on both sides or count it twice. We merge only on evidence of identity:
    # the same SIMBAD name (both positions are already moved to the same epoch with the SIMBAD proper motion).
    # Two candidates within DUPLICATE_ARCSEC with different SIMBAD names are not merged: the identity is ambiguous
    # (a binary, or a neighbour), so both are set aside as unknown and the reason is recorded.
    first_of = {}
    for key, row in rows.items():
        if row.get("status") != "usable":
            continue
        for other_key, other in list(first_of.items()):
            name_a, name_b = (row.get("simbad_name") or "").casefold(), (other.get("simbad_name") or "").casefold()
            sep_arcsec = sep_deg((row["ra"], row["dec"]), (other["ra"], other["dec"])) * 3600
            if name_a and name_a == name_b:
                row["status"], row["duplicate_of"] = "duplicate_of_another_candidate", other_key
                row["duplicate_evidence"] = {"same_simbad_name": row.get("simbad_name"), "separation_arcsec": round(sep_arcsec, 3)}
                stars.pop(key, None)
                break
            if sep_arcsec < DUPLICATE_ARCSEC:
                for k2, r2 in ((key, row), (other_key, other)):
                    r2["status"], r2["ambiguous_with"] = "identity_ambiguous", [x for x in (key, other_key) if x != k2][0]
                    r2["ambiguity_evidence"] = {"simbad_names": [row.get("simbad_name"), other.get("simbad_name")], "separation_arcsec": round(sep_arcsec, 3)}
                    stars.pop(k2, None)
                first_of.pop(other_key, None)
                break
        else:
            first_of[key] = row

    live = [r for r in rows.values() if r.get("coverage", {}).get("archive_status") == "live"]
    result = {
        "schema_version": 1,
        "label": "archive coverage only; no photometry",
        "query_date": now(),
        "rule": "see the docstring of backend/scripts/survey_calibration_coverage.py",
        "thresholds": {"min_d1_exposures": MIN_D1_EXPOSURES, "min_sep_deg": MIN_SEP_DEG,
                       "min_holdout_stars": MIN_HOLDOUT, "min_fit_stars": MIN_FIT},
        "irsa_responded": bool(live),
        "development_exposures_removed_from_candidates": dev_info,
        "n_distinct_usable_stars": len(stars),
        "amendments_after_review": ["duplicate names collapsed (same SIMBAD name or within %.0f arcsec)" % DUPLICATE_ARCSEC,
                                    "exposures already used in the project's own development removed from every candidate",
                                    "outcome renamed: the split is exposure-disjoint, not 'independent' in every respect"],
        "candidates": rows,
    }
    if not live:
        result["outcome"] = "BLOCKED_BY_EXTERNAL_SERVICE"
        result["note"] = "IRSA SIA gave no live answer for any candidate; no split was attempted."
    else:
        conf = conflicts(stars)
        split = propose_split(stars)
        result["conflict_groups"] = groups(stars, conf)
        result["conflicts"] = [{"a": a, "b": b} | v for (a, b), v in conf.items()]
        if split:
            result["outcome"] = "exposure_disjoint_split_exists"
            result["proposed_split"] = split | cross_check(stars, split["fit"], split["holdout"])
            result["shared_exposures"] = result["proposed_split"]["shared_exposures"]
        else:
            n_groups = len(result["conflict_groups"])
            result["outcome"] = "no_exposure_disjoint_split"
            result["proposed_split"] = None
            result["why_none"] = (f"{len(stars)} usable stars fall into {n_groups} independent group(s); "
                                  f"no assignment of whole groups gives >= {MIN_HOLDOUT} holdout and "
                                  f">= {MIN_FIT} fit stars.")
            result["shared_exposures"] = sorted({e for v in conf.values() for e in v["shared_exposures"]})
    # A candidate lost to a service problem (not to the rule) means the survey is not complete.
    failed = sorted(k for k, r in rows.items() if r.get("status") in ("sesame_unreachable", "invalid_response")
                    or str(r.get("status", "")).startswith("archive_"))
    result["service_failures"] = failed
    result["independence_scope"] = {
        "checked": ["no shared SPHEREx-D1 exposure id", f"separation of at least {MIN_SEP_DEG} deg"],
        "not_checked": ["exposures close in time or in one orbit", "the same detector region and wavelength solution",
                        "the same data release", "the same kind of star (for example white dwarfs)",
                        "completeness of each coverage list beyond one live archive answer"]}
    if failed:
        result["provisional_outcome"] = result["outcome"]
        result["outcome"] = "INCOMPLETE_SURVEY"
        result["incomplete_note"] = f"{len(failed)} candidates were lost to service failures, not to the rule; rerun to resume."
    out_path.write_text(json.dumps(result, indent=1) + "\n")
    print(result["outcome"], "->", out_path)


if __name__ == "__main__":
    main()
