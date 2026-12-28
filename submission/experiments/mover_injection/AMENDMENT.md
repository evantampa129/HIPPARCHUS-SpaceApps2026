# Amendment 1 (2026-12-27), written before any completeness or null-test number existed

This replaces an earlier draft of this file (written by the coordinating agent), which said the script was unchanged and set a 3-hour limit.

## What happened
- Run 1 hit its 30-minute limit (exit 124) and counts as stopped, as the plan's rule requires. It printed only the sequence table
  (6 sequences used, 18 dropped, 0 baseline tracks on each) and "Kleopatra (shipped search): []". No injection or null-test result was produced.
  Kept: run1_timedout.log, run_injection_run1_timedout.py. No results.json.
- At 12:52 the coordinating agent started a duplicate run and stopped it. It is not used. Its redirect truncated run.log.
  No results.json or checkpoint from it existed.

## Run 2: a rerun beyond the plan's 30-minute total
Unchanged: finder code, sample rule, seeds, grid, trials, pass marks. The limit stays 30 minutes for the run. Total computing across runs exceeds 30 minutes.

Changes to the evaluator (evaluator_fix.diff):
1. Speed: draw() now rejects a geometrically impossible mover before the WCS inversions (each such trial cost 3 to 5 s).
   Equivalence: 84 seeded draws over all 6 sequences and 4 speed bins give identical positions, speed and attempt count, 0 mismatches (equivalence.log).
2. Bug: the secondary Kleopatra check looked only inside sequences that passed the inclusion rule, so it never ran (the empty list in run 1 means "not run",
   not "no track"). It now loads all seven frames of the example and calls search() on them. The inclusion rule of the main experiment is unchanged.
3. Each finished job is appended to checkpoint.jsonl.

SHA-256:
91f8ceb218c57ffe0ae855145374260fade8e92d0e9c894de477a39fd0a092f7  run_injection.py
929b8be8f3bb2bb3f86ab820f71aeca56f7fac33269cadcb6383ac3a7d8c5866  PLAN.md
