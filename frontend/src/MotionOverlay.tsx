// HIPPARCHUS: SVG overlay of predicted sky motion on a cutout grid.
// Pipeline stage: Explain. Inputs: Motion object and image shape. Outputs: SVG overlay (predicted, not measured).
import { Motion, MotionObject, gridToSvg } from "./combine";
import { markerSizes, shiftLabel } from "./motionLabel";

// Predicted-motion overlay: where a catalogued object is EXPECTED at each epoch, from a straight-line proper motion stored in the repository
// evidence (submission/evidence/catalog_match.json, or backend/hipparchus/target_catalog.json for the stored-evidence targets). It is a prediction, not a detection.
//   <MotionOverlay motion={response.motion} shape={response.shape} />   an <svg> that fills its positioned parent (the image wrapper)
//   <MotionNotice motion={response.motion} />                           the label, the stored values and, when nothing is drawn, the reason
// The parent must be `position: relative` and as large as the image; the SVG uses the pixel grid as its viewBox (origin lower left, like the PNGs).

// Screen-reader text for one predicted track.
const label = (o: MotionObject) => `${o.name}: expected positions at ${o.positions.length} epochs, ${o.shift_first_to_last.total_arcsec.toFixed(2)} arcsec between the first and the last`;

// SVG overlay of the predicted positions of a moving object on the image.
export default function MotionOverlay({ motion, shape }: { motion: Motion; shape: number[] }) {
  const [ny, nx] = shape;
  if (!motion.objects.length) return null;
  // The PNGs are square with the pixel grid centred at equal scale (a cutout at a detector edge is not square), so we draw on the square and shift the grid to its centre.
  // For a square grid this is exactly the grid itself.
  const side = Math.max(nx, ny), dx = (side - nx) / 2, dy = (side - ny) / 2;
  const mk = markerSizes(side);
  const labels = motion.objects.map((o) => `${motion.objects.length > 1 ? `${o.name}: ` : ""}${shiftLabel(o.shift_first_to_last.total_arcsec, o.shift_first_to_last.years)}`);
  return (
    <>
    <svg className="mo" viewBox={`0 0 ${side} ${side}`} preserveAspectRatio="none" role="img"
      aria-label={`${motion.label}. ${motion.objects.map(label).join("; ")}.`} data-testid="motion-overlay">
      <g transform={`translate(${dx} ${dy})`}>
      {motion.objects.map((o) => {
        const pts = [...o.positions].sort((a, b) => a.mjd - b.mjd).filter((p) => p.x != null && p.y != null).map((p) => ({ ...p, xy: gridToSvg(p.x as number, p.y as number, ny) }));
        const first = pts[0], last = pts[pts.length - 1], prev = pts[pts.length - 2];
        const ang = last && prev ? Math.atan2(last.xy[1] - prev.xy[1], last.xy[0] - prev.xy[0]) : 0;
        const a = mk.arrow, w = mk.arrowHalfWidth;
        return (
          <g key={o.id}>
            <title>{label(o)}</title>
            {/* The track keeps its true length. The ring marks the first epoch, the filled dot and the arrowhead the last; the markers have a minimum drawn size. */}
            {pts.length > 1 && <polyline className="track" points={pts.map((p) => p.xy.join(",")).join(" ")} />}
            {pts.map((p) => <circle key={p.obs_id} className="pt" cx={p.xy[0]} cy={p.xy[1]} r={0.45}><title>{`${p.obs_id}, ${p.date_obs.slice(0, 10)}${p.in_image ? "" : " (outside the image)"}`}</title></circle>)}
            {first && <circle className="start" data-testid="motion-start" cx={first.xy[0]} cy={first.xy[1]} r={mk.ring} />}
            {last && <circle className="end" data-testid="motion-end" cx={last.xy[0]} cy={last.xy[1]} r={mk.dot} />}
            {last && prev && <polygon className="arrow" transform={`translate(${last.xy[0]} ${last.xy[1]}) rotate(${(ang * 180) / Math.PI})`} points={`0,0 ${-a},${w} ${-a},${-w}`} />}
          </g>
        );
      })}
      </g>
    </svg>
    <span className="mo-label" data-testid="motion-shift-label">{labels.join("; ")}</span>
    </>
  );
}

// Plain notice saying which objects are expected in the field and which are not.
export function MotionNotice({ motion }: { motion: Motion }) {
  return (
    <div className="hint" data-testid="motion-notice">
      {motion.objects.length > 0 ? (
        <>
          <p><b>{motion.label[0].toUpperCase() + motion.label.slice(1)}.</b> Dashed track and arrow: the expected position at each chosen epoch, from {motion.label.includes("stored") ? "the stored proper motion" : "the proper motion given with the position"} (straight line, no parallax).</p>
          <ul>
            {motion.objects.map((o) => (
              <li key={o.id}>{o.name}: proper motion {o.pm_ra_masyr} mas/yr in RA·cos δ, {o.pm_dec_masyr} mas/yr in Dec ({o.source}). Expected shift between the first and the last chosen epoch:{" "}
                {o.shift_first_to_last.total_arcsec.toFixed(2)} arcsec over {o.shift_first_to_last.years.toFixed(2)} years.</li>
            ))}
          </ul>
        </>
      ) : <p><b>No predicted-motion overlay.</b> {motion.reason}</p>}
    </div>
  );
}
