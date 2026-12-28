# Result: not recovered

One run of `run.py` under `RULE.md` (`result.json`). 45 epochs. The largest gap split them 3 and 42, so the first group could not hold a
source with 3 detections more than by chance, and held none. The second group held one source. Nothing was matched and nothing moved.
**The motion of WISE 0855 is not recovered without using its known position.** The split rule was a poor choice for these epochs; it was
not changed after the run. The published proper motion of this object in the app uses the propagated position and stays EXPERIMENTAL.
One object would not give a general accuracy either way.

**Epsilon Indi B** as a test of motion accuracy: unsuitable as a precise test. Its epochs form two groups, so parallax and proper motion
are hard to separate (3 sigma difference from Gaia DR3 in the fit without parallax, see `docs/DETAILS.md`).
