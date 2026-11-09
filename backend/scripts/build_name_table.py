"""Build hipparchus/name_table.json: positions and proper motions of the names a visitor is likely to try, read from SIMBAD.

    python scripts/build_name_table.py          # needs network; the result is committed

Every position, proper motion and alias comes from the SIMBAD TAP service (ICRS, epoch J2000). Nothing is typed in by hand except the
LABELS people type (for example "Barnard's Star" for the SIMBAD id "V* V2500 Oph"); the numbers are never typed. The file records the service,
the date of the query and the query itself.
"""
import csv
import io
import json
import sys
import time
from datetime import date
from pathlib import Path

import httpx

# Output file and the SIMBAD TAP address.
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "backend" / "hipparchus" / "name_table.json"
TAP = "https://simbad.cfa.harvard.edu/simbad/sim-tap/sync"

# (SIMBAD identifier, labels a visitor types). The stored presets, the fainter-star targets, and the well-known stars.
STARS = [
    ("V* RW Aur", ["RW Aur", "RW Aurigae"]),
    ("V* V2500 Oph", ["Barnard's Star", "Barnards Star", "Barnard Star"]),
    ("WISEA J085510.74-071442.5", ["WISE 0855-0714", "WISE J0855-0714", "WISE 0855", "WISE J085510.83-071442.5"]),
    ("V* T Tau", ["T Tau"]),
    ("WASP-18", ["WASP-18", "WASP 18"]),
    ("V* RU Lup", ["RU Lup"]),
    ("WASP-12", ["WASP-12", "WASP 12"]),
    ("V* SU Aur", ["SU Aur"]),
    ("* alf Lyr", ["Vega", "alpha Lyrae"]),
    ("* alf UMi", ["Polaris", "alpha Ursae Minoris"]),
    ("* alf Ori", ["Betelgeuse", "alpha Orionis"]),
    ("* alf CMa", ["Sirius", "alpha Canis Majoris"]),
    ("* alf Cen C", ["Proxima Cen", "Proxima Centauri"]),
]
# Alias prefixes worth keeping from the SIMBAD identifier list.
KEEP_PREFIXES = ("HD ", "HIP ", "HR ", "GJ ", "NAME ", "Gaia DR3 ", "V* ", "* ", "WASP-", "WISE")


# Run one ADQL query against SIMBAD and return the rows.
def tap(query: str) -> list[dict]:
    for attempt in range(6):  # SIMBAD answers 503 when it is busy: wait and ask again, politely
        time.sleep(0.7 * (attempt + 1))
        r = httpx.post(TAP, data={"request": "doQuery", "lang": "adql", "format": "csv", "query": query}, timeout=60)
        if r.status_code != 503:
            r.raise_for_status()
            return list(csv.DictReader(io.StringIO(r.text)))
    r.raise_for_status()
    return []


# Look one star up in SIMBAD and build its name-table entry, or None when it is not found.
def entry_for(ident: str, labels: list[str]) -> dict | None:
    rows = tap("SELECT b.oid, b.main_id, b.ra, b.dec, b.pmra, b.pmdec, b.otype FROM basic b JOIN ident i ON i.oidref=b.oid "
               f"WHERE i.id='{ident}'")
    if not rows or not rows[0]["ra"]:
        return None
    b = rows[0]
    ids = [r["id"] for r in tap(f"SELECT id FROM ident WHERE oidref={b['oid']}")]
    aliases = {a for a in ids if a.startswith(KEEP_PREFIXES)}
    names = set(labels) | aliases | {b["main_id"], ident}
    pm = (float(b["pmra"]), float(b["pmdec"])) if b["pmra"] and b["pmdec"] else (None, None)
    return {"simbad_id": b["main_id"], "otype": b["otype"], "ra_j2000": float(b["ra"]), "dec_j2000": float(b["dec"]),
            "pm_ra_masyr": pm[0], "pm_dec_masyr": pm[1], "names": sorted(names)}


# Query every listed star and write the name table, listing the names that were not found.
def main() -> int:
    stars = list(STARS)
    blind = json.loads((ROOT / "submission" / "evidence" / "blind_test.json").read_text())
    for t in blind["targets"]:
        gid = f"Gaia DR3 {t['gaia_source_id']}"
        stars.append((gid, [gid]))
    entries, missing = [], []
    for ident, labels in stars:
        e = entry_for(ident, labels)
        (entries if e else missing).append(e or ident)
    out = {"source": "SIMBAD TAP, " + TAP, "retrieved": date.today().isoformat(), "frame": "ICRS, epoch J2000, proper motion in mas/yr (pmRA includes cos dec)",
           "note": "Positions and proper motions are read from SIMBAD by this script, never typed. Names the service did not find are listed in `missing`.",
           "missing": missing, "entries": entries}
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print("wrote", OUT, len(entries), "entries; missing:", missing)
    return 0


if __name__ == "__main__":
    sys.exit(main())
