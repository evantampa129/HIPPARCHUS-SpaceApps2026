// HIPPARCHUS: Exploratory co-added spectrum of one analysis.
// Pipeline stage: Explain. Inputs: Analysis result. Outputs: spectrum plot (exploratory, not a detection).
import { useEffect, useMemo, useState } from "react";
import type { Analysis } from "./api";
import { download } from "./imaging";
import { SpectrumBin, SpectrumCoadd, dateToMjd, observeUrl, pad, spectrumCsv, spectrumUrl, ticks } from "./combine";
import "./combine.css";

// On-the-fly co-added spectrum of the analysed target: the measured exposures of each detector, combined in wavelength bins with inverse-variance
// weights, shown with its uncertainty. The exposures were taken at DIFFERENT TIMES, so for a variable star this is not a snapshot; the date range is
// shown and a time window can be chosen. The per-exposure spectrum of SpectralExplorer stays as it is.
//   <CoaddSpectrum res={analysis} />      mounted by SpectralExplorer.tsx; calls /api/combine/{analysis_id}/spectrum (api_combine.py)
//   <CoaddView sp={response} unit="mjy" /> the same view from an answer already in hand (used by the tests)

const W = 640, H = 300, L = 70, R = 14, T = 14, B = 46;

// Loads and shows the co-added spectrum of one analysis.
export default function CoaddSpectrum({ res }: { res: Analysis }) {
  const [sp, setSp] = useState<SpectrumCoadd | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [binText, setBinText] = useState("");
  const [win, setWin] = useState("all");           // "all", "w<i>" (a window of the answer) or "custom"
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [unit, setUnit] = useState<"mjy" | "native">("mjy");
  const [windows, setWindows] = useState<SpectrumCoadd["windows"]>([]);

  const bin = binText.trim() === "" ? null : Number(binText);
  const binBad = bin !== null && !(Number.isFinite(bin) && bin > 0 && bin <= 2);
  const range = useMemo<[number | null, number | null]>(() => {
    if (win === "all") return [null, null];
    if (win.startsWith("w")) { const w = windows[Number(win.slice(1))]; return w ? [w.mjd_min, w.mjd_max] : [null, null]; }
    const a = dateToMjd(from), b = dateToMjd(to);
    return [Number.isFinite(a) ? a : null, Number.isFinite(b) ? b + 1 : null];   // the end date is included: up to the end of that day
  }, [win, windows, from, to]);

  useEffect(() => { setWin("all"); setWindows([]); }, [res.analysis_id]);
  useEffect(() => {
    setSp(null); setErr(null);
    if (binBad) return;
    return observeUrl<SpectrumCoadd>(spectrumUrl(res.analysis_id, { binUm: bin, mjdMin: range[0], mjdMax: range[1] }),
      (v) => { setSp(v); if (win === "all") setWindows(v.windows); }, setErr);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [res.analysis_id, bin, binBad, range[0], range[1]]);

  const status = binBad ? "The bin width must be a number between 0 and 2 µm." : err ? `Could not build the co-added spectrum: ${err}`
    : !sp ? "Co-adding the measured exposures…" : sp.bins.length ? `Co-added spectrum ready: ${sp.bins.length} wavelength bins from ${sp.n_used} exposures.` : "No exposure is left to co-add (see below why each one was left out).";

  return (
    <section className="card cb-spec" aria-labelledby="coadd-h" data-testid="coadd-spectrum">
      <h2 id="coadd-h">Co-added spectrum per detector (exploratory)</h2>
      <p className="cb-notice" role="note" data-testid="coadd-notice">
        <b>Co-add of measurements taken at different times.</b> {sp?.date_min ? `These exposures span ${sp.date_min} to ${sp.date_max}. ` : ""}
        A variable star's spectrum is not a snapshot: restrict the time window to limit the mixing. This view is exploratory; it is neither a calibrated spectrum nor a measurement
        of the star at one moment. It only adds up the per-exposure measurements that the plots above show one by one.
      </p>
      <div className="cb-opts">
        <label>Time window
          <select value={win} onChange={(e) => setWin(e.target.value)}>
            <option value="all">All dates</option>
            {windows.map((w, i) => <option key={i} value={`w${i}`}>{w.date_min} to {w.date_max} ({w.n} exposures)</option>)}
            <option value="custom">Custom dates…</option>
          </select>
        </label>
        {win === "custom" && (
          <>
            <label>From (YYYY-MM-DD)<input value={from} onChange={(e) => setFrom(e.target.value)} placeholder="2025-08-01" inputMode="numeric" /></label>
            <label>To (YYYY-MM-DD)<input value={to} onChange={(e) => setTo(e.target.value)} placeholder="2026-02-01" inputMode="numeric" /></label>
          </>
        )}
        <label>Bin width (µm, empty: one channel)<input value={binText} onChange={(e) => setBinText(e.target.value)} inputMode="decimal" aria-invalid={binBad} style={{ width: "6rem" }} /></label>
        <fieldset className="units"><legend>Flux unit (default: mJy in aperture)</legend>
          <label className="check"><input type="radio" name="coadd-unit" checked={unit === "mjy"} onChange={() => setUnit("mjy")} /> mJy in aperture</label>
          <label className="check"><input type="radio" name="coadd-unit" checked={unit === "native"} onChange={() => setUnit("native")} /> MJy/sr summed over aperture pixels</label>
        </fieldset>
        <button disabled={!sp || !sp.bins.length} onClick={() => sp && download(new Blob([spectrumCsv(sp, new Date().toISOString(), unit)], { type: "text/csv;charset=utf-8" }), `hipparchus_coadd_spectrum_${res.analysis_id}.csv`)}>
          Download this spectrum (CSV)
        </button>
      </div>
      <p role="status" aria-live="polite" data-testid="coadd-status">{status}</p>
      {err && <p className="err-inline" role="alert">{err}</p>}
      {sp && <CoaddView sp={sp} unit={unit} />}
    </section>
  );
}

// Draws the co-added spectrum in the chosen flux unit.
export function CoaddView({ sp, unit }: { sp: SpectrumCoadd; unit: "mjy" | "native" }) {
  const val = (b: SpectrumBin) => (unit === "mjy" ? b.flux_mjy : b.flux);
  const errv = (b: SpectrumBin) => (unit === "mjy" ? b.flux_err_mjy : b.flux_err);
  const bins = sp.bins.filter((b) => val(b) != null && errv(b) != null);
  const dets = sp.detectors;
  const lr = bins.length ? pad(Math.min(...bins.map((b) => b.lambda_lo_um)), Math.max(...bins.map((b) => b.lambda_hi_um))) : ([0, 1] as [number, number]);
  const fr = bins.length ? pad(Math.min(...bins.map((b) => (val(b) as number) - (errv(b) as number))), Math.max(...bins.map((b) => (val(b) as number) + (errv(b) as number)))) : ([0, 1] as [number, number]);
  const X = (l: number) => L + ((l - lr[0]) / (lr[1] - lr[0])) * (W - L - R);
  const Y = (f: number) => H - B - ((f - fr[0]) / (fr[1] - fr[0])) * (H - T - B);
  const unitLabel = unit === "mjy" ? "mJy in aperture (not total flux)" : "MJy/sr summed over aperture pixels";
  return (
    <div data-testid="coadd-view">
      <figure className="plot">
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Co-added flux versus wavelength: ${bins.length} bins of ${sp.n_used} exposures taken between ${sp.date_min ?? "n/a"} and ${sp.date_max ?? "n/a"}, in ${unitLabel}.`}>
          <rect x={L} y={T} width={W - L - R} height={H - T - B} className="frame" />
          {ticks(lr[0], lr[1]).map((v) => <g key={`x${v}`}><line x1={X(v)} x2={X(v)} y1={H - B} y2={H - B + 5} stroke="currentColor" /><text x={X(v)} y={H - B + 18} textAnchor="middle">{v}</text></g>)}
          {ticks(fr[0], fr[1]).map((v) => <g key={`y${v}`}><line x1={L} x2={W - R} y1={Y(v)} y2={Y(v)} className="grid" /><text x={L - 8} y={Y(v) + 4} textAnchor="end">{Math.abs(v) >= 1e4 || (v !== 0 && Math.abs(v) < 1e-2) ? v.toExponential(1) : v}</text></g>)}
          <text x={(L + W - R) / 2} y={H - 6} textAnchor="middle" className="lab">Wavelength (µm)</text>
          <text transform={`translate(14 ${(T + H - B) / 2}) rotate(-90)`} textAnchor="middle" className="lab">{unit === "mjy" ? "Flux in aperture (mJy)" : "Flux (MJy/sr summed over aperture pixels)"}</text>
          {bins.map((b, i) => (
            <g key={`${b.detector}${i}`}>
              <title>{`${b.detector}  ${b.lambda_um.toFixed(4)} µm\n${b.n} exposures, ${b.date_min} to ${b.date_max}\nflux = ${(val(b) as number).toPrecision(5)} ± ${(errv(b) as number).toPrecision(2)}`}</title>
              <line x1={X(b.lambda_lo_um)} x2={X(b.lambda_hi_um)} y1={Y(val(b) as number)} y2={Y(val(b) as number)} className="bwl" />
              <line x1={X(b.lambda_um)} x2={X(b.lambda_um)} y1={Y((val(b) as number) - (errv(b) as number))} y2={Y((val(b) as number) + (errv(b) as number))} className="eb" />
              <circle cx={X(b.lambda_um)} cy={Y(val(b) as number)} r={3 + Math.min(4, Math.log2(b.n))} />
            </g>
          ))}
        </svg>
        <figcaption>Inverse-variance weighted mean of the exposures in each wavelength bin ({dets.join(", ")}); vertical bars: formal 1σ error of the mean (it does not contain variability);
          horizontal dashes: the bin. A larger dot means more exposures. Exposures were taken at different times.</figcaption>
      </figure>
      <p className="hint">{sp.n_used} of {sp.n_input} exposures used{sp.excluded.length ? ` (${sp.excluded.length} left out: ${[...new Set(sp.excluded.map((e) => e.reason.split(":")[0]))].join("; ")})` : ""}.
        {" "}{sp.n_empty_bins} empty bins between the first and last bin are not drawn.</p>
      <details>
        <summary>Binned values (table)</summary>
        <div className="scroll">
          <table className="pairs cx-table" tabIndex={0}>
            <caption className="sr-only">Co-added flux per wavelength bin ({unitLabel})</caption>
            <thead><tr><th>Detector</th><th>λ (µm)</th><th>Exposures</th><th>Flux</th><th>Error</th><th>χ²/ν</th><th>Dates</th></tr></thead>
            <tbody>{sp.bins.map((b, i) => (
              <tr key={i}><td>{b.detector}</td><td>{b.lambda_um.toFixed(4)}</td><td>{b.n}</td><td>{val(b) == null ? "n/a" : (val(b) as number).toPrecision(5)}</td>
                <td>{errv(b) == null ? "n/a" : (errv(b) as number).toPrecision(2)}</td><td>{(unit === "mjy" ? b.chi2_red_mjy : b.chi2_red)?.toFixed(2) ?? "n/a"}</td><td>{b.date_min} to {b.date_max}</td></tr>
            ))}</tbody>
          </table>
        </div>
      </details>
      <p className="hint">One analysis holds one detector; to see all six detector arrays, analyse the target once per detector and pass the other analysis ids to the endpoint (the page shows the detector of this analysis only).</p>
    </div>
  );
}
