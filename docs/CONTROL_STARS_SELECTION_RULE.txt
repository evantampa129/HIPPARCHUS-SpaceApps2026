# Control stars for the error floor: selection rule (written before any data was looked at)

Status: DRAFT rule, committed before any control star was chosen, any cutout downloaded or any measurement made. It changes no frozen method, threshold or stored result.

## Purpose

The error floor says how far a quiet star's measured brightness moves when nothing real happens. This rule fixes, in advance, which 24 quiet stars are used to measure it, so that nobody can pick stars that make the floor look good or bad.

## The rule (all of it is applied by `backend/scripts/select_control_stars.py`)

1. Catalogue: Gaia DR3 `gaia_source`, through the public Gaia TAP service. Nothing else is read for the selection. No SPHEREx cutout is downloaded and no light curve is looked at.
2. A star is a candidate only if all of these hold:
   - it has no entry in the Gaia variability classifier table and `phot_variable_flag` is not `VARIABLE`;
   - `ruwe` is below 1.4;
   - Gaia RP is between 9.0 and 13.0;
   - the galactic latitude is at least 10 degrees away from the plane (|b| ≥ 10);
   - no other Gaia source within 18 arcseconds is brighter than the star's G plus 2.5 magnitudes;
   - it is further than 0.15 degrees from every position already used anywhere in this repository (checked by the same helper as the blind test).
3. The sky is cut into the same 12 cells as the blind test round 2 (four right-ascension bands times three declination bands). Candidates are sorted by Gaia `source_id`, ascending, inside each cell.
4. The first candidate of each cell, then the second of each cell, and so on (round robin over the cells in cell order), are taken until 24 stars are chosen. No other ordering, no skipping, no replacement of a star that later looks odd.
5. The list is written once to `submission/control_stars/targets.json` with the SHA-256 of the answer of each catalogue query. The script refuses to run again if the file exists.
6. A chosen star is dropped only for a reason that is written down before it is measured: the archive lists fewer than 20 exposures for it. Dropped stars are counted and listed with the reason; they are not replaced by hand.

## What is not decided here

How the error floor is computed from the 24 stars, and what counts as agreement with the current floor, is set in a separate pre-registration before the first cutout is downloaded. Measurement needs hours of downloads and is not started by this commit.

## Deviations recorded on 23 December 2026

The original selector stopped after 422 rows ordered by Gaia source ID. The round robin received candidates from just one of 12 cells. All 24 stars occupy one 1.1° patch (maximum separation 1.125°). This limits the estimate to that field. The recorded list, measurements and registered text are preserved. Future selection code queries each cell separately.
