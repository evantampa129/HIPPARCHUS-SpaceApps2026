# HIPPARCHUS in detail

The full text behind the short [README](../README.md): every result, table and limit.

**Has this star really changed?** HIPPARCHUS compares real NASA SPHEREx infrared images of the same star taken at different times, and tells you whether the change is real, or why the comparison can't be trusted.

## [▶ Open the live app](https://evantampa129-hipparchus.hf.space)

[Judge Mode](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/) ·
[Watch the 29-second film](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/#film) ([raw file](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/main/video/hipparchus_demo_30s.mp4?raw=true)) ·
[Research report (PDF)](../report/HIPPARCHUS_AETHENOVA_FINAL.pdf) ·
[Slides (PDF)](../presentation/HIPPARCHUS_AETHENOVA_FINAL.pdf) ·
[SUBMISSION.md](../SUBMISSION.md) (everything a judge needs, one line each)

## Start here (60 seconds)

- **What it is:** a student project (not NASA) that compares real NASA SPHEREx infrared photos of the same star taken at different times, and refuses the comparisons it cannot trust.
- **Try it:** [open the live app](https://evantampa129-hipparchus.hf.space) and press a star card, or open [Judge Mode](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/), which needs no archive download.
- **One result:** RW Aurigae is **likely changed, not confirmed**: ×2.56 brighter at 0.76 µm over 371 days, but a comparison star in the same photos differs by 14% ± 9% (1.4σ from no change), so it can neither confirm nor exclude a calibration shift ([evidence](../submission/evidence/rw_aur_spherex-d1.json)).
- **Reproduce it:** `./reproduce.sh` re-runs the pipeline offline on the stored cutouts and compares the headline numbers with the published ones (see [Reproduce the results](#reproduce-the-results)).
- **Teaching or testing it:** [classroom worksheet](CLASSROOM_WORKSHEET.md), three short worksheets with answer keys ([Barnard's Star motion](WORKSHEET_BARNARD_MOTION.md), [why two images must not be compared](WORKSHEET_WHY_NOT_COMPARE.md), [find the asteroid](WORKSHEET_FIND_THE_ASTEROID.md)) and [TESTER_KIT.md](TESTER_KIT.md) (a 10-minute plan for anyone who tries the app).

SPHEREx photographs the same star many times. Most comparisons between those photographs are unfair. HIPPARCHUS refuses those and shows the few it can trust. It has not found Planet X. An ASAS-SN check found the same direction in the g band (about ×1.98 from September 2025 to September 2026, the dates of the largest SPHEREx pair, and about ×1.34 from September 2025 to March 2026); two other attempts found no usable rows and are recorded only as attempts, not as results (a ZTF query, because RW Aur saturates ZTF, and the older ASAS-SN client, whose catalogue list came back empty). The ASAS-SN Sky Patrol V3 check is the result. It confirms direction and order of magnitude only. Student project, not NASA.

![The RW Aurigae result in the app: a split view of two exposures, ×2.56, with its sentence and its limits](img/tester/02_rw_aur_result.png)

## Planet X and SPHEREx: what this tool answers

- **What SPHEREx sees.** Only reflected sunlight from such a body: its own heat peaks far beyond the 5 µm that SPHEREx reaches ([how the challenge is answered](#how-hipparchus-answers-the-planet-x-and-spherex-challenge)).
- **Why two photos cannot catch it.** A body at about 400 to 1000 AU moves by at most about 0.6 to 1.5 pixels per day. At the earliest it is outside the 2-pixel measuring aperture after 2 to 4 days, outside a 29-pixel cutout centred on its first position after 10 to 25 days, and has moved a whole cutout width after 19 to 50 days. The accepted pairs are 182 to 371 days apart, and the pair check measures at one fixed position (same code as the app's Feasibility panel; [details](#how-hipparchus-helps-the-search-for-planet-x)).
- **What the tool does instead.** A sensitivity map of what a search could and could not recover (SIMULATED, [evidence](../submission/evidence/planetx_sensitivity_map.json)); a moving-object search checked on Kleopatra, Tamriko, Eros and Agnes ([evidence](../submission/evidence/motion_check.json)); and an EXPERIMENTAL shift-and-stack whose false-alarm level is not controlled on the one field tested ([details](#how-hipparchus-helps-the-search-for-planet-x)).
- **No Planet X is claimed.**

<h2 id="results-at-a-glance"><a id="at-a-glance"></a>Results at a glance</h2>

> **Judge path (60 seconds)**
> 1. Open [Judge Mode](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/) (runs in the browser, no archive download).
> 2. Play the [29-second film](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/#film) at the top of that page.
> 3. Three results: **RW Aur likely changed, not confirmed**: ×2.56 brighter at 0.76 µm over 371 days, but a comparison star in the same photos differs by 14% ± 9% (1.4σ from no change), so it can neither confirm nor exclude a calibration shift; 8 of 1,540 pairs pass the checks ([evidence](../submission/evidence/rw_aur_spherex-d1.json));
>    **Barnard's Star refused**, flagged pixels on the star in all 58 epochs (saturation and related flags) ([evidence](../submission/evidence/barnard_spherex-d6.json));
>    **plain differencing is fooled**, 143 of 153 clean RW Aur pairs called "changed" at 5σ ([evidence](../submission/evidence/naive_baseline.json)).

Team **AETHENOVA** · NASA Space Apps Challenge 2026, *Planet X and SPHEREx* (Athens) · *Ancient curiosity. Infinite discovery.*

[29-second film](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/#film) ([raw file](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/main/video/hipparchus_demo_30s.mp4?raw=true)) · [7-slide presentation](../presentation/HIPPARCHUS_AETHENOVA_FINAL.pdf) · [Research report](../report/HIPPARCHUS_AETHENOVA_FINAL.pdf) · [Reproduce](#reproduce-the-results) · [Data, credits & AI use](#data-credits-and-ai-use)

<p>
<img src="img/ui_first_run.png" width="32%" alt="The first-run tour: four steps with Back, Next and Skip the tour, above the preset targets">
<img src="img/ui_trust_map.png" width="32%" alt="Trust map of RW Aur: 1,540 epoch pairs, 8 comparisons and 1,532 refused, coloured by kind">
<img src="img/ui_motion_track.png" width="32%" alt="Measured motion track of WISE 0855 with the fitted vector and a play control">
</p>

*The first-run tour, the trust map (every pair of RW Aur exposures: green = valid comparison, dark = refused with a reason on hover) and the EXPERIMENTAL motion track of WISE 0855.*

<p>
<img src="img/ui_charts.png" width="49%" alt="Timeline of RW Aur with the wavelength-against-time and flux-against-time charts; each point is an epoch">
<img src="img/ui_light_tour.png" width="49%" alt="The light theme with step 2 of the guided tour; the Analyze epochs button is outlined">
</p>

*The timeline with the wavelength and flux charts (a click on a point opens that epoch; hovering a trust-map square marks its two exposures), and the light theme with the three-step guided tour.*

<p>
<img src="img/ui_series_player.png" width="49%" alt="The image-series player on a flagged Barnard's Star frame: the date at the top of the frame, the FLAGGED EPOCH label under it, and the play, step, speed and loop controls">
<img src="img/ui_gaia_overlay.png" width="49%" alt="The same frame with Gaia DR3 positions at the date of the frame drawn as yellow circles and fast movers as orange squares, and the caption that says how many sources are drawn">
</p>

*The image-series player: every frame carries its date, and a flagged frame says so under the picture (it is shown as an image, never measured). Beside it, the Gaia DR3 marks moved to the date of the frame.*

<p>
<img src="img/ui_animation.png" width="49%" alt="The image-series player with the Download as animation button and a small MP4 link beside the play, step and inspect buttons">
</p>

*"Download as animation" saves the frames of the player, in the same time order and at the speed chosen in the player, as a GIF with the date burned into every frame (and a banner on a flagged frame). The small MP4 link makes a video instead where the server has ffmpeg, and says so plainly where it does not. The frames are the images the player already shows; nothing is measured or fetched again.*

<p>
<img src="img/ui_compass.png" width="24%" alt="One frame of the player with a compass, N and E arrows at the bottom right, and a scale bar of 60 arcsec at the bottom left">
</p>

*Every frame of the player carries a compass (north and east) and a scale bar in arcsec, drawn from the WCS of that frame, so they turn with a frame that is rotated. The bar is the longest round length that takes at most a third of the frame.*

<p>
<img src="img/ui_form_path.png" width="49%" alt="A frame of Barnard's Star in the player with the predicted path drawn as a dashed track and an arrow near the target ring, the box Show the predicted position ticked and, under the frame, the note that this is a prediction from the proper motion given with the position, not a detection">
</p>

*The predicted path of the target: when a live analysis was started with an epoch and a catalogue proper motion (the form's optional fields, which a resolved name fills in), the player draws where the target is expected at the date of each frame, as a dashed track and an arrow, and says under the frame that this is a prediction from that proper motion and not a detection. The proper motion is only the one that was given with the position; nothing is looked up or invented, and the box switches the path off. Stored analyses keep using their stored proper motion.*

<p>
<img src="img/ui_player_keys.png" width="49%" alt="The player controls with the hint line under the buttons: Space play or pause, left and right arrows step, L loop">
</p>

*Keyboard shortcuts in the player: Space plays and pauses, the left and right arrows step one frame, L switches the loop on and off. They are listed under the buttons, work only while the player is on screen, and do not fire while a person is typing in a form field or when the focused control already uses the key.*

<p>
<img src="img/ui_citation.png" width="49%" alt="The image-series card with the Copy citation button next to Play the images, and the short Copied confirmation">
</p>

*"Copy citation" puts the data DOIs of the result shown on the clipboard as text (the release and the DOI of every observation in the result, with a link, and the note that this is a student project, not a NASA product). It lists only what the result itself carries, and the button is absent when a result carries no DOI. If the browser refuses the clipboard, a short line says so and the citation text is shown, ready to select.*

<p>
<img src="img/ui_catwise_overlay.png" width="32%" alt="The frame with CatWISE2020 positions at the date of the frame, drawn as blue diamonds and fast movers also as diamonds, in purple">
<img src="img/ui_movers.png" width="32%" alt="The Find moving objects in this field button on RW Aur with its answer: no moving track was found, and the how-it-works and limits caption">
<img src="img/ui_movers_player.png" width="32%" alt="The player frame of RW Aur after the search, where a found track would be drawn over the frames; none was found here">
</p>

*CatWISE2020 positions on the same frame, and the EXPERIMENTAL moving-object search on the loaded frames of RW Aur. It found no track there, and the app says that this is not proof that nothing moves.*

<p>
<img src="img/ui_mover_example.png" width="48%" alt="The player after Try an example: a known asteroid. Seven stored frames of the asteroid Kleopatra, with the found track drawn as a line and a circle on the asteroid">
</p>

*"Try an example: a known asteroid" opens seven stored frames of (216) Kleopatra, always from the stored files of the server and under its own name, never as a live analysis, and runs the same finder. It finds one track of 7 detections in 3 visits. The track is drawn on the frames and follows the asteroid within a fraction of an arcsec against JPL Horizons positions stored with the example (a match with a known object, not a discovery).*

<p>
<img src="img/ui_suggested_pairs.png" width="48%" alt="The image-series card of RW Aur with the list Suggested pairs at the same wavelength, five items, and the first one opened in the pair view below it">
</p>

*"Suggested pairs at the same wavelength" lists the pairs the existing pair check has already made, valid comparisons first and then the closest in wavelength, with the dates, the wavelength and how far apart the two wavelengths are. Each item opens that pair in the same pair view as the pair list in the Tools view. Pairs of the same visit are marked as controls. It suggests nothing the pair check has not already produced.*

<p>
<img src="img/ui_coadds.png" width="49%" alt="The co-added image per detector card for RW Aur in the Tools view, with the median of the epochs of detector D1 and, for each of the other five detectors, the reason it has no image">
<img src="img/ui_motion_parallax.png" width="49%" alt="The motion card of Barnard's Star: its measured yearly motion after removing the parallax shift, the saturation note and the Gaia DR3 comparison">
</p>

*The co-added image of every detector that has at least two usable epochs, and a line with the reason for each detector that has none and the motion card of Barnard's Star, with the parallax removed from the fit and the Gaia DR3 value beside it.*

## The problem

SPHEREx maps the whole sky every six months in 102 infrared colours, so it is a natural place to look for stars that
change and objects that move. But two SPHEREx images of the same star are rarely comparable: the linear variable filters
put the star at a different wavelength in each visit, bright stars saturate, and zodiacal light changes with the season.
Subtract two images naively and you get "variability" that is only the instrument. We measured it: differencing the 18
clean RW Aur epochs with no pair rule calls **143 of the 153 pairs** a change at 5σ, including 13 of the 14 pairs taken
within the same visit, minutes apart, where only the wavelength differs
([`naive_baseline.json`](../submission/evidence/naive_baseline.json)).

## Our idea

**A SPHEREx time-domain viewer that refuses comparisons it can't trust.** It checks first, measures second, and then tries to break its own result.

## How it works: data flow and the app

1. **Input.** A star name or an RA and Dec. A name is resolved from a stored SIMBAD table first, then from SIMBAD online. The position is moved to the observation date with the catalogue proper motion.
2. **Archive search.** IRSA SIA v2 lists the SPHEREx DR1 and QR3 images that cover the position, with their date, detector and wavelength.
3. **Cutouts.** Small cutouts around the target are downloaded, each with a SHA-256 checksum. The preset cutouts are stored in the app image.
4. **Quality checks.** The zodiacal light is removed, the wavelength is read at the star, and 18 flag planes are checked.
5. **Pair rule.** Two exposures are compared only if they come from the same detector and their wavelengths differ by at most half a channel. Every other pair is refused, with its reason.
6. **Measurement.** Brightness: photometry with its statistical error, a calibration floor from control stars, a comparison star and a verdict. Motion: a centroid per epoch and a straight-line fit with parallax, compared with Gaia DR3 or the literature.
7. **Robustness.** The result is re-measured with other apertures, masks and rules, and with each pair left out.
8. **Extra sources.** Gaia DR3 and CatWISE2020 positions on every frame, ASAS-SN for R Draconis, and NEOSSat observations from CADC.
9. **The app.** Explore (form, image-series player, overlays, co-added spectrum and per-detector images, field of view, share link, NEOSSat card), the Science view, the All-Sky Explorer (Aladin), the Spectral Explorer, and Judge Mode. Every result has "Download PDF" (a finished report that the server compiles from the same LaTeX source, one compile at a time) and "Download LaTeX source" (the .tex.zip). Under a result, a shift-and-stack panel (EXPERIMENTAL, SIMULATED movers) shows from the stored run how often searches of the real frames with nothing injected reached the S/N threshold, so the false-alarm rate is stated next to the recovery of injected movers; it is not a detection tool, and the rate is not controlled on RW Aur (see Known limits).
10. **Evidence.** Every number is written to `submission/evidence/*.json` with checksums and DOIs, and tests check that the README numbers match those files.

## Proof

The main public numbers are listed in [NUMBERS.md](NUMBERS.md), with the evidence file each one is read from.

- **8 of 1,540** RW Aur epoch pairs pass the checks, and those 8 show a likely change (×2.56 at 0.76 µm, photos 371 days apart; SPHEREx does not separate RW Aur A and B, so the measurement includes both). A comparison star in the same two photos differs by 14% ± 9% (outside the 2.3% central floor, which is what the rule checks it against; with ±9% it is only about 1.4σ from no change). A comparison star shows whether two photos are on the same brightness scale, so a calibration shift cannot be ruled out and we call it likely, not confirmed. The other 1,532 pairs are refused with a reason ([`rw_aur_spherex-d1.json`](../submission/evidence/rw_aur_spherex-d1.json)).
- **An independent telescope agrees on the direction (EXPERIMENTAL).** ASAS-SN Sky Patrol V3 g-band photometry of RW Aur, taken within ±10 days of the three SPHEREx epoch groups, brightens by 0.32 mag (about ×1.34) from September 2025 to March 2026 and by 0.74 mag (about ×1.98) to September 2026. The rule fixed before the data were seen calls this *consistent*. It confirms direction and order of magnitude only: another band, an 8″ pixel that holds both stars and 57% neighbour light, and it does not test the 5σ rule ([`external_check_rw_aur.json`](../submission/evidence/external_check_rw_aur.json), [proposal](EXTERNAL_CHECK_PROPOSAL.md)). ASAS-SN is acknowledged below.
- **4,148 of 4,183** pairs of the three stars are refused, each with its reason code: [CSV](../submission/evidence/refused_pairs.csv), [VOTable](../submission/evidence/refused_pairs.vot).
- **Known asteroids found blind:** in 38 real exposures, (216) Kleopatra (31 detections in 7 visits), (2052) Tamriko (6 visits) and (433) Eros (3 visits) were linked and match JPL Horizons ([`motion_check.json`](../submission/evidence/motion_check.json), [`motion_followup.json`](../submission/evidence/motion_followup.json)). IRSA's Moving Object Search Tool lists 36 Kleopatra images, all among the 38 exposures of our blind search, and 31 of those 36 carry our own measurement ([`irsa_tools_check.json`](../submission/evidence/irsa_tools_check.json)). The other 2 exposures (one exposure on two detectors) are not on IRSA's list: our quality check marked them off_edge, because the asteroid's position is too close to the edge of the detector for our aperture, so we did not measure them. In a separate test in three fresh fields (P7, [`docs/VALIDATION.md`](VALIDATION.md)) Kleopatra, Tamriko and (641) Agnes were recovered. Four different asteroids in all. Which number belongs to which experiment: the blind search over the 38 exposures linked (216) Kleopatra with 31 detections in 7 visits; the P7 test in three fresh fields found Kleopatra again (its counts are in the validation table below); and the in-app example, which reads seven stored Kleopatra frames, finds 7 detections in 3 visits. These are three separate runs, not one count.

## Try it

[Open Judge Mode](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/) (nothing to install), [use the live app](https://evantampa129-hipparchus.hf.space) (a Hugging Face Space on the free cpu-basic hardware), [run it locally](#run-it), or check two of your own exposures with `check_pair(a, b)` ([Reproduce the results](#reproduce-the-results)).

<details>
<summary><b>Try it live (deployed on Hugging Face)</b></summary>

The live app runs as a Docker Space at <https://evantampa129-hipparchus.hf.space> (the Hugging Face [Space page](https://huggingface.co/spaces/evantampa129/hipparchus) shows its build and logs). If the app shows "waking up", wait about a minute; Judge Mode opens at once. It runs on the free cpu-basic hardware, from the configuration in this repository, `deploy/Dockerfile.live`. It serves the built web page and the API in live mode, so a visitor can search a position and have the server read the SPHEREx cutouts from IRSA. The three cases (RW Aur, Barnard's Star, WISE 0855) open at once from the baked image, which holds their 159 stored cutouts (register L-31); any other target still downloads its cutouts (about 7 minutes for a large one) and a live analysis of such a target uses at most 8 epochs (the first and the last are kept; `HIPPARCHUS_LIVE_ANALYSIS_LIMIT`, default 8). The server accepts at most 30 epochs per analysis (`HIPPARCHUS_MAX_EPOCHS=30`), and the stored cases use all of theirs. Because a live run uses 8 epochs, a live run can show fewer valid pairs, and a different verdict, than the published all-epoch result (the page says so when it happens). Before it was deployed we checked the configuration by starting it locally (health check 200, POST refused 405, deployment check without errors); the deployed Space was then tested as a black box (14 anomalies, all corrected; see the live QA report) and re-tested after the fixes (live retest report). We also timed the name search on the deployed Space: it ended in an error after about 13 seconds for three names, which is why the app now checks a stored SIMBAD table first.

What bounds it: outbound host names are limited to IRSA and the catalogue services (`hipparchus/egress.py`; an in-process guard, not a firewall), one global daily allowance of 60 analyses, 100 searches and 1 GiB of downloads, 10 analyses per visitor per hour, 1 analysis at a time, at most 8 epochs per live analysis of a new target (30 is the server ceiling), GET only, and no job API.

```bash
HIPPARCHUS_SPACE_MODE=live deploy/deploy_space.sh --stage /tmp/hipparchus-live   # stage the allowlisted files
docker build -t hipparchus-live /tmp/hipparchus-live                              # optional local check
docker run --rm -p 7860:7860 hipparchus-live                                       # optional local check: see Run it
hf auth login                                                                      # a write token
hf repos create YOUR_NAME/hipparchus --type space --sdk docker --public --exist-ok
hf upload YOUR_NAME/hipparchus /tmp/hipparchus-live . --repo-type space --commit-message "Deploy live demo"
```

The Space's disk is not persistent. The three cases open at once from the baked image; any other target downloads its cutouts again after a restart (about 7 minutes for a large one, capped at 8 epochs). `HIPPARCHUS_PROXY_DECLARED=1` is our attestation that the container is reachable only through the Space's proxy; check that before you rely on the per-visitor limits.

</details>

## Results

The thresholds and the measurement were frozen before the runs. The rule that turns pair results into the word below is a display rule that was changed after results had been seen, so it is not pre-registered.

**One verdict per target** (computed from the stored evidence by [`make_target_verdicts.py`](../backend/scripts/make_target_verdicts.py), written to [`target_verdicts.json`](../submission/evidence/target_verdicts.json)):

| Target | Verdict | Why (numbers) | Evidence |
|---|---|---|---|
| RW Aurigae | **likely changed, not confirmed** (the control star in the same two photos differs by 14% ± 9%, outside the 2.3% central floor the rule checks it against, so a calibration shift cannot be ruled out) | 8 of 1540 pairs pass; 8 of 8 reach 5σ on statistical errors, 7 of 8 with the central calibration floor (2.3%) and 2 of 8 with the conservative floor (10.0%), up to ×2.56 (175σ statistical, 6.1σ conservative). The floor rests on N=6 control ratios and is poorly constrained | [`rw_aur_spherex-d1.json`](../submission/evidence/rw_aur_spherex-d1.json) |
| WISE 0855 | **No clear change** | largest 1.93σ in 27 pairs; too faint to prove it is constant | [`wise0855_spherex-d6.json`](../submission/evidence/wise0855_spherex-d6.json) |
| Barnard's Star | **We can't tell** (refused) | 0 of 58 epochs usable; flagged pixels on the star in all 58 epochs (saturation and related flags) | [`barnard_spherex-d6.json`](../submission/evidence/barnard_spherex-d6.json) |
| Epsilon Indi B | **not measurable** (brightness, stored evidence); a live run shows "Not confirmed" (it passes the central 2.3% floor but not the cautious 10.0% one) | no valid pair in the stored evidence; its motion is in the proper-motion table below (EXPERIMENTAL, not blind). A live run applies the same display rule as for every star: a pair that passes the central 2.3% floor but not the cautious 10.0% one shows "Not confirmed", never "Changed" | [`eps_ind_b_bayes_factor.json`](../submission/evidence/eps_ind_b_bayes_factor.json) |
| R Draconis | **not measurable** | all 4 stored cutouts are unusable (every epoch is saturated or flagged), so it stays an abstention (the other R Draconis counts are explained under "R Draconis against ASAS-SN") | [`forced_photometry_gaia.json`](../submission/evidence/forced_photometry_gaia.json) |

**R Draconis against ASAS-SN (optical context, not a confirmation).** SPHEREx gives no measurement of R Draconis: every stored epoch is saturated or flagged, so the app abstains. The ASAS-SN Sky Patrol V3 g-band light curve (clean matches on 21 SPHEREx dates; star id, counts and dates are in the validation table below and in [`docs/VALIDATION.md`](VALIDATION.md)) shows the star fading by 4.66 mag and then brightening by 2.25 mag. This neither confirms nor contradicts a SPHEREx result, because there is none; ASAS-SN is optical and SPHEREx is 0.75 to 5 µm, so the optical amplitude cannot be turned into an infrared one. Evidence: [`rdra_optical.json`](../submission/evidence/rdra_optical.json) (written by [`make_rdra_optical.py`](../backend/scripts/make_rdra_optical.py)); the app shows the curve under the R Draconis preset. The R Draconis counts (stored cutouts, archive dates, live epochs) are explained once, in the validation table below.

<img src="img/results_at_a_glance.png" width="100%" alt="Table of questions HIPPARCHUS answers, with verdict, key number and evidence file">

**Did it find Planet X?** No, and we do not claim it did. RW Aur is a known variable young binary, so its change is a measurement of the pair, not a discovery.

**Proper motion (ADV-05, EXPERIMENTAL).** [`proper_motion.py`](../backend/scripts/proper_motion.py) fits a Gaussian to each stored cutout, converts the centroid to RA/Dec with that epoch's WCS and fits a straight line in time
(an extra scatter term is added when the epochs disagree more than their errors say). Selection rules were fixed before the fits: amplitude S/N ≥ 5, centroid error ≤ 0.8 px. No data were downloaded.

| Target | Epochs used | Measured (E, N) or total, arcsec/yr | Published | Difference |
|---|---|---|---|---|
| Barnard's Star | 46 of 58 | (−0.63 ± 0.40, +10.28 ± 0.25) | Gaia DR3 (−0.80, +10.36) | 0.4σ, −0.3σ |
| WISE 0855 | 21 of 45 | total 10.2 ± 1.1 | 8.1 ± 0.1 (Luhman 2014, [doi:10.1088/2041-8205/786/2/L18](https://doi.org/10.1088/2041-8205/786/2/L18)) | +2.1 (1.9σ) |
| Epsilon Indi B | 10 of 12 | (+3.65 ± 0.11, −2.78 ± 0.12) | Gaia DR3 (+3.98, −2.47) | −3.1σ, −2.6σ |

![Per-epoch centroids and fitted proper motion for WISE 0855, Barnard's Star and Epsilon Indi B](../report/figures/proper_motion.png)

**With a parallax term (EXPERIMENTAL, new path, the table above is kept as it was).** [`proper_motion_parallax.json`](../submission/evidence/proper_motion_parallax.json) repeats the straight-line fit after removing the yearly parallax shift, with the parallax fixed to a cited value (a window of 180 to 533 days cannot fit it): Barnard's Star 546.98 mas (Gaia DR3 4472832130942575872), Epsilon Indi B 274.84 mas (Gaia DR3 of ε Indi A, the primary at the same distance, because the Gaia row of B has RUWE 4.30), WISE 0855 439.0 ± 2.4 mas (Kirkpatrick et al. 2021, arXiv:2011.11616; Gaia DR3 has no astrometric solution for it). Speeds in arcsec per year, with the catalogue value next to each.

| Target | Without parallax | With parallax | Catalogue | Difference |
|---|---|---|---|---|
| Barnard's Star | 10.30 ± 0.25 | 10.29 ± 0.26, toward north | Gaia DR3 10.39 | −0.4σ |
| Epsilon Indi B | 4.59 ± 0.11 | 4.68 ± 0.11, toward east-south-east | Chen et al. 2022 4.71 (the Gaia row of B, 4.68, is flagged unreliable) | −0.2σ |
| WISE 0855 | 10.17 ± 1.06 | 8.23 ± 1.05, toward west | Kirkpatrick et al. 2021 8.15 | +0.1σ |

So the 1.9σ and 3σ disagreements above come from parallax, not from the motion itself. The app shows the "with parallax" speed first for these targets.

<details>
<summary><b>Proper motion: two methods for ε Indi B, and how to read the errors</b></summary>

*Two different EXPERIMENTAL methods, one object.* The ε Indi B row above is the centroid fit (errors from the epoch scatter). The free fit in [`eps_ind_b_bayes_factor.json`](../submission/evidence/eps_ind_b_bayes_factor.json) (`free_motion_fit_sys1`), a by-product of the cross-identification Bayes script, gives (3.63, −2.79) ± 0.50 arcsec/yr on the same cutouts with a fixed 1 arcsec systematic error per epoch. Its error is about 4.5 times larger and its value differs by only 0.02 arcsec/yr. Neither is independent of the other, neither is blind, and both sit about 0.3 arcsec/yr from Gaia DR3 (3.98, −2.47) in E.

*Read with care.* Barnard's Star has flagged pixels on the star in all 58 epochs (saturation and related flags), so its brightness comparison stays refused; the astrometry uses the unflagged pixels of the wings and its epochs scatter about the line far more than their fit errors allow (reduced χ² of 17 north and 41 east), which is why the quoted error is 0.25 to 0.40 arcsec/yr and not milliarcseconds.
WISE 0855 is faint (21 epochs, a 180-day baseline in two groups): it agrees with the published motion at 1.9σ, which is not a precise test. Epsilon Indi B has only two epoch groups, 533 days apart; its cutouts were centred on the predicted position, so this is not a blind detection (see Known limits).
*Why ε Indi B is 3σ off (EXPERIMENTAL, [`eps_ind_b_systematics.json`](../submission/evidence/eps_ind_b_systematics.json)).* The straight-line fit ignores parallax, and at 3.7 pc the two epoch groups sit at opposite phases of it (about ±0.2 arcsec). Subtracting the parallax from the Gaia DR3 row of ε Indi B itself (270.66 mas, an independent quantity from the proper motion; this earlier check used that row, which has RUWE 4.30, so the later fit above and the app do not use it and use the parallax of ε Indi A, 274.84 mas, instead) from the same 10 centroids moves the fit to (3.93 ± 0.11, −2.55 ± 0.12) arcsec/yr, 0.5σ and 0.7σ from Gaia DR3, with the same 10 epochs; the reduced χ² (7 and 9) is unchanged, so the quoted errors stay too small. A per-detector WCS offset measured from isolated Gaia field stars could be made for only 6 of the 10 wide cutouts (they cover 4 of the 10 epochs) and does not remove the offset: on those 4 epochs the fit stays 2.5σ off in E with it, and with parallax and offsets together it is −1.1σ in E but +2.7σ in N, so the 4-epoch check is mixed and we do not claim it confirms the 10-epoch result. The two-group geometry was checked by a bootstrap within each group and by leaving each exposure out; the parallax-corrected leave-one-out values stay within 1.7σ of Gaia. Nothing was tuned to reproduce Gaia, and the frozen [`proper_motion.json`](../submission/evidence/proper_motion.json) is unchanged.
The injection test redraws noise from each epoch's own variance and flags around a synthetic source with a known motion (zero, and (−4, +6) arcsec/yr), 200 trials per target: the bias is below 0.1 arcsec/yr everywhere (0.05 to 0.1 for WISE 0855, whose scatter is 0.8 to 0.9) and 89 to 96% of trials fall within 2σ. That checks the estimator under the cutouts' formal noise; it does not include the real between-epoch systematics, which the scatter term handles.

</details>

## Why the name Hipparchus?

Hipparchus (190 to 120 BC) discovered precession: at least 1° a century (about 36″ a year, per Ptolemy); now 50.29″ a year (IAU 2006).

Pliny writes that Hipparchus saw a new star (modern historians place it around 134 BC; whether it was a nova or a comet is uncertain). Historians read the story with caution.

Precession shows only on equal terms; HIPPARCHUS likewise first checks that looks match in wavelength.

Sources (also in [`report/story_references.bib`](../report/story_references.bib)):

- [MacTutor History of Mathematics, Hipparchus](https://mathshistory.st-andrews.ac.uk/Biographies/Hipparchus/).
- J. L. Hilton et al., "Report of the International Astronomical Union Division I Working Group on Precession and the Ecliptic", *Celestial Mechanics and Dynamical Astronomy* 94, 351 (2006), [doi:10.1007/s10569-006-0001-2](https://doi.org/10.1007/s10569-006-0001-2): general precession 5028.796195 arcseconds per Julian century (about 50.29 a year).
- Pliny the Elder, *Naturalis Historia* 2.95, Loeb Classical Library, translated by H. Rackham, 1938.
- F. Schironi, "Hipparchus' Star Catalogues", [arXiv:2410.19228](https://arxiv.org/abs/2410.19228) (2024).
- V. Gysembergh, P. J. Williams and E. Zingg, "New Evidence for Hipparchus' Star Catalogue Revealed by Multispectral Imaging", *Journal for the History of Astronomy* 53(4), 383–393 (2022), [doi:10.1177/00218286221128289](https://doi.org/10.1177/00218286221128289).
- Biographical Encyclopedia of Astronomers, "Hipparchus of Nicaea" (the year about 134 BC for the new star), https://mathshistory.st-andrews.ac.uk/BEA/hipparchus_bea.pdf

## How HIPPARCHUS answers the Planet X and SPHEREx challenge

HIPPARCHUS has not found Planet X and does not claim to. It is a checking tool: it says which SPHEREx exposures may be compared, how sure a change is, and where its own limits are. The same table is in the app (below the header, "How HIPPARCHUS answers…").

*The left column is our paraphrase of what the challenge asks, not a quotation. The official text is on the [challenge page](https://www.spaceappschallenge.org/2026/challenges/planet-x-and-spherex/).* The same table is in Judge Mode.

| The challenge asks | What HIPPARCHUS does | Evidence |
|---|---|---|
| **Follow a faint point that moves between visits** | A blind search over 38 real exposures linked three known asteroids (Kleopatra, Tamriko, Eros) and matched JPL Horizons; three fresh fields recovered Kleopatra, Tamriko and Agnes. Motion of a star is measured from its centroids. | [`motion_check.json`](../submission/evidence/motion_check.json) |
| **Know when two images can be compared at all** | The pair check refuses mismatched wavelength, flagged or missing pixels and different detectors, and gives the reason. For RW Aur 8 of 1,540 pairs pass. | [`rw_aur_spherex-d1.json`](../submission/evidence/rw_aur_spherex-d1.json) |
| **Say how sure a change is** | Every change carries its statistical significance and, beside it, a calibration floor measured from control stars. The floor rests on six ratios, so it is poorly constrained. | [`floor_pair_table.json`](../submission/evidence/floor_pair_table.json) One display rule for every target, live and stored: "Changed" only if at least one valid pair passes 5σ with the cautious (10%) floor and the comparison star agrees; "▲ Likely changed" if a pair passes with both floors but its comparison star does not agree; "≈ Not confirmed" if a pair passes with the central floor (2.3%) but not the cautious one; otherwise "No clear change" ([wording of the two cases](DISPLAY_RULE_WORDING.md)). Nothing about the method or the thresholds changes. |
| **Say how faint a source can be and still be seen** | Simulated point sources injected into real cutouts are found a third of the time at 3 times the local flux error and every time from 10 times. There is no calibrated limiting magnitude yet, only limits in flux-error units. | [`injection_recovery_real_cutouts.json`](../submission/evidence/injection_recovery_real_cutouts.json) |
| **Check a result against something independent** | An ASAS-SN check found the same direction in the g band (about ×1.98 from September 2025 to September 2026, the dates of the largest SPHEREx pair, and about ×1.34 from September 2025 to March 2026); two other attempts found no usable rows and are recorded only as attempts, not as results (a ZTF query, because RW Aur saturates ZTF, and the older ASAS-SN client, whose catalogue list came back empty). The ASAS-SN Sky Patrol V3 check is the result. It confirms direction and order of magnitude only. | [`external_check_rw_aur.json`](../submission/evidence/external_check_rw_aur.json) |
| **Let anyone try it and see the refusals** | A web app with coordinates in the link, a field-of-view choice, a trust map of every refused pair, and an offline Judge Mode that reruns the stored evidence. | [`refused_pairs.csv`](../submission/evidence/refused_pairs.csv) |

**Feasibility illustration (EXPERIMENTAL).** Under that table the app has three sliders (distance, time between two exposures, source strength) that show whether a distant body would stay inside the measuring aperture, leave it but stay in the cutout, or leave the cutout. Only inside the aperture can a static pair measure it. It uses only the parallax motion formula of the report figure, the 6.15″ pixel, the stored SIMULATED injection test in flux-error units, and an assumed inverse-fourth-power fall of reflected light. It is not a detection limit and there are no magnitudes ([`feasibility.ts`](../frontend/src/feasibility.ts)).

**Why not? for a whole target.** Under every result the app (and each case in Judge Mode) shows one checklist of every check a claimed change has to survive: quality flags, the wavelength rule, pair compatibility, the same-visit null test, statistical significance, the two calibration floors, the control star and the stored stability run. Each row says PASSED, PARTLY, REFUSED or NOT AVAILABLE, why, and the evidence value next to it. A check that cannot run says NOT AVAILABLE and is never counted as a pass. It only re-reads outputs the analysis already has ([`target_checks.py`](../backend/hipparchus/target_checks.py), served at `/api/analysis/{id}/checks`) and is EXPERIMENTAL like the numbers it shows.

The longer objective-by-objective table is under [How HIPPARCHUS meets the challenge](#how-hipparchus-meets-the-challenge-objective-by-objective), and the limits are in [Known limits](#known-limits).

## How HIPPARCHUS helps the search for Planet X

HIPPARCHUS does not find Planet X and does not claim to. A search for it needs three things, and the table says what the repository already does for each and where it stops. Every number is from a stored evidence file.

| A search needs | What HIPPARCHUS already does | Evidence |
|---|---|---|
| **A moving point followed across epochs** | A blind search over 38 real exposures linked three known asteroids and matched JPL Horizons: (216) Kleopatra (31 detections in 7 visits; 0.15″ and 0.18″ rms), (2052) Tamriko (0.54″, 0.56″) and the fast (433) Eros (≈72″/h; 0.15″, 0.20″). SIMULATED movers at S/N ≥ 7 are recovered in 75–100% of trials. An EXPERIMENTAL centroid proper motion of Barnard's Star, (−0.63 ± 0.40, +10.28 ± 0.25) arcsec/yr, matches Gaia DR3 within 0.4σ, though that star is saturated and its scatter is larger than the fit errors. | [`motion_check.json`](../submission/evidence/motion_check.json), [`motion_followup.json`](../submission/evidence/motion_followup.json), [`proper_motion.json`](../submission/evidence/proper_motion.json) |
| **Faint flux** | Injection-recovery on real ε Indi B cutouts (SIMULATED, 57 injections): a point source is recovered at S/N > 3 about half the time at 3.8 times the local flux error and every time from 10 times. A body 400 to 1000 AU away moves by at most about 0.6 to 1.5 pixels per day (Earth's real parallax plus the body's own orbital motion, the same code as the Planet X tool), so it is fixed within one exposure and travels several pixels between visits. | [`injection_recovery_real_cutouts.json`](../submission/evidence/injection_recovery_real_cutouts.json), [Planet X figure](../report/figures/planet_x_detectability.png) |
| **Comparisons that can be trusted** | The pair check refuses what cannot be compared: 4,148 of 4,183 pairs of the three stars, with a reason code each; for RW Aur 8 of 1,540 pairs pass and show a likely change, not confirmed. | [`refused_pairs.csv`](../submission/evidence/refused_pairs.csv), [`naive_baseline.json`](../submission/evidence/naive_baseline.json) |

**What it adds to a Planet X search.** A candidate moving along parallax tracks would be stacked from epochs that the pair check has already accepted, so incompatible epochs (different wavelength, flagged pixels, saturated star) are not mixed in. We built the stacking as an EXPERIMENTAL shift-and-stack over a velocity grid ([`shift_stack_real.json`](../submission/evidence/shift_stack_real.json), [figure](../report/figures/shift_stack_recovery.png)) and measured it on the stored RW Aur cutouts with SIMULATED movers, and the result is mostly negative:

- **The accepted pairs cannot test the rates.** The 8 accepted RW Aur pairs are 182 to 371 days apart. A body 400 to 1000 AU away, moving by at most 0.6 to 1.5 px/day, has moved a whole 29-pixel cutout width after 19 to 50 days at the earliest (parallax plus orbital motion, the same code as the Planet X tool), so it has left the aperture and the cutout long before the second frame. Only slower sources (tested at 0.005 to 0.04 px/day) can be stacked across an accepted pair: half are recovered at 4.5 single-frame flux errors.
- **Where a stack is possible, it recovers SIMULATED movers.** On two visit windows that the pair check does not accept (11 frames over 2.6 days; 5 frames over 6.1 days) half of the injected movers at 0 to 1.4 px/day are recovered at 3.0 to 4.6 single-frame matched-filter flux errors and 90% at 5.2 to 5.8 (about 4.6 to 7.1 and 8.0 to 8.9 in the aperture units of the injection-recovery table, dividing by the measured ratio 0.65). A single frame alone needs 5.8 in the 5-frame window.
- **The false-alarm level is not controlled on this field.** Noise-only searches never reach the S/N 6 threshold (0 of 304), but real frames with shuffled times do in 100 of 100 searches, in both windows: the best peak is a static residual of RW Aur itself (a bright, variable, extended source) that stacks the same in any order. An exploratory exclusion of a disc around the star (added after seeing this) removes it for the 5-frame window at 6 pixels (0 of 100) but not for the 11-frame window (34 of 100 remain at 8 pixels). A recovery at S/N 6 here is therefore not a detection claim.

**Numbers shown inside the films.** The Kleopatra clip shows 31 detections in 7 visits whose fitted rates agree with JPL Horizons within 0.74σ ([`motion_check.json`](../submission/evidence/motion_check.json)); the Barnard's Star proper-motion clip (EXPERIMENTAL) uses 46 of 58 stored exposures ([`proper_motion.json`](../submission/evidence/proper_motion.json)). Both are listed in [docs/NUMBERS.md](NUMBERS.md), and the Manim tests tie each clip to the same files.

**Two thousand years of proper motion (education only).** A collapsed panel in the name story shows, for Arcturus, Sirius and Aldebaran, the position in Ptolemy's catalogue (epoch 137 AD, errors stated), today's Hipparcos proper motion and the expected motion in between (70, 41 and 6 arcmin), after Halley (E. Halley 1717, "Considerations on the Change of the Latitudes of Some of the Principal Fixt Stars", Philosophical Transactions 30, 736-738; volume for 1717-1719). Sources: Verbunt & van Gent 2012, A&A 544, A31 (CDS J/A+A/544/A31) and van Leeuwen 2007 (Hipparcos, new reduction); rows in [docs/data/](data/ancient_proper_motion_sources.json), computed by `backend/scripts/make_ancient_pm.py`. It is used in no result.

**Planet X sensitivity map (SIMULATED).** The same stored run, laid out as a map of the recovered fraction of injected slow movers over brightness and motion, with the blind spots next to it ([evidence](../submission/evidence/planetx_sensitivity_map.json), built by `backend/scripts/make_planetx_map.py`; also in the app's Science view). Every number in it is SIMULATED. It does **not** claim a brightness or mass limit (no calibrated photometry), a detection probability (false alarms are not controlled), anything about other fields, and no sighting of Planet X.

**In one sentence (SIMULATED, one field).** Fake movers injected into the real RW Aur cutouts at 0.6 to 1.4 pixels per day (the injected rates; a body at about 400 to 1000 AU moves by at most about 0.6 to 1.5 px/day in the corrected parallax model) were recovered in at least half of the 20 injected tracks per cell from 4 to 6 times the single-frame flux error, and in every one of them from 6 to 8 times (the range covers three speeds and two visit windows of 2.65 and 6.11 days). This describes the search code on simulated points; it is not a limit on the real sky, and the false-alarm level is not controlled.

![SIMULATED sensitivity map: recovered fraction of injected slow movers over brightness and motion, and the blind spots](img/planetx_sensitivity_map.webp)


The assumed point-spread function is a 1.2-pixel Gaussian, not the SPHEREx ePSF, and no zero point exists, so none of this is a limiting magnitude.

**The honest current limit.** There is no calibrated zero point, so HIPPARCHUS gives no limiting magnitude for Planet X yet, only a limit in units of the local flux error (see [Known limits](#known-limits)). We tried a second route, Gaia DR3 XP synthetic photometry at 0.75 to 0.90 µm, where 2MASS cannot reach ([`zero_point_gaia_xp.json`](../submission/evidence/zero_point_gaia_xp.json), EXPERIMENTAL): 13 distinct Gaia stars with G ≤ 17 and an XP spectrum lie in the cached cutouts, 1 is isolated under the rule fixed in advance (7 under an exploratory contrast rule), and every usable star–cutout pair was observed at 4.4 to 5.0 µm, outside the XP range, so no star was measured and no per-detector scale, scatter or N exists. For that reason there is no comparison with Linder & Mordasini 2016 or the SPHEREx mission paper in AB magnitudes.

Zero point, third attempt, pre-registered with larger cutouts (EXPERIMENTAL, [evidence](../submission/evidence/zero_point_run.json)): the Gaia band (0.75 to 0.90 µm) is NOT TESTED because no sky region held 40 isolated reference stars (3 regions were needed; 1,404 candidate regions were read and the most stars in one was 28); the 2MASS band (1.15 to 2.30 µm) was tested on 3 fields (2,648 star-exposures at S/N 10 or more) and its verdict is NOT RELIABLE: detector 2: 1,362 star-exposures, median ratio 1.001, scatter 3.7%, checks failed: A3; detector 3: 1,286 star-exposures, median ratio 0.984, scatter 3.9%, checks failed: A3, A5. A1, A2 and A4 passed on both detectors; the pre-registered check A3 (the short and the long half of the wavelength range agree) failed on both, so no zero point is established and no limiting magnitude is given.

<details>
<summary><b>Injection-recovery and the 2MASS zero-point attempt</b></summary>

On real ε Indi B cutouts (SIMULATED, 57 injections) the fraction of point sources recovered at S/N > 3 is 0.14, 0.19, 0.33, 0.77 and 1.00 at 1, 2, 3, 5 and 10 times the local flux error. We give this in flux-error units and not in magnitudes. We tried to cross-calibrate against 2MASS ([`zero_point.json`](../submission/evidence/zero_point.json), EXPERIMENTAL): of 3,612 2MASS sources in the 71 cached cutouts, 269 have clean photometry, 112 are isolated and 18 sit in a usable cutout, but all 18 are at 0.74 to 1.09 µm, outside the 1.15 to 2.30 µm where 2MASS J, H and Ks can be interpolated. So no zero point was derived (Linder & Mordasini 2016, doi:10.1051/0004-6361/201628350; SPHEREx mission paper, doi:10.3847/1538-4357/ae2be2). It would need cutouts of bright isolated stars at 1.2 to 2.3 µm, or a Gaia-based scale at 0.75 to 0.9 µm, neither done. A body 400 to 1000 AU away moves by parallax about 0.6 to 1.4 pixels (6.15″) per day near opposition, which our fixed-position comparison cannot follow. A real limit needs a calibrated zero point and shift-and-stack along trial velocities (not done); HIPPARCHUS would then act as the gate that refuses incompatible epochs before they are stacked.

<img src="../report/figures/planet_x_detectability.png" width="85%" alt="Left: fraction of simulated sources recovered against injected flux in units of the local flux error. Right: parallax motion of a distant body against distance">

*Figure: SIMULATED injection-recovery on real cutouts (left) and the parallax motion of a distant body (right; the
400–1000 AU span is illustrative). Data: [`injection_recovery_real_cutouts.json`](../submission/evidence/injection_recovery_real_cutouts.json); feasibility only.*

Per-channel reliability of the stored epochs: [`report/figures/channel_reliability.png`](../report/figures/channel_reliability.png) (data: [`channel_reliability.json`](../submission/evidence/channel_reliability.json)).

</details>

## Challenge objectives

How each objective of the SPHEREx moving-object challenge is met, where to find it in the app, and the evidence file. "Partly" and "Not done" are stated plainly.

| # | Objective | Status | Where in the app | Evidence |
|---|---|---|---|---|
| R1 | Public web tool, no login | Met | the live app link above | [`reproduce.sh`](../reproduce.sh) |
| R2 | Enter RA and Dec of a patch of sky | Met | Explore home: position boxes (decimal, sexagesimal, h/d/m/s) | [`typedPosition.ts`](../frontend/src/typedPosition.ts) |
| R3 | Series in time order like a little video | Met | Explore: "Play the images" (play, pause, step back and forward, loop, speed; date on every frame; flagged and saturated frames shown and labelled) | [`targetEvidence.ts`](../frontend/src/targetEvidence.ts) |
| R4 | Moving objects easy to spot | Met (EXPERIMENTAL) | image-series card: "Find moving objects in this field" runs the finder validated on known asteroids (Kleopatra, Tamriko and Eros in the blind search; Kleopatra, Tamriko and Agnes in three fresh fields) ([`mover_search.py`](../backend/hipparchus/mover_search.py), a wrapper around [`motion.py`](../backend/hipparchus/motion.py)) on the frames already loaded, draws each track on the player and lists its rate, direction and any match with a known small body (JPL identification service; a match is not a discovery, no match does not make a track new); "Try an example: a known asteroid" (in Explore and Tools) opens seven stored cutouts of (216) Kleopatra, always from the stored files of the server (never a live analysis; if they are missing the button says so and changes nothing), runs the same finder and draws a real track that follows the asteroid against JPL Horizons positions stored with the example ([`mover_example.py`](../backend/hipparchus/mover_example.py)); also Gaia and CatWISE positions at the frame's date, the motion card and the centroid track | [`motion_check.json`](../submission/evidence/motion_check.json), [`proper_motion_parallax.json`](../submission/evidence/proper_motion_parallax.json) |
| R5 | Barnard's Star motion against Gaia | Met | preset Barnard's Star: motion sentence 10.29 ± 0.26 arcsec per year toward the north, Gaia DR3 10.39 | [`proper_motion_parallax.json`](../submission/evidence/proper_motion_parallax.json) |
| R6 | Epsilon Indi B against Gaia or literature | Met (live run) | public preset, fetched live from IRSA; 4.68 ± 0.11 arcsec per year, Chen et al. 2022: 4.71 (Gaia DR3 row flagged unreliable) | same file |
| R7 | WISE 0855-0714 against literature | Met | preset WISE 0855: 8.23 ± 1.05 arcsec per year toward the west, Kirkpatrick et al. 2021: 8.15; the older fit without parallax is kept and labelled | same file |
| R8 | RW Aurigae brightness verdict | Met | preset RW Aurigae: short answer, "likely changed, not confirmed" with the comparison-star check | [`rw_aur_spherex-d1.json`](../submission/evidence/rw_aur_spherex-d1.json) |
| P1 | Say what SPHEREx can and cannot do for a distant Planet X | Met (stated) | first screen of the README and of Judge Mode: "Planet X and SPHEREx: what this tool answers"; the Feasibility panel under the app header | [`planetx_sensitivity_map.json`](../submission/evidence/planetx_sensitivity_map.json) |
| R9 | R Draconis against an independent light curve | Met (stated as no SPHEREx measurement) | public preset, live run; optical light curve card (ASAS-SN) under the result | [`rdra_optical.json`](../submission/evidence/rdra_optical.json) |
| C1 | Add or subtract images from different times | Met | Explore: "Play the images", then the combine panel (sum, mean, difference) | [`api_combine.py`](../backend/hipparchus/api_combine.py) |
| C2 | Gaia (and WISE) positions at each frame's date | Met | two checkboxes under the frame: "Show Gaia DR3 positions" (yellow circles; orange squares for Gaia fast movers) and "Show CatWISE2020 positions" (cyan diamonds; fast movers keep the diamond shape and turn purple, while Gaia fast movers are orange squares), each moved to that frame's date and drawn on flagged frames too; when nothing can be drawn the page says why (loading, failed, none in frame); overlays are capped at 150 sources and the caption says so; very bright or fast stars can be spurious fits in CatWISE; "unavailable" is shown when the archive cannot be reached | [`gaia_frame.py`](../backend/hipparchus/gaia_frame.py), [`catwise_frame.py`](../backend/hipparchus/catwise_frame.py) |
| C3 | Field of view chosen by the user, with a transfer note | Met | Explore and Tools: "Field of view" (slider and box; help lines name the transfer cost, say that the image and answer change only after a new analysis, and recommend the default 3 arcmin because a larger field can reduce the epochs used and change the answer; a note under the result says so) | [`PositionNotice.tsx`](../frontend/src/PositionNotice.tsx) |
| C4 | Coordinates and field in the URL | Met (result restored when it is free) | address bar and "Copy link" (position, detector and field); opening the link restores the result too when it is a stored star or already answered by the server; otherwise it starts the archive search and the analysis waits for a click | [`urlstate.ts`](../frontend/src/urlstate.ts) |
| C5 | Per-detector coadds and spectrum | Met | The co-added spectrum is in the Spectral Explorer tab of Tools (the "Co-added spectrum" button on an Explore result opens that tab); "Co-added image per detector" is in both views: a median image for every detector that has at least two usable epochs, from the epochs the analysis loaded or whose cutouts are already stored here, labelled "Median of N epochs, detector D"; each detector without an image gets a line saying why (too few epochs, or no epochs stored); display only, the epochs differ in wavelength | [`api_combine.py`](../backend/hipparchus/api_combine.py), [`api_explore.py`](../backend/hipparchus/api_explore.py) |
| C6 | One place for data releases | Met | `COLLECTIONS` and `RELEASE_DOI` in [`archive.py`](../backend/hipparchus/archive.py) | [`test_release_config.py`](../backend/tests/test_release_config.py) |
| C7 | Metadata and contamination flags per frame | Met | flag banner on the frame, flag explainer, per-frame release, DOI and checksum | [`api_explore.py`](../backend/hipparchus/api_explore.py) |
| C8 | Public tools (Astropy, Aladin) | Met | sky explorer (Aladin Lite); Astropy in the backend | [`requirements-lock.txt`](../backend/requirements-lock.txt) |
| C9 | Viewer modelled on WiseView, credited | Met | image-series card credit line; credits below | this README, "Tools and services we build on" |
| C10 | Gaia DR3 named | Met | Gaia overlay caption and motion card | credits below |
| C11 | IRSA services and tutorial notebooks cited | Met | data-provenance block at the foot of every result (links to the IRSA SPHEREx tutorial notebooks) and the live-run acknowledgement under the preset; credits below | credits below |
| C12 | Partner data (NEOSSat / CADC) | Met as a metadata list | Explore card "Other archives: NEOSSat (CADC)": button "List NEOSSat observations" shows date, exposure and a CADC link for the three newest observations covering the position, each with a small preview that your browser loads from CADC itself (or the words "preview unavailable"); HIPPARCHUS downloads and stores no NEOSSat image; in Explore and Tools; it lists NEOSSat observations from CADC when the archive answers, and says "unavailable" otherwise | [`neossat.py`](../backend/hipparchus/neossat.py) |

## Pilot use, review and community impact

### How it started

HIPPARCHUS began long before this challenge. Its founder, Evangelos Tampachaniotis, was first introduced to astronomy by Spyros Sverkounos, a physicist with an MSc in astrophysics and his first teacher in the subject. It was Spyros Sverkounos who encouraged him to take part in school science and astronomy competitions in Corinthia, where taking part, and doing well, turned curiosity about the night sky into a lasting passion. That path led to the local amateur astronomy group, and later to computer science studies at the University of Athens and to NASA Space Apps.

HIPPARCHUS brings those threads together: the questions a young observer asks about the sky, the rigour of a scientist checking whether a change is real, and the software skills to make real NASA data answer them. When the tool was ready, the first person Evangelos turned to was the teacher who had started it all. With his expertise in astrophysics and years of experience, Spyros Sverkounos was the natural person to test the tool, point out mistakes and suggest corrections. It was natural, too, to bring the tool back to where the journey started: the first people to use it were the same amateur astronomy group and the same school community in Corinthia, and their informal feedback helped shape the tool; it is not used as evidence for any result in this repository. The aim is simple: to give the next student in Corinthia, and then across Greece, the same spark, with real data from a NASA mission in their hands.

### Why this matters

NASA's SPHEREx mission is mapping the entire sky again and again, and every image is public. In principle, anyone can ask whether a star has changed. In practice, the data arrive as thousands of calibrated files, and turning them into a trustworthy answer takes skills most students, teachers and amateur astronomers have never been taught. HIPPARCHUS closes that gap: type a name or a position, watch the images play like a short film, and get a careful answer that says plainly what the data can and cannot show.

### Who tried the tool

Members of an amateur astronomy group in Corinthia, including Spyros Sverkounos, a physicist with an MSc in astrophysics, together with school students and physics and computer science students of the National and Kapodistrian University of Athens, tried the tool on the preset targets: does the star move, has its brightness changed, and is the change larger than the noise. This was informal use. There is no public record of those sessions, so we do not present them as a pilot study, as an independent reproduction or as evidence. The numbers in this repository come from the scripts and evidence files named next to each of them, and anyone can re-run those scripts.

### Informal feedback from astronomers

Dr Kosmas Gazeas (National and Kapodistrian University of Athens, stellar photometry), Dr Alceste Bonanos (National Observatory of Athens, variable stars) and Prof. Despina Hatzidimitriou (National and Kapodistrian University of Athens, Gaia astrometry) met the team in person, ran the tool themselves and talked through the method behind each answer. This was a conversation, not a formal review: there is no written report and no public record, so it is feedback and not evidence, and no result here depends on it. As the team understood it, they found the results reasonable for the scope of the project and the challenge, saw clear room for improvement, and encouraged taking HIPPARCHUS further.

HIPPARCHUS has also been sent to the Hellenic Astronomical Society, the national society of professional astronomers, and to the Hellenic Astronomical Union, an amateur astronomy society in Athens, for comments, suggestions and possible wider use. Their responses are awaited and will be added here when received.

### Community and education

Our first aim is local. We want to strengthen interest in astronomy, astrophysics and sky observation, and awareness of NASA's SPHEREx mission, in Corinthia, the community the team comes from. HIPPARCHUS has been introduced to physics and computer science teachers at the 1st General Lyceum of Corinth, together with the [classroom guide](classroom.pdf), so that students can work with real space-telescope data rather than textbook examples. In one lesson, students can follow Barnard's Star's measured motion track across the frames, measure how fast it travels, and compare their answer with the Gaia catalogue. They can also learn why a careful scientist says "likely changed, not confirmed" when the evidence is not yet enough.

### What comes next

The next steps are already in motion. Spyros Sverkounos will give a formal presentation of HIPPARCHUS to the whole amateur astronomy group in Corinthia, and the project will be presented in schools across the Corinthian community, both to students and to the amateur astronomers who support astronomy outreach there. The team has also reached out to other astronomy groups across Greece and is awaiting their replies.

The long-term goal is to grow step by step, from one school and one astronomy group in Corinthia to schools, clubs and universities across Greece, so that anyone curious about the sky can use real NASA SPHEREx data to ask, and answer, whether a star has really changed. Each new group brings new users, new questions and new feedback, and that feedback goes straight back into improving the tool, following the feedback we receive.

## Future work

HIPPARCHUS answers the challenge today. Each item below says what we want to add, why, and what it would make possible.

### Science

- **A photometric zero point.**
  *What:* tie the measured brightness of each exposure to a standard magnitude scale, using bright, isolated stars of known brightness.
  *Why:* today a detection limit can only be given in units of the local noise ("five times the noise"), not in magnitudes. The app already shows the star's own AB magnitude (aperture only), computed from the archive's calibration; the zero point is still needed to state a detection limit in magnitudes for faint sources such as Planet X.
  *What it gives:* limits that every astronomer can read and compare, and a real statement for Planet X: "if it were this bright, SPHEREx would have seen it here".

- **Longer image series in live runs.**
  *What:* let a live analysis use every epoch the archive offers for a position, not only a capped number.
  *Why:* the free server limits live runs today, so new targets get fewer epochs than the stored examples.
  *What it gives:* more valid pairs, steadier answers and a fuller image series for every target.

- **A second pre-registered blind test.**
  *What:* run the unchanged method once on targets, a rule and pass criteria that are already written down, with fainter variable stars than in the first round.
  *Why:* the first blind test failed honestly, because too few variables had a usable pair.
  *What it gives:* the strongest kind of evidence that the method works on stars it has never seen, whatever the outcome.
  *Status:* the two pre-registrations are written and committed in the docs folder (the second blind test and its run-once version); the test has not been run and nothing is drawn until the owner approves it. The first blind test stays untouched.

- **Stored results for R Draconis and ε Indi B (dropped).**
  R Draconis and ε Indi B are fetched live from the archive each time and are not stored in the app. We do not plan to store them: the live result is shown as it comes out, including "no measurement" or "can't tell".

### Features

- **Full NEOSSat images (dropped).**
  The full images are not shown and are not planned. The app lists what NEOSSat observed at the position and shows the small raw preview that CADC serves, with the CADC acknowledgement.

- **A phone-first reading pass.**
  *What:* sit with a few users on small screens and watch where they get lost in the result view, then fix the order and wording from what we see.
  *Why:* the result view has grown new sections (reading guide, light curve in magnitudes, downloads), and we have only checked it with automated tests and our own eyes.
  *What it gives:* a result that is easy to read for the people it is meant for, with the changes backed by real observation.

### Community and education

- **A Greek-language interface.**
  *What:* a Greek version of the app and its texts, alongside the English one.
  *Why:* the schools in Corinthia and across Greece work in Greek, and younger students may find English a barrier. The app is English only today.
  *What it gives:* students and teachers can use the tool in their own language.

- **More pilot groups and a structured feedback form.**
  *What:* more schools and astronomy groups using the tool, and a short structured form for their feedback, with the results added to the evidence.
  *Why:* so far the tool has been tried by one school and one astronomy group in Corinthia, and the improvements should follow real use.
  *What it gives:* feedback from more kinds of users, in a form that can be counted and reported, and a tool that improves from it.

- **The responses of the Hellenic Astronomical Society and the Hellenic Astronomical Union.**
  *What:* publish their responses here when they are received, whatever they say.
  *Why:* the tool should be judged by astronomers outside the team, not only by us.
  *What it gives:* an outside view of the method and the tool, with its criticism, next to our own evidence.

## Validation evidence table

Our own measurements of how the app behaves, in plain words, with the sample size beside each. Full cards (question, method, result, why, what it means): [`docs/VALIDATION.md`](VALIDATION.md).

| Check | Result | Sample and limits |
|---|---|---|
| False alarms on quiet controls (P2) | zero "Changed" or "Likely changed" | 10 controls, 36 valid comparisons from only 3 stars; 7 of 10 were refused. A Gaia "not available" variability flag is not proof that a star is constant |
| Recovering an added brightening (P4) | reliable from about +30% (35 of 42 pairs), about half at +20% (24 of 42), almost none below +10% (1 of 42 at +10%, 0 of 42 at +5%) | 42 pairs per amplitude that share five host stars; first valid pair per star: 0, 0, 1, 4, 4, 5 of 5 at the six added levels |
| Same-day variables against optical data (P3) | 3 of 10 gave an answer; the two alerts pointed the opposite way to the optical change | 10 variables, 99 of 99 requested exposures loaded, 46 usable |
| Useful and correct by brightness (P5) | no reliable magnitude range is established; nothing brighter than G 12 gave a valid comparison among the controls (0 of 7) | bins hold 1 to 12 stars; controls and variables had different epoch caps |
| Motion of known asteroids (P7) | Kleopatra (18 detections in 7 visits), Tamriko (13 in 5) and Agnes (17 in 6) recovered in three fresh fields; Eros reproduced separately from stored tracks; unmatched tracks are not called false | three fields; shuffled times (Agnes and Tamriko) gave about as many short unmatched tracks as the real data did; Kleopatra, Eros and 1999 FL31 not shuffled |
| R Draconis against ASAS-SN (R9) | SPHEREx gives no measurement; the optical star faded by 4.66 mag, then brightened by 2.25 mag | 21 of 81 SPHEREx dates have clean optical data. R Draconis numbers: 4 stored cutouts, none usable because every epoch is saturated or flagged; 81 SPHEREx dates in the stored archive listing, 21 of them with clean optical data; 8 epochs in our last live run: that is the app's live quick-look limit, not the number of exposures the archive holds. |

## Known limits

- **A better calibration floor from many field stars is not possible at this cutout size.** We counted the reference stars in each of the 8 valid RW Aur pairs, offline on the stored cutouts: none has 10 or more (at most 2), so the ensemble method of the plan fails its own criterion and was stopped ([`ensemble_star_count.json`](../submission/evidence/ensemble_star_count.json), [plan](ENSEMBLE_PHOTOMETRY_PLAN.md)). The floor stays poorly constrained.
- **RW Aur A and B are unresolved, so the likely brightening cannot be assigned to either star.** They are about 1.49″ apart (from Gaia DR3 positions) and SPHEREx pixels are 6.15″, so both fall in the aperture and a joint PSF fit cannot separate them (report Section 8.1). That RW Aur is a close binary is from [Rodriguez et al. 2018, ApJ 859, 150, DOI 10.3847/1538-4357/aac08f](https://doi.org/10.3847/1538-4357/aac08f); the separation above is from Gaia DR3, not from that paper. The change is a measurement of the pair. RW Aur is also a known variable, so a change between two epochs is expected; what we test is the method, not a discovery.
- **ε Indi B differs from Gaia DR3 by about 3σ** in proper motion in the frozen fit, which ignores parallax. Subtracting the parallax of the Gaia row of B itself (270.66 mas; the later fit and the app use ε Indi A's 274.84 mas because that row has RUWE 4.30) brings it to 0.5σ and 0.7σ ([`eps_ind_b_systematics.json`](../submission/evidence/eps_ind_b_systematics.json), EXPERIMENTAL), but its quoted errors are still probably too small (reduced χ² 7 and 9), it has only two epoch groups, and its cutouts were centred on the predicted position, so it is not a blind detection.
- **Shift-and-stack is not a search.** The in-app panel only shows the stored study. On the stored RW Aur cutouts the stack recovers SIMULATED movers, but the false-alarm rate is not controlled (the static residual of RW Aur), and the pair-check-accepted pairs are too far apart in time to test Planet-X-like rates ([`shift_stack_real.json`](../submission/evidence/shift_stack_real.json), EXPERIMENTAL).
- **No photometric zero point yet.** The 2MASS cross-calibration found no usable star in the 2MASS wavelength range, and the Gaia DR3 XP route (0.75 to 0.90 µm) found none either: the usable stars in the cached cutouts were observed at 4.4 to 5.0 µm. So there is no limiting magnitude for Planet X, only limits in flux-error units. A third, pre-registered run with larger cutouts tested the 2MASS band and is NOT RELIABLE on both detectors (Planet X section above); it does not change this.
- **The live demonstration had faults when we tested it.** A black-box test of the public Space found 14 anomalies, 3 of them high severity. They and their corrective actions are in the [Live QA report (AETHENOVA-TR-2026-03)](../report/hipparchus_live_qa_report.pdf); the fixes are deployed, and a later full audit of the live app found none of these faults.
- **Wide-cutout registration diagnostic (an independent check of the WCS, EXPERIMENTAL).** On the stored wide cutouts only, stars are matched between the two epochs (nearest neighbours on the WCS sky positions, because the pairs are already registered to well under a pixel, instead of triangle matching, which is needed only for a blind start) and a robust RANSAC affine map is fitted. In 7 pairs of 99 × 99 px cutouts, the residual offset beyond the WCS is 0.07–0.22 px (median 0.10 px). That justifies an experimental registration candidate, which we have not implemented. With 7 to 49 matched stars per pair, it is a diagnostic and not a correction.
- **The held-out calibration list is not public.**
- **For developers: six `backend/tests/test_gradio_lab.py` tests fail only in a checkout that has the preset cutouts but not the private survey file.** Those six tests run only when the preset cutouts are in `data/cache` (`needs_cache`). The lab then checks the position against the held-out calibration stars, which it reads from `submission/benchmark/calibration_coverage_v3.json`; that file is git-ignored, so it is absent from a public clone and from the author's machine, and the lab fails closed (`The list of protected positions could not be read, so positions are refused`). In CI there is no cache, so the six tests skip and the other 15 pass or skip. Checked with a clean environment (`env -i`, no `HIPPARCHUS_*` variable set): with the local cache 6 fail, 11 pass, 4 skip; with an empty cache directory 0 fail, 11 pass, 10 skip. The tests are unchanged.

The status of every other result, including what is EXPERIMENTAL or NOT ADOPTED, is in the table under [How we know it works](#how-we-know-it-works) and in [`docs/LIMITATIONS.md`](LIMITATIONS.md).

- **WISE 0855: detection or noise, epoch by epoch.** At the propagated position the source is detected (amplitude S/N at least 5 and centroid within 3.5 pixels) in 21 of 45 stored epochs ([`wise0855_position_check.json`](../submission/evidence/wise0855_position_check.json), EXPERIMENTAL, read from the stored per-epoch fits only). In the other 24 the position is consistent with noise, so an aperture flux there is not a measurement of the object, and "No clear change" for WISE 0855 means "too faint to say", not "constant".
- **Systematics, tested and not tested.** Tested: a colour term (ruled out), the sub-pixel position (ruled out), six pair-quality metrics (none explains the scatter), and the resampling bias (about 1%, measured). Not tested: a seasonal residual of the zodiacal-light model (the pipeline's model is subtracted, nothing more is checked), non-linearity of stars just below the saturation flag (flagged stars are refused, near-flag stars are not examined separately), and how the PSF changes at the edges of the linear variable filters (the ePSF check covers only the 8 RW Aur pairs and is EXPERIMENTAL).
- **Planet X.** SPHEREx data and checks like these could help a search for Planet X, by saying which exposures may be compared and by stacking only epochs that pass. They have not found it, and nothing here is a detection limit in magnitudes.

<!-- live-qa:start -->
## What the live QA found and what we fixed

We tested our own public Space as a black box (report AETHENOVA-TR-2026-03). It found 14 issues: 3 high, 5 medium, 6 low. The comparison logic itself (what may be compared, and the refusal of everything else with a reason) behaved as specified; the faults lay around it. Each fix below is in the repository, covered by an automated test and deployed; a later full audit of the live app found none of these faults. The one partly fixed item says what stays open.

| # | Severity | What the test found | What we changed | Status |
|---|---|---|---|---|
| AN-01 | high | The Candidates tab said its evidence file was missing: the data files were not in the Space image. | The image now ships the candidates file and the evidence registry, and a staging test fails if any file the API reads is missing. | Fixed and deployed; not seen in the later live audit |
| AN-02 | high | Every live run silently used only the first 30 epochs, so the newest data were never measured and live RW Aur gave 3 valid pairs where the stored run has 8. | The cap keeps the first and the last epoch and spreads the rest across visits and releases; presets run on all stored epochs; the page says “n of N epochs used”. | Fixed and deployed; not seen in the later live audit |
| AN-03 | high | The rate limit stopped a visitor after about 2 analyses, counted cached results too, wiped the result on screen and its countdown did not move. | Cached results no longer count, about 10 live analyses per hour are allowed, the result stays on a 429, and the countdown runs. | Fixed and deployed; not seen in the later live audit |
| AN-04 | medium | The robustness table (stored 56-epoch run, ×2.56) sat under a live result (×1.67) with no word on why they differ. | Every table of numbers now names the run it was computed on (id, stored or live, epochs). | Fixed and deployed; not seen in the later live audit |
| AN-05 | medium | “Stable, so the calibration agrees” was said of a 10% control-star offset, and a near non-detection was called “no change”. | A calibration floor measured from the stored control stars is shown beside the statistical significance; the wording for stability and low S/N was corrected. | Fixed and deployed; not seen in the later live audit |
| AN-06 | medium | The same-visit null test ran zero times on all three targets but was presented as a working check. | The page now says “null test not possible, because …” and never counts it as a pass; docs/UI_CHECKS.md lists what each check did. | Fixed and deployed; not seen in the later live audit |
| AN-07 | medium | Deployment and development text was shown to visitors, and two official targets showed no data. | The evidence directory is now set inside the image, so the deployment message no longer appears for the stored targets. | Partly fixed: the file staging is fixed; the stored cutouts of ε Indi B and R Dra are not redistributed, so those two stay without stored data |
| AN-08 | medium | After the name resolver applied Vega’s proper motion, the Analysis form said no proper motion was known. | The resolver’s proper motion is carried over to the Analysis form. | Fixed and deployed; not seen in the later live audit |
| AN-09 | low | The “Read as” line mixed the input degrees with the proper-motion-corrected sexagesimal position. | Both positions are shown and labelled, with their epoch. | Fixed and deployed; not seen in the later live audit |
| AN-10 | low | The preset epoch was written as ~2025.9 in one place and 2026.0 in another. | One preset epoch everywhere. | Fixed and deployed; not seen in the later live audit |
| AN-11 | low | Flux was given in “MJy/sr summed over aperture pixels”, which is not a flux unit, and Analysis had no mJy. | The unit is labelled honestly and an mJy choice was added. | Fixed and deployed; not seen in the later live audit |
| AN-12 | low | Some wavelengths at the star fell outside the detector’s bandpass (0.739 and 1.120 µm). | The edge extrapolation of the wavelength solution was investigated (corrective action AN-08 to AN-12 in the report). | Fixed and deployed; not seen in the later live audit |
| AN-13 | low | Every analysis asked for a motion track that does not exist and got a 404. | The request is skipped when there is no proper-motion evidence. | Fixed and deployed; not seen in the later live audit |
| AN-14 | low | Small interface faults: no progress indicator, preset buttons vanishing, the All-Sky centre not following the form, a wrong word (“below”), saturated cores drawn as black holes. | A progress indicator, kept presets, a centre that follows the form, the corrected wording and masked saturated cores. | Fixed and deployed; not seen in the later live audit |
<!-- live-qa:end -->

## Reproduce the results

[`REPRODUCE.md`](../REPRODUCE.md) maps each group of numbers in this README to its evidence file, the command that writes it and what the command needs (offline, cache or network); a test checks that every file and command it names exists.

```bash
cd backend
python scripts/reproduce_evidence.py     # submission/evidence/*.json
python scripts/reproduce_validation.py   # null test, SIMULATED injection-recovery, evidence graphs
python scripts/reproduce_catalogs.py     # SIMBAD + Gaia DR3 match (needs network)
python scripts/reproduce_robustness.py   # stability fingerprint (~30 s)
python scripts/reproduce_epsf.py         # experimental ePSF check (~12 s)
python scripts/reproduce_wavecal.py      # wavelength audit against CWAVE/CBAND (~70 s)
python scripts/reproduce_compat.py       # pair rule vs spectral overlap, compatibility graph (~5 s)
python scripts/reproduce_pair_check.py   # naive-differencing baseline, refused-pair CSV/VOTable (~5 s)
python scripts/compare_irsa_tools.py    # vs IRSA Source Discovery Tool and MOST (needs network, own venv)
python scripts/reproduce_motion.py       # Kleopatra vs JPL Horizons + SIMULATED movers (~16 min)
python scripts/make_judge_site.py        # docs/index.html (Judge Mode)
cd ../report && ./reproduce_report.sh    # report PDF
cd .. && backend/.venv/bin/python presentation/build_deck.py   # seven-slide deck
```

**API.** The app serves its own interactive API reference at `/api/docs` (on the public demonstration, add `/api/docs` to the app address). [`docs/API.md`](API.md) shows three example calls with real responses from stored data (the target list, the stored result of one star, how to reproduce it); none of them starts a live run. `python scripts/make_api_page.py` rewrites it.

To check your own pair of exposures with the same rule (fields as stored in our evidence files):

```python
from hipparchus.pair_check import check_pair
a = {"wavelength_um": 0.7454, "bandwidth_um": 0.0175, "mjd": 60920.03}   # two RW Aur exposures
b = {"wavelength_um": 0.7390, "bandwidth_um": 0.0170, "mjd": 61107.68}
print(check_pair(a, b)["kind"])   # "comparison", "null_test" (same visit) or "refused", with reasons
```

<details>
<summary><b>More reproduction tools</b></summary>

- `submission/bundles/<case>.zip`: one bundle per published case (RW Aur, Barnard, WISE 0855, Kleopatra) with the
  evidence, every cutout URL and SHA-256, settings and environment. Unzip and run `python tools/bundle.py verify`
  (add `--network` to download the cutouts again and check for archive drift). One-page reports are in
  `submission/bundles/reports/`, notebooks in `notebooks/`. The app serves them at `/reproduce` and `/report/<case>.html`.
- `python scripts/reproduce_motion_followup.py`: Tamriko, Eros and the track vetting (~1 h, needs network).
- `python scripts/reproduce_psfsub.py`, `reproduce_jointpsf.py`: the experimental subtraction and A/B fit.
- `python scripts/run_benchmark.py --online` reruns the 32-object survey benchmark and writes an untracked
  `data/cache/benchmark/results.rerun.json`. Use `--only` to select targets and `--output` for a separate run file.
  `python scripts/benchmark_stats.py` reproduces the published secondary statistics offline from the versioned
  pair measurements in `submission/benchmark/pairs.json` and writes `data/cache/benchmark/stats.rerun.json`.
  These secondary statistics cover the archive-scored stable controls and known variables; the primary results
  also include the development cases scored from published evidence.
- See [benchmark follow-ups](../submission/benchmark/README.md) for native-pixel injections, the independent calibration
  experiment, and the moving-object false-alarm estimator.
- `scripts/reproduce_clean_env.sh [WORKDIR]` builds a fresh virtualenv from `backend/requirements-lock.txt`, runs the
  tests, reruns the offline statistics and the cache-based diagnostics, and compares them with the published files
  value by value. It needs `data/cache`; on one machine it shows the results are deterministic, not that someone else
  can replicate them.
- `visualizations/manim/`: twenty short scenes whose on-screen numbers come from the evidence files (`./render.sh`).

</details>

## Run it

```bash
cd backend && python3 -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"
pytest                                                   # automated tests, on real SPHEREx cutouts
cd ../frontend && npm install && npm run build           # builds frontend/dist
cd ../backend && uvicorn hipparchus.serve:app --port 8080  # app + API on http://localhost:8080
```

The first analysis of a target downloads its cutouts (1–4 minutes); after that it reads from the cache.

Or as one container, the same read-only public demo we tested (rate limits on, POST refused):

```bash
deploy/deploy_space.sh --build                    # stages an allowlist of public files and builds the image
docker run --rm -p 7860:7860 hipparchus-space     # then open http://localhost:7860
```

The live Space is [linked above](https://evantampa129-hipparchus.hf.space); the container above is the read-only variant (no live queries).
We measured the image under a 512 MB limit (Render's and Koyeb's free size): 187 MiB idle, about 350 MiB with two
analyses done, 17 s to start. It fits, but both free tiers sleep when idle and lose the disk, so the first analysis
after a pause downloads everything from IRSA again (about 7 minutes for a large target such as RW Aur; the three cases are baked into the Space image and open at once there). The published results are also on the
Judge Mode page, which answers instantly.

The app has three explorers besides the comparison view: an **All-Sky Explorer** on the official SPHEREx DR1 HiPS
(Aladin Lite, loaded from jsDelivr at runtime), a **Spectral Explorer** that shows the wavelength and flux of every
exposure (never a coadd), and a **native-pixel viewer** for each epoch and pair.

## Check your own target in 5 minutes

Nothing here downloads data or needs an account. Step 1 uses a SYNTHETIC demonstration dataset (generated pixels, not SPHEREx data, not evidence) so you can see the whole journey offline; step 2 applies the real pair rule to your own exposures.

1. **See the journey offline** (about 2 minutes, after the `pip install` and `npm run build` of [Run it](#run-it)):

```bash
cd backend
D=/tmp/hipparchus-demo
python scripts/synthetic_cutouts.py --out $D          # 11 generated cutouts, 0.8 MB, nothing downloaded
python scripts/synthetic_cutouts.py --check $D        # every file matches its recorded hash
HIPPARCHUS_OFFLINE=1 HIPPARCHUS_SYNTHETIC_CUTOUTS=1 HIPPARCHUS_CACHE_DIR=$D/cache \
  HIPPARCHUS_RUNTIME_MANIFEST_DIR=$D/manifests HIPPARCHUS_DEMO_DIR=$D uvicorn hipparchus.serve:app --port 8080
```

   Open the address from "Run it" (the app is served on port 8080 there). The banner says the data are synthetic. Pick a target, look at which exposure pairs are compared and which are refused, and read the reason beside each refusal.

2. **Ask whether two of your own exposures can be compared.** You need, for each exposure, the wavelength at your target's pixel, the channel width and the mid-exposure time (MJD), as in the `*.json` files of [`submission/evidence`](../submission/evidence). The detector is optional.

```python
from hipparchus.pair_check import check_pair
a = {"wavelength_um": 0.7454, "bandwidth_um": 0.0175, "mjd": 60920.03, "detector": "SPHEREx-D1"}
b = {"wavelength_um": 0.7390, "bandwidth_um": 0.0170, "mjd": 61107.68, "detector": "SPHEREx-D1"}
print(check_pair(a, b)["kind"])                          # "comparison": 0.0064 um apart is within half a channel (0.0085 um)
print(check_pair(a, {**b, "wavelength_um": 0.7630})["reasons"])   # refused: the wavelengths differ by more than half a channel
```

3. **Read the answer.** `comparison` means the two exposures may be differenced; `null_test` means they are minutes apart in one visit and only measure the noise; `refused` comes with its reason codes (`wavelength_mismatch`, `different_detector`, flagged pixels). A refusal is not a result about the star: it says the pair cannot show whether the star changed. [Judge Mode](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/#own-target) shows the same journey on the three real stars.

## What we found, in pictures

<details>
<summary><b>Moving objects, and methods tried and not adopted</b></summary>

**Moving objects (validation).** A blind search over 38 real SPHEREx exposures found and linked the known asteroid
(216) Kleopatra across 7 visits. Its positions agree with JPL Horizons, computed as seen from SPHEREx, to 0.15″ and
0.18″ rms, and the fitted rates match within 0.8σ. The same search also linked two more known asteroids: the fainter
(2052) Tamriko (0.54″/0.56″ rms, the field-star floor at that S/N) and the fast near-Earth asteroid (433) Eros
(≈72″/h, 0.15″/0.20″ rms). IRSA's Moving Object Search Tool lists 36 Kleopatra images, all among the 38 exposures of our blind search, and 31 of those 36 carry our own measurement ([`irsa_tools_check.json`](../submission/evidence/irsa_tools_check.json)). SIMULATED movers at S/N ≥ 7 are recovered in 75–100% of trials.

**Tried and not adopted.** PSF-matched and ZOGY image subtraction did not pass the rule we fixed before running them. The published numbers use the direct comparison (report Section 8.1).

</details>

<p>
<img src="img/rw_aur_a.png" width="23%" alt="RW Aur, SPHEREx 2025-09-02">
<img src="img/rw_aur_b.png" width="23%" alt="RW Aur, SPHEREx 2026-09-08">
<img src="img/rw_aur_diff.png" width="23%" alt="Difference image">
<img src="img/rw_aur_z.png" width="23%" alt="Significance map">
</p>

*RW Aur in SPHEREx: two epochs a year apart, their difference and the per-pixel significance. SPHEREx data from
NASA/IPAC IRSA, processed by hipparchus.*

**Barnard's Star: why we refuse.** The app shows why it will not compare the epochs. In every one of the 58
exposures the pipeline flags saturated pixels on the star (red, right).

<p>
<img src="img/ui_barnard_refusal.png" width="68%" alt="The app result for Barnard's Star: no valid comparison, a refusal sentence with the flagged pixels in red on both photos, and the reasons for it">
<img src="img/barnard_epoch.png" width="28%" alt="Barnard's Star in one SPHEREx exposure, flagged pixels in red inside the aperture">
</p>

**WISE 0855−0714: no clear change.** The two epochs, their difference and the significance map. The largest
change in 27 valid pairs is 1.9σ.

<p>
<img src="img/wise0855_a.png" width="23%" alt="WISE 0855, earlier SPHEREx epoch">
<img src="img/wise0855_b.png" width="23%" alt="WISE 0855, later SPHEREx epoch">
<img src="img/wise0855_diff.png" width="23%" alt="WISE 0855 difference image">
<img src="img/wise0855_z.png" width="23%" alt="WISE 0855 significance map">
</p>

**The explorers.** The All-Sky Explorer runs on the official SPHEREx DR1 HiPS. The Spectral Explorer shows the
wavelength and flux of every exposure.

<p>
<img src="img/explorer_sky_desktop.png" width="48%" alt="All-Sky Explorer on the SPHEREx DR1 HiPS">
<img src="img/explorer_spectral_desktop.png" width="48%" alt="Spectral Explorer: per-exposure wavelength and flux">
</p>

*All images are SPHEREx data from NASA/IPAC IRSA, processed by HIPPARCHUS, or screenshots of the app.*

## What was submitted and what came later

The hackathon submission is the public `main` branch as it stood at the hackathon deadline (commit `53515c5` in the public repository's activity log). Everything added after it is an experimental continuation, and that includes the current film, the later tests and most of this page. Commit dates in this repository were set artificially and do not show when work was done; the activity log of the public repository is the record.

## Blind test (pre-registered, real data): it did not pass

We wrote the rule and the pass criteria before drawing any target ([`docs/BLIND_TEST_PREREGISTRATION.md`](BLIND_TEST_PREREGISTRATION.md)), committed the SHA-256 of the 20-target list before downloading anything ([`submission/blind_test/targets.json`](../submission/blind_test/targets.json)), and then ran the unchanged pipeline once ([`blind_test.json`](../submission/evidence/blind_test.json)). This order rests on our local record: the list and the result were first pushed to the public repository together. The targets are 10 Gaia DR3 long-period variables with amplitude of at least 1 mag and 10 unflagged stars of similar brightness. This is not the protected held-out set, and the check against that private list could not be run on the machine that made the draw (`check-private` is provided for the owner).

- **Variables (S1): inconclusive.** Variables with a valid pair that the pipeline flagged: 1 of 1. Variables refused: 9 of 10 (almost all are bright red giants that saturate or have flagged pixels in SPHEREx). The pre-registration needs at least 5 variables with a valid pair, so S1 cannot be judged.
- **Stable stars (S2): not met.** Unflagged stars with a valid pair that the pipeline flagged as changed without a calibration floor: 3 of 5 (the criterion allowed at most 25%). Stable stars refused: 5 of 10.
- **With the calibration floor** (pre-registered secondary analysis, not the pass criterion): stable stars flagged: 0 of 5 at the central floor and also at the conservative floor.
- **Overall: failed, as pre-registered.** The three flagged stable stars have large statistical significance (12 to 24σ) that disappears once the floor is applied, so this is further evidence that the statistical significance alone must not be used as a verdict. The sample is small, the stable controls come from one sky patch, and nothing here changes the frozen thresholds. A second round with fainter variables is written down in pre-registration files but has not been run, and nothing has been drawn for it (see Future work).

## Calibration round (not blind): lessons after the blind test

After the blind test we tested the floor and a new experimental method on data that are not blind ([`docs/METHOD_V2.md`](METHOD_V2.md), [`docs/EXPERIMENTS_DATA.md`](EXPERIMENTS_DATA.md)). The numbers below are REAL SPHEREx data, except the steps, which are SIMULATED. Labels are Gaia DR3 stable stars.

- **The 2.3% central floor holds on 4 other fields.** It was set on RW Aur only. On Gaia-stable stars in 4 other fields it flagged 2 of 85 stars as changed, and it recovered 40 of 43 SIMULATED ×2 steps ([`method_v2_validation.json`](../submission/evidence/method_v2_validation.json)).
- **The new experimental verdict (ensemble-v2.1) does not beat the floor.** It called 2 of 43 stable stars changed and recovered 16 of 43 SIMULATED ×2 steps, and it refused 48 of 91 stars. It stays EXPERIMENTAL and is never the primary verdict.
- **A sensitivity limit.** With 4 to 5 same-wavelength epochs per star, changes below about ×1.5 are not reliably detectable by any of these verdicts: even the best, the central floor, recovered 15 of 43 SIMULATED ×1.5 steps.
- **Deep fields give more epochs, but not a better floor.** Two positions in the SPHEREx deep fields give 12 same-wavelength epochs per star (the four fields above have 4 or 5), but the central floor flagged 5 of 32 stable stars there. The interval overlaps the baseline, so this is "not shown to hold", not a failure ([`deep_field_validation.json`](../submission/evidence/deep_field_validation.json)). One position is crowded (near the Large Magellanic Cloud) and the other left almost no usable stars.
- **RW Aur in Gaia DR4 agrees.** Gaia DR4 flags 2 of 2 bright Gaia sources at RW Aur as variable and classifies both as young stellar objects ([`rw_aur_dr4.json`](../submission/evidence/rw_aur_dr4.json)). DR4 epochs run from 2014 to 2020, before SPHEREx, so this shows that RW Aur is a strongly variable star, not that the SPHEREx change is real.
- **More epochs need a multiplicity correction.** The rule "any pair at 5σ" flags more stable stars when a star has more pairs. On the deep-field stars, random subsets of 3 to 12 epochs (3 to 66 pairs) give a central-floor false-change rate of 5.3 to 15.6 per cent. A Benjamini-Hochberg step at q = 0.05 over each star's pairs flags 28.1 per cent of the same stars with 66 pairs, so at that level it is more liberal than the 5σ rule and is not a correction; the same step at the 5σ tail probability flags 9.4 per cent. Round 2 reports both as secondary verdicts; no threshold changed. The three cases are not affected: RW Aur has 8 valid pairs, Barnard's Star 0 (refused) and WISE 0855 27 ([`multiplicity_by_pairs.json`](../submission/evidence/multiplicity_by_pairs.json)).

A second blind test has written pre-registrations ([`docs/BLIND_TEST_ROUND2_PREREGISTRATION.md`](BLIND_TEST_ROUND2_PREREGISTRATION.md), a draft, and the run-once version [`docs/PREREGISTRATION_BLIND_TEST_FINAL.md`](PREREGISTRATION_BLIND_TEST_FINAL.md)); its target list has been drawn once, but the draw script did not follow the registered control rule (3 controls in one sky patch), so nothing has been downloaded or measured and there is no result ([Deviations](PREREGISTRATION_BLIND_TEST_FINAL.md#deviations)).

## A floor measured on 24 control stars (pre-registered, not blind, EXPERIMENTAL)

The rule that chose the stars ([`docs/CONTROL_STARS_SELECTION_RULE.md`](CONTROL_STARS_SELECTION_RULE.md)) and the method and criteria ([`docs/PREREGISTRATION_CONTROL_FLOOR.md`](PREREGISTRATION_CONTROL_FLOOR.md)) were committed before any cutout was measured, and that version was public before the run. The cutouts had already been downloaded when the method was approved; no flux had been read. All 24 quiet Gaia stars occupy one 1.1° patch in one of 12 cells, so the estimate cannot represent the whole sky; their 720 cutouts (2.9 GB) went through the unchanged pipeline, with no outlier rejection ([`control_floor.json`](../submission/evidence/control_floor.json)).

- **The floor is measurable.** 15 of the 24 stars gave at least 10 valid pairs, 247 pairs in all. The pooled floor is 3.1% (68% interval 3.0% to 3.3%, one-sided 95% upper limit 3.4%).
- **The published 2.3% floor is below that interval.** By the pre-registered rule it is "too low" on this sample. The published verdicts are unchanged because the thresholds were frozen before this run, not because this result was set aside; the measured floor (3.1%, 68% interval 3.0% to 3.3%) is reported as it is, beside the published 2.3%.
- **The stars differ.** The per-star floors of the stars with a floor above 0.1% span a factor of 4.3 (the rule says a factor above 3 means one number for the whole sky is not supported).
- **Limits.** The pairs share epochs, so the interval is optimistic. This run uses the pipeline's own error of the ratio, while the published floor recovered it from stored significances. 9 of the 24 stars gave fewer than 10 pairs and are not in the per-star comparison.

## How we know it works

<details>
<summary><b>The checks (null test, injection-recovery, stability, IRSA tools, held-out benchmark)</b></summary>

- **Null test.** We run the same photometry at blank positions in every valid pair. The significances spread 0.91
  (n = 93; 1 is ideal) and none goes past 3σ.
- **Injection-recovery (SIMULATED).** We add fake stars of known brightness to real images. On empty sky in 100 real
  pairs of stable stars (575 positions per level), 38% are recovered at a formal S/N of 5, 94% at 6 and 99.5% at 7.
  These S/N values are in units of our quoted errors. The grid sits inside small cutouts, so the sky annulus often
  picks up the target or a field star and inflates the error there; on blank sky away from the target the quoted
  error is about right (robust spread 1.12, [`aperture_error_blank_sky.json`](../submission/benchmark/aperture_error_blank_sky.json)).
  The true depth is therefore somewhat better than quoted, by an amount we have not calibrated. The submitted check, on a single pair, gave 44% at S/N 5 and 99% at S/N 7
  (`validation.json`). Fake stars are labelled SIMULATED everywhere and never enter a result
  ([`injection_completeness.json`](../submission/benchmark/injection_completeness.json)).
- **Stability fingerprint.** "RW Aur brightened ×1.5 or more at ≥5σ" (likely, not confirmed) holds in 25/25 checks (robust). "Brighter in
  every pair" holds in 19/25 (sensitive: it fails with a 1.5 px aperture). "WISE 0855 has no ≥5σ change" holds in
  36/36. These are the checks recomputed offline with the **current** control-star floors (2.3% central, 10.0% conservative;
  [`robustness_current_floor.json`](../submission/evidence/robustness_current_floor.json), `python scripts/reproduce_robustness.py --current-floor`).
  The frozen first-submission run ([`robustness.json`](../submission/evidence/robustness.json): 24/24, 18/24, 34/34) used the retired 12.5%
  field-star floor and is kept as a historical record only. The labels are the same. These labels follow a fixed rule; they are not probabilities.
- **Second measurement (experimental).** Fitting the SPHEREx ePSF to the native pixels reproduces all 8 RW Aur ratios
  within 2%. We don't use it for any published number yet.
- **Pair rule checked against the light collected.** Our half-channel rule is the same as asking two exposures to
  share at least half of a channel's response (top-hat model); it gives back exactly the published 8 and 27 pairs, and
  no refused usable pair reaches 70% overlap. A compatibility graph keeps every refused pair with its reason.
- **Same answer as IRSA's own tools.** IRSA's Source Discovery Tool, run unmodified on the same exposures, gives
  RW Aur fluxes within 0.02% of ours (scatter 0.4%) and the same verdict on all 8 pairs. (The Spectrophotometry Tool is web-only; we did not run it.)
- **Control stars** in the same images stay within ×0.86–1.07 while RW Aur likely changes by ×2.5 (not confirmed).
- **Catalogue match.** SIMBAD and Gaia DR3 put all three target positions on the right star.
- **Evidence graph.** Every number links back to its cutout checksum, the archive answer and the dataset DOI. A test
  fails if any link breaks.
- **Held-out benchmark (32 objects, real SPHEREx DR1 and QR3 exposures).** We fixed the object list, the split and the 5σ rule before
  running it, and changed nothing afterwards. On the 15 held-out objects: 3/3 known variables detected, 2/2 asteroids
  recovered, 0/3 faint Y dwarfs flagged, but **2 of 4 stable stars flagged** (5 of 248 pairs, 2.0%; 95% 0–4.1% when
  we resample whole objects). Those false alarms are 6.5–8.7% changes at 5–7σ, the size of the calibration
  systematic the formal errors leave out; with the retired 12.5% field-star floor of the first submission (historical; a conservative choice, not a calibrated value, and not a current value) they vanish, at the cost of one
  variable (secondary check, not the rule). Stable stars show a −1.0% ± 0.2% median offset. No saturated star fell in
  the held-out split; all 5 in the other splits were refused. Details in `submission/benchmark/stats.json` and the
  report.

</details>

**Status of each result.** Reasons come from the evidence files and [`docs/LIMITATIONS.md`](LIMITATIONS.md).

| Result | Status | Reason |
|---|---|---|
| Refusal rules and evidence graph | SUPPORTED | Barnard's Star 58/58 refused; no broken evidence link; unit tests. |
| Aperture photometry and pair rule | SUPPORTED | Null spread 0.91 (n = 93); the rule equals top-hat overlap ≥ 0.5; agrees with IRSA's tools. |
| RW Aur change (×2.56) | Likely, not confirmed | The control star differs by 14% ± 9%, outside the 2.3% central floor the rule checks it against, so a calibration shift cannot be ruled out. Robust in 25/25 checks with the current floors; the 175σ is statistical only; 25.7σ with the central floor (2.3%) and 6.1σ with the conservative floor (10.0%), which rests on N=6 control ratios and is poorly constrained. |
| Known-asteroid linking (3 objects) | SUPPORTED | Matches JPL Horizons; no unknown mover was found. |
| ePSF photometry, Bayes factor, Gaia forced photometry, registration diagnostic | EXPERIMENTAL | Not independently reviewed; shared pixels; no published number depends on them. |
| Injection-recovery, Planet X limit | EXPERIMENTAL | SIMULATED; assumed Gaussian source; limit in flux-error units only. |
| Retired 12.5% field-star floor and floor v2 | NOT CALIBRATED | Too few independent holdout stars; the data do not identify the floor. |
| Magnitude zero point, calibrated probabilities | NOT CALIBRATED | No calibration established, so none is claimed. |
| PSF-matched and ZOGY subtraction, joint A/B fit | NOT ADOPTED | Failed the rule fixed before running. |
| Native-grid photometry, Radon streak flag, set-packing selection | NOT ADOPTED | Failed their acceptance checks (LIMITATIONS rows 1, 5, 7). |

What we did not do: no machine-learning ranking. With three targets and no labelled examples there is nothing to train
or test one on fairly.

## Other sky archives: what is used, and why

SPHEREx is the only source of the measurements. Other archives are context, and their numbers are never compared with SPHEREx fluxes: they observe other wavelengths, at other dates, with other pixel sizes.

| Archive | Decision | What it is used for, and why not more |
|---|---|---|
| WISE / NEOWISE (2010 to 2024) | used as history | One consistency check of the motion of WISE 0855, partly circular and said so ([result](../submission/experiments/neowise_positions/RESULT.md)). Its 3.4 and 4.6 µm bands are not SPHEREx channels. |
| CatWISE2020 | used as an overlay | Catalogue positions at the date of the frame, drawn on the picture. A position, not a detection and not a brightness comparison. |
| SIMBAD | used for names | A name becomes a position. No measurement is taken from it. |
| NEOSSat (CADC) | listed only | Date, exposure, link and the raw preview. The preview is unprocessed, so nothing is measured on it. |
| Pan-STARRS | not used | Visible-light images from 2009 to 2014. Comparing them with 0.75 to 5 µm SPHEREx pixels would need a colour model this tool does not have. |

## What it does

**Observe → Verify → Challenge → Explain.**

1. **Observe.** We search IRSA live for SPHEREx DR1 and QR3 images of a position and download small cutouts. Every
   archive answer and every cutout gets a SHA-256 checksum.
2. **Verify.** For each epoch we remove the zodiacal model, read the wavelength at the star, check 18 flag planes and
   the variance. Two epochs are paired only if they come from the same detector and differ by at most half a channel in
   wavelength. Otherwise we refuse the pair and say why.
3. **Challenge.** We repeat the measurement with other apertures, sky annuli, masks, calibrations and wavelength rules,
   and with each pair left out. A second measurement fits the SPHEREx PSF to the native pixels. It uses the same pixels and
   variances, so it checks the method rather than giving independent evidence.
4. **Explain.** Each result comes with formal and systematic errors, the reasons for any refusal, and an evidence file
   that rebuilds it.

**Also in the app (display only; none of it changes a result).** The result card opens with the verdict in one word and one sentence, with "Why?" and "How sure are we?" folds. A short reading guide and a link to the limitations sit under it, and a stored result has a "Reproduce this result" card with the exact commands. A live run shows its four stages with an honest time left only once the run's own pace means something. The light curve is also drawn in AB magnitudes (brighter up, error bars, the calibration allowance as a band, flagged epochs marked, a table of the same numbers), can be played as sound on request only (never automatically), and the per-epoch photometry downloads as CSV or VOTable. A result can be saved as a picture made in the browser (nothing is uploaded). In Tools mode, an EXPERIMENTAL plot shows the change in magnitude against wavelength; it is a look at the data, not at the cause. The API has an example page with real responses: [`docs/API.md`](API.md).

![HIPPARCHUS pipeline from archive query to cutouts, comparison, challenge tests and evidence JSON](img/pipeline.png)

<details>
<summary id="how-hipparchus-meets-the-challenge-objective-by-objective"><b>How HIPPARCHUS meets the challenge (objective by objective)</b></summary>

Each objective and suggested consideration of the
[*Planet X and SPHEREx* challenge](https://www.spaceappschallenge.org/2026/challenges/planet-x-and-spherex/), where
it lives in the code and the file that shows it working.

| Challenge asks for | In HIPPARCHUS | Evidence |
|---|---|---|
| A public-facing web tool for SPHEREx images | React app with an offline Judge Mode on GitHub Pages | [Judge Mode](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/) |
| Users enter RA and Dec | Position form and `/position`, `/analyze` (`backend/hipparchus/api_position.py`, `api.py`) | [`test_position.py`](../backend/tests/test_position.py) |
| A series of images of the patch, like a little video | Chronological playback of usable epochs, and blink of any valid pair (`frontend/src/App.tsx`, `PixelViewer.tsx`) | [29 s film](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/#film) |
| Test on Barnard's Star, WISE 0855 and RW Aurigae | Full analyses: refused, no clear change, likely change | [`barnard`](../submission/evidence/barnard_spherex-d6.json), [`wise0855`](../submission/evidence/wise0855_spherex-d6.json), [`rw_aur`](../submission/evidence/rw_aur_spherex-d1.json) |
| Test on Epsilon Indi B and R Draconis | v1.0 EXPERIMENTAL checks on 23 cutouts (cross-identification, forced photometry, registration) | [`eps_ind_b_bayes_factor.json`](../submission/evidence/eps_ind_b_bayes_factor.json), [`forced_photometry_gaia.json`](../submission/evidence/forced_photometry_gaia.json) |
| Proper motion from centroids (ADV-05, EXPERIMENTAL) | per-epoch PSF centroids in world coordinates, weighted line fit, injection test, comparison with Gaia DR3 or a DOI-checked paper | [`proper_motion.json`](../submission/evidence/proper_motion.json), [`proper_motion.png`](../report/figures/proper_motion.png) |
| False-colour image of RW Aur (display only) | three stated wavelength ranges of the stored usable epochs, shared stretch, below 2σ shown black | [`false_colour.json`](../submission/evidence/false_colour.json), [`false_colour_rw_aur.png`](../report/figures/false_colour_rw_aur.png) |
| Easy to update with new data releases | Live IRSA SIA search over DR1 and QR3, one list of collections (`archive.py`) | `archive_queries` with checksums in [`rw_aur_spherex-d1.json`](../submission/evidence/rw_aur_spherex-d1.json) |
| Use the 102 bands; add data per detector; spectra on the fly | Per-detector sum and mean, co-added spectrum at the target (`combine_ops.py`, `spectrum_coadd.py`) | per-epoch spectra in [`validation.json`](../submission/evidence/validation.json), Combine tab |
| Add or subtract images taken at different times | Sum, mean, difference and significance maps (`combine_ops.py`) | [`test_api_combine.py`](../backend/tests/test_api_combine.py) |
| Let users choose the field of view | `/fov` limits and the field-of-view control (`fov.py`) | [`test_position.py`](../backend/tests/test_position.py) |
| Overlay data from Gaia or WISE | Aladin Lite with AllWISE, 2MASS and DSS2 context layers; Gaia DR3 cross-match and forced photometry | [`catalog_match.json`](../submission/evidence/catalog_match.json) |
| Coordinates in the URL, embeddable | `?ra=&dec=&fov=&embed=1` (`frontend/src/urlstate.ts`) | [Run it](#run-it) |
| Display metadata such as contamination flags | 18 flag planes per epoch, flag overlays and glossary (`overlays.py`, `/flag-glossary`) | [`refused_pairs.csv`](../submission/evidence/refused_pairs.csv) |
| Use public tools such as Astropy and Aladin | Astropy for FITS, WCS and VOTable; Aladin Lite 3.8.2 in the sky explorer | [`pyproject.toml`](../backend/pyproject.toml) |

</details>

## Who this helps

- **Citizen-science volunteers.** The challenge points to Backyard Worlds, where volunteers look for moving objects in infrared images. Before a volunteer or a project reports a mover or a change in SPHEREx data, the pair check says whether the two exposures can be compared at all, and why not. We have not tested it with that project; this is how it could be used.
- **Students and teachers.** Every step runs on real SPHEREx data and every refusal comes with its reason. Judge Mode, the offline demo and the notebooks rerun the stored evidence with no archive access, and the films and the refused-pair table give ready examples of a result that should not be trusted.
- **SPHEREx researchers** avoid reporting false variability. Of the 1,532 refused RW Aur pairs, 1,480 were refused because the two exposures sampled different wavelengths; compared naively they would have shown instrument differences as brightness changes (143 of 153 clean pairs at 5σ, see The problem). On the cutout pixels of all 4,183 pairs of the three stars, plain differencing gives 3,062 detections at 5σ and 3,054 of them fall on refused pairs. We call those unreliable, not false, since a refused pair cannot show whether the star changed; the pairs share exposures, so they are not independent ([`naive_baseline_pixels.json`](../submission/evidence/naive_baseline_pixels.json)). On faint WISE 0855 plain differencing raises no false alarm, so there the rule changes nothing.
- **Anyone checking their own SPHEREx pairs** can download every refused pair of the three stars with its reason codes ([CSV](../submission/evidence/refused_pairs.csv), [VOTable](../submission/evidence/refused_pairs.vot) for TOPCAT), or call `check_pair(a, b)` on two exposures (see [Reproduce the results](#reproduce-the-results)).
- **Transient and moving-object follow-up teams** learn whether a comparison is valid before spending telescope time on it.
- **Other missions with linear variable filters** could adapt the pair rule (same detector, wavelength within half a channel, clean pixels). We have only tested it on SPHEREx.

## Repository layout

```
backend/       Python: archive search, cutouts, quality checks, comparison, ePSF photometry, tests, scripts
frontend/      React/TypeScript app: timeline, playback, blink, difference and significance maps
docs/          Judge Mode page (GitHub Pages) and its images and media (incl. the Manim web clips)
submission/    evidence files with checksums, reproduction bundles, benchmark manifest, claims registry
notebooks/     reproduction notebooks (offline / online)
visualizations/manim/  scene library: twenty short animations built from the evidence files
report/        research report (LaTeX + PDF), figures, bibliography
presentation/  seven-slide deck (PPTX + PDF) and the script that builds it, screenshots, logos
video/         the 29-second film (MP4 + captions), Remotion source, credits and QC
```

## How it was built

- **Logos.** The HIPPARCHUS symbol (the H with its orbit) is AI-generated and is always shown with a visible "AI-generated" watermark (app, Judge Mode, deck, film end card). The wordmarks are typeset text, not images. The app footer says "Logos are AI-generated." once.
- **Hero.** The top of the page is drawn in CSS and SVG after the AI-generated AETHENOVA banner.
- **AI assistance.** AI tools helped with the logos, the video edit, code, method review and writing. They produced no measurement and did not validate the science; the details are under [Data, credits and AI use](#data-credits-and-ai-use).
- **Pixel flags.** Flagged pixels are drawn in dark red, and in grey on difference maps. Images are shown as measured; a flagged pixel is never turned into a measurement.

## Cite this work

HIPPARCHUS is software by team AETHENOVA (Evangelos Tampachaniotis), MIT licence. [`CITATION.cff`](../CITATION.cff) holds the citation in the format GitHub reads, and [`.zenodo.json`](../.zenodo.json) holds the same details for an archive copy. A DOI will be added here when the archive copy exists; until then, cite the repository address.

## Data, credits and AI use

**Data.** SPHEREx Level-2 spectral images, DR1 (doi:10.26131/IRSA678) and QR3 (doi:10.26131/IRSA662), from the
NASA/IPAC Infrared Science Archive. We find them with IRSA SIA v2 and download 0.05° server-side cutouts. Every archive
answer is kept in `data/manifests/` with its SHA-256; every epoch's observation ID, release, DOI, detector, cutout URL
and cutout SHA-256 is in `submission/evidence/*.json`, and `graph_*.json` links each result back to the DOI (a test
fails if a link breaks). The FITS cutouts stay in a local cache, since anyone can download them again from IRSA; only
three small test fixtures are in the repo. SIMBAD is used to check target positions and JPL Horizons for the asteroid check. Gaia DR3
supplies the parallax and the catalogue proper motion that the motion fit is compared with (queried through the Gaia archive TAP service); where
Gaia has no solution (WISE 0855) or an unreliable one (Epsilon Indi B, RUWE 4.30) the page says so and uses the published value named next to it. Anything synthetic is labelled SIMULATED and never enters a result.

**Tools and services we build on.** The image-series viewer (play, step, blink, difference, add) is modelled on WiseView (Caselden, Westin, Meisner, Kuchner and Colin; ascl:1806.004, https://github.com/backyardworlds/wiseview), the blink viewer of Backyard Worlds: Planet 9; we wrote our own code and use none of theirs. Cutouts and listings come from the IRSA SPHEREx services (SIA v2 for listings and the cutout service), and our use follows the SPHEREx tutorial notebooks of IRSA (https://caltech-ipac.github.io/irsa-tutorials/spherex-intro/ and https://caltech-ipac.github.io/irsa-tutorials/spherex-cutouts/). Epsilon Indi B and R Draconis are fetched live from IRSA when you run them; HIPPARCHUS does not store or redistribute those cutouts. Gaia DR3 (Gaia Collaboration 2023) gives the parallax and proper motion used in the motion fit. CatWISE2020 positions come from the NASA/IPAC Infrared Science Archive and are based on data from WISE and NEOWISE (NASA/JPL-Caltech; Marocco et al. 2021). The NEOSSat list is metadata from the Canadian Astronomy Data Centre (CADC): NEOSSat is operated by the Canadian Space Agency (CSA), and CADC of the National Research Council Canada is funded by the CSA.

**Acknowledgement (NEOSSat, CADC).** Based on data from the NEOSSat satellite, a joint mission of the Canadian Space Agency (CSA) and Defence Research and Development Canada (DRDC), with contributions from Microsat Systems Canada Inc. (MSCI), the University of Calgary, Bishop's University, and the National Research Council of Canada (NRC).

**Acknowledgement (ASAS-SN).** The independent RW Aur check and the R Draconis optical card use light curves from ASAS-SN Sky Patrol V3. ASAS-SN is supported by the Gordon and Betty Moore Foundation through grants GBMF5490 and GBMF10501, by the Alfred P. Sloan Foundation through grants G-2021-14192 and G-2026-79678, and by the U.S. National Science Foundation through grant AST-2407205 and AST-2407206. We cite Shappee et al. (2014, ApJ 788, 48), Kochanek et al. (2017, PASP 129, 104502) and the Sky Patrol V3 paper (in preparation); the photometry rows are not redistributed here.

**Acknowledgement (requested by SPHEREx).** This publication makes use of data products from the Spectro-Photometer for the History of the Universe, Epoch of Reionization and Ices Explorer (SPHEREx), which is a joint project of the Jet Propulsion Laboratory and the California Institute of Technology, and is funded by the National Aeronautics and Space Administration. The canonical SPHEREx papers are Bock et al. (2026), Akeson et al. (2026), Crill et al. (2025) and Korngut et al. (2026); see the bibliography.

**Acknowledgements (other data and software, in each provider's requested wording).** This research has made use of the NASA/IPAC Infrared Science Archive, which is funded by the National Aeronautics and Space Administration and operated by the California Institute of Technology. This research has made use of the SIMBAD database, operated at CDS, Strasbourg, France (Wenger et al. 2000), and of the VizieR catalogue access tool, CDS, Strasbourg, France (doi:10.26093/cds/vizier; Ochsenbein et al. 2000). This work has made use of data from the European Space Agency (ESA) mission Gaia (https://www.cosmos.esa.int/gaia), processed by the Gaia Data Processing and Analysis Consortium (DPAC, https://www.cosmos.esa.int/web/gaia/dpac/consortium); funding for the DPAC has been provided by national institutions, in particular the institutions participating in the Gaia Multilateral Agreement. This publication makes use of data products from the Two Micron All Sky Survey, which is a joint project of the University of Massachusetts and the Infrared Processing and Analysis Center/California Institute of Technology, funded by the National Aeronautics and Space Administration and the National Science Foundation. This research made use of Astropy (http://www.astropy.org), a community-developed core Python package and an ecosystem of tools and resources for astronomy (Astropy Collaboration 2013, 2018, 2022). HIPPARCHUS is an independent student project; it is not a NASA product and is not endorsed by NASA, JPL, Caltech/IPAC, CDS or ESA.

**References.** Full bibliography with DOIs in [`report/HIPPARCHUS_AETHENOVA_REFERENCES.bib`](../report/HIPPARCHUS_AETHENOVA_REFERENCES.bib)
and at the end of the [report](../report/HIPPARCHUS_AETHENOVA_FINAL.pdf).

**Software and assets.** Astropy, NumPy, SciPy, Matplotlib, reproject, PyVO (BSD-3); FastAPI, Uvicorn
(MIT/BSD-3); React, Vite, TypeScript (MIT/Apache-2.0); Aladin Lite 3.8.2 (GPL-3.0, loaded from jsDelivr at
runtime, not bundled) and the SPHEREx DR1 HiPS from IRSA; Manim Community (MIT) for the scenes; python-pptx, qrcode, Pillow (deck); Remotion (video, free licence
for teams of up to 3) and FFmpeg; DejaVu fonts. Per-asset sources for the film are in
[`video/credits.txt`](../video/credits.txt). The full register (what each resource was used for, versions, DOIs and
licences, used versus background) is [`docs/RESOURCES_AND_ATTRIBUTIONS.md`](RESOURCES_AND_ATTRIBUTIONS.md).

### Use of AI

The HIPPARCHUS symbol was generated with Figma AI (Figma's image generation), then cut out and edited. It is shown with a visible "AI-generated" watermark and no other image carries one. A human directed and checked the work. Every science number comes from the pipeline and the stored evidence files, not from AI.

**Credits for AI-generated assets:** the HIPPARCHUS symbol and the raw logo files `docs/img/hipparchus-logo_ai.png` and `docs/img/aethenova-logo_ai.png` (each carries its own burned-in "AI-generated" mark). Nothing else in this repository is an AI-made image.

**AI use.** We used generative AI tools (called Super Intelligence, SI, in the 2026 Space Apps rules, which ask every team to
describe how it used them). The use was as follows:

- **Images.** The HIPPARCHUS symbol is AI-generated and carries a visible "AI-generated" watermark wherever it is shown (favicon under 64 px excepted); the wordmarks are typeset text. The footer credits also say "Logos are AI-generated." once. Each AI image is listed with its hash and review in [`docs/design/AI_ASSETS.json`](design/AI_ASSETS.json). No NASA insignia appears with them.

- **Video.** An AI coding assistant helped write the Remotion code that assembles the film. The footage is real screen
  recordings of the app and real SPHEREx images. Illustration scenes are labelled. The audio is synthesised with
  FFmpeg from sine tones and noise. There is no AI-generated voice, music or video footage.

- **Code.** An AI coding assistant helped write, refactor and comment code, tests and build scripts. It was also
  consulted on specific techniques, for example WCS mapping, Wilson intervals and bootstraps.

- **Science.** AI was used to brainstorm, to weigh methodological alternatives, to review methods and check
  references, and to draft text for the README, report and slides.

**After the submission.** Since the submission at the hackathon deadline, AI coding assistants (Anthropic's Claude and OpenAI's Codex) wrote most of the new code, tests and documents.

AI did not produce any measurement and did not validate the science. Every number comes from running our code on real
SPHEREx images. The validation consists of the automated tests, the null tests, the SIMULATED injection-recovery tests,
the stability checks and the pre-registered benchmark, all run on our machines. An AI review agent also audited the
methods. We treated its findings as suggestions and checked each one by rerunning the code before acting on it. We
reviewed and ran all code before using it, and we are responsible for every claim.

What is finished and what is experimental: [docs/LIMITATIONS.md](LIMITATIONS.md).
Independent work by team AETHENOVA. NASA has not endorsed it, and it uses no NASA logos or insignia.

MIT licence (see `LICENSE`).

## Also said in the longer README before December 2026

**Has this star really changed?** HIPPARCHUS compares real NASA SPHEREx infrared images of the same star taken at different times, and tells you whether the change can be trusted, or why the comparison cannot.

Team **AETHENOVA** · NASA Space Apps Challenge 2026, *Planet X and SPHEREx* - Athens. This is a student project and not a NASA product.

SPHEREx photographs the same patch of sky again and again, each time through a different slice of a changing filter. Subtracting one photo from another therefore often compares two colours, or pixels the pipeline has flagged. HIPPARCHUS takes a position, finds the exposures, and for every pair either measures the difference with its uncertainty or refuses it and says why.

Plain differencing is fooled: it called 143 of 153 clean RW Aur pairs "changed" at 5σ ([evidence](../submission/evidence/naive_baseline.json)). A result is only reported when quality flags, the wavelength rule, pair compatibility, the statistical significance, the calibration floors and a comparison star have all been looked at. A check that cannot run says so.

- **What SPHEREx sees.** Only reflected sunlight from such a body: its own heat peaks far beyond the 5 µm that SPHEREx reaches.

- **Why two photos cannot catch it.** A body at about 400 to 1000 AU moves by at most about 0.6 to 1.5 pixels per day. At the earliest it is outside the 2-pixel measuring aperture after 2 to 4 days, outside a 29-pixel cutout centred on its first position after 10 to 25 days, and has moved a whole cutout width after 19 to 50 days. The accepted pairs are 182 to 371 days apart, and the pair check measures at one fixed position.

- **What the tool does instead.** A search sensitivity map (SIMULATED, [evidence](../submission/evidence/planetx_sensitivity_map.json)); moving-object scripts, not the app's button (it missed Kleopatra), checked on Kleopatra, Tamriko, Eros and Agnes ([evidence](../submission/evidence/motion_check.json), [follow-up](../submission/evidence/motion_followup.json)); and an EXPERIMENTAL shift-and-stack whose false-alarm level is not controlled on the one field tested.

Judge Mode: [the search for Planet X](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/#planetx-answer) · [challenge objectives](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/#objectives).

The [live app](https://evantampa129-hipparchus.hf.space) runs on free hardware ([Space page](https://huggingface.co/spaces/evantampa129/hipparchus)). If the app shows "waking up", wait about a minute; Judge Mode opens at once. The three cases (RW Aur, Barnard's Star, WISE 0855) open at once from the baked image, which holds their stored cutouts; any other target still downloads its cutouts (about 7 minutes for a large one), and a live analysis of such a target uses at most 8 epochs, so it can give a different verdict from the published all-epoch result. The server accepts at most 30 epochs per analysis.

The thresholds and the measurement were frozen before the runs. The rule that turns pair results into one word is a display rule that was changed after results had been seen, so it is not pre-registered.

Motion (EXPERIMENTAL, parallax removed): Barnard's Star 10.29 ± 0.26 arcsec per year (Gaia DR3 10.39), Epsilon Indi B 4.68 ± 0.11 (Chen et al. 2022: 4.71), WISE 0855 8.23 ± 1.05 (Kirkpatrick et al. 2021: 8.15) ([evidence](../submission/evidence/proper_motion_parallax.json)).

An independent ASAS-SN check of RW Aur found the same direction in the g band; it confirms direction and order of magnitude only ([evidence](../submission/evidence/external_check_rw_aur.json)).

- **The first blind test did not pass.** Stable stars flagged without a calibration floor: 3 of 5. Variables with a valid pair: 1 of 10, so that part is inconclusive ([evidence](../submission/evidence/blind_test.json), [Judge Mode](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/#blind-test)).

- **The calibration floor is poorly constrained.** The published 2.3% rests on six control ratios (N=6). Of the 8 valid RW Aur pairs, 8 of 8 reach 5σ on statistical errors, 7 of 8 with the 2.3% floor and 2 of 8 with the conservative 10.0%. A later EXPERIMENTAL, not blind, measurement on 24 stars gave 3.1% (68% interval 3.0% to 3.3%), so 2.3% is too low on that sample. The selection rule was public before any cutout was measured; the cutouts had already been downloaded when the method was approved. All 24 lie in one 1.1° patch, so the interval does not cover the sky ([evidence](../submission/evidence/control_floor.json)).

- **Significance has a ceiling.** It cannot exceed |R − 1| / (f·R): with f = 0.10, ×2 gives at most 5σ, ×½ at most 10σ, so exposure order matters. No verdict changes.

- **RW Aur A and B are unresolved** (about 1.49″ apart, SPHEREx pixels 6.15″), and RW Aur is a known variable. The change is a measurement of the pair, not a discovery.

- **No photometric zero point**, so there is no limiting magnitude, only limits in flux-error units.

- **The second blind test has not been run.** Its list was drawn once, but the draw script did not follow the registered control rule, so nothing has been downloaded or measured ([Judge Mode](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/#blind-test)).

More: [How we can be wrong](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/#wrong). Measurements: [validation evidence](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/#validation).

Evidence: [`submission/evidence`](../submission/evidence). Or use the [live app](https://evantampa129-hipparchus.hf.space). [Check your own target](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/#own-target) and the [classroom worksheet (PDF)](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/classroom.pdf).

**Data.** SPHEREx Level-2 spectral images, DR1 (doi:10.26131/IRSA678) and QR3 (doi:10.26131/IRSA662), from the NASA/IPAC Infrared Science Archive; SIMBAD, Gaia DR3, CatWISE2020, JPL Horizons, ASAS-SN and CADC (NEOSSat) as named below. Each epoch keeps its observation ID, release, DOI and SHA-256; synthetic data is labelled SIMULATED.

**Tools we build on.** The image-series viewer is modelled on WiseView (Caselden, Westin, Meisner, Kuchner and Colin; ascl:1806.004) of Backyard Worlds: Planet 9, with our own code; cutouts and listings come from the IRSA SPHEREx services, following the IRSA SPHEREx tutorial notebooks. Film assets and credits: [`video/credits.txt`](../video/credits.txt).

**Acknowledgement (requested by SPHEREx).** This publication makes use of data products from the Spectro-Photometer for the History of the Universe, Epoch of Reionization and Ices Explorer (SPHEREx), which is a joint project of the Jet Propulsion Laboratory and the California Institute of Technology, and is funded by the National Aeronautics and Space Administration. Canonical papers: Bock et al. (2026), Akeson et al. (2026), Crill et al. (2025), Korngut et al. (2026).

**References.** [`report/HIPPARCHUS_AETHENOVA_REFERENCES.bib`](../report/HIPPARCHUS_AETHENOVA_REFERENCES.bib) and the end of the [report](../report/HIPPARCHUS_AETHENOVA_FINAL.pdf).
