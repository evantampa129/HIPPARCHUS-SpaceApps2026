import { useEffect, useRef, useState } from "react";
import { progressFraction } from "./progress";
import { type TrailProgress, timeLeftLine, trail } from "./progressTrail";

/** Under the busy message of a live run: the four stages, the one running now marked, and an honest time left once the run's own pace can be told. */
export function ProgressTrail({ progress, live = false }: { progress: TrailProgress | null; live?: boolean }) {
  const start = useRef(Date.now());
  const [, tick] = useState(0);
  const steps = trail(progress);
  const shown = steps !== null;
  // The clock only runs while the trail is on screen, so a card that has no trail yet costs no re-render.
  useEffect(() => { if (!shown && !live) return; const t = window.setInterval(() => tick((n) => n + 1), 2000); return () => window.clearInterval(t); }, [shown, live]);
  const left = timeLeftLine(progressFraction(progress as never), (Date.now() - start.current) / 1000, live);
  if (!steps) return live && left ? <div className="progress-trail" data-testid="progress-trail-wait"><p className="hint" data-testid="time-left">{left}</p></div> : null;
  return (
    <div className="progress-trail" data-testid="progress-trail">
      <ol aria-label="Stages of the run">
        {steps.map((s) => <li key={s.id} data-state={s.state} aria-current={s.state === "now" ? "step" : undefined}>{s.label}</li>)}
      </ol>
      {left && <p className="hint" data-testid="time-left">{left}</p>}
    </div>
  );
}
