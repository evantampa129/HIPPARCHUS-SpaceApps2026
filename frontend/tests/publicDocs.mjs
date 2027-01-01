// The README and the full text it links to (docs/details.html), with that text's links written as seen from the root of the repository.
import { execFileSync } from "node:child_process";
import { existsSync } from "node:fs";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";

export const NO_DETAILS = existsSync(new URL("../../docs/details.html", import.meta.url)) ? false
  : "text check of docs/details.html, which is not in this copy";

const read = (p) => readFile(new URL(`../../${p}`, import.meta.url), "utf8");
// The page is read back as markdown by the same code the Python checks use.
const section = (doc) => execFileSync("python3", [fileURLToPath(new URL("../../backend/hipparchus/details_md.py", import.meta.url)), doc], { encoding: "utf8" });

export async function readmeAndDetails() {
  if (NO_DETAILS) return read("README.md");
  const details = section("docs/DETAILS.md")
    .replace(/\]\(([^)\s]+)\)/g, (m, u) => (/^(https?:|mailto:|#)/.test(u) ? m : `](${u.startsWith("../") ? u.slice(3) : `docs/${u}`})`))
    .replace(/src="img\//g, 'src="docs/img/');
  return `${await read("README.md")}\n${details}`;
}
