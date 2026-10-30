import { LIMITATIONS_URL, READ_CARDS } from "./howToRead";

/** "How to read this result": two lines per card (what the number is, what it does not mean) and a visible link to the list of limitations. */
export function HowToRead() {
  return (
    <details className="how-to-read" data-testid="how-to-read">
      <summary>How to read this result</summary>
      <dl>
        {READ_CARDS.map((c) => (
          <div key={c.id} data-testid={`read-${c.id}`}>
            <dt>{c.title}</dt>
            <dd><b>It is:</b> {c.is}</dd>
            <dd><b>It does not mean:</b> {c.isNot}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
}
/** Visible outside the fold, so a reader sees where the limits are listed without opening anything. */
export function LimitationsLink() {
  // An embedded page carries no link to the project's repository (the embed rule): there the card above still says what each number is and is not.
  if (typeof window !== "undefined" && new URLSearchParams(window.location.search).has("embed")) return null;
  return <p className="hint limitations-link" data-testid="limitations-link"><a href={LIMITATIONS_URL} target="_blank" rel="noreferrer">What this method cannot do: the limitations (new tab)</a></p>;
}
