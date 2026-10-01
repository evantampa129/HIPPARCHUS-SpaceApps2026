# Licence report

What the project ships or loads, under which licence, and what is not settled. Checked 2026-12-09 from the files in this repository and the installed package metadata.

| Part | Licence | Notes |
|---|---|---|
| HIPPARCHUS code, docs, evidence files | MIT (`LICENSE`, copyright 2026 AETHENOVA) | |
| Fonts shipped in the app and Judge Mode: Jost (400, 600), JetBrains Mono (400) | SIL Open Font License 1.1 | Licence texts: `docs/fonts/Jost-OFL.txt`, `docs/fonts/JetBrainsMono-OFL.txt` (same files in `frontend/src/assets/fonts/`). Subset WOFF2 files, unmodified glyphs. |
| Latin Modern Roman (only under "Aa Paper") | GUST Font License (LPPL-like) | `docs/fonts/GUST-FONT-LICENSE.TXT`. |
| Inter (film typography only; not in the app) | SIL OFL 1.1 | Listed in `docs/RESOURCES_AND_ATTRIBUTIONS.md`. |
| **Logos** (`frontend/src/assets/logos/`, `docs/img/logos/`, `docs/design/HIPPARCHUS_logos_cutout/`) | **AI-generated; released under the same MIT licence as the repository (owner decision, 2026-12-09)** | Disclosed once in the footer credits ("Logos are AI-generated."), in the README AI-use section, the report and the portal texts. No NASA insignia or wordmark is used. |
| **Ancient catalogue rows** (`docs/data/ancient_proper_motion_sources.json`) | Three rows of Verbunt & van Gent 2012 (CDS J/A+A/544/A31) and three of van Leeuwen 2007 (Hipparcos new reduction, I/311), copied as text on 2026-12-09 (owner approval, education only) | Shown only in the collapsed education panel with citations; used in no result. |
| JavaScript dependencies shipped in the build: React, React DOM, scheduler, loose-envify, js-tokens | MIT | Read from each package's `package.json`. Development tools (Vite, TypeScript, Playwright-core, Lighthouse) are not shipped. |
| Python dependencies (installed set): 37 MIT, about 30 BSD (2/3-clause), 5 Apache-2.0, 2 MPL-2.0, 1 PSF | permissive | Two exceptions, both from the Manim film tooling and not shipped in the Space: pycairo (LGPL-2.1 or MPL-1.1) and pyglet (BSD-style, metadata blank). The package itself reports no licence field in its metadata. |
| Aladin Lite 3.8.2 (sky map viewer) | GPL-3.0 | Loaded from jsDelivr at run time, not bundled or modified; named in the README. |
| SPHEREx data (IRSA), Gaia, SIMBAD/VizieR, 2MASS, JPL Horizons | Each provider's data policy | Used as read-only inputs; acknowledgements in the provider's requested wording are in the README (SPHEREx, ASAS-SN) and `docs/RESOURCES_AND_ATTRIBUTIONS.md`. Cutouts are not redistributed (local cache only). |
| SPHEREx data DOIs | DR1 10.26131/IRSA678, QR3 10.26131/IRSA662 | Both resolve and carry the titles the README gives. |

## Open points for the owner

1. The README carries the standard acknowledgement sentences of IRSA, SIMBAD, VizieR, Gaia, 2MASS and Astropy next to the SPHEREx and ASAS-SN ones, checked against the providers' standard acknowledgement texts on 2026-12-09. In that check the IRSA sentence matched the provider's page (irsa.ipac.caltech.edu/ack.html) word for word; the Astropy sentence is the project's full recommended sentence as set by the owner (the page's own snippet begins "This work made use of Astropy"); the SIMBAD and VizieR pages could not be read from the checking machine, so those two were not compared again.
2. Aladin Lite is GPL-3.0 and loaded from a CDN: fine as a separate script, but a full source offer would be needed if it were ever bundled.

The original first-generation logo files (kept at their original paths as the original artwork, see docs/design/BRAND.md) are AI-generated and released under the same MIT licence as the repository.

## Redistribution register

| ID | Item | Decision | Notes |
|---|---|---|---|
| L-31 | The 159 stored SPHEREx cutouts of the three preset targets (RW Aurigae 56, Barnard's Star 58, WISE 0855 45), baked into the Space image | **Approved by the owner, 2026-12-09** | Small cutouts of public SPHEREx DR1/QR3 data from NASA/IPAC IRSA, credited as on every page ("SPHEREx / NASA/IPAC IRSA"). Baked only at staging with `HIPPARCHUS_BAKE_CACHE_DIR=data/cache deploy/deploy_space.sh`; every file is checked against the SHA-256 in `deploy/cutouts_manifest.json`. The cutouts are not committed to git. **Terms (owner decision, 2026-12-10):** IRSA public data are CC0, with acknowledgement of IRSA and the mission expected (source: https://irsa.ipac.caltech.edu/data_use_terms.html, checked 2026-12-10). The baked cutouts carry the SPHEREx and IRSA acknowledgements: staging writes `deploy/CUTOUTS_ACKNOWLEDGEMENTS.txt` next to them as `data/baked/ACKNOWLEDGEMENTS.txt` (and so into the image's cutout folder), and the credit line stays on every page. |
