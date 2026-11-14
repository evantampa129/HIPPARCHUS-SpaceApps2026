import { useState } from "react";
import { HeroBlink } from "./ExploreHome";
import { PLAIN_SENTENCES } from "./plain";

/** F2 (owner 2026-12-15): the RW Aur story in three short screens, each at most 40 words. The result sentence comes from the stored evidence (plain.ts). */
export const STORY_SCREENS = [
  { h: "What is it?", t: "RW Aurigae is a young star in the constellation Auriga. It is still forming, so its brightness is known to change." },
  { h: "What SPHEREx saw", t: "NASA's SPHEREx telescope took two photos of the star, a year apart, in the same colour of infrared light. Watch them blink." },
  { h: "What it means", t: `${PLAIN_SENTENCES.rw_aur} The change is clear on photon noise alone, but a comparison star differs too (14% ± 9%), so it stays unconfirmed.` },
] as const;

export default function Story({ onBack, onOpen }: { onBack: () => void; onOpen: () => void }) {
  const [i, setI] = useState(0);
  const s = STORY_SCREENS[i];
  return (
    <section className="card story" data-testid="story" aria-labelledby="story-h">
      <p className="eyebrow" data-testid="story-progress">{i + 1} of {STORY_SCREENS.length}</p>
      <h2 id="story-h">{s.h}</h2>
      <p data-testid="story-text">{s.t}</p>
      {i === 1 && <HeroBlink />}
      <div className="side-actions">
        <button type="button" className="btn" onClick={() => (i === 0 ? onBack() : setI(i - 1))} data-testid="story-back">{i === 0 ? "← Back" : "Previous"}</button>
        {i < STORY_SCREENS.length - 1
          ? <button type="button" className="btn primary" onClick={() => setI(i + 1)} data-testid="story-next">Next</button>
          : <button type="button" className="btn primary" onClick={onOpen} data-testid="story-open">See the full answer</button>}
      </div>
    </section>
  );
}
