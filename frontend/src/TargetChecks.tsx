import { useEffect, useState } from "react";
import { observe } from "./api";
import { floorsInMag } from "./magnitude";
import { STATE, barPercent, rowLabel, tally, type CheckRow, type TargetChecksAnswer } from "./targetChecks";

// "Why not?" for a whole target: every check the claim has to survive, in one picture, with the evidence value next to it.
// The rows come from the server's /analysis/{id}/checks, which only re-reads outputs the analysis already has.
export default function TargetChecks({ aid, target, open }: { aid: string; target?: string | null; open: boolean }) {
  const [d, setD] = useState<TargetChecksAnswer | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    setD(null); setErr(null);
    const q = target ? `?target=${encodeURIComponent(target)}` : "";
    return observe<TargetChecksAnswer>(`/analysis/${aid}/checks${q}`, setD, setErr);
  }, [aid, target]);
  if (err) return <section className="card checks" data-testid="target-checks"><h2>Why not? Every check for this target</h2><p className="hint" role="status">The checklist could not be built: {err}</p></section>;
  if (!d) return null;
  const t = tally(d.rows);
  return (
    <details className="card checks" data-testid="target-checks" open={open}>
      <summary><b>Why not? Every check for this target</b> <span className="hint">{t.passed} passed · {t.caution} partly · {t.refused} refused · {t.na} not available</span></summary>
      <p className="hint" data-testid="checks-headline">{d.headline}</p>
      <ul className="check-list">
        {d.rows.map((r) => <Row key={r.id} r={r} />)}
      </ul>
      <p className="hint">{d.label}</p>
    </details>
  );
}

function Row({ r }: { r: CheckRow }) {
  const pct = barPercent(r.fraction);
  const s = STATE[r.state];
  return (
    <li className={`check check-${r.state}`} data-testid={`check-${r.id}`} aria-label={floorsInMag(rowLabel(r))}>
      <span className="check-mark" aria-hidden="true">{s.mark}</span>
      <div className="check-body">
        <div className="check-head"><b>{r.title}</b> <span className={`chip chip-state-${r.state}`}>{s.text}</span></div>
        {pct != null && (
          <div className="check-bar" role="img" aria-label={`${pct}% of the pairs or exposures pass this check`}><span style={{ width: `${pct}%` }} /></div>
        )}
        <div className="mono check-value">{floorsInMag(r.value)}</div>
        <div className="check-why">{floorsInMag(r.why)}</div>
      </div>
    </li>
  );
}
