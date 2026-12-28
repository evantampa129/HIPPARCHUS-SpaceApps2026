"""Position helper and official-target coverage: read-only endpoints that compute from the typed text and the stored evidence only.

/position parses RA/Dec (decimal or sexagesimal, see hipparchus.coords), optionally moves the position to 2026.0 with an epoch and a proper
motion, and says whether a known target would fall outside the cutout. /official-targets lists the five official test targets and how well
this tool covers each. Neither route reads the network or starts any archive work, so both work in stored-only mode.
The existing /observations and /analyze are untouched: the page sends them the resolved decimal degrees.

Pipeline stage: OBSERVE (target position helper, read-only).
Inputs : typed RA/Dec text, optional epoch and proper motion.
Outputs: decimal degrees, position at 2026.0 and coverage of official targets.
"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from hipparchus import api_class, archive, coords, position, target_evidence
from hipparchus import fov as fovmod

router = APIRouter(tags=["position"])

# Every number we send is finite by construction; the model also refuses NaN/inf, so a bug becomes a server error and never invalid JSON.
Finite = Annotated[float, Field(allow_inf_nan=False)]


# Imports the api module on first use, because api includes this router.
def _api():
    # api.py includes this router, so we import it lazily (the same pattern as api_explore).
    from hipparchus import api
    return api


# Response shape for the position as typed.
class PositionInput(BaseModel):
    ra: Finite
    dec: Finite
    epoch: Finite | None
    pm_ra_masyr: Finite | None
    pm_dec_masyr: Finite | None


# Response shape for the proper-motion step from one epoch to another.
class Propagation(BaseModel):
    applied: bool
    from_epoch: Finite | None
    to_epoch: Finite
    shift_arcsec: Finite
    east_arcsec: Finite
    north_arcsec: Finite
    note: str


# Response shape for the size of the cutout in arcseconds.
class CutoutGeometry(BaseModel):
    size_arcsec: Finite
    half_width_arcsec: Finite


# Response shape for the nearest preset target.
class NearestTarget(BaseModel):
    id: str
    name: str
    separation_arcsec: Finite
    east_arcsec: Finite
    north_arcsec: Finite
    fraction_of_half_width: Finite
    ra: Finite
    dec: Finite


# Response shape for a preset the user might have meant.
class PresetSuggestion(BaseModel):
    id: str
    name: str
    ra: Finite
    dec: Finite
    separation_arcsec: Finite


# Response shape for one warning about a position.
class PositionWarning(BaseModel):
    code: str
    severity: Literal["warning", "caution", "info"]
    message: str
    target_id: str | None


# Response shape for a checked position.
class PositionResult(BaseModel):
    ra: Finite
    dec: Finite
    ra_sexagesimal: str
    dec_sexagesimal: str
    ra_read_as: str
    dec_read_as: str
    input: PositionInput
    propagation: Propagation
    cutout: CutoutGeometry
    nearest_target: NearestTarget | None
    preset_suggestion: PresetSuggestion | None
    warnings: list[PositionWarning]
    stored_only: bool


@router.get("/position", response_model=PositionResult)
def resolve_position(ra: str = Query(..., min_length=1, max_length=64), dec: str = Query(..., min_length=1, max_length=64),
                     epoch: str | None = Query(None, max_length=32), pm_ra: str | None = Query(None, max_length=32),
                     pm_dec: str | None = Query(None, max_length=32), fov_arcmin: str | None = Query(None, max_length=64)) -> dict:
    """RA/Dec as typed (degrees, or sexagesimal: hours for RA) -> decimal degrees at 2026.0, with warnings about the cutout. epoch, pm_ra (mu_alpha cos delta, mas/yr) and pm_dec are optional.

    fov_arcmin (optional, hipparchus.fov) makes the cutout warnings use that field of view; absent = the default 3 arcmin, the answer it always gave."""
    try:
        a, ra_how = coords.parse_ra_detail(ra)
        d, dec_how = coords.parse_dec_detail(dec)
        r = position.check_position(a, d, epoch, pm_ra, pm_dec, presets=_api().TARGETS + target_evidence.presets() + _api()._live_presets(target_evidence.presets()), size_deg=fovmod.parse_fov(fov_arcmin).size_deg)
    except (coords.CoordinateError, position.PositionError, fovmod.FovError) as e:
        raise HTTPException(422, str(e)) from None
    return {**r, "ra_sexagesimal": coords.format_ra(r["ra"]), "dec_sexagesimal": coords.format_dec(r["dec"]),
            "ra_read_as": ra_how, "dec_read_as": dec_how, "stored_only": archive.OFFLINE}


# Response shape for the official coordinates of a target.
class OfficialCoordinates(BaseModel):
    ra_text: str
    dec_text: str
    ra: Finite
    dec: Finite
    source: str
    epoch: Finite | None
    epoch_note: str


# Response shape for the check that an official position moves to the preset's position.
class DerivedConsistency(BaseModel):
    label: str
    epoch_used: Finite
    ra: Finite
    dec: Finite
    separation_from_preset_arcsec: Finite
    unpropagated_separation_arcsec: Finite
    pm_ra_masyr: Finite
    pm_dec_masyr: Finite
    pm_source: str


# Response shape for values to fill the form with the official coordinates.
class UseOfficialCoordinates(BaseModel):
    ra_text: str
    dec_text: str
    epoch: Finite
    pm_ra_masyr: Finite
    pm_dec_masyr: Finite
    epoch_label: str
    derived_consistency: DerivedConsistency


# Response shape for one yes, no or unknown fact about a target.
class LevelFact(BaseModel):
    value: bool | None
    evidence: str


# Response shape for one official target and what the tool can do with it.
class OfficialTarget(BaseModel):
    id: str
    name: str
    status: Literal["PRESET_WITH_STORED_EVIDENCE", "PRESET_REFUSED_BY_DESIGN", "LIVE_RESOLVE_ONLY_NOT_TESTED", "NOT_COVERED", "SEE_LEVELS"]
    preset_id: str | None
    official_coordinates: OfficialCoordinates | None
    evidence: list[str]
    note: str
    use_official_coordinates: UseOfficialCoordinates | None
    # Separate support levels (SEARCH_SUPPORTED, OBSERVATIONS_AVAILABLE, TEMPORAL_VIEW_VERIFIED, SPECTRAL_VIEW_VERIFIED, SCIENTIFIC_MEASUREMENT_VALIDATED) for the targets
    # that have no single status word; None for the three entries that keep theirs.
    levels: dict[str, LevelFact] | None


# Response shape for the list of official targets.
class OfficialTargets(BaseModel):
    targets: list[OfficialTarget]
    statuses: list[str]
    stored_only: bool
    official_source: str
    disclaimer: str


@router.get("/official-targets", response_model=OfficialTargets)
def official_targets() -> dict:
    """The five official test targets and their coverage status in this tool (read-only, stored evidence only)."""
    return position.official_targets(_api().TARGETS + target_evidence.presets(), stored_only=archive.OFFLINE)


# Response shape for the allowed field-of-view sizes.
class FovLimits(BaseModel):
    default_arcmin: Finite
    min_arcmin: Finite
    max_arcmin: Finite
    step_arcmin: Finite
    stored_arcmin: list[Finite]
    stored_only: bool
    non_default_needs_live: bool
    classroom: bool                # classroom mode is turned on (hipparchus/api_class.py)


@router.get("/fov", response_model=FovLimits)
def field_of_view() -> dict:
    """The fields of view of the image series the page may ask for (hipparchus.fov says why these bounds), and which of them this server holds stored cutouts for."""
    return {"default_arcmin": fovmod.DEFAULT_FOV_ARCMIN, "min_arcmin": fovmod.MIN_FOV_ARCMIN, "max_arcmin": fovmod.MAX_FOV_ARCMIN,
            "step_arcmin": fovmod.STEP_ARCMIN, "stored_arcmin": [fovmod.DEFAULT_FOV_ARCMIN], "stored_only": archive.OFFLINE,
            "non_default_needs_live": True, "classroom": api_class.enabled()}
