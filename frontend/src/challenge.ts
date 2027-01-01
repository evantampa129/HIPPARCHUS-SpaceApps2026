// HIPPARCHUS: the Planet X and SPHEREx challenge, objective by objective, in plain words. Display only; no science is computed here.
// Every row points at a stored evidence file; frontend/tests/challenge.test.mjs checks the numbers against those files and the README table.
export type ChallengeRow = { objective: string; feature: string; evidence: { label: string; href: string } };

const EV = "https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/blob/main/submission/evidence/";

export const CHALLENGE_URL = "https://www.spaceappschallenge.org/2026/challenges/planet-x-and-spherex/";
export const CHALLENGE_PARAPHRASE = "The left column is our paraphrase of what the challenge asks, not a quotation. The official text is on the challenge page.";

export const CHALLENGE_TITLE = "How HIPPARCHUS answers the Planet X and SPHEREx challenge";

export const CHALLENGE_ROWS: ChallengeRow[] = [
  { objective: "Follow a faint point that moves between visits",
    feature: "A blind search over 38 real exposures linked three known asteroids (Kleopatra, Tamriko, Eros) and matched JPL Horizons; three fresh fields recovered Kleopatra, Tamriko and Agnes. Motion of a star is measured from its centroids.",
    evidence: { label: "motion_check.json", href: EV + "motion_check.json" } },
  { objective: "Know when two images can be compared at all",
    feature: "The pair check refuses mismatched wavelength, flagged or missing pixels and different detectors, and gives the reason. For RW Aur 8 of 1,540 pairs pass.",
    evidence: { label: "rw_aur_spherex-d1.json", href: EV + "rw_aur_spherex-d1.json" } },
  { objective: "Say how sure a change is",
    feature: "Every change carries its statistical significance and, beside it, a calibration floor measured from control stars. The floor rests on six ratios, so it is poorly constrained.",
    evidence: { label: "floor_pair_table.json", href: EV + "floor_pair_table.json" } },
  { objective: "Say how faint a source can be and still be seen",
    feature: "Simulated point sources injected into real cutouts are found a third of the time at 3 times the local flux error and every time from 10 times. There is no calibrated limiting magnitude yet, only limits in flux-error units.",
    evidence: { label: "injection_recovery_real_cutouts.json", href: EV + "injection_recovery_real_cutouts.json" } },
  { objective: "Check a result against something independent",
    feature: "An ASAS-SN check found the same direction in the g band (about ×1.98 from September 2025 to September 2026, the dates of the largest SPHEREx pair, and about ×1.34 from September 2025 to March 2026); two other attempts found no usable rows and are recorded only as attempts, not as results (a ZTF query, because RW Aur saturates ZTF, and the older ASAS-SN client, whose catalogue list came back empty). The ASAS-SN Sky Patrol V3 check is the result. It confirms direction and order of magnitude only.",
    evidence: { label: "external_check_rw_aur.json", href: EV + "external_check_rw_aur.json" } },
  { objective: "Let anyone try it and see the refusals",
    feature: "A web app with coordinates in the link, a field-of-view choice, a trust map of every refused pair, and an offline Judge Mode that reruns the stored evidence.",
    evidence: { label: "refused_pairs.csv", href: EV + "refused_pairs.csv" } },
];

export const CHALLENGE_NOT_FOUND = "HIPPARCHUS has not found Planet X and does not claim to. It is a checking tool: it says which SPHEREx exposures may be compared, how sure a change is, and where its own limits are.";
