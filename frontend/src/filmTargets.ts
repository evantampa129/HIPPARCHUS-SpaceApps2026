// Written by an AI coding assistant (Anthropic Claude).
// HIPPARCHUS: what the home page says beside each of the five films. Each sentence says only what can be seen in that film's pictures; the two lines
// under it state what has been measured. tests/test_film_targets.py checks them against the stored evidence.

const REPO_URL = "https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026";

export interface FilmWords { see: string; motion: string; brightness: string; evidence?: { label: string; href: string } }

const PARALLAX = `${REPO_URL}/blob/main/submission/evidence/proper_motion_parallax.json`;

export const FILM_WORDS: Record<string, FilmWords> = {
  barnard: {
    see: "Watch the star leave its circle: Gaia measures it moving 10.4 arcseconds a year, toward the north.",
    motion: "measured (EXPERIMENTAL)", brightness: "cannot be measured, saturated",
    evidence: { label: "Our own measurement: 10.3 ± 0.3″/yr", href: PARALLAX },
  },
  eps_indi_b: {
    see: "The dot slides out of its circle toward the lower left: two brown dwarfs, seen here as one.",
    motion: "measured (EXPERIMENTAL)", brightness: "cannot be measured from the stored pictures",
    evidence: { label: "Our motion measurement", href: PARALLAX },
  },
  wise0855: {
    see: "A very faint dot in the circle creeps to the right. Look closely.",
    motion: "measured (EXPERIMENTAL)", brightness: "no clear change",
    evidence: { label: "Our motion measurement", href: PARALLAX },
  },
  rw_aur: {
    see: "The star stays in its circle. Its brightness cannot be judged by eye in these pictures.",
    motion: "none to see", brightness: "likely changed, not confirmed",
  },
  r_dra: {
    see: "The middle of the star has no data, as happens when a star is too bright for the camera.",
    motion: "none to see", brightness: "cannot be measured, saturated or flagged",
  },
};
