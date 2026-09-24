# Plan: measuring the calibration floor from many field stars per pair

**Status (7 December 2026): the owner approved running it offline on the stored cutouts, with no download. Step 1 was run and the plan stops here: 0 of 8 valid RW Aur pairs have 10 or more reference stars (the counts per pair are [1, 2, 1, 1, 0, 0, 2, 1]; most stars in any pair: 2). The criterion was fixed before running, so the method is reported as not useful at this cutout size. No number in the project depends on it.**

Result: `submission/evidence/ensemble_star_count.json` (EXPERIMENTAL), written by `backend/scripts/make_ensemble_star_count.py`; reference stars are the local maxima that pass the criteria the single control star already uses, detected above 10 flux errors in the earlier epoch and finite in the later one. Steps 2 to 4 were not started. What would change this: larger cutouts (needs new downloads, not approved) or a denser field.

## The problem

The calibration floor (central 2.3%, conservative 10.0%) rests on N=6 control ratios, all from one field (RW Aur), so it is poorly constrained. For most targets no control star exists in the cutout at all.

## The idea

Ensemble photometry (Honeycutt 1992, *Publications of the Astronomical Society of the Pacific* 104, 435, DOI 10.1086/133015; the title and DOI were checked on 7 December 2026): in each exposure, every star has a measured magnitude equal to its own constant magnitude plus a term for the exposure that is common to all stars in the image. Solving this by linear least squares over many stars and many exposures gives, for each pair of exposures, the common offset and a measured scatter of the stars around it. That scatter is a floor measured on the same pair that is being judged, from many stars, instead of from six ratios of one field.

## What it would take

1. **Stars per pair.** Every pair of stored cutouts of one target and detector, with all stars in the field that pass the existing reference-star criteria (not saturated, no flagged pixels, measured in both exposures). The stored cutouts are 3 arcmin wide, so the count is small in sparse fields; the plan is to count them first and stop if too few pairs have 10 or more.
2. **Wavelength.** SPHEREx epochs differ in wavelength at a given pixel, so a star's magnitude depends on the exposure. The model needs a colour-and-wavelength term, or the stars must be restricted to pairs that pass the half-channel wavelength rule. The restriction is the plan; a wavelength term is a later extension.
3. **Floor per pair.** The robust scatter of the star ratios around the common offset (median absolute deviation), reported with its sampling uncertainty, not a single number for the target.
4. **Rule fixed in advance.** The 5σ rule and the stored evidence stay unchanged. The new floor is written next to the old one and labelled EXPERIMENTAL. The pass and fail criterion is fixed before running: the method counts as useful only if at least 10 stars are available in at least half of the valid RW Aur pairs and its floor for those pairs agrees with the N=6 floor within its own uncertainty. Otherwise it is reported as not useful.
5. **Cost.** Offline, on the stored cutouts only. No download.

## Limits already known

- The stars are fainter and fewer than the targets of interest, and some are variable; the method assumes constant stars, so variable ones must be rejected by their scatter across all exposures.
- The resampling bias of about 1% (README, Known limits) acts on stars as well as on the target and has to be separated.
- With few stars per pair the floor is still poorly constrained; the plan says so before running, not afterwards.

## Decision

Approved by the owner (offline, cached cutouts only). Step 1 gave the answer above; nothing further is planned.
