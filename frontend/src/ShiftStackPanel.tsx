// HIPPARCHUS: the shift-and-stack panel (EXPERIMENTAL, SIMULATED movers). Pipeline stage: Explain.
// Inputs: GET /shift_stack_summary. Draws nothing when the server has no stored study. Context only: it makes no detection claim.
import { useEffect, useState } from "react";
import { observe } from "./api";
import { typo } from "./typography";
import MoreFold from "./MoreFold";
import { PANEL_HEADLINE, PSF_NOTE, PANEL_NOTE, ShiftStackSummary, controlsSentence, falseAlarmSentence, recoverySentence, validShiftStack } from "./shiftStack";

// Loads and shows the stored shift-and-stack run on simulated movers.
export default function ShiftStackPanel() {
  const [s, setS] = useState<ShiftStackSummary | null>(null);
  useEffect(() => observe<ShiftStackSummary>("/shift_stack_summary", (v) => setS(validShiftStack(v) ? v : null), () => setS(null)), []);
  if (!s) return null;
  return (
    <section className="card" aria-label="Shift and stack" data-testid="shift-stack-panel">
      <h2>Shift and stack for slow movers <span className="chip">{s.label}</span> <span className="chip">SIMULATED</span></h2>
      <p className="big" data-testid="shift-stack-headline">{typo(PANEL_HEADLINE)}</p>
      <MoreFold testid="shift-stack-more" text={typo(PANEL_NOTE)} />
      <ul className="plain-list">
        {s.sets.map((x) => (
          <li key={x.id} data-testid={`shift-stack-${x.id}`}>
            {typo(falseAlarmSentence(x, s.threshold_snr))} {typo(controlsSentence(x, s.threshold_snr))}
            <br /><span className="hint">{typo(recoverySentence(x))}</span>
          </li>
        ))}
      </ul>
      <p className="hint">{typo(PSF_NOTE)}</p>
    </section>
  );
}
