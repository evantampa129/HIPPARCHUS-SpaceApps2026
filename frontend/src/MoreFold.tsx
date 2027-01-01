// HIPPARCHUS: a paragraph that shows its first sentence and keeps the rest, word for word, in a "More" fold (Enter opens it). Pipeline stage: Explain.
import { splitFirstSentence } from "./moreFold";

// Shows the first sentence and keeps the rest in a fold.
export default function MoreFold({ text, className = "hint", testid }: { text: string; className?: string; testid?: string }) {
  const { first, rest } = splitFirstSentence(text);
  if (!rest) return <p className={className}>{first}</p>;
  return (
    <>
      <p className={className}>{first}</p>
      <details className="more-fold" data-testid={testid}>
        <summary>More</summary>
        <p className={className}>{rest}</p>
      </details>
    </>
  );
}
