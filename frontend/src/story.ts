// HIPPARCHUS: the short story behind the name. The life dates and the "1 degree per century" rate come from the MacTutor biography (it also gives the 36 arcseconds a year of Ptolemy); the modern rate, 5028.796195 arcseconds per Julian century or about 50.29 a year, is the IAU 2006 precession (Hilton et al. 2006); dates use BC throughout; the new-star story is Pliny's, as read by modern historians (Schironi 2024; Gysembergh, Williams and Zingg 2022). Full citations: README and report/story_references.bib.
// The text and links of the story card.
export const STORY = {
  title: "Why the name Hipparchus?",
  paragraphs: [
    "Hipparchus (190 to 120 BC) discovered precession: at least 1° a century (about 36″ a year, per Ptolemy); now 50.29″ a year (IAU 2006).",
    "Pliny writes that Hipparchus saw a new star (modern historians place it around 134 BC; whether it was a nova or a comet is uncertain). Historians read the story with caution.",
    "Precession shows only on equal terms; HIPPARCHUS likewise first checks that looks match in wavelength.",
  ],
  sources: [
    { label: "MacTutor", href: "https://mathshistory.st-andrews.ac.uk/Biographies/Hipparchus/" },
    { label: "Hilton 2006", href: "https://doi.org/10.1007/s10569-006-0001-2" },
    { label: "BEA", href: "https://mathshistory.st-andrews.ac.uk/BEA/hipparchus_bea.pdf" },
    { label: "Pliny, Natural History 2.95" },
    { label: "Schironi 2024", href: "https://arxiv.org/abs/2410.19228" },
    { label: "Gysembergh 2022", href: "https://doi.org/10.1177/00218286221128289" },
  ] as { label: string; href?: string }[],
};
