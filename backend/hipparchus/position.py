"""Where a typed position really is on the sky in 2026, and whether the cutout will contain the target.

Pipeline stage: OBSERVE/VERIFY (checks the typed position before a cutout is fetched).
Inputs : a position, its catalogue epoch, proper motion; stored catalog_match evidence.
Outputs: a propagated 2026.0 position, a cutout-coverage warning and the official target list.

Three jobs, all offline and read-only (nothing here touches the network):

  1. propagate(): move a position from the epoch of its catalogue to the reference epoch of this tool (2026.0, the epoch the presets use),
     with a linear proper motion (mu_alpha* = mu_alpha cos(delta), as SIMBAD and Gaia publish it, and mu_delta, both in mas/yr);
  2. check_position(): warn when the position leaves a known target outside the cutout, using ONLY the stored catalogue evidence
     (submission/evidence/catalog_match.json). A proper motion that is not stored is reported as unknown, never guessed;
  3. official_targets(): the five targets the challenge asks us to test, and how well THIS tool covers each (words fixed by the brief).
"""

from __future__ import annotations

import json
import math
import re
from functools import lru_cache
from pathlib import Path

from hipparchus import cutouts

REFERENCE_EPOCH = 2026.0                       # the epoch of the presets and of api_explore.SPHEREX_EPOCH_YR
SIMBAD_EPOCH = 2000.0                          # epoch of the stored SIMBAD positions (catalog_match.json says so: ra_epoch is 2026.0)
EVIDENCE_DIR = Path(__file__).resolve().parents[2] / "submission" / "evidence"
HALF_WIDTH_ARCSEC = cutouts.DEFAULT_SIZE_DEG * 3600.0 / 2.0
# A target is "near the edge" from this fraction of the half-width on; it is "outside" beyond the half-width itself. A position is only compared
# with a preset when it plausibly means that target: within ASSOCIATION half-widths of it (the WISE 0855 official coordinates are 1.4 away).
NEAR_EDGE_FRACTION = 0.5
ASSOCIATION_HALF_WIDTHS = 3.0
MAX_ABS_PM_MASYR = 2.0e5                       # far above the fastest known star (Barnard's Star, 10.4e3 mas/yr): larger values are typing errors
EPOCH_RANGE = (1900.0, 2100.0)
MAS = math.radians(1.0 / 3.6e6)                # one milliarcsecond in radians

OFFICIAL_URL = "https://www.spaceappschallenge.org/2026/challenges/planet-x-and-spherex/"
# The only official target whose coordinates the challenge page publishes. Epoch not stated there.
WISE0855_OFFICIAL = {"ra_text": "08h55m10.831s", "dec_text": "-7d14m42.53s"}
# DERIVED, not published: the epoch at which the stored SIMBAD proper motion carries the official coordinates onto the preset (see
# derived_consistency and its test). The least-squares epoch is 2010.56; we state 2010.5 because the page gives no epoch at all.
WISE0855_DERIVED_EPOCH = 2010.5


class PositionError(ValueError):
    """An epoch or proper motion we cannot use; the message is shown to the user as it is."""


# ---------------------------------------------------------------- geometry

# Unit vector on the sky for a right ascension and declination in degrees.
def _unit(ra_deg: float, dec_deg: float) -> tuple[float, float, float]:
    a, d = math.radians(ra_deg), math.radians(dec_deg)
    return math.cos(d) * math.cos(a), math.cos(d) * math.sin(a), math.sin(d)


def propagate(ra: float, dec: float, pm_ra_masyr: float, pm_dec_masyr: float, from_epoch: float,
              to_epoch: float = REFERENCE_EPOCH) -> tuple[float, float]:
    """Move (ra, dec) degrees from from_epoch to to_epoch with a constant proper motion.

    We do not divide by cos(delta): we add the motion as a small vector in the tangent plane (east and north unit vectors at the start
    position) and normalise. That is exact for a straight-line motion on the sky, and it stays finite at the poles, where
    dividing mu_alpha* by cos(delta) would blow up. Radial velocity and parallax are ignored (their effect over decades is
    far below the 6.15 arcsec SPHEREx pixel for any star with a stored proper motion here)."""
    # We take the time span in years because the proper motion is given per year.
    dt = to_epoch - from_epoch
    a, d = math.radians(ra), math.radians(dec)
    east = (-math.sin(a), math.cos(a), 0.0)
    north = (-math.sin(d) * math.cos(a), -math.sin(d) * math.sin(a), math.cos(d))
    p = _unit(ra, dec)
    de, dn = pm_ra_masyr * MAS * dt, pm_dec_masyr * MAS * dt
    # We add the motion to the unit vector and renormalise, so the result stays on the sphere.
    v = tuple(p[i] + de * east[i] + dn * north[i] for i in range(3))
    n = math.sqrt(sum(c * c for c in v))
    x, y, z = (c / n for c in v)
    return math.degrees(math.atan2(y, x)) % 360.0, math.degrees(math.asin(max(-1.0, min(1.0, z))))


def offset_arcsec(ra0: float, dec0: float, ra1: float, dec1: float) -> tuple[float, float]:
    """(east, north) arcsec of point 1 as seen from point 0, in the gnomonic tangent plane at point 0 (exact to 1e-6 arcsec at these sizes)."""
    a0, d0, a1, d1 = map(math.radians, (ra0, dec0, ra1, dec1))
    da = a1 - a0
    cos_c = math.sin(d0) * math.sin(d1) + math.cos(d0) * math.cos(d1) * math.cos(da)
    # We refuse points on the far hemisphere, where the tangent-plane projection is undefined.
    if cos_c <= 0:
        return math.inf, math.inf
    xi = math.cos(d1) * math.sin(da) / cos_c
    eta = (math.cos(d0) * math.sin(d1) - math.sin(d0) * math.cos(d1) * math.cos(da)) / cos_c
    return math.degrees(xi) * 3600.0, math.degrees(eta) * 3600.0


# Angular separation of two sky positions in arcseconds.
def separation_arcsec(ra0: float, dec0: float, ra1: float, dec1: float) -> float:
    x, y = offset_arcsec(ra0, dec0, ra1, dec1)
    return math.hypot(x, y)


# ---------------------------------------------------------------- stored evidence

# Load a stored evidence file as JSON, or None when it is missing or unreadable.
def _load(name: str, evidence_dir: Path | None = None):
    try:
        return json.loads(((evidence_dir or EVIDENCE_DIR) / name).read_text())
    except (FileNotFoundError, ValueError):
        return None


@lru_cache(maxsize=4)
def _stored_catalog(evidence_dir: Path | None = None) -> dict:
    """{preset id: {main_id, ra_j2000, dec_j2000, pm_ra, pm_dec}} read from catalog_match.json; empty when the file is absent (then nothing is known)."""
    d = _load("catalog_match.json", evidence_dir)
    out = {}
    for tid, t in ((d or {}).get("targets") or {}).items():
        s = t.get("simbad") or {}
        if all(isinstance(s.get(k), (int, float)) for k in ("ra", "dec", "pmra", "pmdec")):
            out[tid] = {"main_id": s.get("main_id"), "ra_j2000": s["ra"], "dec_j2000": s["dec"], "pm_ra": s["pmra"], "pm_dec": s["pmdec"],
                        "evidence": "submission/evidence/catalog_match.json"}
    return out


TARGET_CATALOG = Path(__file__).with_name("target_catalog.json")


@lru_cache(maxsize=1)
def _target_catalog() -> dict:
    """The same record shape for the two stored-evidence targets (Epsilon Indi B, R Draconis), from hipparchus/target_catalog.json. It is a separate file because
    submission/evidence/catalog_match.json is frozen; an id that is in catalog_match.json is never read from here."""
    try:
        d = json.loads(TARGET_CATALOG.read_text())["targets"]
    except (OSError, ValueError, KeyError):
        return {}
    return {tid: {"main_id": t["main_id"], "ra_j2000": t["ra_j2000"], "dec_j2000": t["dec_j2000"], "pm_ra": t["pmra_masyr"], "pm_dec": t["pmdec_masyr"],
                  "evidence": f"backend/hipparchus/target_catalog.json ({t['source_file']} sha256 {t['source_sha256'][:12]}...)"} for tid, t in d.items()}


def stored_target(preset: dict, evidence_dir: Path | None = None) -> dict | None:
    """The stored catalogue record of a preset, with its 2026.0 position computed by propagate() (None when nothing is stored)."""
    c = _stored_catalog(evidence_dir).get(preset["id"]) or _target_catalog().get(preset["id"])
    if c is None:
        return None
    ra26, dec26 = propagate(c["ra_j2000"], c["dec_j2000"], c["pm_ra"], c["pm_dec"], SIMBAD_EPOCH)
    return {**c, "ra_2026": ra26, "dec_2026": dec26, "pm_total_arcsec_yr": math.hypot(c["pm_ra"], c["pm_dec"]) / 1000.0}


# ---------------------------------------------------------------- position check

# Parse a coordinate typed by a user: empty gives None; a non-number or out-of-range value raises PositionError.
def _number(value, what: str, lo: float, hi: float) -> float | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    try:
        x = float(str(value).strip().replace(",", "."))
    except ValueError:
        raise PositionError(f"{what} “{value}” is not a number.") from None
    if not math.isfinite(x) or not lo <= x <= hi:
        raise PositionError(f"{what} {x:g} is outside the accepted range {lo:g} to {hi:g}.")
    return x


# Build a warning record for the response.
def _warn(code: str, severity: str, message: str, target_id: str | None = None) -> dict:
    return {"code": code, "severity": severity, "message": message, "target_id": target_id}


def check_position(ra: float, dec: float, epoch=None, pm_ra=None, pm_dec=None, *, presets: list[dict], evidence_dir: Path | None = None,
                   size_deg: float = cutouts.DEFAULT_SIZE_DEG) -> dict:
    """Propagate the typed position to REFERENCE_EPOCH (when epoch and proper motion are given) and warn when a known target is out of the cutout.

    ra, dec: degrees (already parsed by hipparchus.coords). epoch: decimal year of that position; pm_ra: mu_alpha cos(delta) in mas/yr; pm_dec in mas/yr."""
    epoch = _number(epoch, "Epoch", *EPOCH_RANGE)
    pm_ra = _number(pm_ra, "Proper motion in RA (mu_alpha cos delta)", -MAX_ABS_PM_MASYR, MAX_ABS_PM_MASYR)
    pm_dec = _number(pm_dec, "Proper motion in Dec", -MAX_ABS_PM_MASYR, MAX_ABS_PM_MASYR)
    if (pm_ra is None) != (pm_dec is None):
        raise PositionError("Give both proper-motion components (RA and Dec, in mas/yr) or neither.")
    if pm_ra is not None and epoch is None:
        raise PositionError("A proper motion needs the epoch of the position (decimal year, e.g. 2010.5): without it we cannot know how far to move it.")

    warnings: list[dict] = []
    if pm_ra is not None:
        ra2, dec2 = propagate(ra, dec, pm_ra, pm_dec, epoch)
        east, north = offset_arcsec(ra, dec, ra2, dec2)
        applied = True
        note = (f"Moved from epoch {epoch:g} to {REFERENCE_EPOCH:g} with mu_alpha* = {pm_ra:g} and mu_delta = {pm_dec:g} mas/yr: "
                f"{math.hypot(east, north):.1f} arcsec ({east:+.1f} E, {north:+.1f} N).")
    else:
        ra2, dec2, east, north, applied = ra, dec, 0.0, 0.0, False
        note = ("No epoch and proper motion given: the position is used as typed and is taken to be at "
                f"{REFERENCE_EPOCH:g}, the epoch of the presets.")
        if epoch is not None and abs(epoch - REFERENCE_EPOCH) > 0.5:
            warnings.append(_warn("EPOCH_WITHOUT_PROPER_MOTION", "caution",
                                  f"The position is at epoch {epoch:g} but no proper motion was given, so it is used unchanged. "
                                  f"Any object that moves would be displaced by now ({REFERENCE_EPOCH - epoch:+.1f} yr)."))

    hw = size_deg * 3600.0 / 2.0                    # the half-width of the cutout of the chosen field of view (the default one unless the caller says)
    nearest, associated = None, False
    for t in presets:
        d_ref = separation_arcsec(ra2, dec2, t["ra"], t["dec"])
        st = stored_target(t, evidence_dir)
        d_cat = separation_arcsec(ra, dec, st["ra_j2000"], st["dec_j2000"]) if st else math.inf
        near_catalogue_position = d_cat <= NEAR_EDGE_FRACTION * hw and not applied
        if d_ref > ASSOCIATION_HALF_WIDTHS * hw and not near_catalogue_position:
            continue
        associated = True
        ex, ey = offset_arcsec(ra2, dec2, t["ra"], t["dec"])        # where the preset's reference is, seen from the typed position
        reach = max(abs(ex), abs(ey))                              # the cutout is a square: the target is inside only if both offsets are
        if nearest is None or d_ref < nearest["separation_arcsec"]:
            nearest = {"id": t["id"], "name": t["name"], "separation_arcsec": d_ref, "east_arcsec": ex, "north_arcsec": ey,
                       "fraction_of_half_width": reach / hw, "ra": t["ra"], "dec": t["dec"]}
        pm_text = (f" Its stored SIMBAD proper motion is {st['pm_total_arcsec_yr']:.2f} arcsec/yr, so it needs about {hw / st['pm_total_arcsec_yr']:.0f} years "
                   "to cross the half-width of the cutout." if st and st["pm_total_arcsec_yr"] > 0 else
                   " No proper motion is stored for it in this repository (unknown here).")
        if reach > hw:
            warnings.append(_warn(
                "OFF_CUTOUT", "warning",
                f"{t['name']} would be OUTSIDE the cutout: its reference position is {d_ref:.1f} arcsec from this position ({ex:+.1f} E, {ey:+.1f} N), "
                f"beyond the {hw:.0f} arcsec half-width of the {size_deg * 3600:.0f} arcsec cutout. Analysing here would show an empty field."
                f"{pm_text} If these coordinates belong to another epoch, give the epoch and the proper motion.", t["id"]))
        elif reach > NEAR_EDGE_FRACTION * hw:
            warnings.append(_warn(
                "NEAR_EDGE", "caution",
                f"{t['name']} would sit near the edge of the cutout ({d_ref:.1f} arcsec from the centre, {reach / hw * 100:.0f}% of the half-width).{pm_text}", t["id"]))
        if near_catalogue_position and st:
            drift = separation_arcsec(st["ra_j2000"], st["dec_j2000"], st["ra_2026"], st["dec_2026"])
            if drift > NEAR_EDGE_FRACTION * hw:
                warnings.append(_warn(
                    "CATALOGUE_POSITION_STALE", "warning",
                    f"This is the SIMBAD J2000 position of {st['main_id']}. Its stored proper motion carries it {drift:.0f} arcsec by {REFERENCE_EPOCH:g}, "
                    f"which is {'outside' if drift > hw else 'near the edge of'} the cutout. Give epoch {SIMBAD_EPOCH:g} and the proper motion "
                    f"({st['pm_ra']:g}, {st['pm_dec']:g} mas/yr) to move it.", t["id"]))
    if not associated and not applied:
        warnings.append(_warn(
            "MOTION_UNKNOWN", "info",
            "This position is not near a target with stored catalogue evidence, so this check has no proper motion for it. It can move a catalogue position only by a proper motion you give, and it does not say whether the object moves. "
            f"It is taken at {REFERENCE_EPOCH:g}; give an epoch and a proper motion if its catalogue position is older.", None))

    suggestion = None
    if nearest and nearest["separation_arcsec"] <= NEAR_EDGE_FRACTION * hw and (nearest["ra"], nearest["dec"]) != (round(ra2, 6), round(dec2, 6)):
        suggestion = {k: nearest[k] for k in ("id", "name", "ra", "dec", "separation_arcsec")}
    return {"ra": ra2, "dec": dec2,
            "input": {"ra": ra, "dec": dec, "epoch": epoch, "pm_ra_masyr": pm_ra, "pm_dec_masyr": pm_dec},
            "propagation": {"applied": applied, "from_epoch": epoch, "to_epoch": REFERENCE_EPOCH, "shift_arcsec": math.hypot(east, north),
                            "east_arcsec": east, "north_arcsec": north, "note": note},
            "cutout": {"size_arcsec": size_deg * 3600.0, "half_width_arcsec": hw},
            "nearest_target": nearest, "preset_suggestion": suggestion, "warnings": warnings}


# ---------------------------------------------------------------- official targets

# Summary of one stored evidence file: its epochs and the flags named in their issues.
def _epoch_stats(file: str, evidence_dir: Path | None) -> dict | None:
    d = _load(file, evidence_dir)
    if not d:
        return None
    flags = sorted({m for e in d.get("epochs", []) for i in e.get("issues", []) if i.get("code") == "flagged_pixels"
                    for m in re.findall(r"([A-Z][A-Z_]+) \(\d+ px\)", i.get("message", ""))})
    return {"n_epochs": d.get("n_epochs"), "n_usable": d.get("n_usable"), "n_pairs": len(d.get("comparisons", [])),
            "n_flagged": sum(1 for e in d.get("epochs", []) if any(i.get("code") == "flagged_pixels" for i in e.get("issues", []))),
            "flag_names": flags}


def derived_consistency(preset: dict, evidence_dir: Path | None = None) -> dict | None:
    """DERIVED check, not a published fact: with the stored SIMBAD proper motion and WISE0855_DERIVED_EPOCH, where do the official coordinates land
    relative to the preset? None when the stored proper motion is not available."""
    from hipparchus import coords
    st = stored_target(preset, evidence_dir)
    if st is None:
        return None
    ra, dec = coords.parse_position(WISE0855_OFFICIAL["ra_text"], WISE0855_OFFICIAL["dec_text"])
    ra2, dec2 = propagate(ra, dec, st["pm_ra"], st["pm_dec"], WISE0855_DERIVED_EPOCH)
    ex, ey = offset_arcsec(ra, dec, preset["ra"], preset["dec"])
    return {"label": "DERIVED consistency check, not a published fact", "epoch_used": WISE0855_DERIVED_EPOCH, "ra": ra2, "dec": dec2,
            "separation_from_preset_arcsec": separation_arcsec(ra2, dec2, preset["ra"], preset["dec"]),
            "unpropagated_separation_arcsec": math.hypot(ex, ey), "pm_ra_masyr": st["pm_ra"], "pm_dec_masyr": st["pm_dec"],
            "pm_source": "SIMBAD, stored in submission/evidence/catalog_match.json"}


# SEE_LEVELS: the entry has no single status word; its separate support levels (SEARCH_SUPPORTED ... SCIENTIFIC_MEASUREMENT_VALIDATED) are in "levels".
STATUSES = ("PRESET_WITH_STORED_EVIDENCE", "PRESET_REFUSED_BY_DESIGN", "LIVE_RESOLVE_ONLY_NOT_TESTED", "NOT_COVERED", "SEE_LEVELS")


def official_targets(presets: list[dict], *, stored_only: bool, evidence_dir: Path | None = None) -> dict:
    """One entry per official target. Status words are fixed; each is justified by a stored file or by the code path named in the note."""
    by_id = {p["id"]: p for p in presets}
    ev = evidence_dir
    out = []

    # Add one official target to the list, checking that the status word is a known one.
    def entry(id_, name, status, evidence, note, preset_id=None, official=None, extra=None, levels=None):
        assert status in STATUSES
        out.append({"id": id_, "name": name, "status": status, "preset_id": preset_id, "official_coordinates": official,
                    "evidence": evidence, "note": note, "use_official_coordinates": extra, "levels": levels})

    s = _epoch_stats("barnard_spherex-d6.json", ev)
    entry("barnard", "Barnard's Star",
          "PRESET_REFUSED_BY_DESIGN" if "barnard" in by_id else "NOT_COVERED",
          ["submission/evidence/barnard_spherex-d6.json", "submission/evidence/catalog_match.json"],
          (f"The star is too bright for SPHEREx: {s['n_flagged']} of {s['n_epochs']} stored epochs have flagged pixels on the target "
           f"({', '.join(s['flag_names']) or 'see the file'}), {s['n_usable']} epochs are usable and {s['n_pairs']} comparisons are valid, so the tool refuses to compare it, with reasons."
           if s else "The stored evidence file is not available on this server, so the refusal cannot be shown here."), "barnard" if "barnard" in by_id else None)

    from hipparchus import target_evidence
    for id_, name in (("eps_indi_b", "Epsilon Indi B"), ("r_dra", "R Draconis")):
        # No single status word: the levels are separate (a target can be searchable and have observations while nothing about it is validated).
        v = target_evidence.verify(id_)
        n_note = (f"Stored cutouts: {len(v['files'])} files, every SHA-256 checked against the ledger of the operator evidence directory (not in the repository). "
                  if v["available"] else f"No stored cutouts on this server: {v['reason']} ")
        extra_note = ("Per-epoch quality rules decide what is measured; the values are single exposures at different dates, not validated flux calibration. "
                      "Whether the source is the brown dwarf rests on positional agreement with its proper motion, which is consistent with but does not prove identity."
                      if id_ == "eps_indi_b" else
                      "Every stored epoch is saturated, so the images are shown with their flags and nothing is measured: no photometry, brightness ratio or variability measure.")
        stored_note = (" This server is in stored-only/offline mode: name resolution and live analysis are disabled here, so it cannot be tried on this server beyond the stored evidence."
                       if stored_only and not v["available"] else "")
        entry(id_, name, "SEE_LEVELS", ["backend/hipparchus/target_catalog.json"], n_note + extra_note + stored_note, id_ if v["available"] else None,
              levels=target_evidence.support_levels(id_))

    w = by_id.get("wise0855")
    ws = _epoch_stats("wise0855_spherex-d6.json", ev)
    from hipparchus import coords
    ra, dec = coords.parse_position(WISE0855_OFFICIAL["ra_text"], WISE0855_OFFICIAL["dec_text"])
    st = stored_target(w, ev) if w else None
    dc = derived_consistency(w, ev) if w else None
    official = {**WISE0855_OFFICIAL, "ra": ra, "dec": dec, "source": OFFICIAL_URL, "epoch": None,
                "epoch_note": "The challenge page publishes no epoch for these coordinates."}
    use = None
    if w and st and dc:
        use = {"ra_text": WISE0855_OFFICIAL["ra_text"], "dec_text": WISE0855_OFFICIAL["dec_text"], "epoch": WISE0855_DERIVED_EPOCH,
               "pm_ra_masyr": st["pm_ra"], "pm_dec_masyr": st["pm_dec"],
               "epoch_label": "DERIVED: not published; chosen so that the stored SIMBAD proper motion carries the official coordinates onto the preset",
               "derived_consistency": dc}
    entry("wise0855", "WISE 0855", "PRESET_WITH_STORED_EVIDENCE" if w else "NOT_COVERED",
          ["submission/evidence/wise0855_spherex-d6.json", "submission/evidence/catalog_match.json"],
          ((f"The preset is the 2026.0 position (RA {w['ra']}, Dec {w['dec']}); the stored run has {ws['n_epochs']} epochs, {ws['n_usable']} usable and {ws['n_pairs']} valid pairs. "
            if ws and w else "") +
           "The official coordinates are an older-epoch position of a fast mover: typed as decimal degrees without proper motion they miss the cutout. "
           "The button fills the form with them, a derived epoch and the stored SIMBAD proper motion."), "wise0855" if w else None, official, use)

    r = _epoch_stats("rw_aur_spherex-d1.json", ev)
    entry("rw_aur", "RW Aurigae", "PRESET_WITH_STORED_EVIDENCE" if "rw_aur" in by_id else "NOT_COVERED",
          ["submission/evidence/rw_aur_spherex-d1.json", "submission/evidence/catalog_match.json"],
          (f"Preset with a stored run: {r['n_epochs']} epochs, {r['n_usable']} usable, {r['n_pairs']} valid pairs." if r else "The stored evidence file is not available on this server."),
          "rw_aur" if "rw_aur" in by_id else None)
    order = ["barnard", "eps_indi_b", "wise0855", "rw_aur", "r_dra"]
    out.sort(key=lambda e: order.index(e["id"]))
    return {"targets": out, "statuses": list(STATUSES), "stored_only": stored_only, "official_source": OFFICIAL_URL,
            "disclaimer": "Coverage of the official test targets in this tool only. It is not a statement that the challenge is satisfied."}
