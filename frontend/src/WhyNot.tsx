// HIPPARCHUS: the "Why not?" panel of a refused pair: the wavelength shift drawn on the filter axis and the flagged pixels drawn on the star, so a refusal is a visible result.
// Inputs: the two trust-map epochs, GET /explore/compat/{aid}/{obs_id} (the allowed shift) and GET /explore/pixels/{aid}/epoch/{obs_id}/overlays (the flagged pixels). Display only.
import { useEffect, useState } from "react";
import { Compat, EpochOverlays, observe } from "./api";
import { overlaysPath } from "./overlays";
import type { TrustCell, TrustEpoch } from "./trustMap";
import { FlagDrawing, flagDrawing, flagSentence, wavelengthDrawing, wavelengthSentence } from "./whyNot";

// Draws the wavelength gap of a refused pair against the filter limit.
function WavelengthPlot({ a, b, limit }: { a: TrustEpoch; b: TrustEpoch; limit: number }) {
  const d = wavelengthDrawing({ wavelength_a: a.wavelength_um as number, wavelength_b: b.wavelength_um as number, limit_um: limit });
  return (
    <figure className="why-fig" data-testid="why-wavelength">
      <svg viewBox={`0 0 ${d.W} 70`} role="img" aria-label={wavelengthSentence(d)}>
        <rect x={d.bandLo} y={18} width={d.bandHi - d.bandLo} height={22} className="why-band" />
        <line x1={0} y1={29} x2={d.W} y2={29} className="why-axis" />
        <circle cx={d.xa} cy={29} r={5} className="why-a" /><circle cx={d.xb} cy={29} r={5} className={d.within ? "why-a" : "why-b"} />
        <text x={d.xa} y={12} textAnchor="middle" className="why-t">A {(a.wavelength_um as number).toFixed(3)}</text>
        <text x={d.xb} y={58} textAnchor="middle" className="why-t">B {(b.wavelength_um as number).toFixed(3)}</text>
        <text x={d.bandLo} y={66} className="why-t">allowed window</text>
      </svg>
      <figcaption>{wavelengthSentence(d)}</figcaption>
    </figure>
  );
}

// Draws the flagged pixels around the star for one epoch.
function FlagPlot({ d, label }: { d: FlagDrawing; label: string }) {
  if (!d.star) return <figure className="why-fig"><figcaption>{label}: no star position.</figcaption></figure>;
  const half = 9, x0 = Math.max(0, Math.round(d.star.x) - half), y0 = Math.max(0, Math.round(d.star.y) - half), w = 2 * half + 1;
  const cells = d.cells.filter((c) => c.x >= x0 && c.x < x0 + w && c.y >= y0 && c.y < y0 + w);
  return (
    <figure className="why-fig" data-testid="why-flags">
      <svg viewBox={`0 0 ${w} ${w}`} role="img" aria-label={flagSentence(d, label)} shapeRendering="crispEdges">
        <rect x={0} y={0} width={w} height={w} className="why-bg" />
        {cells.map((c) => <rect key={`${c.x}-${c.y}`} x={c.x - x0} y={w - 1 - (c.y - y0)} width={1} height={1} className={c.inAperture ? "why-flag-ap" : "why-flag"} />)}
        <circle cx={d.star.x - x0 + 0.5} cy={w - 1 - (d.star.y - y0) + 0.5} r={d.radius} className="why-ring" />
      </svg>
      <figcaption>{flagSentence(d, label)}</figcaption>
    </figure>
  );
}

// The panel that shows why one pair was refused.
export default function WhyNot({ aid, a, b, cell }: { aid: string; a: TrustEpoch; b: TrustEpoch; cell: TrustCell }) {
  const wl = cell.codes.includes("wavelength_mismatch") && a.wavelength_um != null && b.wavelength_um != null;
  const fl = cell.codes.includes("flagged_pixels");
  const [compat, setCompat] = useState<Compat | null>(null);
  const [oa, setOa] = useState<EpochOverlays | null>(null);
  const [ob, setOb] = useState<EpochOverlays | null>(null);
  useEffect(() => {
    setCompat(null); setOa(null); setOb(null);
    const stops: (() => void)[] = [];
    if (wl) stops.push(observe<Compat>(`/explore/compat/${aid}/${encodeURIComponent(a.obs_id)}`, setCompat, () => {}));
    if (fl) { stops.push(observe<EpochOverlays>(overlaysPath(aid, a.obs_id), setOa, () => {})); stops.push(observe<EpochOverlays>(overlaysPath(aid, b.obs_id), setOb, () => {})); }
    return () => stops.forEach((s) => s?.());
  }, [aid, a.obs_id, b.obs_id, wl, fl]);
  const row = compat?.others.find((o) => o.obs_id === b.obs_id);
  return (
    <div className="why" data-testid="why-not" role="region" aria-label="Why this pair was refused">
      <h3>Why not? {a.date_obs.slice(0, 10)} and {b.date_obs.slice(0, 10)}</h3>
      <p className="hint">{cell.reasons.join(" ")}</p>
      <div className="meaning" data-testid="why-meaning"><b>What does this mean?</b><p>These two exposures were not compared, so nothing is said about whether the star changed between them.</p><p>It is a limit of the pair, not a result about the star: other pairs of the same star can still be compared.</p></div>
      <div className="why-row">
        {wl && row && <WavelengthPlot a={a} b={b} limit={row.limit_um} />}
        {fl && oa && <FlagPlot d={flagDrawing(oa)} label="Earlier exposure" />}
        {fl && ob && <FlagPlot d={flagDrawing(ob)} label="Later exposure" />}
      </div>
      <p className="hint">Drawn from the same answers the pair check uses; the drawing decides nothing. Pixel flags: the pipeline's reject planes, shown on the cutout around the star (the ring is the measurement aperture).</p>
    </div>
  );
}
