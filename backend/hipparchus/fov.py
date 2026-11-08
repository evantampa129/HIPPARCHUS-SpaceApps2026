"""Field of view of the image series (official consideration P4): the accepted values, one parser for every layer, the wording of the refusals.

Pipeline stage: OBSERVE (request validation).
Inputs : a requested field of view in arcminutes.
Outputs: the accepted value, or the wording of the refusal, shared by every layer.


The cutout of the image series is a square of `fov_arcmin` arcminutes on a side. The default is 3 arcmin (cutouts.DEFAULT_SIZE_DEG = 0.05 deg), the size of
every stored cutout, listing and piece of evidence of this repository. A request without the parameter is exactly the request it always was.

Bounds, and why:
  * MIN 2 arcmin. The sky annulus of the photometry reaches 7 pixels from the target (compare.SKY_OUTER, 6.15 arcsec per pixel), so the half-width of
    the cutout must exceed 7 pixels (43 arcsec): 2 arcmin gives 9.8 pixels, 1 arcmin would leave the annulus outside the image and every pair would be
    refused for lack of sky (backend/tests/test_fov.py computes this from the constants).
  * MAX 12 arcmin (4x the default on a side, 16x the pixels: 117 x 117 pixels). It is a deliberate limit on the work and the transfer of ONE request:
    the number of pixels that are resampled, compared and sent to the browser grows with the square of the field, and the daily byte budget
    (budget.py) charges every real download. The hard stop for the bytes of a single file stays cutouts.MAX_BYTES (20 MiB). We have NOT measured the size of a
    real cutout at a non-default field (that needs a live archive request, which no test of this repository makes), so the bound is not derived from a
    measured size; see the report of this change.
  * STEP 0.1 arcmin. A cutout is stored under a key that formats its size in degrees with four decimals (cutouts._key). Rounding to a multiple of 0.1 arcmin
    keeps two different valid fields at different keys (a test checks every value), and a value finer than that is refused, not silently rounded.

No import from the rest of the package on purpose: the public guard checks the same text before anything is loaded.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

DEFAULT_FOV_ARCMIN = 3.0
MIN_FOV_ARCMIN = 2.0
MAX_FOV_ARCMIN = 12.0
STEP_ARCMIN = 0.1
MAX_TEXT = 16

# Plain decimal text only: float() would also take "1e1", "1_0", "nan", "inf" and unicode digits.
_NUMBER = re.compile(r"^[+-]?([0-9]{1,6}(\.[0-9]{0,9})?|\.[0-9]{1,9})$")


class FovError(ValueError):
    """A field of view we cannot use; the message is shown to the user as it is."""


# A field-of-view choice in arcminutes and the matching cutout size in degrees.
@dataclass(frozen=True)
class Fov:
    arcmin: float
    size_deg: float            # what cutouts.fetch gets as `size`; exactly cutouts.DEFAULT_SIZE_DEG for the default

    @property
    def is_default(self) -> bool:
        return self.arcmin == DEFAULT_FOV_ARCMIN

    @property
    def pixel_ratio(self) -> float:
        """How many times the pixels of the default cutout this field has (the transfer and the work grow with it; bytes are not claimed)."""
        return (self.arcmin / DEFAULT_FOV_ARCMIN) ** 2


DEFAULT = Fov(DEFAULT_FOV_ARCMIN, round(DEFAULT_FOV_ARCMIN / 60.0, 6))


def parse_fov(raw) -> Fov:
    """None (parameter absent) -> the default. Text or number of arcminutes -> a Fov, or FovError with a precise message."""
    if raw is None:
        return DEFAULT
    text = repr(float(raw)) if isinstance(raw, (int, float)) and not isinstance(raw, bool) else raw
    if not isinstance(text, str):
        raise FovError("fov_arcmin must be a number of arcminutes.")
    text = text.strip().replace(",", ".")
    if len(text) > MAX_TEXT or not _NUMBER.match(text):
        shown = text[:MAX_TEXT] + ("…" if len(text) > MAX_TEXT else "")
        raise FovError(f"fov_arcmin “{shown}” is not a number of arcminutes (for example 3 or 6.5).")
    x = float(text)
    if not math.isfinite(x) or not MIN_FOV_ARCMIN <= x <= MAX_FOV_ARCMIN:
        raise FovError(f"fov_arcmin {x:g} is outside the accepted range {MIN_FOV_ARCMIN:g} to {MAX_FOV_ARCMIN:g} arcmin.")
    steps = round(x / STEP_ARCMIN)
    if abs(x - steps * STEP_ARCMIN) > 1e-9:
        raise FovError(f"fov_arcmin {x:g} must be a multiple of {STEP_ARCMIN:g} arcmin.")
    arcmin = round(steps * STEP_ARCMIN, 1)
    return DEFAULT if arcmin == DEFAULT_FOV_ARCMIN else Fov(arcmin, round(arcmin / 60.0, 6))


def stored_only_message(fov: Fov, public: bool) -> str:
    """The explicit 'unavailable' answer of a server that cannot download: it states the field, why, and what is possible."""
    where = ("This public server is stored-only" if public else "This server runs offline (HIPPARCHUS_OFFLINE)")
    return (f"A field of view of {fov.arcmin:g} arcmin needs a live archive request. {where} and holds cutouts only for the default "
            f"{DEFAULT_FOV_ARCMIN:g} arcmin, so no analysis was started and nothing was downloaded. Use {DEFAULT_FOV_ARCMIN:g} arcmin, or run hipparchus "
            "locally with live archive access.")
