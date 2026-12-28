// HIPPARCHUS: links to files of the public repository. No imports.
// The same rule as backend/hipparchus/repo_links.py: a few documents are on main, the moved ones are inside docs/DETAILS.md or NOTICE,
// every other document (.md) is read at the commit of the branch archive/full-docs, and everything else follows main.
export const REPO = "https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026";
export const ARCHIVE_COMMIT = "e4c9089c51f192d98b9a628144b3a8affa0c17ad";
const MOVED: Record<string, string> = {
  "REPRODUCE.md": "docs/DETAILS.md#reproduce-the-results",
  "docs/API.md": "docs/DETAILS.md#api-example-calls",
  "docs/LIMITATIONS.md": "docs/DETAILS.md#known-limits",
  "docs/LICENCES.md": "NOTICE",
  "docs/RESOURCES_AND_ATTRIBUTIONS.md": "NOTICE",
};
const ON_MAIN = ["README.md", "SUBMISSION.md", "docs/DETAILS.md", "docs/EXPERIMENTS.md", "docs/REPLICATE.md", "docs/SKY_FILM.md", "deploy/space_README.md", "deploy/space_README_live.md"];
export const blob = (path: string): string => {
  const name = path.split(/[#?]/)[0];
  if (MOVED[name]) return `${REPO}/blob/main/${MOVED[name]}`;
  return `${REPO}/blob/${name.endsWith(".md") && !ON_MAIN.includes(name) ? ARCHIVE_COMMIT : "main"}/${path}`;
};
