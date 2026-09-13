# hipparchus scientific lab (gradio, EXPERIMENTAL)

A thin gradio front end over the existing hipparchus backend. It is a research lab, not a
validated service: nothing it shows is a discovery, a classification or a calibrated
probability, and hipparchus is not endorsed by NASA. SPHEREx data come from the public
NASA/IPAC IRSA archive. CPU only. Nothing here has been deployed.

Layout: `lab_helpers.py` holds all logic as plain functions (no gradio import);
`app.py` is layout and wiring only and imports gradio lazily.

## Tabs and the code behind them

| Tab | Calls | Notes |
|---|---|---|
| 1 observations | `archive.query` / saved listing, `api_explore.resolve` (names), `api.TARGETS` | row limit, hard cap 200 |
| 2 photometry | `quality.load`, `compare.photometry`, `api_explore._sr_per_pixel` | one position, one exposure; flux, formal uncertainty, formal S/N, flags, issues |
| 3 spectral | `pipeline.load_epochs`, `api_explore.spectrum` | per-point quality flags; wavelength and time caveats printed |
| 4 known objects | `sb_ident` from `backend/scripts/reproduce_motion.py`, `motion.detect`, stored `motion_check.json` | scope of a negative match printed; "not queried" is never shown as a negative |
| 5 candidates | `candidates_api.list_candidates`, `get_candidate` | status words come from that module unchanged (INCONCLUSIVE, NOT_CALIBRATED) |
| 6 export | `lab_helpers.build_bundle` | JSON: records, release and observation ids, sha256 of source files (at use and at export), software versions, UTC timestamp |

Not in hipparchus, so not in the lab: a JPL Horizons query helper exists only inside the script
`reproduce_motion.py` (not used here); there is no function for moving-object search on arbitrary
fields (tracking is validated on one asteroid only); no calibrated p-value exists for any candidate.
No science was written for the lab.

## Resource caps

Cutout size 0.02-0.10 deg (cached cutouts exist for 0.05 only); at most 200 rows; at most 24
exposures per spectral job, and 6 live cutout downloads per job; 30 s per archive request (no retries),
60 s per cutout; JPL box half-width at most 0.1 deg. One job at a time: `queue(default_concurrency_limit=1)`
and `concurrency_limit=1` with one shared `concurrency_id` on every button. Downloads go to a lab cache
(`HIPPARCHUS_LAB_CACHE`, default under the system temp dir), never to `data/cache` or `data/manifests`.

## Offline by default

The network checkbox does nothing unless the host also sets `HIPPARCHUS_LAB_ALLOW_NETWORK=1`.
Offline, the lab reads saved listings in `data/manifests` and verified cutouts in `data/cache`; if a
file is missing it says `DATA MISSING`. The four preset positions have saved listings; the first
exposures of each preset are cached. Held-out calibration stars are refused by name and the
calibration directories are not read.

## What works (checked)

`backend/tests/test_gradio_lab.py`: 19 tests, offline, gradio not needed: caps and clamps, the network
gate, the protected-name refusal, missing-data messages, observation rows against the saved listing,
photometry equal to a direct `compare.photometry` call, spectral inspection on cached cutouts,
the scope text of tab 4 (with a mocked JPL answer), candidate wording against `candidates_api`,
record refusal without ids, and bundle hashes, versions, timestamp and change detection.

## Untested

- Gradio itself: not installed in `backend/.venv`, so the layout, the queue settings
  and `requirements.txt` were never run. `gradio>=5,<7` is a guess; pin it after the first start.
- Tabs 1-5 with the network on (IRSA, Sesame, JPL), including the live caps.
- `cwave` wavelength source (needs the spectral calibration file in `data/cache/calibration`).
- Real discovery candidates through the lab's table rendering (the library calls are tested).

## Needs network

Name resolution (Sesame), archive queries for positions without a saved listing, cutout downloads,
and the JPL small-body query in tab 4. Only through the existing functions, bounded as above.

## Run it yourself (not run by the assistant)

```bash
python3 -m venv ~/venvs/hipparchus-lab && . ~/venvs/hipparchus-lab/bin/activate   # separate from backend/.venv
pip install -e backend && pip install -r gradio_lab/requirements.txt
python gradio_lab/app.py --host 127.0.0.1 --port 7871                              # local only
# optional, to allow bounded network use: HIPPARCHUS_LAB_ALLOW_NETWORK=1 python gradio_lab/app.py
```

For a Hugging Face Space (you do this; nothing was created or pushed): use a separate Space repo,
copy `gradio_lab/` and `backend/hipparchus/` plus the cached evidence you accept to publish, set
`app_file: app.py`, keep the network variable unset, and review licences of anything you copy
(no data files were copied into this folder; examples are referenced by preset id from `api.TARGETS`).

## Hugging Face token rule

Never print, log, paste or store a token in any file, command history, README, bundle or test.
Authenticate with `hf auth login` typed by you, or an environment variable set outside the repository,
and revoke tokens you no longer use. The lab itself never reads a token.
