# Tester kit: ten minutes with HIPPARCHUS

For people who have never seen the project. You need a browser (a phone is fine) and about ten minutes. Nothing to install, no account.

Placeholders to fill before sending: **[FORM LINK]** (the feedback form) and **[YOUR NAME]**. Nothing else in this file is a placeholder.

## Links

| What | Where |
|---|---|
| The live app (Hugging Face Space) | <https://huggingface.co/spaces/evantampa129/hipparchus> |
| Judge Mode, a static page with the stored results (use it if the Space is busy or asleep) | <https://evantampa129.github.io/HIPPARCHUS-SpaceApps2026/> |
| The feedback form | **[FORM LINK]** |

If the Space shows "Building" or "Sleeping", wait a minute and reload. If it says busy or too many requests, the free server has reached a limit: the three cases on the Home page still work, and Judge Mode always works.

## What this is, in three sentences

SPHEREx is a NASA infrared sky survey that photographs the same star many times at different wavelengths. HIPPARCHUS compares those photographs over time, and refuses to compare two of them when the comparison would not be valid (different wavelength, flagged or saturated pixels). It reports a change only when the checks pass, and says why it refused otherwise.

## Tasks

Please do them in order and note the time of each. Stop when ten minutes are up; an unfinished task is useful information. The pictures show what the page looks like in the current version.

1. **First look (1 min).** Open the live app. The Home page shows three cases. In your own words, what do you think the app does? Write it down before reading further.

   ![The Home page with its three cases](img/tester/01_home.png)

2. **A result (2 min).** On the card **A young star that brightened** (RW Aurigae) press **Open the case →**. Find the big number and the sentence under it. Did the star change, and by how much? Drag the white line over the picture, or try **Opacity** and **Difference** under it.

   ![The RW Aurigae result in Explore mode](img/tester/02_rw_aur_result.png)

3. **A refusal (2 min).** Press **← All cases**, then **Open the case →** on **Why we say no** (Barnard's Star). What does the app say, and why? Is the reason clear to you? Press **Why not the others?** if you want more.

   ![The Barnard's Star refusal](img/tester/03_barnard_refusal.png)

4. **The trust map (2 min).** Open RW Aurigae again and press **Science view** (or use the **Science** switch at the top). Find the **Trust map**. What do the green squares and the light purple squares mean? Which square would you open to see a comparison?

   ![The trust map of RW Aurigae](img/tester/04_trust_map.png)

5. **How it works (1 min).** Press **Explore** if you are in Science mode, then **How it works?** on the Home page and read the short tour. Find one word or number you still do not understand. Write it down.

   ![The How it works? tour](img/tester/05_how_it_works.png)

6. **Phone or computer (1 min).** Which one did you use? Was anything cut off, too small or too slow?
7. **Judge Mode (1 min, optional).** Open Judge Mode. Is it easier or harder to follow than the app?

## What to send back

Use the form (**[FORM LINK]**). The questions it asks, in short:

- What did you think the app does (task 1), and did that change after using it?
- Could you tell, without help, whether RW Aurigae changed and whether Barnard's Star could be compared?
- What confused you? What would you change first?
- Who are you (student, teacher, amateur, professional astronomer, other) and would you use something like this?
- May we quote your answer, and under what name? (We quote only with permission.)

## What we will do with it

Read every answer, fix what is broken, and summarise the feedback honestly, criticism included. Nobody is paid and nobody is asked to say anything positive. If you find a bug, a wrong number or a sentence stronger than the evidence, that is the most useful thing you can send.

Thank you. [YOUR NAME], Team AETHENOVA.
