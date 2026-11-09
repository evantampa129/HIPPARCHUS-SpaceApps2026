// HIPPARCHUS: the "How to read this result" lines. Two lines per card: what the number is, and what it does not mean. No imports.
// Link to the written list of limitations, and the shape of one reading card.
export const LIMITATIONS_URL = "https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/main/docs/LIMITATIONS.md";
export interface ReadCard { id: string; title: string; is: string; isNot: string }
// The cards, in the order they are shown.
export const READ_CARDS: ReadCard[] = [
  { id: "badge", title: "Stored result or live quick look",
    is: "Where the result comes from: files kept on this server, or a quick live look at some of the images.",
    isNot: "A confirmation by another telescope. A quick look uses only part of the images." },
  { id: "verdict", title: "The verdict",
    is: "One word from a fixed rule that compares the brightness ratio of two photos with the calibration floor and the control star.",
    isNot: "Proof that the star itself changed, or a discovery." },
  { id: "ratio", title: "The ratio and the change in magnitudes",
    is: "How many times brighter or fainter the star is in the second photo, and the same change on the astronomers' magnitude scale.",
    isNot: "The star's brightness in absolute terms, or a measure of how important the change is." },
  { id: "floor", title: "The calibration floor",
    is: "The smallest change this setting can tell from instrument noise, found from stars that do not vary.",
    isNot: "An error bar on this one star." },
  { id: "control", title: "The control star",
    is: "A steady star measured in the same way: if it moves by a similar amount, the instrument is the likely cause.",
    isNot: "A second target, or a guarantee that no other star was affected." },
  { id: "curve", title: "The light curve",
    is: "One point for each usable photo, in time order.",
    isNot: "A complete record: gaps are the times SPHEREx did not look at this spot." },
];
