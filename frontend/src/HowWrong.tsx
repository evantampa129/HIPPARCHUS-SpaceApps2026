import { floorsInMag } from "./magnitude";
import data from "./howWrong.json";

const REPO = "https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/main/";
const COLS: [string, string][] = [["problem", "Problem"], ["why", "Why it happens"], ["type", "Type"], ["now", "What we do now"], ["next", "What is next"], ["evidence", "Evidence"]];

/** "How we can be wrong, and what we did about it": one plain table; every number comes from the claims registry (make_how_wrong.py). */
export default function HowWrong({ onBack }: { onBack: () => void }) {
  return (
    <section className="card how-wrong" data-testid="how-wrong" aria-labelledby="hw-h">
      <div className="about-bar"><button type="button" className="btn" data-testid="wrong-back" onClick={onBack}>← Back</button></div>
      <h2 id="hw-h">{data.title}</h2>
      <p>{data.intro} <a href={REPO + "docs/BLIND_TEST_STATUS.md"}>Round 2 status</a></p>
      <table className="wrong-table">
        <thead><tr>{COLS.map(([, l]) => <th key={l} scope="col">{l}</th>)}</tr></thead>
        <tbody>
          {data.rows.map((r) => (
            <tr key={r.problem}>
              {COLS.map(([k, l]) => (
                <td key={k} data-label={l}>
                  {k === "evidence" ? <a href={REPO + r.evidence} target="_blank" rel="noreferrer">{r.evidence.split("/").pop()}</a>
                    : k === "type" ? <span className={`wtype wtype-${r.type.split(" ")[0].toLowerCase()}`}>{r.type}</span> : floorsInMag((r as Record<string, string>)[k])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
