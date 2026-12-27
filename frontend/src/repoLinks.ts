// HIPPARCHUS: links to files of the public repository. No imports.
// Documents (.md) were removed from main, so they are read at the last commit that had them; everything else follows main.
export const REPO = "https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026";
export const DOCS_COMMIT = "474e80f8e4d3446a0c249ddbe333582631133cee";
export const blob = (path: string): string => `${REPO}/blob/${/\.md(?:[#?]|$)/.test(path) ? DOCS_COMMIT : "main"}/${path}`;
