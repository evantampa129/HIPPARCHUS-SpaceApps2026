// The README and the full text it links to (docs/DETAILS.md), with that text's links written as seen from the root of the repository.
import { readFile } from "node:fs/promises";

const read = (p) => readFile(new URL(`../../${p}`, import.meta.url), "utf8");

export async function readmeAndDetails() {
  const details = (await read("docs/DETAILS.md"))
    .replace(/\]\(([^)\s]+)\)/g, (m, u) => (/^(https?:|mailto:|#)/.test(u) ? m : `](${u.startsWith("../") ? u.slice(3) : `docs/${u}`})`))
    .replace(/src="img\//g, 'src="docs/img/');
  return `${await read("README.md")}\n${details}`;
}
