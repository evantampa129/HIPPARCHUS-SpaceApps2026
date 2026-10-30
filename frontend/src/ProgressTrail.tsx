import { useEffect, useRef, useState } from "react";
import { progressFraction } from "./progress";
import { type TrailProgress, timeLeftText, trail } from "./progressTrail";

/** Under the busy message of a live run: the four stages, the one running now marked, and an honest time left once the run's own pace can be told. */
export function ProgressTrail({ progress }: { progress: TrailProgress | null }) {
  const start = useRef(Date.now());
  const [, tick] = useState(0);
  useEffect(() => { const t = window.setInterval(() => tick((n) => n + 1), 2000); return () => window.clearInterval(t); }, []);
  const steps = trail(progress);
  if (!steps) return null;
  const left = timeLeftText(progressFraction(progress as never), (Date.now() - start.current) / 1000);
  return (
    <div className="progress-trail" data-testid="progress-trail">
      <ol aria-label="Stages of the run">
        {steps.map((s) => <li key={s.id} data-state={s.state} aria-current={s.state === "now" ? "step" : undefined}>{s.label}</li>)}
      </ol>
      {left && <p className="hint" data-testid="time-left">{left}</p>}
    </div>
  );
}
