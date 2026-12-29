// Written mostly by an AI coding assistant (Anthropic Claude).
// The words of the student journey, English and Greek. Numbers come from public/fooled/data.json; nothing here measures or decides anything.
// GREEK TEXT FOR THE OWNER'S REVIEW: every `el` string below was written by the assistant and has not been checked by a native reviewer.

export type Lang = "en" | "el";
export type Answer = "changed" | "no_change" | "cant_tell";
export type Badge = "trust" | "unsure" | "distrust";
export type Cause = "wavelength" | "noise" | "calibration" | "saturation" | "flagged";

/** One badge per state the app already has; colour, shape and word together. */
export const BADGE_MARK: Record<Badge, string> = { trust: "●", unsure: "▲", distrust: "✕" };

export interface Words {
  exit: string; next: string; of: (i: number, n: number) => string;
  look: { title: string; text: string; go: string; alt: string };
  guess: { title: string; question: string; subtract: string; first: string; second: string; broken: string };
  answers: Record<Answer, string>;
  badges: Record<Badge, string>;
  why: { right: string; wrong: (a: string) => string; illustration: string; evidence: string };
  explain: Record<Cause, (n: Record<string, number>) => string>;
  draw: Record<"wavelength" | "saturation" | "calibration", string>;
  score: { title: (s: number, n: number) => string; learned: string; subtraction: (calls: number, pairs: number, refused: number) => string; big: string; help: string };
  big: { title: string; lead: string; left: (n: number) => string; remove: string; back: string; alt: (n: number, k: number) => string; prev: string; next: string;
    causes: Record<string, string>; all: string; caption: (stars: string) => string; notFalse: string };
  help: { title: string; own: string; classroom: string; classOn: string; classOff: string; worlds: string; worldsNote: string; again: string };
}

export const WORDS: Record<Lang, Words> = {
  en: {
    exit: "← Exit", next: "Next", of: (i, n) => `Picture pair ${i} of ${n}`,
    look: { title: "Look", text: "Watch the star leave its circle. It is Barnard's Star, moving across the sky.", go: "Start guessing", alt: "Barnard's Star moving out of a fixed circle" },
    guess: { title: "Guess", question: "Did this star change?", subtract: "Second minus first: a big change?", first: "First", second: "Second", broken: "Dark red marks broken pixels." },
    answers: { changed: "It changed", no_change: "No clear change", cant_tell: "We can't tell" },
    badges: { trust: "Trust it", unsure: "Not sure", distrust: "Don't trust it" },
    why: { right: "Right.", wrong: (a) => `The evidence says: ${a}.`, illustration: "ILLUSTRATION", evidence: "See the evidence" },
    explain: {
      wavelength: (n) => `Subtraction shows ${n.percent}% change in ${n.minutes_apart} minutes. But each picture saw a different colour of infrared light.`,
      noise: (n) => `The two numbers differ ${n.times} times. The noise is that big too, so no change can be seen.`,
      calibration: (n) => `Likely changed, not confirmed: ×${n.times}. A nearby check star also differs by ${n.control_percent}%.`,
      saturation: () => "This star is too bright for the camera. Its middle pixels are full, so its brightness cannot be read.",
      flagged: () => "Pixels on the star are marked as broken. A number read from them would not be safe.",
    },
    draw: { wavelength: "One star, two colours, two brightnesses", saturation: "A pixel can only hold so much light", calibration: "The camera's scale may shift between dates" },
    score: {
      title: (s, n) => `${s} of ${n}`,
      learned: "Before you believe a change, check that the two pictures can be compared.",
      subtraction: (calls, pairs, refused) => `In our test, simple subtraction called ${calls} of ${pairs} clean pairs of one star a change. We refuse to compare ${refused} of them.`,
      big: "See the big picture", help: "Now help",
    },
    big: {
      title: "The big picture", lead: "Every dot is a comparison someone could make.", left: (n) => `${n} comparisons pass the checks.`,
      remove: "Remove what can't be compared", back: "Show them all again", alt: (n, k) => `${n} dots, one for each pair of pictures; ${k} can be compared. The table below gives the counts.`,
      prev: "Previous dot", next: "Next dot",
      causes: { kept: "Passes the checks", wavelength: "Different wavelength", saturation: "Too bright for the camera", flagged: "Broken pixels", other: "Other reason" },
      all: "All pairs", caption: (stars) => `Stored picture pairs of ${stars}`, notFalse: "\"Can't be compared\" does not mean \"false\".",
    },
    help: {
      title: "Now help", own: "Try your own star", classroom: "Play it with your class",
      classOn: "Each pupil votes on their own phone and the screen shows only the counts.",
      classOff: "Pupils vote by raising hands, using this draft worksheet.",
      worlds: "Search real sky pictures: Backyard Worlds", worldsNote: "That project may be waiting for new pictures.", again: "Start again",
    },
  },
  el: {
    exit: "← Έξοδος", next: "Επόμενο", of: (i, n) => `Ζεύγος εικόνων ${i} από ${n}`,
    look: { title: "Κοίτα", text: "Δες το άστρο να βγαίνει από τον κύκλο του. Είναι το άστρο του Barnard, που κινείται στον ουρανό.", go: "Ξεκίνα να μαντεύεις", alt: "Το άστρο του Barnard βγαίνει από έναν σταθερό κύκλο" },
    guess: { title: "Μάντεψε", question: "Άλλαξε αυτό το άστρο;", subtract: "Δεύτερη μείον πρώτη: μεγάλη αλλαγή;", first: "Πρώτη", second: "Δεύτερη", broken: "Το σκούρο κόκκινο δείχνει χαλασμένα pixel." },
    answers: { changed: "Άλλαξε", no_change: "Καμία καθαρή αλλαγή", cant_tell: "Δεν μπορούμε να πούμε" },
    badges: { trust: "Εμπιστέψου το", unsure: "Όχι σίγουρο", distrust: "Μην το εμπιστευτείς" },
    why: { right: "Σωστά.", wrong: (a) => `Τα στοιχεία λένε: ${a}.`, illustration: "ΣΧΗΜΑ (όχι μέτρηση)", evidence: "Δες τα στοιχεία" },
    explain: {
      wavelength: (n) => `Η αφαίρεση δείχνει αλλαγή ${n.percent}% σε ${n.minutes_apart} λεπτά. Όμως κάθε εικόνα είδε άλλο χρώμα υπέρυθρου φωτός.`,
      noise: (n) => `Οι δύο αριθμοί διαφέρουν ${n.times} φορές. Τόσο μεγάλος είναι και ο θόρυβος, άρα δεν φαίνεται αλλαγή.`,
      calibration: (n) => `Πιθανότατα άλλαξε, χωρίς επιβεβαίωση: ×${n.times}. Ένα κοντινό άστρο ελέγχου διαφέρει κι αυτό ${n.control_percent}%.`,
      saturation: () => "Το άστρο είναι πολύ φωτεινό για την κάμερα. Τα κεντρικά pixel γέμισαν, άρα η φωτεινότητα δεν διαβάζεται.",
      flagged: () => "Pixel πάνω στο άστρο είναι σημειωμένα ως χαλασμένα. Ένας αριθμός από αυτά δεν θα ήταν ασφαλής.",
    },
    draw: { wavelength: "Ένα άστρο, δύο χρώματα, δύο φωτεινότητες", saturation: "Ένα pixel χωρά ορισμένο μόνο φως", calibration: "Η κλίμακα της κάμερας μπορεί να αλλάζει" },
    score: {
      title: (s, n) => `${s} από ${n}`,
      learned: "Πριν πιστέψεις μια αλλαγή, έλεγξε ότι οι δύο εικόνες μπορούν να συγκριθούν.",
      subtraction: (calls, pairs, refused) => `Στη δοκιμή μας, η απλή αφαίρεση έβγαλε αλλαγή σε ${calls} από ${pairs} καθαρά ζεύγη ενός άστρου. Τα ${refused} δεν δεχόμαστε να τα συγκρίνουμε.`,
      big: "Δες τη μεγάλη εικόνα", help: "Τώρα βοήθησε",
    },
    big: {
      title: "Η μεγάλη εικόνα", lead: "Κάθε κουκκίδα είναι μια σύγκριση που κάποιος θα μπορούσε να κάνει.", left: (n) => `${n} συγκρίσεις περνούν τους ελέγχους.`,
      remove: "Βγάλε όσες δεν μπορούν να συγκριθούν", back: "Δείξε τες όλες ξανά", alt: (n, k) => `${n} κουκκίδες, μία για κάθε ζεύγος εικόνων· ${k} μπορούν να συγκριθούν. Ο πίνακας από κάτω δίνει τα πλήθη.`,
      prev: "Προηγούμενη κουκκίδα", next: "Επόμενη κουκκίδα",
      causes: { kept: "Περνά τους ελέγχους", wavelength: "Άλλο μήκος κύματος", saturation: "Πολύ φωτεινό για την κάμερα", flagged: "Χαλασμένα pixel", other: "Άλλη αιτία" },
      all: "Όλα τα ζεύγη", caption: (stars) => `Αποθηκευμένα ζεύγη εικόνων: ${stars}`, notFalse: "«Δεν συγκρίνεται» δεν σημαίνει «ψεύτικο».",
    },
    help: {
      title: "Τώρα βοήθησε", own: "Δοκίμασε δικό σου άστρο", classroom: "Παίξτε το στην τάξη",
      classOn: "Κάθε μαθητής ψηφίζει από το κινητό του και η οθόνη δείχνει μόνο τα πλήθη.",
      classOff: "Οι μαθητές ψηφίζουν με σηκωμένο χέρι, με αυτό το πρόχειρο φύλλο εργασίας.",
      worlds: "Ψάξε σε πραγματικές εικόνες: Backyard Worlds", worldsNote: "Το έργο μπορεί να περιμένει νέες εικόνες.", again: "Από την αρχή",
    },
  },
};
