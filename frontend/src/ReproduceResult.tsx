import { useEffect, useState } from "react";
import { get } from "./api";
import { type ReproCardData, reproText } from "./reproCard";

/** "Reproduce this result": opened on request, it asks the server for the stored files' SHA-256 and shows the exact commands with a Copy button. Stored results only. */
export function ReproduceResult({ id }: { id: string }) {
  const [open, setOpen] = useState(false);
  const [card, setCard] = useState<ReproCardData | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [note, setNote] = useState("");
  useEffect(() => {
    if (!open || card) return;
    const ctl = new AbortController();
    get<ReproCardData>(`/explore/stored_preset/${encodeURIComponent(id)}/reproduce`, {}, ctl.signal).then(setCard).catch((e) => { if (!ctl.signal.aborted) setErr(String(e.message ?? e)); });
    return () => ctl.abort();
  }, [open, card, id]);
  const copy = async () => {
    if (!card) return;
    try { await navigator.clipboard.writeText(reproText(card)); setNote("Copied."); } catch { setNote("Copy is not available here: select the text and copy it."); }
  };
  return (
    <details className="reproduce-result" data-testid="reproduce-result" onToggle={(e) => setOpen((e.currentTarget as HTMLDetailsElement).open)}>
      <summary>Reproduce this result</summary>
      {err && <p className="err-inline" role="alert">The details are unavailable: {err}</p>}
      {!card && !err && open && <p role="status">Loading…</p>}
      {card && (
        <div>
          <p className="hint">Method version <b data-testid="repro-method">{card.method_version}</b>. Repository commit: <b data-testid="repro-commit">{card.repo_commit ?? (new URLSearchParams(window.location.search).has("embed") ? "see the public main branch (not recorded by this server)" : <>see the <a href="https://github.com/evantampa129/HIPPARCHUS-SpaceApps2026/tree/main" target="_blank" rel="noopener noreferrer">public main branch</a> (not recorded by this server)</>)}</b>.</p>
          <pre className="repro-pre" data-testid="repro-commands" tabIndex={0}>{card.commands.join("\n")}</pre>
          <p className="hint">SHA-256 of the {card.inputs.length} stored input files (compare with <code>sha256sum</code>):</p>
          <pre className="repro-pre" data-testid="repro-hashes" tabIndex={0}>{card.inputs.map((i) => `${i.sha256}  ${i.file}`).join("\n")}</pre>
          <button type="button" className="btn" onClick={copy} data-testid="repro-copy">Copy</button>
          <span className="hint" role="status" data-testid="repro-note">{note}</span>
        </div>
      )}
    </details>
  );
}
