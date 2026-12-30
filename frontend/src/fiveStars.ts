// Written by an AI coding assistant (Anthropic Claude).
// HIPPARCHUS: the five stars of the challenge, so that their stored films open by name or by coordinates with no name service and no archive.
// Pipeline stage: Explain. Inputs: what was typed. Outputs: the id of a prepared film, or null. tests/fiveStars.test.mjs checks the positions against the stored catalogue.

// Names are compared without spaces, punctuation or capitals.
const NAMES: Record<string, string[]> = {
  barnard: ["barnardsstar", "barnardstar", "barnard", "gj699", "gl699"],
  eps_indi_b: ["epsilonindib", "epsindib", "epsilonindibab", "epsindibab"],
  wise0855: ["wise0855", "wise08550714", "wisej0855", "wisej08550714", "wisej085510830714425"],
  rw_aur: ["rwaurigae", "rwaur"],
  r_dra: ["rdraconis", "rdra"],
};

// [RA, Dec] in degrees: first where the film is centred (where the star is now), then older published positions of the same star.
export const STAR_POSITIONS: Record<string, [number, number][]> = {
  barnard: [[269.4463, 4.7667], [269.452077, 4.693365]],
  eps_indi_b: [[331.096644, -56.80066], [331.044147, -56.782844]],
  wise0855: [[133.759985, -7.242397], [133.795129, -7.245147], [133.818908, -7.247048]],
  rw_aur: [[76.956, 30.401], [76.956526, 30.401438]],
  r_dra: [[248.167233, 66.755024], [248.167611, 66.754979]],
};

const NEAR_ARCSEC = 30;

export function starByName(text: string): string | null {
  const t = text.toLowerCase().replace(/[^a-z0-9]/g, "");
  return Object.keys(NAMES).find((id) => NAMES[id].includes(t)) ?? null;
}

// old: the coordinates are where the star was, not where it is now.
export function starByPosition(ra: number, dec: number): { id: string; old: boolean } | null {
  const near = ([r, d]: [number, number]) => Math.hypot((((ra - r + 540) % 360) - 180) * Math.cos((d * Math.PI) / 180), dec - d) * 3600 <= NEAR_ARCSEC;
  for (const [id, places] of Object.entries(STAR_POSITIONS)) {
    const i = places.findIndex(near);
    if (i >= 0) return { id, old: i > 0 };
  }
  return null;
}
