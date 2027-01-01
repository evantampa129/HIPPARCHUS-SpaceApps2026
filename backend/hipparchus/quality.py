"""Load one SPHEREx cutout and decide whether it can be used for a measurement.

Pipeline stage: VERIFY (quality gate before any comparison).
Inputs : a cutout FITS file (IMAGE, FLAGS, VARIANCE, ZODI HDUs), the target RA/Dec.
Outputs: an Epoch (image, variance, flags, target pixel, wavelength, time) and a
         list of Issue records (blocking errors or warnings). An epoch with a
         blocking Issue is refused rather than silently measured.
"""

from __future__ import annotations

import os
import warnings
from dataclasses import dataclass, field

import numpy as np
from astropy import log
from astropy.io import fits
from astropy.wcs import WCS, FITSFixedWarning

from hipparchus import spectral_cal

# Reading the spectral WCS makes astropy log a long INFO note: the SIP keywords
# would be applied to WCS(key="W"). That note is the cause of the legacy "wcs"
# wavelength offset (see WAVELENGTH_SOURCES); the other sources switch SIP off,
# so the note no longer applies. In a web service it would only flood the log.
log.setLevel("WARNING")

# Flag planes that make a pixel unusable for photometry or differencing. We
# read the names from each file's own FLAGS header (MSKNnnnn/MSKMnnnn), so if a
# future pipeline version renumbers the bits, we still select the right ones.
# Planes we leave out on purpose:
#   SOURCE      marks pixels on a known catalogued source. Our target IS a source,
#               so rejecting these would reject every measurement.
#   FULLSAMPLE  only says the full readout history exists.
#   DICHROIC    lower throughput near the dichroic edge. That is a calibration
#               effect, so we report it as a warning, not a hard rejection.
#   PHANMISS    phantom correction not applied; also a warning (see WARN_PLANES).
BAD_PLANES = {
    "TRANSIENT", "OVERFLOW", "SUR_ERROR", "NONFUNC", "MISSING_DATA", "HOT", "COLD",
    "NONLINEAR", "PERSIST", "OUTLIER", "CROSSTALK", "GHOST", "GHOST_FPA",
    "GHOST_EXT", "STREAK", "BLOOM", "SNOWBALL", "HALO",
}
WARN_PLANES = {"DICHROIC", "PHANMISS"}

# Radius (pixels) of the region around the target that must be clean. SPHEREx
# PSFs have a FWHM of about 1.5 pixels, so a 2-pixel radius contains most of
# the light of a point source.
APERTURE_PX = 2.0

# Where the wavelength and bandwidth at the target come from.
#   "wcs"        astropy WCS(key="W") as first published. Astropy attaches the
#                celestial SIP polynomial (A_*/B_* keywords carry no alternate
#                letter) to the W lookup table and evaluates it around CRPIXjW,
#                so the table is read 3-70 px away from the target: up to 18 nm
#                on D6. We keep it bit for bit so the published numbers reproduce.
#   "wcs_nosip"  the same WCS-WAVE table with SIP switched off, as the IRSA
#                SPHEREx tutorial does (spectral_wcs.sip = None). Equals the
#                documented 4-point bilinear read to 1e-12 nm; within ~1-2 nm of CWAVE.
#   "cwave"      CWAVE/CBAND maps of the Spectral WCS calibration product at the
#                star's parent pixel: what IRSA recommends for science. Falls back
#                to "wcs_nosip" (with a warning issue) if the map is not on disk.
# We keep "wcs" as the default until the lead decides to switch; see
# scripts/reproduce_wavecal.py and submission/evidence/wavecal_check.json.
WAVELENGTH_SOURCES = ("wcs", "wcs_nosip", "cwave")
DEFAULT_WAVELENGTH_SOURCE = os.environ.get("HIPPARCHUS_WAVELENGTH_SOURCE", "wcs")
if DEFAULT_WAVELENGTH_SOURCE not in WAVELENGTH_SOURCES:
    raise ValueError(f"HIPPARCHUS_WAVELENGTH_SOURCE must be one of {WAVELENGTH_SOURCES}")


@dataclass
class Issue:
    code: str       # short machine-readable reason, e.g. "flagged_pixels"
    severity: str   # "reject" stops the comparison, "warn" is shown but allowed
    message: str    # one sentence a person can read


@dataclass
class Epoch:
    """One cutout, reduced to what the comparison needs."""

    obs_id: str
    detector: int
    mjd: float               # mid-exposure time (MJD-AVG from the header)
    date_obs: str
    image: np.ndarray        # surface brightness with the zodiacal model removed, MJy/sr
    variance: np.ndarray     # MJy^2/sr^2
    bad: np.ndarray          # True where a BAD_PLANES flag is set
    wcs: WCS                 # celestial WCS (RA/Dec <-> pixel)
    x: float                 # target position in pixels (0-based)
    y: float
    wavelength_um: float     # wavelength at the target pixel
    bandwidth_um: float      # spectral width of that pixel
    psf_fwhm_arcsec: float
    flag_counts: dict = field(default_factory=dict)
    issues: list[Issue] = field(default_factory=list)
    wavelength_source: str = "wcs"   # what actually gave wavelength_um (see WAVELENGTH_SOURCES)

    @property
    def usable(self) -> bool:
        return not any(i.severity == "reject" for i in self.issues)


def plane_bits(header) -> dict[str, int]:
    """{flag-plane name: bit value} read from the FLAGS extension header (the cards MSKNnnnn, MSKMnnnn).

    The names and bit values come from the file itself, so a different pipeline version gives different planes. A name
    without a bit value is skipped. This is the public form of the helper that scripts, tests and the candidate API
    already used under its private name.
    """
    # We build {plane name: bit value} from the header, e.g. {"HOT": 1024, ...}.
    out = {}
    for key in header:
        if key.startswith("MSKN"):
            n = key[4:]
            bit = header.get(f"MSKM{n}")
            if bit is not None:
                out[str(header[key]).strip()] = int(bit)
    return out


_plane_masks = plane_bits   # the old private name stays valid: it is used throughout the scripts and tests


# Extensions the checks below cannot work without. We refuse a file that lacks
# one and name it, instead of failing later with an unclear KeyError.
REQUIRED_HDUS = ("IMAGE", "FLAGS", "VARIANCE", "ZODI")


def target_pixel(wcs: WCS, ra: float, dec: float) -> tuple[float, float]:
    """Pixel position of (ra, dec). We take RA modulo 360, so a target at
    RA 359.999 and an image centred at RA 0.001 still line up."""
    x, y = wcs.world_to_pixel_values(ra % 360.0, dec)
    return float(x), float(y)


def pixel_area_arcsec2(wcs, x: float, y: float) -> float:
    """Sky area of one pixel at (x, y) from the full WCS (SIP included), by central differences."""
    pts = np.array([[x - .5, y], [x + .5, y], [x, y - .5], [x, y + .5]])
    ra, dec = wcs.pixel_to_world_values(pts[:, 0], pts[:, 1])
    c = np.cos(np.radians(dec.mean()))
    # We unwrap RA so a field at RA 0/360 does not produce a 360-degree step.
    ra = np.degrees(np.unwrap(np.radians(ra)))
    jx = np.array([(ra[1] - ra[0]) * c, dec[1] - dec[0]])
    jy = np.array([(ra[3] - ra[2]) * c, dec[3] - dec[2]])
    return float(abs(jx[0] * jy[1] - jx[1] * jy[0]) * 3600 ** 2)


def wavelength_at(h: fits.HDUList, x: float, y: float, source: str) -> tuple[float, float, str, str | None]:
    """(wavelength, bandwidth, source used, note) at cutout pixel (x, y), 0-based."""
    if source == "wcs":
        # Legacy: SIP is applied to the lookup (see WAVELENGTH_SOURCES). We leave it that way on purpose.
        wave = WCS(h["IMAGE"].header, fobj=h, key="W")
        lam, dlam = (float(v) for v in wave.pixel_to_world_values(x, y))
        return lam, dlam, "wcs", None
    if source == "wcs_nosip":
        wave = WCS(h["IMAGE"].header, fobj=h, key="W")
        wave.sip = None   # SIP belongs to the celestial WCS only
        lam, dlam = (float(v) for v in wave.pixel_to_world_values(x, y))
        return lam, dlam, "wcs_nosip", None
    if source == "cwave":
        r = spectral_cal.at_target(h, x, y)
        if r["source"] == "cwave/cband":
            return r["wavelength_um"], r["bandwidth_um"], "cwave", None
        # at_target's fallback is the bilinear table read, which equals wcs_nosip.
        return r["wavelength_um"], r["bandwidth_um"], "wcs_nosip", r.get("note")
    raise ValueError(f"wavelength source must be one of {WAVELENGTH_SOURCES}, not {source!r}")


def load(path: str, obs_id: str, ra: float, dec: float, wavelength_source: str | None = None) -> Epoch:
    source = wavelength_source or DEFAULT_WAVELENGTH_SOURCE
    if source not in WAVELENGTH_SOURCES:
        raise ValueError(f"wavelength source must be one of {WAVELENGTH_SOURCES}, not {source!r}")
    with warnings.catch_warnings(), fits.open(path) as h:
        missing = [n for n in REQUIRED_HDUS if n not in h]
        if missing:
            raise ValueError(f"{obs_id}: FITS file lacks the {', '.join(missing)} extension(s)")
        # The headers carry SIP keywords without an alternate letter. They belong
        # to the celestial WCS (CTYPE ...-TAN-SIP), but astropy also attaches them
        # to WCS(key="W"); the "wcs" source keeps that for reproducibility, the
        # other sources do not (see WAVELENGTH_SOURCES and reproduce_wavecal.py).
        warnings.simplefilter("ignore", FITSFixedWarning)

        hdr = h["IMAGE"].header
        # The archive images still contain the zodiacal light (sunlight scattered
        # by interplanetary dust). It changes with the time of year, so two
        # epochs would differ even for a constant star. We remove the pipeline's
        # ZODI model before any comparison to avoid that false "variability".
        image = h["IMAGE"].data.astype(float) - h["ZODI"].data.astype(float)
        variance = h["VARIANCE"].data.astype(float)
        flags = h["FLAGS"].data.astype(np.int64)

        planes = _plane_masks(h["FLAGS"].header)
        bad_bits = sum(b for name, b in planes.items() if name in BAD_PLANES)
        warn_bits = sum(b for name, b in planes.items() if name in WARN_PLANES)

        wcs = WCS(hdr)  # celestial WCS (RA---TAN-SIP / DEC--TAN-SIP)
        x, y = target_pixel(wcs, ra, dec)

        # SPHEREx uses linear variable filters: the wavelength changes across the
        # detector, so we read it AT the target (how: see WAVELENGTH_SOURCES).
        lam, dlam, used, note = wavelength_at(h, x, y, source)

        ep = Epoch(
            obs_id=obs_id,
            detector=int(hdr.get("DETECTOR", 0)),
            mjd=float(hdr["MJD-AVG"]),
            date_obs=str(hdr["DATE-OBS"]),
            image=image,
            variance=variance,
            bad=(flags & bad_bits) != 0,
            wcs=wcs,
            x=x,
            y=y,
            wavelength_um=lam,
            bandwidth_um=dlam,
            psf_fwhm_arcsec=float(hdr.get("PSF_FWHM", np.nan)),
            wavelength_source=used,
        )
        ep.issues = check(ep, flags, planes, warn_bits)
        if used != source:
            ep.issues.append(Issue("wavelength_fallback", "warn",
                                   f"Calibrated wavelength map unavailable ({note}); used the WCS-WAVE table without SIP."))
        return ep


def check(ep: Epoch, flags: np.ndarray, planes: dict[str, int], warn_bits: int) -> list[Issue]:
    """Return every reason this epoch should not, or should only cautiously, be used."""
    issues: list[Issue] = []
    ny, nx = ep.image.shape
    r = APERTURE_PX

    # 1. The target must sit inside the cutout with room for the aperture.
    #    Near a detector edge the server returns a smaller, off-centre cutout.
    if not (r <= ep.x <= nx - 1 - r and r <= ep.y <= ny - 1 - r):
        issues.append(Issue("off_edge", "reject",
                            f"Target falls at pixel ({ep.x:.1f}, {ep.y:.1f}), too close to the edge of a {nx}x{ny} cutout."))
        return issues  # the remaining checks need the aperture to exist

    yy, xx = np.mgrid[0:ny, 0:nx]
    ap = (xx - ep.x) ** 2 + (yy - ep.y) ** 2 <= r ** 2

    # 2. No unusable pixels inside the aperture. We name the flags, so the reason
    #    shown to the user is specific ("SATURATED", "PERSIST", ...).
    hit = {name: int(np.count_nonzero(ap & ((flags & bit) != 0)))
           for name, bit in planes.items() if name in BAD_PLANES}
    hit = {k: v for k, v in hit.items() if v}
    ep.flag_counts = hit
    if hit:
        names = ", ".join(f"{k} ({v} px)" for k, v in sorted(hit.items()))
        issues.append(Issue("flagged_pixels", "reject", f"Pixels on the target are flagged: {names}."))

    if np.any(ap & ((flags & warn_bits) != 0)):
        issues.append(Issue("calibration_warning", "warn",
                            "Some target pixels carry a calibration warning (DICHROIC or PHANMISS)."))

    # 3. Values must be finite, and the variance strictly positive. A zero or
    #    NaN variance would make the significance of any change meaningless.
    if not np.all(np.isfinite(ep.image[ap])):
        issues.append(Issue("nan_pixels", "reject", "The image has missing (NaN) values on the target."))
    v = ep.variance[ap]
    if not np.all(np.isfinite(v)) or np.any(v <= 0):
        issues.append(Issue("bad_variance", "reject", "The variance on the target is missing, zero or negative."))

    # 4. The wavelength lookup must have returned something physical. SPHEREx
    #    covers roughly 0.75 to 5.0 microns.
    if not (0.7 <= ep.wavelength_um <= 5.1) or not (ep.bandwidth_um > 0):
        issues.append(Issue("bad_wavelength", "reject",
                            f"The wavelength at the target ({ep.wavelength_um:.3f} um) is outside the SPHEREx range."))
    return issues
