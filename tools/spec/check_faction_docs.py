#!/usr/bin/env python3
"""check_faction_docs.py — the D5 gate: the docs must agree with the data before any art is generated.

The asset programme (ASSET_CANON.md, the seven `factions/*_FACTION_KIT.md` docs, WORLDS_AND_BIOMES_KIT.md)
is only worth anything if it is *consistent*. This checks the consistencies that can be measured:

  1. every implemented unit (a row in configs/units/<faction>.json) has a card in its faction kit doc;
  2. every faction palette hex from configs/factions/<faction>.json appears in that faction's kit doc;
  3. no retired faction key appears in any game-design doc (the canon's own retired table excepted);
  4. no two units in a faction share a primary silhouette idea (the role matrix, read literally);
  5. every weapon family named in a card exists in the canon's family list;
  6. every biome in the canon has a section in the worlds register.

Exit 0 only when all six pass. A generation prompt that cites a card failing this gate may not run.

Usage:
  tools/spec/check_faction_docs.py [--game-design DIR] [--json]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
DEFAULT_GD = REPO.parent / 'Imperium-of-Ash' / 'docs' / 'game-design'


def read(p: Path) -> str:
    return p.read_text(encoding='utf-8')


def canon_weapons(canon: str) -> set[str]:
    m = re.search(r'### 3\.5 Weapons(.*?)(?:\n### |\n## )', canon, re.S)
    if not m:
        return set()
    return {w.lower() for w in re.findall(r'`([a-z_]+)`', m.group(1))}


def canon_biomes(canon: str) -> list[str]:
    m = re.search(r'## 5\. World register(.*?)\n---', canon, re.S)
    if not m:
        return []
    # the list wraps across lines; collect every '·'-separated line until the block ends
    parts: list[str] = []
    started = False
    for line in m.group(1).splitlines():
        if '·' in line:
            started = True
            parts += [b.strip() for b in line.split('·') if b.strip()]
        elif started and line.strip():
            break
    return parts


def retired_keys(canon: str) -> dict[str, str]:
    out = {}
    m = re.search(r'\*\*Retired keys[^\n]*\n+(.*?)\n---', canon, re.S)
    if not m:
        return out
    for old, new in re.findall(r'\|\s*`([a-z0-9_]+)`\s*\|\s*`([a-z0-9_]+)`\s*\|', m.group(1)):
        out[old] = new
    return out


FOREIGN = {
    'iron_directorate': ['directorate', 'iron directorate'],
    'radiant_concord': ['concord'],
    'cinderborn': ['cinderborn', 'sons of cinder', 'cinder'],
    'chrono_revenants': ['revenant'],
    'parasitic_bloom': ['bloom'],
    'void_corsairs': ['corsair'],
    'wreckstorm_clans': ['wreckstorm'],
}


def role_matrix(doc: str) -> list[tuple[str, str]]:
    """(unit, silhouette idea) rows from the '| unit | silhouette idea ...' table."""
    rows = []
    for line in doc.splitlines():
        if not line.startswith('| `'):
            continue
        cells = [c.strip() for c in line.strip('|').split('|')]
        if len(cells) < 2:
            continue
        unit = cells[0].strip('` ')
        rows.append((unit, cells[1]))
    return rows


def faction_register(canon: str) -> dict[str, str]:
    """key -> permitted body classes, from the canon's faction register table."""
    out = {}
    m = re.search(r'## 1\. Faction register(.*?)\n---', canon, re.S)
    if not m:
        return out
    for row in m.group(1).splitlines():
        if not row.startswith('| `'):
            continue
        cells = [c.strip() for c in row.strip('|').split('|')]
        if len(cells) < 4:
            continue
        out[cells[0].strip('` ')] = cells[3]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--game-design', type=Path, default=DEFAULT_GD)
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args()
    gd = a.game_design
    if not gd.is_dir():
        sys.exit(f'no game-design dir at {gd}')

    canon_path = gd / 'ASSET_CANON.md'
    worlds_path = gd / 'WORLDS_AND_BIOMES_KIT.md'
    canon = read(canon_path) if canon_path.exists() else ''
    weapons = canon_weapons(canon)
    biomes = canon_biomes(canon)
    retired = retired_keys(canon)
    register = faction_register(canon)

    results: list[dict] = []

    def check(name: str, fails: list[str], detail: str) -> None:
        results.append({'check': name, 'pass': not fails, 'fails': fails, 'detail': detail})

    # 1 + 2 + 4 + 5, per faction
    unit_cfg = REPO / 'configs' / 'units'
    fac_cfg = REPO / 'configs' / 'factions'
    missing_cards, palette_misses, dup_sil, bad_weapons, species_miss = [], [], [], [], []
    salvage_fails = []
    size_fails = []
    for cfg in sorted(unit_cfg.glob('*.json')):
        faction = cfg.stem
        kit = gd / 'factions' / f'{faction}_FACTION_KIT.md'
        if not kit.exists():
            missing_cards.append(f'{faction}: no kit doc at {kit.name}')
            continue
        doc = read(kit)
        units = json.loads(read(cfg)).get('units', {})
        for key in units:
            if f'`{key}`' not in doc:
                missing_cards.append(f'{faction}/{key}: no card in {kit.name}')
        fac = fac_cfg / f'{faction}.json'
        if fac.exists():
            for ramp in json.loads(read(fac)).get('palette', {}).values():
                for hexv in (ramp if isinstance(ramp, list) else [ramp]):
                    if str(hexv).lower() not in doc.lower():
                        palette_misses.append(f'{faction}: {hexv} absent from {kit.name}')
        rows = role_matrix(doc)
        seen: dict[str, str] = {}
        for unit, sil in rows:
            norm = sil.lower().strip()
            if norm in seen:
                dup_sil.append(f'{faction}: `{unit}` and `{seen[norm]}` share "{sil}"')
            seen[norm] = unit
        for fam in set(re.findall(r'\*\*Weapon:\*\*\s*`([a-z_]+)`', doc)):
            if weapons and fam not in weapons:
                bad_weapons.append(f'{faction}/{fam}: not in canon §3.5')
        # size law (FACTIONS L5, Wreckstorm): rank is mass, and the boss is the largest unit in the
        # faction. Parse per card block, not with a cross-card regex (that paired the wrong lines).
        blocks = re.split(r'^### ', doc, flags=re.M)[1:]
        heights, bosses_in = {}, []
        for b in blocks:
            m = re.match(r'`([a-z_]+)`', b)
            if not m:
                continue
            unit = m.group(1)
            h = re.search(r'- \*\*Scale[^:]*:\*\* ([0-9.]+) m', b)
            if h:
                heights[unit] = float(h.group(1))
            if 'BOSS' in b.splitlines()[0]:
                bosses_in.append(unit)
        unit_blocks = [b for b in blocks if re.match(r'`[a-z_]+`', b)]
        if heights:
            if len(heights) != len(unit_blocks):
                size_fails.append(f'{faction}: {len(heights)} Scale lines for {len(unit_blocks)} unit cards')
            top = max(heights.values())
            top_units = [u for u, h in heights.items() if h == top]
            if bosses_in and not any(u in bosses_in for u in top_units):
                size_fails.append(f'{faction}: the tallest unit is {top_units} at {top} m but no BOSS '
                                  f'card is that tall - the biggest must be the boss')
        # faction is identifiable. Only Wreckstorm carries the law today, but the check is general.
        lines = re.findall(r'- \*\*Salvage[^\n]*', doc)
        if lines or faction == 'wreckstorm_clans':
            cards = len(re.findall(r'^### `', doc, re.M))
            if len(lines) != cards:
                salvage_fails.append(f'{faction}: {cards} cards but {len(lines)} Salvage fields')
            for line in lines:
                named = [k for k, toks in FOREIGN.items()
                         if k != faction and any(t in line.lower() for t in toks)]
                if not named:
                    salvage_fails.append(f'{faction}: Salvage line names no foreign faction: {line[:70]}…')
        # species / body class: what the register permits must be stated in the doc, so a faction's
        # species cannot silently drift (the "human in scrap" defect, 2026-11-24)
        classes = register.get(faction, '')
        for word in re.findall(r'[a-z]+', classes):
            if word in ('whole', 'roster', 'heavies', 'and'):
                continue
            if word not in doc.lower():
                species_miss.append(f'{faction}: register permits "{word}" — not stated in {kit.name}')

    check('unit cards exist', missing_cards, f'{len(missing_cards)} missing')
    check('faction hexes present in kit docs', palette_misses, f'{len(palette_misses)} absent')
    check('silhouette ideas unique per faction', dup_sil, f'{len(dup_sil)} collisions')
    check('weapon families are canonical', bad_weapons, f'{len(bad_weapons)} unknown')
    check('species/body class stated per faction', species_miss, f'{len(species_miss)} missing')
    check('salvage law honoured (foreign part named)', salvage_fails, f'{len(salvage_fails)} issues')
    check('size law honoured (boss is largest)', size_fails, f'{len(size_fails)} issues')

    # 3 legacy keys anywhere in game-design. The canon is the register, and a retirement note is allowed
    # to name the key it retires — so skip the canon, and skip any line that says retired/legacy.
    legacy_hits = []
    for md in sorted(gd.rglob('*.md')):
        if md.name == 'ASSET_CANON.md':
            continue
        for i, line in enumerate(read(md).splitlines(), 1):
            if 'retired' in line.lower() or 'legacy' in line.lower():
                continue
            for old, new in retired.items():
                if old in line:
                    legacy_hits.append(f'{md.relative_to(gd)}:{i}: `{old}` → `{new}`')
    check('no retired faction keys', legacy_hits, f'{len(legacy_hits)} hits')

    # 6 biomes have sections
    biome_missing = []
    if worlds_path.exists():
        worlds = read(worlds_path)
        for b in biomes:
            head = b.split('/')[0].strip().split()[0]
            if head.lower() not in worlds.lower():
                biome_missing.append(f'biome "{b}" has no section')
    else:
        biome_missing.append('WORLDS_AND_BIOMES_KIT.md missing')
    check('every canonical biome has a section', biome_missing,
          f'{len(biomes)} biomes: ' + ', '.join(b.split("/")[0] for b in biomes))

    if a.json:
        print(json.dumps({'ok': all(r['pass'] for r in results), 'results': results}, indent=2))
    else:
        for r in results:
            print(f"{'PASS' if r['pass'] else 'FAIL'}  {r['check']:44s} {r['detail']}")
            for f in r['fails'][:12]:
                print(f'        - {f}')
            if len(r['fails']) > 12:
                print(f'        … {len(r["fails"]) - 12} more')
        ok = all(r['pass'] for r in results)
        print(f"\n{'ALL CHECKS PASS' if ok else 'GATE FAILED'} — "
              f"{sum(r['pass'] for r in results)}/{len(results)}")
    return 0 if all(r['pass'] for r in results) else 1


if __name__ == '__main__':
    sys.exit(main())
