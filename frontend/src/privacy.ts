// The privacy note of the app footer. The Space READMEs (deploy/space_README.txt, deploy/space_README_live.txt) carry the same sentences; a test keeps them equal.
// What backend/hipparchus/guard.py really does: the rate limiter counts by a salted hash of the visitor address (random salt made at start-up, kept in memory only)
// with the times of that visitor's recent requests, for the length of the longest limit window (one hour for live analyses). Nothing is written to disk by it.
export const PRIVACY_NOTE = [
  "Privacy: to apply its rate limits this server keeps, in memory only, a salted hash of your address and the times of your recent requests, for at most one hour; the salt and the hashes are gone when the server restarts, and your address itself is not stored.",
  "The app sets no cookies, has no accounts or analytics and shares nothing with anyone. Your browser keeps your theme, mode (Explore or Science) and paper-view choices and whether you closed the tour, and how far you got in a class vote.",
  "Classroom mode is off unless the owner of the server turns it on; when it is on, it keeps on the server only a random class code and how many times each choice was picked, in memory, for at most 24 hours: no name, no address and no typed text.",
  "Positions you search and the public NASA cutouts downloaded for them are cached on the server with no link to you. The server also keeps aggregate counters (requests per day by route group and status class, no address, query or target) and shows them at /stats.",
  "The sky map loads its viewer from jsDelivr and its tiles from CDS, which see your address as any web server does. NEOSSat previews, when you list them, are loaded by your browser directly from CADC, which sees your address in the same way. Hugging Face, which hosts the Space, keeps its own server logs under its own policy.",
].join(" ");

// The one-line summary shown in the footer; the full text above sits under it. Each claim is in guard.py (salted in-memory hash, one-hour window) and in the sentences above.
export const PRIVACY_SUMMARY = "Privacy: no cookies, no accounts, no analytics. To apply its rate limits the server keeps a salted hash of your address, in memory only, for at most one hour.";
