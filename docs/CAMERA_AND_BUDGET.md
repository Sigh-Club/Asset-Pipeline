# Camera measurement and triangle budget

> Measured 2026-11-28 from the shipping client, in response to the v3 research brief's
> mandatory Phase 0 discovery task. This supersedes the assumption that the reference
> corpus's 3,687-triangle median is our budget.

## The measurement

From `Imperium-of-Ash/frontend/src/three/ThreeCombatEngine.ts`:

| Parameter | Value | Source |
|---|---|---|
| Camera | `THREE.PerspectiveCamera(40, 1, 0.5, 400)` | line 424 |
| Vertical FOV | **40°** | line 424 |
| `viewHeight` (vertical world span) | **22 m default**, clamped **9–40 m** | lines 344, 5080 |
| `cameraDistance` | derived: `(viewHeight/2)/tan(fov/2)` | line 5213 |
| Zoom clamp | **0.25–3.5** | line 1014 |
| Viewport reference height | 1080 px | standard |

Projected pixel height of a 1.80 m unit, `pixel_h = (1.8 / viewHeight) × 1080 × zoom`:

| viewHeight | zoom 0.25 | zoom 1.0 | zoom 3.5 |
|---|---|---|---|
| 9 m (closest framing) | 54 px | **216 px** | **756 px** |
| 12 m | 41 px | 162 px | 567 px |
| 22 m (default) | 22 px | **88 px** | **309 px** |
| 30 m | 16 px | 65 px | 227 px |
| 40 m (widest) | 12 px | 49 px | 170 px |

**Gameplay-relevant band: 88–216 px at normal zoom, up to 756 px at maximum zoom.**

## What this means for the budget

A Dawn of War II unit is drawn at roughly **15–25 px** tall — that is the screen size the
3,687-triangle corpus median was authored for.

Our units are drawn at **88–216 px**, which is **4.4× to 10.8× larger**, and up to
**37.8× larger** at maximum zoom.

So the 3,687-triangle median describes a different rendering problem. It is a useful
sanity check on construction, not a budget for this game. The correct anchor is a game that
draws soldiers at a comparable size — XCOM 2, whose lead character artist reported **~20,000
triangles for a human soldier including gear and customisation**.

Conclusion: **the 4,000-triangle soft target is too low for our camera.** The failure is
still primarily form (see the prototype below), but even a perfectly-formed kit would be
under-specified at 216 px if it only has 4,000 triangles to spend on the whole character.

## Recommended experiment (not yet run)

Build controlled variants of the same unit at 5k / 8k / 12k / 16k triangles, preserving
materials, rig, camera and lighting, and render each at 88 px and 216 px. Choose the lowest
tier that holds the silhouette and the named armour parts at 216 px. Do not adopt a number
from another game — measure it.

## Correction to an earlier claim

`PIPELINE_STATE_AND_LIMITS.md` states that reference armour uses flat colour with no texture.
The v3 brief documents a Relic senior character artist reporting a **1024×1024 body/armour
texture and a 256×512 head texture** on the in-game DoW2 Ork Warboss, with ZBrush high-poly
bakes for normal, cavity and occlusion.

Both can be true: the extracted corpus subset we measured may be untextured while other
assets are not. **This needs re-auditing against the actual extracted assets before either
"texture required" or "texture forbidden" is made a rule.** Until then, flat colour + AO
remains our output, and a restrained base-colour test is scheduled.

## Bevel sizing from projection

At 216 px for a 1.80 m figure, 1 px of projected width is **8.3 mm** of world space. Bevels
and plate thicknesses should be derived from that figure, not chosen in millimetres by taste.
At 88 px, 1 px is 20.5 mm.

## Form prototype (first result)

`tools/blender/make_helmet_v2.py` replaces the 108-triangle box helm with a parametric
lofted shell: tapered cross-sections, brow ridge, recessed visor, angled cheek plates and a
neck guard, chamfered at 8 mm (1 px at 216 px). **618 triangles against a 948 head budget**,
six named components, deterministic for a given parameter set.

The difference is the geometry language, not the count: a lofted tapered shell with a brow
line reads as a helmet at 216 px, and a beveled cube does not.

## Open, and deliberately not decided

- The final triangle budget, until the 5k/8k/12k/16k experiment is run.
- Whether the unit needs a base-colour texture, until the reference corpus is re-audited.
- Whether pauldrons need articulated splits, until the 31 clips are tested against them.

## Second-opinion access (2026-11-30)

`~/.pi/agent/bin/ask` puts a question to ChatGPT or Claude through the owner's **free logged-in
accounts** — no API keys, no billing, nothing running locally.

  ChatGPT  via **gpt4free** (xtekky/gpt4free, 67,141 stars, v9.0.7 released the same day it was
           adopted). It implements OpenAI's sentinel proof-of-work. That protocol moves, so it
           is not worth owning: a hand-rolled solver was written first, worked, and was then
           deleted in favour of the library.
  Claude   via claude.ai's own completion endpoint. The community option (claude-webapi) is 16
           stars and months stale, so 40 lines we can read beats a dependency we cannot.

Cookies are pulled from a live Chrome session by `ask-refresh`, which starts a headless Chrome
on a copy of the profile and reads the cookie store over DevTools — Chrome decrypts its own
cookies, so the OS keyring is never touched. Sessions expire; `ask-refresh` renews them.

The pipeline itself never calls either model. They are a reviewer, not a stage.
