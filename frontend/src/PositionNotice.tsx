// HIPPARCHUS: Checks the entered position against the archive and official targets before analysis.
// Pipeline stage: Observe. Inputs: /official-targets and /position. Outputs: notice and presets.
import { useEffect, useState } from "react";
import { OfficialTargets, OfficialTarget, PositionResult, UseOfficialCoordinates, get } from "./api";
import { PositionInputs, SEVERITY_LABEL, blockingWarnings, inputsKey, noticeLines, positionParams } from "./position";
import { FovLimitsLite, checkFov, fmtArcmin, fovNotice } from "./urlstate";
import Info from "./Info";
import { FOV_REFRESH_NOTE } from "./fovNote";

// What the server made of the typed position, kept next to the form. We ask /position after the person stops typing (the answer carries the parsed
// decimals, the proper-motion shift and the cutout warnings) and drop any answer that belongs to older text.
export function usePosition(inputs: PositionInputs, fovParams: Record<string, string> = {}) {
  const key = inputsKey(inputs, fovParams.fov_arcmin ?? "");
  const [state, setState] = useState<{ key: string; res: PositionResult | null; err: string | null }>({ key: "", res: null, err: null });
  useEffect(() => {
    if (!inputs.ra.trim() || !inputs.dec.trim()) { setState({ key, res: null, err: null }); return; }
    const ctl = new AbortController();
    const timer = setTimeout(() => {
      get<PositionResult>("/position", positionParams(inputs, fovParams), ctl.signal).then(
        (res) => { if (!ctl.signal.aborted) setState({ key, res, err: null }); },
        (e) => { if (!ctl.signal.aborted) setState({ key, res: null, err: String((e as Error).message) }); });
    }, 250);
    return () => { clearTimeout(timer); ctl.abort(); };
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  return state.key === key ? state : { key, res: null, err: null };
}

// Props of the notice shown for a searched position.
interface NoticeProps {
  res: PositionResult | null; err: string | null;
  held: "search" | "analyze" | null;
  onProceed: () => void; onPreset: (id: string) => void;
}

// A polite live region: a screen reader hears the parsed values, the shift and the warnings when they change, without losing its place in the form.
export default function PositionNotice({ res, err, held, onProceed, onPreset }: NoticeProps) {
  const blocking = blockingWarnings(res).length > 0;
  return (
    <div className="posinfo" role="status" aria-live="polite" aria-atomic="false" data-testid="position-status">
      {err && <p className="warn" data-testid="position-error">{err}</p>}
      {res && (
        <>
          {noticeLines(res).map((l, i) => <p key={i} className="hint" data-testid={i === 0 ? "position-parsed" : i === 1 ? "position-propagation" : undefined}>{l}</p>)}
          {res.warnings.length > 0 && (
            <ul className="pos-warnings">
              {res.warnings.map((w) => <li key={w.code + (w.target_id ?? "")} className={`pw-${w.severity}`} data-code={w.code}><b>{SEVERITY_LABEL[w.severity]}.</b> {w.message}</li>)}
            </ul>
          )}
          {res.preset_suggestion && (
            <p className="hint">This is {res.preset_suggestion.separation_arcsec.toFixed(1)} arcsec from the {res.preset_suggestion.name} preset; the stored analysis is keyed on the preset position.{" "}
              <button type="button" onClick={() => onPreset(res.preset_suggestion!.id)}>Use the {res.preset_suggestion.name} preset position</button></p>
          )}
          {held && blocking && (
            <p className="pos-held"><b>Nothing was sent.</b> The target is outside the cutout, so the {held === "search" ? "archive search" : "analysis"} would show an empty field.{" "}
              <button type="button" onClick={onProceed}>{held === "search" ? "Search anyway" : "Analyze anyway"}</button></p>
          )}
        </>
      )}
    </div>
  );
}

// Panel of the five official test targets and how well this tool covers each. Read-only; it works in stored-only mode.
export function OfficialTargetsPanel({ onUse }: { onUse: (u: UseOfficialCoordinates) => void }) {
  const [data, setData] = useState<OfficialTargets | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    const ctl = new AbortController();
    get<OfficialTargets>("/official-targets", {}, ctl.signal).then(setData, (e) => { if (!ctl.signal.aborted) setErr(String((e as Error).message)); });
    return () => ctl.abort();
  }, []);
  return (
    <section className="card" aria-labelledby="official-heading" data-testid="official-targets">
      <h2 id="official-heading">Official test targets</h2>
      {data && <p className="hint">The {data.targets.length} challenge targets and what this tool has for each. <Info label="About this list" text="It is a coverage list, not a claim that the challenge is met." /></p>}
      {err && <p className="warn">The list is unavailable: {err}</p>}
      {data && (
        <details className="official-details">
          <summary>Show the five targets and their coverage</summary>
          <ul className="official-list">
            {data.targets.map((t: OfficialTarget) => (
              <li key={t.id} data-testid={`official-${t.id}`}>
                <p><b>{t.name}</b> <span className={`cov cov-${t.status}`} data-status={t.status}>{STATUS_TEXT[t.status] ?? t.status}</span></p>
                <p className="hint">{t.note}</p>
                {t.levels && (
                  <dl className="levels" data-testid={`levels-${t.id}`}>
                    {Object.entries(t.levels).map(([k, v]) => (
                      <div key={k} data-level={k}>
                        <dt><span data-code={k}>{LEVEL_TEXT[k] ?? k}</span>: <b className={v.value === true ? "okt" : v.value === false ? "badt" : "warn"}>{v.value === true ? "yes" : v.value === false ? "no" : "not established"}</b></dt>
                        <dd className="hint">{v.evidence}</dd>
                      </div>
                    ))}
                  </dl>
                )}
                {t.official_coordinates && (
                  <p className="hint">Official coordinates (as published, epoch not stated): RA <span className="mono">{t.official_coordinates.ra_text}</span>, Dec <span className="mono">{t.official_coordinates.dec_text}</span>.</p>
                )}
                {t.use_official_coordinates && (
                  <p className="hint"><button type="button" onClick={() => onUse(t.use_official_coordinates!)}>Use the official coordinates</button>{" "}
                    Fills the form with them, epoch {t.use_official_coordinates.epoch} and the stored SIMBAD proper motion. {t.use_official_coordinates.epoch_label}. Propagated, they land{" "}
                    {t.use_official_coordinates.derived_consistency.separation_from_preset_arcsec.toFixed(1)} arcsec from the preset ({t.use_official_coordinates.derived_consistency.label.toLowerCase()}).</p>
                )}
                <p className="hint">Evidence: {t.evidence.length ? t.evidence.map((e) => <span key={e} className="mono">{e} </span>) : "none stored"}</p>
              </li>
            ))}
          </ul>
          {data.stored_only && <p className="hint">This server runs in stored-only mode: only the presets can be analysed here.</p>}
        </details>
      )}
    </section>
  );
}

// The page shows plain words, not the internal level and status names (they stay in data attributes for the tests).
const STATUS_TEXT: Record<string, string> = {
  PRESET_WITH_STORED_EVIDENCE: "stored result available", PRESET_REFUSED_BY_DESIGN: "refused by design (saturated)", LIVE_RESOLVE_ONLY_NOT_TESTED: "live lookup only, not tested",
  NOT_COVERED: "not covered", SEE_LEVELS: "see the levels below",
};
const LEVEL_TEXT: Record<string, string> = {
  SEARCH_SUPPORTED: "Search works", OBSERVATIONS_AVAILABLE: "Stored cutouts on this server", TEMPORAL_VIEW_VERIFIED: "Time series checked", SPECTRAL_VIEW_VERIFIED: "Spectrum checked",
  SCIENTIFIC_MEASUREMENT_VALIDATED: "Brightness measurement validated",
};

// Props of the field-of-view control.
interface FovControlProps { value: string; onChange: (v: string) => void; limits: FovLimitsLite; storedOnly: boolean; disabled?: boolean }

// The field-of-view control: a slider and a number box that edit the same text, the default marked on both, and the sentence about what the choice costs.
// The sentence is a polite live region like the position notice, so a screen reader hears "unavailable" as soon as a non-default field is chosen.
export function FovControl({ value, onChange, limits, storedOnly, disabled }: FovControlProps) {
  const check = checkFov(value, limits);
  const notice = fovNotice(value, storedOnly, limits);
  const sliderValue = check.ok ? check.arcmin : limits.default_arcmin;
  return (
    <fieldset className="fov" data-testid="fov-control" disabled={disabled}>
      <legend>Field of view of the image series</legend>
      <div className="row">
        <label>Field of view, slider (arcmin)
          <input type="range" className="fov-range" min={limits.min_arcmin} max={limits.max_arcmin} step={limits.step_arcmin} value={sliderValue}
            onChange={(e) => onChange(e.target.value)} list="fov-ticks" aria-describedby="fov-help fov-status"
            aria-valuetext={`${fmtArcmin(sliderValue)}${sliderValue === limits.default_arcmin ? " (default)" : ""}`} data-testid="fov-range" />
          <datalist id="fov-ticks"><option value={limits.default_arcmin} label={`${limits.default_arcmin} (default)`} /></datalist>
        </label>
        <label>Field of view (arcmin)
          <input value={value} onChange={(e) => onChange(e.target.value)} inputMode="decimal" autoComplete="off" spellCheck={false}
            aria-describedby="fov-help fov-status" aria-invalid={check.ok ? undefined : true} data-testid="fov-input" />
        </label>
        <button type="button" onClick={() => onChange(String(limits.default_arcmin))} disabled={check.ok && check.isDefault}>Use the default ({limits.default_arcmin} arcmin)</button>
      </div>
      <p className="hint" id="fov-help">{limits.min_arcmin}–{limits.max_arcmin} arcmin. Larger fields follow faster sources but need a live archive request. A larger field means a bigger transfer from IRSA, so the run takes longer. A larger field can also reduce the epochs that can be used, and so change the answer: the default ({limits.default_arcmin} arcmin) is the one we recommend.</p>
      <p className="hint" id="fov-refresh" data-testid="fov-refresh">{FOV_REFRESH_NOTE}</p>
      <div className="posinfo" id="fov-status" role="status" aria-live="polite" data-testid="fov-status">
        {notice.kind !== "default" && <p className={notice.kind === "error" || notice.kind === "stored-only" ? "warn" : "hint"} data-kind={notice.kind}>{notice.text}</p>}
      </div>
    </fieldset>
  );
}


