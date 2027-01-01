// HIPPARCHUS: the text of the "Reproduce this result" card, built from what the server's /reproduce route returns. No imports.
// What the reproduce route returns for one stored result.
export interface ReproCardData { id: string; name: string; method_version: string; repo_commit: string | null; inputs: { file: string; sha256: string; bytes: number }[]; commands: string[] }
/** The block a visitor copies: the commands, then the facts a second person needs to check they ran the same thing. */
export function reproText(c: ReproCardData): string {
  const lines = [`# Reproduce the stored result of ${c.name}`, `# method: ${c.method_version}`, `# repository commit: ${c.repo_commit ?? "not recorded by this server; see the public main branch"}`, ...c.commands, "", "# SHA-256 of the stored input files", ...c.inputs.map((i) => `${i.sha256}  ${i.file}`)];
  return lines.join("\n") + "\n";
}
