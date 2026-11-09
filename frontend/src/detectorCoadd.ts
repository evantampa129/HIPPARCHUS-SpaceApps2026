// HIPPARCHUS: pure helpers for the per-detector co-added images. No runtime imports (tests/detectorCoadd.test.mjs transpiles this file alone).
// Shapes of the server's list of per-detector co-added images.
export interface DetectorCoadd { detector: number; n_epochs: number }
export interface DetectorCoaddOther extends DetectorCoadd { reason: string }
export interface DetectorCoadds { detectors: DetectorCoadd[]; others?: DetectorCoaddOther[]; note: string }

// Server paths of the co-add list of one analysis and of one detector's image.
export const coaddListPath = (aid: string) => `/combine/${aid}/detector_coadds`;
export const coaddImagePath = (aid: string, detector: number) => `/combine/${aid}/detector_coadd.png?detector=${detector}`;

// True when the response has the expected shape (a detectors array and a note).
export function validCoadds(v: unknown): v is DetectorCoadds {
  const c = v as DetectorCoadds | null;
  return !!c && Array.isArray(c.detectors) && typeof c.note === "string";
}

/** The label under each image: what it is made of, so nobody reads it as a measurement. */
export const coaddLabel = (c: DetectorCoadd): string => `Median of ${c.n_epochs} epochs, detector D${c.detector}`;

/** The caption of a detector that has no image: why (too few epochs, or none stored). */
export const coaddOtherLabel = (c: DetectorCoaddOther): string => `Detector D${c.detector}: no co-added image, ${c.reason}.`;
