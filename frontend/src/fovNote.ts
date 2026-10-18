// HIPPARCHUS: the notes about the field of view (fix round M1 and M11, owner 2026-12-17). No imports (tests/fovNote.test.mjs transpiles this file alone). Wording only.

/** Under the control: the image of the series changes only when a new analysis is run. */
export const FOV_REFRESH_NOTE = "The field you choose is used the next time you press Analyse (or open a star); the images and the answer on the page do not change until then.";

/** Under a result: shown when the run used a larger field than the default, because a larger field can reduce the epochs used and so change the answer. */
export function fovResultNote(fov: number | undefined, defaultArcmin: number, nEpochs: number, nUsable: number): string | null {
  if (fov == null || !(fov > defaultArcmin)) return null;
  return `This run used a field of ${fov} arcmin, larger than the default ${defaultArcmin}. A larger field can reduce the number of epochs that can be used (here ${nEpochs} listed, ${nUsable} usable), and with fewer epochs the answer can change, for example from a change that is likely to "we can't tell". We recommend the default field of ${defaultArcmin} arcmin for the answer; use a larger field only to look around a fast-moving source.`;
}
