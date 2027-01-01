import { useEffect, useRef, useState } from "react";
import type { MagCurve } from "./magCurve";
import { listenPlan } from "./listenPlan";

/** "Listen": the curve as pitch (brighter is higher), with a soft click where a photo was not used. Web Audio only, no files; it starts only when the visitor presses Play,
 *  and Stop and a volume control are always there. */
export function Listen({ curve }: { curve: MagCurve }) {
  const plan = listenPlan(curve.points.map((p) => ({ mjd: p.mjd, m: p.m })), curve.flagged.map((f) => f.mjd));
  const ctx = useRef<AudioContext | null>(null), gain = useRef<GainNode | null>(null), timer = useRef<number | null>(null);
  const [playing, setPlaying] = useState(false), [vol, setVol] = useState(0.4), [note, setNote] = useState("");
  const stop = () => {
    if (timer.current !== null) { window.clearTimeout(timer.current); timer.current = null; }
    const c = ctx.current; ctx.current = null; gain.current = null;
    if (c) void c.close().catch(() => { /* already closed */ });
    setPlaying(false);
  };
  useEffect(() => stop, []);   // leaving the page stops the sound
  useEffect(() => { if (gain.current) gain.current.gain.value = vol; }, [vol]);
  if (!plan) return null;
  const play = () => {
    const AC = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!AC) { setNote("Your browser cannot play sound here."); return; }
    stop();
    const c = new AC(), g = c.createGain(); g.gain.value = vol; g.connect(c.destination);
    ctx.current = c; gain.current = g;
    const t0 = c.currentTime + 0.05;
    for (const e of plan.events) {
      if (e.kind === "tone") {
        const o = c.createOscillator(), env = c.createGain();
        o.type = "sine"; o.frequency.value = e.freq ?? 440;
        env.gain.setValueAtTime(0, t0 + e.t); env.gain.linearRampToValueAtTime(0.5, t0 + e.t + 0.02); env.gain.exponentialRampToValueAtTime(0.001, t0 + e.t + 0.45);
        o.connect(env).connect(g); o.start(t0 + e.t); o.stop(t0 + e.t + 0.5);
      } else {
        const n = Math.floor(c.sampleRate * 0.03), b = c.createBuffer(1, n, c.sampleRate), d = b.getChannelData(0);
        for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * (1 - i / n);
        const s = c.createBufferSource(), env = c.createGain(); s.buffer = b; env.gain.value = 0.15;
        s.connect(env).connect(g); s.start(t0 + e.t);
      }
    }
    setPlaying(true); setNote("");
    timer.current = window.setTimeout(stop, (plan.seconds + 0.6) * 1000);
  };
  return (
    <div className="listen" data-testid="listen">
      <p className="hint" id="listen-help">Hear the curve in about {Math.round(plan.seconds)} seconds: a higher note is a brighter star, and a soft click marks a photo that was not used. It never plays by itself.</p>
      <button type="button" className="btn" onClick={playing ? stop : play} aria-describedby="listen-help" data-testid="listen-toggle" aria-pressed={playing}>{playing ? "Stop" : "Play"}</button>
      <label className="listen-vol">Volume <input type="range" min={0} max={1} step={0.05} value={vol} onChange={(e) => setVol(Number(e.target.value))} aria-label="Volume" data-testid="listen-volume" /></label>
      <span className="hint" role="status" data-testid="listen-note">{note}</span>
    </div>
  );
}
