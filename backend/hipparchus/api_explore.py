"""Read-only endpoints behind the explorer views of the web page.

Pipeline stage: OBSERVE/EXPLAIN (read-only exploration views).
Inputs : Query parameters (object name, position, analysis id) and public IRSA/CDS services.
Outputs: JSON metadata, HiPS layer lists, resolved positions and per-epoch spectra.

- /explore/meta      presets, cutout size, aperture and the pairing rule, in one place
- /explore/hips      which all-sky HiPS layers IRSA is serving right now
- /explore/resolve   object name -> position, through CDS Sesame (SIMBAD first)
- /explore/spectrum  per-epoch aperture photometry of an analysis (single exposures only)
- /explore/pixels    native-pixel arrays of an epoch or a pair, for the zoomable viewer

Everything here reads an analysis that /analyze already made; nothing starts a new
download from IRSA except the HiPS probe and the name resolver, and both have short
timeouts and a cache.
"""

from __future__ import annotations

import json
import math
import re
import threading
import time
import unicodedata
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, urlparse

import httpx
import numpy as np
from astropy import units as u
from fastapi import APIRouter, HTTPException, Path, Query
from pydantic import BaseModel

from hipparchus import archive, catwise_frame, compare, cutouts, gaia_frame, mover_example, mover_search, name_table, neossat, overlays, quality
from hipparchus.errors import CodedHTTPException

router = APIRouter(prefix="/explore", tags=["explore"])

# The static page that works without our backend or IRSA; we point to it whenever
# the archive is down.
JUDGE_MODE_URL = "https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/"

# SPHEREx native pixel, from the instrument description. Each epoch also carries
# its own WCS scale; this number is only for labels.
NATIVE_PIXEL_ARCSEC = 6.15


# Imports the api module on first use; a top-level import would be circular.
def _api():
    # We import api lazily: api.py includes this router, so a top-level import would be circular.
    from hipparchus import api
    return api


# ---------------------------------------------------------------- small TTL cache

class _TTLCache:
    """A tiny thread-safe cache with expiry and a size cap (oldest entry goes first)."""

    # Sets the lifetime of an entry and the number of entries kept.
    def __init__(self, ttl: float, max_items: int):
        self.ttl, self.max_items = ttl, max_items
        self._d: dict[str, tuple[float, object]] = {}
        self._lock = threading.Lock()

    # Returns a stored value, or None if it is missing or has expired.
    def get(self, key: str):
        with self._lock:
            hit = self._d.get(key)
            if hit is None or time.monotonic() - hit[0] > self.ttl:
                self._d.pop(key, None)
                return None
            return hit[1]

    # Stores a value, dropping the oldest entry when the cache is full.
    def put(self, key: str, value) -> None:
        with self._lock:
            if len(self._d) >= self.max_items:
                self._d.pop(min(self._d, key=lambda k: self._d[k][0]))
            self._d[key] = (time.monotonic(), value)

    # Empties the cache.
    def clear(self) -> None:
        with self._lock:
            self._d.clear()


# ---------------------------------------------------------------- meta

# Returns the settings and constants the page needs to start.
@router.get("/meta")
def meta() -> dict:
    api = _api()
    return {
        "targets": api.TARGETS,
        "cutout_size_deg": cutouts.DEFAULT_SIZE_DEG,
        "native_pixel_arcsec": NATIVE_PIXEL_ARCSEC,
        "aperture_radius_px": quality.APERTURE_PX,
        "sky_annulus_px": [compare.SKY_INNER, compare.SKY_OUTER],
        "max_dlambda_fraction": compare.MAX_DLAMBDA_FRACTION,
        "judge_mode_url": JUDGE_MODE_URL,
        # Citation DOIs of the SPHEREx releases, so the page shows the same ones the evidence file carries.
        "release_dois": dict(archive.RELEASE_DOI),
        # The name search, so the page states the real numbers: the whole lookup deadline (seconds) and the number of CDS Sesame mirrors tried.
        "name_lookup": {"timeout_s": RESOLVE_TIMEOUT_S, "mirrors": len(SESAME_URLS)},
    }


# ---------------------------------------------------------------- stored analyses of stars that are not presets

STORED_FILE = "fainter_stars.json"
STORED_MATCH_ARCSEC = 10.0   # a searched position this close to a stored star opens its stored analysis first


@router.get("/stored")
def stored_analyses() -> dict:
    """The stored analyses of stars that have no preset (WASP-18, WASP-12): every epoch the archive listed, measured once with the unchanged method and kept in
    submission/evidence/fainter_stars.json. A search that lands on one of them opens THIS first; the live run (at most 8 epochs) is only a quick look.
    Numbers are copied from the file, nothing is computed here."""
    path = archive.DATA_DIR.parent / "submission" / "evidence" / STORED_FILE
    try:
        d = json.loads(path.read_text())
    except (OSError, ValueError):
        return {"match_arcsec": STORED_MATCH_ARCSEC, "items": []}
    items = []
    for key, e in d.items():
        if not isinstance(e, dict) or "valid_pairs" not in e:
            continue
        hp = e.get("headline_pair") or {}
        items.append({"id": key, "name": e["name"], "ra": e["ra"], "dec": e["dec"], "detector": e["detector"], "gaia_g": e.get("gaia_g"),
                      "n_epochs": e["n_epochs"], "n_usable": e["n_usable"], "valid_pairs": e["valid_pairs"],
                      "flagged_no_floor": e["flagged_no_floor"], "flagged_central_floor": e["flagged_central_floor"],
                      "flagged_conservative_floor": e["flagged_conservative_floor"],
                      "floor_central": e["floor_central"], "floor_conservative": e["floor_conservative"],
                      "kind": e["app_verdict_kind"], "chip": e["app_chip"],
                      "headline_pair": {k: hp.get(k) for k in ("a", "b", "flux_ratio", "significance", "significance_central_floor", "significance_conservative_floor")} if hp else None,
                      "evidence_file": f"submission/evidence/{STORED_FILE}"})
    return {"match_arcsec": STORED_MATCH_ARCSEC, "items": items}


# ---------------------------------------------------------------- HiPS layers

# All four trees are hosted by IRSA, so the explorer does not depend on a second
# data centre. Only the first one is SPHEREx; the others are context and say so.
HIPS_LAYERS = [
    {"id": "spherex", "kind": "spherex", "label": "SPHEREx (NASA/IPAC IRSA)",
     "url": "https://irsa.ipac.caltech.edu/data/hips/SPHEREx/spherex_allsky_cube",
     "credit": "NASA/SPHEREx; HiPS by the SPHEREx Science Data Center, Caltech/IPAC"},
    {"id": "2mass", "kind": "context", "label": "Context: 2MASS J/H/K colour (not SPHEREx)",
     "url": "https://irsa.ipac.caltech.edu/data/hips/CDS/2MASS/Color",
     "credit": "2MASS (UMass/IPAC); HiPS by CDS, mirrored at IRSA"},
    {"id": "allwise", "kind": "context", "label": "Context: AllWISE W1/W2/W4 colour (not SPHEREx)",
     "url": "https://irsa.ipac.caltech.edu/data/hips/CDS/AllWISE/RGB-W4-W2-W1",
     "credit": "WISE/NEOWISE (NASA/JPL-Caltech/UCLA); HiPS by CDS, mirrored at IRSA"},
    {"id": "dss2", "kind": "context", "label": "Context: DSS2 optical colour (not SPHEREx)",
     "url": "https://irsa.ipac.caltech.edu/data/hips/CDS/DSS2/color",
     "credit": "Digitized Sky Survey (STScI); HiPS by CDS, mirrored at IRSA"},
]

# Channel centres of the SPHEREx DR1 HiPS cube (data_cube_crval3_arr in its
# properties file). Frame = 17*(band-1) + (channel-1), and
# band n is detector Dn. We use this copy only when IRSA cannot be reached.
SPHEREX_CHANNELS_UM_SAVED = [float(v) for v in ["0.753", "0.771", "0.790", "0.809", "0.828", "0.848", "0.868", "0.889", "0.910", "0.932", "0.955", "0.978", "1.001", "1.025", "1.050", "1.075", "1.102", "1.113", "1.139", "1.167", "1.195", "1.224", "1.254", "1.284", "1.315", "1.346", "1.378", "1.412", "1.446", "1.481", "1.517", "1.554", "1.592", "1.631", "1.656", "1.695", "1.735", "1.775", "1.818", "1.861", "1.905", "1.949", "1.995", "2.041", "2.089", "2.139", "2.189", "2.240", "2.292", "2.345", "2.399", "2.445", "2.506", "2.575", "2.646", "2.719", "2.794", "2.871", "2.951", "3.033", "3.118", "3.204", "3.293", "3.383", "3.476", "3.570", "3.667", "3.768", "3.833", "3.867", "3.901", "3.935", "3.970", "4.005", "4.040", "4.076", "4.112", "4.148", "4.184", "4.220", "4.257", "4.294", "4.331", "4.368", "4.405", "4.435", "4.467", "4.500", "4.533", "4.566", "4.600", "4.635", "4.669", "4.704", "4.739", "4.773", "4.808", "4.843", "4.879", "4.915", "4.951", "4.988"]]

HIPS_TIMEOUT_S = 6.0
_HIPS_CACHE = _TTLCache(ttl=300, max_items=8)


OUTBOUND_DISABLED = ("Outbound requests are disabled on this server (stored-only public mode or offline mode): this answer does not "
                     "come from a live service. Ask the operator to enable live access, or run hipparchus locally.")


# Bounded live (hipparchus/budget.py): serve.py sets a callable returning None (allowed, one unit charged) or a refusal message, only when
# HIPPARCHUS_LIVE_BUDGET=1. None = no accounting (the default). Answers served from the in-memory caches never reach _fetch, so they cost nothing.
FETCH_GATE = None


class FetchRefused(httpx.ConnectError):
    """The daily budget for outbound explorer lookups is used up (or its state is unavailable): no connection was made."""


# Makes one outgoing GET, unless the server runs offline or a gate refuses it.
def _fetch(url: str, timeout: float) -> httpx.Response:
    # One place for outgoing GETs, so the tests can replace it without any network.
    if archive.OFFLINE:        # offline demonstration and stored-only public mode: no outgoing request is ever made
        raise httpx.ConnectError(OUTBOUND_DISABLED)
    if FETCH_GATE is not None:
        refusal = FETCH_GATE()
        if refusal:
            raise FetchRefused(refusal)
    return httpx.get(url, timeout=timeout, follow_redirects=True,
                     headers={"User-Agent": "hipparchus explorer (NASA Space Apps 2026)"})


def parse_properties(text: str) -> dict[str, str]:
    """HiPS 'properties' file: key = value lines, '#' comments."""
    out = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip()
    return out


# Asks IRSA for the properties of one sky layer and reports whether it answered.
def _probe(layer: dict) -> dict:
    status = {"ok": False, "http_status": None, "message": ""}
    try:
        r = _fetch(layer["url"] + "/properties", HIPS_TIMEOUT_S)
    except FetchRefused as e:
        status["message"] = str(e)
        return {**layer, "status": status}
    except httpx.TimeoutException:
        status["message"] = f"IRSA did not answer within {HIPS_TIMEOUT_S:.0f} s."
        return {**layer, "status": status}
    except httpx.HTTPError as e:
        status["message"] = f"Could not reach IRSA ({type(e).__name__})."
        return {**layer, "status": status}
    status["http_status"] = r.status_code
    if r.status_code != 200:
        # We name the code: a 502 is IRSA's gateway, not a fault of this page.
        status["message"] = (f"IRSA answered HTTP {r.status_code}"
                             + (" (Bad Gateway: the archive side is down or overloaded)" if r.status_code == 502 else "")
                             + ". This is an archive-side problem; try again later.")
        return {**layer, "status": status}
    p = parse_properties(r.text)
    status["ok"] = True
    info = {"status": status, "properties": {
        k: p.get(k) for k in ("obs_title", "hips_release_date", "hips_order", "hips_tile_width",
                              "hips_pixel_scale", "dataproduct_type", "hips_cube_depth",
                              "hips_cube_firstframe", "em_min", "em_max", "t_min", "t_max",
                              "obs_copyright", "hips_copyright", "obs_description")}}
    try:
        info["hips_pixel_arcsec"] = float(p["hips_pixel_scale"]) * 3600
    except (KeyError, ValueError):
        info["hips_pixel_arcsec"] = None
    if "data_cube_crval3_arr" in p:
        try:
            info["channels_um"] = [float(v) for v in p["data_cube_crval3_arr"].split()]
        except ValueError:
            pass
    return {**layer, **info}


@router.get("/hips")
def hips() -> dict:
    """Which HiPS layers are available right now. Probed live, cached for 5 minutes."""
    hit = _HIPS_CACHE.get("layers")
    if hit is not None:
        return {**hit, "cached": True}
    if archive.OFFLINE:
        # We do not probe anything and we do not pretend: every layer is reported as not probed, the channel list is the saved copy, and the
        # page then shows its own "unavailable" state for the sky layers.
        layers = [{**layer, "status": {"ok": False, "http_status": None, "message": OUTBOUND_DISABLED}} for layer in HIPS_LAYERS]
        return {"checked_at": "not probed", "layers": layers, "spherex_available": False, "channels_um": SPHEREX_CHANNELS_UM_SAVED,
                "channels_source": "saved copy of the HiPS properties (2026-11-16), not probed", "native_pixel_arcsec": NATIVE_PIXEL_ARCSEC,
                "judge_mode_url": JUDGE_MODE_URL, "cached": False}
    with ThreadPoolExecutor(len(HIPS_LAYERS)) as pool:
        layers = list(pool.map(_probe, HIPS_LAYERS))
    sx = layers[0]
    channels = sx.get("channels_um")
    out = {
        "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "layers": layers,
        "spherex_available": sx["status"]["ok"],
        "channels_um": channels or SPHEREX_CHANNELS_UM_SAVED,
        "channels_source": "live HiPS properties" if channels else "saved copy of the HiPS properties (2026-11-16)",
        "native_pixel_arcsec": NATIVE_PIXEL_ARCSEC,
        "judge_mode_url": JUDGE_MODE_URL,
        "cached": False,
    }
    _HIPS_CACHE.put("layers", out)
    return out


# ---------------------------------------------------------------- name resolver

# Letters, digits, spaces and the punctuation real designations use
# ("Barnard's Star", "WISE J085510.83-071442.5", "NGC 1952", "V* RW Aur", "[ABC] 12").
# Two numbers (decimal or sexagesimal) are a position, never a name: a name resolver must not see them (for example "279.23 38.78" once came back as Vega).
_NUM = r"[+-]?\d[\d.]*(?:[hdms°'′\":]\s*[\d.]*)*"
COORD_LIKE_RE = re.compile(rf"^{_NUM}(?:\s*[,;]\s*|\s+){_NUM}(?:\s+{_NUM})*$", re.I)
NAME_RE = re.compile(r"^[A-Za-z0-9 +\-_.'*()\[\]:/]{1,64}$")
SESAME_URLS = [
    "https://cds.unistra.fr/cgi-bin/nph-sesame/-oxp/SNV?",
    "https://vizier.cfa.harvard.edu/viz-bin/nph-sesame/-oxp/SNV?",
    "https://vizier.idia.ac.za/viz-bin/nph-sesame/-oxp/SNV?",
]
# Sesame redirects to its mirrors; we only follow to hosts we know.
SESAME_HOSTS = ("unistra.fr", "vizier.idia.ac.za", "vizier.cfa.harvard.edu", "cds.unistra.fr")
RESOLVE_TIMEOUT_S = 15.0          # the whole lookup: every mirror together (the live Space measured 13 s of timeouts with 2 x 6 s)
RESOLVE_ATTEMPT_MAX_S = 8.0       # one mirror never gets more than this, so a hanging first mirror leaves time for the others
MAX_XML_BYTES = 64_000
_RESOLVE_CACHE = _TTLCache(ttl=24 * 3600, max_items=512)

# SPHEREx DR1/QR3 observations span 2025.3 to 2026.9, so we move catalogue
# positions to the middle of that range. Without this, Barnard's Star
# (10"/yr) would be about 4' away from where SPHEREx saw it: outside a 3' cutout.
SPHEREX_EPOCH_YR = 2026.0


def parse_sesame(xml_text: str) -> dict | None:
    """Position (and proper motion, if any) from a Sesame XML answer; None if nothing found."""
    root = ET.fromstring(xml_text)
    for res in root.iter("Resolver"):
        ra, de = res.findtext("jradeg"), res.findtext("jdedeg")
        if ra is None or de is None:
            continue
        ra, de = float(ra), float(de)
        if not (0 <= ra < 360 and -90 <= de <= 90):
            continue
        pm = res.find("pm")
        pm_ra = pm_de = None
        if pm is not None and pm.findtext("pmRA") and pm.findtext("pmDE"):
            pm_ra, pm_de = float(pm.findtext("pmRA")), float(pm.findtext("pmDE"))
        return {"ra_j2000": ra, "dec_j2000": de, "oname": res.findtext("oname"),
                "otype": res.findtext("otype"), "resolver": res.get("name", "Sesame"),
                "pm_ra_masyr": pm_ra, "pm_dec_masyr": pm_de}
    return None


def propagate(ra: float, dec: float, pm_ra: float | None, pm_de: float | None,
              to_year: float = SPHEREX_EPOCH_YR, from_year: float = 2000.0) -> tuple[float, float]:
    """Linear proper-motion shift (pmRA already includes cos dec, as in SIMBAD). Good to
    well under an arcsecond over 26 years for any star, far below a 6.15" pixel."""
    if pm_ra is None or pm_de is None:
        return ra, dec
    dt = to_year - from_year
    cosd = max(math.cos(math.radians(dec)), 1e-6)
    ra2 = (ra + pm_ra * dt / 3.6e6 / cosd) % 360
    dec2 = max(-90.0, min(90.0, dec + pm_de * dt / 3.6e6))
    return ra2, dec2


# Greek letters as SIMBAD writes them ("alf Lyr"): typed as the symbol (α), the full name (alpha) or the SIMBAD form, they all reach Sesame the same way.
_GREEK = {"α": "alf", "β": "bet", "γ": "gam", "δ": "del", "ε": "eps", "ζ": "zet", "η": "eta", "θ": "tet", "ι": "iot", "κ": "kap", "λ": "lam", "μ": "mu",
          "ν": "nu", "ξ": "ksi", "ο": "omi", "π": "pi", "ρ": "rho", "σ": "sig", "ς": "sig", "τ": "tau", "υ": "ups", "φ": "phi", "χ": "khi", "ψ": "psi",
          "ω": "ome"}
_GREEK_NAMES = {"alpha": "alf", "beta": "bet", "gamma": "gam", "delta": "del", "epsilon": "eps", "zeta": "zet", "theta": "tet", "iota": "iot",
                "kappa": "kap", "lambda": "lam", "xi": "ksi", "omicron": "omi", "sigma": "sig", "upsilon": "ups", "chi": "khi", "omega": "ome"}
_GREEK_SHORT = frozenset(_GREEK.values()) | frozenset(_GREEK_NAMES.values())
_ID_RE = re.compile(r"(HD|HIP|HR)\s*0*(\d{1,7})", re.I)
_GAIA_RE = re.compile(r"GAIA\s*(DR[123]|EDR3)?\s*(\d{5,19})", re.I)
_GREEK_SYMBOL_FIRST = re.compile(r"([" + "".join(_GREEK) + r"])(\d{0,2})\s*(?=\S)")
_GREEK_WORD_FIRST = re.compile(r"([A-Za-z]+)(\d{0,2})\s+(\S.*)")


def normalize_name(name: str) -> str:
    """The form of a typed name that is sent to Sesame and used as the cache key (lower-cased): spaces collapsed, a leading Greek letter in SIMBAD's
    three-letter form (alpha Lyr, α Lyr and alf Lyr are one name), and the catalogue numbers HD, HIP, HR and Gaia written with one space (hd172167 becomes
    HD 172167). Nothing else is changed; Sesame matches names without regard to case."""
    clean = " ".join(unicodedata.normalize("NFKC", name).split())
    m = _GREEK_SYMBOL_FIRST.match(clean)
    if m:
        clean = f"{_GREEK[m.group(1)]}{m.group(2)} {clean[m.end():]}"
    m = _ID_RE.fullmatch(clean)
    if m:
        return f"{m.group(1).upper()} {int(m.group(2))}"
    m = _GAIA_RE.fullmatch(clean)
    if m:
        return f"Gaia {(m.group(1) or 'DR3').upper()} {m.group(2)}"
    m = _GREEK_WORD_FIRST.fullmatch(clean)
    if m:
        word = m.group(1).lower()
        short = _GREEK_NAMES.get(word, word if word in _GREEK_SHORT else None)
        if short:
            return f"{short}{m.group(2)} {m.group(3)}"
    return clean


def _from_table(clean: str, e: dict, why: str | None = None) -> dict:
    """The stored SIMBAD answer, in the same shape as a live one. It is the first thing a name is checked against (no network call, no budget unit);
    `why` is only given by older callers that fell back after a network failure."""
    found = {"ra_j2000": e["ra_j2000"], "dec_j2000": e["dec_j2000"], "oname": e["simbad_id"], "otype": e["otype"],
             "resolver": "SIMBAD (stored table)", "pm_ra_masyr": e["pm_ra_masyr"], "pm_dec_masyr": e["pm_dec_masyr"]}
    ra, dec = propagate(found["ra_j2000"], found["dec_j2000"], found["pm_ra_masyr"], found["pm_dec_masyr"])
    prov = name_table.provenance()
    moved = found["pm_ra_masyr"] is not None
    out = {"query": clean, **found, "ra": round(ra, 6), "dec": round(dec, 6), "epoch": SPHEREX_EPOCH_YR if moved else 2000.0,
           "note": ((f"The name service could not be reached ({why}), so this is the stored SIMBAD position (retrieved {prov['retrieved']}). " if why
                     else f"This is the stored SIMBAD position (retrieved {prov['retrieved']}); no name service was asked. ")
                    + (f"Moved by its proper motion to {SPHEREX_EPOCH_YR}, the middle of the SPHEREx observations." if moved else "No proper motion listed: catalogue (J2000) position.")),
           "service": "stored table: " + prov["source"], "cached": False}
    return out   # not cached: the table answers instantly every time


def _did_you_mean(clean: str) -> str:
    """" Did you mean “Betelgeuse”?" from the stored table only; empty when nothing is close."""
    near = name_table.suggest(clean)
    return (" Did you mean " + " or ".join(f"“{n}”" for n in near) + "?") if near else ""


@router.get("/resolve")
def resolve(name: str = Query(..., min_length=1, max_length=64)) -> dict:
    """Object name -> position, through CDS Sesame (SIMBAD, then NED and VizieR). Case, extra spaces, Greek-letter forms and HD/HIP/Gaia numbers are normalised first.

    Errors carry a stable `code` next to `detail` (hipparchus.errors): bad_name 422, name_lookup_disabled 503, name_lookup_budget 503, not_found 404, name_service_down 502/504."""
    clean = normalize_name(name)
    if COORD_LIKE_RE.fullmatch(clean):
        raise CodedHTTPException(422, "bad_name", "That looks like coordinates, not a name. Type the RA and Dec in the position fields, or in the name box of the front door, which reads them as a position.")
    if not NAME_RE.fullmatch(clean):
        raise CodedHTTPException(422, "bad_name", "Names may contain letters, digits, spaces and + - _ . ' * ( ) [ ] : / only (max 64).")
    key = clean.lower()
    hit = _RESOLVE_CACHE.get(key)
    if hit is not None:
        return {**hit, "cached": True}
    # The stored SIMBAD table comes FIRST: a listed name answers at once, with no network call and no budget unit, also on a stored-only server.
    stored = name_table.lookup(clean)
    if stored is not None:
        return _from_table(clean, stored)
    if archive.OFFLINE:
        raise CodedHTTPException(503, "name_lookup_disabled",
                                 "Name resolution needs an outgoing request to CDS Sesame, which is disabled on this server (stored-only public mode "
                                 "or offline mode). Enter the coordinates instead.")
    last_error = None
    deadline = time.monotonic() + RESOLVE_TIMEOUT_S
    for base in SESAME_URLS:
        left = deadline - time.monotonic()
        if left < 0.5:
            last_error = last_error or "timeout"
            break
        try:
            r = _fetch(base + quote(clean), min(left, RESOLVE_ATTEMPT_MAX_S))
        except FetchRefused as e:
            raise CodedHTTPException(503, "name_lookup_budget", str(e), headers={"Retry-After": "3600"}) from None
        except httpx.TimeoutException:
            last_error = "timeout"
            continue
        except httpx.HTTPError as e:
            last_error = type(e).__name__
            continue
        host = urlparse(str(r.url)).hostname or ""
        if not host.endswith(SESAME_HOSTS):
            last_error = f"unexpected redirect to {host}"
            continue
        if r.status_code != 200:
            last_error = f"HTTP {r.status_code}"
            continue
        if len(r.content) > MAX_XML_BYTES:
            last_error = "answer too large"
            continue
        try:
            found = parse_sesame(r.text)
        except ET.ParseError:
            last_error = "unreadable answer"
            continue
        if found is None:
            raise CodedHTTPException(404, "not_found", f"Sesame found no object called “{clean}”.{_did_you_mean(clean)}")
        ra, dec = propagate(found["ra_j2000"], found["dec_j2000"], found["pm_ra_masyr"], found["pm_dec_masyr"])
        out = {"query": clean, **found, "ra": round(ra, 6), "dec": round(dec, 6),
               "epoch": SPHEREX_EPOCH_YR if found["pm_ra_masyr"] is not None else 2000.0,
               "note": ("Catalogue position moved by its proper motion to " f"{SPHEREX_EPOCH_YR}, the middle of the SPHEREx observations."
                        if found["pm_ra_masyr"] is not None else
                        "No proper motion listed: this is the catalogue (J2000) position."),
               "service": base.split("?")[0], "cached": False}
        _RESOLVE_CACHE.put(key, out)
        return out
    status = 504 if last_error == "timeout" else 502
    raise CodedHTTPException(status, "name_service_down", f"The name resolver (CDS Sesame and its two mirrors) could not be reached ({last_error}). "
                                f"Type the RA/Dec instead, or try again later.{_did_you_mean(clean)}")


# ---------------------------------------------------------------- spectrum

AID = Path(..., pattern=r"^[0-9a-f]{16}$")


# Solid angle of one pixel in steradians, from the epoch's own coordinate system.
def _sr_per_pixel(ep) -> float:
    # Pixel solid angle from the epoch's own WCS: MJy/sr x sr = MJy.
    area = ep.wcs.proj_plane_pixel_area()
    return float(u.Quantity(area, u.deg ** 2).to_value(u.sr))


# Rounds to significant digits, with None for a missing or non-finite value.
def _num(x, nd: int = 6):
    # JSON-safe numbers: NaN/inf become null, others keep nd significant digits.
    if x is None:
        return None
    x = float(x)
    return float(f"{x:.{nd}g}") if math.isfinite(x) else None


@router.get("/spectrum/{aid}")
def spectrum(aid: str = AID) -> dict:
    """Per-epoch aperture photometry on each epoch's own pixels.

    Every point is ONE exposure: nothing is stacked or co-added. Rejected epochs
    are listed with their reasons but get no flux, as in the comparison itself.
    """
    api = _api()
    r = api._get(aid)
    if "_explore_spectrum" in r:
        return r["_explore_spectrum"]
    prov = {e["obs_id"]: e.get("provenance", {}) for e in r.get("epochs", [])}
    points = []
    # A display-only stored target (every epoch rejected) is never photometered: its pixels are saturated or missing, and the page says so instead of a number.
    no_photometry = bool(r.get("_display_only_reason"))
    for ep in r["_epochs"]:
        ph = ({"flux": math.nan, "flux_err": math.nan, "sky": math.nan, "n_pix": 0} if no_photometry
              else compare.photometry(ep.image, ep.variance, ep.bad, ep.x, ep.y))
        sr = _sr_per_pixel(ep)
        ok = ep.usable and math.isfinite(ph["flux"])
        obs = prov.get(ep.obs_id, {}).get("obs", {})
        points.append({
            "obs_id": ep.obs_id, "detector": f"SPHEREx-D{ep.detector}", "mjd": _num(ep.mjd, 10),
            "date_obs": ep.date_obs, "wavelength_um": _num(ep.wavelength_um),
            "bandwidth_um": _num(ep.bandwidth_um), "wavelength_source": ep.wavelength_source,
            "usable": ep.usable, "measured": ok,
            "reasons": [i.code for i in ep.issues if i.severity == "reject"],
            "flux": _num(ph["flux"]) if ok else None, "flux_err": _num(ph["flux_err"]) if ok else None,
            "sky": _num(ph["sky"]) if ok else None, "n_pix": ph["n_pix"],
            "sr_per_pixel": _num(sr),
            "flux_mjy": _num(ph["flux"] * sr * 1e9) if ok else None,
            "flux_err_mjy": _num(ph["flux_err"] * sr * 1e9) if ok else None,
            "release": obs.get("release"), "doi": obs.get("doi"),
        })
    out = {
        "analysis_id": aid, "detector": r["detector"], "ra": r["ra"], "dec": r["dec"],
        "points": points,
        "units": {
            "native": "MJy/sr summed over the aperture pixels (zodiacal model and local sky removed)",
            "converted": "mJy inside the aperture: native value x pixel solid angle from each epoch's WCS. "
                         "No aperture correction, so this is NOT the star's total flux density.",
        },
        "aperture_radius_px": quality.APERTURE_PX,
        "sky_annulus_px": [compare.SKY_INNER, compare.SKY_OUTER],
        "max_dlambda_fraction": compare.MAX_DLAMBDA_FRACTION,
        "comparisons": [{"a": c["a"], "b": c["b"]} for c in r.get("comparisons", [])],
        "refused_pairs": r.get("refused_pairs", {}),
        "coadded": False,
    }
    if r.get("_display_only_reason"):
        # Display-only stored target: no point is measured (every epoch is rejected above); we say why in words, next to the empty points.
        out["measurement_disabled"] = r["_display_only_reason"]
    r["_explore_spectrum"] = out  # "_" keys never reach the evidence file
    return out


# ---------------------------------------------------------------- compatibility

@router.get("/compat/{aid}/{ref}")
def compat(aid: str = AID, ref: str = Path(..., pattern=r"^[A-Za-z0-9_.\-]{1,80}$")) -> dict:
    """Can epoch `ref` be compared with each other epoch of the analysis?

    This is compare.compatibility() itself (same detector, wavelength within the
    allowed fraction of a channel, no rejected flags), so the page never has its own copy
    of the rule. For every other epoch we return the verdict, the reasons, the
    wavelength shift against the limit, and the pair id when the analysis holds that
    measured pair (None when it was compatible by these rules but no measurement exists).
    """
    api = _api()
    r = api._get(aid)
    eps = r["_epochs"]
    a = next((e for e in eps if e.obs_id == ref), None)
    if a is None:
        raise HTTPException(404, "No such epoch in this analysis.")
    pairs = r["comparisons"] + r["null_tests"]
    pair_ids = {frozenset((c["a"], c["b"])): i for i, c in enumerate(pairs)}
    out = []
    for b in eps:
        if b.obs_id == a.obs_id:
            continue
        v = compare.compatibility(a, b)
        out.append({
            "obs_id": b.obs_id, "date_obs": b.date_obs, "mjd": _num(b.mjd, 10),
            "detector": f"SPHEREx-D{b.detector}", "wavelength_um": _num(b.wavelength_um),
            "bandwidth_um": _num(b.bandwidth_um), "usable": b.usable,
            "comparable": v.comparable, "kind": v.kind, "reasons": v.reasons, "codes": v.codes,
            "dlambda_um": _num(abs(a.wavelength_um - b.wavelength_um)),
            "limit_um": _num(compare.MAX_DLAMBDA_FRACTION * min(a.bandwidth_um, b.bandwidth_um)),
            "pair_id": pair_ids.get(frozenset((a.obs_id, b.obs_id))),
        })
    return {"analysis_id": aid, "ref": ref, "others": out,
            "max_dlambda_fraction": compare.MAX_DLAMBDA_FRACTION}


# Response shape for one epoch in the trust map.
class TrustEpoch(BaseModel):
    obs_id: str
    date_obs: str
    mjd: float | None
    wavelength_um: float | None
    usable: bool


# Response shape for one cell of the trust map: a pair of epochs and why it can or cannot be compared.
class TrustCell(BaseModel):
    i: int
    j: int
    kind: str
    codes: list[str]
    reasons: list[str]


# Response shape for the trust map of an analysis.
class TrustMap(BaseModel):
    analysis_id: str
    n_epochs: int
    counts: dict[str, int]
    epochs: list[TrustEpoch]
    cells: list[TrustCell]


@router.get("/trust_map/{aid}", response_model=TrustMap)
def trust_map(aid: str = AID) -> dict:
    """Every pair of epochs of the analysis, classified by compare.compatibility() itself (the rule is not copied).

    kind is "comparison" (compatible, measured), "null_test" (same visit, measured), "refused" (the rule says no: codes and reasons follow) or
    "not_measured" (the rule says yes but the analysis holds no measurement of that pair, for example because the pixels could not be aligned).
    Display data only; the epochs are in time order, and cell (i, j) with i < j is the pair of epochs i and j.
    """
    api = _api()
    r = api._get(aid)
    eps = sorted(r["_epochs"], key=lambda e: e.mjd)
    measured = {frozenset((c["a"], c["b"])): "null_test" if c in r["null_tests"] else "comparison" for c in r["comparisons"] + r["null_tests"]}
    cells = []
    for i in range(len(eps)):
        for j in range(i + 1, len(eps)):
            a, b = eps[i], eps[j]
            v = compare.compatibility(a, b)
            m = measured.get(frozenset((a.obs_id, b.obs_id)))
            kind = m if (v.comparable and m) else ("not_measured" if v.comparable else "refused")
            cells.append({"i": i, "j": j, "kind": kind, "codes": list(v.codes), "reasons": list(v.reasons)})
    counts: dict[str, int] = {}
    for c in cells:
        counts[c["kind"]] = counts.get(c["kind"], 0) + 1
    return {"analysis_id": aid, "n_epochs": len(eps), "counts": counts,
            "epochs": [{"obs_id": e.obs_id, "date_obs": e.date_obs, "mjd": _num(e.mjd, 10), "wavelength_um": _num(e.wavelength_um), "usable": e.usable} for e in eps],
            "cells": cells}


# ---------------------------------------------------------------- native pixels

# Applies _num to every cell of a 2-D array.
def _grid(a, nd: int = 5) -> list:
    return [[_num(v, nd) for v in row] for row in np.asarray(a, dtype=float)]


# Mean pixel scale of an epoch in arcseconds.
def _scale_arcsec(ep) -> float:
    s = ep.wcs.proj_plane_pixel_scales()
    vals = [float(getattr(v, "value", v)) for v in s]
    return float(np.mean(vals)) * 3600


# Basic facts about an epoch for the page.
def _epoch_meta(r: dict, ep) -> dict:
    prov = next((e.get("provenance", {}) for e in r.get("epochs", []) if e["obs_id"] == ep.obs_id), {})
    obs = prov.get("obs", {})
    return {"obs_id": ep.obs_id, "date_obs": ep.date_obs, "mjd": _num(ep.mjd, 10),
            "detector": f"SPHEREx-D{ep.detector}", "wavelength_um": _num(ep.wavelength_um),
            "bandwidth_um": _num(ep.bandwidth_um), "usable": ep.usable,
            "release": obs.get("release"), "doi": obs.get("doi"),
            "cutout_sha256": prov.get("cutout", {}).get("sha256")}


# Where the target sits in an epoch and the sizes the page draws.
def _geometry(ep) -> dict:
    return {"x": _num(ep.x), "y": _num(ep.y), "aperture_radius_px": quality.APERTURE_PX,
            "sky_annulus_px": [compare.SKY_INNER, compare.SKY_OUTER],
            "pixel_arcsec": _num(_scale_arcsec(ep), 4), "origin": "lower"}


@router.get("/pixels/{aid}/epoch/{obs_id}")
def epoch_pixels(aid: str = AID, obs_id: str = Path(..., pattern=r"^[A-Za-z0-9_.\-]{1,80}$")) -> dict:
    """One epoch's native pixels (MJy/sr, zodiacal model removed) and its mask."""
    api = _api()
    r = api._get(aid)
    ep = next((e for e in r["_epochs"] if e.obs_id == obs_id), None)
    if ep is None:
        raise HTTPException(404, "No such epoch in this analysis.")
    img = np.where(np.isfinite(ep.image), ep.image, np.nan)
    return {"kind": "epoch", "unit": "MJy/sr", "shape": list(img.shape),
            "image": _grid(img), "masked": (ep.bad | ~np.isfinite(ep.image)).astype(int).tolist(),
            **_geometry(ep), "meta": _epoch_meta(r, ep)}


@router.get("/frame_geometry/{aid}")
def frame_geometry_of(aid: str = AID) -> dict:
    """For every epoch of the analysis: where north and east point in its pixel grid and the arcsec per pixel (compass and scale bar of the player; display only, see hipparchus/frame_geometry.py)."""
    from hipparchus import frame_geometry
    api = _api()
    r = api._get(aid)
    return {"epochs": {e.obs_id: g for e in r["_epochs"] if (g := frame_geometry.frame_geometry(e.wcs, e.x, e.y, e.image.shape)) is not None}}


@router.get("/pixels/{aid}/epoch/{obs_id}/overlays", response_model=overlays.EpochOverlays)
def epoch_overlays(aid: str = AID, obs_id: str = Path(..., pattern=r"^[A-Za-z0-9_.\-]{1,80}$")) -> overlays.EpochOverlays:
    """Display data of the two optional overlays of the pixel viewer (see hipparchus/overlays.py): the stored variance as a 1σ map and one run-length mask per flag plane. Read-only; nothing is measured."""
    api = _api()
    r = api._get(aid)
    ep = next((e for e in r["_epochs"] if e.obs_id == obs_id), None)
    if ep is None:
        raise HTTPException(404, "No such epoch in this analysis.")
    return overlays.build(aid, r, ep)


@router.get("/pixels/{aid}/epoch/{obs_id}/gaia")
def epoch_gaia(aid: str = AID, obs_id: str = Path(..., pattern=r"^[A-Za-z0-9_.\-]{1,80}$")) -> dict:
    """Gaia DR3 sources inside this frame, each moved to the frame's date (display only; see hipparchus/gaia_frame.py). status "unavailable" when Gaia cannot be queried."""
    api = _api()
    r = api._get(aid)
    ep = next((e for e in r["_epochs"] if e.obs_id == obs_id), None)
    if ep is None:
        raise HTTPException(404, "No such epoch in this analysis.")
    return gaia_frame.build(ep)


@router.get("/pixels/{aid}/epoch/{obs_id}/catwise")
def epoch_catwise(aid: str = AID, obs_id: str = Path(..., pattern=r"^[A-Za-z0-9_.\-]{1,80}$")) -> dict:
    """CatWISE2020 sources inside this frame, each moved to the frame's date (display only; see hipparchus/catwise_frame.py). status "unavailable" when IRSA cannot be queried."""
    api = _api()
    r = api._get(aid)
    ep = next((e for e in r["_epochs"] if e.obs_id == obs_id), None)
    if ep is None:
        raise HTTPException(404, "No such epoch in this analysis.")
    return catwise_frame.build(ep)


_EXAMPLE_KEY = ("stored_example", "kleopatra")
_EXAMPLE_LOCK = threading.Lock()


@router.get("/mover_example/analysis")
def mover_example_analysis() -> dict:
    """The ordinary analysis of the seven stored frames of the known-asteroid example, built only from the stored cutouts and the stored listing.

    It never queries the archive and never downloads, in any server mode, and it is stored under its own key, so a live analysis at the same position is never
    served for it (and it is never served for one). 503 "example_unavailable" says plainly when a stored cutout is missing; the page then changes nothing."""
    api = _api()
    missing = mover_example.missing_cutouts()
    if missing:
        raise CodedHTTPException(503, "example_unavailable", f"The stored example is not available on this server: {len(missing)} of its stored cutouts are missing, so it was not opened and nothing was downloaded.")
    with _EXAMPLE_LOCK:
        with api._LOCK:
            hit = next((i for i in reversed(api._RESULTS.values()) if i.get("request") == _EXAMPLE_KEY and i["expires_at"] > time.monotonic()), None)
        if hit is not None:
            return hit["public"]
        d = mover_example.definition()
        r = api.analyze(d["ra"], d["dec"], d["detector"], None, size=d["size_deg"], query_archive=mover_example.stored_listing,
                        fetch_cutout=mover_example.stored_cutout, all_if_cached=True)
        if len(r["_epochs"]) != len(d["exposures"]) or r["failed_downloads"]:
            raise CodedHTTPException(503, "example_unavailable", "The stored example could not be read completely on this server, so it was not opened.")
        r["stored_example"] = {"name": d["object"], "kind": d["kind"]}
        aid = api._finish_analysis(r, d["size_deg"], aid=api.stable_aid("stored_example", _EXAMPLE_KEY, *sorted(e["obs_id"] for e in d["exposures"])))
        pub = api._public(r)
        with api._LOCK:
            api._RESULTS[aid] = {"request": _EXAMPLE_KEY, "full": r, "public": pub, "expires_at": time.monotonic() + api._COMPLETE_TTL}
            if len(api._RESULTS) > api._LOCAL_RESULT_LIMIT:
                api._RESULTS.pop(next(iter(api._RESULTS)))
        return pub


_STORED_PRESET_LOCK = threading.Lock()


@router.get("/stored_preset/{target_id}/analysis", summary="The stored result of one star",
            description="The analysis of a preset star built only from the stored listing and stored cutouts of this server (method version pair-photometry-v1); no live run and no archive query. The three presets are rw_aur, barnard and wise0855.",
            responses={200: {"description": "The analysis (the start of the answer for barnard is shown).", "content": {"application/json": {"example": {"detector": "SPHEREx-D6", "n_epochs": 58, "n_usable": 0, "stored_result": {"id": "barnard", "name": "Barnard's Star"}, "comparisons": []}}}}})
def stored_preset_analysis(target_id: str = Path(..., pattern=r"^[a-z0-9_]{1,40}$")) -> dict:
    """The analysis of one of the three preset stars built ONLY from what this server stores: its stored listing and its stored cutouts.

    Nothing is requested from the archive and nothing is downloaded, in any server mode, so the page can offer it next to a live run of the same star and say
    truthfully that it is a stored result. It is stored under its own key, so it is never mixed with a live analysis. 404: not a preset; 503 "stored_unavailable":
    a stored cutout is missing (the page then changes nothing)."""
    api = _api()
    t = next((x for x in api.TARGETS if x["id"] == target_id), None)
    if t is None:
        raise HTTPException(404, "No such stored preset.")
    names = cutouts.preset_cutout_files([t])
    if not names or not all((cutouts.CACHE_DIR / n).is_file() for n in names):
        raise CodedHTTPException(503, "stored_unavailable", f"The stored result of {t['name']} is not available on this server: some of its stored cutouts are missing, so it was not opened and nothing was downloaded.")
    key = ("stored_preset", target_id)

    # Reads the stored observation list of a position from the manifest folders.
    def listing(ra: float, dec: float) -> dict:
        for directory in (archive.MANIFEST_DIR, archive.RUNTIME_MANIFEST_DIR):
            try:
                m = json.loads(archive._manifest_path(ra, dec, directory).read_text())
            except (OSError, ValueError):
                continue
            if isinstance(m, dict) and isinstance(m.get("observations"), list):
                return {**m, "archive_status": "cached", "errors": ["stored result: the listing is read from the stored manifest, IRSA is not queried"]}
        raise FileNotFoundError("no stored listing")

    with _STORED_PRESET_LOCK:
        with api._LOCK:
            hit = next((i for i in reversed(api._RESULTS.values()) if i.get("request") == key and i["expires_at"] > time.monotonic()), None)
        if hit is not None:
            return hit["public"]
        try:
            r = api.analyze(t["ra"], t["dec"], t["detector"], None, query_archive=listing,
                            fetch_cutout=lambda url, ra, dec, size=cutouts.DEFAULT_SIZE_DEG: cutouts.fetch(url, ra, dec, size, offline=True), all_if_cached=True)
        except FileNotFoundError:
            raise CodedHTTPException(503, "stored_unavailable", f"The stored result of {t['name']} is not available on this server, so it was not opened.") from None
        if not r["_epochs"] or r["failed_downloads"]:
            raise CodedHTTPException(503, "stored_unavailable", f"The stored result of {t['name']} could not be read completely on this server, so it was not opened.")
        r["stored_result"] = {"id": t["id"], "name": t["name"]}
        aid = api._finish_analysis(r, cutouts.DEFAULT_SIZE_DEG, aid=api.stable_aid("stored_preset", target_id, *[f"{n}:{(cutouts.CACHE_DIR / n).stat().st_size}" for n in sorted(names)]))
        pub = api._public(r)
        with api._LOCK:
            api._RESULTS[aid] = {"request": key, "full": r, "public": pub, "expires_at": time.monotonic() + api._COMPLETE_TTL}
            if len(api._RESULTS) > api._LOCAL_RESULT_LIMIT:
                api._RESULTS.pop(next(iter(api._RESULTS)))
        return pub


# Response shape for one input file of a reproduction.
class ReproduceInput(BaseModel):
    file: str
    sha256: str
    bytes: int


class ReproduceCard(BaseModel):
    """The shape of the reproduce card (hipparchus/repro_card.py)."""
    id: str
    name: str
    method_version: str
    repo_commit: str | None = None
    inputs: list[ReproduceInput]
    commands: list[str]


@router.get("/stored_preset/{target_id}/reproduce", response_model=ReproduceCard, summary="How to reproduce a stored result",
            description="The method version (pair-photometry-v1), the repository commit when the server knows it, the SHA-256 of every stored input file and the commands to repeat the result.",
            responses={200: {"description": "The reproduction card (the start of the answer for barnard is shown).", "content": {"application/json": {"example": {"id": "barnard", "name": "Barnard's Star", "method_version": "pair-photometry-v1", "repo_commit": None,
                                                                                                                                                         "inputs": [{"file": "0104dc97cb842146909654c7.fits", "bytes": 3962880, "sha256": "7af02021da8ae40fd7c53dcdb2079e25a5b7e95bac3b36714a5f32f48039fe93"}], "commands": ["./reproduce.sh"]}}}}})
def stored_preset_reproduce(target_id: str = Path(..., pattern=r"^[a-z0-9_]{1,40}$")) -> dict:
    """What is needed to repeat one stored result: method version, repository commit (null when this server does not know it), the SHA-256 of each stored input file and the README's commands. Read-only."""
    from hipparchus import repro_card
    t = next((x for x in _api().TARGETS if x["id"] == target_id), None)
    if t is None:
        raise HTTPException(404, "No such stored preset.")
    card = repro_card.build(t)
    if not card["inputs"]:
        raise CodedHTTPException(503, "stored_unavailable", f"The stored files of {t['name']} are not available on this server.")
    return card


@router.get("/mover_example")
def mover_example_answer() -> dict:
    """The stored example of the moving-object search: the known asteroid (216) Kleopatra in seven stored cutouts (EXPERIMENTAL; hipparchus/mover_example.py). Read-only and offline."""
    return mover_example.cached()


@router.get("/movers/{aid}")
def movers(aid: str = AID) -> dict:
    """The moving-object search of the loaded frames (EXPERIMENTAL; see hipparchus/mover_search.py). Display only: it reuses the validated track finder and changes no verdict. The answer is kept per analysis."""
    api = _api()
    r = api._get(aid)
    return mover_search.cached(aid, r["_epochs"])


@router.get("/neossat")
def neossat_lookup(ra: float = Query(..., ge=0.0, lt=360.0), dec: float = Query(..., ge=-90.0, le=90.0)) -> dict:
    """NEOSSat observations (CADC archive, metadata only) that cover a position. status "unavailable" when CADC cannot be queried; see hipparchus/neossat.py."""
    return neossat.lookup(ra, dec)


@router.get("/pixels/{aid}/pair/{pid}")
def pair_pixels(aid: str = AID, pid: int = Path(..., ge=0, le=100_000)) -> dict:
    """A pair on epoch a's grid: a, b (reprojected), difference and significance."""
    api = _api()
    r = api._get(aid)
    pairs = r["comparisons"] + r["null_tests"]
    if pid >= len(pairs):
        raise HTTPException(404, "No such pair.")
    c = pairs[pid]
    arr = c["_arrays"]
    ep_a = next(e for e in r["_epochs"] if e.obs_id == c["a"])
    ep_b = next(e for e in r["_epochs"] if e.obs_id == c["b"])
    return {"kind": "pair", "unit": "MJy/sr", "shape": list(arr["a"].shape),
            "a": _grid(arr["a"]), "b": _grid(arr["b"]), "diff": _grid(arr["diff"]), "z": _grid(arr["z"], 4),
            "masked": arr["bad"].astype(int).tolist(),
            **_geometry(ep_a),
            "meta_a": _epoch_meta(r, ep_a), "meta_b": _epoch_meta(r, ep_b),
            "significance": _num(c.get("significance")), "dt_days": _num(c.get("dt_days")),
            "note": "b is resampled onto a's pixel grid (bilinear) before subtracting; the masked "
                    "layer is the union of both epochs' flags and pixels outside b's footprint."}


@router.get("/cached")
def analysis_cached(ra: float = Query(..., ge=0.0, lt=360.0), dec: float = Query(..., ge=-90.0, le=90.0), detector: str = Query(...),
                    fov_arcmin: str | None = Query(None)) -> dict:
    """Is this exact analysis already answered without a new archive request? (fix round M10: a shared link restores its result only when it is free)

    True for a stored preset at the default field (its cutouts are all in the cache) or when the same position, detector and field is still in memory.
    Display aid only: it computes nothing and requests nothing from the archive."""
    import time
    api = _api()
    choice = api._fov(fov_arcmin)
    stored = bool(choice.is_default and api._stored_preset(ra, dec, detector))
    with api._LOCK:
        now = time.monotonic()
        memory = any(
            isinstance(it.get("request"), tuple) and it["request"][:3] == (ra, dec, detector) and (len(it["request"]) == 5) == choice.is_default
            and (choice.is_default or it["request"][5] == choice.arcmin) and it["expires_at"] > now
            for it in api._RESULTS.values())
    return {"cached": stored or memory, "stored_preset": stored}
