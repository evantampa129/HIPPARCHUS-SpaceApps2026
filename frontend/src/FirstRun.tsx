// HIPPARCHUS: a three-step hint for the first visit, shown until an analysis exists or the visitor closes it. Pipeline stage: Explain. Display only.
import { useState } from "react";
import { FIRST_RUN_STEPS } from "./trustMap";

const KEY = "hipparchus.firstrun.closed";
const stored = () => { try { return window.localStorage.getItem(KEY) === "1"; } catch { return false; } };

export default function FirstRun() {
  const [closed, setClosed] = useState(stored);
  if (closed) return null;
  return (
    <section className="card firstrun" aria-labelledby="firstrun-h" data-testid="first-run">
      <h2 id="firstrun-h">First time here? Three steps</h2>
      <ol className="steps">
        {FIRST_RUN_STEPS.map((s) => <li key={s.n}><b>{s.title}.</b> {s.body}</li>)}
      </ol>
      <button type="button" className="btn" data-testid="first-run-close"
        onClick={() => { try { window.localStorage.setItem(KEY, "1"); } catch { /* private mode: closing still works for this visit */ } setClosed(true); }}>Got it</button>
    </section>
  );
}
