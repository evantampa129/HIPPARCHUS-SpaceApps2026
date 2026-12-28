# Resources and attributions

Checked on 23 Nov 2026; the 2MASS, Cohen, Luhman, Linder & Mordasini and SPHEREx mission paper entries were added on 5 Dec 2026 (their DOIs resolve in Crossref, a read-only query). The machine-readable version of this list is
[`submission/resources.json`](../submission/resources.json). Each service and software URL below returned HTTP 200 on
that date. Publisher DOIs (AAS, A&A, Nature, IOP and others) answer automated checkers with 403; they resolved through
doi.org when we checked the titles earlier the same day. The Space Apps FAQ timed out on the second check.

We use the label "used" only when a resource fed a number, a figure or the software. "Background" means we read it but no
result depends on it.

## Data (used)

| Resource | Purpose in HIPPARCHUS | Reference | Attribution |
|---|---|---|---|
| SPHEREx DR1 Spectral Images | Every measured result, the 32-object benchmark and the follow-up | [doi:10.26131/IRSA678](https://doi.org/10.26131/IRSA678) | "This work is based on data from SPHEREx, a NASA mission, obtained from the NASA/IPAC Infrared Science Archive, which is funded by NASA and operated by the California Institute of Technology." |
| SPHEREx Quick Release QR3 Spectral Images | Searched together with DR1; each epoch records its release | [doi:10.26131/IRSA662](https://doi.org/10.26131/IRSA662) | as above |
| SPHEREx DR1 HiPS | Background sky in the All-Sky Explorer only. No measurement uses it. | [IRSA SPHEREx](https://irsa.ipac.caltech.edu/Missions/spherex.html) | as above |
| 2MASS, AllWISE and DSS2 HiPS (via IRSA and CDS) | Optional context layers in the All-Sky Explorer, labelled "not SPHEREx". No measurement uses them. | [IRSA HiPS list](https://irsa.ipac.caltech.edu/data/hips/list) | 2MASS: UMass/IPAC-Caltech, NASA and NSF; AllWISE: UCLA and JPL/Caltech, NASA; DSS2: STScI, based on photographic data from the Palomar and UK Schmidt telescopes |
| SPHEREx calibration products (spectral WCS, `spx_cal-swcs-v5-2026-191`) | Wavelength at the star (CWAVE/WCS check) | [IRSA SPHEREx docs](https://irsa.ipac.caltech.edu/data/SPHEREx/docs/) | as above; file SHA-256s are in `submission/evidence/wavecal_check.json` |

## Services (used)

| Service | Purpose | Reference |
|---|---|---|
| IRSA SIA v2 and cutout service | Archive search and 0.05° cutouts; each answer is stored with its SHA-256 | <https://irsa.ipac.caltech.edu/> |
| IRSA Moving Object Search Tool | Independent check of the Kleopatra image list | <https://irsa.ipac.caltech.edu/applications/MOST/> |
| JPL Horizons API | Ephemerides of Kleopatra, Tamriko and Eros as seen from SPHEREx, used for validation only | <https://ssd.jpl.nasa.gov/horizons/> |
| SIMBAD (CfA mirror) | Target identification and positions | <https://simbad.cfa.harvard.edu/simbad/>, Wenger et al. 2000, [doi:10.1051/aas:2000332](https://doi.org/10.1051/aas:2000332) |
| Gaia DR3 via VizieR (CfA mirror) | Positions and proper motions for the target match, and the published motions that the centroid proper motions of Barnard's Star and Epsilon Indi B are compared with | <https://www.cosmos.esa.int/web/gaia/dr3>, [doi:10.1051/0004-6361/202243940](https://doi.org/10.1051/0004-6361/202243940) |
| Gaia archive TAP service (DR3 tables, read-only queries) | Star selection, isolation checks and the stable-star labels for the blind test and the method-v2 calibration fields | <https://gea.esac.esa.int/tap-server/tap>, Gaia Collaboration et al. 2016, [doi:10.1051/0004-6361/201629272](https://doi.org/10.1051/0004-6361/201629272) |
| Gaia DR4 (released 2 December 2026; read-only queries of the Gaia archive TAP service) | Calibration-data re-labelling and the round-2 target selection, described in `docs/BLIND_TEST_ROUND2_PREREGISTRATION.md`. Nothing from DR4 is in the repository evidence until a section of that file says so | <https://www.cosmos.esa.int/web/gaia/data-release-4>, citation instructions <https://gea.esac.esa.int/archive/documentation/GDR4/Miscellaneous/sec_credit_and_citation_instructions/>; release paper: Gaia Collaboration, Brown, A. G. A., Vallenari, A., et al. 2026, "Gaia Data Release 4. Content and Properties", [arXiv:2612.06191](https://arxiv.org/abs/2612.06191); data DOI 10.17876/gaia/dr.4 |
| 2MASS Point Source Catalog via the IRSA TAP service (read-only cone queries, run on 5 Dec 2026) | The star list of the zero-point attempt (`submission/evidence/zero_point_2mass_stars.json`) | <https://irsa.ipac.caltech.edu/Missions/2mass.html>, Skrutskie et al. 2006, [doi:10.1086/498708](https://doi.org/10.1086/498708) |
| Cohen, Wheaton & Megeath 2003, absolute calibration of 2MASS | The zero-magnitude flux densities (1594, 1024 and 666.7 Jy) used to turn 2MASS magnitudes into expected flux | [doi:10.1086/376474](https://doi.org/10.1086/376474) |
| Luhman 2014, WISE 0855−0714 | The published proper motion (8.1 ± 0.1 arcsec/yr) that the WISE 0855 centroid motion is compared with | [doi:10.1088/2041-8205/786/2/L18](https://doi.org/10.1088/2041-8205/786/2/L18) |

We queried SIMBAD on the CfA mirror because CDS Strasbourg was offline on 15 Nov 2026.

## Documentation and methods (used)

| Reference | What we took from it |
|---|---|
| SPHEREx Explanatory Supplement ([PDF](https://irsa.ipac.caltech.edu/data/SPHEREx/docs/SPHEREx_Expsupp_QR.pdf)) | Flag planes, CWAVE/CBAND, the zodiacal model; implemented in the quality checks |
| Hui et al. 2026, *Spectral Response of SPHEREx*, [doi:10.3847/1538-4365/ae522c](https://doi.org/10.3847/1538-4365/ae522c) | Channel response shape behind the half-channel pair rule |
| Zackay, Ofek & Gal-Yam 2016, [doi:10.3847/0004-637X/830/1/27](https://doi.org/10.3847/0004-637X/830/1/27) | The experimental ZOGY subtraction, which we did not adopt |

## Software (used)

| Package | Version | Purpose | Licence | Citation |
|---|---|---|---|---|
| [Astropy](https://www.astropy.org/) | 8.0.2 | FITS, WCS, units, time | BSD-3-Clause | [doi:10.3847/1538-4357/ac7c74](https://doi.org/10.3847/1538-4357/ac7c74) and earlier papers |
| [NumPy](https://numpy.org/) | 2.5.4 | Arrays | BSD-3-Clause | [doi:10.1038/s41586-020-2649-2](https://doi.org/10.1038/s41586-020-2649-2) |
| [SciPy](https://scipy.org/) | 1.18.1 | Fitting, statistics | BSD-3-Clause | [doi:10.1038/s41592-019-0686-2](https://doi.org/10.1038/s41592-019-0686-2) |
| [Matplotlib](https://matplotlib.org/) | 3.11.2 | Report figures | Matplotlib licence | [doi:10.1109/MCSE.2007.55](https://doi.org/10.1109/MCSE.2007.55) |
| [reproject](https://reproject.readthedocs.io/) | 0.21.0 | Bilinear reprojection | BSD-3-Clause | — |
| [PyVO](https://pyvo.readthedocs.io/) | 1.10.0 | IVOA queries | BSD-3-Clause | — |
| [FastAPI](https://fastapi.tiangolo.com/) / Uvicorn | 0.163.1 / 0.54.0 | Backend API | MIT / BSD-3-Clause | — |
| [React](https://react.dev/) / Vite / TypeScript | 18.3.1 / 5.4.11 / 5.6.3 | Frontend | MIT / MIT / Apache-2.0 | — |
| [Aladin Lite](https://aladin.cds.unistra.fr/AladinLite/) | 3.8.2 | Sky map; loaded at runtime from jsDelivr, not bundled | GPL-3.0 | Boch & Fernique 2014 |
| [python-pptx](https://python-pptx.readthedocs.io/) | 1.0.2 | Builds the slide deck | MIT | — |
| [Manim Community](https://www.manim.community/) | 0.22.1 | Data-driven explainer clips in the film | MIT | — |
| [Remotion](https://www.remotion.dev/license) | 4.0.543 | Film composition | Remotion licence (free for teams of up to 3) | — |
| [Inter](https://rsms.me/inter/) font | 4.x | Film typography (`video/remotion/public/fonts/`) | SIL OFL 1.1 (`OFL.txt` next to the fonts) | — |
| [Jost](https://github.com/indestructible-type/Jost) font (via `@fontsource/jost` 5.3.1) | 5.3.1 | Hero title and tagline of the app and Judge Mode (`design/fonts/`, `frontend/src/assets/fonts/`, `docs/fonts/`; latin 400 and 600, WOFF2) | SIL OFL 1.1 (`Jost-OFL.txt` next to the fonts) | — |
| [FFmpeg](https://ffmpeg.org/legal.html) | 6.1.1 (Ubuntu build) | Ambient audio, encoding checks | LGPL/GPL | — |

The versions come from `backend/.venv`, `visualizations/manim/requirements.txt` and the `package.json` files.

## Images

- All SPHEREx imagery in the README, the report, the slides and the film comes from our own cutouts of public IRSA data.
- The HIPPARCHUS symbol is AI-generated and is shown with a visible "AI-generated" watermark; the wordmarks are typeset text in Jost (SIL Open Font Licence). The footer credits also say "Logos are AI-generated." once.
- We use no NASA insignia or NASA-owned artwork. We follow the [NASA media guidelines](https://www.nasa.gov/nasa-brand-center/images-and-media/) and state that the project is not endorsed by NASA.

## Background literature (not used for any result)

- Doré et al. 2014, SPHEREx mission concept (arXiv:1412.4872).
- Rodriguez et al. 2013, RW Aur dimming, [doi:10.1088/0004-6256/146/5/112](https://doi.org/10.1088/0004-6256/146/5/112).
- Linder & Mordasini 2016, evolution and magnitudes of candidate Planet Nine, [doi:10.1051/0004-6361/201628350](https://doi.org/10.1051/0004-6361/201628350). We cite it as the reason a magnitude conversion would need a zero point; no number of ours depends on it.
- Bock et al. 2026, the SPHEREx mission paper, [doi:10.3847/1538-4357/ae2be2](https://doi.org/10.3847/1538-4357/ae2be2). Cited for the survey depth; no number of ours depends on it.
- Batygin & Brown 2016, the Planet Nine hypothesis, [doi:10.3847/0004-6256/151/2/22](https://doi.org/10.3847/0004-6256/151/2/22). HIPPARCHUS does not test it.
- Trujillo & Sheppard 2014, [doi:10.1038/nature13156](https://doi.org/10.1038/nature13156).
- Padmanabhan et al. 2008, ubercalibration, [doi:10.1086/524677](https://doi.org/10.1086/524677). Future work.
- Duev et al. 2019 and Mahabal et al. 2019, machine-learning real-bogus classification. We chose not to use ML.
- Bates et al. 2023, conformal outlier tests, [doi:10.1214/22-AOS2244](https://doi.org/10.1214/22-AOS2244). Future work.

## Competition rules

- The [Space Apps participant FAQ](https://www.spaceappschallenge.org/resources/participant-faqs/) asks every team to describe how it used AI ("Super Intelligence").
- Our description is the "AI use" section of the README and the "Use of AI tools" section of the report.

- Rodriguez, J. E., Loomis, R., Cabrit, S., et al. 2018, "Multiple Stellar Fly-Bys Sculpting the Circumstellar Architecture in RW Aurigae", ApJ 859, 150, DOI 10.3847/1538-4357/aac08f, arXiv:1804.09190. Cited for RW Aur being a binary; the separation of about 1.5 arcsec is from Gaia DR3 positions; the abstract was checked on arXiv on 7 December 2026. No data from the paper are used.

### Gaia acknowledgement (wording requested by ESA for Gaia DR4, checked 13 Dec 2026)

This work has made use of data from the European Space Agency (ESA) mission Gaia (<https://www.cosmos.esa.int/gaia>), processed by the Gaia Data Processing and Analysis Consortium (DPAC, <https://www.cosmos.esa.int/web/gaia/dpac/consortium>). Funding for the DPAC has been provided by national institutions, in particular the institutions participating in the Gaia Multilateral Agreement.

ESA asks users of Gaia DR4 to cite the Gaia mission paper (Gaia Collaboration et al. 2016) and the DR4 release paper (Gaia Collaboration et al. 2026), and to credit "ESA/Gaia/DPAC". The Gaia data are open and free to use under that condition. The release date, 2 December 2026, is the date on ESA's Gaia DR4 page (<https://www.cosmos.esa.int/web/gaia/data-release-4>).

**Gaia DR4 DOI (re-checked 14 Dec 2026; the DOI page was in maintenance on 13 Dec).** `https://doi.org/10.17876/gaia/dr.4` now resolves (HTTP 200) to the Gaia@AIP DR4 metadata page (<https://gaia.aip.de/metadata/gaiadr4/>), which lists a DOI per table, for example `10.17876/gaia/dr.4/1` for `gaiadr4.gaia_source`. ESA's own DR4 pages (checked the same day) do not print a DOI. The release paper is cited by its arXiv number, arXiv:2612.06191. The data DOI is recorded here as `10.17876/gaia/dr.4`, resolved but not stated by ESA.

## NEOSSat, CatWISE and catalogue papers
- NEOSSat observation lists and previews come from the Canadian Astronomy Data Centre (CADC). Based on data from the NEOSSat satellite, a joint mission of the Canadian Space Agency (CSA) and Defence Research and Development Canada (DRDC), with contributions from Microsat Systems Canada Inc. (MSCI), the University of Calgary, Bishop's University, and the National Research Council of Canada (NRC).
- CatWISE2020 positions: Marocco, F., et al. 2021, ApJS 253, 8, [doi:10.3847/1538-4365/abd805](https://doi.org/10.3847/1538-4365/abd805).
- Kirkpatrick, J. D., et al. 2021, ApJS 253, 7, [doi:10.3847/1538-4365/abd107](https://doi.org/10.3847/1538-4365/abd107).
- Chen, M., et al. 2022, AJ 163, 288, [doi:10.3847/1538-3881/ac66d2](https://doi.org/10.3847/1538-3881/ac66d2).

## RW Aur external check (ASAS-SN Sky Patrol V3; ZTF tried)
The independent direction check uses public ASAS-SN Sky Patrol V3 photometry of RW Aur (retrieved 2026-12-07; `submission/evidence/external_check_rw_aur.json`); please acknowledge the ASAS-SN project (Shappee et al. 2014, ApJ 788, 48; Kochanek et al. 2017, PASP 129, 104502). ZTF data served by NASA/IPAC IRSA was also queried on 2026-12-15 (Bellm et al. 2019, PASP 131, 018002) and has no usable RW Aur rows because the star saturates it; that attempt is recorded in `submission/evidence/rw_aur_external_check.json`, whose first version (2026-12-15, 'no overlapping data') was corrected the same day.

## "What does this mean?" references (checked 2026-12-16)
Each paper's DOI was looked up in Crossref and its abstract was read (arXiv); the panel on each stored case repeats only what the abstract says. No data from these papers are used. (The Bozhinova DOI page refuses automated requests with HTTP 403 but Crossref and arXiv:1609.05667 confirm it.)
- Bozhinova, I., Scholz, A., Costigan, G., Lux, O., et al. 2016, "The disappearing act: a dusty wind eclipsing RW Aur", MNRAS 463, DOI 10.1093/mnras/stw2327, arXiv:1609.05667. Used for: two deep dimmings, and variation on time scales as short as hours.
- Choi, J., McCarthy, C., Marcy, G. W., Howard, A. W., et al. 2013, "Precise Doppler Monitoring of Barnard's Star", ApJ 764, 131, DOI 10.1088/0004-637X/764/2/131, arXiv:1208.2273. Used for: second nearest star system, planet limits and the refuted older claims.
- Basant, R., Luque, R., Bean, J. L., et al. 2025, "Four sub-Earth planets orbiting Barnard's Star from MAROON-X and ESPRESSO", ApJ Letters, DOI 10.3847/2041-8213/adb8d5, arXiv:2503.08095. Used for: four planets smaller than Earth were later confirmed around Barnard's Star.
- Luhman, K. L. 2014, "Discovery of a ~250 K Brown Dwarf at 2 pc from the Sun", ApJ 786, L18, DOI 10.1088/2041-8205/786/2/L18, arXiv:1404.6501. Used for: coldest known brown dwarf, very high proper motion.
- Nymeyer, S., et al. 2011, "Spitzer Secondary Eclipses of WASP-18b", ApJ 742, 35, DOI 10.1088/0004-637X/742/1/35, arXiv:1005.1017. Used only in `submission/experiments/fainter_stars/results.md` (eclipse depths 0.30 to 0.41%).

## Constellation figures (not added)
No constellation stick figure was added: the line data we could reach (d3-celestial, whose code is BSD-3-Clause) states no licence for the line data itself, so nothing was copied.

## Full acknowledgements

**Acknowledgement (NEOSSat, CADC).** Based on data from the NEOSSat satellite, a joint mission of the Canadian Space Agency (CSA) and Defence Research and Development Canada (DRDC), with contributions from Microsat Systems Canada Inc. (MSCI), the University of Calgary, Bishop's University, and the National Research Council of Canada (NRC).

**Acknowledgement (ASAS-SN).** The independent RW Aur check and the R Draconis optical card use light curves from ASAS-SN Sky Patrol V3. ASAS-SN is supported by the Gordon and Betty Moore Foundation through grants GBMF5490 and GBMF10501, by the Alfred P. Sloan Foundation through grants G-2021-14192 and G-2026-79678, and by the U.S. National Science Foundation through grant AST-2407205 and AST-2407206. We cite Shappee et al. (2014, ApJ 788, 48), Kochanek et al. (2017, PASP 129, 104502) and the Sky Patrol V3 paper (forthcoming). The photometry rows are not redistributed here.

**Acknowledgement (requested by SPHEREx).** This publication makes use of data products from the Spectro-Photometer for the History of the Universe, Epoch of Reionization and Ices Explorer (SPHEREx), which is a joint project of the Jet Propulsion Laboratory and the California Institute of Technology, and is funded by the National Aeronautics and Space Administration. Canonical papers: Bock et al. (2026), Akeson et al. (2026), Crill et al. (2025), Korngut et al. (2026).

**Acknowledgements (other data and software, in each provider's requested wording).** This research has made use of the NASA/IPAC Infrared Science Archive, which is funded by the National Aeronautics and Space Administration and operated by the California Institute of Technology. This research has made use of the SIMBAD database, operated at CDS, Strasbourg, France (Wenger et al. 2000), and of the VizieR catalogue access tool, CDS, Strasbourg, France (doi:10.26093/cds/vizier; Ochsenbein et al. 2000). This work has made use of data from the European Space Agency (ESA) mission Gaia (https://www.cosmos.esa.int/gaia), processed by the Gaia Data Processing and Analysis Consortium (DPAC, https://www.cosmos.esa.int/web/gaia/dpac/consortium); funding for the DPAC has been provided by national institutions, in particular the institutions participating in the Gaia Multilateral Agreement. This publication makes use of data products from the Two Micron All Sky Survey, which is a joint project of the University of Massachusetts and the Infrared Processing and Analysis Center/California Institute of Technology, funded by the National Aeronautics and Space Administration and the National Science Foundation. This research made use of Astropy (http://www.astropy.org), a community-developed core Python package and an ecosystem of tools and resources for astronomy (Astropy Collaboration 2013, 2018, 2022). HIPPARCHUS is an independent student project; it is not a NASA product and is not endorsed by NASA, JPL, Caltech/IPAC, CDS or ESA.
