# AAVSO check of RW Aur: protocol, written 2026-12-16 BEFORE any AAVSO data were downloaded or seen

Owner authorization (2026-12-16): AAVSO photometry of RW Aur only, 2025-08-01 to 2026-10-01, at most 20 MB, public access only (no login). Nothing else is downloaded.

## Same rule as the ASAS-SN check (submission/evidence/external_check_rw_aur.json, "rule")

- Window: ±10 days around the mean date of each SPHEREx epoch group. The three group centres are fixed by the SPHEREx epochs, not by the AAVSO data:
  September 2025 = MJD 60920.882 (11 epochs), March 2026 = MJD 61106.292 (5 epochs), September 2026 = MJD 61291.277 (2 epochs).
- A group needs at least 3 points, otherwise it is "not covered" and is not interpolated.
- Per group: the median magnitude; its error is the median absolute deviation divided by √n, with a floor of 0.02 mag.
- Per pair of groups (September 2025 to March 2026, September 2025 to September 2026): the change in magnitude, its error (the two group errors added in quadrature) and its size in sigma.
- SPHEREx direction for both pairs is "brighter" (all 8 valid pairs of both group pairs).
- Outcome per pair: **consistent** = covered, the same sign as SPHEREx (brighter = a negative change in magnitude) and at least 3 sigma from zero; **inconsistent** = covered, the opposite sign and at least 3 sigma from zero; otherwise **no overlapping data** (not covered, or less than 3 sigma). Overall verdict: consistent only if both pairs are consistent; inconsistent if any pair is inconsistent; else no overlapping data.

## Choices fixed now so they cannot depend on the data

- **Primary band: Johnson V** (the AAVSO band with the most observers and closest to the ASAS-SN rows). Every other band (B, R, I, visual, TG and so on) is reported as a separate sensitivity run and never replaces the primary verdict. If V has too few points in a window, the primary verdict says "no overlapping data" and the other bands are only listed.
- Rows kept: validated and unvalidated both counted in two runs (primary = all rows that are not "fainter than" limits and have a magnitude uncertainty or not; sensitivity = only validated rows). Limit flags ("fainter than") are removed.
- Observers are reported by count and by their AAVSO observer codes only as the file gives them; no person is named beyond the code.
- Caveat to be written into the evidence: the star is a close binary (A + B about 1.49 arcsec apart (from Gaia DR3 positions)); a ground photometry aperture and the SPHEREx pixel both hold the blend, so only the combined light is compared. The band differs from SPHEREx D1 (0.75 to 1.12 µm). Direction and order of magnitude only.

## What is recorded

Source URL, retrieval date, file size, file sha256, the AAVSO acknowledgement text, the number of rows, bands and observers. The raw rows stay out of the repository (in the gitignored data cache) unless the AAVSO terms read at download time allow redistribution; the evidence records only the query, the checksum and the derived numbers.
