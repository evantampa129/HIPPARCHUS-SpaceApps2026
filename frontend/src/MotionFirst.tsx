// HIPPARCHUS: the motion-first sentence of a mover. Pipeline stage: Explain.
// Inputs: GET /motion_summary/{id} (stored parallax-corrected fit and the catalogue values). Draws nothing when no such evidence exists. EXPERIMENTAL, not a detection claim.
import { useEffect, useState } from "react";
import { observe } from "./api";
import { MotionSummary, catalogueLine, fitDetailLine, motionSentence, oldFitLine, saturationNote, validSummary } from "./motionFirst";

// Loads and shows the motion-first sentence of a moving object.
export default function MotionFirst({ id, live = false }: { id: string; live?: boolean }) {
  const [m, setM] = useState<MotionSummary | null>(null);
  useEffect(() => {
    setM(null);
    return observe<MotionSummary>(`/motion_summary/${id}`, (v) => setM(validSummary(v) ? v : null), () => setM(null));
  }, [id]);
  if (!m) return null;
  return (
    <section className="card" aria-label="Motion" data-testid="motion-first">
      <h2>{m.name} moves <span className="tag">EXPERIMENTAL</span></h2>
      <p className="big" data-testid="motion-sentence">{motionSentence(m)}</p>
      <p className="hint">{fitDetailLine(m)}</p>
      {saturationNote(id, m) && <p className="hint" data-testid="motion-saturation-note">{saturationNote(id, m)}</p>}
      <ul className="hint" data-testid="motion-catalogues">
        {m.catalogues.map((c) => <li key={c.label}>{catalogueLine(c)} <span className="mono">Source: {c.source}</span></li>)}
      </ul>
      {live && <p className="hint" data-testid="motion-live-note">This fit comes from stored derived positions of the target; the live images below may include other epochs.</p>}
      {m.gaia_note && <p className="hint" data-testid="motion-gaia-note">{m.gaia_note}</p>}
      <p className="hint">{oldFitLine(m)} Parallax used: {m.parallax_source}</p>
    </section>
  );
}
