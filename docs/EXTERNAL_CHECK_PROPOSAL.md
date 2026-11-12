# Proposal: an independent check of the RW Aurigae brightening

**Status (7 December 2026): APPROVED by the owner and RUN. Outcome: CONSISTENT (direction and order of magnitude only). See "Result" below and `submission/evidence/external_check_rw_aur.json`.**

### Result (run 7 December 2026)

- **Route.** ASAS-SN Sky Patrol V3 (the documented HTTP API, anonymous): one cone search (15 arcsec) and one light curve (star_id 1026680, 4253 rows, 158 KB, SHA-256 `6a3378690cd5591b7bc100ed24b9a3ac4bcb635cd958e55bb821c94b328601bf`, release `85548276addd484b`). The raw file stays outside the repository. Sky Patrol V2 and the `pyasassn` client are retired, so the approved temporary virtual environment was not needed in the end.
- **Quality choice made before computing the groups:** the Sky Patrol Default mask 0x617 (includes the saturated-aperture flag) and detections only; every row and the strict mask 0x1F7F are sensitivity runs. No row after MJD 60800 carries the saturated flag.
- **Groups (g band, within +-10 days of each group's mean date):** September 2025 13.103 mag (n=39), March 2026 12.784 (n=36), September 2026 12.359 (n=18).
- **Changes:** -0.318 +- 0.042 mag (7.6 sigma) and -0.744 +- 0.036 mag (20.5 sigma): brighter, the same sign as all SPHEREx pairs of each group pair. By the rule above: **consistent**. The all-rows and strict-mask runs give the same outcome.
- **Limits:** g band is bluer than SPHEREx D1; the aperture (2 px of 8 arcsec) holds both stars and about 57% of its light is from neighbours (Sky Patrol's own estimate); one star and one telescope. It supports direction and order of magnitude, not the size, and it is not a test of the 5 sigma rule.
- **Still open:** an AAVSO file would be a second, independent check; the owner can add it.

### Attempt log

- **Terms read.** ASAS-SN asks that publications using its light curves cite Shappee et al. (2014) and Kochanek et al. (2017), and credits grant GBMF5490 for making the light curves public; it asks for a small number of light curves per user (the page says to contact the team above 100 objects). The AAVSO Data Usage Guidelines (October 2025) ask for the recommended acknowledgement text for the AAVSO International Database and the AAVSO facility keyword in publications. We will use that wording exactly; redistribution of the rows in this repository is not assumed, so only the query, the date, a checksum and the derived numbers will be published.
- **ASAS-SN Sky Patrol v1 (public web service, one request):** RW Aur is in it (source AP617882, 1.9 arcsec from the position, 166 epochs, mean V 11.93, data release DR9), but the light curve ends at HJD 2458384 (November 2018). It does **not** cover the SPHEREx epochs (September 2025 to September 2026), so it cannot test the brightening. This is recorded as a finding of the attempt, not as support or contradiction. About 7 KB was retrieved and is not kept in the repository.
- **ASAS-SN Sky Patrol v2** (continuously updated) would cover the dates, but its supported access is through the `pyasassn` Python client; installing that package in a throwaway environment was not permitted in this session, so it was not tried.
- **AAVSO:** the public data pages are behind a bot challenge and the web-observation results address redirects to a page that returns "not found" for a plain request. No workaround was attempted. The AAVSO data-access portal needs to be used by a person, or an AAVSO-supported API route has to be named.

### What is needed to finish (owner)

1. Either allow installing `pyasassn` in a throwaway environment outside the repository for one cone search at the RW Aur position (one light curve, same volume as above), or
2. download the RW Aur observations for 2025-08-15 to 2026-10-01 from the AAVSO data-access portal yourself and place the file where the check can read it (the file stays out of the repository unless the terms allow it).

The method, windows and pass and fail rule below are unchanged.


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
