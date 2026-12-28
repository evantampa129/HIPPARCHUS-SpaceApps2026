# Reproducing the numbers in the README

Someone outside the project who only wants to check the headline numbers: [docs/REPLICATE.md](docs/REPLICATE.md) (one command, Docker).

From the repository root, install the backend and fetch 166 verified files (659 MB) once before the offline run.

```bash
python -m pip install -e "backend[dev]"
python backend/scripts/fetch_cutouts.py deploy/cutouts_manifest.json data/cache
./reproduce.sh
```

> **Offline run.** `./reproduce.sh` (from the repository root, after `pip install -e "backend[dev]"`) re-runs the real pipeline on the three preset stars from the stored cutouts in `data/cache/` with the archive switched off, recomputes the headline numbers (RW Aur ×2.56, 175σ, 8 of 1540 pairs, 1,532 refused; Barnard's Star 58 epochs, 0 usable; WISE 0855 27 pairs, 1.9σ; the floors 2.3% and 10.0%, with 25.7σ and 6.1σ; 24 numbers) and compares each with `docs/NUMBERS.md`. It prints PASS or FAIL per number and the run time (about 20 s) and exits with 1 if any differs. In Docker, with no network: `docker build -f deploy/Dockerfile.reproduce -t hipparchus-reproduce . && docker run --rm --network none -v "$PWD/data/cache:/app/data/cache:ro" hipparchus-reproduce`. The manifest contains the 159 preset cutouts plus 7 for Kleopatra. The command lists the other numbers (validation, injection tests, Kleopatra, ASAS-SN, follow-up) as NOT RECOMPUTED with their own scripts below; it never counts them as passes. A pass is engineering verification of the stored pipeline, not independent scientific acceptance.

Every number in the README comes from a file in this repository. This page lists, for each group of numbers, the
file that holds it and the command that writes that file again. Run the commands from `backend/` after
`pip install -e ".[dev]"`. Passing a command is engineering verification, not independent scientific acceptance.

**What each command needs.** *Offline*: only files in this repository. *Cache*: the SPHEREx cutouts in `data/cache/`
(local cache, not in the repository); a missing cutout is downloaded again from IRSA (about 7 minutes for RW Aur), and with
`HIPPARCHUS_OFFLINE=1` nothing is downloaded and a missing cutout is an error. *Network*: a live query of IRSA, SIMBAD,
Gaia or JPL. Times are the ones the scripts or the README state on the machine that built them.

## Results of the three target stars

| README numbers | File | Command | Needs |
|---|---|---|---|
| RW Aur ×2.56, 175σ, 8 of 1540 pairs; WISE 0855 27 pairs, largest 1.9σ; Barnard's Star: flagged pixels on the star in all 58 epochs (saturation and related flags) | `submission/evidence/rw_aur_spherex-d1.json`, `wise0855_spherex-d6.json`, `barnard_spherex-d6.json`, `evidence_manifest.json` | `python scripts/reproduce_evidence.py` | Cache or network |
| Null spread 0.91 (n = 93); SIMULATED recovery 44% at S/N 5 and 99% at S/N 7 on one pair; evidence graphs | `submission/evidence/validation.json`, `graph_*.json` | `python scripts/reproduce_validation.py` | Cache |
| 12.4σ with the retired 12.5% field-star floor stored in this frozen file (the current floors, 2.3% central and 10.0% conservative, are in `calibration_floor.json`); 24/24, 18/24 and 34/34 stability settings; control stars ×0.86–1.07 | `submission/evidence/robustness.json` | `python scripts/reproduce_robustness.py` (about 30 s) | Cache |
| NF-01: the same stability checks with the CURRENT floors (2.3% central, 10.0% conservative): RW Aur 25/25 and 19/25, WISE 0855 36/36, same labels as the frozen run; this is what the app panel and Judge Mode show | `submission/evidence/robustness_current_floor.json` | `python scripts/reproduce_robustness.py --current-floor` (about 30 s; never writes `robustness.json`) | Cache |
| Pair rule equals top-hat overlap ≥ 0.5; no refused usable pair reaches 70% overlap; 1,532 of 1,540 refused, 1,480 for wavelength | `submission/evidence/compat_check.json` | `python scripts/reproduce_compat.py` (about 5 s) | Offline |
| SIMBAD and Gaia DR3 match of the three targets | `submission/evidence/catalog_match.json` | `python scripts/reproduce_catalogs.py` | Network |
| Same answer as IRSA's Source Discovery Tool (0.02%, 0.4%) and the 36 Kleopatra images of the Moving Object Search Tool | `submission/evidence/irsa_tools_check.json` | `python scripts/compare_irsa_tools.py` | Network, own virtualenv |
| Wavelength audit against CWAVE and CBAND | `submission/evidence/wavecal_check.json`, `wavecal_robustness_*.json` | `python scripts/reproduce_wavecal.py` (about 70 s) | Cache |
| ePSF reproduces all 8 RW Aur ratios within 2% (EXPERIMENTAL) | `submission/evidence/epsf_check.json` | `python scripts/reproduce_epsf.py` (about 12 s) | Cache |
| PSF-matched and ZOGY subtraction failed the pre-set rule (NOT ADOPTED) | `submission/evidence/psfsub_check.json` | `python scripts/reproduce_psfsub.py` | Cache |
| Joint fit cannot separate RW Aur A and B (NOT ADOPTED) | `submission/evidence/jointpsf_check.json` | `python scripts/reproduce_jointpsf.py` | Cache |

## Moving objects

| README numbers | File | Command | Needs |
|---|---|---|---|
| Kleopatra across 7 visits, 0.15″ and 0.18″ rms against JPL Horizons, rates within 0.8σ; SIMULATED movers recovered in 75–100% | `submission/evidence/motion_check.json` | `python scripts/reproduce_motion.py` (about 16 min) | Cache and network (Horizons) |
| Tamriko (0.54″/0.56″), Eros (≈72″/h, 0.15″/0.20″) and the second-track vetting | `submission/evidence/motion_followup.json` | `python scripts/reproduce_motion_followup.py` (about 1 h) | Cache and network |

## The held-out benchmark and the follow-up experiments

| README numbers | File | Command | Needs |
|---|---|---|---|
| 32 objects, 15 held-out: 3/3 variables, 2/2 asteroids, 0/3 Y dwarfs; 2 of 4 stable stars flagged; 5 of 248 pairs (2.0%) | `submission/benchmark/results.json`, `stats.json`, `pairs.json` | `python scripts/benchmark_stats.py` rebuilds the statistics; `python scripts/run_benchmark.py --online` reruns the survey | Offline for the statistics; network for the survey |
| 38% at S/N 5, 94% at S/N 6, 99.5% at S/N 7 over 100 real pairs (SIMULATED) | `submission/benchmark/injection_completeness.json` | `python scripts/run_injection_completeness.py` | Cache |
| Blank-sky robust spread 1.12 | `submission/benchmark/aperture_error_blank_sky.json` | `python scripts/diagnose_aperture_errors.py` | Cache |
| Field stars reaching \|z\| ≥ 5 in 22 of 62 cases; p = 0.49 and p = 0.08 | `submission/benchmark/field_source_diagnosis.json` | `python scripts/diagnose_field_sources.py` | Cache |
| Pixel-area correction failed its test | `submission/benchmark/pixel_area_native.json` | `python scripts/diagnose_pixel_area.py` | Cache |
| Cross-release pairs, p = 0.10 and p = 0.22 | `submission/benchmark/release_mixing.json` | `python scripts/audit_release_mixing.py` | Cache |

The other benchmark files and their commands are listed in [`submission/benchmark/README.md`](submission/benchmark/README.md).

## Added after the submission

| README numbers | File | Command | Needs |
|---|---|---|---|
| Plain differencing calls 143 of 153 clean RW Aur pairs a change at 5σ, 13 of 14 within one visit (up to 52σ); the rule keeps 8; 4,183 pairs, 35 admitted, 4,148 refused | `submission/evidence/naive_baseline.json` | `python scripts/reproduce_pair_check.py` (about 5 s) | Offline |
| 4,148 refused pairs in the CSV and VOTable downloads | `submission/evidence/refused_pairs.csv`, `submission/evidence/refused_pairs.vot` | `python scripts/reproduce_pair_check.py` | Offline |
| Plain differencing on the cutout pixels: 3,062 detections at 5σ in 4,183 pairs, 3,054 of them on refused pairs (called unreliable, not false) | `submission/evidence/naive_baseline_pixels.json` | `python scripts/naive_baseline_pixels.py --cache ../data/cache --cache DIR` (about 1 min; stops if the pair counts differ from the published ones) | Cache (RW Aur from the repository's own cache, the rest from the larger one) |
| EXPERIMENTAL graph association on SIMULATED fields (15 fields, 45 movers): default linking completes 43/45, graph-pruned 43/45, chains-only 0/45, no false tracklets in any; real-field comparison not made | `submission/evidence/assoc_graph_comparison.json` | `python scripts/compare_graph_association.py` (about 15 s, offline) | None |
| No zero point could be derived: of 3,612 2MASS sources in the 71 cached cutouts, 18 are usable and isolated with clean photometry, all at 0.74 to 1.09 µm, outside the 1.15 to 2.30 µm 2MASS range | `submission/evidence/zero_point.json`, `submission/evidence/zero_point_2mass_stars.json` | `python scripts/zero_point_2mass.py` (about 1 min, offline from the stored star list; `--fetch` re-reads 2MASS from IRSA, about 8 min) | The repository's cache (71 cutouts) |
| No zero point from Gaia DR3 XP either (EXPERIMENTAL): of 1,832 Gaia sources in the cached cutouts, 13 distinct stars (70 star–cutout pairs) have G ≤ 17, an XP spectrum and no VARIABLE flag; 1 star is isolated under the 20 arcsec rule fixed in advance and 7 under an exploratory contrast rule; the 14 usable star–cutout pairs were observed at 4.4 to 5.0 µm, none at 0.75 to 0.90 µm, so nothing was measured | `submission/evidence/zero_point_gaia_xp.json`, `submission/evidence/zero_point_gaia_xp_stars.json` | `python scripts/zero_point_gaia_xp.py` (about 1 min, offline from the stored Gaia list; `--fetch` re-reads Gaia DR3 with read-only catalogue queries, no image data) | The repository's cache |
| Shift-and-stack on the stored RW Aur cutouts (EXPERIMENTAL, SIMULATED movers, ADV-17): the 8 pair-check-accepted pairs are 182 to 371 days apart, while a body at 400 to 1000 AU, moving at most 0.6 to 1.5 px/day, has moved a whole 29 px cutout width after 19 to 50 days at the earliest, so no accepted pair can test those rates; on two ungated visit windows (11 frames over 2.6 days, 5 frames over 6.1 days) half of the SIMULATED movers are recovered at 3.0 to 4.6 single-frame flux errors; noise-only searches give 0 false positives at S/N 6 in 304, time-shuffled real frames 100 of 100 (the static residual of RW Aur) | `submission/evidence/shift_stack_real.json`, `report/figures/shift_stack_recovery.png` | `python scripts/shift_stack_real.py --cache ../data/cache --write` (about 15 min on 4 cores, offline; `--quick` is a quarter-size check) | The repository's cache |
| Per-channel counts: Barnard 0 of 58, WISE 0855 37 of 45, RW Aur 18 of 56 usable | `submission/evidence/channel_reliability.json`, `report/figures/channel_reliability.png` | `python scripts/make_channel_reliability.py` | Offline |
| One verdict per target (changed, no significant change, refused, not measurable) | `submission/evidence/target_verdicts.json` | `python scripts/make_target_verdicts.py` | Offline |
| Proper motion from centroids (EXPERIMENTAL): Barnard 46 of 58 epochs, WISE 0855 21 of 45, Epsilon Indi B 10 of 12; injection test; comparison with Gaia DR3 and Luhman 2014 | `submission/evidence/proper_motion.json`, `report/figures/proper_motion.png` | `python scripts/proper_motion.py --cache DIR --eps-cutouts DIR` | Cache (the larger cache; the repository's own `data/cache` (local cache, not in the repository) holds only RW Aur and part of Barnard) |
| False-colour image of RW Aur (display only; three stated wavelength ranges) | `submission/evidence/false_colour.json`, `report/figures/false_colour_rw_aur.png` | `python scripts/make_false_colour.py --cache DIR` | Cache |
| `check_pair` example: wavelength mismatch, 0.91 of a channel | none (computed from `rw_aur_spherex-d1.json`) | `pytest tests/test_pair_check.py` | Offline |
| Every public number with its source file and where it is quoted | `docs/NUMBERS.md` | `python scripts/make_numbers_md.py` (`--check` exits 1 when the file is stale) | Offline |
| Every evidence file and its SHA-256 | `submission/evidence/evidence_manifest.json` (key `files`) | `python scripts/index_evidence.py` | Offline |

## The v1.0 measurements on ε Indi B and R Draconis

These four scripts read 51 cutouts and two retrieval ledgers that are not in the repository (about 90 MB). Give the folder
that holds `targets/` and `targets_d31/` with `--data DIR` or `HIPPARCHUS_V1_DATA=DIR`. Each script first checks the
SHA-256 of every cutout against the one its evidence file recorded, writes its log to `--out` (default
`data/cache/v1_rerun`, a local cache, not in the repository, never into `submission/evidence/`) and, with `--check`, compares the log with the stored file.
We reran all four on the author's machine: each log has exactly the SHA-256 recorded in its evidence file.

| README numbers | File | Command | Needs |
|---|---|---|---|
| ε Indi B: ln B ≈ +57 for the SIMBAD motion against independent sources (1″ systematic, 180″ window) and the free-motion fit | `submission/evidence/eps_ind_b_bayes_factor.json` (part `eps_ind_bayes`) | `python scripts/eps_ind_bayes.py --data DIR --check` (about 3 s) | The v1.0 cutouts |
| Forced photometry at Gaia DR3 positions, rank correlation of −G with flux | `submission/evidence/forced_photometry_gaia.json` | `python scripts/forced_phot_gaia.py --data DIR --check` (about 5 s) | The v1.0 cutouts |
| SIMULATED injection-recovery on the real wide cutouts | `submission/evidence/injection_recovery_real_cutouts.json` | `python scripts/injection_real.py --data DIR --check` (about 4 s) | The v1.0 cutouts |
| Registration offsets beyond the WCS, 0.07–0.22 px | `submission/evidence/registration_diagnostic_wide.json` | `python scripts/registration_diag_wide.py --data DIR --check` (about 4 s) | The v1.0 cutouts |
| ε Indi B centroid proper motion against Gaia DR3 (EXPERIMENTAL): the 3.1σ / 2.6σ offset becomes 0.5σ / 0.7σ when the parallax of the Gaia row of B itself (270.66 mas; the later fit and the app use ε Indi A's 274.84 mas, because that row has RUWE 4.30) is subtracted from the same 10 centroids; a per-detector WCS offset from field stars (6 of 10 cutouts) and the two-group geometry do not remove it | `submission/evidence/eps_ind_b_systematics.json` (part `eps_ind_systematics`) | `python scripts/eps_ind_systematics.py --data DIR --check` | The v1.0 cutouts |
| The tests of these scripts (no local paths, no protected names; with `HIPPARCHUS_V1_DATA` set they rerun all five) | none | `pytest tests/test_v1_scripts.py` | Offline |

## Known difference: `max_abs_z` in the frozen RW Aur file

`submission/evidence/rw_aur_spherex-d1.json` is frozen and is not edited. Recomputing the eight RW Aur pairs from the cached cutouts (`backend/tests/test_analysis_matches_stored_evidence.py`) reproduces every published number within a relative 1e-6 (refused-pair counts, fluxes, flux errors, ratios, significances, control stars, centroid shifts), with one exception: the field `max_abs_z`, the largest pixel of the per-pixel significance map of each pair. The stored values (67.7, 90.4, 85.6, 131.5, 48.6, 68.2, 95.7, 111.6) are lower than a fresh run gives (71.4, 138.5, 128.5, 209.5, 54.1, 90.8, 142.9, 145.9), by +5.5% to +59% (the fresh value is larger in all eight pairs). The difference is already there on the code before any speed change; the stored file comes from an earlier version of the map. `max_abs_z` is not a verdict number: verdicts, the 175σ and the 8 of 8 use the aperture significance, which matches exactly. The test names the field as a known difference and asserts all the others.

## Figures and pages

| What | Command | Needs |
|---|---|---|
| Report figures, including the Planet X panel and the parallax curve (3548 / distance in AU) | `python ../report/figures/make_figures.py` | Offline |
| Judge Mode page | `python scripts/make_judge_site.py` (it rewrites `docs/img` and `docs/media`, so check `git status` after) | Offline, and `ffmpeg` |
| Report PDF | `cd ../report && ./reproduce_report.sh` | LaTeX |
| Live QA report, AETHENOVA-TR-2026-03 (test completion report of the live Space; its tables quote the stored evidence and the raw test observations) | `report/hipparchus_live_qa_report.tex`, `report/live_qa_references.bib`; built to `report/hipparchus_live_qa_report.pdf` by the same script | LaTeX |
| Seven-slide deck | `python ../presentation/build_deck.py` | Offline |
| A fresh virtualenv, the tests, and a value-by-value comparison with the published files | `scripts/reproduce_clean_env.sh [WORKDIR]` | Cache; it shows determinism on one machine, not replication by someone else |

## Deploying: staging first

Deploy to the staging Space before the public one, and re-run the live QA after each deploy:

1. `HIPPARCHUS_SPACE_MODE=live deploy/deploy_space.sh --push evantampa129/hipparchus-staging`
2. Run the live QA against the staging URL (https://evantampa129-hipparchus-staging.hf.space). The automated live QA script is not written yet; until it exists, repeat the test cases of `report/hipparchus_live_qa_report.tex` by hand.
3. Only when staging passes: `HIPPARCHUS_SPACE_MODE=live deploy/deploy_space.sh --push` (the public Space is the default target), then run the live QA again against the public URL.

`HIPPARCHUS_DRY_RUN=1` prints the target without pushing.

After a publish, the owner can check the live Space read-only (GET requests only, PASS or FAIL per line): from `backend/`: `python scripts/live_smoke.py` (add `--base URL` for another address; `--help` lists the options).

## Not reproducible from this repository alone

- **The bootstrap variant on ε Indi B** (`eps_ind_bayes_robust`, the second part of `eps_ind_b_bayes_factor.json`) is written
  by a script that is not in this repository, so that part can be read and checked against its SHA-256 but not regenerated here.
- **Timings and memory** of the container: measured once by hand on the author's machine; `python -m hipparchus.deploycheck`
  checks the settings, not these numbers.
- **Anything that needs a live archive** can change when IRSA reprocesses its data; the evidence files record the
  release, the DOI and the checksum of each cutout so a change can be seen.
