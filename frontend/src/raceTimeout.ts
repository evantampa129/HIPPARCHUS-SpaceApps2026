// HIPPARCHUS: wait for a promise, but never longer than `ms` (a typed position must not hang if the list of stored stars never answers). No runtime imports.
export const STORED_LIST_WAIT_MS = 5000;

/** Resolves with true when the promise settled in time, false when the time ran out first (the promise is left alone). Never rejects. */
export function settledWithin(p: Promise<unknown>, ms: number): Promise<boolean> {
  return new Promise((resolve) => {
    const timer = setTimeout(() => resolve(false), ms);
    p.then(() => { clearTimeout(timer); resolve(true); }, () => { clearTimeout(timer); resolve(true); });
  });
}
