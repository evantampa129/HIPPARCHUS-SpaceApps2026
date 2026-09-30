# Operating the public Space: one page

For the owner. Everything here is a check or a command that exists in this repository; nothing needs a tool that is not already used.

## Limits the server applies (so you know what a "busy" message means)

| Limit | Value | Where set |
|---|---|---|
| Live analyses per visitor | 10 per hour | `HIPPARCHUS_RATE_ANALYZE=10/3600` in `deploy/Dockerfile.live` |
| Archive searches per visitor | 20 per 10 minutes | `HIPPARCHUS_RATE_SEARCH=20/600` |
| Analyses running at once | 1 for the whole server | `HIPPARCHUS_MAX_ANALYSES=1` |
| Epochs per live analysis | 30 | `HIPPARCHUS_MAX_EPOCHS=30` |
| Shared daily budget, all visitors | 60 analyses, 100 searches, 1024 MB of cutouts, per UTC day; resets at 00:00 UTC | `HIPPARCHUS_LIVE_MAX_*` |
| The three stored targets (RW Aurigae, Barnard's Star, WISE 0855) | never charged, served from stored files | `guard.py` presets |

The app shows a **Capacity** line when a limit is reached: which limit, when it lets the visitor back in, and that the stored targets still work.

## Daily check (two minutes)

1. Open the Space page. It should say **Running**, not Sleeping, Building or Runtime error.
2. Open the app, press **RW Aurigae**: it should show 56 epochs, 18 usable, 8 valid pairs. If it does not, stop and look at the logs.
3. Open `/api/health` on the Space's direct URL (Space page, the three dots, "Embed this Space", "Direct URL"). It should answer `{"status":"ok", ...}`.
4. Open Judge Mode (<https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/>): it is static and should always load.
5. Once a week, from this repository, run the automated live re-test (`backend/scripts/live_qa.py`, when it exists; see `PLAN_PROGRESS_2.md`) or the manual list in AETHENOVA-TR-2026-03.

## Logs

Hugging Face Space page, tab **Logs**: the container's standard output (container log; build log is the other tab). Look for `Traceback`, `deploycheck`, `429` bursts and `503`. The rate limiter keeps only a salted hash of the visitor address, in memory (see the privacy note in the README).

## The live budget

- The counters live in `/app/data/runtime/live_budget.json` inside the container (default path `<runtime dir>/live_budget.json`). The disk is not persistent, so a restart resets the counters: the daily limit holds per container life, and a restart (or a redeploy) allows the same amount again that day.
- A corrupt or unwritable budget file **refuses all live work** (never grants a fresh budget); stored targets keep working. Restarting the Space repairs it.
- To change a limit, edit the number in `deploy/Dockerfile.live` (or the Space's variables), stage and redeploy as below.

## If IRSA is down or slow

- The three stored targets still answer from stored files and saved listings, labelled as cached.
- A live analysis of another position will fail with a message from the server; nothing is lost on screen. Wait and retry; do not raise the limits to compensate.
- Check <https://irsa.ipac.caltech.edu/> from a browser. If IRSA is down, there is nothing to fix on our side.

## If CDS (Sesame, Simbad, VizieR, Aladin) is down

- Name search fails with a clear message; typing coordinates still works, and the stored targets are unaffected.
- The sky map tiles come from CDS hosts; the map may stay blank while the rest of the app works.

## Redeploy through staging

1. `deploy/parity_check.sh stored` (needs docker). It builds the image from the staged FILES only and checks `/api/health` and the embedding header. Run `deploy/parity_check.sh live` too when `deploy/`, a Dockerfile, `backend/scripts/fetch_cutouts.py` or `deploy/cutouts_manifest.json` changed (downloads about 630 MB).
2. `HIPPARCHUS_SPACE_MODE=live deploy/deploy_space.sh --push evantampa129/hipparchus-staging` (needs the `hf` CLI logged in with a write token).
3. Open the staging Space and do the daily check on it.
4. Only then `HIPPARCHUS_SPACE_MODE=live deploy/deploy_space.sh --push evantampa129/hipparchus`.
5. Write `DEPLOYED <space> <date>` to the assistant, which runs the live re-test.

If something is wrong after step 4, redeploy the previous commit the same way. Keep the previous staged directory until the daily check passes.

## What to tell people when it is busy

"The free server has a daily limit. The three preset targets always work, and the static Judge Mode page is always available: <https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/>."

## Security notes

- **Dependency audit (2026-12-09).** `pip-audit` on `backend/requirements-lock.txt` and `deploy/constraints.txt`: no known vulnerabilities. `npm audit --omit=dev` (what the shipped build contains): 0. `npm audit` on the full tree reports two findings, esbuild <= 0.24.2 (moderate, GHSA-67mh-4wv8-2f99) and Vite <= 6.4.3 (high, through esbuild). Both concern the Vite **development server** (a web page can send requests to it while `npm run dev` runs); neither is in the built static files or in the Space image. The fix needs Vite 8, a major upgrade; a patch bump (5.4.11 to 5.4.21) does not clear them. Decision (owner, 2026-12-09): no major upgrade now; do not expose `npm run dev` to an untrusted network or browser session.
- **Links checked by hand (2026-12-09).** 49 of 56 external links answer 200. Verified-pending, to be opened by the owner: the two spaceappschallenge.org links (README, `docs/RESOURCES_AND_ATTRIBUTIONS.md`; this machine cannot verify that site's TLS chain) and five DOIs whose publishers answer 403 to scripts (10.1177/00218286221128289, 10.1051/aas:2000332, 10.1051/0004-6361/202243940, 10.1051/0004-6361/201628350, 10.1109/MCSE.2007.55). All 48 DOIs in the repository resolve in the DOI system, and the 87 bibliography titles match the registry titles.

## Baking the preset cutouts into the image (L-31, approved 2026-12-09)
`HIPPARCHUS_BAKE_CACHE_DIR=$PWD/data/cache HIPPARCHUS_SPACE_MODE=live deploy/deploy_space.sh --stage DIR` copies the 159 preset cutouts (only the files named in `deploy/cutouts_manifest.json`, each checked by SHA-256) into `DIR/data/baked`; `Dockerfile.live` copies them into `data/cache` and the build downloads only what is missing. Measured locally on 2026-12-09 with the image run under `--network none` (no network at all): RW Aurigae, Barnard's Star and WISE 0855 opened with all 56, 58 and 45 epochs, 8, 0 and 27 valid pairs. Container start to health 16 s; first analysis 27 to 32 s per preset on a machine that was also rendering video (so an upper bound). The upload is about 630 MB (Hugging Face stores it with LFS).
