"""Typed, immutable views of the candidate API. Parsed strictly from the wire format.

Scientific rules enforced here, not left to the caller:
  * the status block is carried through exactly as the server sent it;
  * `is_discovery` must be False: any other value is refused as a contract violation, never displayed;
  * a nominal significance is a score. It is only ever formatted together with the words "not a probability",
    and no field, property or method of these classes is called probability or p-value.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

ID_PATTERN = r"^hc-[0-9a-f]{12}$"  # same as hipparchus.candidates_api.ID_PATTERN (a test keeps them equal)
SIGNIFICANCE_CAVEAT = "uncalibrated nominal score, not a probability"


class ContractViolation(ValueError):
    """The server (or the stored evidence) broke a rule of the API contract."""


def _get(d: dict[str, Any], key: str, kinds: tuple[type, ...], optional: bool = True) -> Any:
    if not isinstance(d, dict) or key not in d:
        raise ContractViolation(f"missing field {key!r}")
    v = d[key]
    if v is None and optional:
        return None
    if isinstance(v, bool) and bool not in kinds or not isinstance(v, kinds):
        raise ContractViolation(f"field {key!r} has type {type(v).__name__}")
    return float(v) if float in kinds and isinstance(v, int) and not isinstance(v, bool) else v


def format_significance(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.2f} ({SIGNIFICANCE_CAVEAT})"


@dataclass(frozen=True, slots=True)
class Status:
    scientific_status: str
    is_discovery: bool
    statistical_validity: str
    status_reasons: tuple[str, ...]
    note: str | None

    @classmethod
    def parse(cls, d: dict[str, Any]) -> Status:
        if _get(d, "is_discovery", (bool,), optional=False) is not False:
            raise ContractViolation("is_discovery must be false for every candidate")
        reasons = _get(d, "status_reasons", (list,), optional=False)
        return cls(_get(d, "scientific_status", (str,), False), False, _get(d, "statistical_validity", (str,), False),
                   tuple(str(r) for r in reasons), _get(d, "note", (str,)))


@dataclass(frozen=True, slots=True)
class Provenance:
    path: str
    sha256: str
    size_bytes: int

    @classmethod
    def parse(cls, d: dict[str, Any]) -> Provenance:
        return cls(_get(d, "path", (str,), False), _get(d, "sha256", (str,), False), _get(d, "size_bytes", (int,), False))


_MEAS_STR = ("pair_kind", "obs_a", "obs_b", "group", "source_kind", "quality_note")
_MEAS_NUM = ("mjd_a", "mjd_b", "wavelength_a_um", "wavelength_b_um", "flux_a", "flux_b", "uncertainty_a", "uncertainty_b",
             "delta_flux", "delta_flux_uncertainty", "nominal_significance")


@dataclass(frozen=True, slots=True)
class Measurement:
    pair_kind: str | None
    obs_a: str | None
    obs_b: str | None
    mjd_a: float | None
    mjd_b: float | None
    wavelength_a_um: float | None
    wavelength_b_um: float | None
    flux_a: float | None
    flux_b: float | None
    uncertainty_a: float | None
    uncertainty_b: float | None
    delta_flux: float | None
    delta_flux_uncertainty: float | None
    nominal_significance: float | None   # an uncalibrated score; see format_significance
    group: str | None
    source_kind: str | None
    quality_note: str | None

    @classmethod
    def parse(cls, d: dict[str, Any]) -> Measurement:
        return cls(**{k: _get(d, k, (str,)) for k in _MEAS_STR}, **{k: _get(d, k, (float, int)) for k in _MEAS_NUM})


@dataclass(frozen=True, slots=True)
class CandidateSummary:
    candidate_id: str
    ra: float | None
    dec: float | None
    field: str | None
    state: str | None
    status: Status
    n_measurements: int
    max_abs_nominal_significance: float | None
    headline_limitation: str | None

    @classmethod
    def parse(cls, d: dict[str, Any]) -> CandidateSummary:
        return cls(_get(d, "candidate_id", (str,), False), _get(d, "ra", (float, int)), _get(d, "dec", (float, int)),
                   _get(d, "field", (str,)), _get(d, "state", (str,)), Status.parse(_get(d, "status", (dict,), False)),
                   _get(d, "n_measurements", (int,), False), _get(d, "max_abs_nominal_significance", (float, int)),
                   _get(d, "headline_limitation", (str,)))

    def describe(self) -> str:
        s = self.status
        return (f"{self.candidate_id}: {s.scientific_status}; not a discovery; {s.statistical_validity}; "
                f"max |nominal significance| {format_significance(self.max_abs_nominal_significance)}")


@dataclass(frozen=True, slots=True)
class CandidateList:
    notice: str
    candidates: tuple[CandidateSummary, ...]
    provenance: tuple[Provenance, ...]

    @classmethod
    def parse(cls, d: dict[str, Any]) -> CandidateList:
        return cls(_get(d, "notice", (str,), False), tuple(CandidateSummary.parse(c) for c in _get(d, "candidates", (list,), False)),
                   tuple(Provenance.parse(p) for p in _get(d, "provenance", (list,), False)))


@dataclass(frozen=True, slots=True)
class InvestigationEntry:
    source: str
    label: str | None
    text: str | None
    details: Any

    @classmethod
    def parse(cls, d: dict[str, Any]) -> InvestigationEntry:
        return cls(_get(d, "source", (str,), False), _get(d, "label", (str,)), _get(d, "text", (str,)), d.get("details"))


@dataclass(frozen=True, slots=True)
class CandidateDetail:
    notice: str
    candidate_id: str
    ra: float | None
    dec: float | None
    field: str | None
    state: str | None
    status: Status
    statistic: dict[str, Any]          # as stored; carried through unchanged
    n_tests_in_run: int | None
    measurements: tuple[Measurement, ...]
    negative_controls: Any
    limitations: tuple[str, ...]
    investigation: tuple[InvestigationEntry, ...]
    provenance: tuple[Provenance, ...]

    @classmethod
    def parse(cls, d: dict[str, Any]) -> CandidateDetail:
        return cls(_get(d, "notice", (str,), False), _get(d, "candidate_id", (str,), False), _get(d, "ra", (float, int)),
                   _get(d, "dec", (float, int)), _get(d, "field", (str,)), _get(d, "state", (str,)),
                   Status.parse(_get(d, "status", (dict,), False)), _get(d, "statistic", (dict,), False),
                   _get(d, "n_tests_in_run", (int,)), tuple(Measurement.parse(m) for m in _get(d, "measurements", (list,), False)),
                   d.get("negative_controls"), tuple(str(x) for x in _get(d, "limitations", (list,), False)),
                   tuple(InvestigationEntry.parse(e) for e in _get(d, "investigation", (list,), False)),
                   tuple(Provenance.parse(p) for p in _get(d, "provenance", (list,), False)))

    def describe(self) -> str:
        sig = [m.nominal_significance for m in self.measurements if m.nominal_significance is not None]
        top = max(sig, key=abs) if sig else None
        s = self.status
        return (f"{self.candidate_id}: {s.scientific_status}; not a discovery; {s.statistical_validity}; "
                f"{len(self.measurements)} measurements; largest |nominal significance| {format_significance(top)}")


@dataclass(frozen=True, slots=True)
class CutoutRef:
    obs_id: str
    detector: str | None
    mjd_mid: float | None
    roles: tuple[str, ...]

    @classmethod
    def parse(cls, d: dict[str, Any]) -> CutoutRef:
        return cls(_get(d, "obs_id", (str,), False), _get(d, "detector", (str,)), _get(d, "mjd_mid", (float, int)),
                   tuple(str(r) for r in _get(d, "roles", (list,), False)))


@dataclass(frozen=True, slots=True)
class CutoutList:
    notice: str
    candidate_id: str
    cutouts: tuple[CutoutRef, ...]
    max_stamp_pixels: int
    default_stamp_pixels: int

    @classmethod
    def parse(cls, d: dict[str, Any]) -> CutoutList:
        return cls(_get(d, "notice", (str,), False), _get(d, "candidate_id", (str,), False),
                   tuple(CutoutRef.parse(c) for c in _get(d, "cutouts", (list,), False)),
                   _get(d, "max_stamp_pixels", (int,), False), _get(d, "default_stamp_pixels", (int,), False))
