# Worksheet 2: Why these two images must not be compared (20 minutes)

For students aged about 14 and over. One browser per pair. No account and nothing to install. This is a student project, not NASA.

Open the app: <https://evantampa129-hipparchus.hf.space>. If it is busy or asleep, use Judge Mode: <https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/>.

SPHEREx splits the light of every star into many colours, one per image. Two images of the same star taken in different colours can show a different brightness even when the star did not change. HIPPARCHUS therefore refuses to compare two images unless their wavelengths are close enough.

## Steps in the app

1. Open the card **RW Aurigae**. Write down the photo labels A and B with their dates and wavelengths, and the line that starts "Wavelength difference".
2. Write down the big sentence about the brightness and the sentence about the comparison star.
3. Press **Tools** at the top right, open RW Aurigae and scroll to **Compare two epochs**.
4. In *First epoch* choose `2025W36_1A_0095_1`. Read the sentence that starts "0 of 55 other epochs".
5. In the table click `2025W36_1A_0095_2`. Read the red message. Then look at the row of `2025W36_1A_0155_1`.

## Questions

1. For the pair shown on the result card, what are the two wavelengths' difference and the allowed limit? Why is the pair accepted?
2. How many other epochs can be compared with `2025W36_1A_0095_1`?
3. What does the app say when you click `2025W36_1A_0095_2`? Write the two wavelengths and the two numbers it compares.
4. Subtract the two wavelengths yourself (1.094 − 1.069). Why is the app's number 0.026 and not what you got?
5. What are the two reasons shown for `2025W36_1A_0155_1`?
6. Why does the app say "so a change in brightness could just be the spectrum"? Explain in your own words.
7. RW Aurigae looks 2.6 times brighter, but the app does not call it confirmed. Why?

## Answer key

1. A: 2025-09-02, 0.76 µm. B: 2026-09-08, 0.77 µm. "Wavelength difference Δλ 0.007 µm, within the ±0.009 µm tolerance." The pair is accepted because the difference is inside the tolerance.
2. "0 of 55 other epochs can be compared with 2025W36_1A_0095_1." (The rule is: same detector, wavelength at the star within 0.5 of a channel width, no rejected pixels.)
3. "The target was observed at 1.069 µm and 1.094 µm. The shift of 0.026 µm is larger than the 0.014 µm allowed, so a change in brightness could just be the spectrum."
4. 1.094 − 1.069 = 0.025. The wavelengths printed are rounded to three decimals, so the difference of the exact values can differ from your subtraction by 0.001.
5. "refused: flagged pixels, wavelength mismatch": the epoch has flagged pixels and its wavelength is too far from the first one (Δλ 0.051 against a limit of 0.014).
6. A star's light is different at different colours. If two photos are in different colours, a difference in brightness may come from the colour, not from the star, so the comparison would measure the spectrum, not a change.
7. "RW Aurigae looks 2.6 times brighter. This is not confirmed. A comparison star differs by 14% ± 9%, so the readings may have shifted." The calibration of the camera could have shifted, so the change is called "Likely changed", not confirmed.

## Talk about it

Of 1,540 pairs of RW Aurigae photos, only 8 can be compared (the app's Tools view says 1,480 were refused for wavelength mismatch). Is it better to compare all 1,540 pairs, or only those 8? Why?
