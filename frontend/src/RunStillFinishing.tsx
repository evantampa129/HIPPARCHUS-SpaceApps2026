import { useEffect, useRef, useState } from "react";
import { FINISH_WAIT_SECONDS, stillFinishingText } from "./stillFinishing";

/** The sentence and its countdown, ticking each second. `until` is a clock time in ms; without one the wait starts when this appears. */
export function RunStillFinishing({ until = null, testid = "run-still-finishing" }: { until?: number | null; testid?: string }) {
  const end = useRef(until ?? Date.now() + FINISH_WAIT_SECONDS * 1000);
  const [now, setNow] = useState(Date.now());
  useEffect(() => { const t = window.setInterval(() => setNow(Date.now()), 1000); return () => window.clearInterval(t); }, []);
  return <span data-testid={testid} role="timer">{stillFinishingText((end.current - now) / 1000)}</span>;
}
