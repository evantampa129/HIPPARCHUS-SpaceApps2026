// HIPPARCHUS: SVG overlay of a compass (N, E) and a scale bar (arcsec) on one frame of the player. Display only: the directions come from the WCS of the frame.
import { compassLayout, type FrameGeometry } from "./frameCompass";

// The parent must be `position: relative` and as large as the image (the same contract as MotionOverlay).
export default function FrameCompass({ geometry }: { geometry: FrameGeometry }) {
  const L = compassLayout(geometry);
  const [cx, cy] = L.centre, [nx, ny] = L.north, [ex, ey] = L.east;
  const push = (x: number, y: number): [number, number] => [x + (x - cx) * 0.32, y + (y - cy) * 0.32];   // the letter sits a little beyond the tip
  const [lnx, lny] = push(nx, ny), [lex, ley] = push(ex, ey);
  return (
    <svg className="fc" viewBox="0 0 100 100" preserveAspectRatio="none" role="img" aria-label={L.label} data-testid="frame-compass">
      <g className="fc-compass">
        <line x1={cx} y1={cy} x2={nx} y2={ny} /><line x1={cx} y1={cy} x2={ex} y2={ey} />
        <text x={lnx} y={lny} textAnchor="middle" dominantBaseline="middle">N</text>
        <text x={lex} y={ley} textAnchor="middle" dominantBaseline="middle">E</text>
      </g>
      <g className="fc-bar" data-testid="frame-scalebar">
        <line x1={8} y1={92} x2={8 + L.bar_width} y2={92} />
        <text x={8 + L.bar_width / 2} y={87} textAnchor="middle">{L.bar_label}</text>
      </g>
    </svg>
  );
}
