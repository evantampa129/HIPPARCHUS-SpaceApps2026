// HIPPARCHUS: the four-step guided tour. It is collapsed behind a "How it works?" link; the same steps open from the link until an analysis exists. Closing it still remembers the choice under the same key.
// Pipeline stage: Explain. Display only. Each step marks the part of the page it is about (onStep tells the page which one).
import { useEffect, useState } from "react";
import { FIRST_RUN_STEPS, tourMove } from "./trustMap";

const KEY = "hipparchus.firstrun.closed";

// The guided tour that can be opened and closed, and tells the page which step is shown.
export default function FirstRun({ open, onOpenChange, onStep }: { open: boolean; onOpenChange: (open: boolean) => void; onStep?: (step: number | null) => void }) {
  const [step, setStep] = useState(0);
  useEffect(() => { if (open) setStep(0); }, [open]);
  useEffect(() => { onStep?.(open ? step : null); return () => onStep?.(null); }, [open, step, onStep]);
  if (!open) return null;
  const last = step === FIRST_RUN_STEPS.length - 1;
  const close = () => { try { window.localStorage.setItem(KEY, "1"); } catch { /* private mode: closing still works for this visit */ } onOpenChange(false); };
  return (
    <section className="card firstrun" id="firstrun" aria-labelledby="firstrun-h" data-testid="first-run">
      <h2 id="firstrun-h">First time here? Four steps</h2>
      <p className="hint" role="status" data-testid="tour-status">{`Step ${step + 1} of ${FIRST_RUN_STEPS.length}`}</p>
      <ol className="steps">
        {FIRST_RUN_STEPS.map((s, i) => <li key={s.n} className={i === step ? "on" : undefined} aria-current={i === step ? "step" : undefined}><b>{s.title}.</b> {s.body}</li>)}
      </ol>
      <div className="tour-buttons">
        <button type="button" className="btn" onClick={() => setStep(tourMove(step, -1))} disabled={step === 0} data-testid="tour-back">Back</button>
        {!last && <button type="button" className="btn primary" onClick={() => setStep(tourMove(step, 1))} data-testid="tour-next">Next</button>}
        {!last && <button type="button" className="btn" onClick={close} data-testid="first-run-close">Skip the tour</button>}
        {last && <button type="button" className="btn primary" onClick={close} data-testid="first-run-close">Got it</button>}
      </div>
    </section>
  );
}
