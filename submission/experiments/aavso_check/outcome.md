# AAVSO check of RW Aur: outcome

Status: NOT RUN. Blocked before any data were obtained.

- Date: 2026-12-16.
- Request: one plain public GET of the AAVSO WebObs results page for RW Aur (no login, no cookies, no browser automation), identified as a student project.
- Answer: HTTP 403 with a Cloudflare bot challenge ("Just a moment..."), 5602 bytes of HTML, no photometry.
- Nothing was downloaded, no observation row was seen, and the protocol in `protocol.md` was not changed.
- No workaround was tried. The authorization covers public access only, so the challenge was not bypassed.

What this means for the claims: the AAVSO check has no result. RW Aur stays "likely brighter, not confirmed", supported by the ASAS-SN direction check only.

How to finish it: someone with normal AAVSO access downloads the RW Aur observations for 2025-08-01 to 2026-10-01 (at most 20 MB), puts the file under `data/cache_aavso/` (git-ignored), and the check is run exactly as written in `protocol.md`. Credit AAVSO observers and the AAVSO International Database when it is used.
