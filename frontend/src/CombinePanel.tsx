// HIPPARCHUS: Panel for the exploratory image combination, co-added spectrum and predicted-motion overlay.
// Pipeline stage: Explain. Inputs: Analysis result. Outputs: combination views (exploratory).
import { useEffect, useMemo, useState } from "react";
import type { Analysis } from "./api";
import {
  CombineBackground, CombineOp, CombineRequest, CombineResponse, combineImageUrl, combineUrl, compatNotice, fmtNum, needsExactlyTwo, observeUrl, selectionProblem,
} from "./combine";
import MotionOverlay, { MotionNotice } from "./MotionOverlay";
import "./combine.css";

// Combine epochs: co-add (sum), mean, difference A - B and significance map of two or more epochs of one analysis, after the backend put them on one
// pixel grid. EXPLORATORY VISUALISATION: it never produces a measurement. The only measurements are the valid pairs of the comparison view.
//   <CombinePanel r={analysis} />       mounted by EpochCompare.tsx; props: the finished Analysis. Calls /api/combine/{analysis_id}... (api_combine.py).

const OPS: { id: CombineOp; label: string; help: string }[] = [
  { id: "sum", label: "Sum (co-add)", help: "inverse-variance weighted co-add when every pixel has a variance" },
  { id: "mean", label: "Mean", help: "plain average of the images" },
  { id: "difference", label: "Difference A − B", help: "exactly two epochs; each image's median level is removed first" },
  { id: "significance", label: "Significance map", help: "exactly two epochs; (A − B) divided by its own noise, pixel by pixel" },
];

const fmt = fmtNum;

const LEGEND_BG: Record<string, string> = {
  flux: "linear-gradient(90deg, #000, #fff)",
  diff: "linear-gradient(90deg, #053061, #92c5de, #f7f7f7, #f4a582, #67001f)",
  z: "linear-gradient(90deg, #053061, #92c5de, #f7f7f7, #f4a582, #67001f)",
};

// Controls for combining chosen epochs (sum, mean, difference, significance) and the result.
export default function CombinePanel({ r }: { r: Analysis }) {
  const [chosen, setChosen] = useState<string[]>([]);
  const [op, setOp] = useState<CombineOp>("sum");
  const [background, setBackground] = useState<CombineBackground>("median");
  const [common, setCommon] = useState(false);
  const [request, setRequest] = useState<CombineRequest | null>(null);
  const [data, setData] = useState<CombineResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [showMotion, setShowMotion] = useState(true);

  useEffect(() => { setChosen([]); setRequest(null); setData(null); setErr(null); }, [r.analysis_id]);

  const problem = selectionProblem(chosen.length, op);
  const toggle = (id: string) => setChosen((c) => (c.includes(id) ? c.filter((x) => x !== id) : [...c, id]));

  const run = () => {
    if (problem) return;
    setRequest({ epochs: chosen, op, background, commonScale: common });
  };

  useEffect(() => {
    setData(null); setErr(null);
    if (!request) return;
    return observeUrl<CombineResponse>(combineUrl(r.analysis_id, request), setData, setErr);
  }, [request, r.analysis_id]);

  const status = err ? `Could not combine: ${err}` : request && !data ? "Combining the epochs…"
    : data ? `Result ready: ${OPS.find((o) => o.id === data.op)?.label ?? data.op} of ${data.epochs.length} epochs; ${data.stats.n_valid} of ${data.stats.n_pixels} pixels valid.`
    : problem && chosen.length ? problem : "Choose epochs, an operation, then press Show.";

  return (
    <section className="card cb" aria-labelledby="cb-h" data-testid="combine-panel">
      <h2 id="cb-h">Combine epochs (exploratory)</h2>
      <p className="cb-notice" role="note" data-testid="combine-notice">
        <b>Exploratory visualisation, not a measurement.</b> This view adds, averages or subtracts the images of any epochs after resampling them onto one pixel grid, to look at them.
        It does not apply the rule that makes two exposures comparable; the measurements of this tool are only the valid pairs of the comparison above.
      </p>
      <form onSubmit={(e) => { e.preventDefault(); run(); }}>
        <fieldset className="cb-epochs"><legend>Epochs to combine ({chosen.length} chosen)</legend>
          {r.epochs.map((e) => (
            <label key={e.obs_id} className="check">
              <input type="checkbox" checked={chosen.includes(e.obs_id)} onChange={() => toggle(e.obs_id)} />
              {" "}<span className="mono">{e.obs_id}</span> · {e.date_obs.slice(0, 10)} · {fmt(e.wavelength_um, 3)} µm{e.usable ? "" : " · rejected"}
            </label>
          ))}
        </fieldset>
        <div className="cb-opts">
          <fieldset><legend>Operation</legend>
            {OPS.map((o) => (
              <label key={o.id} className="check" title={o.help}><input type="radio" name="cb-op" checked={op === o.id} onChange={() => setOp(o.id)} /> {o.label}</label>
            ))}
          </fieldset>
          <label>Background level
            <select value={background} onChange={(e) => setBackground(e.target.value as CombineBackground)} disabled={!needsExactlyTwo(op)}>
              <option value="median">remove each image's median (difference, significance)</option>
              <option value="none">keep as is</option>
            </select>
          </label>
          <label className="check"><input type="checkbox" checked={common} onChange={(e) => setCommon(e.target.checked)} disabled={needsExactlyTwo(op)} /> Common brightness scale with the epochs</label>
          <button type="submit" disabled={!!problem}>Show</button>
        </div>
        <p className="hint">{OPS.find((o) => o.id === op)?.help}. {problem && chosen.length > 0 ? <span className="badt">{problem}</span> : null}</p>
      </form>
      <p role="status" aria-live="polite" data-testid="combine-status">{status}</p>
      {err && <p className="err-inline" role="alert">Could not combine these epochs: {err}</p>}
      {data && <CombineResult data={data} request={request!} showMotion={showMotion} onMotion={setShowMotion} />}
    </section>
  );
}

// Shows one combined image with its numbers and the optional motion overlay.
export function CombineResult({ data, request, showMotion, onMotion }: { data: CombineResponse; request: CombineRequest; showMotion: boolean; onMotion: (v: boolean) => void }) {
  const [ny, nx] = data.shape;
  const url = useMemo(() => combineImageUrl(data.analysis_id, request, "result"), [data.analysis_id, request]);
  const vurl = useMemo(() => combineImageUrl(data.analysis_id, request, "valid"), [data.analysis_id, request]);
  const d = data.display;
  const opLabel = OPS.find((o) => o.id === data.op)?.label ?? data.op;
  const excl = data.excluded_pixels;
  return (
    <div data-testid="combine-result">
      <p className={`cb-notice ${data.visual_only ? "" : "ok"}`} role="note" data-testid="compat-notice">
        <b>{compatNotice(data)}</b>
        {data.visual_only && data.compat.mixes_detectors && " Visual only, not a measurement: the epochs come from different detectors."}
      </p>
      {data.warnings.map((w, i) => <p key={i} className="cb-warn">{w}</p>)}
      {data.notes.map((w, i) => <p key={`n${i}`} className="hint">{w}</p>)}
      {data.measured_pair_id != null && <p className="hint">These two epochs form a measured valid pair (pair {data.measured_pair_id}); its numbers are in the comparison above, not here.</p>}
      <div className="cb-grid">
        <figure>
          <div className="cb-img">
            <img src={url} alt={`${opLabel} of ${data.epochs.map((e) => e.obs_id).join(", ")} on the grid of ${data.ref}, ${nx} by ${ny} pixels. Exploratory, not a measurement.`} />
            {showMotion && <MotionOverlay motion={data.motion} shape={data.shape} />}
          </div>
          <figcaption>{opLabel}, grid of {data.ref} ({d.scale === "common" ? "common scale with the epochs" : d.scale === "fixed" ? "fixed scale" : "scale of this image"}). Ring: the target position.</figcaption>
          <div className="cb-legend" data-testid="legend">
            <span>{fmt(d.lo)}</span><i style={{ background: LEGEND_BG[d.kind] }} aria-hidden="true" /><span>{fmt(d.hi)}</span>
            <span>{d.unit}{d.stretch === "asinh" ? ", asinh stretch" : ""}</span>
          </div>
        </figure>
        <figure>
          <div className="cb-img"><img src={vurl} alt={`Validity map: how many of the ${data.epochs.length} epochs contribute to each pixel (0 = none, dark; all = bright).`} /></div>
          <figcaption>Validity map: epochs contributing per pixel (0 to {data.epochs.length}).</figcaption>
        </figure>
        <div>
          <table className="cb-stats"><caption className="sr-only">Statistics of the combined image</caption>
            <tbody>
              <tr><th scope="row">Pixels</th><td>{data.stats.n_pixels}</td></tr>
              <tr><th scope="row">Valid</th><td>{data.stats.n_valid} ({(100 * data.stats.valid_fraction).toFixed(1)}%)</td></tr>
              <tr><th scope="row">Median</th><td>{fmt(data.stats.median)} {d.unit}</td></tr>
              <tr><th scope="row">Robust scatter</th><td>{fmt(data.stats.robust_sigma)} {d.kind === "z" ? "(about 1 for noise alone)" : d.unit}</td></tr>
              {data.stats.max_abs_z != null && <tr><th scope="row">Largest |z|</th><td>{fmt(data.stats.max_abs_z, 2)}</td></tr>}
              <tr><th scope="row">Weights</th><td>{data.weights_used}</td></tr>
            </tbody>
          </table>
          {data.motion.objects.length > 0 && (
            <label className="check"><input type="checkbox" checked={showMotion} onChange={(e) => onMotion(e.target.checked)} /> Show predicted positions (stored proper motion)</label>
          )}
        </div>
      </div>
      <MotionNotice motion={data.motion} />
      <details>
        <summary>Compatibility facts and excluded pixels</summary>
        <p>Detectors: {data.compat.detectors.join(", ")}. Wavelengths at the target span {fmt(data.compat.wavelength_span_um, 3)} µm (half a channel is {fmt(data.compat.half_channel_limit_um, 3)} µm).
          Dates span {data.compat.mjd_span_days.toFixed(1)} days; the closest two epochs are {data.compat.min_separation_days.toFixed(2)} days apart
          ({data.compat.n_same_visit_pairs} same-visit pairs). Measurement rule passed by every pair: {data.compat.passes_measurement_rule ? "yes" : "no"}.</p>
        <div className="scroll">
          <table className="pairs cx-table">
            <caption className="sr-only">Pixels left out of the combination, by epoch and reason. Flag planes counted as bad: {data.bad_planes.join(", ")}.</caption>
            <thead><tr><th>Epoch</th><th>Flagged</th><th>Outside the footprint</th><th>Not finite</th><th>No variance</th></tr></thead>
            <tbody>{excl.map((x) => <tr key={x.obs_id}><td className="mono">{x.obs_id}</td><td>{x.flagged}</td><td>{x.outside_footprint}</td><td>{x.nonfinite}</td><td>{x.no_variance}</td></tr>)}</tbody>
          </table>
        </div>
        <p className="hint">Flagged means a bad flag plane ({data.bad_planes.join(", ")}) at that pixel.</p>
      </details>
    </div>
  );
}
