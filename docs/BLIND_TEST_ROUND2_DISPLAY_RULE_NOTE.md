# Blind test round 2: the display rule in force (note dated 2026-12-16)

Written 2026-12-16, before round 2 starts. The round-2 pre-registration (`BLIND_TEST_ROUND2_PREREGISTRATION.md`) is frozen and is not edited; this note sits beside it.

## The rule

Owner decision of 2026-12-16, a display rule only:

- The chip "Changed", and "Likely changed" (the sentence "likely brighter/fainter, not confirmed"), is shown only when at least one valid pair still passes the 5-sigma rule once the central calibration floor (2.3%) is counted.
- When pairs reach 5 sigma on photon noise alone and none passes the central floor, the chip is "No clear change" and the plain sentence says the difference is within the calibration allowance.
- Nothing else changes: method v2.1, DETECTION_SIGMA = 5.0, every threshold, the protected holdout and the frozen evidence stay as they are. The photon-noise flag of each pair (`changed`) is still reported in the pair table.

## Why

WASP-18, a stable star, was called "Likely changed" with 21 of 92 valid pairs at 5 sigma on photon noise and 0 passing the central or the conservative floor (`submission/evidence/fainter_stars.json`). RW Aur keeps "Likely changed": 7 of its 8 valid pairs pass the central floor.

## What this means for round 2

- Round 2 is scored with this display rule in force from the start. The rule was fixed before any round-2 star was run and will not be changed during round 2.
- The photon-noise flag, the central-floor result and the conservative-floor result are all reported for every round-2 star, so the effect of the rule can be read off directly.
- A round-2 star that the old rule would have called "Changed" or "Likely changed" and the new rule calls "No clear change" is listed as such, with its pair counts.
- Code: `frontend/src/verdict.ts`. Tests: `frontend/tests/verdict.test.mjs` (RW Aur stays "Likely changed"; WASP-18 gives "No clear change").

## Update of 2026-12-17 (display rule only)

Owner decision, written before any round-2 star is scored: one display rule for every target, live and stored. "Changed" needs at least one valid pair that passes 5 sigma with the conservative (10%) floor and whose comparison star agrees; "Likely changed" needs a pair that passes with the central floor (2.3%) but not both of those; otherwise "No clear change". Reason: Epsilon Indi B showed "Changed" (about ×1.20) although none of its 2 live pairs survives the conservative floor (1.7 sigma), while RW Aur, with stronger evidence, showed "Likely changed". The pre-registration is not edited; method v2.1, DETECTION_SIGMA = 5.0 and every threshold stay as they are. Code: `frontend/src/verdict.ts` and its mirror `backend/hipparchus/display_verdict.py`; tests read one shared fixture (`frontend/tests/fixtures/verdict_rule_cases.json`).

## Wording of the two "likely" cases (display only, since round A8)

The rule above is unchanged. A pair that passes with both floors but whose comparison star does not agree is shown as "▲ Likely changed". A pair that passes with the central floor (2.3%) but not the cautious one (10%) is shown as "≈ Not confirmed". The one-word verdict at the top of the result and the chip beside it always show the same words.
