// Written mostly by an AI coding assistant (Anthropic Claude).
// The words of the student journey, in plain English with short sentences (owner: the app is English only). Numbers come from public/fooled/data.json; nothing here measures or decides anything.

export type Answer = "changed" | "no_change" | "cant_tell";
export type Badge = "trust" | "unsure" | "distrust";
export type Cause = "wavelength" | "noise" | "calibration" | "saturation";

/** One badge per state the app already has; colour, shape and word together. */
export const BADGE_MARK: Record<Badge, string> = { trust: "●", unsure: "▲", distrust: "✕" };
/** The small line under every data picture. */
export const SOURCE = "NASA SPHEREx";

export interface Words {
  exit: string; next: string; of: (i: number, n: number) => string;
  look: { title: string; text: string; go: string; alt: string };
  guess: { title: string; question: string; subtract: string; first: string; second: string; ignored: string; moves: string };
  answers: Record<Answer, string>;
  badge: string;
  badges: Record<Badge, string>;
  why: { notSame: string; right: string; wrong: (a: string) => string; rightLikely: string; wrongLikely: string; illustration: string; evidence: string };
  explain: Record<Cause, (n: Record<string, number>) => string>;
  draw: Record<"wavelength" | "saturation" | "calibration", string>;
  score: { title: (s: number, n: number) => string; learned: string; subtraction: (calls: number, pairs: number, refused: number) => string; big: string; help: string };
  big: { title: string; lead: string; left: (n: number) => string; bright: string; remove: string; back: string; alt: (n: number, k: number) => string; prev: string; next: string;
    causes: Record<string, string>; all: string; numbers: string; caption: (stars: string) => string; notFalse: string; once: string };
  help: { title: string; own: string; classroom: string; classOn: string; classOff: string; worlds: string; worldsNote: string; again: string; fool: string; back: string; provenance: string; notNasa: string };
}

export const WORDS: Words = {
  exit: "Exit", next: "Next", of: (i, n) => `${i} of ${n}`,
  look: { title: "Look", text: "Watch Barnard's Star move up inside the circle.", go: "Start guessing", alt: "Barnard's Star moving up, north, inside a fixed circle" },
  guess: { title: "Guess", question: "Did this star change?", subtract: "Second minus first", first: "First picture", second: "Second picture", ignored: "Show ignored pixels", moves: "It moves: second picture, higher than the circle." },
  answers: { changed: "It changed", no_change: "No clear change", cant_tell: "We can't tell" },
  badge: "Can we trust this comparison?",
  badges: { trust: "Yes", unsure: "Not sure", distrust: "No" },
  why: { notSame: "We can't tell does not mean the star stayed the same.", right: "Right.", wrong: (a) => `The evidence says: ${a}.`, rightLikely: "Right. Likely, not confirmed.", wrongLikely: "The evidence says: likely changed, not confirmed.", illustration: "ILLUSTRATION", evidence: "Evidence" },
  explain: {
    wavelength: (n) => `Subtraction shows ${n.percent}% change. But each picture saw a different infrared colour.`,
    noise: (n) => `${n.percent}% is too small: the camera varies.`,
    calibration: (n) => `×${n.times} brighter. A check star differs by ${n.control_percent}%.`,
    saturation: () => "Too bright for the camera. Its middle pixels are full.",
  },
  draw: { wavelength: "One star, two colours, two brightnesses", saturation: "A pixel can only hold so much light", calibration: "The camera's scale may shift between dates" },
  score: {
    title: (s, n) => `${s} of ${n}`,
    learned: "Check that pictures can be compared before believing a change.",
    subtraction: (calls, pairs, refused) => `Simple subtraction called ${calls} of ${pairs} good pairs of one star a change. We refuse to compare ${refused}.`,
    big: "See the big picture", help: "Now help",
  },
  big: {
    title: "The big picture", lead: "Every dot is a comparison someone could make.", left: (n) => `${n} comparisons pass the checks.`,
    bright: "Main reason: a star too bright for the camera.",
    remove: "Remove what can't be compared", back: "Show them all again", alt: (n, k) => `${n} dots, one for each pair of pictures; ${k} can be compared. The table below gives the counts.`,
    prev: "Previous dot", next: "Next dot",
    causes: { kept: "Passes the checks", wavelength: "Different wavelength", saturation: "Too bright for the camera", flagged: "Broken pixels", other: "Other reason" },
    all: "All pairs", numbers: "Show the numbers", caption: (stars) => `Stored picture pairs of ${stars}`, notFalse: "\"Can't be compared\" does not mean \"false\".", once: "Each pair is counted once, under its first reason. Many have several.",
  },
  help: {
    title: "Now help", own: "Try your own star", classroom: "Play it with your class",
    classOn: "Each pupil votes on their own phone and the screen shows only the counts.",
    classOff: "Our draft worksheet is in Greek.",
    worlds: "Search real sky pictures: Backyard Worlds", worldsNote: "Possibly no new pictures.", again: "Start again", fool: "Can you fool HIPPARCHUS?", back: "Back",
    provenance: "Data provenance", notNasa: "IRSA, SPHEREx. Not NASA.",
  },
};
