"""Bind our engine's animation timing metadata to the DoW2 motion-tree reference.

The reference numbers come from the decoded Dawn of War II - Retribution motion trees
(`tools/source_import/motiontree_reference.py` -> `configs/anim/dow2_motiontree_reference.json`):
728 trees, 5,317 transition blends and 8,766 clip events. Two pieces of our own engine
metadata are checked against them:

  * `ANIM_TRANSITIONS` fade times in `ThreeCombatEngine.ts` — DoW2 blends transitions over
    0.1-0.2 s (p10 0.1, median 0.2, max 2.0 for special cases); no fade may be faster than
    the reference p10, and the table median must sit in the reference band.
  * `clipMarkers.ts` event fractions — DoW2 clip events land at normalised times
    (event median 0.4); ranged fire cues cluster 0.1-0.2, melee swings 0.29-0.71, reload
    0.5-0.84. Our markers for those events must fall in the same neighbourhoods.

Reference numbers only: no DoW2 asset bytes live in the repository.
"""
import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ENGINE = REPO.parent / "Imperium-of-Ash/frontend/src/three/ThreeCombatEngine.ts"
MARKERS = REPO.parent / "Imperium-of-Ash/frontend/src/three/clipMarkers.ts"
REFERENCE = REPO / "configs/anim/dow2_motiontree_reference.json"


def reference():
    return json.loads(REFERENCE.read_text())


def transition_fades():
    text = ENGINE.read_text()
    block = text[text.index("ANIM_TRANSITIONS"):]
    block = block[:block.index("};")]
    return {m.group(1): float(m.group(2))
            for m in re.finditer(r"(\w+):\s*\{\s*fade:\s*([\d.]+),\s*looping:", block)}


def marker_fractions():
    """First marker fraction per clip, from `frame(i, last)` and literal `at:` values."""
    text = MARKERS.read_text()
    out = {}
    for m in re.finditer(r"(\w+):\s*\[\{\s*name:\s*'(\w+)',\s*at:\s*frame\((\d+),\s*(\d+)\)", text):
        clip, name, i, last = m.group(1), m.group(2), int(m.group(3)), int(m.group(4))
        out[clip] = (name, (i - 1) / (last - 1))
    for m in re.finditer(r"step:\s*'step',\s*at:\s*([\d.]+)", text):
        pass
    return out


def test_reference_is_populated():
    ref = reference()
    assert ref["trees"] >= 500
    assert ref["transitions"] >= 2000
    blend = ref["blend_seconds"]
    assert 0 < blend["p10"] <= blend["median"] <= blend["p90"] <= blend["max"]
    assert ref["events"]["count"] >= 2000
    assert 0.0 < ref["events"]["median"] < 1.0


def test_engine_transition_fades_respect_dow2_blend_band():
    ref = reference()["blend_seconds"]
    fades = transition_fades()
    assert len(fades) >= 20, "ANIM_TRANSITIONS table not parsed"
    too_fast = {k: v for k, v in fades.items() if v < ref["p10"] - 0.005}
    too_slow = {k: v for k, v in fades.items() if v > 0.35}
    assert not too_fast, f"fades faster than the DoW2 blend p10 ({ref['p10']}s): {too_fast}"
    assert not too_slow, f"fades far beyond the DoW2 blend p90 ({ref['p90']}s): {too_slow}"
    ordered = sorted(fades.values())
    median = ordered[len(ordered) // 2]
    assert ref["p10"] <= median <= ref["p90"] + 0.05


def test_clip_markers_lie_in_dow2_event_neighbourhoods():
    events = reference()["event_medians"]
    markers = marker_fractions()
    for clip in ("fire", "hit", "melee", "reload", "death", "flinch_a", "flinch_b"):
        assert clip in markers, f"missing marker for {clip}"
        name, fraction = markers[clip]
        assert 0.0 < fraction < 1.0, f"{clip} marker {fraction} out of clip"
    # DoW2 ranged fire cues: att_weap_ranged_fire_sfx 0.101, att_sfx_weap_ranged_fire 0.2
    fire = markers["fire"][1]
    assert 0.05 <= fire <= 0.25, f"fire release {fire:.3f} outside DoW2 fire cluster"
    # DoW2 melee swing cues: att_sfx_weap_swing 0.286 .. trigger_melee_swing 0.7
    melee = markers["melee"][1]
    assert 0.28 <= melee <= 0.72, f"melee contact {melee:.3f} outside DoW2 swing window"
    # DoW2 reload cues: sfx_reload_clink 0.5 .. sfx_reload_cock 0.84
    reload = markers["reload"][1]
    assert 0.40 <= reload <= 0.85, f"reload insert {reload:.3f} outside DoW2 reload window"
    # The reference has the named events this test leans on.
    for key in ("att_weap_ranged_fire_sfx", "trigger_melee_swing", "sfx_reload_clink"):
        assert key in events, f"reference missing {key}"


def test_footstep_markers_bracket_the_stride():
    text = MARKERS.read_text()
    walk = re.search(r"walk:\s*\[\{ name: 'step', at: ([\d.]+) \}, \{ name: 'step', at: ([\d.]+) \}\]", text)
    run = re.search(r"run:\s*\[\{ name: 'step', at: ([\d.]+) \}, \{ name: 'step', at: ([\d.]+) \}\]", text)
    assert walk and run
    for a, b in ((float(walk.group(1)), float(walk.group(2))), (float(run.group(1)), float(run.group(2)))):
        assert 0.1 <= a < b <= 0.9
        assert abs((b - a) - 0.5) < 0.2, "the two steps of a gait cycle should be about half a cycle apart"
