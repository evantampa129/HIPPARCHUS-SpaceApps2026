# HIPPARCHUS

## [▶ Open the live app](https://evantampa129-hipparchus.hf.space)

**Has this star really changed?** HIPPARCHUS compares real NASA SPHEREx infrared images of the same star taken at different times, and tells you whether the change can be trusted, or why the comparison cannot.

Team **AETHENOVA** · NASA Space Apps Challenge 2026, *Planet X and SPHEREx* - Athens. This is a student project and not a NASA product.

[Judge Mode](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/) ·
[Watch the 29-second film](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/#film) ([raw file](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/main/video/hipparchus_demo_30s.mp4?raw=true)) ·
[Research report (PDF)](report/HIPPARCHUS_AETHENOVA_FINAL.pdf) ·
[7-slide presentation](presentation/HIPPARCHUS_AETHENOVA_FINAL.pdf)

![The RW Aurigae result in the app: a split view of two exposures, ×2.56, with its sentence and its limits](docs/img/tester/02_rw_aur_result.png)

## What it does

SPHEREx photographs the same patch of sky again and again, each time through a different slice of a changing filter. Subtracting one photo from another therefore often compares two colours, or pixels the pipeline has flagged. HIPPARCHUS takes a position, finds the exposures, and for every pair either measures the difference with its uncertainty or refuses it and says why.

## Why the checks matter

Plain differencing is fooled: it called 143 of 153 clean RW Aur pairs "changed" at 5σ ([evidence](submission/evidence/naive_baseline.json)). A result is only reported when quality flags, the wavelength rule, pair compatibility, the statistical significance, the calibration floors and a comparison star have all been looked at. A check that cannot run says so.

## Planet X and SPHEREx: what this tool answers

- **What SPHEREx sees.** Only reflected sunlight from such a body: its own heat peaks far beyond the 5 µm that SPHEREx reaches.
- **Why two photos cannot catch it.** A body at about 400 to 1000 AU moves by at most about 0.6 to 1.5 pixels per day. At the earliest it is outside the 2-pixel measuring aperture after 2 to 4 days, outside a 29-pixel cutout centred on its first position after 10 to 25 days, and has moved a whole cutout width after 19 to 50 days. The accepted pairs are 182 to 371 days apart, and the pair check measures at one fixed position.
- **What the tool does instead.** A search sensitivity map (SIMULATED, [evidence](submission/evidence/planetx_sensitivity_map.json)); moving-object scripts, not the app's button (it missed Kleopatra), checked on Kleopatra, Tamriko, Eros and Agnes ([evidence](submission/evidence/motion_check.json), [follow-up](submission/evidence/motion_followup.json)); and an EXPERIMENTAL shift-and-stack whose false-alarm level is not controlled on the one field tested.
- **No Planet X is claimed.**

Judge Mode: [the search for Planet X](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/#planetx-answer) · [challenge objectives](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/#objectives).

## The live app

The [live app](https://evantampa129-hipparchus.hf.space) runs on free hardware ([Space page](https://huggingface.co/spaces/evantampa129/hipparchus)). If the app shows "waking up", wait about a minute; Judge Mode opens at once. The three cases (RW Aur, Barnard's Star, WISE 0855) open at once from the baked image, which holds their stored cutouts; any other target still downloads its cutouts (about 7 minutes for a large one), and a live analysis of such a target uses at most 8 epochs, so it can give a different verdict from the published all-epoch result. The server accepts at most 30 epochs per analysis.

<h2 id="results-at-a-glance"><a id="at-a-glance"></a>Results at a glance</h2>

The thresholds and the measurement were frozen before the runs. The rule that turns pair results into one word is a display rule that was changed after results had been seen, so it is not pre-registered.

| Target | Verdict | Why | Evidence |
|---|---|---|---|
| RW Aurigae | **likely changed, not confirmed** | ×2.56 brighter at 0.76 µm over 371 days; 8 of 1,540 pairs pass; 25.7σ with the 2.3% central floor, 6.1σ with the conservative 10.0% floor; the comparison star differs by 14% ± 9%, only 1.4σ from no change. A calibration shift remains possible | [`rw_aur_spherex-d1.json`](submission/evidence/rw_aur_spherex-d1.json) |
| WISE 0855 | **No clear change** | largest 1.93σ in 27 pairs; too faint to say it is constant | [`wise0855_spherex-d6.json`](submission/evidence/wise0855_spherex-d6.json) |
| Barnard's Star | **We can't tell** (refused) | flagged pixels on the star in all 58 epochs | [`barnard_spherex-d6.json`](submission/evidence/barnard_spherex-d6.json) |
| Epsilon Indi B, R Draconis | **not measurable** (stored evidence) | no valid brightness pair | [`target_verdicts.json`](submission/evidence/target_verdicts.json) |

Motion (EXPERIMENTAL, parallax removed): Barnard's Star 10.29 ± 0.26 arcsec per year (Gaia DR3 10.39), Epsilon Indi B 4.68 ± 0.11 (Chen et al. 2022: 4.71), WISE 0855 8.23 ± 1.05 (Kirkpatrick et al. 2021: 8.15) ([evidence](submission/evidence/proper_motion_parallax.json)).

An independent ASAS-SN check of RW Aur found the same direction in the g band; it confirms direction and order of magnitude only ([evidence](submission/evidence/external_check_rw_aur.json)).

## Known limits

- **The first blind test did not pass.** Stable stars flagged without a calibration floor: 3 of 5. Variables with a valid pair: 1 of 10, so that part is inconclusive ([evidence](submission/evidence/blind_test.json), [Judge Mode](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/#blind-test)).
- **The calibration floor is poorly constrained.** The published 2.3% rests on six control ratios (N=6). Of the 8 valid RW Aur pairs, 8 of 8 reach 5σ on statistical errors, 7 of 8 with the 2.3% floor and 2 of 8 with the conservative 10.0%. A later EXPERIMENTAL, not blind, measurement on 24 stars gave 3.1% (68% interval 3.0% to 3.3%), so 2.3% is too low on that sample. The selection rule was public before any cutout was measured; the cutouts had already been downloaded when the method was approved. All 24 lie in one 1.1° patch, so the interval does not cover the sky ([evidence](submission/evidence/control_floor.json)).
- **Significance has a ceiling.** It cannot exceed |R − 1| / (f·R): with f = 0.10, ×2 gives at most 5σ, ×½ at most 10σ, so exposure order matters. No verdict changes.
- **RW Aur A and B are unresolved** (about 1.49″ apart, SPHEREx pixels 6.15″), and RW Aur is a known variable. The change is a measurement of the pair, not a discovery.
- **No photometric zero point**, so there is no limiting magnitude, only limits in flux-error units.
- **The second blind test has not been run.** Its list was drawn once, but the draw script did not follow the registered control rule, so nothing has been downloaded or measured ([Judge Mode](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/#blind-test)).

More: [How we can be wrong](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/#wrong). Measurements: [validation evidence](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/#validation).

## Reproduce the results

```bash
./reproduce.sh                                   # offline, on the stored cutouts
cd backend && python3 -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]" && pytest
cd ../frontend && npm install && npm run build
cd ../backend && uvicorn hipparchus.serve:app --port 8080
```

Evidence: [`submission/evidence`](submission/evidence). Or use the [live app](https://evantampa129-hipparchus.hf.space). [Check your own target](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/#own-target) and the [classroom worksheet (PDF)](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/classroom.pdf).

## What was submitted and what came later

Later: the sky view shows real SPHEREx images; its code was written mostly by AI after the submission ([details](docs/SKY_FILM.md)).

The project records reference `53515c5` at the deadline. The submitted URL has not been independently verified. The sky film and later tests are experimental follow-up. Commit dates were set artificially. The order of blind-test steps rests on local records. Item by item: [SUBMISSION.md](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/main/SUBMISSION.md).

## Data, credits and AI use

**Data.** SPHEREx Level-2 spectral images, DR1 (doi:10.26131/IRSA678) and QR3 (doi:10.26131/IRSA662), from the NASA/IPAC Infrared Science Archive; SIMBAD, Gaia DR3, CatWISE2020, JPL Horizons, ASAS-SN and CADC (NEOSSat) as named below. Each epoch keeps its observation ID, release, DOI and SHA-256; synthetic data is labelled SIMULATED.

**Tools we build on.** The image-series viewer is modelled on WiseView (Caselden, Westin, Meisner, Kuchner and Colin; ascl:1806.004) of Backyard Worlds: Planet 9, with our own code; cutouts and listings come from the IRSA SPHEREx services, following the IRSA SPHEREx tutorial notebooks. Film assets and credits: [`video/credits.txt`](video/credits.txt).

**Acknowledgement (NEOSSat, CADC).** Based on data from the NEOSSat satellite, a joint mission of the Canadian Space Agency (CSA) and Defence Research and Development Canada (DRDC), with contributions from Microsat Systems Canada Inc. (MSCI), the University of Calgary, Bishop's University, and the National Research Council of Canada (NRC).

**Acknowledgement (ASAS-SN).** The independent RW Aur check and the R Draconis optical card use light curves from ASAS-SN Sky Patrol V3. ASAS-SN is supported by the Gordon and Betty Moore Foundation through grants GBMF5490 and GBMF10501, by the Alfred P. Sloan Foundation through grants G-2021-14192 and G-2026-79678, and by the U.S. National Science Foundation through grant AST-2407205 and AST-2407206. We cite Shappee et al. (2014, ApJ 788, 48), Kochanek et al. (2017, PASP 129, 104502) and the Sky Patrol V3 paper (in preparation); the photometry rows are not redistributed here.

**Acknowledgement (requested by SPHEREx).** This publication makes use of data products from the Spectro-Photometer for the History of the Universe, Epoch of Reionization and Ices Explorer (SPHEREx), which is a joint project of the Jet Propulsion Laboratory and the California Institute of Technology, and is funded by the National Aeronautics and Space Administration. Canonical papers: Bock et al. (2026), Akeson et al. (2026), Crill et al. (2025), Korngut et al. (2026).

**Acknowledgements (other data and software, in each provider's requested wording).** This research has made use of the NASA/IPAC Infrared Science Archive, which is funded by the National Aeronautics and Space Administration and operated by the California Institute of Technology. This research has made use of the SIMBAD database, operated at CDS, Strasbourg, France (Wenger et al. 2000), and of the VizieR catalogue access tool, CDS, Strasbourg, France (doi:10.26093/cds/vizier; Ochsenbein et al. 2000). This work has made use of data from the European Space Agency (ESA) mission Gaia (https://www.cosmos.esa.int/gaia), processed by the Gaia Data Processing and Analysis Consortium (DPAC, https://www.cosmos.esa.int/web/gaia/dpac/consortium); funding for the DPAC has been provided by national institutions, in particular the institutions participating in the Gaia Multilateral Agreement. This publication makes use of data products from the Two Micron All Sky Survey, which is a joint project of the University of Massachusetts and the Infrared Processing and Analysis Center/California Institute of Technology, funded by the National Aeronautics and Space Administration and the National Science Foundation. This research made use of Astropy (http://www.astropy.org), a community-developed core Python package and an ecosystem of tools and resources for astronomy (Astropy Collaboration 2013, 2018, 2022). HIPPARCHUS is an independent student project; it is not a NASA product and is not endorsed by NASA, JPL, Caltech/IPAC, CDS or ESA.

**References.** [`report/HIPPARCHUS_AETHENOVA_REFERENCES.bib`](report/HIPPARCHUS_AETHENOVA_REFERENCES.bib) and the end of the [report](report/HIPPARCHUS_AETHENOVA_FINAL.pdf).

### Use of AI

The HIPPARCHUS symbol was generated with Figma AI (Figma's image generation), then cut out and edited. It is shown with a visible "AI-generated" watermark and no other image carries one. A human directed and checked the work. Every science number comes from the pipeline and the stored evidence files, not from AI.

**AI use.** We used generative AI tools (called Super Intelligence, SI, in the 2026 Space Apps rules, which ask every team to
describe how it used them). The use was as follows:

- **Images.** The HIPPARCHUS symbol is AI-generated and carries a visible "AI-generated" watermark wherever it is shown (favicon under 64 px excepted); the wordmarks are typeset text. The footer credits also say "Logos are AI-generated." once. Each AI image is listed with its hash and review in [`docs/design/AI_ASSETS.json`](docs/design/AI_ASSETS.json). No NASA insignia appears with them.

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

Independent work by team AETHENOVA. NASA has not endorsed it, and it uses no NASA logos or insignia.

MIT licence (see `LICENSE`).
