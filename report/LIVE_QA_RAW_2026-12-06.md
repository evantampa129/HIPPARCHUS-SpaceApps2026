# HIPPARCHUS — Live App Analysis & QA Report

Dec 6, 2026 · @Evangelos Tampachaniotis

## Summary

The core pipeline works on real SPHEREx data, but three issues would show in a demo: the Candidates tab is broken, every live analysis silently stops at 30 epochs, and the rate limit locks a visitor out for about 12 minutes after 2 analyses.

**Scope.** Live Hugging Face Space (evantampa129-hipparchus.hf.space), tested 6 Dec 2026, 15:38–16:00 UTC, in Chrome. Covered: all four tabs, all three presets, the name resolver, coordinate and proper-motion input, evidence downloads, the four published reports and bundles, and direct calls to the backend API (`/api/observations`, `/api/analyze`, `/api/position`, `/api/candidates`, `/api/evidence`).

**What holds up.** The live IRSA archive search, the pair checks on wavelength and flags, the refusal of pairs with stated reasons, the coordinate and proper-motion maths, and input validation all behave correctly.

**What does not.** Section 3 lists 14 issues: 3 high, 5 medium, 6 low. The high ones are the missing candidates file, the silent 30-epoch cap that makes live results disagree with the published evidence (RW Aur: 3 valid pairs live against 8 published), and the strict rate limit.

## Results for the reports

These are the numbers the live app returned during the test, set beside the published evidence for the same target.

| Target (detector) | In archive | Live: epochs used / usable / valid pairs / changes ≥5σ | Published evidence | Live result |
| --- | --- | --- | --- | --- |
| RW Aurigae (D1) | 56 | 30 / 15 / 3 / 3 | 56 / 18 / 8 valid, 8 of 8 changed | Brightened ×1.62, ×1.67 and ×1.09 over 182–188 d (80σ, 84σ, 18.5σ) |
| Barnard's Star (D6) | 58 | 30 / 0 / 0 / 0 | 58 / 0 / 0 | Correctly refused: every epoch has flagged pixels on the star (saturation) |
| WISE 0855-0714 (D6) | 45 | 30 / 22 / 9 / 0 | 45 / 37 / 27, 0 changed | No change; source fluxes 0.27–0.81 at S/N about 1–3 |
| Vega (via name resolver) | 466 | Search only (not analysed) | — | Archive search OK; proper motion applied correctly |

**Archive search.** For RW Aur, 335 exposures were returned across D1–D6 (226 DR1, 109 QR3), with no duplicate obs\_id/detector pairs. Bandpasses match SPHEREx: D1 0.75–1.12 µm through D6 4.41–5.01 µm. Query checksums (sha256) are shown and saved.

**Refusal logic.** For the 435 RW Aur pairs, 422 were refused for wavelength mismatch and 330 for flagged pixels (a pair can fail both). The rule is a shift of at most 0.5 channel width, with 18 bad flag planes. Barnard's Star is refused end to end, which is the intended demonstration.

**Coordinates.** WISE 0855 official coordinates, moved from epoch 2010.5 to 2026.0 with µα\* = −8123.7 and µδ = +673.2 mas/yr, give 126.3″ (−125.9 E, +10.4 N). I recomputed this by hand and it matches. The Barnard's and Vega propagations also check out to about 0.0001°.

**Kleopatra report (stored only).** The fitted rate is 2.0767, 4.3102 ″/h against JPL Horizons 2.0771, 4.3075 ″/h: −0.12σ and 0.74σ, with 0.21″ median residual.

## Errors and problems found

Three issues break or distort what a visitor sees and should be fixed before any demo. The rest are consistency, science-presentation and polish items.

| # | Severity | Where | Problem | Evidence |
| --- | --- | --- | --- | --- |
| 1 | High | Candidates tab | The tab shows "Could not load candidates: evidence file discovery\_candidates.json not found". "Scientific module status" is also unavailable. The data files are missing from the Space image. | `/api/candidates` returns 404; `/api/evidence` returns 503 "evidence registry is unavailable or invalid" |
| 2 | High | Analysis, Spectral Explorer | Every live analysis uses only the first 30 epochs in date order and drops the rest without saying so. The newest data, including all September 2026 QR3 data and the longest time baseline, is never measured. | RW Aur: 30 of 56 used, the last on 2026-03-08 (26 dropped). Barnard: 30 of 58. WISE 0855: 30 of 45. Live RW Aur gives 3 valid pairs; the published report gives 8, including ×2.50 over 371 d. |
| 3 | High | `/api/analyze` | The rate limit allows about 2 analyses per \~12 minutes per IP, including cached targets. A third preset gets "Too many requests… try again in 698 s" and the previous results are wiped. The countdown does not update. | HTTP 429 with `retry-after: 698` on the 3rd call |
| 4 | Medium | Analysis, robustness panel | The robustness table, precomputed from the stored 56-epoch run, shows ×2.56 at 202σ. It sits directly under a live result of ×1.67 at 84σ. The two disagree and nothing explains why. | RW Aur, pair 2025W36\_1A\_0233\_3 → 2026W10\_2B\_0591\_4 |
| 5 | Medium | Comparison text | The text says "Control star ×0.90, −1.1σ — stable, so the calibration agrees", but a 10% offset is not stable. Significance uses only statistical errors with no systematic floor. So the ×1.085 change (18.5σ), which has no control star, may not exceed the 5–10% calibration scatter. WISE 0855 "no change" is really a near non-detection (S/N about 1–3) and should be worded that way. | Control ratios 0.948 and 0.901; pair 2 `control_star: null` |
| 6 | Medium | Null tests | Null tests ran 0 times on all three targets. Same-visit exposures always fall at different wavelengths and are refused, so the method check never runs. The UI still presents it as a working check. | "0 same-visit null tests"; reports say "no usable same-visit pair" |
| 7 | Medium | Official test targets | Deployment and development text is shown to users: "HIPPARCHUS\_TARGET\_EVIDENCE\_DIR is not set (the default)", "The coordinator's Sesame query found the name (sesame\_\*.xml); this tool did not run the live name resolver in this task (no network)". Epsilon Indi B and R Draconis show no stored data because of this. | Coverage panel, 5 targets |
| 8 | Medium | Explore → Analysis | After the resolver applies Vega's proper motion to 2026.0, the Analysis form says "we have no proper motion for it and cannot say whether the object moves". | Vega via All-Sky Explorer |
| 9 | Low | Analysis, "Read as" line | The line mixes the input degrees with the sexagesimal position after proper-motion correction. 133.7951292° is 08h55m10.83s, not the 08h55m02.369s shown. | WISE 0855 official coordinates |
| 10 | Low | Text | The preset epoch is stated as both "\~2025.9" (All-Sky legend) and "2026.0" (Analysis, coverage panel). | — |
| 11 | Low | Analysis comparison | "Flux" is reported in "MJy/sr summed over aperture pixels", which is not a flux unit. The Spectral Explorer offers mJy; Analysis does not. | — |
| 12 | Low | Wavelength at star | Some reported wavelengths fall outside the archive bandpass of D1 (0.7455–1.1167 µm): 0.739 µm and 1.120 µm. The edge extrapolation needs checking. | Epochs 2026W10\_2B\_0591\_3, 2025W36\_1A\_0155\_1 |
| 13 | Low | Network | Every analysis requests `/api/motion_track/<target>` and gets 404 when no proper-motion evidence exists. | `/api/motion_track/rw_aur` → 404 |
| 14 | Low | UX | Several small problems: (a) No progress indicator during the 20–30 s analysis. (b) The Spectral Explorer preset buttons disappear after a run. (c) The All-Sky centre does not follow the Analysis form. (d) "The link reproduces the form below" refers to a form that is above it. (e) Saturated star cores render as black holes in the HiPS view. | Observed in the browser |

## What works correctly

These features were checked against the raw API output or recomputed by hand, and behave as intended.

- **Live archive search.** IRSA DR1 and QR3 are both queried; there are no duplicate exposures; per-detector counts and bandpasses are correct; query checksums are shown.
- **Pair checks and refusals.** The wavelength rule (≤ 0.5 channel width) and 18 bad-flag planes are applied. Every refused pair gives its reason in the trust map. Barnard's Star is refused as designed.
- **Coordinate parsing and validation.** Degrees, `08h55m10.831s` and `08:55:10.831` all parse. RA 400, RA −5, Dec 95 and "abc" are rejected with clear messages (HTTP 422). RA 360 wraps to 0.
- **Proper-motion correction.** WISE 0855 (126.3″ over 15.5 yr), Barnard's Star and Vega were all checked against hand calculation.
- **Name resolver.** "Vega" resolved through CDS Sesame and was moved to 2026.0 correctly.
- **All-Sky Explorer.** The Aladin Lite map loads, the channel list covers D1–D6 with the dichroic gaps marked, and "Explore this position" runs the real search.
- **Spectral Explorer.** It plots wavelength at the star against date per exposure and offers a mJy conversion.
- **Evidence and reports.** "Download evidence (JSON)" works (HTTP 200). All 4 HTML reports and 4 reproduction zips (RW Aur, Barnard, WISE 0855, Kleopatra) load.
- **Honest framing.** Disclaimers ("not a discovery", "uncalibrated", "not an official NASA product") are present on every tab.
- **No JavaScript console errors** were seen during the session.

## Recommended fixes, in order

- [ ] Ship `discovery_candidates.json` and the evidence registry in the Docker image. Also set `HIPPARCHUS_TARGET_EVIDENCE_DIR` in the Space settings and point it at the stored cutouts. This fixes #1 and #7, and gives Epsilon Indi B and R Draconis their data.
- [ ] Remove the 30-epoch cap or raise it. If it must stay, keep the epochs that maximise the time baseline (for example, spread across all visits) rather than the first 30, and say "30 of 56 used" on screen (#2).
- [ ] Relax the rate limit: exempt cached analyses, allow at least 5–10 per hour, keep previous results on a 429, and show a live countdown (#3).
- [ ] Show the robustness grid only for the stored run it was computed on, labelled as such, or recompute it for the live run (#4).
- [ ] Add a systematic-error floor (for example 5%, taken from the control-star scatter) to the significance. Call a control star "stable" only when its ratio is within that floor. Word low-S/N cases as "not detected" (#5).
- [ ] Either define a null test that works with SPHEREx's linear-variable filters (for example, same visit within the same channel band), or stop presenting null tests as a check that runs (#6).
- [ ] Remove developer wording (env-var names, "coordinator", "in this task") from user-facing text (#7).
- [ ] Pass the resolver's proper-motion state into the Analysis form, fix the "Read as" line, unify the preset epoch to 2026.0, label flux units consistently, and check edge wavelengths (#8–#12).
- [ ] Skip the motion\_track request when there is no proper-motion evidence. Add a progress indicator, keep the Spectral Explorer presets, and fix the "form below" wording (#13–#14).

Test note: findings come from the live Space on 6 Dec 2026. #2 and #3 were confirmed through the API (`/api/analyze` response: `n_epochs: 30`; HTTP 429 with `retry-after`). The source code was not inspected, so the cause of the cap is inferred from behaviour.
