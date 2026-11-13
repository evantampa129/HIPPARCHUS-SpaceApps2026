// The narration text. There is no voice recording: these lines are burned into the picture
// and written to ../hipparchus_aethenova_29s.en.srt by scripts/make_srt.mjs (same source,
// so the two never drift). Times in ms on the 29.4 s timeline; each line stays up 3.4 s or more.
export type Cue = { text: string; startMs: number; endMs: number };

export const CUES: Cue[] = [
  { startMs: 300, endMs: 3900, text: "Since antiquity, we’ve watched the stars for change." },
  { startMs: 4200, endMs: 7900, text: "Now SPHEREx observes the infrared sky." },
  { startMs: 8200, endMs: 12900, text: "But apparent changes can deceive us." },
  { startMs: 13200, endMs: 19900, text: "HIPPARCHUS tests the evidence before drawing conclusions." },
  { startMs: 20200, endMs: 25900, text: "From changing stars to moving objects, every result must stand up to scrutiny." },
];
