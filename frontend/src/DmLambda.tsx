import { num } from "./typography";
import { useMemo, useState } from "react";
import type { Analysis } from "./api";
import { DM_CAPTION, DM_MIN_POINTS, baselines, bandHalf, defaultBaseline, dmPoints, enough, fallbackCaption, lamRange, spanCaption, type DmPair, type DmPoint } from "./dmLambda";
import { ticks } from "./magCurve";
import { chartHeight, useChartWidth } from "./useChartWidth";
import { headlinePair } from "./verdict";

const M = { l: 62, r: 16, t: 14, b: 44 };

/** EXPERIMENTAL (Tools only): the change in magnitude of each pair against wavelength, with its error and the calibration allowance as a band. It shows the data, not the cause. */
export function DmLambda({ r }: { r: Analysis }) {
  const all = useMemo(() => dmPoints(r.comparisons as unknown as DmPair[]), [r]);
  const { groups, noGap } = useMemo(() => baselines(all), [all]);
  const hp = headlinePair(r);
  const def = defaultBaseline(groups, hp ? `${hp.a}|${hp.b}` : null);
  const [picked, setPicked] = useState<number | null>(null);
  const cur = groups.find((g) => g.days === picked) ?? def?.group ?? null;
  const pts = cur?.points ?? [];
  const band = bandHalf(pts);
  const fell = !!def && def.fellBack && cur === def.group;
  const most = groups.reduce((m, g) => Math.max(m, g.points.length), 0);
  return (
    <section className="dm-lambda" data-testid="dm-lambda" aria-labelledby="dml-h">
      <h3 id="dml-h" className="cases-h">Change in magnitude against wavelength <span className="exp-tag" data-testid="dm-experimental">EXPERIMENTAL</span></h3>
      {!cur || !enough(pts)
        ? <p className="hint" role="status" data-testid="dm-too-few">{cur ? `Too few good pairs at this time gap (${cur.label}): ` : "Too few good pairs at any single time gap: "}drawing needs at least {DM_MIN_POINTS} pairs at two or more wavelengths with the same time gap, and {cur ? `this time gap has ${pts.length}` : `the largest has ${most}`}.</p>
        : <>
          <Plot pts={pts} band={band} />
          <p className="hint" data-testid="dm-span">{fell && def?.headlineLabel ? `${fallbackCaption(def.headlineLabel, cur.label, pts.length)} ` : ""}{spanCaption(cur.label, pts.length)}{groups.length > 1 || noGap > 0 ? ` Pairs with a different time gap are not mixed in${noGap > 0 ? `; ${noGap} pair${noGap === 1 ? " has" : "s have"} no stored time gap and ${noGap === 1 ? "is" : "are"} not drawn` : ""}.` : ""}</p>
        </>}
      {groups.length > 1 && <div role="group" aria-label="Time gap shown" className="seg dm-baselines">{groups.map((g) => <button key={g.days} type="button" data-testid={`dm-baseline-${g.days}`} aria-pressed={g.days === cur?.days} onClick={() => setPicked(g.days)}>{g.label} ({g.points.length})</button>)}</div>}
      <p className="hint" data-testid="dm-caption">{DM_CAPTION}</p>
    </section>
  );
}

// SVG plot of magnitude change against wavelength, with the allowed band.
function Plot({ pts, band }: { pts: DmPoint[]; band: number | null }) {
  const [W, ref] = useChartWidth(), H = chartHeight(W, 260), [LAM_MIN, LAM_MAX] = lamRange(pts);
  const lo = Math.min(...pts.map((p) => p.dm - (p.err ?? 0)), -(band ?? 0)), hi = Math.max(...pts.map((p) => p.dm + (p.err ?? 0)), band ?? 0);
  const pad = (hi - lo || 0.1) * 0.1, yMin = lo - pad, yMax = hi + pad;
  const x = (l: number) => M.l + ((l - LAM_MIN) / (LAM_MAX - LAM_MIN)) * (W - M.l - M.r);
  const y = (m: number) => M.t + ((yMax - m) / (yMax - yMin)) * (H - M.t - M.b);   // a positive change in magnitude is a dimming: it is drawn lower
  const text = `${pts.length} pairs, change in AB magnitude against wavelength from ${LAM_MIN.toFixed(1)} to ${LAM_MAX.toFixed(1)} µm. Positive means the star is fainter in the later photo.`;
  const xt = ticks(LAM_MIN, LAM_MAX, W < 520 ? 3 : 5);
  return (
    <figure className="series" ref={ref as React.RefObject<HTMLElement>}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={text}>
        {band !== null && <rect className="band" x={M.l} width={W - M.l - M.r} y={y(band)} height={Math.max(0, y(-band) - y(band))} data-testid="dm-band" />}
        {ticks(yMin, yMax).map((v) => <g key={`y${v}`}><line x1={M.l} x2={W - M.r} y1={y(v)} y2={y(v)} className="grid" /><text x={M.l - 6} y={y(v) + 4} textAnchor="end" className="tick">{num(v, 2)}</text></g>)}
        {xt.map((l) => <g key={l}><line x1={x(l)} x2={x(l)} y1={M.t} y2={H - M.b} className="grid" /><text x={x(l)} y={H - M.b + 16} textAnchor="middle" className="tick">{+l.toFixed(2)}</text></g>)}
        <text x={(M.l + W - M.r) / 2} y={H - 4} textAnchor="middle" className="tick">Wavelength (µm)</text>
        <text transform={`translate(14 ${(M.t + H - M.b) / 2}) rotate(-90)`} textAnchor="middle" className="tick">Change in AB magnitude (fainter is down)</text>
        {pts.map((p) => <g key={p.id}>
          {p.err ? <line x1={x(p.lam)} x2={x(p.lam)} y1={y(p.dm - p.err)} y2={y(p.dm + p.err)} className="err" /> : null}
          <circle cx={x(p.lam)} cy={y(p.dm)} r={5} className="pt ok" data-testid="dm-point"><title>{`${p.lam.toFixed(2)} µm: ${p.dm >= 0 ? "+" : "−"}${Math.abs(p.dm).toFixed(3)} mag${p.err ? ` ± ${p.err.toFixed(3)}` : ""}${p.dtDays !== null ? `, ${p.dtDays.toFixed(0)} days apart` : ""}`}</title></circle>
        </g>)}
      </svg>
      <figcaption className="hint">Each point is one compared pair. The light band is the calibration allowance in magnitudes.</figcaption>
      <details data-testid="dm-table"><summary>The same numbers as a table</summary>
        <table><thead><tr><th scope="col">Wavelength (µm)</th><th scope="col">Change (mag)</th><th scope="col">Error (mag)</th><th scope="col">Days apart</th></tr></thead>
          <tbody>{pts.map((p) => <tr key={p.id}><td>{p.lam.toFixed(3)}</td><td>{num(p.dm, 3)}</td><td>{p.err !== null ? p.err.toFixed(3) : "—"}</td><td>{p.dtDays !== null ? p.dtDays.toFixed(0) : "—"}</td></tr>)}</tbody></table>
      </details>
    </figure>
  );
}
