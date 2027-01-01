# HIPPARCHUS · brand rules

**HIPPARCHUS is the product. AETHENOVA is the team that made it.** One dominant brand per screen; AETHENOVA is always secondary.

| Place | HIPPARCHUS | AETHENOVA |
|---|---|---|
| Top bar (desktop) | Mark (H) + wordmark | AETHENOVA name, smaller (11 px high) and dimmer (70 %) |
| Hero (home) | The HIPPARCHUS title only; no logo image | — (the hero art already carries the AETHENOVA look) |
| Footer | — | Text: "Team AETHENOVA · NASA Space Apps Challenge 2026", and the credits line "Logos are AI-generated." |
| Mobile (< 480 px) | Mark in bar | Only in menu and footer |
| Favicon / app icon | Mark | — |
| LaTeX report, slides, films | Title | Logo on cover and closing card |

**Cut-out logos (owner 2026-12-08).** Use only the files in `docs/design/HIPPARCHUS_logos_cutout/logos/` (see its LOGOS.md): the original artwork with the background removed. They sit directly on the page background, never in a box, tile or coloured panel, and need no blend mode. Dark theme: the `*_light` files; light theme: the `*_dark` files. `aethenova_full_on_dark` may only be a faint hero backdrop in the dark theme (not used so far). Never invert.

**Honesty (rule of 2026-12-13, replacing the rule of 2026-12-08).** The SYMBOL (the H with its orbit) is AI-generated and is shown only with a visible "AI-generated" watermark: in the app (`Logos.tsx`), in Judge Mode, on the deck and on the film end card. The only exemption is the favicon under 64 px, where a label cannot be read. The WORDMARKS (HIPPARCHUS, AETHENOVA) are typeset text (Jost 600, SIL OFL; `presentation/make_brand_assets.py`, `docs/design/brand/*.svg`), not AI images. The footer credits still say "Logos are AI-generated." once. Every AI image is listed with its hash and review in `docs/design/AI_ASSETS.json`; `backend/tests/test_ai_watermark.py` enforces all of this. No NASA logos, insignia or "meatball". Keep "Independent project, not endorsed by NASA".

**Spelling.** AETHENOVA everywhere. The older AITHENOVA files stay archived and unused.

**Sources.** `presentation/assets/hipparchus-logo_ai.png`, `presentation/assets/aethenova-logo_ai.png`; the web files are the cut-outs in `frontend/src/assets/logos/` (copied from `docs/design/HIPPARCHUS_logos_cutout/logos/`).

**Type.** Jost (display), Inter (body), JetBrains Mono with tabular numbers (figures, run tags); Latin Modern only under "Aa Paper".
**Colour.** Only from `design/tokens.json`.

**Original artwork stays (owner rule 2026-12-09).** The first-generation logo files (`docs/img/*-logo_ai*.png|webp`, `frontend/src/assets/*_ai*.png|webp`, `video/remotion/public/brand/*_ai.png`) stay in the repository under their original names as the original artwork, same MIT licence. The app, the films and the deck use the cut-out logos; no file listed in `docs/ORIGINAL_FILES.txt` may be renamed, moved or deleted.
