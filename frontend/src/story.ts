// HIPPARCHUS: the short story behind the name. The life dates, the precession values and the "about 850 stars" figure come from the MacTutor biography; the new-star story is Pliny's, as read by modern historians (Schironi 2024; Gysembergh, Williams and Zingg 2022). Full citations: README and report/story_references.bib.
export const STORY = {
  title: "Why the name Hipparchus?",
  paragraphs: [
    "Hipparchus of Nicaea (190 to 120 BC) discovered the precession of the equinoxes: 46 arcseconds a year by his value, 50.26 today.",
    "Pliny writes that Hipparchus saw a new star (modern historians place it around 134 BCE; whether it was a nova or a comet is uncertain). Historians read the story with caution.",
    "Precession only shows when looks are compared on equal terms; HIPPARCHUS likewise first checks that two looks match in wavelength.",
  ],
  sources: [
    { label: "MacTutor", href: "https://mathshistory.st-andrews.ac.uk/Biographies/Hipparchus/" },
    { label: "Pliny, Natural History 2.95" },
    { label: "Schironi 2024", href: "https://arxiv.org/abs/2410.19228" },
    { label: "Gysembergh et al. 2022", href: "https://doi.org/10.1177/00218286221128289" },
  ] as { label: string; href?: string }[],
};
