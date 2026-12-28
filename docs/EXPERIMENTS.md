# Experiments

One short section per experiment, failures and unclear results included. Every original document is kept as it was on the branch
`archive/full-docs` (commit `e4c9089c`); each section links to it there and gives its SHA-256.

## Blind test, round 1: failed

- **Question:** Does the unchanged pipeline flag known variables and leave quiet stars alone, on stars never measured before?
- **Rule:** 20 Gaia DR3 stars (10 long-period variables, 10 unflagged), list hashed before download. Success needed both criteria conclusive and met; a class with fewer than 5 targets with a valid pair is inconclusive.
- **Numbers:** Only 1 of 10 variables had a valid pair (inconclusive; 9 of 10 were saturated red giants). 3 of 5 stable stars with a valid pair were flagged (at most 25% allowed). With the 2.3% central floor, 0 of 5 (secondary, no pass mark).
- **Decision:** **FAILED.** Published as it is.

Original: [`docs/BLIND_TEST_PREREGISTRATION.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/docs/BLIND_TEST_PREREGISTRATION.md) (SHA-256 `5f39dae7a676524782191812b268e296110e80bd245be16dfe2ba29b06ed6403`)

## Blind test, round 2: drawn once, never run

- **Question:** Does a second, pre-registered round with Gaia DR4 labels pass?
- **Rule:** Registered selection, control and run-once protocol.
- **Numbers:** The draw selected only three controls in one sky cell, one of them breaking the 0.15° separation rule. No cutout downloaded or measured.
- **Decision:** **NOT RUN. No result.** The original list is kept; a new selection would need a separate documented decision.

Original: [`docs/BLIND_TEST_ROUND2_PREREGISTRATION.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/docs/BLIND_TEST_ROUND2_PREREGISTRATION.md) (SHA-256 `c44c7888051156d02ca945cdc825ebdbd4210b16b74de241f46f614ac533b742`); [`docs/PREREGISTRATION_BLIND_TEST_FINAL.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/docs/PREREGISTRATION_BLIND_TEST_FINAL.md) (SHA-256 `b66fbc3cb675065d83c7aa727fd4feb8dfde51c8255c57dbb339e1dbcfacadc6`); [`docs/BLIND_TEST_STATUS.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/docs/BLIND_TEST_STATUS.md) (SHA-256 `3261c7aeed4ee48083da4f3879fc7a74c391af0801fe7d571acedf6b8d5b5b8d`); [`docs/ROUND2_PLAN_FOR_EXPERTS.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/docs/ROUND2_PLAN_FOR_EXPERTS.md) (SHA-256 `7db9c272116f7c78e72696d73ef5c14d882f660adcdce13b3fed1ca9e15ba35a`); [`docs/BLIND_TEST_ROUND2_DISPLAY_RULE_NOTE.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/docs/BLIND_TEST_ROUND2_DISPLAY_RULE_NOTE.md) (SHA-256 `89ec860a75bb69d8b56b493dbe8132bbcb66b523855ffb97e9eed2ee3ae32366`)

## Method v2 (ensemble-v2.1) calibration

- **Question:** Does a field-star ensemble verdict beat the fixed calibration floor?
- **Rule:** Frozen after development on 4 calibration fields (calibration data, not blind). Never the primary verdict.
- **Numbers:** 91 Gaia-stable stars. False changes: central floor 2 of 85, statistical 5 of 85, conservative 1 of 85, v2.1 2 of 43; v2.1 refused 48 of 91. SIMULATED ×2.0 step found: central 40 of 43, v2.1 16 of 43.
- **Decision:** **NOT BETTER** than the central floor. Stays EXPERIMENTAL. A shape defect in its SysRem branch is not fixed, because of the freeze.

Original: [`docs/METHOD_V2.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/docs/METHOD_V2.md) (SHA-256 `79d9838464c0fb9929d2d9759f99202ab747560777cb4536a9f777b7ee311640`)

## Method v2.2: a planned fix

- **Question:** Can the SysRem shape defect be fixed?
- **Rule:** Needs a new version name, a unit test, a new validation and the owner's decision.
- **Numbers:** None.
- **Decision:** **NOT IMPLEMENTED.**

Original: [`docs/METHOD_V2_2_PLAN.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/docs/METHOD_V2_2_PLAN.md) (SHA-256 `35e25a7023f58c4a2057693a995c516efe2ed2697e7afdbe111d10b26223a9a5`)

## Deep-field validation

- **Question:** Do positions with many visits give a better calibration and verdict?
- **Rule:** Go only if intervals do not overlap the all-sky baseline (Amendment 1 sets the coverage bands).
- **Numbers:** Same-wavelength epochs 12 against 5 (2.4×). Central-floor false changes 5 of 32 (15.6%, 6.9 to 31.8%) against 2 of 85 (2.4%). v2.1 refusals 14 of 34. 20 of 40 stars have a Gaia neighbour within 2 pixels.
- **Decision:** **NO DEMONSTRATED DIFFERENCE**; the 2.3% floor is not shown to hold for 12-epoch groups. Round-2 targets stay all-sky.

Original: [`docs/EXPERIMENTS_DATA.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/docs/EXPERIMENTS_DATA.md) (SHA-256 `a494ea2101c571fec87521254d4551f1ba664273dd47a92adb3265bb13ec1f2b`)

## Floor from 24 control stars

- **Question:** Is the published 2.3% floor right on more stars?
- **Rule:** Pre-registered, not blind; acceptance criteria fixed before any flux was read.
- **Numbers:** 247 pooled pairs: 3.1% (68% interval 3.0 to 3.3%). All 24 stars in one 1.1° patch; removing one precise ratio widens the interval to 0 to 10.3%.
- **Decision:** **The published floor is probably too low.** Recorded; the published number and verdicts are unchanged.

Original: [`docs/PREREGISTRATION_CONTROL_FLOOR.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/docs/PREREGISTRATION_CONTROL_FLOOR.md) (SHA-256 `094640dc4976d4d41a1eee9edc44084ac50485daccbb40001e84029158c66ed0`); [`docs/CONTROL_STARS_SELECTION_RULE.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/docs/CONTROL_STARS_SELECTION_RULE.md) (SHA-256 `88cc00d1089aab2b5e7da38cbb8ac48451d6e8bb4e01c145057eeac95a321ec4`)

## Photometric zero point (2MASS, Gaia XP, pre-registered run)

- **Question:** Can the flux scale be tied to a catalogue?
- **Rule:** Criteria A1 to A5 per detector, fixed before data; no second attempt with changed criteria.
- **Numbers:** Cached cutouts: no usable star in the 2MASS range, none for Gaia XP. Larger cutouts: Gaia band not tested (no region with 40 stars); 2MASS detector 2 scatter 3.7%, A3 failed; detector 3 scatter 3.9%, A3 and A5 failed.
- **Decision:** **NOT RELIABLE / NOT TESTED.** No zero point and no limiting magnitude.

Original: [`docs/PREREGISTRATION_ZERO_POINT.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/docs/PREREGISTRATION_ZERO_POINT.md) (SHA-256 `312760b8f3b04471fe6035206747cb88e8ecb3c1641b9c12468e951d6dee3d44`)

## Ensemble floor from field stars in each pair

- **Question:** Can each pair get its own floor from many stars?
- **Rule:** Useful only if at least 10 reference stars exist in half of the valid RW Aur pairs.
- **Numbers:** 0 of 8 pairs have 10; the most in any pair is 2.
- **Decision:** **NOT USEFUL at this cutout size.** Stopped after step 1.

Original: [`docs/ENSEMBLE_PHOTOMETRY_PLAN.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/docs/ENSEMBLE_PHOTOMETRY_PLAN.md) (SHA-256 `4ce835aeb9fcfe8381f8e3fdb16f77f442dad170b40a39c05d100985a3a326eb`)

## Dense cadence: why short-gap pairs are refused

- **Question:** Which rule refuses RW Aur pairs 10 days apart or less?
- **Rule:** Every one of the 66 pairs accounted for exactly once.
- **Numbers:** 66 of 66 refused, all by the wavelength rule alone (shift 1.8 to 40 times the allowed one).
- **Decision:** **Limiting result.** No rule changed; steps 2 and 3 stay a plan.

Original: [`docs/DENSE_CADENCE_PLAN.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/docs/DENSE_CADENCE_PLAN.md) (SHA-256 `b59fbebd72accc096a5f946e50947d6889e195e7e2ae60c1c71bed1fa1e75866`)

## Joint model of all epochs

- **Question:** Can a spectrum times brightness model use the refused epochs?
- **Rule:** Validation fixed in the plan.
- **Numbers:** None.
- **Decision:** **PLAN ONLY, not run.**

Original: [`docs/JOINT_MODEL_PLAN.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/docs/JOINT_MODEL_PLAN.md) (SHA-256 `70473645a3fdc28fb360c15e4c92fd0c064d1bf8d1aad9484a2fc92ff7afea17`)

## RW Aur check against ASAS-SN

- **Question:** Does an independent telescope see the brightening?
- **Rule:** Windows of ±10 days, same sign and at least 3σ; fixed before data.
- **Numbers:** g band −0.318 ± 0.042 mag (7.6σ) and −0.744 ± 0.036 mag (20.5σ).
- **Decision:** **CONSISTENT** in direction and order of magnitude only; not a test of the 5σ rule.

Original: [`docs/EXTERNAL_CHECK_PROPOSAL.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/docs/EXTERNAL_CHECK_PROPOSAL.md) (SHA-256 `f934bd141122514edb61759b04b533826112f47b963e7ede62fc2e085cf68b80`)

## RW Aur check against AAVSO

- **Question:** Does AAVSO photometry agree?
- **Rule:** The same rule, written before any data.
- **Numbers:** None: the public page answered with a bot challenge (HTTP 403).
- **Decision:** **NOT RUN (blocked).** The challenge was not bypassed.

Original: [`submission/experiments/aavso_check/protocol.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/submission/experiments/aavso_check/protocol.md) (SHA-256 `8a2c1ad6a56b24f25189ad1eddd0bf67a8293e9e0ee21bb392304f6135fcada0`); [`submission/experiments/aavso_check/outcome.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/submission/experiments/aavso_check/outcome.md) (SHA-256 `30c4d08be8dab726705973df618b06db23458964addb361efc74a89a764e6153`)

## Fainter gallery stars

- **Question:** Do fainter stars give valid pairs?
- **Rule:** First 5 candidates that pass an outcome-blind rule; every one reported.
- **Numbers:** RU Lup, SU Aur, T Tau: no valid pair. WASP-12: 64 pairs, none changed. WASP-18, a stable star: 21 of 92 pairs reach 5σ without a floor, 0 with it.
- **Decision:** **False alarm found** on WASP-18; the display rule was changed (a chip needs a pair that passes the central floor). No threshold changed.

Original: [`submission/experiments/fainter_stars/candidates_and_rule.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/submission/experiments/fainter_stars/candidates_and_rule.md) (SHA-256 `e64754fc1ff33705dcf5f22579ac63cf6b8b45c88c3a5b6bcb960e1d28d101d0`); [`submission/experiments/fainter_stars/results.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/submission/experiments/fainter_stars/results.md) (SHA-256 `5d80e94ae3d7c6600635573887b80d75234187291311507ec58f7d849db382e3`)

## Random star search

- **Question:** What happens on stars picked at random?
- **Rule:** Seeded sample; EXPERIMENTAL, not a blind test.
- **Numbers:** 17 of 30 planned stars drawn (catalogue failures); 16 analysed; 14 with no usable epoch; 1 with a valid pair; 0 called changed.
- **Decision:** **No evidence about sensitivity.** Nothing changed.

Original: [`submission/experiments/random_search/summary.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/submission/experiments/random_search/summary.md) (SHA-256 `5cc459ce228108eea2370279a27f5be09f6ad18827809198d52ef193f17e6b77`)

## Moving objects v1: synthetic injection

- **Question:** How complete is the shipped finder, and how often is a track false?
- **Rule:** Marks C1, C2, F1, F2, F3 fixed before the run.
- **Numbers:** C1 0.728 (mark 0.80): failed. C2 0.624, F1 0.005, F2 0.000, F3 0.005: passed. 40 to 120 arcsec/h untested. The Kleopatra field gives 0 tracks.
- **Decision:** **FAILED (C1).**

Original: [`submission/experiments/mover_injection/PLAN.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/submission/experiments/mover_injection/PLAN.md) (SHA-256 `929b8be8f3bb2bb3f86ab820f71aeca56f7fac33269cadcb6383ac3a7d8c5866`); [`submission/experiments/mover_injection/AMENDMENT.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/submission/experiments/mover_injection/AMENDMENT.md) (SHA-256 `7e6956114956d52ebc0bc45ee8bdada67332ee8855174b01d294b83e1b673e7f`); [`submission/experiments/mover_injection/RESULT.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/submission/experiments/mover_injection/RESULT.md) (SHA-256 `7757ee99d645d71fc88df8b5ff8731707b4ac9a99b9e76aaf0cb923ab4054e18`)

## Moving objects v2: synthetic validation

- **Question:** Does a track-before-detect finder meet the same marks on new positions?
- **Rule:** The five original marks under both definitions of a usable frame; one run.
- **Numbers:** 22 sequences, 398 cutouts, SYNTHETIC movers: all five marks passed; v1 failed C1 and C2.
- **Decision:** **PASSED on synthetic sources, then FAILED on real asteroids (next section).** Read both together.

Original: [`submission/experiments/mover_v2/PREREGISTRATION.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/submission/experiments/mover_v2/PREREGISTRATION.md) (SHA-256 `a04d543b96bd61635e95a6ce451e879e9f502eaf8d026e0f4b93209ba897ccdf`); [`submission/experiments/mover_v2/SAMPLE_RULE.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/submission/experiments/mover_v2/SAMPLE_RULE.md) (SHA-256 `a7ae33b0367e0dc020f383449734b5074bc932a3197d5d50443db94b07867534`); [`submission/experiments/mover_v2/RESULT.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/submission/experiments/mover_v2/RESULT.md) (SHA-256 `817518aeb57d4d7171ec3e2bd8687f054cf04e29935bbe9ebaa3f06f2f20dbb7`); [`submission/experiments/mover_v2/CRITERIA.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/submission/experiments/mover_v2/CRITERIA.md) (SHA-256 `0cfaab6a2c5b534d7125c2cc9b6eb90af765aa7a25df78f86453c2ebbfe7f14b`); [`submission/experiments/mover_v2/FAILURE_CAUSES.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/submission/experiments/mover_v2/FAILURE_CAUSES.md) (SHA-256 `4f13384aa571b1aaba25c599c9a06fbfe8a3d6c244ea613f349ad89ec5c84546`) The note that v2 failed on real asteroids was added to the result after the archived commit; it is in the next section.

## Moving objects v2: known asteroids (failed)

- **Question:** How often does v2 recover real asteroids, and how often does it report something else?
- **Rule:** Plan and addendum locked before any request; one run, 2026-12-28.
- **Numbers:** R1 1 of 1 and R2 4 of 4: not measurable. F1 188 of 1650 (0.114, limit 0.05): **not met**. F3 6 of 33 (0.182, limit 0.10): **not met**. E1 0 of 15: met. Recovered: v2 12 of 33, v1 0.
- **Decision:** **FAILED.** Not wired into the app, not tuned on this data.

Original: [`submission/experiments/mover_v2/KNOWN_ASTEROID_TEST_PLAN.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/submission/experiments/mover_v2/KNOWN_ASTEROID_TEST_PLAN.md) (SHA-256 `b0d2249d876233ff4c92ccbb71e70c8afbe98987f7fdec58ffe1126ee522b15f`); [`submission/experiments/mover_v2/known_asteroids/ADDENDUM.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/submission/experiments/mover_v2/known_asteroids/ADDENDUM.md) (SHA-256 `f5be9316b99811fdeff838de0847a94eed9e8d37ce7ba14ad0dde386ec0c6a1f`); [`submission/experiments/mover_v2/known_asteroids/RESULT.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/submission/experiments/mover_v2/known_asteroids/RESULT.md) (SHA-256 `c8478cb14aa3f352e1fefc3cc28a38bb1ad46376852f9b4862245a3e1ec47ca9`)

## Slow-mover finder for the sky film (v0.1, v0.2)

- **Question:** Can movers be found between visits without being told where?
- **Rule:** E1 real movers, E2 at least 80% of injections with S/N 10, E3 false tracks below 0.5 per field.
- **Numbers:** v0.1: E2 39 of 145 (27%), E3 0.36. v0.2: E1 none of three, E2 7 of 169, E3 2.2.
- **Decision:** **FAILED.** No automatic finder in the app.

Original: [`submission/experiments/skymovers/PLAN.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/submission/experiments/skymovers/PLAN.md) (SHA-256 `cad819dc3325b527cff5f33bc891eeafa5a1e954b31f51fe4fc1341e432b44bc`)

## WISE 0855 without its known track

- **Question:** Does its motion come out if no predicted position is used?
- **Rule:** Exactly one moving source within 10 arcsec of the centre, rate within 2σ of the published one; run once.
- **Numbers:** 45 epochs split 3 and 42; nothing matched.
- **Decision:** **NOT RECOVERED.**

Original: [`submission/experiments/wise_blind/RULE.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/submission/experiments/wise_blind/RULE.md) (SHA-256 `06b96e039e339ab5f8ad94163172437e75d558dc7279078ecba729f04e7882e9`); [`submission/experiments/wise_blind/RESULT.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/submission/experiments/wise_blind/RESULT.md) (SHA-256 `063ad2169b57d1da41fe2b7ae886d1d5a97627584afe988736461911e9551af9`)

## WISE 0855 in AllWISE / NEOWISE positions

- **Question:** Are the archive positions consistent with the published motion?
- **Rule:** At least 8 visits, both components within 3σ, chance matches below 10%.
- **Numbers:** 252 detections in 21 visits; differences 0.4σ and 1.1σ; shifted tracks 2 to 7 detections.
- **Decision:** **MET, but partly circular.** A consistency check, not a confirmation, and not a SPHEREx result.

Original: [`submission/experiments/neowise_positions/PREREGISTRATION.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/submission/experiments/neowise_positions/PREREGISTRATION.md) (SHA-256 `be6bf143c367a5cbc38235be3c3334aa890fa68eda0a5e2a87f2ba28c33cb312`); [`submission/experiments/neowise_positions/RESULT.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/submission/experiments/neowise_positions/RESULT.md) (SHA-256 `87b453b786212e81f5eeac0d8287b7466cc717904165d530d9df9e0258684ca2`)

## One symmetric test per star

- **Question:** Would one order-independent test lower false changes?
- **Rule:** Better only if recovery intervals do not overlap and false changes are not higher.
- **Numbers:** Deep fields, central floor: false changes 4 against 5 of 32; ×1.5 step 16 against 14 of 20. All intervals overlap.
- **Decision:** **NOT SHOWN TO BE BETTER.** The app is unchanged; the planned blind test is not run.

Original: [`submission/experiments/symmetric_score/RULE.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/submission/experiments/symmetric_score/RULE.md) (SHA-256 `58d90a7cc952572f4377dd183ab4b0c4e28c24f9595a27917f33a52372f5f50f`); [`submission/experiments/symmetric_score/RESULT.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/submission/experiments/symmetric_score/RESULT.md) (SHA-256 `9573cc2cb800db02071bfcf210ed0cf236e972b3c102016d7fd32fd0728fce24`)

## Distant bodies in single exposures

- **Question:** Could SPHEREx see known distant bodies?
- **Rule:** Listings and ephemerides only; no cutout.
- **Numbers:** Makemake and Haumea plausible, Eris marginal, Sedna no (pre-launch depth).
- **Decision:** **Not downloaded or measured.** The motion pipeline does not work for such slow rates.

Original: [`docs/DISTANT_BODIES_FEASIBILITY.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/docs/DISTANT_BODIES_FEASIBILITY.md) (SHA-256 `a3e4e9bc7cadced734ed822ed991197cfc2d9b647addce622aac74d3e8f86569`)

## 32-object benchmark and follow-ups

- **Question:** How does the pipeline behave on a held-out set, and do proposed improvements hold?
- **Rule:** Held-out objects and follow-up rules fixed before reading results.
- **Numbers:** 15 held out: 3 of 3 variables, 2 of 2 asteroids, 0 of 3 Y dwarfs; 2 of 4 stable stars flagged. Calibration-aware uncertainty v2: not validated. Native-grid photometry v2: failed. Field stars with re-centred apertures: not answerable. Pixel-area correction: failed its test.
- **Decision:** **Mixed, with negative follow-ups.** None adopted.

Original: [`submission/benchmark/README.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/submission/benchmark/README.md) (SHA-256 `d3b57c5eadbf2994ce9bc36cb450717c3d163a94db7923be308da8ebff410762`)

## Other methods that failed, were inconclusive or were not adopted

- **Question:** Do further methods improve the measurement?
- **Rule:** Each had its own check; the full table is in [Known limits](DETAILS.md#known-limits).
- **Numbers:** Joint PSF fit does not separate RW Aur A and B (not adopted). PSF-matched and ZOGY subtraction failed the pre-set rule (not adopted). ePSF agrees within 2% but is not used. Candidate extraction missed its false-positive target (0.338 and 1.00 per image against 0.25). Radon streak flag: flag rate 22 to 72%, recall 19 to 62% (negative). Set packing kept 5 of 38 against 31 of 50 (negative). Registration on 29 px cutouts: inconclusive. Field-star adequacy: insufficient sample. Retired 12.5% floor: blocked, not identifiable. Edge-pixel change: not promoted.
- **Decision:** **None adopted.**

Original: [`docs/LIMITATIONS.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/docs/LIMITATIONS.md) (SHA-256 `dc00f4f601f7464bd4d919e4ebd6827b0d2ced01911e8205f03accdaaaf0918a`)

## Shift-and-stack, graph association and epsilon Indi B motion

- **Question:** Smaller checks whose results are negative or unclear.
- **Rule:** Each had its own stored evidence.
- **Numbers:** Shift-and-stack on RW Aur (SIMULATED movers): half recovered at 3.0 to 4.6 single-frame flux errors, but time-shuffled real frames give detections 100 of 100, and no accepted pair can test Planet-X-like rates. Graph association (SIMULATED): graph-pruned 43 of 45, no better than default linking; chains-only 0 of 45. Epsilon Indi B: about 3σ from Gaia DR3 without parallax, 0.5σ and 0.7σ with it, on two epoch groups.
- **Decision:** **Shift-and-stack is not a search; graph association not adopted; epsilon Indi B stays EXPERIMENTAL.**

Original: [`REPRODUCE.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/REPRODUCE.md) (SHA-256 `b7eb4751487e1af1642f1726b035e8d848896a3d2f520143d6b418d775479666`); [`docs/LIMITATIONS.md`](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/e4c9089c51f192d98b9a628144b3a8affa0c17ad/docs/LIMITATIONS.md) (SHA-256 `dc00f4f601f7464bd4d919e4ebd6827b0d2ced01911e8205f03accdaaaf0918a`)

## Where documents moved

Frozen files (pre-registrations, hashed scripts such as `known_asteroids/run.py`, target lists and evidence JSON) were not edited, so
some of them still name the old path. Read the old name through this table. A document that is not listed here is only on `archive/full-docs`.
The nine pre-registrations in `submission/preregistrations/` are byte-for-byte the originals.

| Old path | Now |
|---|---|
| `CHANGELOG.md` | `CHANGELOG.txt` |
| `docs/BLIND_TEST_ROUND2_DISPLAY_RULE_NOTE.md` | `docs/BLIND_TEST_ROUND2_DISPLAY_RULE_NOTE.txt` |
| `docs/BLIND_TEST_STATUS.md` | `docs/BLIND_TEST_STATUS.txt` |
| `docs/CLASSROOM_WORKSHEET.md` | `docs/CLASSROOM_WORKSHEET.txt` |
| `docs/CONTROL_STARS_SELECTION_RULE.md` | `docs/CONTROL_STARS_SELECTION_RULE.txt` |
| `docs/DENSE_CADENCE_PLAN.md` | `docs/DENSE_CADENCE_PLAN.txt` |
| `docs/ENSEMBLE_PHOTOMETRY_PLAN.md` | `docs/ENSEMBLE_PHOTOMETRY_PLAN.txt` |
| `docs/EXPERIMENTS_DATA.md` | `docs/EXPERIMENTS_DATA.txt` |
| `docs/EXPERT_PACK.md` | `docs/EXPERT_PACK.txt` |
| `docs/EXTERNAL_CHECK_PROPOSAL.md` | `docs/EXTERNAL_CHECK_PROPOSAL.txt` |
| `docs/JOINT_MODEL_PLAN.md` | `docs/JOINT_MODEL_PLAN.txt` |
| `docs/METHOD_V2.md` | `docs/METHOD_V2.txt` |
| `docs/NUMBERS.md` | `docs/NUMBERS.txt` |
| `docs/ROUND2_PLAN_FOR_EXPERTS.md` | `docs/ROUND2_PLAN_FOR_EXPERTS.txt` |
| `docs/TESTER_KIT.md` | `docs/TESTER_KIT.txt` |
| `docs/UI_CHECKS.md` | `docs/UI_CHECKS.txt` |
| `docs/VALIDATION.md` | `docs/VALIDATION.txt` |
| `docs/WORKSHEET_BARNARD_MOTION.md` | `docs/WORKSHEET_BARNARD_MOTION.txt` |
| `docs/WORKSHEET_FIND_THE_ASTEROID.md` | `docs/WORKSHEET_FIND_THE_ASTEROID.txt` |
| `docs/WORKSHEET_WHY_NOT_COMPARE.md` | `docs/WORKSHEET_WHY_NOT_COMPARE.txt` |
| `docs/design/BRAND.md` | `docs/design/BRAND.txt` |
| `docs/design/CARD_SOURCES.md` | `docs/design/CARD_SOURCES.txt` |
| `docs/design/HIPPARCHUS_logos_cutout/LOGOS.md` | `docs/design/HIPPARCHUS_logos_cutout/LOGOS.txt` |
| `submission/benchmark/README.md` | `submission/benchmark/README.txt` |
| `submission/experiments/fainter_stars/candidates_and_rule.md` | `submission/experiments/fainter_stars/candidates_and_rule.txt` |
| `submission/experiments/neowise_positions/PREREGISTRATION.md` | `submission/experiments/neowise_positions/PREREGISTRATION.txt` |
| `submission/portal_texts.md` | `submission/portal_texts.txt` |
| `docs/BLIND_TEST_PREREGISTRATION.md` | `submission/preregistrations/BLIND_TEST_PREREGISTRATION.txt` |
| `docs/BLIND_TEST_ROUND2_PREREGISTRATION.md` | `submission/preregistrations/BLIND_TEST_ROUND2_PREREGISTRATION.txt` |
| `docs/PREREGISTRATION_BLIND_TEST_FINAL.md` | `submission/preregistrations/PREREGISTRATION_BLIND_TEST_FINAL.txt` |
| `docs/PREREGISTRATION_CONTROL_FLOOR.md` | `submission/preregistrations/PREREGISTRATION_CONTROL_FLOOR.txt` |
| `docs/PREREGISTRATION_ZERO_POINT.md` | `submission/preregistrations/PREREGISTRATION_ZERO_POINT.txt` |
| `submission/experiments/aavso_check/protocol.md` | `submission/preregistrations/aavso_check_protocol.txt` |
| `submission/experiments/mover_v2/KNOWN_ASTEROID_TEST_PLAN.sha256` | `submission/preregistrations/mover_v2_KNOWN_ASTEROID_TEST_PLAN.sha256` |
| `submission/experiments/mover_v2/KNOWN_ASTEROID_TEST_PLAN.md` | `submission/preregistrations/mover_v2_KNOWN_ASTEROID_TEST_PLAN.txt` |
| `submission/experiments/mover_v2/PREREGISTRATION.sha256` | `submission/preregistrations/mover_v2_PREREGISTRATION.sha256` |
| `submission/experiments/mover_v2/PREREGISTRATION.md` | `submission/preregistrations/mover_v2_PREREGISTRATION.txt` |
| `submission/experiments/mover_v2/known_asteroids/ADDENDUM.sha256` | `submission/preregistrations/mover_v2_known_asteroids_ADDENDUM.sha256` |
| `submission/experiments/mover_v2/known_asteroids/ADDENDUM.md` | `submission/preregistrations/mover_v2_known_asteroids_ADDENDUM.txt` |
| `REPRODUCE.md` | docs/DETAILS.md, Reproduce the results |
| `docs/API.md` | docs/DETAILS.md, API |
| `docs/LIMITATIONS.md` | docs/DETAILS.md, Known limits |
| `docs/LICENCES.md` | NOTICE |
| `docs/RESOURCES_AND_ATTRIBUTIONS.md` | NOTICE |
