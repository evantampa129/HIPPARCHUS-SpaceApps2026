// The README and the full text it links to (docs/DETAILS.md), with that text's links written as seen from the root of the repository.
import { existsSync } from "node:fs";
import { readFile } from "node:fs/promises";

// docs/DETAILS.md was removed from the repository; a check that is only about its text is skipped with this reason.
export const NO_DETAILS = existsSync(new URL("../../docs/DETAILS.md", import.meta.url)) ? false
  : "text check of docs/DETAILS.md, which is no longer in the repository (read it at commit 474e80f)";

const read = (p) => readFile(new URL(`../../${p}`, import.meta.url), "utf8");

export async function readmeAndDetails() {
  if (NO_DETAILS) return read("README.md");
  const details = (await read("docs/DETAILS.md"))
    .replace(/\]\(([^)\s]+)\)/g, (m, u) => (/^(https?:|mailto:|#)/.test(u) ? m : `](${u.startsWith("../") ? u.slice(3) : `docs/${u}`})`))
    .replace(/src="img\//g, 'src="docs/img/');
  return `${await read("README.md")}\n${details}`;
}
