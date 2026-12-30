// Written mostly by an AI coding assistant (Anthropic Claude).
// The words of the student journey, in plain English with short sentences (owner: the app is English only). Numbers come from public/fooled/data.json; nothing here measures or decides anything.

export type Answer = "changed" | "no_change" | "cant_tell";
export type Badge = "trust" | "unsure" | "distrust";
export type Cause = "wavelength" | "noise" | "calibration" | "saturation" | "flagged";

/** One badge per state the app already has; colour, shape and word together. */
export const BADGE_MARK: Record<Badge, string> = { trust: "●", unsure: "▲", distrust: "✕" };

export interface Words {
  exit: string; next: string; of: (i: number, n: number) => string;
  look: { title: string; text: string; go: string; alt: string };
  guess: { title: string; question: string; subtract: string; first: string; second: string; broken: string; faint: string; moves: string };
  answers: Record<Answer, string>;
  badges: Record<Badge, string>;
  why: { notSame: string; right: string; wrong: (a: string) => string; rightLikely: string; wrongLikely: string; illustration: string; evidence: string };
  explain: Record<Cause, (n: Record<string, number>) => string>;
  draw: Record<"wavelength" | "saturation" | "calibration", string>;
  score: { title: (s: number, n: number) => string; learned: string; subtraction: (calls: number, pairs: number, refused: number) => string; big: string; help: string };
  big: { title: string; lead: string; left: (n: number) => string; remove: string; back: string; alt: (n: number, k: number) => string; prev: string; next: string;
    causes: Record<string, string>; all: string; caption: (stars: string) => string; notFalse: string; once: string };
  help: { title: string; own: string; classroom: string; classOn: string; classOff: string; worlds: string; worldsNote: string; again: string; fool: string; back: string };
}

export const WORDS: Words = {
  exit: "← Exit", next: "Next", of: (i, n) => `Picture pair ${i} of ${n}`,
  look: { title: "Look", text: "Watch the star creep upward inside the circle. It is Barnard's Star, moving across the sky.", go: "Start guessing", alt: "Barnard's Star creeping upward inside a fixed circle" },
  guess: { title: "Guess", question: "Did this star change?", subtract: "Second minus first: a big change?", first: "First", second: "Second", broken: "Dark red marks pixels we do not trust.", faint: "WISE 0855 is very faint. You can hardly see it here.", moves: "This star moves. In the second picture it sits lower than the circle." },
  answers: { changed: "It changed", no_change: "No clear change", cant_tell: "We can't tell" },
  badges: { trust: "Trust it", unsure: "Not sure", distrust: "Don't trust it" },
  why: { notSame: "We can't tell does not mean the star stayed the same.", right: "Right.", wrong: (a) => `The evidence says: ${a}.`, rightLikely: "Right. Likely, not confirmed.", wrongLikely: "The evidence says: likely changed, not confirmed.", illustration: "ILLUSTRATION", evidence: "See the evidence" },
  explain: {
    wavelength: (n) => `Subtraction shows ${n.percent}% change in ${n.minutes_apart} minutes. But each picture saw a different colour of infrared light.`,
    noise: (n) => `The two readings differ ${n.times} times. That is within the noise, so no clear change can be seen.`,
    calibration: (n) => `Likely changed, not confirmed: ×${n.times}. A nearby check star also differs by ${n.control_percent}%.`,
    saturation: () => "This star is too bright for the camera. Its middle pixels are full, so its brightness cannot be read.",
    flagged: () => "Pixels on the star are marked as broken in the first picture. A number read from them would not be safe.",
  },
  draw: { wavelength: "One star, two colours, two brightnesses", saturation: "A pixel can only hold so much light", calibration: "The camera's scale may shift between dates" },
  score: {
    title: (s, n) => `${s} of ${n}`,
    learned: "Before you believe a change, check that the two pictures can be compared.",
    subtraction: (calls, pairs, refused) => `In our test, simple subtraction called ${calls} of ${pairs} pairs of good pictures of one star a change. We refuse to compare ${refused} of them.`,
    big: "See the big picture", help: "Now help",
  },
  big: {
    title: "The big picture", lead: "Every dot is a comparison someone could make.", left: (n) => `${n} comparisons pass the checks.`,
    remove: "Remove what can't be compared", back: "Show them all again", alt: (n, k) => `${n} dots, one for each pair of pictures; ${k} can be compared. The table below gives the counts.`,
    prev: "Previous dot", next: "Next dot",
    causes: { kept: "Passes the checks", wavelength: "Different wavelength", saturation: "Too bright for the camera", flagged: "Broken pixels", other: "Other reason" },
    all: "All pairs", caption: (stars) => `Stored picture pairs of ${stars}`, notFalse: "\"Can't be compared\" does not mean \"false\".", once: "Each pair is counted once, under its first reason. Many have several.",
  },
  help: {
    title: "Now help", own: "Try your own star", classroom: "Play it with your class",
    classOn: "Each pupil votes on their own phone and the screen shows only the counts.",
    classOff: "Pupils can vote by raising hands. Our draft worksheet is written in Greek.",
    worlds: "Search real sky pictures: Backyard Worlds", worldsNote: "That project may be waiting for new pictures.", again: "Start again", fool: "Can you fool HIPPARCHUS?", back: "Back",
  },
  };
