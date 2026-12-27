// HIPPARCHUS: "Find moving objects in this field". Pipeline stage: Explain. Inputs: GET /explore/movers/{aid}. EXPERIMENTAL.
// The same finder that recovered known asteroids (Kleopatra, Tamriko, Eros and Agnes in two tests), run on the frames already loaded; the tracks are drawn on the player and listed here.
import { useEffect, useState } from "react";
import { observe } from "./api";
import { MoversAnswer, moversPath, moversSummary, trackLine, validMovers } from "./movers";

// Button and result list for the search for moving objects in the field.
export default function MoverSearch({ aid, answer, onAnswer, onExample, exampleNote }: { aid: string; answer: MoversAnswer | null; onAnswer: (a: MoversAnswer | null) => void; onExample?: () => void; exampleNote?: string | null }) {
  const [ask, setAsk] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { setAsk(false); setErr(null); if (!answer?.example) onAnswer(null); }, [aid]); // eslint-disable-line react-hooks/exhaustive-deps  (a stored example just opened keeps its answer; App clears it when another analysis opens)
  useEffect(() => {
    if (!ask) return;
    setErr(null);
    return observe<MoversAnswer>(moversPath(aid), (v) => (validMovers(v) ? onAnswer(v) : setErr("The answer was not understood.")), (m) => setErr(m));
  }, [ask, aid]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div data-testid="mover-search">
      <button type="button" className="btn" onClick={() => setAsk(true)} disabled={ask && !answer && !err} data-testid="find-movers">Find moving objects in this field</button>
      {onExample && <>{" "}<button type="button" className="btn" onClick={onExample} data-testid="movers-example">Try an example: a known asteroid</button></>}
      {exampleNote && <p className="warn" role="status" data-testid="movers-example-note">{exampleNote}</p>}
      {ask && !answer && !err && <p className="hint" role="status">Searching the loaded frames…</p>}
      {err && <p className="warn" role="status" data-testid="movers-error">The search could not be run: {err}</p>}
      {answer && <>
        {answer.example && <p className="hint" data-testid="movers-example-what"><b>Example, stored frames.</b> {answer.what ?? ""}</p>}
        <p className="hint" role="status" data-testid="movers-summary">{moversSummary(answer)} <span className="tag">EXPERIMENTAL</span></p>
        {answer.tracks.length > 0 && <ul className="hint" data-testid="movers-list">{answer.tracks.map((t) => <li key={t.id}>{trackLine(t)}</li>)}</ul>}
        <p className="hint" data-testid="movers-how">How it works: it finds point sources in every usable frame, removes the ones that stay put, and keeps those that move along a straight, steady line over at least three visits. Limits: a short series may have too few visits, saturated or flagged stars and their frames are skipped, and a crowded field can link chance alignments. Tested with artificial movers on six short series, it missed about 1 in 4 even of the clear ones (signal-to-noise 12 to 25). The asteroid example keeps one kind of flagged pixel (OUTLIER) that this search skips, so on the example's seven frames this search does not find that asteroid. {answer.label}</p>
      </>}
    </div>
  );
}
