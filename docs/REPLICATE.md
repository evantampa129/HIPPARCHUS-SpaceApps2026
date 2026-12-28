# Run our numbers yourself

One command recomputes the 24 headline numbers of HIPPARCHUS on your own computer and compares them with the published ones.
Nobody outside the project has reported a run yet.

**You need:** git, Docker, about 2 GB of free disk and a network connection for the first two steps.

```bash
git clone https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026.git
cd HIPPARCHUS-SpaceApps2026
./deploy/replicate.sh
```

It builds a container, downloads 166 SPHEREx image cutouts (about 660 MB) from the project's public dataset on Hugging Face,
checks every file against the checksum pinned in this repository, and then recomputes with the container's network switched off.

**Read the result.** Each number gets one line, `PASS` or `FAIL`. The last lines say how many of 24 matched. The exit code is 0 only
if all of them did.

**Send the result.** The script writes `replication_result.md`. Fill in its four blank lines and attach the file to an issue on the
repository, or send it to whoever asked you. Nothing is sent automatically. The script records the commit, the date, the operating
system, the processor type and the Docker version; it records no name, no address and no file paths.

**What a pass means, and what it does not.** The same code on the same files gives the same numbers on your machine. It does not
show that the method is right, that the cutouts are free of errors, or that any star changed. The numbers that need other scripts
are listed by the run as NOT RECOMPUTED; see [docs/DETAILS.md](DETAILS.md#reproduce-the-results) for them.
