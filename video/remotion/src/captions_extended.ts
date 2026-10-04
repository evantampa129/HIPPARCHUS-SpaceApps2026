// Burned-in captions of the extended film; also written to ../hipparchus_aethenova_extended.en.srt.
// Times in ms, computed from the same clip lengths as src/extended.tsx.
import type { Cue } from "./captions";

export const CUES_EXTENDED: Cue[] = [
  { startMs: 200, endMs: 5566, text: "RW Aurigae in two real SPHEREx images, a year apart, 2.56× brighter. Is this change real?" },
  { startMs: 6300, endMs: 11633, text: "Each visit sees the star at a slightly different wavelength. Close pairs are compared; the rest are refused." },
  { startMs: 12366, endMs: 17400, text: "Before comparing epochs we check their registration: residual offsets of 0.07 to 0.22 pixel in seven pairs. Experimental." },
  { startMs: 18133, endMs: 23366, text: "Aperture photometry sums the star's real pixels and subtracts the local sky." },
  { startMs: 24100, endMs: 29133, text: "Barnard's Star moves +10.28 ± 0.25 arcseconds a year north in 46 centroids; Gaia DR3 gives +10.36. Experimental, not blind." },
  { startMs: 29866, endMs: 36800, text: "The working app does this on demand: archive search, quality checks, timeline and comparison." },
  { startMs: 37533, endMs: 44366, text: "Statistical errors give 175σ. With the conservative 10% floor it is 6.1σ, still above our 5σ rule." },
  { startMs: 45100, endMs: 51533, text: "Epsilon Indi B: a proper-motion model scores higher than static or independent ones. Experimental, not a blind test." },
  { startMs: 52266, endMs: 58300, text: "Barnard's Star is flagged in all 58 exposures, so HIPPARCHUS refuses to compare it." },
  { startMs: 59033, endMs: 64666, text: "Simulated test: synthetic sources injected into 57 real cutouts show how faint the aperture can still recover." },
  { startMs: 65400, endMs: 71133, text: "Asteroid Kleopatra: 31 real detections in 7 visits match JPL Horizons with 0.15–0.18 arcsecond rms." },
  { startMs: 71866, endMs: 77200, text: "A distant planet would need stacking along trial motions. This is a simulated test: HIPPARCHUS has not found Planet X." },
];
