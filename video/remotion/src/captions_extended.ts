// Burned-in captions of the extended film; also written to ../hipparchus_aethenova_extended.en.srt and .vtt.
// Times in ms, computed from the same scene starts as src/extended.tsx (3.5 s opening slot, then each scene). Numbers only from docs/NUMBERS.md.
import type { Cue } from "./captions";

export const CUES_EXTENDED: Cue[] = [
  { startMs: 200, endMs: 3400, text: "HIPPARCHUS refuses unfair comparisons and shows the ones it can trust." },
  { startMs: 3800, endMs: 9400, text: "RW Aurigae in two real SPHEREx images, a year apart: ×2.56 brighter. Is this change real?" },
  { startMs: 10000, endMs: 15400, text: "Each visit sees the star at a slightly different wavelength. Close pairs are compared; the rest are refused." },
  { startMs: 16100, endMs: 21000, text: "Before comparing epochs we check how far apart they sit on the sky. Experimental." },
  { startMs: 21800, endMs: 27000, text: "Aperture photometry sums the star’s real pixels and subtracts the local sky." },
  { startMs: 27800, endMs: 32900, text: "Barnard’s Star moves north across the sky as Gaia DR3 says it should. Experimental, not a blind test." },
  { startMs: 33600, endMs: 40300, text: "The app does this on demand: one number, a trust map, a reason for every refusal." },
  { startMs: 41300, endMs: 44800, text: "Statistical errors alone give 175σ." },
  { startMs: 45000, endMs: 48000, text: "With the conservative 10.0% floor it is 6.1σ, still above our 5σ rule." },
  { startMs: 48800, endMs: 52600, text: "Epsilon Indi B: a motion fit beats a static one (experimental); the app still says not measurable." },
  { startMs: 53300, endMs: 59100, text: "Barnard’s Star is flagged in all 58 exposures, so HIPPARCHUS refuses to compare it." },
  { startMs: 60000, endMs: 65000, text: "Simulated test: synthetic sources injected into real cutouts show how faint the aperture can still recover." },
  { startMs: 65600, endMs: 71400, text: "Asteroid Kleopatra matches JPL Horizons, 0.15–0.18 arcsecond rms. A known asteroid, not Planet X." },
  { startMs: 72100, endMs: 77200, text: "A distant planet would need stacking along trial motions. This is a simulated test: HIPPARCHUS has not found Planet X." },
];
