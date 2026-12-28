# Random star search, 2026-12-15 (EXPERIMENTAL; a random sample, not a blind test)

Seed 20261215, recorded in `protocol.json` before any catalogue query or download. The plan was 30 stars: 10 bright named stars, 10 stars at Gaia G 8 to 12 and 10 at G 12 to 16, spread over the sky. Protected holdout stars, the round-1 list and the round-2 pool were excluded; the exclusion check is in `protocol.json`.

**What happened.** The Gaia catalogue service failed on most sky-cell queries during sampling, so only 17 stars could be drawn: 10 bright, 5 at G 8 to 12 and 2 at G 12 to 16. No star was added by hand, so this is 17 of 30, not 30.

Each star was searched through the app's real path (resolve the name, then analyse) with the unchanged pipeline. The live mode analyses at most 8 epochs of a star it does not store, on detector D1. About 508 MB of cutouts were downloaded (cap 2 GB); they stay local and are not committed.

| Result | Stars |
|---|---|
| Resolved | 17 of 17 |
| Analysed | 16 of 17 (Achernar ended in an "archive could not be reached" error after 397 s) |
| With at least one usable epoch | 2 |
| No usable epoch, so "We can't tell" | 14 (all 9 analysed bright stars and all 5 stars at G 8 to 12) |
| With a valid pair | 1 (no clear change) |
| Called Changed | 0 |

**Reading it.** Bright and moderately bright stars give saturated or flagged pixels, so the method refuses them; that is the refusal rule working, not a measurement. Only the two faint stars had usable epochs. Nothing here tests whether a real change would be found, and no threshold or setting was changed.

**Dead ends seen (not fixed, no tuning):**
- The name search never checks coverage first and always tries detector D1.
- HIP and Gaia names resolve without proper motion (epoch 2000 positions).
- One archive-unreachable error (Achernar), and several first attempts failed with a 503 before a retry worked.

Per-star details: `summary.json` and `results.jsonl`.
