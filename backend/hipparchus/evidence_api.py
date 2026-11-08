"""Read-only scientific evidence API: serves what the stored M0-M4 artifacts already say, nothing more.

Pipeline stage: EXPLAIN (serves stored M0-M4 evidence).
Inputs : Stored artifacts named in submission/benchmark/evidence_registry.json, checked by SHA-256.
Outputs: Re-shaped JSON, or an explicit WITHHELD status when an artifact is missing or modified.

Strict rules:
  * this module computes no science and runs no pipeline; it loads stored JSON and re-shapes it;
  * every artifact is read by a fixed registry entry (never from request input) and its sha256 must equal the hash in
    `submission/benchmark/evidence_registry.json`; a missing, unreadable or modified artifact is WITHHELD with an
    explicit reason, never replaced by a default or by a zero;
  * `is_discovery` and `validated` are the literal False in every response; scores are model-comparison scores, not
    probabilities; nothing here changes a module's scientific status (the registry says what it is);
  * responses carry repository-relative artifact paths and hashes, never an absolute filesystem path.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, FiniteFloat

from hipparchus import candidates_api

REPO_ROOT = Path(__file__).resolve().parents[2]
EVIDENCE_DIR = REPO_ROOT / "submission" / "benchmark"      # tests point this elsewhere
REGISTRY_FILE = "evidence_registry.json"
MAX_FILE_BYTES = 8 * 1024 * 1024
SCHEMA_VERSION = "evidence/1"

NOTICE = ("Stored experimental evidence, shown as it is. Nothing here is a validated result or a discovery; "
          "scores are model-comparison scores, not probabilities.")
SCORE_READING = ("Log Bayes factors compare stated models under stated priors. They are not probabilities that an event is real "
                 "and not calibrated significance; the sensitivity table shows how much they move with the prior.")
SINGLE_EXPOSURE_NOTE = ("A deviation carried by one exposure is also what an exposure with a wrong variance looks like, so this reading does not "
                        "separate a real event from a bad exposure (independent review of M4).")
M2_NOTE = "M2 is NOT_CALIBRATED: no valid p-value exists, so the empirical p of the project record is shown as stored and is not a significance."
M3_UNAVAILABLE = ("No moving-object linking evidence exists for this candidate: no real detection table has been linked, the stored "
                  "benchmark describes the previous engine (stale), and the known-asteroid regression is not an independent recovery.")

ModuleStatus = Literal["BLOCKED", "EXPERIMENTAL", "NOT_CALIBRATED"]
EvidenceState = Literal["current", "stale", "partial", "unavailable", "modified", "unreadable"]
ArtifactCheck = Literal["verified", "missing", "hash_mismatch", "unreadable"]
MODULE_STATUSES = ("BLOCKED", "EXPERIMENTAL", "NOT_CALIBRATED")

router = APIRouter(prefix="/api/evidence", tags=["evidence"])


# ---------- response models ----------

# Response shape for where an evidence file is, its observed hash and the hash the registry expects.
class ArtifactProvenance(BaseModel):
    id: str
    path: str                              # repository-relative
    sha256: str | None                     # observed hash (None when the file could not be read)
    expected_sha256: str                   # the registry's hash
    size_bytes: int | None
    check: ArtifactCheck
    artifact_status: Literal["current", "stale", "partial"]
    stale_reason: str | None


# Response shape for the review state of a module.
class ReviewInfo(BaseModel):
    state: str
    verdict: str | None
    note: str


# Response shape for one module in the evidence index.
class ModuleSummary(BaseModel):
    module: str
    name: str
    scientific_status: ModuleStatus
    evidence_state: EvidenceState
    review: ReviewInfo
    limitations: list[str]
    artifacts: list[ArtifactProvenance]


# Response shape for the index of all evidence modules.
class EvidenceIndex(BaseModel):
    notice: str
    schema_version: str
    is_discovery: Literal[False]
    validated: Literal[False]
    modules: list[ModuleSummary]
    registry: ArtifactProvenance | None


# Response shape for one detected source and its measured properties.
class Detection(BaseModel):
    x: FiniteFloat
    y: FiniteFloat
    peak_snr: FiniteFloat
    sharpness: FiniteFloat
    n_pix: FiniteFloat


# Response shape for one point of the sensitivity check.
class SensitivityPoint(BaseModel):
    varied: str
    value: FiniteFloat
    log_bf_H1: FiniteFloat
    log_bf_H2: FiniteFloat
    log_bf_H3: FiniteFloat
    log_bf_HT: FiniteFloat
    top_scoring: str


# Response shape for what a single exposure says on its own.
class SingleExposureReading(BaseModel):
    exposure: str
    event_z_in_own_error: FiniteFloat
    chi2_H0: FiniteFloat
    chi2_after_one_free_delta: FiniteFloat
    max_log_likelihood_ratio: FiniteFloat
    delta_mle_over_own_formal_error: FiniteFloat


# Response shape for the stored project record of a candidate.
class ProjectRecord(BaseModel):
    n_flagged: int
    n_independent_flagged: int
    reliability_category: str
    empirical_p_numeric: FiniteFloat | None
    empirical_p_bonferroni_adjusted: FiniteFloat | None


# Response shape for the model comparison stored for a candidate.
class ModelComparison(BaseModel):
    module: Literal["M4"]
    scientific_status: ModuleStatus
    scores_are_probabilities: Literal[False]
    reading: str
    field_label: str
    development_field_only: Literal[True]
    caveat: str
    n_pairs: int
    n_exposures: int
    snr: FiniteFloat
    max_abs_nominal_z: FiniteFloat
    priors: dict[str, FiniteFloat]
    log_bf_vs_H0: dict[str, FiniteFloat]
    log_bf_pairwise: dict[str, FiniteFloat]
    ranking_column: str
    rank_among_stored_candidates: int | None
    top_scoring_hypothesis: str
    h1_h3_distinguishable: bool
    top_exposure: str | None
    top_exposure_event_z: FiniteFloat | None
    h1_flux_scale_choices: dict[str, FiniteFloat]
    trend_z_fitted_extra_variance: FiniteFloat | None
    sensitivity: list[SensitivityPoint]
    single_exposure_reading: SingleExposureReading | None
    single_exposure_note: str
    project_record: ProjectRecord | None
    m2_note: str


# Response shape for the stored detectability reproduction of a candidate.
class Detectability(BaseModel):
    module: Literal["M1"]
    scientific_status: ModuleStatus
    kind: Literal["candidate_reproduction"]
    benchmark_label: str
    obs_id: str
    pixel_xy: list[FiniteFloat]
    image_value: FiniteFloat
    variance_pixel: FiniteFloat
    variance_5x5_median: FiniteFloat
    variance_factor: FiniteFloat
    detections: dict[str, Detection | None]
    reading: list[str]
    benchmark_limitations: list[str]
    not_a_completeness_claim: Literal[True]


# Response shape for evidence that is not available, with the reason.
class UnavailableEvidence(BaseModel):
    kind: str
    module: str
    reason: str


# Response shape for all stored evidence about one candidate.
class CandidateEvidence(BaseModel):
    notice: str
    schema_version: str
    candidate_id: str
    scientific_status: candidates_api.ScientificStatus
    statistical_validity: str
    status_reasons: list[str]
    is_discovery: Literal[False]
    validated: Literal[False]
    model_comparison: ModelComparison | None
    detectability: Detectability | None
    unavailable: list[UnavailableEvidence]
    limitations: list[str]
    modules: list[ModuleSummary]
    provenance: list[ArtifactProvenance]


# ---------- M1 completeness summary (synthetic injection-recovery) ----------

# Response shape for a recovered fraction with its intervals.
class Fraction(BaseModel):
    k: int
    n: int
    fraction: FiniteFloat
    cp95_independent: list[FiniteFloat]                       # Clopper-Pearson, assuming independent trials (too narrow here)
    bootstrap95_host_epochs: list[FiniteFloat] | None         # resampling the 20 host epochs, the independent unit
    design_effect_host: FiniteFloat | None
    cp95_design_effect_corrected: list[FiniteFloat] | None


# Response shape for one row of the completeness curve.
class CompletenessRow(BaseModel):
    level: str                           # the stored label of the expected aperture S/N, or the stored matched-filter bin
    n_injected: int
    snr_achieved_median: FiniteFloat | None
    with_variance_map: Fraction
    without_variance_map: Fraction


# Response shape for one completeness curve.
class CompletenessCurve(BaseModel):
    kind: str                            # the stored injection kind, e.g. psf_epsf
    axis: Literal["label_expected_aperture_snr", "matched_filter_snr_bin"]
    rows: list[CompletenessRow]


# Response shape for the file a completeness summary comes from.
class M1Source(BaseModel):
    path: str
    sha256: str


# Response shape for the data of the completeness summary.
class M1CompletenessData(BaseModel):
    label: str
    kind: Literal["synthetic_injection_recovery"]
    not_performance_on_real_unknown_sources: Literal[True]
    source: M1Source
    seed: int
    detection_nsigma: FiniteFloat
    match_radius_px: FiniteFloat
    n_host_epochs: int
    independent_unit: str
    curves: list[CompletenessCurve]
    controls_negated_image_label: str
    controls_nonrecurrent_label: str
    controls_independence: str
    limitations: list[str]


# Response shape for the completeness summary page.
class M1Completeness(BaseModel):
    notice: str
    schema_version: str
    module: Literal["M1"]
    scientific_status: ModuleStatus
    is_discovery: Literal[False]
    validated: Literal[False]
    synthetic_only: Literal[True]
    reading: str
    data: M1CompletenessData | None
    unavailable: UnavailableEvidence | None
    provenance: list[ArtifactProvenance]


# ---------- offline demonstration dataset ----------

# Response shape for one file of the demonstration.
class DemoFile(BaseModel):
    role: str
    target: str
    obs_id: str
    detector: str | None
    bytes: int
    fits_sha256: str
    check: Literal["verified", "missing", "hash_mismatch"]


# Response shape for the state of the demonstration.
class DemoStatus(BaseModel):
    notice: str
    schema_version: str
    enabled: bool
    scientific_status: ModuleStatus
    is_discovery: Literal[False]
    validated: Literal[False]
    reason: str | None                 # why it is not enabled or not readable
    label: str | None
    not_a_validation: str | None
    dois: dict[str, str]
    acknowledgment: str | None
    redistribution_status: str | None
    all_verified: bool | None
    total_bytes: int | None
    files: list[DemoFile]
    unavailable_offline: list[str]


# ---------- exposure -> candidate relationships ----------

# Response shape for a candidate that appears in an exposure.
class ExposureCandidate(BaseModel):
    candidate_id: str
    scientific_status: candidates_api.ScientificStatus
    roles: list[str]                  # which stored measurements of the candidate name this exposure, as stored
    cutout_available: bool            # whether the stored cutout of this exposure is present in this run


# Response shape for the candidates related to one exposure.
class ExposureRelations(BaseModel):
    notice: str
    schema_version: str
    obs_id: str
    is_discovery: Literal[False]
    validated: Literal[False]
    basis: str
    in_development_field_manifest: bool
    candidates: list[ExposureCandidate]
    unavailable: UnavailableEvidence | None
    provenance: list[candidates_api.Provenance]


# ---------- loading with verification ----------

_PARSED: dict[tuple[str, int, int, str], Any] = {}


# Refuses the JSON constants NaN and Infinity while parsing.
def _no_constant(name: str) -> Any:
    raise ValueError(f"non-finite JSON constant {name}")


def _load(rel: str, expected_sha: str) -> tuple[Any | None, str | None, int | None, ArtifactCheck]:
    """Read one registered file. Returns (parsed or None, observed sha, size, check). Never raises on bad content."""
    path = REPO_ROOT / rel if EVIDENCE_DIR == REPO_ROOT / "submission" / "benchmark" else EVIDENCE_DIR / Path(rel).name
    try:
        st = path.stat()
        if st.st_size > MAX_FILE_BYTES:
            return None, None, st.st_size, "unreadable"
        raw = path.read_bytes()
    except FileNotFoundError:
        return None, None, None, "missing"
    except OSError:
        return None, None, None, "unreadable"
    # We hash the bytes before parsing, so a modified artifact is withheld and its content is never served.
    sha = hashlib.sha256(raw).hexdigest()
    if sha != expected_sha:
        return None, sha, len(raw), "hash_mismatch"
    # We key the parse cache on mtime, size and hash, so an edited file can never be answered from a stale parse.
    key = (str(path), st.st_mtime_ns, st.st_size, sha)
    if key not in _PARSED:
        try:
            _PARSED[key] = json.loads(raw, parse_constant=_no_constant)
        except (ValueError, RecursionError):
            return None, sha, len(raw), "unreadable"
        # We keep the cache small and drop the oldest entry, because the registry holds only a handful of artifacts.
        if len(_PARSED) > 8:
            _PARSED.pop(next(iter(_PARSED)))
    return _PARSED[key], sha, len(raw), "verified"


# Loads the artifact registry and checks it, with its provenance.
def _registry() -> tuple[dict[str, Any], ArtifactProvenance | None]:
    path = EVIDENCE_DIR / REGISTRY_FILE
    try:
        raw = path.read_bytes()
        if len(raw) > MAX_FILE_BYTES:
            raise ValueError
        reg = json.loads(raw, parse_constant=_no_constant)
        mods, arts = reg["modules"], reg["artifacts"]
        if not (isinstance(mods, dict) and isinstance(arts, list)):
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        raise HTTPException(503, "the evidence registry is unavailable or invalid") from None
    prov = ArtifactProvenance(id="evidence_registry", path=f"submission/benchmark/{REGISTRY_FILE}",
                              sha256=hashlib.sha256(raw).hexdigest(), expected_sha256=hashlib.sha256(raw).hexdigest(),
                              size_bytes=len(raw), check="verified", artifact_status="current", stale_reason=None)
    return reg, prov


# Loads one registered artifact and checks it against its recorded hash.
def _artifact(reg: dict[str, Any], art_id: str) -> tuple[dict[str, Any], Any | None, ArtifactProvenance]:
    entry = next((a for a in reg["artifacts"] if a.get("id") == art_id), None)
    if entry is None:
        raise HTTPException(503, "the evidence registry has no such artifact")
    data, sha, size, check = _load(entry["path"], entry["sha256"])
    prov = ArtifactProvenance(id=entry["id"], path=entry["path"], sha256=sha, expected_sha256=entry["sha256"], size_bytes=size,
                              check=check, artifact_status=entry.get("artifact_status", "current"), stale_reason=entry.get("stale_reason"))
    return entry, data, prov


# Summary of one module: its status and the worst state of its artifacts.
def _module(reg: dict[str, Any], mod: str, provs: dict[str, ArtifactProvenance]) -> ModuleSummary:
    m = reg["modules"][mod]
    mine = [provs[a["id"]] for a in reg["artifacts"] if a["module"] == mod and a["id"] in provs]
    # We rank the states by severity: one modified artifact outweighs missing ones, so a tampered module is never shown as merely unavailable.
    if any(p.check == "hash_mismatch" for p in mine):
        state: EvidenceState = "modified"
    elif any(p.check == "unreadable" for p in mine):
        state = "unreadable"
    elif mine and all(p.check == "missing" for p in mine):
        state = "unavailable"
    elif any(p.check == "missing" for p in mine):
        state = "partial"
    elif any(p.artifact_status == "stale" for p in mine):
        state = "stale"
    elif any(p.artifact_status == "partial" for p in mine):
        state = "partial"
    else:
        state = "current"
    status = m["scientific_status"]
    if status not in MODULE_STATUSES:
        raise HTTPException(503, "the evidence registry has an unknown module status")
    rv = m["review"]
    return ModuleSummary(module=mod, name=m["name"], scientific_status=status, evidence_state=state,
                         review=ReviewInfo(state=rv["state"], verdict=rv.get("verdict"), note=rv["note"]),
                         limitations=list(m["limitations"]), artifacts=mine)


# Provenance of every registered artifact.
def _all_provs(reg: dict[str, Any]) -> dict[str, ArtifactProvenance]:
    return {a["id"]: _artifact(reg, a["id"])[2] for a in reg["artifacts"]}


# ---------- views ----------

# A finite float, or None.
def _f(x: Any) -> float | None:
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else None


# Model comparison of one candidate from the stored data, or None.
def _model_comparison(cid: str, data: dict[str, Any], status: ModuleStatus) -> ModelComparison | None:
    demo = data.get("demonstration") or {}
    row = next((r for r in demo.get("feature_table", []) if r.get("place_id") == cid), None)
    det = (demo.get("details") or {}).get(cid)
    if row is None or det is None:
        return None
    res = det["result"]
    order = (demo.get("ranking_by_default_column") or {}).get("order", [])
    sx = det.get("single_exposure_reading")
    pr = det.get("project_record")
    trend = (det.get("trend") or {}).get("under_fitted_extra_variance") or {}
    return ModelComparison(
        module="M4", scientific_status=status, scores_are_probabilities=False, reading=SCORE_READING,
        field_label=str(demo.get("field", "")), development_field_only=True, caveat=str(demo.get("caveat", "")),
        n_pairs=int(row["n_pairs"]), n_exposures=int(row["n_exposures"]), snr=row["snr"], max_abs_nominal_z=row["max_abs_nominal_z"],
        priors=res["priors"], log_bf_vs_H0=res["log_bf_vs_H0"], log_bf_pairwise=res["log_bf_pairwise"],
        ranking_column=str((demo.get("ranking_by_default_column") or {}).get("column", "")),
        rank_among_stored_candidates=(order.index(cid) + 1) if cid in order else None,
        top_scoring_hypothesis=str(res["top_scoring_hypothesis"]), h1_h3_distinguishable=bool(res["h1_h3_distinguishable"]),
        top_exposure=row.get("top_exposure"), top_exposure_event_z=_f(row.get("top_exposure_event_z")),
        h1_flux_scale_choices=det.get("h1_flux_scale_choices") or {}, trend_z_fitted_extra_variance=_f(trend.get("z")),
        sensitivity=[SensitivityPoint(**{k: p[k] for k in SensitivityPoint.model_fields}) for p in det.get("sensitivity", [])],
        single_exposure_reading=SingleExposureReading(**sx) if isinstance(sx, dict) else None, single_exposure_note=SINGLE_EXPOSURE_NOTE,
        project_record=ProjectRecord(**{k: pr.get(k) for k in ProjectRecord.model_fields}) if isinstance(pr, dict) else None,
        m2_note=M2_NOTE)


# Detectability reproduction of one candidate from the stored data, or None.
def _detectability(cid: str, data: dict[str, Any], status: ModuleStatus, limits: list[str]) -> Detectability | None:
    rep = data.get("candidate1_reproduction")
    if not isinstance(rep, dict) or not rep.get("available") or rep.get("id") != cid:
        return None
    dets = {k: (Detection(**v) if isinstance(v, dict) else None) for k, v in rep["detections"].items()}
    # The sentences below only restate stored fields; they add no inference.
    reading = [f"The event pixel has variance {rep['variance_pixel']} against a 5x5 neighbourhood median of {rep['variance_5x5_median']}, "
               f"a factor of {rep['variance_factor']}.",
               "Detections by the variance-map detector at 5 and 3 sigma: " + ("none" if not any(dets.get(k) for k in dets if k.startswith("var_"))
                                                                          else "present") + ".",
               "Detections by the detector without the variance map: " + ("present" if any(dets.get(k) for k in dets if k.startswith("novar_"))
                                                                         else "none") + "."]
    return Detectability(module="M1", scientific_status=status, kind="candidate_reproduction", benchmark_label=str(data.get("label", "")),
                         obs_id=rep["obs_id"], pixel_xy=rep["pixel_xy"], image_value=rep["image_value"], variance_pixel=rep["variance_pixel"],
                         variance_5x5_median=rep["variance_5x5_median"], variance_factor=rep["variance_factor"], detections=dets,
                         reading=reading, benchmark_limitations=limits, not_a_completeness_claim=True)


# ---------- routes ----------

# Lists the evidence modules with their state.
@router.get("", response_model=EvidenceIndex)
def evidence_index() -> EvidenceIndex:
    reg, reg_prov = _registry()
    provs = _all_provs(reg)
    return EvidenceIndex(notice=NOTICE, schema_version=SCHEMA_VERSION, is_discovery=False, validated=False,
                         modules=[_module(reg, m, provs) for m in sorted(reg["modules"])], registry=reg_prov)


# Collects the stored evidence about one candidate, keeping only what passed its hash check.
@router.get("/candidates/{candidate_id}", response_model=CandidateEvidence)
def candidate_evidence(candidate_id: str) -> CandidateEvidence:
    rec = candidates_api._candidate_record(candidate_id)             # 404 for an invalid or unknown id
    status = candidates_api.derive_status(rec)
    reg, _ = _registry()
    provs = _all_provs(reg)
    modules = {m: _module(reg, m, provs) for m in reg["modules"]}
    unavailable: list[UnavailableEvidence] = []
    used: list[ArtifactProvenance] = []

    # Returns an artifact's data only if it verified; otherwise records why it is unavailable.
    def usable(art_id: str, label: str, module: str) -> Any | None:
        _, data, prov = _artifact(reg, art_id)
        used.append(prov)
        if prov.check != "verified":
            reason = {"missing": "the stored artifact is not present", "hash_mismatch": "the stored artifact differs from the hash in the registry and is withheld",
                      "unreadable": "the stored artifact could not be read"}[prov.check]
            unavailable.append(UnavailableEvidence(kind=label, module=module, reason=reason))
            return None
        return data

    mc = dt = None
    d4 = usable("m4.bayes_baseline_benchmark", "model_comparison", "M4")
    if d4 is not None:
        mc = _model_comparison(candidate_id, d4, modules["M4"].scientific_status)
        if mc is None:
            unavailable.append(UnavailableEvidence(kind="model_comparison", module="M4", reason="the stored demonstration does not include this candidate"))
    d1 = usable("m1.injection_recovery", "detectability", "M1")
    if d1 is not None:
        dt = _detectability(candidate_id, d1, modules["M1"].scientific_status, [str(x) for x in d1.get("limitations", [])])
        if dt is None:
            unavailable.append(UnavailableEvidence(kind="detectability", module="M1",
                                                   reason="the stored M1 record reproduces a different candidate; the benchmark's completeness is not shown as this candidate's detectability"))
    unavailable.append(UnavailableEvidence(kind="moving_object_linking", module="M3", reason=M3_UNAVAILABLE))
    limits = list(dict.fromkeys(l for m in ("M4", "M1", "M2", "M3") for l in modules[m].limitations))
    seen: set[str] = set(); prov_list = []
    for p in used:
        if p.id not in seen:
            seen.add(p.id); prov_list.append(p)
    return CandidateEvidence(
        notice=NOTICE, schema_version=SCHEMA_VERSION, candidate_id=candidate_id, scientific_status=status["scientific_status"],
        statistical_validity=status["statistical_validity"], status_reasons=status["status_reasons"], is_discovery=False, validated=False,
        model_comparison=mc, detectability=dt, unavailable=unavailable, limitations=limits,
        modules=[modules[m] for m in sorted(modules)], provenance=prov_list)


_WITHHELD = {"missing": "the stored artifact is not present",
             "hash_mismatch": "the stored artifact differs from the hash in the registry and is withheld",
             "unreadable": "the stored artifact could not be read"}
M1_READING = ("Completeness of a detector on SYNTHETIC sources injected into real cutouts of one development field, against a stated "
              "S/N label. It says what the detector recovered in this experiment, not how it performs on real unknown sources, and it is "
              "an upper bound because injections avoid the noisiest sky.")


# Converts a stored fraction record into the response shape.
def _frac(x: dict[str, Any]) -> Fraction:
    cp = x.get("clopper_pearson95_assuming_independence", x.get("cp95_assuming_independence"))
    return Fraction(k=x["k"], n=x["n"], fraction=x["fraction"], cp95_independent=cp,
                    bootstrap95_host_epochs=x.get("bootstrap95_over_host_epochs"), design_effect_host=x.get("design_effect_host"),
                    cp95_design_effect_corrected=x.get("cp95_design_effect_corrected"))


# Builds the completeness data from the stored summary.
def _m1_data(s: dict[str, Any]) -> M1CompletenessData:
    curves: list[CompletenessCurve] = []
    for kind, levels in s["completeness_by_label"].items():
        rows = [CompletenessRow(level=str(lvl), n_injected=v["n_injected"], snr_achieved_median=v["snr_achieved_median"],
                                with_variance_map=_frac(v["completeness_var"]), without_variance_map=_frac(v["completeness_novar"]))
                for lvl, v in levels.items()]
        curves.append(CompletenessCurve(kind=kind, axis="label_expected_aperture_snr", rows=rows))
    for kind, bins in s["completeness_by_matched_filter_snr"].items():
        rows = [CompletenessRow(level=str(b), n_injected=v["var"]["n"], snr_achieved_median=None, with_variance_map=_frac(v["var"]), without_variance_map=_frac(v["novar"]))
                for b, v in bins.items()]
        curves.append(CompletenessCurve(kind=kind, axis="matched_filter_snr_bin", rows=rows))
    st, ctl = s["settings"], s["controls"]
    return M1CompletenessData(label=s["label"], kind=s["kind"], not_performance_on_real_unknown_sources=True,
                              source=M1Source(path=s["source"]["path"], sha256=s["source"]["sha256"]), seed=st["seed"],
                              detection_nsigma=st["detection_nsigma"], match_radius_px=st["match_radius_px"], n_host_epochs=st["n_host_epochs"],
                              independent_unit=st["independent_unit"], curves=curves, controls_negated_image_label=ctl["negated_image_label"],
                              controls_nonrecurrent_label=ctl["nonrecurrent_label"], controls_independence=ctl["independence"],
                              limitations=s["limitations"])


# Returns the completeness summary of the injection tests.
@router.get("/m1/completeness", response_model=M1Completeness)
def m1_completeness() -> M1Completeness:
    reg, _ = _registry()
    mod = _module(reg, "M1", _all_provs(reg))
    _, summary, sprov = _artifact(reg, "m1.completeness_summary")
    src_entry, _, srcprov = _artifact(reg, "m1.injection_recovery")
    provs = [sprov, srcprov]
    why = None
    if summary is None:
        why = _WITHHELD.get(sprov.check, "the stored summary is not available")
    elif srcprov.check != "verified":
        why = "the source benchmark of the summary is " + _WITHHELD.get(srcprov.check, "not verified")
    # We compare the benchmark hash recorded inside the summary with the registry, so a summary derived from another benchmark version is withheld.
    elif not isinstance(summary, dict) or summary.get("source", {}).get("sha256") != src_entry["sha256"]:
        why = "the summary was derived from a different version of the benchmark than the registry lists (stale summary)"
    data = None
    if why is None:
        try:
            data = _m1_data(summary)
        except (KeyError, TypeError, ValueError):
            why = "the stored summary does not have the expected structure"
    return M1Completeness(notice=NOTICE, schema_version=SCHEMA_VERSION, module="M1", scientific_status=mod.scientific_status, is_discovery=False,
                          validated=False, synthetic_only=True, reading=M1_READING, data=data,
                          unavailable=None if data else UnavailableEvidence(kind="completeness", module="M1", reason=why or "unavailable"),
                          provenance=provs)


DEMO_MANIFEST = "DEMO_MANIFEST.json"
_DEMO_HASHES: dict[tuple[str, int, int], str] = {}


# sha256 of a file, remembered by its path, time and size.
def _file_sha(p: Path) -> str:
    st = p.stat()
    key = (str(p), st.st_mtime_ns, st.st_size)
    if key not in _DEMO_HASHES:
        _DEMO_HASHES[key] = hashlib.sha256(p.read_bytes()).hexdigest()
    return _DEMO_HASHES[key]


@router.get("/demo", response_model=DemoStatus)
def demo_status() -> DemoStatus:
    """State of the offline demonstration dataset (only when HIPPARCHUS_DEMO_DIR names it). Read-only; every listed file is
    re-hashed against DEMO_MANIFEST.json, and a missing or modified file is reported, never silently accepted."""
    import os
    empty = dict(notice=NOTICE, schema_version=SCHEMA_VERSION, scientific_status="EXPERIMENTAL", is_discovery=False, validated=False,
                 label=None, not_a_validation=None, dois={}, acknowledgment=None, redistribution_status=None, all_verified=None,
                 total_bytes=None, files=[], unavailable_offline=[])
    raw = os.environ.get("HIPPARCHUS_DEMO_DIR")
    if not raw:
        return DemoStatus(enabled=False, reason="the offline demonstration dataset is not enabled in this run", **empty)
    # We resolve the demonstration directory once, so every file is later checked against the manifest inside this single base.
    base = (Path(raw) if Path(raw).is_absolute() else REPO_ROOT / raw).resolve()
    try:
        mf = base / DEMO_MANIFEST
        if mf.stat().st_size > MAX_FILE_BYTES:
            raise ValueError("manifest too large")
        m = json.loads(mf.read_text(), parse_constant=_no_constant)
        files = []
        for f in m["files"]:
            p = base / "cache" / f"{f['cache_key']}.fits"
            check = "missing" if not p.is_file() else ("verified" if _file_sha(p) == f["fits_sha256"] else "hash_mismatch")
            files.append(DemoFile(role=f["role"], target=f["target"], obs_id=f["obs_id"], detector=f.get("detector"), bytes=f["bytes"],
                                  fits_sha256=f["fits_sha256"], check=check))
        ok = all(f.check == "verified" for f in files)
        return DemoStatus(enabled=True, reason=None if ok else "at least one demonstration file is missing or differs from its recorded hash",
                          **{**empty, "label": m["label"], "not_a_validation": m["not_a_validation"], "dois": m["provenance"]["dois"],
                             "acknowledgment": m["provenance"]["acknowledgment"], "redistribution_status": m["redistribution"]["status"],
                             "all_verified": ok, "total_bytes": m["total_bytes"], "files": files, "unavailable_offline": m["unavailable_offline"]})
    except (OSError, ValueError, KeyError, TypeError):
        return DemoStatus(enabled=True, reason="the demonstration manifest could not be read", **empty)


# A SPHEREx exposure name, e.g. 2026W38_1A_0673_1: stricter than the candidate API, so nothing else is ever looked up.
_EXPOSURE_RE = re.compile(r"^20\d\dW\d\d_\d[A-Z]_\d{4}_\d$")
RELATION_BASIS = ("Identifier match only: an exposure is related to a candidate only when that candidate lists the exposure among its own "
                  "measurements. No coordinate or time coincidence is used, and the relation implies no scientific "
                  "claim about the exposure.")


@router.get("/exposures/{obs_id}", response_model=ExposureRelations)
def exposure_relations(obs_id: str) -> ExposureRelations:
    """Which stored candidates (if any) list this exposure among their own measurements. Read-only; the identifier is validated
    against the exposure-name pattern before anything is looked up, and an unrelated exposure gets an explicit reason."""
    if not _EXPOSURE_RE.match(obs_id):
        raise HTTPException(404, "unknown exposure")
    recs, cprov = candidates_api._records()
    manifest = candidates_api._manifest_exposures()
    entry = manifest.get(obs_id)
    found = []
    for rec in recs:
        roles = candidates_api._candidate_obs(rec).get(obs_id)
        if not roles:
            continue
        available = False
        if entry is not None:
            try:
                candidates_api._fits_path(entry)
                available = True
            except HTTPException:
                available = False
        found.append(ExposureCandidate(candidate_id=rec["candidate_id"], scientific_status=candidates_api.derive_status(rec)["scientific_status"],
                                       roles=roles, cutout_available=available))
    reason = None
    if not found:
        reason = ("No verified relationship: no stored candidate lists this exposure among its measurements"
                  + ("" if entry is not None else " and is not an exposure of the development-field manifest")
                  + ". Nothing is inferred from its position.")
    return ExposureRelations(notice=NOTICE, schema_version=SCHEMA_VERSION, obs_id=obs_id, is_discovery=False, validated=False, basis=RELATION_BASIS,
                             in_development_field_manifest=entry is not None, candidates=sorted(found, key=lambda c: c.candidate_id),
                             unavailable=UnavailableEvidence(kind="candidate_relationship", module="M4", reason=reason) if reason else None,
                             provenance=[cprov])
