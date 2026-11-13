// HIPPARCHUS: a four-step guided tour for the first visit, shown until an analysis exists or the visitor dismisses it; the dismissal is remembered.
// Pipeline stage: Explain. Display only. Each step marks the part of the page it is about (onStep tells the page which one).
import { useEffect, useState } from "react";
import { tr } from "./i18n";
import { FIRST_RUN_STEPS, tourMove } from "./trustMap";

const KEY = "hipparchus.firstrun.closed";
const stored = () => { try { return window.localStorage.getItem(KEY) === "1"; } catch { return false; } };

export default function FirstRun({ onStep }: { onStep?: (step: number | null) => void }) {
  const [closed, setClosed] = useState(stored);
  const [step, setStep] = useState(0);
  useEffect(() => { onStep?.(closed ? null : step); return () => onStep?.(null); }, [closed, step, onStep]);
  if (closed) return null;
  const last = step === FIRST_RUN_STEPS.length - 1;
  const close = () => { try { window.localStorage.setItem(KEY, "1"); } catch { /* private mode: closing still works for this visit */ } setClosed(true); };
  return (
    <section className="card firstrun" aria-labelledby="firstrun-h" data-testid="first-run">
      <h2 id="firstrun-h">{tr("First time here? Four steps")}</h2>
      <p className="hint" role="status" data-testid="tour-status">{tr("Step {n} of {m}", { n: step + 1, m: FIRST_RUN_STEPS.length })}</p>
      <ol className="steps">
        {FIRST_RUN_STEPS.map((s, i) => <li key={s.n} className={i === step ? "on" : undefined} aria-current={i === step ? "step" : undefined}><b>{tr(s.title)}.</b> {tr(s.body)}</li>)}
      </ol>
      <div className="tour-buttons">
        <button type="button" className="btn" onClick={() => setStep(tourMove(step, -1))} disabled={step === 0} data-testid="tour-back">{tr("Back")}</button>
        {!last && <button type="button" className="btn primary" onClick={() => setStep(tourMove(step, 1))} data-testid="tour-next">{tr("Next")}</button>}
        {!last && <button type="button" className="btn" onClick={close} data-testid="first-run-close">{tr("Skip the tour")}</button>}
        {last && <button type="button" className="btn primary" onClick={close} data-testid="first-run-close">{tr("Got it")}</button>}
      </div>
    </section>
  );
}
