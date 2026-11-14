// "What does this mean?" for the stored stars. Each sentence marked with a source is backed by a paper whose DOI was opened and whose abstract was read.
// Papers: Bozhinova et al. 2016 (RW Aur), Choi et al. 2013 (Barnard's Star), Luhman 2014 (WISE 0855), and Basant et al. 2025 (Barnard's Star, abstract read:
// arXiv 2503.08095). A sentence with no source is our own reading of this app's result and says so. No number appears here.
// Shapes of the text: a reference, a line with its optional reference, and the text of one star.
export interface Ref { id: string; cite: string; doi: string }
export interface Line { text: string; ref?: string }
export interface Meaning { title: string; lines: Line[]; refs: Ref[] }

// The papers behind the sentences, with the numbering used in each star's text.
const BOZHINOVA: Ref = { id: "1", cite: "Bozhinova et al. 2016, Monthly Notices of the Royal Astronomical Society 463, “The disappearing act: a dusty wind eclipsing RW Aur”", doi: "10.1093/mnras/stw2327" };
const CHOI: Ref = { id: "1", cite: "Choi et al. 2013, The Astrophysical Journal 764, “Precise Doppler Monitoring of Barnard’s Star”", doi: "10.1088/0004-637X/764/2/131" };
const BASANT: Ref = { id: "2", cite: "Basant et al. 2025, The Astrophysical Journal Letters, “Four sub-Earth planets orbiting Barnard’s Star from MAROON-X and ESPRESSO”", doi: "10.3847/2041-8213/adb8d5" };
const LUHMAN: Ref = { id: "1", cite: "Luhman 2014, The Astrophysical Journal 786, L18, “Discovery of a ~250 K Brown Dwarf at 2 pc from the Sun”", doi: "10.1088/2041-8205/786/2/L18" };

// The text for each stored star, by its id.
export const MEANING: Record<string, Meaning> = {
  rw_aur: { title: "RW Aurigae", refs: [BOZHINOVA], lines: [
    { text: "RW Aurigae is a young pair of stars that dimmed deeply twice during the twenty-tens.", ref: "1" },
    { text: "It also changes on time scales as short as hours, most likely because gas falls onto the star unevenly.", ref: "1" },
    { text: "So a change between two SPHEREx visits would not be surprising: it is likely changed, not confirmed, because one comparison cannot confirm it (our reading)." },
  ] },
  barnard: { title: "Barnard's Star", refs: [CHOI, BASANT], lines: [
    { text: "Barnard's Star is the second nearest star system to Earth, and a study of decades of Doppler measurements ruled out planets much heavier than Earth (above about ten Earth masses, on orbits up to two years) and strongly refuted older claims, but it limits only heavy planets.", ref: "1" },
    { text: "Later, four planets, all with minimum masses below Earth's, were confirmed around it.", ref: "2" },
    { text: "It is so bright that SPHEREx overloads on it, so HIPPARCHUS refuses to compare its photos and says it cannot tell (our reading of the result)." },
  ] },
  wise0855: { title: "WISE 0855-0714", refs: [LUHMAN], lines: [
    { text: "WISE 0855-0714 was reported as the coldest known brown dwarf.", ref: "1" },
    { text: "It is among the fastest-moving objects known.", ref: "1" },
    { text: "It is very faint at SPHEREx's wavelengths, so this case tests the limit of the data (our reading)." },
  ] },
};
