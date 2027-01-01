// HIPPARCHUS: the feedback links. The app stores NOTHING; a link only opens the owner's Google Form in a new tab, prefilled with the star name and the plain answer.
// Pure and import-free so node can test it. The address and the entry ids live in feedbackConfig.json; with an empty address every link is hidden (no dead links).
// The form address, and the ids of the form entries to prefill.
export type FeedbackConfig = { FEEDBACK_FORM_URL: string; entry_star?: string; entry_answer?: string; entry_clear?: string };
export const MAX_ANSWER_CHARS = 300;

/** The form is offered only when the owner has set its address. */
export const feedbackEnabled = (c: FeedbackConfig): boolean => /^https:\/\//.test((c.FEEDBACK_FORM_URL ?? "").trim());

/** At most `max` characters, cut at a word, with an ellipsis when it was cut. */
export function clip(text: string, max = MAX_ANSWER_CHARS): string {
  const t = text.replace(/\s+/g, " ").trim();
  if (t.length <= max) return t;
  const cut = t.slice(0, max - 1);
  const sp = cut.lastIndexOf(" ");
  return `${(sp > max * 0.6 ? cut.slice(0, sp) : cut).trimEnd()}…`;
}

/** The form address with the prefilled entries; null when the form is not set. `clear` is "Yes" or "No" and is sent only when the form has an entry for it. */
export function feedbackUrl(c: FeedbackConfig, star?: string, answer?: string, clear?: "Yes" | "No"): string | null {
  if (!feedbackEnabled(c)) return null;
  const base = c.FEEDBACK_FORM_URL.trim().split("#")[0];
  const [path, query = ""] = base.split("?");
  // keep what the owner pasted (for example usp=pp_url), drop any entry the owner left in it: ours replace them
  const kept = query.split("&").filter((p) => p && !/^entry\.\d+=/.test(p));
  const add = (id: string | undefined, v: string | undefined) => { if (id && v) kept.push(`entry.${id.replace(/^entry\./, "")}=${encodeURIComponent(v)}`); };
  add(c.entry_star, star ? clip(star, 120) : undefined);
  add(c.entry_answer, answer ? clip(answer) : undefined);
  add(c.entry_clear, clear);
  return kept.length ? `${path}?${kept.join("&")}` : path;
}
