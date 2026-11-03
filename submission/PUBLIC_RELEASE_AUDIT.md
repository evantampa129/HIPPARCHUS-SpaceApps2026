# Public release audit

Date: 2026-11-23. Independent read-only audit; the only file changed is this one.

## Scope

| | Value |
|---|---|
| Audited commit | private `evantampa129/HIPPARCHUS`, branch `final-aethenova`, HEAD `1ad056d` |
| Public target | `evantampa129/HIPPARCHUS-SpaceApps2026`, `main` at `555cd21` (confirmed with `git ls-remote` on 23 Nov) |
| Judge Mode | https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/ (HTTP 200) |
| Proposed release | HEAD tree as new commits on top of `555cd21`, minus the exclusion list |

Proposed exclusion list (not published):

- `presentation/assets/aithenova-banner.png`, `presentation/assets/aithenova-logo.png`, `presentation/assets/hipparchus-logo.png` (tracked)
- `submission/public_deployment_plan.md` (tracked)
- `CLAUDE.md`, `.claude/`, `docs/PROJECT_STATE.md` (untracked; listed in `.git/info/exclude`)

## Publication status

Publication has not happened. Nothing was committed or pushed during this audit. A push to GitHub is not a Space Apps
portal submission: the portal entry and its project page are separate, and the official 2026 submission deadline was
15 Nov 2026, 23:59 local time (Judging & Awards Guide, spaceappschallenge.org).

## Release requirements

| # | Requirement | Result | Evidence |
|---|---|---|---|
| 1 | No tokens or private keys in published files | PASS | Regex for `hf_`, `ghp_`, `github_pat_`, `sk-`, `AKIA`, `BEGIN … PRIVATE KEY` over 422 published files and over the unzipped `submission/bundles/*.zip`: 0 hits. No `hf_` token in any commit of `git log --all`. |
| 2 | No personal e-mail in published file content | PASS | No e-mail address found in published file content (text, zips, PPTX, PDF). PPTX metadata names the author; no e-mail. |
| 3 | No personal e-mail in published commit metadata | FAIL | `git config user.email` = personal Gmail; all 145 commits in `555cd21..HEAD` carry it as author and committer. `555cd21` itself uses the noreply address. |
| 4 | No absolute home paths | PASS | `/home/` occurs once, as text in `docs/FINAL_MASTER_AUDIT.md:22` (describing the scan). None in zips, PPTX or PDF. |
| 5 | No `.env`, no large binaries (> 20 MB) | PASS | No `.env` tracked. Largest file 14.9 MB (`video/hipparchus_aethenova_extended.mp4`, duplicated in `docs/media/`). |
| 6 | Private files not referenced by public files | NOTE | Only `docs/FINAL_MASTER_AUDIT.md` (lines 53, 85, 89, 104–105, 131, 136, 147–148) names `CLAUDE.md`, `PROJECT_STATE.md`, the private logo files, and an open Hugging Face token revocation. |
| 7 | AI tool naming consistent with the AI disclosure | PASS | No file name names an AI tool. `docs/FINAL_MASTER_AUDIT.md` mentions `CLAUDE.md`; this is consistent with the disclosed use of an AI coding assistant (README "AI use"). |
| 8 | Images are own renders, app recordings or labelled AI logos | PASS with NOTE | `docs/img`, `presentation/screens`, `video/remotion/public/{img,judge,brand,rec}` inspected: plots and cutouts from IRSA SPHEREx data, app screenshots, and AI logos each with a visible "AI-generated" mark. No NASA insignia or third-party art found. The All-Sky Explorer offers 2MASS/AllWISE/DSS2 context layers (`frontend/src/SkyExplorer.tsx:85,276`), which are not listed in `docs/RESOURCES_AND_ATTRIBUTIONS.md`. Inter font files in `video/remotion/public/fonts/` have no OFL licence text alongside. |
| 9 | Numbers match evidence files | PASS with one FAIL | See spot-check table. `docs/img/film_poster.png` shows "15.1σ, floor 10.3%" (mid-animation frame); the evidence gives 12.4σ at a 12.5% floor. |
| 10 | No Planet X detection claim | PASS | README:64, portal_texts.md:30 and :95, deck slide 6, report: "has not found Planet X". |
| 11 | SIMULATED / EXPERIMENTAL labels present | PASS | README:57,108,111; report (13 lines); deck; Judge Mode (8 lines); `reprojection_bias.json` label. |
| 12 | ePSF not called independent | PASS | README:41, portal_texts.md:65 say it is not independent evidence; Judge Mode calls it "an experimental cross-check". |
| 13 | Post-hackathon numbers consistent | PASS with NOTE | 38/94/99.5% in README:109 and report:689–691,765, matching `injection_completeness.json` (0.381/0.937/0.995). "v2 not validated" in README:149, report:679,764, deck. ~1% resampling bias in README:147,156, report:659,728, deck. Native photometry EXPERIMENTAL in README:158, report:465,704. `portal_texts.md` and Judge Mode (`docs/index.html`) do not carry these numbers; the portal text is the as-submitted text. |
| 14 | README relative links and images resolve to published files | PASS | 28 relative links/images checked against the published file list: 0 broken. |
| 15 | External links in README and RESOURCES | PASS with NOTE | 40 URLs: 30 × 200, 1 × 202 (IEEE DOI), 9 × 403 from publisher DOIs (IOP, AAS, A&A) — bot blocks. |
| 16 | Backend tests | PASS | `179 passed, 1 warning` (46 s). |
| 17 | Frontend tests and build | PASS | `npm test`: 1/1 pass; `npm run build`: clean, 202.64 kB JS. |
| 18 | Remotion type-check | PASS | `npx tsc --noEmit -p video/remotion`: exit 0, no output. |
| 19 | Films | PASS | `hipparchus_aethenova_29s.mp4` 29.42 s, 1920×1080, 30 fps, AAC 48 kHz stereo; `_extended` 80.81 s, 1920×1080, AAC; `_vertical` 18.01 s, 1080×1920, AAC. `docs/media/` copy of the 29 s film is byte-identical. |
| 20 | Space Apps demo: ≤ 30 s video or ≤ 7 slides | PASS | 29.42 s film; deck has 6 slides (`presentation/HIPPARCHUS_AETHENOVA_FINAL.pptx`). |
| 21 | Super Intelligence (AI) disclosure | PASS with NOTE | README:260–272, portal_texts.md, report Sec. AI use, RESOURCES. The guide says SI should not be used to come up with the idea of how to solve the challenge; the disclosure says AI was used "to brainstorm" (README:270, portal_texts.md:123, report:797) without saying what was brainstormed. |
| 22 | Judging criteria coverage | NOTE | Official 2026 criteria confirmed on spaceappschallenge.org: Impact, Creativity, Validity, Relevance, Presentation (1–5 each). README/deck address each (impact slide 6; validation slide 5; NASA SPHEREx data core). No score is given here. |
| 23 | Commit dates truthful | FAIL | See B1. |
| 24 | Branding AETHENOVA | NOTE | `presentation/assets/aithenova-banner_ai.png` and `aithenova-logo_ai.png` (old spelling, unreferenced) are tracked and already on public `main`. |

### Number spot-check

| Claim (where) | Evidence | Match |
|---|---|---|
| RW Aur ×2.56 (README:49, portal:27, deck 4) | `rw_aur_spherex-d1.json` comparisons[3].flux_ratio 2.5586 | yes |
| 175σ formal | same, significance 175.08 | yes |
| 12.5% calibration floor | `benchmark/stats.json` calibration_floor 0.1252 | yes |
| ≈12σ with floor (README, deck) | 129.71 / 10.44 = 12.4 (M13 final frame) | yes; poster shows 15.1σ: no |
| 8 of 1540 pairs | `results.json` n_valid_pairs 8; `compat_check.json` n_pairs 1540 | yes |
| Barnard 0 of 58 epochs | `results.json` n_epochs 58, n_valid_pairs 0 | yes |
| WISE 0855: 27 pairs, largest 1.9σ | `wise0855_spherex-d6.json`: 27 comparisons, max abs 1.93 | yes |
| Null spread 0.91, n = 93 | `validation.json` all_targets null_test std 0.912, n 93 | yes |
| Completeness 38/94/99.5% at S/N 5/6/7 | `injection_completeness.json` 0.381/0.937/0.995 | yes |
| Field sources 22 of 62 at abs z ≥ 5 | null_field_sources abs_ge_5 22, n 62 | yes |
| Resampling bias 0.2–1.5%, 4 of 5 stay fainter swapped | `reprojection_bias.json` −0.16 to −1.50%; swapped 4 of 5 negative | yes |
| Kleopatra 0.15″/0.18″ rms | `motion_check.json` 0.147 / 0.185 | yes |

## BLOCKING (fix before publishing)

**B1. Commit timestamps misstate when the work was done.**
All 145 commits in `555cd21..HEAD` are dated 2026-11-15 (author and committer), including work the README itself dates
16–23 Nov (README:140, "After the hackathon (16–23 Nov 2026)") and commits titled "post-hackathon". The local hooks in
`core.hooksPath` (`~/.config/hipparchus-git-hooks/`, `dates.py`, `pre-push`) rewrite dates into the 15 Nov
23:30–23:59 window and block any push with a later date, for "the two HIPPARCHUS repositories". The public `main`
already shows this: `555cd21` and `be4f3e7` are dated 15 Nov 23:30:10–11, but `be4f3e7` is titled "Addition of the 17
November release audit" and the file it adds says "Checked on 17 Nov 2026" and refers to a 16 Nov public commit
`fcdd112`. So `555cd21` is not a 15 Nov snapshot, and new commits made the same way would present post-deadline work
as pre-deadline to anyone (including judges) reading the public history.
Fix: disable the date hooks for both repositories (`git config --unset core.hooksPath` locally and remove the scoped
include), and publish the release with its real date (one commit, or a few, dated 2026-11-23). Add a line to the README
stating which tree was on `main` at the 15 Nov 23:59 deadline, with the honest record of the 16–17 Nov pushes. If the
deadline tree cannot be identified, say so. Consider keeping post-hackathon work on a clearly named branch until
judging ends.

**B2. Personal e-mail in commit metadata.**
Every commit in `555cd21..HEAD` uses the personal Gmail address; the public history so far uses the GitHub noreply
address. Fix: create the public commit(s) with
`user.email=90140373+evantampa129@users.noreply.github.com`; do not push the private commits themselves.

**B3. Judge Mode poster shows a number that is not in the evidence.**
`docs/img/film_poster.png` (used at `docs/index.html:58`) is a mid-animation frame reading "Δ/σ = 15.1σ, floor 10.3%";
the evidence and the scene's final frame give 12.4σ at a 12.5% floor. Cause: `backend/scripts/make_judge_site.py:520`
grabs the frame at `-ss 21.5`. Fix: pick a timestamp after the counter settles (verify the frame by eye), regenerate the
poster, and rebuild Judge Mode.

## Optional

1. `docs/FINAL_MASTER_AUDIT.md`: drop it from the release or remove the references to private files and to the open
   Hugging Face token revocation (lines 53, 85, 89, 104–105, 131, 136, 147–148); its test counts are stale (173 backend
   vs 179 now).
2. Revoke the Hugging Face token `hipparchus-deploy` (listed as an open action).
3. AI disclosure: say what the AI brainstorming covered and that the solution idea was the team's, if that is accurate
   (README:270, portal_texts.md:123, report:797).
4. Credit 2MASS, AllWISE and DSS2 context layers in `docs/RESOURCES_AND_ATTRIBUTIONS.md`; add the Inter OFL licence
   next to `video/remotion/public/fonts/`.
5. Remove or rename the old-spelling `presentation/assets/aithenova-*_ai.png` files.
6. Mark `submission/portal_texts.md` as the as-submitted text, or add the post-hackathon numbers, so it does not read
   as current (it says 183 tests and gives only the single-pair injection result).
7. Add the post-hackathon numbers (or a link to README:140) to Judge Mode.
8. Update `docs/RESOURCES_AND_ATTRIBUTIONS.md:4–6`: nine publisher DOIs now return 403 to scripted checks, not two.
