#!/usr/bin/env python3
"""Audit the trap ledger in docs/TRAPS.md.

The ledger's only claim is that every recorded failure names the gate that now catches it, or
admits it is ungated. This checks that claim mechanically:

  * every gate path named in a row exists on disk (``--strict`` makes a missing one fatal),
  * the rows are classified GATED / PARTIAL / UNGATED, and the counts are printed.

UNGATED and PARTIAL rows are the ones that recur, so their count is the number to drive down.
Run it after adding a trap row, and in the certify sequence.

Usage:
  python3 tools/trap_audit.py            # report
  python3 tools/trap_audit.py --strict   # exit 1 if a named gate is missing
  python3 tools/trap_audit.py --json     # machine-readable
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEDGER = ROOT / "docs" / "TRAPS.md"
CLASSES = ("GATED", "PARTIAL", "UNGATED")
PATH_RE = re.compile(r"`([^`]+\.(?:py|sh|json))`")
ROW_RE = re.compile(r"^\|(.+)\|\s*$")


def rows(text):
    """Yield (section, symptom, gate_cell) for each ledger row."""
    section = ""
    for line in text.splitlines():
        if line.startswith("## "):
            section = line[3:].strip()
            continue
        m = ROW_RE.match(line.strip())
        if not m:
            continue
        cells = [c.strip() for c in m.group(1).split("|")]
        if len(cells) < 4 or cells[0].lower() == "symptom" or set(cells[0]) <= {"-", ":"}:
            continue
        yield section, cells[0], cells[3]


def audit(text):
    found = []
    for section, symptom, gate in rows(text):
        cls = next((c for c in CLASSES if gate.upper().startswith(c)), None)
        paths = PATH_RE.findall(gate)
        missing = [p for p in paths if not (ROOT / p).exists()]
        if cls is None:
            cls = "UNCLASSIFIED"
        found.append({"section": section, "symptom": symptom, "class": cls,
                      "gates": paths, "missing": missing})
    return found


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true", help="exit 1 when a named gate is missing")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)

    if not LEDGER.exists():
        print(f"no ledger at {LEDGER.relative_to(ROOT)}")
        return 1
    found = audit(LEDGER.read_text())
    if a.json:
        print(json.dumps(found, indent=2))
    else:
        by_class = {c: [r for r in found if r["class"] == c] for c in CLASSES + ("UNCLASSIFIED",)}
        print(f"trap ledger: {len(found)} rows in {len({r['section'] for r in found})} sections")
        for cls in CLASSES + ("UNCLASSIFIED",):
            print(f"  {cls:<12} {len(by_class[cls])}")
        for cls in ("UNGATED", "PARTIAL", "UNCLASSIFIED"):
            if not by_class[cls]:
                continue
            print(f"\n{cls} — nothing blocks on these:")
            for r in by_class[cls]:
                print(f"  [{r['section']}] {r['symptom']}")
        missing = [r for r in found if r["missing"]]
        if missing:
            print("\nnamed gates that do not exist:")
            for r in missing:
                print(f"  {', '.join(r['missing'])}  ({r['symptom']})")
    missing = [r for r in found if r["missing"]]
    if missing and a.strict:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
