// The narration text. There is no voice recording: these lines are burned into the picture
// and written to ../hipparchus_aethenova_29s.en.srt and .vtt by scripts/make_srt.mjs (same source,
// so the two never drift). Times in ms on the 29.4 s timeline; shortest cue is 1.4 s.
// The first three lines (the first 10 s) state the idea; every number comes from docs/NUMBERS.md.
export type Cue = { text: string; startMs: number; endMs: number };

export const CUES: Cue[] = [
  { startMs: 300, endMs: 3500, text: "SPHEREx photographs the same star many times." },
  { startMs: 3800, endMs: 6900, text: "Most comparisons between those photographs are unfair." },
  { startMs: 7000, endMs: 10000, text: "HIPPARCHUS refuses them and shows the few it can trust." },
  { startMs: 10300, endMs: 12900, text: "These wavelengths are close enough to compare." },
  { startMs: 13200, endMs: 16500, text: "RW Aurigae: only 8 of 1,540 pairs pass the checks." },
  { startMs: 16500, endMs: 17900, text: "Barnard’s Star: no valid pair." },
  { startMs: 17900, endMs: 19900, text: "Barnard’s Star moves 10.29″ a year; Gaia DR3: 10.39″." },
  // One caption per shot. The RW Aurigae scene runs 20.0 to 22.2 s and the Barnard’s Star scene from 22.2 s,
  // so "Barnard’s Star: refused." no longer sits over the RW Aurigae picture. The three-word Barnard line is up 1.5 s.
  { startMs: 20100, endMs: 22200, text: "RW Aurigae: likely ×2.56 brighter, not confirmed." },
  { startMs: 22300, endMs: 23800, text: "Barnard’s Star: refused." },
  { startMs: 23900, endMs: 25900, text: "A known asteroid, not Planet X." },
  { startMs: 26200, endMs: 29200, text: "HIPPARCHUS has not found Planet X; it shows what can be trusted." },
];
