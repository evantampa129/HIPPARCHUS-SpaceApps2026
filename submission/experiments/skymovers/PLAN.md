# Slow-mover finder for the sky film, v0.1 (EXPERIMENTAL). Written 2026-12-27T01:43:25+02:00, before any run.

Question: can sources that move between SPHEREx visits (months) be picked out of the film's per-visit frames without being told where they are?

Method (fixed): per-visit linear median frames on the film grid; sources = local maxima above 5 robust sigma of a 1-pixel-smoothed frame, centroid from a
Gaussian fit; a source seen within 3" of the same place in two or more other visits is static and is not linked; a track needs detections in at least 3 visits,
speed 4 to 15 arcsec/yr, total displacement at least 6", weighted linear-fit residual RMS at most 2.5", match radius 4". No tuning after results.

Acceptance (fixed):
 E1 real movers: finds Barnard's Star and Epsilon Indi B within 5" of the catalogue path. WISE 0855 is reported whatever happens.
 E2 injection-recovery into real data (positions, directions, speeds drawn at random; point sources added to the exposures): completeness reported against
    brightness and speed; "usable" only if at least 80% of sources with per-visit S/N >= 10 are recovered.
 E3 false tracks: on fields without injection, and on the same fields with visit times shuffled: usable only if the mean number of unmatched tracks per field
    with no catalogued mover is below 0.5.
If E2 or E3 fails, the finder is not shown in the app and the result is recorded.

Amendment 2026-12-27T01:44:09+02:00, still before any run: the static rule "within 3\" in two or more other visits" would remove a real 4.7\"/yr mover whose visits are clustered
(arithmetic, not a result). Replaced by: static = a detection within 2.5\" of the same place in a visit at least 0.75 yr away.

## Result of v0.1 (run before 2026-12-27T01:51:13+02:00)
E2 FAILED: 39 of 145 injected sources with nominal S/N >= 10 and enough displacement recovered (27%, mark 80%). E3 passed (0.36). Not shown in the app.
Evaluator bug found: E1 assumed the film centre is each star's 2026.0 position; truth positions corrected from catalogue coordinates (method unchanged).

## v0.2, written 2026-12-27T01:51:13+02:00, before running it
One change: detection runs on (visit frame - median of the OTHER visit frames), positive peaks only; the catalogue-style static filter is dropped (the
subtraction replaces it). Linking and every other number are unchanged. Same pass marks E1-E3, injection seed 20261228 (new). One run; no further variants.

## Result of v0.2
E1 FAILED (none of the three movers), E2 FAILED (7 of 169 at S/N >= 10), E3 FAILED (2.2 tracks per shuffled field). Worse than v0.1.
Decision: no automatic mover finder in the app. No further variants were tried, so that the pass marks are not tuned against. Module kept here (skymovers.py).
Why v0.2 likely failed (not tested): exposures of one detector sample different wavelengths in different visits, so static stars do not cancel in a difference.
