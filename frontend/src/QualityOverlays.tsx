// HIPPARCHUS: Controls for the uncertainty and quality-flag overlays of the pixel viewer.
// Pipeline stage: Verify. Inputs: overlay state, aperture radii. Outputs: control widgets (display only).
import { useEffect, useId, useState } from "react";
import { EpochOverlays, observe } from "./api";
import {
  FLAG_LABEL, SIGMA_DISCLAIMER, SIGMA_LABEL, defaultPlane, overlayStatus, planeCounts, planeOptionLabel, planeRoleText, sigmaLegend,
} from "./overlays";

// The two opt-in overlays of the pixel viewer. Both are OFF at first; the data are fetched only when one is switched on, and they are the stored
// variance and the stored flag planes of the epoch, drawn as returned by the backend (display only: no value is computed here).

// State and setters of the quality overlays.
export interface OverlayControl {
  sigmaOn: boolean; flagOn: boolean; plane: string;
  data: EpochOverlays | null; loading: boolean; error: string | null;
  setSigma: (v: boolean) => void; setFlag: (v: boolean) => void; setPlane: (name: string) => void;
}

// Holds the overlay switches and loads the overlay data when one is turned on.
export function useOverlays(path: string | undefined): OverlayControl {
  const [sigmaOn, setSigma] = useState(false);
  const [flagOn, setFlag] = useState(false);
  const [plane, setPlane] = useState("");
  const [data, setData] = useState<EpochOverlays | null>(null);
  const [error, setError] = useState<string | null>(null);
  const wanted = !!path && (sigmaOn || flagOn);

  useEffect(() => {
    if (!wanted || !path || data) return;
    setError(null);
    return observe<EpochOverlays>(path, (d) => { setData(d); setPlane((cur) => cur || defaultPlane(d.flags.planes)); }, setError);
  }, [wanted, path, data]);

  return { sigmaOn, flagOn, plane, data, loading: wanted && !data && !error, error, setSigma, setFlag, setPlane };
}

// The checkboxes and flag-plane choice for the quality overlays.
export default function OverlayControls({ c, rAp, annulus }: { c: OverlayControl; rAp: number; annulus: [number, number] }) {
  const id = useId();
  const status = overlayStatus({ sigmaOn: c.sigmaOn, flagOn: c.flagOn, plane: c.plane, data: c.data, loading: c.loading, error: c.error });
  const u = c.data?.uncertainty;
  const f = c.data?.flags;
  const p = f?.planes.find((q) => q.name === c.plane);
  return (
    <fieldset className="pv-ov" data-testid="overlay-controls">
      <legend>Overlays (display only, off by default)</legend>
      <label className="check"><input type="checkbox" checked={c.sigmaOn} onChange={(e) => c.setSigma(e.target.checked)} data-testid="ov-sigma" /> {SIGMA_LABEL}</label>
      <p className="hint">{SIGMA_DISCLAIMER}</p>
      {c.sigmaOn && u?.available && (
        <p className="hint" data-testid="ov-sigma-legend">{sigmaLegend(u)} {u.note}</p>
      )}
      <label className="check"><input type="checkbox" checked={c.flagOn} onChange={(e) => c.setFlag(e.target.checked)} data-testid="ov-flag" /> {FLAG_LABEL}</label>
      {c.flagOn && f?.available && f.planes.length > 0 && (
        <div className="pv-ov-plane">
          <label htmlFor={`${id}-plane`}>Flag plane (one at a time)</label>
          <select id={`${id}-plane`} value={c.plane} onChange={(e) => c.setPlane(e.target.value)} data-testid="ov-plane">
            {f.planes.map((q) => <option key={q.name} value={q.name}>{planeOptionLabel(q)}</option>)}
          </select>
          {p && (
            <dl className="pv-ov-dl" data-testid="ov-plane-info">
              <dt>Meaning</dt><dd>{p.meaning}</dd>
              {p.pipeline_definition && <><dt>Pipeline definition</dt><dd>{p.pipeline_definition}</dd></>}
              <dt>Role here</dt><dd>{planeRoleText(p)}</dd>
              <dt>Pixels</dt><dd>{c.data && planeCounts(p, c.data.geometry)}</dd>
            </dl>
          )}
          <ul className="pv-ov-key" aria-label="Outline key">
            <li>
              <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true"><rect x="2" y="2" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeDasharray="4 3" /></svg>
              <span>Dashed outline: a pixel with this flag set, outside the aperture.</span>
            </li>
            <li>
              <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true"><rect x="2" y="2" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeDasharray="4 3" /><rect x="7" y="7" width="8" height="8" fill="none" stroke="currentColor" strokeWidth="2" /></svg>
              <span>Dashed outline with a solid inner square: flagged and inside the aperture (r = {rAp} px; sky annulus {annulus[0]}–{annulus[1]} px).</span>
            </li>
            <li>
              <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true"><path d="M2 2 L20 20 M2 20 L20 2" stroke="currentColor" strokeWidth="2" /></svg>
              <span>Crossed lines: masked by the quality rules (the “Hatch masked pixels” option), which is a separate thing.</span>
            </li>
          </ul>
          <p className="hint">{f.note}</p>
        </div>
      )}
      <p className="pv-ov-status" role="status" aria-live="polite" data-testid="overlay-status">{status}</p>
    </fieldset>
  );
}
