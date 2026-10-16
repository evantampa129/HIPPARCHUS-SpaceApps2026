// HIPPARCHUS: pure helpers for the per-detector co-added images (C5). No runtime imports (tests/detectorCoadd.test.mjs transpiles this file alone).
export interface DetectorCoadd { detector: number; n_epochs: number }
export interface DetectorCoadds { detectors: DetectorCoadd[]; note: string }

export const coaddListPath = (aid: string) => `/combine/${aid}/detector_coadds`;
export const coaddImagePath = (aid: string, detector: number) => `/combine/${aid}/detector_coadd.png?detector=${detector}`;

export function validCoadds(v: unknown): v is DetectorCoadds {
  const c = v as DetectorCoadds | null;
  return !!c && Array.isArray(c.detectors) && typeof c.note === "string";
}

/** The label under each image: what it is made of, so nobody reads it as a measurement. */
export const coaddLabel = (c: DetectorCoadd): string => `Median of ${c.n_epochs} epochs, detector D${c.detector}`;
