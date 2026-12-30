---
title: HIPPARCHUS
emoji: 🔭
colorFrom: indigo
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
license: mit
short_description: Has this star changed? NASA SPHEREx photos compared fairly.
---

![Team AETHENOVA logo. The image is AI-generated.](https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/raw/main/docs/img/aethenova-logo_ai.png)

*Both team logos are AI-generated. Since the submission at the hackathon deadline, AI coding assistants (Anthropic's Claude and OpenAI's Codex) wrote most of the new code, tests and documents.*

**HIPPARCHUS** by Team AETHENOVA (NASA Space Apps Challenge 2026, Planet X and SPHEREx) compares real SPHEREx observations of the same star across time and refuses the comparison when it is not valid: a different detector, a different wavelength, flagged or saturated pixels. It does not find Planet X and does not claim to; on a valid pair it measures a change and reports how stable that change is under other reasonable analysis choices. The published results (RW Aur changed, Barnard's Star refused, WISE 0855 no significant change) come from stored evidence files and are described in the repository README.

Interactive version of HIPPARCHUS: search any position in the SPHEREx DR1/QR3
archive at IRSA, download the cutouts, run the quality checks and compare
epochs. Everything is read-only and uses public NASA data.

The three cases (RW Aur, Barnard's Star, WISE 0855) open at once from the baked image.
The first analysis of any other position downloads its cutouts (1-4 minutes, about 7 for a large one);
after that it is cached. If IRSA is slow or returns errors, the saved listing
for the preset targets is used and labelled as cached.

This is a shared free server, so it has limits: at most 10 analyses per visitor per
hour, one running at a time, and at most 30 epochs per analysis (the published results use all epochs, so a live run can differ from them). If you
see "busy" or "too many requests", wait a minute and try again.

Judge Mode (static results page, no limits): https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/
Source (GitHub repository): https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026


## Container hosting

The default port is 7860. The image reads the platform's `PORT` and checks
`/api/health`. On a 512 MiB worker, start with one concurrent analysis and
two cached results. A persistent volume mounted at `/app/data/cache` keeps
verified cutouts across restarts.

```bash
docker run --rm -p 7860:7860 --memory=512m \
  -e HIPPARCHUS_MAX_ANALYSES=1 -e HIPPARCHUS_MAX_RESULTS=2 \
  -v hipparchus-cutouts:/app/data/cache hipparchus-space
```

For direct serving set `HIPPARCHUS_TRUSTED_PROXY_HOPS=0`. With a reverse
proxy, configure the setting for the actual trusted proxy chain and use an
ingress that replaces or appends the client address itself.

## Privacy

Privacy: to apply its rate limits this server keeps, in memory only, a salted hash of your address and the times of your recent requests, for at most one hour; the salt and the hashes are gone when the server restarts, and your address itself is not stored. The app sets no cookies, has no accounts or analytics and shares nothing with anyone. Your browser keeps your theme, mode (Explore or Science) and paper-view choices and whether you closed the tour, and how far you got in a class vote. Classroom mode is off unless the owner of the server turns it on; when it is on, it keeps on the server only a random class code and how many times each choice was picked, in memory, for at most 24 hours: no name, no address and no typed text. Positions you search and the public NASA cutouts downloaded for them are cached on the server with no link to you. The server also keeps aggregate counters (requests per day by route group and status class, no address, query or target) and shows them at /stats. The sky map loads its viewer from jsDelivr and its tiles from CDS, which see your address as any web server does. NEOSSat previews, when you list them, are loaded by your browser directly from CADC, which sees your address in the same way. Hugging Face, which hosts the Space, keeps its own server logs under its own policy.

## Acknowledgement

This publication makes use of data products from the Spectro-Photometer for the History of the Universe, Epoch of Reionization and Ices Explorer (SPHEREx), which is a joint project of the Jet Propulsion Laboratory and the California Institute of Technology, and is funded by the National Aeronautics and Space Administration. HIPPARCHUS is an independent project and not an official NASA, IPAC or Caltech product.
