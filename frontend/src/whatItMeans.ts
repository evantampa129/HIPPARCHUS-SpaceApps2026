// "What does this mean?" for the stored stars. Each sentence marked with a source is backed by a paper whose DOI was opened and whose abstract was read
// (2026-12-16): Bozhinova et al. 2016 (RW Aur), Choi et al. 2013 (Barnard's Star), Luhman 2014 (WISE 0855). A sentence with no source is our own reading of
// this app's result and says so. No number appears here.
export interface Ref { id: string; cite: string; doi: string }
export interface Line { text: string; ref?: string }
export interface Meaning { title: string; lines: Line[]; refs: Ref[] }

const BOZHINOVA: Ref = { id: "1", cite: "Bozhinova et al. 2016, Monthly Notices of the Royal Astronomical Society 463, “The disappearing act: a dusty wind eclipsing RW Aur”", doi: "10.1093/mnras/stw2327" };
const CHOI: Ref = { id: "1", cite: "Choi et al. 2013, The Astrophysical Journal 764, “Precise Doppler Monitoring of Barnard’s Star”", doi: "10.1088/0004-637X/764/2/131" };
const LUHMAN: Ref = { id: "1", cite: "Luhman 2014, The Astrophysical Journal 786, L18, “Discovery of a ~250 K Brown Dwarf at 2 pc from the Sun”", doi: "10.1088/2041-8205/786/2/L18" };

export const MEANING: Record<string, Meaning> = {
  rw_aur: { title: "RW Aurigae", refs: [BOZHINOVA], lines: [
    { text: "RW Aurigae is a young pair of stars that dimmed deeply twice in recent years.", ref: "1" },
    { text: "It also changes on time scales as short as hours, most likely because gas falls onto the star unevenly.", ref: "1" },
    { text: "So a real brightness change between two SPHEREx visits would not be surprising, but one comparison cannot confirm it (our reading)." },
  ] },
  barnard: { title: "Barnard's Star", refs: [CHOI], lines: [
    { text: "Barnard's Star is the second nearest star system to Earth.", ref: "1" },
    { text: "A study of decades of Doppler measurements ruled out planets above about ten Earth masses on orbits up to two years, and strongly refuted older claims of planets around it.", ref: "1" },
    { text: "It is so bright that SPHEREx overloads on it, so HIPPARCHUS refuses to compare its photos and says it cannot tell (our reading of the result)." },
  ] },
  wise0855: { title: "WISE 0855-0714", refs: [LUHMAN], lines: [
    { text: "WISE 0855-0714 was reported as the coldest known brown dwarf.", ref: "1" },
    { text: "It is among the fastest-moving objects known.", ref: "1" },
    { text: "It is very faint at SPHEREx's wavelengths, so this case tests the limit of the data (our reading)." },
  ] },
};
