// Written mostly by an AI coding assistant (Anthropic Claude).
// Classroom mode: the fixed questions and the class code. No names, no accounts, no typed answers.

export const CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
export const CODE_LENGTH = 6;
export type QuestionId = "before" | "case" | "after";
export type Counts = { n: number; counts: number[]; percent: number[] | null };
export type ClassState = { code: string; expires_in_s: number; min_for_percent: number; questions: Record<QuestionId, Counts> };

/** Only the characters a code can have, in capitals, at most six. */
export const cleanCode = (typed: string): string => [...typed.toUpperCase()].filter((c) => CODE_ALPHABET.includes(c)).join("").slice(0, CODE_LENGTH);

const SAME = {
  text: "Two pictures of one place differ. What do you need before you call it a change?",
  choices: ["Only that the difference is large", "That both pictures were taken in a way that can be compared", "I am not sure"],
};
export const QUESTIONS: Record<QuestionId, { title: string; text: string; choices: string[] }> = {
  before: { title: "Question before", ...SAME },
  case: { title: "Vote on a real case", text: "These two pictures of RW Aurigae were taken 2 minutes apart. Did the star change?", choices: ["Yes, it changed", "No, it stayed the same", "These two pictures cannot tell"] },
  after: { title: "Question after", ...SAME },
};
export const ORDER: QuestionId[] = ["before", "case", "after"];

/** One line of the teacher's table: a count, and a percentage only when the server gives one. */
export const tally = (c: Counts, i: number): string => (c.percent ? `${c.counts[i]} (${c.percent[i]}%)` : `${c.counts[i]}`);
