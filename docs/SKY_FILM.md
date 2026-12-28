# The sky film

Added after the hackathon deadline; it is not part of the submitted snapshot.

The first thing on the app's home page: give a position (RA and Dec) or a name, and SPHEREx's pictures of that patch play in order.

## What it does to the images

SPHEREx sees a position with the detector turned differently on different visits (about 180 degrees between some), so raw frames jump around. Each exposure is
moved onto one grid with north up and east left (3.075 arcsec per grid pixel, half the native 6.15; no detail is added), its median sky level is removed, and the
exposures of one visit, or one day, are combined by the median of unflagged pixels. Where every exposure flags a pixel, as on a saturated star, the flagged values
are used, so the star is not erased. All frames of one film share one brightness scale. "Show what changed" is each frame minus the first.

**It is a picture, not a measurement.** Exposures differ in wavelength, so brightness can differ for that reason alone. The verdicts of the analysis tool do not
use these frames.

## What is drawn on it

- **Catalogued stars (Gaia DR3), on request.** Squares mark up to 15 catalogue stars at their position on the date of the frame, proper motion applied; a
  dashed square marks a fast mover (over 0.5 arcsec a year). If the catalogue cannot be reached, the film says nothing about stars; it never reports "no stars".
  A square can sit on empty sky, for example inside the halo of a very bright star.
- **A saturation note** where the middle of the picture has pixels the camera could not record.
- **Known asteroids, on request (day view).** "Find known asteroids on this day" asks JPL where catalogued asteroids and comets brighter than V 19 would be at
  the frame's mean time, seen from SPHEREx, and circles them. These are predictions from orbits, not detections. The lookup takes one to two minutes, runs one
  at a time, and needs the hosts `ssd.jpl.nasa.gov` and `ssd-api.jpl.nasa.gov`; a server whose outbound allowlist lacks them answers "unavailable".
- Known asteroids are not marked in the visit view: combining a visit's exposures by the median removes most moving objects. "Find moving objects" in the tools searches for them.
- There is no automatic search for new movers in the film.

## Looking closer

The picture can be magnified 2 or 4 times and moved by dragging or with the arrow keys (this enlarges the same pixels; it adds no detail). The catalogue
squares can also be read as a list of offsets from the centre. "Is a change real? Measure this position" opens the measurement tool at the same position and
detector; that tool, not the film, decides what may be claimed, and it can refuse. A server that serves only stored results offers
this only for the targets it has stored.

## Motion: do not measure it from the pictures

The pictures are stretched, 8-bit, resampled and saturated on bright stars, and a position read from them can be badly wrong. For a measurement use the
original exposures; their addresses and checksums come with each film.

## Route

`GET /api/sky/frames?ra=&dec=&detector=SPHEREx-D3&fov_arcmin=6&limit=12`. It uses the same archive route and cache as an analysis, at a wider field (6 arcmin, so larger cutouts), and has the same
rate limit, daily allowance and exposure cap; on a server with a lower cap the film is made with that many exposures.
The films of the five targets are prepared files in `frontend/public/sky/`, made by `backend/scripts/make_sky_frames.py`.

Day-by-day frames of the prepared films are downloaded only when that view is chosen. The page fetches 12 exposures of a new position first and up to 60 on request. Stop, or choosing something else, stops the downloads that have not started; those already under way finish first.

## Downloads

A whole IRSA cutout is about 4 MB, mostly the point-spread-function cube, which the film does not read. The film closes the stream after the image, flag,
variance and zodiacal planes (about 0.1 MB) and attaches the wavelength table of the detector. In 3050 cached cutouts of processing versions 196 to 306
each of the six detectors had exactly one such table, so one copy per detector is shipped with the package (`backend/hipparchus/wave_tables/`, with the
source address and checksum of each) and used for versions of the same family (l2b-v27) that have no table in the cache; any other family downloads a whole
file first. These short files are kept apart (`<cache>/film/`) and the analysis never reads them. For such an exposure the answer's `sha256` covers the
first `prefix_bytes` bytes of the file at its address.

Measured once on 2026-12-27 (RW Aurigae, D1, 8 exposures, 0.1 deg, six at a time): 34.5 s and 32 MB for whole files; 3.5 to 3.7 s and 1.0 MB when a table
is at hand. The first film of a detector on an empty cache downloads whole files (26.5 s and 49.5 s in two runs, the archive's speed varies).

## AI assistance

The sky film (its code, tests, prepared-film script and this page) was written mostly by an AI coding assistant, Anthropic's Claude, after the hackathon
deadline. The team is responsible for it. The pictures are SPHEREx data processed by that code; no image content is generated by AI.

Under **More choices and where this comes from**, save the source record for the displayed frame. A difference view includes both dates and their exposure IDs. For shortened downloads the record identifies the prefix length and SHA-256, plus the source URL and HDU hash of the wavelength table. Missing exposure records are listed explicitly.
