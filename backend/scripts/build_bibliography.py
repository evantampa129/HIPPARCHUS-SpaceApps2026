"""Merge the raw literature-verification files into the project bibliography (bibliography.json).

Inputs: bibliography_sources/group_*.json, the unedited outputs of the verifying agents (kept as evidence).
Rules: an entry is verified only if the verifier set verified=true AND it has a DOI, an arXiv id or an official URL; the
verifier's own note on what it opened is kept; nothing is completed from memory here. Corrections found later are applied
from CORRECTIONS (each with its reason) so the raw files stay unchanged.
"""
import json
from pathlib import Path

# Verifier files in, merged bibliography out, with the keys that need special handling.
ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "docs" / "research" / "bibliography_sources"
OUT = ROOT / "docs" / "research" / "bibliography.json"
PLACEHOLDERS = {"Heinze2022", "Item10_astro"}           # searched for, not found: kept as records of the search, not as references
ROLES = {"vio_2013_note_not_primary": "checked_and_rejected_not_used"}
VENUE_UNCONFIRMED = {"Marandon2024", "Tibshirani2019"}   # year or venue not confirmed on a primary page
# Corrections to the verifiers' records, each with its reason (the raw files are not edited).
CORRECTIONS = {
    "Jones2018": {"note": "The DOI resolves to 'The LSST as a Near-Earth Object discovery machine' (Icarus 303, 181-202), not to a paper on solar-system processing; cite it only for that content. Full text not read."},
    "Mahabal2019": {"note": "'Machine Learning for the Zwicky Transient Facility' is an overview paper; the deep-learning real-bogus paper is Duev et al. 2019. Metadata from the arXiv page and paper header only."},
    "Holm1979": {"verified": False, "note": "Not confirmed from a primary source (JSTOR returned no readable text; Crossref has no match). Cite as 'Holm (1979), Scandinavian Journal of Statistics 6, 65' only after checking."},
    "expsupp2026": {"note": "Flags are Table 16 in v2.0 (Sect. 3.2.5); table numbering differs between versions. In the FITS files the extension is FLAGS; the per-bit names and descriptions are the header cards MSKNnnnn, MSKMnnnn and MSKDnnnn of that extension (checked on a cached exposure). Eq. 19: sigma_reported^2 = sigma_Tractor^2 + (0.03 F)^2 is a catalogue-level systematic term, not part of the VARIANCE image."},
}


# Merge all verifier files into one bibliography, applying corrections and marking what is verified.
def main() -> None:
    entries, seen = [], set()
    for p in sorted(SRC.glob("group_*.json")):
        for e in json.loads(p.read_text()):
            if e["key"] in seen:
                raise SystemExit(f"duplicate key {e['key']}")
            seen.add(e["key"])
            e = {**e, **CORRECTIONS.get(e["key"], {}), "source_file": p.name}
            locator = bool(e.get("doi") or e.get("arxiv") or e.get("url_checked"))
            e["verified"] = bool(e.get("verified")) and locator
            # "verified" means the bibliographic record matched a primary source; it does not mean the paper was read. The next
            # fields make that visible: has anyone recorded the paper's own assumptions or guarantee?
            e["assumptions_or_guarantee_recorded"] = bool(e.get("assumptions") or e.get("guarantee"))
            e["placeholder"] = e["key"] in PLACEHOLDERS
            e["role"] = ROLES.get(e["key"], "cited")
            e["venue_year_unconfirmed"] = e["key"] in VENUE_UNCONFIRMED
            if e["key"] == "expsupp2026":
                # one claim text says MSKD does not appear in the documents; it does appear as a header card of the FLAGS extension (checked on a cached exposure)
                e["claims_checked"] = [c for c in (e.get("claims_checked") or []) if "MSKD" not in json.dumps(c) or "header card" in json.dumps(c)]
            entries.append(e)
    doc = {"schema": 1, "note": "Metadata verified by agents from primary sources; unverified entries must not be cited as verified. Assumptions are those stated by the authors.",
           "n_entries": len(entries), "n_verified": sum(e["verified"] for e in entries), "n_placeholders": sum(e["placeholder"] for e in entries),
           "n_verified_without_recorded_assumptions": sum(e["verified"] and not e["assumptions_or_guarantee_recorded"] for e in entries), "entries": entries}
    OUT.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    print(doc["n_entries"], "entries,", doc["n_verified"], "verified")


if __name__ == "__main__":
    main()
