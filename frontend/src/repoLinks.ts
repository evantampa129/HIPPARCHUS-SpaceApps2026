// HIPPARCHUS: links to files of the public repository. No imports.
// The same rule as backend/hipparchus/repo_links.py: the long documents are on the page docs/details.html (GitHub Pages) or in NOTICE,
// every other document (.md) is read at the commit of the branch archive/full-docs, and everything else follows main.
export const REPO = "https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026";
export const ARCHIVE_COMMIT = "e4c9089c51f192d98b9a628144b3a8affa0c17ad";
export const PAGE = "/details.html";   // the app serves its own copy (hipparchus/serve.py); README and GitHub Pages link the published one
const MOVED: Record<string, string> = {
  "SUBMISSION.md": "details.html#doc-submission",
  "docs/DETAILS.md": "details.html#doc-details",
  "docs/EXPERIMENTS.md": "details.html#doc-experiments",
  "docs/REPLICATE.md": "details.html#doc-replicate",
  "docs/SKY_FILM.md": "details.html#doc-sky-film",
  "REPRODUCE.md": "details.html#reproduce-the-results",
  "docs/API.md": "details.html#api-example-calls",
  "docs/LIMITATIONS.md": "details.html#known-limits",
  "docs/LICENCES.md": "NOTICE",
  "docs/RESOURCES_AND_ATTRIBUTIONS.md": "NOTICE",
};
const ON_MAIN = ["README.md"];
export const blob = (path: string): string => {
  const [file, anchor] = path.split("#");
  const name = file.split("?")[0];
  if (name === "docs/details.html") return anchor ? `${PAGE}#${anchor}` : PAGE;
  if (MOVED[name]) {
    const [to, own] = MOVED[name].split("#");
    return to === "details.html" ? `${PAGE}#${anchor || own}` : `${REPO}/blob/main/${to}`;
  }
  return `${REPO}/blob/${name.endsWith(".md") && !ON_MAIN.includes(name) ? ARCHIVE_COMMIT : "main"}/${path}`;
};
