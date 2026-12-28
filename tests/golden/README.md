# HIPPARCHUS
See whether a star really changed, or whether the picture is fooling you.

![RW Aurigae in the app, ×2.56](docs/img/tester/02_rw_aur_result.png)
## [▶ Open the live app](https://evantampa129-hipparchus.hf.space)

HIPPARCHUS compares real NASA SPHEREx images of one star taken at different times, and says whether the change can be trusted, or why not.
The [live app](https://evantampa129-hipparchus.hf.space) ([Space page](https://huggingface.co/spaces/evantampa129/hipparchus)). If the app shows "waking up", wait about a minute; Judge Mode opens at once. The three cases open at once from the baked image; another target downloads its cutouts first (about 7 minutes for a large one), and the server accepts at most 30 epochs per analysis.

Team **AETHENOVA** · NASA Space Apps Challenge 2026, *Planet X and SPHEREx* - Athens.
[Judge Mode](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/) ·
[29-second film](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/#film) ([raw file](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/main/video/hipparchus_demo_30s.mp4?raw=true)) ·
[Research report (PDF)](report/HIPPARCHUS_AETHENOVA_FINAL.pdf) ·
[7-slide presentation](presentation/HIPPARCHUS_AETHENOVA_FINAL.pdf) ·
[Full text](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/main/docs/DETAILS.md)

## Planet X and SPHEREx: what this tool answers

- **What SPHEREx sees.** Only reflected sunlight from such a body: its own heat peaks far beyond the 5 µm that SPHEREx reaches.
- **Why two photos cannot catch it.** A body at about 400 to 1000 AU moves by at most about 0.6 to 1.5 pixels per day. At the earliest it is outside the 2-pixel measuring aperture after 2 to 4 days, outside a 29-pixel cutout centred on its first position after 10 to 25 days, and has moved a whole cutout width after 19 to 50 days. The accepted pairs are 182 to 371 days apart, and the pair check measures at one fixed position.
- **What the tool does instead.** A search sensitivity map (SIMULATED, [evidence](submission/evidence/planetx_sensitivity_map.json)); moving-object scripts, not the app's button (it missed Kleopatra), checked on Kleopatra, Tamriko, Eros and Agnes ([evidence](submission/evidence/motion_check.json), [follow-up](submission/evidence/motion_followup.json)); and an EXPERIMENTAL shift-and-stack whose false-alarm level is not controlled on the one field tested.
- **No Planet X is claimed.**

<h2 id="results-at-a-glance"><a id="at-a-glance"></a>Results at a glance</h2>

Thresholds and measurement were frozen first; the one-word display rule was changed after results were seen, so it is not pre-registered.

| Target | Verdict | Why | Evidence |
|---|---|---|---|
| RW Aurigae | **likely changed, not confirmed** | ×2.56 brighter at 0.76 µm over 371 days; 8 of 1,540 pairs pass; 25.7σ with the 2.3% central floor, 6.1σ with the conservative 10.0% floor; the comparison star differs by 14% ± 9%, only 1.4σ from no change. A calibration shift remains possible | [`rw_aur_spherex-d1.json`](submission/evidence/rw_aur_spherex-d1.json) |
| WISE 0855 | **No clear change** | largest 1.93σ in 27 pairs; too faint to say it is constant | [`wise0855_spherex-d6.json`](submission/evidence/wise0855_spherex-d6.json) |
| Barnard's Star | **We can't tell** (refused) | flagged pixels on the star in all 58 epochs | [`barnard_spherex-d6.json`](submission/evidence/barnard_spherex-d6.json) |

## Reproduce the results

```bash
./reproduce.sh
cd backend && python3 -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]" && pytest
cd ../frontend && npm install && npm run build
cd ../backend && uvicorn hipparchus.serve:app --port 8080
```

Evidence: [`submission/evidence`](submission/evidence); or use the [live app](https://evantampa129-hipparchus.hf.space). [Run our numbers yourself](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/main/docs/REPLICATE.md).

## Known limits

- **The first blind test did not pass.** Stable stars flagged without a calibration floor: 3 of 5. Variables with a valid pair: 1 of 10, so that part is inconclusive ([evidence](submission/evidence/blind_test.json)).
- **The calibration floor is poorly constrained.** 2.3% rests on six control ratios (N=6). Of the 8 valid RW Aur pairs, 8 of 8 reach 5σ on statistical errors, 7 of 8 with the 2.3% floor and 2 of 8 with the conservative 10.0%. A later EXPERIMENTAL, not blind, measurement on 24 stars gave 3.1% (68% interval 3.0% to 3.3%), so 2.3% is too low on that sample. The selection rule was public before any cutout was measured; the cutouts had already been downloaded when the method was approved. All 24 lie in one 1.1° patch ([evidence](submission/evidence/control_floor.json)).
- **RW Aur A and B are unresolved** (about 1.49″ apart, SPHEREx pixels 6.15″), and RW Aur is a known variable. The change is not a discovery.
- **No photometric zero point**, so there is no limiting magnitude.
- **The second blind test has not been run.** Its list was drawn once, not by the registered rule.

## What was submitted and what came later

Later: the sky view shows real SPHEREx images; its code was written mostly by AI after the submission ([details](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/main/docs/SKY_FILM.md)).

The project records reference `53515c5` at the deadline. The submitted URL has not been independently verified. The sky film and later tests are experimental follow-up. Commit dates were set artificially. The order of blind-test steps rests on local records. Item by item: [SUBMISSION.md](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/main/SUBMISSION.md).

## Data, credits and AI use

SPHEREx Level-2 spectral images, DR1 (doi:10.26131/IRSA678) and QR3 (doi:10.26131/IRSA662), from the NASA/IPAC Infrared Science Archive; the viewer is modelled on WiseView (ascl:1806.004). Acknowledgements: [NOTICE](NOTICE). References: [bibliography](report/HIPPARCHUS_AETHENOVA_REFERENCES.bib).

### Use of AI

We used generative AI tools (called Super Intelligence, SI, in the 2026 Space Apps rules). The HIPPARCHUS symbol is AI-generated (Figma AI) and carries a visible "AI-generated" watermark. AI coding assistants helped write the code and the text. **After the submission**, AI coding assistants (Anthropic's Claude and OpenAI's Codex) wrote most of the new code, tests and documents. A human directed and checked the work; every science number is from the pipeline, not from AI. AI did not validate the science; we are responsible for every claim.

Not a NASA product; NASA has not endorsed it, and it uses no NASA logos or insignia. MIT licence (`LICENSE`).
