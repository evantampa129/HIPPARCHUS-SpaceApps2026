// What the All-Sky Explorer hands to the Analysis form when the map still shows the position a name was resolved to. No imports, so the tests load it on their own.

// A resolved name's position with its proper motion, and the motion handed to the form.
export interface ResolvedPosition { ra: number; dec: number; epoch: number; pm_ra_masyr: number | null; pm_dec_masyr: number | null }
export interface Motion { epoch: number; pmRa: number; pmDec: number }

/** The proper motion and epoch of a resolved name, when the map centre is still at its position (within 0.0002 degrees); otherwise null: a
 *  position the person moved to by hand has no proper motion we know of. */
export function motionForCentre(res: ResolvedPosition | undefined | null, centre: { ra: number; dec: number }): Motion | null {
  if (!res || res.pm_ra_masyr == null || res.pm_dec_masyr == null) return null;
  const near = Math.abs(centre.dec - res.dec) < 2e-4 && Math.abs(((centre.ra - res.ra + 540) % 360) - 180) < 2e-4 / Math.max(Math.cos((res.dec * Math.PI) / 180), 0.05);
  return near ? { epoch: res.epoch, pmRa: res.pm_ra_masyr, pmDec: res.pm_dec_masyr } : null;
}
