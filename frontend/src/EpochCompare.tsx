// HIPPARCHUS: Compares two epochs of one target after the compatibility check.
// Pipeline stage: Challenge. Inputs: Analysis result, /explore/compat. Outputs: pair comparison view.
import { deltaMagText } from "./magnitude";
import { RATIO_NA, ratioNoiseDominated } from "./noiseNote";
import { useEffect, useState } from "react";
import { API, Analysis, Compat, CompatRow, Pair, observe } from "./api";
import { prefersReducedMotion } from "./imaging";
import CombinePanel from "./CombinePanel";
import { words } from "./typography";

// Compare any two epochs of an analysis. Whether two exposures may be compared is
// decided by the backend (compare.compatibility); this file only shows its answer.

// Formats a number to fixed decimals, or "n/a" when it is missing.
const fmt = (x: number | null | undefined, d = 2) => (x == null || !isFinite(x) ? "n/a" : x.toFixed(d));

// Compatibility of every other epoch with the reference epoch; null while loading or without a reference.
export function useCompat(r: Analysis | null, ref: string | null) {
  const [data, setData] = useState<Compat | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    setData(null); setErr(null);
    if (!ref || !r) return;
    return observe<Compat>(`/explore/compat/${r.analysis_id}/${encodeURIComponent(ref)}`, setData, setErr);
  }, [r?.analysis_id, ref]);
  return { data, err };
}

// The three ways two images can be compared.
type Mode = "side" | "blink" | "slider";
const MODES: { id: Mode; label: string }[] = [
  { id: "side", label: "Side by side" }, { id: "blink", label: "Blink" }, { id: "slider", label: "Before / after slider" },
];

// Props of the epoch compare view.
interface Props {
  r: Analysis;
  refId: string | null;
  onRef: (id: string) => void;
  compat: { data: Compat | null; err: string | null };
  onPair: (p: Pair) => void;
}

// Pick a reference epoch and compare it with another, side by side, blinking or with a slider.
export default function EpochCompare({ r, refId, onRef, compat, onPair }: Props) {
  const [other, setOther] = useState<string | null>(null);
  const [refusal, setRefusal] = useState<CompatRow | null>(null);
  const [mode, setMode] = useState<Mode>("side");
  useEffect(() => { setOther(null); setRefusal(null); }, [r.analysis_id, refId]);

  const rows = [...(compat.data?.others ?? [])].sort((a, b) => a.mjd - b.mjd);
  const nOk = rows.filter((x) => x.comparable && x.pair_id != null).length;
  const chosen = rows.find((x) => x.obs_id === other);
  const pair = chosen?.pair_id != null ? [...r.comparisons, ...r.null_tests].find((p) => p.pair_id === chosen.pair_id) : undefined;

  const pick = (row: CompatRow) => {
    if (!row.comparable || row.pair_id == null) { setOther(null); setRefusal(row); return; }
    setRefusal(null); setOther(row.obs_id);
    const p = [...r.comparisons, ...r.null_tests].find((q) => q.pair_id === row.pair_id);
    if (p) onPair(p);
  };

  return (
    <>
    <section className="card" aria-labelledby="cmp-h">
      <h2 id="cmp-h">Compare two epochs</h2>
      <p className="hint">Choose a first epoch here or in the timeline, then a second one. Epochs that cannot be compared with the first are greyed out
        and say why: HIPPARCHUS refuses the pair instead of drawing a difference that could be the star's spectrum.</p>
      <label>First epoch
        <select value={refId ?? ""} onChange={(e) => e.target.value && onRef(e.target.value)} className="wide-select">
          <option value="">Select an epoch…</option>
          {r.epochs.map((e) => (
            <option key={e.obs_id} value={e.obs_id}>{e.obs_id} · {e.date_obs.slice(0, 10)} · {fmt(e.wavelength_um, 3)} µm · {e.usable ? "usable" : "rejected"}</option>
          ))}
        </select>
      </label>

      {!refId && <p className="hint" role="status">No epoch selected yet.</p>}
      {refId && !compat.data && !compat.err && <p role="status">Checking which epochs can be compared with {refId}…</p>}
      {compat.err && <p className="err-inline" role="alert">Could not check compatibility ({compat.err}).</p>}

      {compat.data && (
        <>
          <p>{nOk} of {rows.length} other epochs can be compared with {refId}. Rule: same detector, wavelength at the star within {compat.data.max_dlambda_fraction} of a channel width, no rejected pixels.</p>
          {nOk === 0 && <p className="refuse"><b>No valid comparison exists for this epoch.</b> That is a result, not a failure.</p>}
          <div className="scroll cmp-scroll" tabIndex={0} role="region" aria-label="Epochs that can or cannot be compared with the first epoch">
            <table className="pairs cmp-table" data-testid="cmp-table">
              <caption className="sr-only">Epochs compared with {refId}. Greyed rows cannot be compared; select one to see why.</caption>
              <thead><tr><th>Epoch</th><th>Date (UTC)</th><th>Detector</th><th>λ at star (µm)</th><th>Δλ / limit (µm)</th><th>Status</th></tr></thead>
              <tbody>
                {rows.map((x) => {
                  const ok = x.comparable && x.pair_id != null;
                  return (
                    <tr key={x.obs_id} className={`${ok ? "" : "incompat"} ${other === x.obs_id ? "sel" : ""}`}>
                      <td><button className="link mono" aria-pressed={other === x.obs_id} aria-disabled={!ok}
                        aria-describedby={ok ? undefined : "cmp-refusal"} onClick={() => pick(x)}>{x.obs_id}</button></td>
                      <td>{x.date_obs.slice(0, 10)}</td><td>{x.detector}</td><td>{fmt(x.wavelength_um, 3)}</td>
                      <td>{fmt(x.dlambda_um, 3)} / {fmt(x.limit_um, 3)}</td>
                      <td className={ok ? "okt" : "badt"}>{ok ? (x.kind === "null_test" ? "comparable (same visit: null test)" : "comparable")
                        : x.comparable ? "no measured pair" : `refused: ${x.codes.map((c) => words(c)).join(", ")}`}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <div id="cmp-refusal" data-testid="cmp-refusal" aria-live="polite">
            {refusal && (
              <div className="err-inline" role="alert">
                <b>{refId} and {refusal.obs_id} cannot be compared.</b>
                {refusal.comparable
                  ? " They pass the wavelength rule, but the analysis holds no measured pair for them (photometry was refused, for example because of flagged pixels)."
                  : <ul>{refusal.reasons.map((m, i) => <li key={i}>{m}</li>)}</ul>}
              </div>
            )}
          </div>
        </>
      )}

      {pair && chosen && refId && (
        <div className="cmp-view" data-testid="cmp-view">
          <fieldset className="modes"><legend>View mode</legend>
            {MODES.map((m) => (
              <label key={m.id} className="check"><input type="radio" name="cmp-mode" checked={mode === m.id} onChange={() => setMode(m.id)} /> {m.label}</label>
            ))}
          </fieldset>
          <PairModes r={r} p={pair} mode={mode} />
          <ChangePanel p={pair} />
        </div>
      )}
    </section>
    <CombinePanel r={r} />
    </>
  );
}

// Draws the chosen comparison mode for one pair, with a fallback when an image fails.
function PairModes({ r, p, mode }: { r: Analysis; p: Pair; mode: Mode }) {
  const base = `${API}/analysis/${r.analysis_id}/pair/${p.pair_id}`;
  const ea = r.epochs.find((e) => e.obs_id === p.a), eb = r.epochs.find((e) => e.obs_id === p.b);
  const [fail, setFail] = useState(false);
  useEffect(() => setFail(false), [p.pair_id]);
  const label = (id: string, d?: string, lam?: number) => `${id}, ${d?.slice(0, 10) ?? ""}, ${fmt(lam, 3)} µm, ${r.detector}`;
  const la = label(p.a, ea?.date_obs, p.lambda_a_um), lb = label(p.b, eb?.date_obs, p.lambda_b_um);
  const alt = (which: string, l: string) => `SPHEREx cutout of the ${which} epoch (${l}), shown with the same brightness scale as the other epoch`;
  const onErr = () => setFail(true);
  return (
    <div>
      <p className="hint">Both images are on the earlier epoch's pixel grid (the later one is resampled onto it) and share one brightness scale, so a difference you see is a difference in the data.
        Earlier: {la}. Later: {lb}. Wavelength shift {fmt(Math.abs(p.lambda_a_um - p.lambda_b_um), 3)} µm, inside the allowed limit.</p>
      {fail && <p className="err-inline" role="alert">The images of this pair could not be loaded. Try again, or open the pair in the table above.</p>}
      {mode === "side" && (
        <div className="grid2">
          <figure><img src={`${base}/a.png`} alt={alt("earlier", la)} className="sky" onError={onErr} /><figcaption>Earlier: {la}</figcaption></figure>
          <figure><img src={`${base}/b.png`} alt={alt("later", lb)} className="sky" onError={onErr} /><figcaption>Later: {lb}</figcaption></figure>
        </div>
      )}
      {mode === "blink" && <Blink a={`${base}/a.png`} b={`${base}/b.png`} la={la} lb={lb} alt={alt} onErr={onErr} />}
      {mode === "slider" && <Slider a={`${base}/a.png`} b={`${base}/b.png`} la={la} lb={lb} alt={alt} onErr={onErr} />}
    </div>
  );
}

// Props shared by the blink and slider views.
interface ImgProps { a: string; b: string; la: string; lb: string; alt: (w: string, l: string) => string; onErr: () => void }

// Alternates the two images; it does not start by itself when reduced motion is asked for.
function Blink({ a, b, la, lb, alt, onErr }: ImgProps) {
  // Blinking never starts by itself for people who asked their system for less motion.
  const [on, setOn] = useState(!prefersReducedMotion());
  const [i, setI] = useState(0);
  useEffect(() => {
    if (!on) return;
    const id = setInterval(() => setI((k) => 1 - k), 700);
    return () => clearInterval(id);
  }, [on]);
  const shown = i === 0 ? { src: a, l: la, w: "earlier" } : { src: b, l: lb, w: "later" };
  return (
    <figure>
      <img src={shown.src} alt={alt(shown.w, shown.l)} className="sky" onError={onErr} />
      <figcaption aria-live="off"><b>{i === 0 ? "Earlier" : "Later"}:</b> {shown.l}</figcaption>
      <div className="pv-tools">
        <button aria-pressed={on} onClick={() => setOn(!on)}>{on ? "Stop blink" : "Blink"}</button>
        <button aria-pressed={!on && i === 0} onClick={() => { setOn(false); setI(0); }}>Earlier</button>
        <button aria-pressed={!on && i === 1} onClick={() => { setOn(false); setI(1); }}>Later</button>
      </div>
    </figure>
  );
}

// Shows the two images stacked with a slider that cuts one away.
function Slider({ a, b, la, lb, alt, onErr }: ImgProps) {
  // The later image lies under the earlier one; the slider sets how much of the earlier one is cut away on the right.
  const [v, setV] = useState(50);
  return (
    <figure className="slider">
      <div className="slide-box" data-testid="slide-box">
        <img src={b} alt={alt("later", lb)} className="sky" onError={onErr} />
        <img src={a} alt={alt("earlier", la)} className="sky top" style={{ clipPath: `inset(0 ${100 - v}% 0 0)` }} onError={onErr} />
        <span className="divider" style={{ left: `${v}%` }} aria-hidden="true" />
      </div>
      <label className="range">Divider position (left of it: earlier epoch, right: later epoch)
        <input type="range" min={0} max={100} step={1} value={v} onChange={(e) => setV(Number(e.target.value))}
          aria-valuetext={`${v} percent earlier epoch on the left, ${100 - v} percent later epoch on the right`} />
      </label>
      <figcaption>Left: earlier, {la}. Right: later, {lb}. Use the arrow keys, Home and End on the slider.</figcaption>
    </figure>
  );
}

// What changed between the two epochs, as measured. Nothing here is a classification:
// the thresholds of the backend are shown as flags, and the page says what they are not.
function ChangePanel({ p }: { p: Pair }) {
  const S = 140, mid = S / 2;
  const { dra, ddec, total } = p.centroid_shift_arcsec;
  const PIX = 6.15;
  const scale = (mid - 14) / Math.max(PIX, total * 1.2); // pixels per arcsec; East is left, North is up
  const ok = Number.isFinite(dra) && Number.isFinite(ddec);
  return (
    <div className="change" role="group" aria-label="Change summary for the selected pair">
      <h3>What changed</h3>
      <div className="change-grid">
        <div>
          <p className={p.changed ? "badt big" : "okt big"}>
            {p.changed ? `Brightness-change flag: ${fmt(p.significance, 1)}σ (nominal)` : `No brightness-change flag (${fmt(p.significance, 1)}σ, nominal)`}
          </p>
          <p>Later / earlier flux ratio: {ratioNoiseDominated(p.snr_a, p.snr_b) ? RATIO_NA : `×${fmt(p.flux_ratio, 2)}`} over {fmt(p.dt_days, 1)} days.{!ratioNoiseDominated(p.snr_a, p.snr_b) && deltaMagText(p.flux_ratio) ? ` In magnitudes: ${deltaMagText(p.flux_ratio)}.` : ""}</p>
          <p>{p.control_star
            ? `Control star in the same cutout: ×${fmt(p.control_star.ratio, 2)} (${fmt(p.control_star.significance, 1)}σ).`
            : "No control star in this cutout: the flag rests on formal errors only."}</p>
        </div>
        <figure>
          <svg viewBox={`0 0 ${S} ${S}`} className="centroid" role="img"
            aria-label={`Centroid shift between the epochs: ${fmt(dra, 2)} arcsec in RA and ${fmt(ddec, 2)} arcsec in Dec, ${fmt(total, 2)} arcsec in total; one pixel is ${PIX} arcsec.`}>
            <circle cx={mid} cy={mid} r={PIX * scale} className="pixring" />
            <line x1={mid} x2={mid} y1={6} y2={S - 6} className="axis" /><line x1={6} x2={S - 6} y1={mid} y2={mid} className="axis" />
            <text x={mid + 4} y={14} className="tick">N</text><text x={10} y={mid - 4} className="tick">E</text>
            {ok && <><line x1={mid} y1={mid} x2={mid - dra * scale} y2={mid - ddec * scale} className="shift" /><circle cx={mid - dra * scale} cy={mid - ddec * scale} r={3.5} className="shiftpt" /></>}
          </svg>
          <figcaption>Centroid shift {fmt(total, 2)}″ (dashed ring: one {PIX}″ pixel).</figcaption>
        </figure>
      </div>
      <p className="warn">Flags are measurements for human follow-up, not discoveries. The significance uses formal errors that have not been calibrated,
        a centroid shift is not a calibrated motion measurement, and a variable or moving source needs independent confirmation. Experimental: real data, method not yet validated.</p>
    </div>
  );
}
