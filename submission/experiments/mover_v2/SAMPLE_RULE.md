# Validation sample rule (written before any validation listing or image was requested)

Written: 2026-12-27, with `date` output appended below. Script: fetch_validation.py.

1. Positions: barycentric mean ecliptic latitude 0, longitude 15, 45, 75, ..., 345 deg (12 positions), converted to ICRS.
2. Listing: `hipparchus.archive.query` at each position (DR1 and QR3).
3. Candidate sequences per position: one detector, frames sorted by time, split where the gap exceeds 2 days; a sequence
   qualifies with at least 3 visits (motion.visits, 0.5 h gap) and at least 5 frames. Only the earliest 20 frames are kept,
   and the kept frames must still qualify.
4. Choice: order by (visits of the kept frames, descending; start time; detector) and take the first 2 per position.
5. Cutouts: `hipparchus.cutouts.fetch`, 0.05 deg (the app default), at most 4 concurrent. Positions are processed in longitude
   order; a sequence that would take the total above 400 cutouts is skipped. A sequence with a failed or unreadable cutout
   keeps the others if it still qualifies, else it is dropped; no replacement.
6. No frame is removed for its content. No sequence is replaced after being looked at.
2026-12-27T20:55:57+02:00

## Secondary check: real known asteroids (rule written before any asteroid listing or image was requested)

- Objects: asteroid numbers 500, 501, 502, ... in order; the first 2 that yield a qualifying sequence (at most 30 numbers tried).
- For each, reference days 2025-08-01, 2025-08-11, ..., in order (12 days); the first day that qualifies is used.
- Position from JPL Horizons as seen from SPHEREx (500@-163182). Listing at that position; exposures within 0.75 day of
  the reference time, one detector; the Horizons position at each exposure must lie within 0.08 deg of the listing position
  on both axes; at least 3 visits and 5 frames; the earliest 20 frames.
- Cutouts of 0.2 deg centred on the reference position. Kleopatra, Tamriko and Agnes are development data and are not used.
- No pass mark; reported as recovered or not for v1 and v2 (a track within 12 arcsec median of Horizons over at least 3 visits).
2026-12-27T21:24:07+02:00
