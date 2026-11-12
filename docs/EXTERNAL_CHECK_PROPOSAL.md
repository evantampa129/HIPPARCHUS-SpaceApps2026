# Proposal: an independent check of the RW Aurigae brightening

**Status: PROPOSAL ONLY. Nothing has been downloaded. This needs the team owner's written approval before any data are fetched.**

## Why

HIPPARCHUS measures RW Aur getting brighter between SPHEREx epochs (×2.56 in the best pair, 8 of 8 valid pairs reach 5σ on the statistical error, 7 of 8 with the central floor, 2 of 8 with the conservative floor; the floor rests on N=6 control ratios and is poorly constrained). Every number so far comes from SPHEREx itself. A light curve from a different telescope, taken on the same dates, would test the sign and rough size of the change with data we did not process.

## What would be compared

- **Target:** RW Aur (A and B are a close binary; the SPHEREx pixel holds both, so only the combined light is compared).
- **SPHEREx epochs to match:** the 18 usable epochs of detector D1 in the stored run, in three groups: September 2025 (11 epochs), March 2026 (5), September 2026 (2). The 8 valid pairs span 181 to 371 days.
- **Independent data:** ground-based optical photometry around those dates.
  - *AAVSO International Database* (visual and CCD observers, V and other bands).
  - *ASAS-SN Sky Patrol* (g and V band, public light-curve server).
  Either one, or both if one has gaps. Which to use is the owner's choice.
- **Volume:** a light curve of one star: a few thousand rows of date, magnitude and error at most. No images and no catalogue downloads. Expected size: well under 1 MB.

## Terms to confirm before downloading (owner to check; not verified here)

- AAVSO: the terms of use and the acknowledgement wording the database asks for, and whether redistributing the extracted rows in this repository is allowed (if not, we publish only the comparison numbers and the query, not the rows).
- ASAS-SN: the data policy and citation wording for Sky Patrol light curves, and the same redistribution question.
- If a licence forbids redistribution, the rows stay out of the repository and the evidence file records only the query, the retrieval date, a checksum of the retrieved file and the derived numbers.

## Method (fixed now, before any data are seen)

1. For each SPHEREx epoch group, take the ground-based points within ±10 days of its mean date. A group with fewer than 3 points is reported as "not covered", not interpolated.
2. For each group compute the median magnitude and its standard error (median absolute deviation / √n, with a floor of 0.02 mag for the observers' scatter).
3. For each of the two group pairs that make the SPHEREx pairs (September 2025 to March 2026, September 2025 to September 2026), compute the ground-based change in magnitude and its error.
4. Compare the **sign** and the **size** with the SPHEREx result for the same group pair. The ground-based band differs from SPHEREx D1 (0.75 to 1.12 µm), and RW Aur is an irregular, spotted and accreting variable, so the comparison is of direction and order of magnitude, not of equality.

## Pass and fail, fixed in advance

- **Consistent:** both group pairs are covered, and for each the ground-based change has the same sign as the SPHEREx change and differs from zero by at least 3 times its error.
- **Not consistent:** a covered group pair where the ground-based change has the opposite sign and differs from zero by at least 3 times its error.
- **Inconclusive:** anything else, including a group pair that is not covered. This is reported as inconclusive, not as support.

No threshold or window is changed after the data are seen. The stored evidence and the 5σ rule are not touched.

## What we will do with the result

If the owner approves, we run it and report the outcome whatever it is, in the technical report TR-01 (revision 1.1) and in the README, with the query, the date and the checksum. A result of "not consistent" or "inconclusive" is published as such.

## WAITING FOR OWNER

1. Approve or refuse the download (one light curve, under 1 MB).
2. Choose AAVSO, ASAS-SN or both.
3. Confirm the terms of use and the acknowledgement wording.
