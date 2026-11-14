# Worksheet 1: Measure the motion of Barnard's Star (20 minutes)

For students aged about 14 and over. One browser per pair (a phone is fine). No account and nothing to install. This is a student project, not NASA.

Open the app: <https://evantampa129-hipparchus.hf.space>. If it is busy or asleep, use Judge Mode, a static page with the same stored results: <https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/>.

## Steps in the app

1. On the home page open the card **Barnard's Star**.
2. Read the headline and the line under the two photos. Write them down.
3. Scroll to the panel **Barnard's Star moves** (it says EXPERIMENTAL). Write down the sentence that starts "Moves", the line that starts "Straight-line fit", and the line that starts "Gaia DR3".
4. Read the paragraph that begins "All 46 frames used here are saturated". Write down why the position can be used.

## Questions

1. What does the app say about the brightness of Barnard's Star? How many photos were taken, and how many are usable?
2. How fast does the app say the star moves, and in which direction?
3. How many positions were used in the straight-line fit, and over how many days?
4. A star moves 10.29 arcseconds every year. How far does it move in 10 years? Give the answer in arcseconds and in arcminutes (60 arcseconds = 1 arcminute).
5. The fit gives 10.29 ± 0.26 arcseconds per year. Gaia DR3 gives 10.39. Is the difference smaller or larger than the uncertainty of the fit? What does that tell you?
6. The brightness cannot be measured, so why can the position still be used?
7. Why does the app call the motion panel EXPERIMENTAL?

## Answer key

1. "Too bright for SPHEREx: its pixels are overloaded, so nobody can measure a change." The headline is "Barnard's Star: no valid comparison" and the label is "We can't tell". 58 photos, 0 usable.
2. "Moves 10.3″ per year toward north."
3. 46 SPHEREx positions over 370 days, after removing the yearly parallax shift (547.0 mas).
4. 10.29 × 10 = 102.9 arcseconds, which is about 1.7 arcminutes (102.9 ÷ 60 = 1.715).
5. The difference is 10.39 − 10.29 = 0.10 arcseconds per year. That is smaller than the ± 0.26 of the fit, so the fit agrees with Gaia. (The app says: agrees with the fit; largest difference on one axis +0.4 sigma.)
6. The core of the star is saturated in all 46 frames, but the centroid is measured from the unflagged pixels in the wings around the core, so the position can be used even though the brightness cannot.
7. It is a measurement from SPHEREx positions of a bright star, checked against Gaia but not part of the main brightness comparison. A refusal on brightness and a measurement of motion can both be true at the same time.

## Talk about it

A tool says "I cannot measure the brightness" and still measures the motion. Is that a contradiction? Why is it useful to know which question a measurement can answer?
