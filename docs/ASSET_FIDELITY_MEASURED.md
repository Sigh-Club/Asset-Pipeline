# Asset fidelity — what the source games actually do (measured)

> **Measured 2026-11-28** against the shipped corpus already in the client:
> **97 Dawn of War 2 unit GLBs** (`frontend/public/assets/models/units/dow/`) and
> **48 of our faction units** (`frontend/public/assets/models/units/*.glb`).
> Every number below was read out of the GLB JSON chunks, not estimated.

## 1. The measurement

| Metric | DoW2 (2009, 512 MB console) | Ours (2026, RTX 3070 Ti) |
|---|---|---|
| Triangles — median | **3,687** | **4,174** |
| Triangles — range | 638 – 16,217 | 1,741 – 12,540 |
| Bones per unit — median | **35** | **35** |
| Animation clips — median | **31** | **31** |
| Materials per unit | 2 | 2 |
| Texture size | **256 × 256** | 256² + 512² |
| Longest clip | 1.5 s | 1.5 s |

XCOM2 environment kits measure the same: single 256² textures per piece.

**We are statistically identical in budget and structurally identical in rig.** Our
median unit has *more* triangles and *larger* textures than the reference, the same
35-bone skeleton, and the same 31 animation clips.

## 2. The verdict

**The quality gap is not hardware and not model capability. It is authoring.**

This is not an opinion, it follows from the table:

- Hardware cannot be the limit: DoW2 shipped this on a 512 MB console. We run the same
  spec on a card with 8 GB of VRAM and a 12-core Xeon with 192 GB of RAM.
- Model capability cannot be the limit: our assets already have the *same rig and the
  same clip inventory* the reference uses. Whatever produced them got the structure
  right.
- So the difference is entirely in **how the shapes, the texture and the keyframes are
  authored** within an identical budget.

## 3. What the reference does that we do not

Comparing a rendered DoW2 chaos marine with our cinderborn chaos marine, same camera,
same lighting — left is the reference, right is ours (`docs/evidence/source_vs_ours_units.jpg`):

| Reference (DoW2) | Ours (cinderborn) |
|---|---|
| Every armour piece is a **distinct, readable silhouette** — pauldron, chest plate, knee, boot each read as a shape | Forms merge into a mass; the head is buried, the legs read as a skirt |
| Detail is placed **only where it reads at 64 px** | Spikes and protrusions cluster on the shoulders and read as noise |
| One 256² texture forces **colour blocking** — large flat regions, deliberate value contrast | 512² carries fine detail that disappears when the sprite is downscaled |
| Hard edges and flat planes define the armour | Voxel-remesh topology gives uniform triangles and rounded edges |

Three concrete faults in our pipeline produce this, all documented elsewhere in this
repo:

1. **`tools/blender/retopo_unit.py` is voxel remesh + decimate** — uniform triangles,
   rounded corners, no edge definition. Hard-surface read comes from flat planes and
   crisp edges, which remeshing removes by construction.
2. **`tools/blender/bake_unit_atlas.py` bakes `DIFFUSE/COLOR` only** — no high→low
   normal bake and no AO, so no surface information exists to carry the read at any
   resolution.
3. **Detail is added as geometry, not as design** — spikes are modelled, then crushed
   by downscaling to 64 px, where a colour block would have survived.

## 4. What to teach ourselves, and from what

The corpus is the syllabus. For every reference unit we can extract, mechanically:

| Extract | From | Becomes |
|---|---|---|
| Silhouette proportion table (head:shoulder:leg ratios) | GLB node transforms + mesh bounds | A proportion gate for `parametric_unit_generator.py` |
| Bone names and hierarchy | `skins[].joints` + node names | Rig-naming conformance, so clips stay portable |
| Clip inventory and lengths | `animations[].name` + sampler input max | The animation contract (31 clips, ≤1.5 s, named per action) |
| Texture budget and layout | `images[]` dimensions + material slots | A texel-density rule (one 256², colour-blocked) |
| Material slot semantics | `materials[].name` | Slot naming that matches our semantic zones |

That is a **measured grammar**, in the same spirit as `docs/BOARD_GRAMMAR.md`: derived
from the shipped artefacts rather than invented, and usable as an automated gate.

## 5. What this means for the tooling we built

None of the hardware work of 2026-11-27/28 changes this. Local SDXL, TRELLIS, VTracer
and the GPU queue make *generation* fast and free — they do not make the *authoring*
better. TRELLIS in particular produces dense soup: it is a source of base meshes, not
of hard-surface discipline.

The levers that actually move fidelity, in order:

1. Author one hard-surface hero prop by hand, to the measured budget, and use it as the
   reference the procedural generator must match.
2. Add the normal + AO bake stage (high→low). Without it, surface read cannot improve.
3. Model armour as **separate readable pieces** with flat planes, then let the sprite
   downscale — not as one remeshed shell.
4. Hold the texture at 256² and force colour-block design.

## 6. Honest limits

- With 8 GB VRAM we cannot train our own image model at scale; we use pretrained ones.
  That affects *concept and texture generation*, not asset structure.
- With 12 CPU cores we cannot do hero-character sculpting at 4K detail and see it at
  64 px anyway — that is a render-target fact, not a hardware failure.
- What we genuinely lack is **hours of authored modelling**, and that is a choice of
  where to spend time, not a spec sheet problem.
