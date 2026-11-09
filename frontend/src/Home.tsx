// HIPPARCHUS: the Explore home. Three guided cases (one key number each, read from the stored evidence by backend/scripts/make_home_cases.py) and nothing else above the form.
// Pipeline stage: Explain. Display only: a card opens the same stored-target analysis as the preset button.
import cases from "./homeCases.json";
import { Chip, ChipKind } from "./Chip";
import { Target } from "./api";

// Text and verdict kind of one case card.
export interface HomeCase { id: string; star: string; kind: ChipKind; label: string; eyebrow: string; title: string; key: string; detail: string }
export const HOME_CASES = cases.cases as HomeCase[];
export const FLOOR_INFO = cases.floor as { rule_sigma: number; central: number; conservative: number; n_control_ratios: number; note: string };

// The case cards; each opens the same stored analysis as its preset button.
export default function CaseCards({ targets, onOpen, focus }: { targets: Target[]; onOpen: (t: Target) => void; focus?: boolean }) {
  return (
    <section className="home-cases" aria-labelledby="cases-h" data-testid="home-cases">
      <p className="eyebrow">Guided cases · real SPHEREx data</p>
      <h2 id="cases-h" className="cases-h">Three stars, three honest answers</h2>
      <div className={`cases${focus ? " tour-focus" : ""}`}>
        {HOME_CASES.map((c) => {
          const t = targets.find((x) => x.id === c.id);
          return (
            <article key={c.id} className="case card" data-testid={`case-${c.id}`}>
              <p className="eyebrow">{c.eyebrow.split("µm")[0]}{c.eyebrow.includes("µm") && <span className="nu">µm</span>}</p>
              <h3>{c.title}</h3>
              <p><Chip kind={c.kind} /></p>
              <p className="case-key" title={c.detail} data-testid={`case-key-${c.id}`}>{c.key}</p>
              <button type="button" className="btn" disabled={!t} aria-label={`Open the case: ${c.title}`} title={c.detail} onClick={() => t && onOpen(t)}>Open the case →</button>
            </article>
          );
        })}
      </div>
    </section>
  );
}
