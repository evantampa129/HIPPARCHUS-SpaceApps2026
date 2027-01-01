// Splits a plain paragraph into its first sentence and the rest, without changing a single character of either.
// Import-free so it can be unit tested on its own.
export function splitFirstSentence(text: string): { first: string; rest: string } {
  const m = /^(.+?[.!?])(\s+)(?=\S)/s.exec(text);
  if (!m) return { first: text, rest: "" };
  return { first: m[1], rest: text.slice(m[0].length) };
}
