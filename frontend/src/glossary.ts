// HIPPARCHUS: plain-language meanings of the five words a first-time visitor meets (D-UX 2). Definitions only: the only number is the 5σ rule; no claim about any result.
export const GLOSSARY = {
  sigma: { term: "σ (sigma)", text: "A measure of how sure a change is. It is the size of the change divided by its uncertainty. The higher it is, the less likely the change is just noise; this tool calls a change real only from 5σ." },
  epoch: { term: "epoch", text: "One visit: the moment SPHEREx looked at the star. Each epoch is a separate exposure with its own date and wavelength." },
  wavelength: { term: "wavelength", text: "The colour of infrared light, in micrometres (µm). SPHEREx sees a star at a different wavelength on each visit, so two visits can only be compared when their wavelengths are close." },
  floor: { term: "calibration floor", text: "The smallest brightness change the instrument itself can be trusted to show. A change below this level could come from the instrument, so a conclusion is checked against it." },
  refused: { term: "refused pair", text: "Two visits the tool will not compare, because a difference between them could be something other than the star changing. The reason is always given." },
  // F3 (owner 2026-12-15): every other technical word that can appear in Show details. One plain sentence each; no numbers.
  flux: { term: "flux", text: "How much light the star sends us, measured in the same units in every photo." },
  ratio: { term: "flux ratio", text: "The brightness in the second photo divided by the brightness in the first; above one means brighter." },
  photon: { term: "photon noise", text: "The random scatter that comes from counting a finite number of light particles; it is the smallest error any photo can have." },
  cautious: { term: "cautious floor", text: "A safer version of the calibration floor that is set high enough to hold in almost every case we measured." },
  central: { term: "central floor", text: "The best single estimate of the calibration floor, taken from the control stars." },
  bh: { term: "Benjamini–Hochberg", text: "A standard way to keep false alarms down when many pairs of photos are tested at once." },
  pair: { term: "pair", text: "Two photos of the same star, taken on different dates, that we compare with each other." },
  magnitude: { term: "magnitude", text: "The astronomers' scale for brightness. A smaller number means brighter, and every extra magnitude makes a star about two and a half times fainter." },
  saturated: { term: "saturated", text: "So bright that the detector is overfilled, so the true brightness cannot be read." },
} as const;
export type TermKey = keyof typeof GLOSSARY;
