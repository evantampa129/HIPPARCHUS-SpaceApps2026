# Preregistration: mover_stack 2.0 validation

Written after all validation cutouts were downloaded and before any detection or search was run on them. No validation image
has been looked at. All injected sources are SYNTHETIC.

## Frozen code and data
See the SHA-256 list at the end. Finder under test: `hipparchus/mover_stack.py`, default settings (THRESHOLD 8.5,
LOO_THRESHOLD 5.0, MODEL_ERROR 0.2, SEED_SNR 2.0, FLUX_SCATTER 0.3, MAX_FLUX_CHI2 4.0). Comparator: `mover_search.search` as shipped.
Settings were chosen on the six old sequences and other stored preset sequences (development data only).

## Validation sample
SAMPLE_RULE.md, applied by fetch_validation.py: 22 sequences, 398 cutouts, 12 ecliptic positions, none of them a development field.
A first download lost files to a network outage (fetch_attempt1.log, validation_manifest_attempt1.json); the same chosen files were
requested again, nothing was replaced, final failures 0.

## Run (once)
`evaluate.py validation validation.json --trials 5 --perm 50 --noise 30 --procs 2`, then `summarize.py validation.json summary.json`.
Grid: per-frame S/N 4, 6, 8, 12, 25; speed bins (arcsec/h) [1.5,4), [4,12), [12,40), [40,120]; 5 trials per (sequence, S/N, speed, definition).
Nulls: 50 frame-time permutations and 30 Gaussian-noise runs per sequence. Seeds: numpy default_rng([20261227, arm, ...]) as in evaluate.py.

## Definitions of usable frame and eligible trial
v2 changes both (every frame with good pixels counts; OUTLIER pixels are not masked), so two definitions are reported:
- old: sequences with at least 3 visits among v1-usable frames; a trial is eligible by the old rule on those frames. v1 and v2 see the
  same injected images. `v2use` additionally restricts v2 to the v1-usable frames.
- new: all 22 sequences and all frames define eligibility; v1 still applies its own usability rule to them.
Recovered: a returned track whose position, over its frames marked detected, is within 12 arcsec (median) of the injected truth and
within 12 arcsec in at least 3 visits. For v2 "detected" means the frame contributes positive matched-filter signal along the track,
which is looser than a 5 sigma detection; recovery within 6 arcsec is reported too.
Spurious track: matches neither the injection nor a track of the same finder on the uninjected sequence.

## Pass marks (the original ones, unchanged; point estimates, Wilson 95% intervals reported)
- C1: completeness S/N 12 and 25 pooled >= 0.80
- C2: completeness S/N 8 >= 0.50
- F1: time-permuted runs with a track <= 0.05
- F2: noise-only runs with a track <= 0.01
- F3: injection trials with a spurious track <= 0.10
v2 PASSES only if all five hold under BOTH the old and the new definition (column v2, all frames). `v2use` is reported with its
own verdict per mark. No tuning, no second run. An evaluator crash may be fixed and must be recorded; finder code and marks may not change.

## Extra arms and secondary checks (no pass mark)
- v1flag: OUTLIER flags set on every pixel where the injected signal is at least 3 sigma, in every frame. This is a worst case
  (the real Kleopatra had OUTLIER flags near it in 5 of 7 development frames). v2 ignores OUTLIER, so its numbers cannot change.
- Real asteroids chosen by the rule in SAMPLE_RULE.md (asteroid_check.py), and JPL sb_ident for v2 tracks on uninjected sequences.

## What development showed (not evidence of performance)
v2 on development data (dev_v2.json, one trial per cell): C1 0.82 (old) and 0.81 (new), close to the mark.

## SHA-256
2026-12-27T22:34:40+02:00
e8217e0916b27ea3529919f7af7ebfc94c210eabfe61224dc32c78c527df0064  /home/evantampa129/HIPPARCHUS-next/backend/hipparchus/mover_stack.py
0bbcc351a096f72edb2de35c3ca37b908728dceffb755df7c39a0589cd0b1670  /home/evantampa129/HIPPARCHUS-next/backend/hipparchus/mover_search.py
a3f38f3f6f0a4d3cf01e07aaea93450713b1851841d454a8211e7d5ed7bd1c93  /home/evantampa129/HIPPARCHUS-next/backend/hipparchus/motion.py
029193c59c50748b92d7cb98fee9219ccf35220e998d4a64bd16b894e02a2426  /home/evantampa129/HIPPARCHUS-next/backend/hipparchus/quality.py
7fcd568144e50a8c8fdc946ff1eaa1b4a1040bf52804dbf99c64d192f9af89a3  /home/evantampa129/HIPPARCHUS-next/backend/tests/test_mover_stack.py
2cb0601465081e613a0eb73318382738440bfde0cb143cc8f4240b67d21c51d5  evaluate.py
0066e2313057ca9dae4b3c7acf0ac83fb055efad7d8004f572f4cf0557cdcc29  summarize.py
39a00b98a166dfc95ea8c6d22325a6fac18ee9ca3783c70041fc6f5fc898226a  asteroid_check.py
fb52524de8dd36566da208ce1d7da9b5f745f59fbd236836694f226fcc938170  fetch_validation.py
a7ae33b0367e0dc020f383449734b5074bc932a3197d5d50443db94b07867534  SAMPLE_RULE.md
35f584a88ba1302aa619251413200332a2cbb2c1e366e770a53ddfa341ccd4ac  validation_manifest.json
91f8ceb218c57ffe0ae855145374260fade8e92d0e9c894de477a39fd0a092f7  ../mover_injection/run_injection.py
