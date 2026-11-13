// HIPPARCHUS: plain-language meanings of the five words a first-time visitor meets (D-UX 2). Definitions only: the only number is the 5σ rule; no claim about any result.
export const GLOSSARY = {
  sigma: { term: "σ (sigma)", text: "A measure of how sure a change is. It is the size of the change divided by its uncertainty. The higher it is, the less likely the change is just noise; this tool calls a change real only from 5σ." },
  epoch: { term: "epoch", text: "One visit: the moment SPHEREx looked at the star. Each epoch is a separate exposure with its own date and wavelength." },
  wavelength: { term: "wavelength", text: "The colour of infrared light, in micrometres (µm). SPHEREx sees a star at a different wavelength on each visit, so two visits can only be compared when their wavelengths are close." },
  floor: { term: "calibration floor", text: "The smallest brightness change the instrument itself can be trusted to show. A change below this level could come from the instrument, so a conclusion is checked against it." },
  refused: { term: "refused pair", text: "Two visits the tool will not compare, because a difference between them could be something other than the star changing. The reason is always given." },
} as const;
export type TermKey = keyof typeof GLOSSARY;
