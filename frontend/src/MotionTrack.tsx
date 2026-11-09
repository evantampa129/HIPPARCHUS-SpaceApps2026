// HIPPARCHUS: measured motion track of a target (EXPERIMENTAL). Pipeline stage: Explain.
// Inputs: GET /motion_track/{id} (stored per-epoch centroids and the fitted proper motion). Outputs: an SVG on the sky plane (north up, east left) with a play control.
// Display only: the page draws the stored numbers, it does not measure or fit anything. It draws nothing when no proper-motion evidence exists for the target.
import { useEffect, useMemo, useState } from "react";
import { observe } from "./api";
import { SPEEDS, frameDelay, speedLabel } from "./player";
import { MotionTrack as Track, fitAt, summary, trackPoints, validTrack, viewBox, visibleCount } from "./motionTrack";

// True when the visitor asked the system for reduced motion.
const reduced = () => typeof window !== "undefined" && !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

// Loads and shows the measured motion track of one analysis.
export default function MotionTrackPanel({ id }: { id: string }) {
  const [t, setT] = useState<Track | null>(null);
  const [k, setK] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState<number>(1);
  useEffect(() => {
    setT(null); setK(0); setPlaying(false);
    return observe<Track>(`/motion_track/${id}`, (v) => setT(validTrack(v) ? v : null), () => setT(null));
  }, [id]);
  const pts = useMemo(() => (t ? trackPoints(t) : []), [t]);
  const line = useMemo(() => (t && pts.length ? [fitAt(t, pts, pts[0].mjd), fitAt(t, pts, pts[pts.length - 1].mjd)] : []), [t, pts]);
  useEffect(() => {
    if (!playing || pts.length < 2) return;
    const timer = setInterval(() => setK((i) => Math.min(i + 1, pts.length - 1)), frameDelay(speed));
    return () => clearInterval(timer);
  }, [playing, pts.length, speed]);
  useEffect(() => { if (playing && pts.length > 0 && k >= pts.length - 1) setPlaying(false); }, [playing, k, pts.length]);
  if (!t || pts.length < 2) return null;
  const vb = viewBox(pts, line);
  const n = visibleCount(k, pts.length);
  const cur = pts[n - 1];
  const r = vb.size / 70;
  const sx = (e: number) => -e;     // east to the left
  const sy = (nn: number) => -nn;   // north up
  const [a, b] = line;
  const desc = `${t.name}: ${summary(t)}`;
  return (
    <section className="card" aria-label="Measured motion track" data-testid="motion-track">
      <h3>Measured motion track <span className="tag">EXPERIMENTAL</span></h3>
      <p className="hint">Per-epoch centroids of the stored cutouts (dots, north up, east left) and the straight-line fit (arrow). {summary(t)} Not a detection claim.</p>
      <svg className="mt" viewBox={`${vb.x} ${vb.y} ${vb.size} ${vb.size}`} role="img" aria-label={desc} data-testid="motion-track-svg">
        <line className="fit" x1={sx(a.e)} y1={sy(a.n)} x2={sx(b.e)} y2={sy(b.n)} strokeWidth={r * 0.5} />
        <polygon className="arrow" transform={`translate(${sx(b.e)} ${sy(b.n)}) rotate(${(Math.atan2(sy(b.n) - sy(a.n), sx(b.e) - sx(a.e)) * 180) / Math.PI})`}
          points={`0,0 ${-r * 3},${r * 1.4} ${-r * 3},${-r * 1.4}`} />
        {n > 1 && <polyline className="trail" fill="none" points={pts.slice(0, n).map((p) => `${sx(p.e)},${sy(p.n)}`).join(" ")} strokeWidth={r * 0.35} />}
        {pts.slice(0, n).map((p, i) => (
          <g key={p.obs_id + i} className={i === n - 1 && playing ? "pt-new" : undefined}>
            <title>{`${p.obs_id}, ${p.date}: ${p.e.toFixed(2)} east, ${p.n.toFixed(2)} north (arcsec from the reference)`}</title>
            <circle className={i === n - 1 ? "pt cur" : "pt"} cx={sx(p.e)} cy={sy(p.n)} r={i === n - 1 ? r * 1.6 : r} />
          </g>
        ))}
      </svg>
      <div className="mt-controls">
        <button type="button" onClick={() => { if (n >= pts.length) setK(0); setPlaying((v) => !v); }} data-testid="motion-play"
          aria-label={playing ? "Pause the motion track" : "Play the motion track"}>{playing ? "Pause" : "Play"}</button>
        <label>Epoch <input type="range" min={0} max={pts.length - 1} value={Math.min(k, pts.length - 1)} data-testid="motion-slider"
          onChange={(e) => { setPlaying(false); setK(Number(e.target.value)); }} aria-valuetext={`${cur.obs_id}, ${cur.date}`} /></label>
        <label>Speed <select value={speed} onChange={(e) => setSpeed(Number(e.target.value))} data-testid="motion-speed" aria-label="Motion track speed">
          {SPEEDS.map((v) => <option key={v} value={v}>{speedLabel(v)}</option>)}</select></label>
        <span role="status" data-testid="motion-frame">{n} of {pts.length}: {cur.obs_id}, {cur.date}</span>
      </div>
      {reduced() && <p className="hint">Reduced motion is on, so nothing plays by itself; use Play or the slider.</p>}
    </section>
  );
}
