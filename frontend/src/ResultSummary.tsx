import { useState } from "react";
import type { Analysis } from "./api";
import { floorsInMag } from "./magnitude";
import { explainSentence, sureLine } from "./ResultView";
import { VERDICT_MEANING, VERDICT_WORD, type WordKind } from "./verdictWord";

/** The top of the result card: the verdict in one word, one plain sentence, and two folds (Why? / How sure are we?) whose text is built only when the visitor opens them.
 *  Everything already on the card stays where it is; this block repeats nothing until it is opened. */
export function ResultSummary({ r, kind }: { r: Analysis; kind: WordKind }) {
  const [why, setWhy] = useState(false), [sure, setSure] = useState(false);
  return (
    <div className={`result-summary kind-${kind}`} data-testid="result-summary" data-kind={kind}>
      <p className="verdict-word" data-testid="verdict-word">{VERDICT_WORD[kind]}</p>
      <p className="verdict-meaning" data-testid="verdict-meaning">{VERDICT_MEANING[kind]}</p>
      <details onToggle={(e) => setWhy((e.currentTarget as HTMLDetailsElement).open)} data-testid="summary-why">
        <summary>Why?</summary>
        {why && <p>{floorsInMag(explainSentence(r, kind))}</p>}
      </details>
      {kind !== "refused" && (
        <details onToggle={(e) => setSure((e.currentTarget as HTMLDetailsElement).open)} data-testid="summary-sure">
          <summary>How sure are we?</summary>
          {sure && <p>{floorsInMag(sureLine(r))}</p>}
        </details>
      )}
    </div>
  );
}
