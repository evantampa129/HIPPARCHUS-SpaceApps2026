**Open the app: https://evantampa129-hipparchus.hf.space**

# Submission: HIPPARCHUS (team AETHENOVA)

Project records reference `53515c5` for 15 November 2026. This page does not independently verify which URL was submitted. The links below show the current files, which continue the project experimentally; the film was re-recorded after the submission. Commit dates were set artificially and do not show when work was done.

NASA Space Apps Challenge 2026, "Planet X and SPHEREx". One line per item a judge needs. HIPPARCHUS is an independent project, not a NASA product. It has not found Planet X.

| Item | Where | Facts |
|---|---|---|
| The app | <https://evantampa129-hipparchus.hf.space> | Live app on Hugging Face Spaces. Check a target, see every result with its refusals, and open the "Why not?" checklist under it. |
| Demo film | [Film in Judge Mode](https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/#film) ([raw file](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/main/video/hipparchus_demo_30s.mp4?raw=true), `video/hipparchus_demo_30s.mp4`) | A 29-second film (measured 29.4 seconds, limit 30). English subtitles are burned into the picture, and also given as [`.srt`](video/hipparchus_aethenova_29s.en.srt) and [`.vtt`](video/hipparchus_aethenova_29s.en.vtt). |
| Slide deck | [`presentation/HIPPARCHUS_AETHENOVA_FINAL.pdf`](presentation/HIPPARCHUS_AETHENOVA_FINAL.pdf) and [`.pptx`](presentation/HIPPARCHUS_AETHENOVA_FINAL.pptx) | 7 slides including the title slide (limit 7), in English. A test counts them. |
| Scientific report | [`report/HIPPARCHUS_AETHENOVA_FINAL.tex`](report/HIPPARCHUS_AETHENOVA_FINAL.tex) and [`.pdf`](report/HIPPARCHUS_AETHENOVA_FINAL.pdf) | The full report. A shorter one is [`report/hipparchus_scientific_report.tex`](report/hipparchus_scientific_report.tex) and [`.pdf`](report/hipparchus_scientific_report.pdf). |
| Judge Mode | <https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/> (source: [`docs/index.html`](docs/index.html)) | Three finished results, every check, the pre-registered blind test with its result, and the evidence one click away. |
| Reproduce | `./reproduce.sh` ([`reproduce.sh`](reproduce.sh), details in [`REPRODUCE.md`](REPRODUCE.md)) | First fetch 166 cutouts (659 MB) with `python backend/scripts/fetch_cutouts.py deploy/cutouts_manifest.json data/cache`. The subsequent run is offline. |
| NASA data used | SPHEREx Level-2 spectral images, DR1 ([doi:10.26131/IRSA678](https://doi.org/10.26131/IRSA678)) and QR3 ([doi:10.26131/IRSA662](https://doi.org/10.26131/IRSA662)), from the NASA/IPAC Infrared Science Archive | Every epoch, release and cutout checksum is in [`submission/evidence/`](submission/evidence/). JPL Horizons is used for the asteroid check only. |
| References (code, text, images, tools, even if open source) | [`docs/RESOURCES_AND_ATTRIBUTIONS.md`](docs/RESOURCES_AND_ATTRIBUTIONS.md), [`report/HIPPARCHUS_AETHENOVA_REFERENCES.bib`](report/HIPPARCHUS_AETHENOVA_REFERENCES.bib), [`video/credits.txt`](video/credits.txt), [`docs/LICENCES.md`](docs/LICENCES.md) | Every external resource, what it was used for, its version and licence. |
| AI-use statement | [README, "AI use"](README.md#data-credits-and-ai-use) and [`docs/design/HIPPARCHUS_logos_cutout/LOGOS.md`](docs/design/HIPPARCHUS_logos_cutout/LOGOS.md) | The HIPPARCHUS symbol is AI-generated and carries a visible "AI-generated" watermark wherever it appears (favicon under 64 px excepted); every AI image is listed in [`docs/design/AI_ASSETS.json`](docs/design/AI_ASSETS.json). The wordmarks are typeset text. AI tools helped with code, review and writing; since the submission at the hackathon deadline, AI coding assistants wrote most of the new code, tests and documents. AI produced no measurement. |
| Numbers behind the claims | [`docs/NUMBERS.md`](docs/NUMBERS.md) | Each number is read from a frozen evidence file; a test fails if a page and the evidence disagree. |
| Honest limits | [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md) | Including the pre-registered blind test that did not pass. |
