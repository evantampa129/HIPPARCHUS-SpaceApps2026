# Blind test, the run-once version: pre-registration

**Status: reviewed (self-review of the owner's day run). NOT RUN: open points O1 to O3 below need the owner's decision first. [The list was drawn once on 23 December 2026](BLIND_TEST_STATUS.md). No measurement was made.** The rules below are fixed when this file is committed. A later commit may add the outcome and a Deviations entry; it may not change a rule.

## How this file relates to round 2

[`BLIND_TEST_ROUND2_PREREGISTRATION.md`](BLIND_TEST_ROUND2_PREREGISTRATION.md) (SHA-256 `c44c7888051156d02ca945cdc825ebdbd4210b16b74de241f46f614ac533b742` when this file was written) already fixes the catalogue, the sky cells, the variable and control candidate rules, the checks, the outcome per target, the success criteria S1 to S3, the limits and the private-holdout check. **This file adopts that text word for word and adds the run protocol below.** If the round-2 file changes after this one is committed, the change is a Deviation and is published as one; the version pinned by the hash above is the one that counts. Where the two disagree, this file wins, and each such point is listed under "What this file adds or tightens".

Round 1 stays as published and did not pass. This is not the protected held-out calibration set.

## Why the targets cannot be steered

- **No randomness and no choice.** Candidates are ordered by Gaia `source_id` ascending within each of the 12 fixed sky cells and taken round-robin, as in round 2. The same inputs give the same list. There is nothing to re-draw.
- **The draw script is committed first, and the list second.** The script `backend/scripts/run_blind_test_round2.py` is committed before the draw (the run records the SHA-256 of every file under `backend/hipparchus/` and refuses to run on a dirty tree, as round 2 requires). The list `submission/blind_test_round2/targets.json` and its `targets.sha256` are committed **before any cutout is downloaded**, and the run refuses an uncommitted or changed list.
- **The draw is run once.** If it fails (the archive is unreachable), nothing is drawn, nothing is kept, and the run starts again from the same rules. A partial list is never used. An attempt that returned a list is the draw, whether or not the owner likes the list.
- **No candidate is read before the draw.** Only counts have been read (see round 2, Amendment 1).
- **Exclusions are by rule only.** A target is dropped only by the checks of round 2 (coverage, isolation, never measured, the private holdout), each recorded with its reason. No target is dropped or added for any other reason, including its result.

## Exact verdict criteria

Per target, the **primary verdict** is the central-floor verdict of round 2: `detected` (at least one valid pair with |S_f| ≥ 5 using the 2.3% central floor), `quiet`, `refused` (no valid pair) or `blocked` (the archive could not deliver). The secondary verdicts (statistical |S| ≥ 5, conservative floor 10.0%, the frozen experimental v2.1, and the two Benjamini-Hochberg variants) are computed on the same targets and reported, and none of them judges the test.

## What counts as passing

Counts are over targets with at least one valid pair, per class, each with a Wilson 95% interval.

- **S1:** at least 70% of the variables with a valid pair are `detected`.
- **S2:** at most 25% of the controls with a valid pair are `detected`.
- **S3:** every target without a valid pair is listed as a refusal with its causes and counted in neither S1 nor S2.
- **Size:** a class with fewer than 5 valid targets is inconclusive.

The test **passes** only if S1 and S2 are both conclusive and both met. Every other outcome is published as it is: failed, partly met or inconclusive.

## What this file adds or tightens

1. **Run once, with no retry of the science.** The download stage runs once. A target the archive could not deliver is `blocked`; a blocked target is not replaced and not retried later. (Round 2 allows retries of the download itself; those stay, with their waits, but a target that is still blocked after them stays blocked.)
2. **Publish before reading.** The outcome file `submission/evidence/blind_test_round2.json` is written by the `report` command from the stored per-target results, and is committed **before** any sentence about the result is written in the README, Judge Mode or the app.
3. **No change after the result.** No threshold, floor, setting, quota or criterion changes after any result is seen. A bug found after the run is published as a Deviation with the result both ways; the test is not re-run to replace it.
4. **A pass changes nothing in the method.** A pass would be reported as consistency of the central-floor verdict with Gaia DR4 labels on this sample. It does not turn the verdict from EXPERIMENTAL into a calibrated result and does not change any frozen file.
5. **Budget** is the round-2 budget (at most 48 targets, 30 exposures each, 6 GB, 8 hours). It counts against the owner's overall cap for the night it is run.

6. **Labels do not enter a verdict, and the code is pinned.** The class (variable or control) is stored in the target list, but the verdict of a target is computed by code that does not read the class. The per-target verdicts are written and committed first; the comparison with the class (S1 to S3) is made only by the `report` command from the committed verdict file. The run log records the SHA-256 of `run_blind_test_round2.py`, of `run_blind_test.py`, of `run_benchmark.py`, of this file and of round 2 before the first measurement.

## Open points found in the self-review (not decided here)

- **O1, the download cap.** Round 2 allows 6 GB, and 48 targets × 30 exposures × about 4 MB is about 5.8 GB. The owner's overall cap leaves about 2.1 GB, enough for roughly 17 targets, which is about 8 per class and, at the round-1 valid-pair rate of 30%, about 2 or 3 valid targets per class: the test would be inconclusive by design. Either a larger cap or a smaller number of exposures per target is needed, and that is a scientific choice.
- **O2, the private holdout check** is run by the owner on the machine that holds the private list, before the run.
- **O3, the existing script** stores `class` beside each result while measuring; the text above requires the verdict to be independent of it (it is, by reading of the code), but the file layout does not yet keep the class out of the verdict file.

## Order of the owner's steps

1. Approve this file and round 2 in writing.
2. `selftest` (offline), then `select` once, then commit `targets.json` and `targets.sha256`.
3. `check-private` on the machine that holds the private list.
4. `run` once, then `report`, then commit the evidence file.
5. Only then write about the result.

## What this test cannot show

The same limits as round 2: DR4 labels predate SPHEREx; few targets and wide intervals; changes below about ×1.5 are not reliably detectable with 4 or 5 same-wavelength epochs; it is neither a calibration of the floor nor a detection of anything new.

## Disclosure

Round 2 and its Amendment 1, and the calibration and deep-field results they cite, were read before writing this file. No candidate list for this test has been read.

## Deviations

**1. The list was drawn once, and it does not follow the registered control rule. The download stage has not been run.** No rule above is changed by this entry. No cutout of any listed target has been downloaded and no target has been measured, so there is no result.

- *Transport.* The archive stops an anonymous query after 60 seconds, so the long catalogue query was asked in ascending `source_id` slices. The query, its order and its row limit are unchanged.
- *Interrupted attempt.* A first attempt ended before it wrote a list. Its printed rows are the same as the first rows of the attempt that did write one.
- *The defect.* The registered rule takes, for each variable, the stable candidate with the lowest `source_id` **in the same sky cell**. The draw script instead keeps only the first stable candidates in `source_id` order, about 3,000 of them, and matches inside that set. A Gaia `source_id` encodes the position on the sky, so all of them lie in one small patch (the controls found are near right ascension 45°, declination 0°). The list has 24 variables and only 3 controls, all in one cell.
- *What follows.* The design condition (controls in at least 5 cells) is not met, and with 3 controls S2 could only be inconclusive. Running the download once on this list would use up the single run on a test that cannot pass or fail its second criterion.
- *State.* **NOT RUN.** The list and its SHA-256 are committed as drawn (`submission/blind_test_round2/`). Whether to correct the script and draw the controls again (which would be a second draw, recorded as such), to run the list as it is, or to leave the test unrun is the owner's decision.

**2. Exclusion radius (23 December 2026).** Stored control 24434069751936 is 0.119° and 0.148° from previously measured controls 73392401372800 and 72915660589952, respectively, inside the 0.15° exclusion radius. The search missed the control-star list. This was discovered after the draw. The list and the registered rules remain unchanged. No measurement was made.
