#!/usr/bin/env python3
"""Measure DoW2 motion-tree timing metadata (study reference, numbers only).

Parses Relic Chunky `.motiontree` files (Dawn of War II - Retribution, Feral Linux
port, buildid 3346777) and records what the shipped engine actually uses:

  * transition blend durations  (`FOLDTRNS > DATADATA v4`: src, dst, float seconds)
  * animation event times       (`FOLDEVCT > DATAEVNT`: "loadout\\clip", float 0..1, event name)

The output is a small JSON of statistics for calibrating OUR engine's transition
fades and clip markers. No source asset bytes are copied — only measured numbers.

Source location (decoded study archive, not shipped):
  unraid:/mnt/user/archive/ioa-workstation/decompilor-work/dow2-retribution/sga

Usage:
  python3 tools/source_import/motiontree_reference.py <motiontree-dir> <out.json>
"""
import collections
import json
import struct
import sys
from pathlib import Path

MAGIC = b"Relic Chunky\r\n\x1a\x00"


def read_str(payload, i):
    if i + 4 > len(payload):
        return None, i
    n = struct.unpack_from("<I", payload, i)[0]
    i += 4
    if n > 400 or i + n > len(payload):
        return None, i
    return payload[i:i + n].split(b"\0")[0].decode("latin-1"), i + n


def chunks(blob):
    """Yield (type, version, payload) for every chunk in a Chunky v3 file (depth-first)."""
    def parse(pos, end):
        while pos + 28 <= end and blob[pos:pos + 4] in (b"FOLD", b"DATA"):
            kind = blob[pos:pos + 8].decode("latin-1", "replace")
            version, size, _n, _off, _u = struct.unpack_from("<5I", blob, pos + 8)
            p = pos + 28
            if kind.startswith("FOLD") and size > 0 and blob[p:p + 4] not in (b"FOLD", b"DATA"):
                nul = blob.find(b"\0", p)
                p = nul + 1 if nul >= 0 else p
            if kind.startswith("DATA"):
                payload = blob[p:p + size]
                yield kind, version, payload
                pos = p + size
            else:
                stop = min(p + size, end)
                yield from parse(p, stop)
                pos = stop

    if blob[:16] != MAGIC:
        raise ValueError("not a Relic Chunky file")
    yield from parse(36, len(blob))


def q(values, p):
    values = sorted(values)
    if not values:
        return 0.0
    return values[int((len(values) - 1) * p)]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        raise SystemExit(__doc__)
    root, out = Path(argv[0]), Path(argv[1])
    blends, events, event_times = [], [], collections.defaultdict(list)
    by_dst = collections.defaultdict(list)
    trees = 0
    for path in sorted(root.rglob("*.motiontree")):
        try:
            blob = path.read_bytes()
            parsed = list(chunks(blob))
        except (OSError, ValueError):
            continue
        trees += 1
        for kind, version, payload in parsed:
            if kind == "DATADATA" and version == 4:
                src, i = read_str(payload, 4)
                dst, i = read_str(payload, i)
                if src and dst and i + 4 <= len(payload):
                    b = struct.unpack_from("<f", payload, i)[0]
                    if 0 <= b < 10:
                        blends.append(b)
                        by_dst[dst.split("|")[-1]].append(b)
            elif kind == "DATAEVNT":
                clip, i = read_str(payload, 0)
                if clip and i + 4 <= len(payload):
                    t = struct.unpack_from("<f", payload, i)[0]
                    name, _ = read_str(payload, i + 4)
                    if 0 <= t <= 1:
                        events.append(t)
                        if name:
                            event_times[name].append(t)
    report = {
        "source": "Dawn of War II - Retribution (Feral Linux port, buildid 3346777) .motiontree files",
        "note": "Measured study reference (numbers only). No source assets copied or shipped.",
        "parsed_by": "tools/source_import/motiontree_reference.py",
        "trees": trees,
        "transitions": len(blends),
        "blend_seconds": {"min": round(min(blends), 3), "p10": round(q(blends, .10), 3),
                          "median": round(q(blends, .50), 3), "p90": round(q(blends, .90), 3),
                          "max": round(max(blends), 3)},
        "events": {"count": len(events), "min": round(min(events), 3), "p10": round(q(events, .10), 3),
                   "median": round(q(events, .50), 3), "p90": round(q(events, .90), 3),
                   "max": round(max(events), 3)},
        "event_medians": {k: round(q(v, .5), 3) for k, v in sorted(event_times.items()) if len(v) >= 3},
        "transition_median_by_dst": {k: round(q(v, .5), 3) for k, v in sorted(by_dst.items(), key=lambda kv: -len(kv[1]))[:12]},
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
