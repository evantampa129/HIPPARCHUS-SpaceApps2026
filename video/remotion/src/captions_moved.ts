// The 30-second film "See what moved". No voice recording: these lines are burned into the picture and written to
// ../hipparchus_moved_30s.en.srt and .vtt by scripts/make_srt.mjs. Every number is the one the app shows.
export type Cue = { text: string; startMs: number; endMs: number };

export const CUES: Cue[] = [
  { startMs: 300, endMs: 4800, text: "Barnard’s Star on real survey pictures, 1950 to 2026." },
  { startMs: 5000, endMs: 9800, text: "Circle: where it started. Line: Gaia’s published path." },
  { startMs: 10300, endMs: 12100, text: "Two SPHEREx pictures, two minutes apart." },
  { startMs: 12200, endMs: 13300, text: "Subtract them." },
  { startMs: 13500, endMs: 16800, text: "Subtraction shows 30% change. Different colours: not comparable." },
  { startMs: 17200, endMs: 21800, text: "Barnard’s Star’s motion, in arcseconds a year. Experimental." },
  { startMs: 22200, endMs: 24500, text: "Epsilon Indi B, Kapteyn’s Star, RW Aurigae (likely, not confirmed)." },
  { startMs: 24600, endMs: 25900, text: "Any position: ask the app." },
  { startMs: 26300, endMs: 29600, text: "HIPPARCHUS has not found Planet X." },
];
