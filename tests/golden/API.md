# HIPPARCHUS API

The app is a plain web API. The interactive reference (every route, its parameters and its answer) is served by the app itself at `/api/docs`
(OpenAPI document: `/api/openapi.json`). On the public demonstration that is [https://evantampa129-hipparchus.hf.space/api/docs](https://evantampa129-hipparchus.hf.space/api/docs).

The three examples below call only **read-only stored routes**: they read files this server already holds and never start a live run or ask the archive.
The responses are real; long lists are cut to their first two items (the text says how many were left out), and the two fields that change on every call are replaced by a note.
Nothing here is a claim about a star: the verdict of each result is the one the app shows.

Base address: the address of the app (for example `https://evantampa129-hipparchus.hf.space`, or `http://localhost:8000` when you run it yourself).

## 1. The targets

```bash
curl "$BASE/api/targets"
```

The list has 5 entries; the first one:

```json
{
  "dec": 30.401,
  "detector": "SPHEREx-D1",
  "has_motion_track": false,
  "id": "rw_aur",
  "name": "RW Aurigae",
  "proper_motion": {
    "at_year": 2026.0,
    "main_id": "V* RW Aur",
    "pm_dec": -20.33,
    "pm_ra": 7.23
  },
  "ra": 76.956,
  "stored_epochs": 56,
  "why": "Young star known to vary; unsaturated in detector 1, so a real comparison is possible."
}
```

## 2. The stored result of one star (Barnard's Star)

```bash
curl "$BASE/api/explore/stored_preset/barnard/analysis"
```

Built only from this server's stored listing and stored cutouts. `stored_result` marks it as stored; `comparisons` holds every compared pair.

```json
{
  "analysis_id": "<a new id on every call>",
  "archive_errors": [
    "stored result: the listing is read from the stored manifest, IRSA is not queried"
  ],
  "archive_queries": [
    {
      "release": "spherex_dr1",
      "sha256": "23cc26bfc22962c6c12802e3bfec6d84c096efc368a1cd93a2a93d7457171c17",
      "url": "https://irsa.ipac.caltech.edu/SIA?COLLECTION=spherex_dr1&POS=CIRCLE+269.4463+4.7667+0.001&RESPONSEFORMAT=VOTABLE"
    },
    {
      "release": "spherex_qr3",
      "sha256": "9e5a4e0988c3b5011cd71e5d04211b649a8733b8574ffecd42ebc5e53adfb9f5",
      "url": "https://irsa.ipac.caltech.edu/SIA?COLLECTION=spherex_qr3&POS=CIRCLE+269.4463+4.7667+0.001&RESPONSEFORMAT=VOTABLE"
    }
  ],
  "archive_status": "cached",
  "calibration_floor": {
    "caveats": [
      "The comparisons share epochs, so the ratios are not independent and the interval is optimistic.",
      "Only RW Aur has control stars in the stored evidence; the floor is a measurement on that field and is not shown to hold for others.",
      "... 1 more items not shown"
    ],
    "control_floor": {
      "floor": 0.0313,
      "interval_68": [
        0.0297,
        0.0331
      ],
      "label": "EXPERIMENTAL"
    },
    "floor": 0.0234,
    "interval_68": [
      0.0088,
      0.0588
    ],
    "label": "EXPERIMENTAL: a calibration floor measured from the control stars of the stored comparisons. It is reported beside the statistical significance and replaces nothing; the frozen thresholds and the frozen evidence files are unchanged.",
    "method": "For each stored comparison with a control star: d = ratio - 1 and sigma = |d / significance| (the statistical error of the ratio, recovered from the stored values). Model d ~ Normal(0, sigma^2 + f^2); f is the maximum-likelihood value on a grid of 0.0001 from 0 to 0.5. Interval: profile likelihood, 68 % two-sided where -2 ln L rises by 1 and a one-sided 95 % upper limit where it rises by 2.71. With the floor, S_f = (R - 1) / sqrt(sigma_R^2 + (f R)^2).",
    "n_ratios": 6,
    "upper_95": 0.1003
  },
  "comparisons": [],
  "config": {
    "aperture_radius_px": 2.0,
    "bad_flag_planes": [
      "BLOOM",
      "COLD",
      "... 16 more items not shown"
    ],
    "collections": [
      "spherex_dr1",
      "spherex_qr3"
    ],
    "cutout_size_deg": 0.05,
    "default_wavelength_source": "wcs",
    "detection_sigma": 5.0,
    "max_wavelength_shift_fraction_of_bandwidth": 0.5,
    "same_visit_days": 0.5,
    "sky_annulus_px": [
      4.0,
      7.0
    ],
    "software": {
      "astropy": "8.0.2",
      "hipparchus": "0.1.0",
      "numpy": "2.5.4",
      "python": "3.12.3",
      "reproject": "0.21.0"
    },
    "warning_flag_planes": [
      "DICHROIC",
      "PHANMISS"
    ],
    "zodi_subtracted": true
  },
  "dec": 4.7667,
  "detector": "SPHEREx-D6",
  "epochs": [
    {
      "bandwidth_um": 0.03694871486906019,
      "date_obs": "2025-08-15T20:45:11.337",
      "issues": [
        {
          "code": "flagged_pixels",
          "message": "Pixels on the target are flagged: BLOOM (12 px), OVERFLOW (2 px), SUR_ERROR (2 px), TRANSIENT (10 px).",
          "severity": "reject"
        }
      ],
      "mjd": 60902.865380738,
      "obs_id": "2025W33_2C_0321_1",
      "provenance": {
        "cutout": {
          "cached": true,
          "sha256": "9e8f145c8f2a306f207add2702eb15231b40ee093f82eff5aca57a53caea932b",
          "url": "https://irsa.ipac.caltech.edu/ibe/data/spherex/dr1/level2/2025W33_2C/l2b-v27-2026-228/6/level2_2025W33_2C_0321_1D6_spx_l2b-v27-2026-228.fits?center=269.4463%2C4.7667&size=0.05"
        },
        "obs": {
          "access_url": "https://irsa.ipac.caltech.edu/ibe/data/spherex/dr1/level2/2025W33_2C/l2b-v27-2026-228/6/level2_2025W33_2C_0321_1D6_spx_l2b-v27-2026-228.fits",
          "detector": "SPHEREx-D6",
          "doi": "10.26131/IRSA678",
          "em_max_um": 5.009600000000001,
          "em_min_um": 4.4115,
          "exptime_s": 113.5826,
          "mjd_end": 60902.866047,
          "mjd_mid": 60902.865381,
          "mjd_start": 60902.864715,
          "obs_id": "2025W33_2C_0321_1",
          "publisher_did": "ivo://irsa.ipac/spherex_dr1?2025W33_2C_0321_1/D6",
          "release": "spherex_dr1",
          "release_date": "2026-10-04 05:45:39",
          "utc_mid": "2025-08-15T20:46:08+00:00"
        }
      },
      "usable": false,
      "wavelength_source": "wcs",
      "wavelength_um": 4.922886442845558
    },
    {
      "bandwidth_um": 0.036899178757618445,
      "date_obs": "2025-08-15T20:47:20.267",
      "issues": [
        {
          "code": "flagged_pixels",
          "message": "Pixels on the target are flagged: BLOOM (8 px), OVERFLOW (4 px), TRANSIENT (4 px).",
          "severity": "reject"
        }
      ],
      "mjd": 60902.866872983,
      "obs_id": "2025W33_2C_0321_2",
      "provenance": {
        "cutout": {
          "cached": true,
          "sha256": "0c69a2d0387f77bd44d985e97f14a7c8f229d545c325e8d74bd4dbed7f5705d9",
          "url": "https://irsa.ipac.caltech.edu/ibe/data/spherex/dr1/level2/2025W33_2C/l2b-v27-2026-228/6/level2_2025W33_2C_0321_2D6_spx_l2b-v27-2026-228.fits?center=269.4463%2C4.7667&size=0.05"
        },
        "obs": {
          "access_url": "https://irsa.ipac.caltech.edu/ibe/data/spherex/dr1/level2/2025W33_2C/l2b-v27-2026-228/6/level2_2025W33_2C_0321_2D6_spx_l2b-v27-2026-228.fits",
          "detector": "SPHEREx-D6",
          "doi": "10.26131/IRSA678",
          "em_max_um": 5.009600000000001,
          "em_min_um": 4.4115,
          "exptime_s": 113.5826,
          "mjd_end": 60902.867539,
          "mjd_mid": 60902.866873,
          "mjd_start": 60902.866207,
          "obs_id": "2025W33_2C_0321_2",
          "publisher_did": "ivo://irsa.ipac/spherex_dr1?2025W33_2C_0321_2/D6",
          "release": "spherex_dr1",
          "release_date": "2026-10-04 05:45:39",
          "utc_mid": "2025-08-15T20:48:17+00:00"
        }
      },
      "usable": false,
      "wavelength_source": "wcs",
      "wavelength_um": 4.9592130625342605
    },
    "... 56 more items not shown"
  ],
  "failed_downloads": [],
  "generated_at": "<the time of the call>",
  "n_epochs": 58,
  "n_usable": 0,
  "null_test_status": {
    "possible": false,
    "ran": 0,
    "reason": "of 98 same-visit pairs, 98 fall at wavelengths further apart than half a channel; exposures of one visit see the star at different wavelengths, so none could be compared",
    "same_visit_pairs": 98
  },
  "null_tests": [],
  "ra": 269.4463,
  "refused_pairs": {
    "bad_variance": 57,
    "flagged_pixels": 1653,
    "nan_pixels": 57,
    "wavelength_mismatch": 1579
  },
  "stored_result": {
    "id": "barnard",
    "name": "Barnard's Star"
  },
  "wavelength_source": "wcs"
}
```

## 3. How to reproduce that result

```bash
curl "$BASE/api/explore/stored_preset/barnard/reproduce"
```

The method version, the repository commit (`null` when the server does not know it) and the SHA-256 of every stored input file, with the commands of the README.

```json
{
  "commands": [
    "./reproduce.sh",
    "cd backend",
    "... 1 more items not shown"
  ],
  "id": "barnard",
  "inputs": [
    {
      "bytes": 3962880,
      "file": "0104dc97cb842146909654c7.fits",
      "sha256": "7af02021da8ae40fd7c53dcdb2079e25a5b7e95bac3b36714a5f32f48039fe93"
    },
    {
      "bytes": 3962880,
      "file": "0142d1c6f0d30fd020f879d7.fits",
      "sha256": "0f770b6e6616ce350c6a673abf29d0a7f9fd073c3156843fd7f1eb221cc37748"
    },
    "... 56 more items not shown"
  ],
  "method_version": "the frozen pair check",
  "name": "Barnard's Star",
  "repo_commit": "<the commit this server was built from, or null>"
}
```
